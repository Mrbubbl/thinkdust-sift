"""Natural-language search and ad-hoc questions for the Sift library.

smart_search: rank existing catalog rows against a sentence, using only the text Sift
already wrote (summary, tags, answers, transcript). Fast and cheap: no video is sent.

ask_videos: ask one new yes/no question about each selected clip. Each clip is turned
into a small proxy and sent to Gemini Decisions, so this is slower and uses more quota.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import re
import shutil
import tempfile
from pathlib import Path

import sift as engine

SEARCH_BATCH = 20
SEARCH_THRESHOLD = 0.5
ASK_PREFIX = {"zh": "问：", "en": "Q: "}
TEXT_FIELDS = ("file_name", "source_folder", "shoot_date", "location", "location_name", "shot_summary",
               "keywords", "tags", "flags", "status", "notes", "used_in", "batch_note", "transcript")


def api_key(override: str | None = None) -> str:
    engine.load_env()
    key = (override or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not key:
        raise ValueError("no_key")
    if not engine.valid_api_key_format(key):
        raise ValueError("key_invalid_format")
    return key


def make_client(key: str):
    from google import genai
    from google.genai import types
    options = types.HttpOptions(base_url=engine.API_BASE, api_version=engine.API_VERSION, timeout=120_000,
                                retry_options=types.HttpRetryOptions(attempts=1))
    return genai.Client(api_key=key, vertexai=False, http_options=options).aio


async def test_key(key: str) -> dict:
    """One tiny Decisions call. Returns {ok, reason} where reason is a UI error code."""
    try:
        async with make_client(key) as client:
            await client.decisions.create(model=engine.DEFAULT_MODEL, input=[{"type": "text", "text": "ok"}],
                                          questions={"t": {"type": "noul", "instructions": "Is the text 'ok'?",
                                                           "criteria": {"true_description": "yes", "false_description": "no"}}})
        return {"ok": True}
    except Exception as exc:
        status = engine.status_of(exc)
        text = str(exc).lower()
        if status in (400, 401) and ("api key" in text or "api_key" in text or "invalid" in text):
            reason = "key_bad"
        elif status == 403:
            reason = "key_no_access"
        elif status == 429:
            reason = "key_quota"
        elif status == 404:
            reason = "key_no_model"
        elif status is None:
            reason = "key_network"
        else:
            reason = "key_other"
        return {"ok": False, "reason": reason, "detail": f"{status or ''} {str(exc)[:200]}".strip()}


def row_text(row: dict, limit: int = 700) -> str:
    """Compact description of one catalog row built from the text Sift already has."""
    parts = []
    skip = {"file_path", "fingerprint", "preview_times", "thumb", "error"}
    for key, value in row.items():
        if not value or key in skip or key.startswith("__"):
            continue
        value = str(value).strip()
        if key == "transcript":
            value = value[:300]
        if key in TEXT_FIELDS or len(value) < 80:
            parts.append(f"{key}: {value}")
    return "; ".join(parts)[:limit]


VISUAL_BATCH = 8


def clip_frames(csv_file: Path, file_path: str, limit: int = 2) -> list[Path]:
    """Preview frames Sift already saved for this clip (cover first)."""
    cover = engine.thumb_path(csv_file, file_path)
    frames = [cover] + [engine.frame_path(cover, i) for i in (0, 2)]
    return [f for f in frames if f.is_file()][:limit]


def lrf_sibling(source: Path) -> Path | None:
    """DJI cameras write a small .LRF preview next to each clip: much faster to read."""
    for suffix in (".LRF", ".lrf"):
        candidate = source.with_suffix(suffix)
        if candidate.is_file():
            return candidate
    return None


async def ensure_cover(csv_file: Path, file_path: str, ffmpeg: Path, duration: float | None, slots) -> Path | None:
    cover = engine.thumb_path(csv_file, file_path)
    if cover.is_file():
        return cover
    source = Path(file_path)
    if not source.is_file():
        return None
    reader = lrf_sibling(source) or source
    at = (duration / 3) if duration else 2.0
    async with slots:
        for stamp in (at, 0.0):
            try:
                await engine.make_thumbnail(ffmpeg, reader, duration or 0, cover, at=stamp)
                if cover.is_file():
                    return cover
            except Exception:
                continue
    return None


def image_block(path: Path) -> dict:
    import base64
    return {"type": "image", "mime_type": "image/jpeg", "resolution": "low",
            "data": base64.b64encode(path.read_bytes()).decode("ascii")}


async def smart_search(rows: list[dict], query: str, lang: str, key: str, on_progress=None, *,
                       csv_file: Path | None = None, ffmpeg: Path | None = None, stop=None, csv_for: dict | None = None) -> dict:
    """Return {file_path: relevance 0..1}. Looks at each clip's preview frames plus its text record."""
    query = query.strip()
    if not query:
        return {}
    scores: dict[str, float] = {}
    total_steps = [0]
    done = [0]

    def tick():
        done[0] += 1
        if on_progress:
            on_progress(done[0], total_steps[0])

    frames: dict[str, list[Path]] = {}
    table_of = (lambda fp: csv_for.get(fp)) if csv_for else (lambda fp: csv_file)
    if csv_file is not None or csv_for:
        missing = [r for r in rows if not clip_frames(table_of(r["file_path"]), r["file_path"])]
        total_steps[0] += len(missing)
        if missing and ffmpeg is not None:
            frame_slots = asyncio.Semaphore(4)

            async def grab(r):
                if not (stop and stop()):
                    await ensure_cover(table_of(r["file_path"]), r["file_path"], ffmpeg, _float(r.get("duration_sec")), frame_slots)
                tick()

            await asyncio.gather(*(grab(r) for r in missing))
        for r in rows:
            frames[r["file_path"]] = clip_frames(table_of(r["file_path"]), r["file_path"], 3)

    visual = any(frames.values())
    size = VISUAL_BATCH if visual else SEARCH_BATCH
    batches = [rows[i:i + size] for i in range(0, len(rows), size)]
    total_steps[0] += len(batches)
    slots = asyncio.Semaphore(3)

    async def one(batch, client):
        if stop and stop():
            tick()
            return
        intro = ("下面是一批视频素材。每条先给编号和已有的文字记录，后面跟着它的截图。\n" if lang == "zh" else
                 "A batch of video clips. Each has a number, its text record, then its screenshots.\n")
        blocks = [{"type": "text", "text": intro}]
        for n, r in enumerate(batch):
            record = row_text(r, 400) or ("（没有文字记录）" if lang == "zh" else "(no text record)")
            blocks.append({"type": "text", "text": f"#{n + 1} {record}"})
            blocks.extend(image_block(f) for f in frames.get(r["file_path"], []))
        questions = {}
        for n in range(len(batch)):
            ask = (f"素材 #{n + 1} 是否符合这个检索需求：「{query}」？看它的截图，并参考文字记录。" if lang == "zh" else
                   f"Does clip #{n + 1} match this search: \"{query}\"? Look at its screenshots and its text record.")
            questions[f"m{n + 1}"] = {"type": "noul", "instructions": ask, "criteria": {
                "true_description": "符合" if lang == "zh" else "Matches",
                "false_description": "不符合" if lang == "zh" else "Does not match"}}
        result = await engine.call_with_retry(
            lambda: client.decisions.create(model=engine.DEFAULT_MODEL, input=blocks, questions=questions), slots)
        answers = dict(result.answers or {})
        for n, r in enumerate(batch):
            answer = answers.get(f"m{n + 1}")
            if answer is not None and answer.noul is not None:
                scores[r["file_path"]] = float(answer.noul)
        tick()

    async with make_client(key) as client:
        await asyncio.gather(*(one(b, client) for b in batches))
    return {p: s for p, s in scores.items() if s >= SEARCH_THRESHOLD}


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def quick_index(folder: Path) -> Path:
    """Make (or refresh) a light table listing every video in a folder, so it can be searched before sifting."""
    import sources
    target = sources.quick_path(folder, create=True)
    columns = ["file_path", "file_name", "source_folder", "profile", "file_size_mb", "shoot_date"]
    known = set()
    rows = []
    if target.is_file():
        columns, rows = engine.read_catalog(target)
        known = {r["file_path"] for r in rows}
    for video in engine.scan_videos(folder, lambda exc: None):
        key = str(video)
        if key in known:
            continue
        stat = video.stat()
        rows.append({"file_path": key, "file_name": video.name, "source_folder": engine.source_folder(key),
                     "profile": "", "file_size_mb": f"{stat.st_size / 1048576:.1f}",
                     "shoot_date": __import__("datetime").date.fromtimestamp(stat.st_mtime).isoformat()})
    engine.write_catalog(target, columns, rows)
    return target


