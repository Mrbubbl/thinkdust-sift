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


async def smart_search(rows: list[dict], query: str, lang: str, key: str, on_progress=None) -> dict:
    """Return {file_path: relevance 0..1} for rows that match the query."""
    query = query.strip()
    if not query:
        return {}
    scores: dict[str, float] = {}
    batches = [rows[i:i + SEARCH_BATCH] for i in range(0, len(rows), SEARCH_BATCH)]
    slots = asyncio.Semaphore(4)
    done = [0]

    async def one(batch, client):
        lines = [f"#{n + 1} {row_text(r)}" for n, r in enumerate(batch)]
        intro = ("以下是视频素材的文字记录，每行一条：\n" if lang == "zh" else
                 "Text records of video clips, one per line:\n")
        blocks = [{"type": "text", "text": intro + "\n".join(lines)}]
        questions = {}
        for n in range(len(batch)):
            ask = (f"素材 #{n + 1} 是否符合这个检索需求：「{query}」？只根据它的文字记录判断。" if lang == "zh" else
                   f"Does clip #{n + 1} match this search: \"{query}\"? Judge only from its text record.")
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
        done[0] += 1
        if on_progress:
            on_progress(done[0], len(batches))

    async with make_client(key) as client:
        await asyncio.gather(*(one(b, client) for b in batches))
    return {p: s for p, s in scores.items() if s >= SEARCH_THRESHOLD}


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


__all__ = ["api_key", "smart_search", "ask_videos", "write_answers", "ask_columns", "parse_cell", "row_text"]