def ask_column(question: str, lang: str) -> str:
    clean = re.sub(r"\s+", " ", question).strip()
    return ASK_PREFIX.get(lang, ASK_PREFIX["en"]) + (clean[:40] + ("…" if len(clean) > 40 else ""))


def answer_cell(p: float, lang: str) -> str:
    yes = p >= 0.5
    word = ("是" if yes else "否") if lang == "zh" else ("Yes" if yes else "No")
    return f"{word} ({round(p * 100)}%)"


def ask_fps(seconds: float) -> float | None:
    """Frame rate that keeps one request inside the per-minute token budget."""
    budget = engine.DECISION_TOKEN_BUDGET * 0.85
    fps = (budget / max(seconds, 1) - 36) / 80
    if fps < 0.03:
        return None
    return min(1.0, fps)


async def ask_videos(items: list[dict], question: str, lang: str, key: str, tools: dict,
                     on_progress=None, stop=None) -> dict:
    """items: [{path, duration}] -> {path: p_yes or error string}."""
    results: dict[str, object] = {}
    question = question.strip()
    yes = "是" if lang == "zh" else "Yes"
    no = "否" if lang == "zh" else "No"
    questions = {"q": {"type": "noul", "instructions": question, "criteria": {
        "true_description": yes + ("：画面或声音里确实如此" if lang == "zh" else ": the video clearly shows this"),
        "false_description": no + ("：没有，或看不出来" if lang == "zh" else ": it does not, or it cannot be seen")}}}
    workdir = Path(tempfile.mkdtemp(prefix="sift-ask-"))
    media_slots = asyncio.Semaphore(2)
    api_slots = asyncio.Semaphore(4)
    done = [0]

    async with make_client(key) as client:
        decider = engine.Decider(client, engine.DEFAULT_MODEL, api_slots, lambda: None,
                                 lambda exc: None, None)

        async def one(index, item):
            source = Path(item["path"])
            try:
                if stop and stop():
                    return
                if not source.is_file():
                    raise FileNotFoundError("file_missing")
                duration = item.get("duration")
                if not duration:
                    meta, _, _ = await engine.probe(source, tools["ffprobe"], lang)
                    duration = float(meta.get("duration_sec") or 0)
                fps = ask_fps(duration or 60)
                if fps is None:
                    raise ValueError("too_long")
                proxy = workdir / f"p{index}.mp4"
                async with media_slots:
                    await engine.make_proxy(tools["ffmpeg"], source, proxy, lite=True)
                media = {"type": "video", "mime_type": "video/mp4", "resolution": "low",
                         "processing": {"type": "static", "fps": round(fps, 3)}}
                answers = await decider.ask(proxy, media, questions, seconds=duration or 60, has_audio=True)
                proxy.unlink(missing_ok=True)
                answer = answers.get("q")
                if answer is None or answer.noul is None:
                    raise RuntimeError("no_answer")
                results[item["path"]] = float(answer.noul)
            except Exception as exc:  # one clip failing must not stop the rest
                results[item["path"]] = f"{type(exc).__name__}: {exc}"
            finally:
                done[0] += 1
                if on_progress:
                    on_progress(done[0], len(items))

        try:
            await asyncio.gather(*(one(i, it) for i, it in enumerate(items)))
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    return results


def write_answers(csv_file: Path, question: str, lang: str, results: dict) -> tuple[str, int, int]:
    """Add or update the question's column. Returns (column, yes_count, error_count)."""
    column = ask_column(question, lang)
    columns, rows = engine.read_catalog(csv_file)
    if column not in columns:
        columns = columns + [column]
    yes = errors = 0
    for row in rows:
        value = results.get(row["file_path"])
        if value is None:
            continue
        if isinstance(value, float):
            row[column] = answer_cell(value, lang)
            yes += value >= 0.5
        else:
            row[column] = "出错" if lang == "zh" else "Error"
            errors += 1
    engine.write_catalog(csv_file, columns, rows)
    return column, yes, errors


def ask_columns(columns: list[str]) -> list[str]:
    return [c for c in columns if c.startswith(tuple(ASK_PREFIX.values()))]


def parse_cell(value: str):
    m = re.match(r"^(是|否|Yes|No) \((\d+)%\)$", value or "")
    return (m.group(1) in ("是", "Yes"), int(m.group(2)) / 100) if m else None



# ---------------------------------------------------------------- visual index (Gemini Embedding 2)
EMBED_MODEL = "gemini-embedding-2"
EMBED_DIM = 768
VERIFY_TOP = 32          # candidates the Decisions model double-checks
INDEX_MIN_SCORE = 0.18   # cosine below this is never a match


def index_file(scope: str) -> Path:
    import hashlib
    target = engine.USER_HOME / "index" / (hashlib.sha1(scope.encode("utf-8")).hexdigest()[:20] + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def load_index(scope: str) -> dict:
    try:
        return json.loads(index_file(scope).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_index(scope: str, index: dict):
    target = index_file(scope)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(index), encoding="utf-8")
    tmp.replace(target)


def _stamp(path: str) -> str:
    try:
        st = Path(path).stat()
        return f"{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        return ""


def _norm(vec):
    length = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / length, 5) for v in vec]


async def _embed(client, contents):
    from google.genai import types
    result = await client.models.embed_content(model=EMBED_MODEL, contents=contents,
                                               config=types.EmbedContentConfig(output_dimensionality=EMBED_DIM))
    return _norm(list(result.embeddings[0].values))


LONG_CLIP = 30.0          # seconds; longer clips get three frames in the index instead of one


async def ensure_frames(csv_file: Path, file_path: str, ffmpeg, duration: float | None, slots) -> list[Path]:
    """Cover, plus for long clips two more frames (near the start and the end), reusing Sift's preview frames."""
    cover = engine.thumb_path(csv_file, file_path)
    if not duration and ffmpeg is not None and Path(file_path).is_file():  # unsifted clips: read the length once
        ffprobe = Path(ffmpeg).with_name(Path(ffmpeg).name.replace("ffmpeg", "ffprobe"))
        if not ffprobe.is_file():
            ffprobe = engine.find_tools(None)[0].get("ffprobe")
        if ffprobe:
            try:
                async with slots:
                    meta, _, _ = await engine.probe(Path(file_path), ffprobe)
                duration = _float(meta.get("duration_sec"))
            except Exception:
                duration = None
    if not cover.is_file() and ffmpeg is not None:
        await ensure_cover(csv_file, file_path, ffmpeg, duration, slots)
    frames = [cover] if cover.is_file() else []
    if not duration or duration <= LONG_CLIP:
        return frames
    source = Path(file_path)
    reader = lrf_sibling(source) or source
    for i, share in ((0, 0.12), (2, 0.85)):
        extra = engine.frame_path(cover, i)
        if not extra.is_file() and ffmpeg is not None and reader.is_file():
            async with slots:
                try:
                    await engine.make_thumbnail(ffmpeg, reader, duration, extra, at=duration * share)
                except Exception:
                    pass
        if extra.is_file():
            frames.append(extra)
    return frames


def _rich(row: dict) -> bool:
    """A row worth a text vector of its own: sifted, transcribed or annotated."""
    return any(row.get(k) for k in ("analyzed_at", "transcript", "notes", "shot_summary"))


def _text_hash(text: str) -> str:
    import hashlib
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


def _vectors(entry: dict) -> tuple[list, list | None]:
    if not entry:
        return [], None
    images = entry.get("img") or ([entry["v"]] if entry.get("v") else [])
    return images, entry.get("tv")


async def build_index(scope: str, items: list, key: str, ffmpeg, on_progress=None, stop=None) -> tuple[dict, dict]:
    """items: [(row, table)]. Embeds each clip's frames once (three for long clips) and, separately, its text record,
    which is embedded again whenever it changes (new analysis, a transcript, notes).
    Returns the index and {"failed", "quota"}: clips that could not be indexed this time are reported, not hidden."""
    from google.genai import types
    index = load_index(scope)
    todo = []
    for row, table in items:
        entry = index.get(row["file_path"]) or {}
        images, text_vec = _vectors(entry)
        stamp = _stamp(row["file_path"])
        need_images = not images or entry.get("stamp") != stamp
        record = row_text(row, 500) if _rich(row) else ""
        need_text = bool(record) and (entry.get("tx") != _text_hash(record) or text_vec is None)
        if need_images or need_text:
            todo.append((row, table, need_images, record if need_text else ""))
    info = {"failed": 0, "quota": False, "built": 0}
    if not todo:
        return index, info
    done = [0]
    frame_slots, api_slots = asyncio.Semaphore(4), asyncio.Semaphore(4)

    async def embed(client, contents):
        return await engine.call_with_retry(lambda: _embed(client, contents), api_slots)

    async def one(row, table, need_images, record, client):
        try:
            if (stop and stop()) or info["quota"]:
                return
            path = row["file_path"]
            entry = dict(index.get(path) or {})
            if "v" in entry:  # older index: one combined vector
                entry["img"] = [entry.pop("v")]
            if need_images:
                frames = await ensure_frames(table, path, ffmpeg, _float(row.get("duration_sec")), frame_slots)
                if not frames:
                    return
                images = []
                for frame in frames:
                    images.append(await embed(client, [types.Part.from_bytes(data=frame.read_bytes(), mime_type="image/jpeg")]))
                entry.update(img=images, stamp=_stamp(path))
            if record:
                entry.update(tv=await embed(client, [record]), tx=_text_hash(record))
            index[path] = entry
            info["built"] += 1
        except Exception as exc:
            status = engine.status_of(exc)
            if status in (400, 401, 403, 404):
                raise
            info["failed"] += 1
            if status == 429:
                info["quota"] = True
        finally:
            done[0] += 1
            if on_progress:
                on_progress(done[0], len(todo))
            if done[0] % 40 == 0:
                save_index(scope, index)

    async with make_client(key) as client:
        await asyncio.gather(*(one(r, t, ni, rec, client) for r, t, ni, rec in todo))
    save_index(scope, index)
    return index, info


def _score(qvec, entry) -> float:
    images, text_vec = _vectors(entry)
    scores = [sum(a * b for a, b in zip(qvec, v)) for v in images]
    if text_vec:
        scores.append(sum(a * b for a, b in zip(qvec, text_vec)))
    return max(scores) if scores else -1.0


async def indexed_search(scope: str, items: list, query: str, lang: str, key: str, ffmpeg,
                         on_progress=None, stop=None, verify: bool = True, offset: int = 0) -> dict:
    """Rank every clip by the visual index, then let the Decisions model confirm a batch of the best candidates.

    Returns {"matches": {file_path: score}, "checked": candidates confirmed so far, "candidates": clips above the floor,
    "unindexed": clips not in the index (left out of this search), "quota": embedding quota ran out}.
    Call again with offset=checked to confirm the next batch ("find more")."""
    index, info = await build_index(scope, items, key, ffmpeg, on_progress, stop)
    async with make_client(key) as client:
        qvec = await engine.call_with_retry(lambda: _embed(client, [query]), asyncio.Semaphore(1))
    ranked, unindexed = [], 0
    for row, table in items:
        entry = index.get(row["file_path"])
        if not entry:
            unindexed += 1
            continue
        score = _score(qvec, entry)
        if score >= INDEX_MIN_SCORE:
            ranked.append((score, row, table))
    ranked.sort(key=lambda x: -x[0])
    top = ranked[offset:offset + VERIFY_TOP]
    out = {"checked": offset + len(top), "candidates": len(ranked), "unindexed": unindexed, "quota": info["quota"]}
    if not verify or not top:
        out["matches"] = {r["file_path"]: s for s, r, _ in top} if not verify else {}
        return out  # nothing (more) to confirm
    frames_for = {r["file_path"]: t for _, r, t in top}
    out["matches"] = await smart_search([r for _, r, _ in top], query, lang, key, None,
                                        csv_for=frames_for, ffmpeg=ffmpeg, stop=stop)
    return out


def rename_in_indexes(moves: dict) -> int:
    """After relinking: carry index entries over to the files' new paths (no need to embed them again)."""
    folder = engine.USER_HOME / "index"
    changed = 0
    if not moves or not folder.is_dir():
        return 0
    for file in folder.glob("*.json"):
        try:
            index = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        hit = False
        for old, new in moves.items():
            if old in index:
                entry = index.pop(old)
                entry["stamp"] = _stamp(new)
                index[new] = entry
                hit = True
                changed += 1
        if hit:
            tmp = file.with_suffix(".tmp")
            tmp.write_text(json.dumps(index), encoding="utf-8")
            tmp.replace(file)
    return changed


__all__ = ["api_key", "smart_search", "ask_videos", "write_answers", "ask_columns", "parse_cell", "row_text"]
