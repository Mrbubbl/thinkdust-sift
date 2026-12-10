#!/usr/bin/env python3
"""Sift by ThinkDust: answer a template of closed questions about every video in a folder.

Each scenario template in ``profiles/`` lists the questions to ask (yes/no, single choice or
1-5 score). Sift sends a low-bitrate proxy of each clip to Gemini Decisions and writes one CSV
row per clip, with calibrated probabilities, confidences, review flags and optional time ranges.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import codecs
import csv
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import sys
import subprocess
import tempfile
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path, PureWindowsPath

__version__ = "1.3.1"
if getattr(sys, "frozen", False):  # packaged app: resources unpacked by PyInstaller, settings next to the exe
    HERE = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    APP_DIR = Path(sys.executable).resolve().parent
else:
    HERE = APP_DIR = Path(__file__).resolve().parent
BUILTIN_PROFILES = HERE / "profiles"
USER_HOME = Path(os.environ.get("SIFT_HOME", Path.home() / ".thinkdust-sift"))
USER_PROFILES = USER_HOME / "profiles"

VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts", ".m2ts", ".webm"}
ALWAYS_EXCLUDED = ("$recycle.bin", ".trash", ".spotlight-v100", ".fseventsd", "system volume information")
DATE_TOKEN = re.compile(r"(?<![0-9])(?:[0-9]{8}|[0-9]{6}|[0-9]{4})(?![0-9])")
DEFAULT_MODEL = "gemini-decision-1"
API_VERSION = "v1beta"
API_BASE = "https://generativelanguage.googleapis.com"
DECISIONS_ENDPOINT = f"{API_BASE}/{API_VERSION}/decisions"
INLINE_LIMIT = 15_000_000
MAX_RETRIES = 4
DECISION_TOKEN_BUDGET = 45_000
DECISION_REQUEST_BUDGET = 180
COMBINED_MEDIA_SECONDS = 240
AUDIO_SAMPLE_SECONDS = 20
FULL_FRAME_SECONDS = 30 * 60
SPARSE_WINDOW_SECONDS = 70 * 60
SPARSE_FPS = 0.2
MIN_WINDOW_SECONDS = 30
MAX_TIMELINE_WINDOWS = 120
LANGS = ("zh", "en")
DEPTHS = ("lite", "standard", "deep")
DEPTH_RANK = {"lite": 0, "standard": 1, "deep": 2}
DEEP_WINDOW_SECONDS = 15
CONTEXT_SUFFIXES = (".prompt.txt", ".script.txt", "_prompt.txt", "_script.txt", ".txt", ".md")
CONTEXT_LIMIT = 6000


# ---------------------------------------------------------------- templates

class ProfileError(ValueError):
    pass


def text(value, lang: str) -> str:
    """Pick a language from {zh:, en:} or return a plain string as is."""
    if isinstance(value, dict):
        return str(value.get(lang) or value.get("en") or value.get("zh") or next(iter(value.values()), ""))
    return "" if value is None else str(value)


def _bilingual(value, where: str) -> dict:
    if isinstance(value, str):
        return {"zh": value, "en": value}
    if isinstance(value, dict) and any(value.get(k) for k in LANGS):
        return {k: str(value.get(k) or value.get("en") or value.get("zh")) for k in LANGS}
    raise ProfileError(f"{where} 需要文字，或 zh/en 两种文字")


SAFE_ID = re.compile(r"^[a-z][a-z0-9_]{0,40}$")


def shot_questions():
    facets = [
        ("subject", "主体", "Subject", [
            ("person", "一个人", "One person"), ("group", "多人", "Several people"),
            ("building", "建筑", "Architecture"), ("scenery", "自然景观", "Landscape"),
            ("object", "物品或设备", "Object or equipment"), ("screen", "屏幕或文字", "Screen or text")]),
        ("action", "动作", "Action", [
            ("talk", "讲话或交谈", "Speaking or conversing"), ("walk", "行走或奔跑", "Walking or running"),
            ("work", "工作或学习", "Working or studying"), ("demo", "展示或操作物品", "Demonstrating or using an object"),
            ("travel", "车辆行驶", "Vehicle in motion"), ("still", "主体静止", "Stationary subject")]),
        ("setting", "环境", "Setting", [
            ("campus", "校园室外", "Outdoor campus"), ("street", "街道或交通场所", "Street or transport"),
            ("nature", "自然环境", "Natural setting"), ("study", "教室或图书馆", "Classroom or library"),
            ("event", "活动现场", "Event venue"), ("home", "住宅内", "Home interior"),
            ("indoor", "其他室内空间", "Other indoor space")])]
    for key, zh, en, options in facets:
        yield {"id": "sift_" + key, "type": "choice", "scope": "visual", "depth": "standard",
               "label": {"zh": zh, "en": en},
               "ask": {"zh": f"选择画面中占主导的{zh}，不清楚或没有匹配项时选其他。",
                       "en": f"Choose the predominant visible {en.lower()}. Select other if unclear or unmatched."},
               "options": {k: {"zh": z, "en": e} for k, z, e in
                           [*options, ("other", "其他或不确定", "Other or uncertain")]}}


def normalize_profile(raw: dict, source: Path) -> dict:
    where = source.name
    if not isinstance(raw, dict):
        raise ProfileError(f"{where}: 模板必须是一个对象")
    pid = str(raw.get("id") or source.stem)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", pid):
        raise ProfileError(f"{where}: id 只能包含小写字母、数字和连字符")
    profile = {
        "id": pid,
        "source": str(source),
        "builtin": source.parent == BUILTIN_PROFILES,
        "name": _bilingual(raw.get("name", pid), f"{where} name"),
        "description": _bilingual(raw.get("description", ""), f"{where} description") if raw.get("description") else {"zh": "", "en": ""},
        "group": raw.get("group", "organize"),
        "min_seconds": float(raw.get("min_seconds", 2)),
        "timeline_seconds": float(raw.get("timeline_seconds", 0) or 0),
        "review_below": float(raw.get("review_below", 0.6)),
        "exclude_folders": [str(x).casefold() for x in raw.get("exclude_folders", [])],
        "context": bool(raw.get("context", False)),
        "group_takes": bool(raw.get("group_takes", False)),
        "version": hashlib.sha1(json.dumps(raw, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:8],
        "folder_tags": [],
        "questions": [],
    }
    for tag in raw.get("folder_tags", []) or []:
        column = str(tag.get("column", ""))
        if not SAFE_ID.match(column):
            raise ProfileError(f"{where}: folder_tags.column 需要小写英文标识")
        keywords = {str(k): str(v) for k, v in (tag.get("keywords") or {}).items()}
        profile["folder_tags"].append({
            "column": column,
            "label": _bilingual(tag.get("label", column), f"{where} folder_tags.label"),
            "keywords": keywords,
            "default": str(tag.get("default", "")),
        })
    seen = set()
    configured = raw.get("questions") or []
    if not configured:
        raise ProfileError(f"{where}: 至少需要一个问题")
    for q in [*configured, *shot_questions()]:
        qid = str(q.get("id", ""))
        if not SAFE_ID.match(qid) or qid in seen:
            raise ProfileError(f"{where}: 问题 id「{qid}」需唯一，且为小写英文标识")
        seen.add(qid)
        kind = q.get("type")
        question = {
            "id": qid,
            "type": kind,
            "label": _bilingual(q.get("label", qid), f"{where} {qid}.label"),
            "ask": _bilingual(q.get("ask", ""), f"{where} {qid}.ask"),
            "scope": q.get("scope", "all"),
            "review_below": float(q.get("review_below", profile["review_below"])),
            "role": q.get("role", ""),
            "depth": q.get("depth", "standard"),
        }
        if question["depth"] not in DEPTHS:
            raise ProfileError(f"{where}: {qid}.depth 只能是 lite、standard 或 deep")
        if question["scope"] not in ("all", "audio", "visual"):
            raise ProfileError(f"{where}: {qid}.scope 只能是 all、audio 或 visual")
        if kind == "yes_no":
            question["yes"] = _bilingual(q.get("yes", "是"), f"{where} {qid}.yes")
            question["no"] = _bilingual(q.get("no", "否"), f"{where} {qid}.no")
            question["threshold"] = float(q.get("threshold", 0.5))
            question["flag"] = bool(q.get("flag", False))
        elif kind == "choice":
            options = {}
            for oid, option in (q.get("options") or {}).items():
                oid = str(oid)
                if not SAFE_ID.match(oid):
                    raise ProfileError(f"{where}: {qid} 的选项 id「{oid}」需为小写英文标识")
                option = option if isinstance(option, dict) else {"zh": option, "en": option}
                options[oid] = {
                    "label": _bilingual({k: option.get(k) for k in LANGS if option.get(k)} or option.get("label"), f"{where} {qid}.{oid}"),
                    "hint": _bilingual(option["hint"], f"{where} {qid}.{oid}.hint") if option.get("hint") else None,
                    "tags": [str(t) for t in option.get("tags", [])],
                }
            if not 2 <= len(options) <= 255:
                raise ProfileError(f"{where}: {qid} 需要 2 到 255 个选项")
            question["options"] = options
            question["flag_options"] = [o for o, v in options.items() if "flag" in v["tags"]]
        elif kind == "score":
            levels = q.get("levels") or []
            if not 2 <= len(levels) <= 10:
                raise ProfileError(f"{where}: {qid} 需要 2 到 10 个分数等级")
            question["levels"] = [_bilingual(level, f"{where} {qid}.levels") for level in levels]
            question["highlight_at"] = float(q.get("highlight_at", len(levels) - 1))
        else:
            raise ProfileError(f"{where}: {qid}.type 只能是 yes_no、choice 或 score")
        profile["questions"].append(question)
    if not profile["questions"]:
        raise ProfileError(f"{where}: 至少需要一个问题")
    return profile


def _load_yaml(path: Path):
    import yaml
    with path.open(encoding="utf-8-sig") as stream:
        return yaml.safe_load(stream)


def load_profiles(report=None) -> dict:
    profiles = {}
    for folder in (BUILTIN_PROFILES, USER_PROFILES):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.y*ml")):
            try:
                profile = normalize_profile(_load_yaml(path), path)
            except Exception as exc:  # a broken user template must not hide the others
                if report:
                    report(f"模板 {path.name} 无法读取：{exc}")
                continue
            profiles[profile["id"]] = profile
    return profiles


BASE_COLUMNS = ("file_path", "file_name", "source_folder", "rel_path", "card", "fingerprint", "duplicate_of", "profile", "depth",
                "shoot_date", "shoot_time")
TECH_COLUMNS = ("duration_sec", "orientation", "resolution", "fps", "video_codec", "bitrate_mbps", "color",
                "camera", "timecode", "audio_channels", "gps", "location_name", "file_size_mb", "context_file", "note")
TAIL_COLUMNS = ("shot_summary", "batch_note", "preview_times", "usable_ranges", "highlight_ranges", "take_group", "best_take", "flags", "needs_review", "reviewed",
                "rating", "status", "used_in", "notes", "transcript", "model", "template_version", "analyzed_at")
WORKFLOW_FIELDS = ("rating", "status", "used_in", "notes")


def has_times(profile: dict, q: dict) -> bool:
    return q["type"] == "yes_no" and (q["flag"] or q["role"] == "junk" or bool(profile["timeline_seconds"]))


def profile_columns(profile: dict) -> tuple:
    columns = list(BASE_COLUMNS) + [tag["column"] for tag in profile["folder_tags"]] + list(TECH_COLUMNS)
    for q in profile["questions"]:
        qid = q["id"]
        if q["type"] == "yes_no":
            columns += [qid, f"{qid}_p", f"{qid}_conf"]
            if has_times(profile, q):
                columns.append(f"{qid}_times")
        else:
            columns += [qid, f"{qid}_conf"]
    return tuple(columns + list(TAIL_COLUMNS))


def active_questions(profile: dict, depth: str) -> set:
    rank = DEPTH_RANK[depth]
    return {q["id"] for q in profile["questions"] if DEPTH_RANK[q["depth"]] <= rank}


def decision_questions(profile: dict, lang: str, fields=None) -> dict:
    questions = {}
    for q in profile["questions"]:
        if fields is not None and q["id"] not in fields:
            continue
        ask = text(q["ask"], lang)
        if q["type"] == "yes_no":
            questions[q["id"]] = {"type": "noul", "instructions": ask, "criteria": {
                "true_description": text(q["yes"], lang), "false_description": text(q["no"], lang)}}
        elif q["type"] == "choice":
            criteria = {}
            for oid, option in q["options"].items():
                line = text(option["label"], lang)
                if option["hint"]:
                    line += "：" + text(option["hint"], lang) if lang == "zh" else ": " + text(option["hint"], lang)
                criteria[oid] = line
            questions[q["id"]] = {"type": "choice", "instructions": ask, "criteria": criteria}
        else:
            questions[q["id"]] = {"type": "score", "instructions": ask,
                                  "criteria": [text(level, lang) for level in q["levels"]]}
    return questions


def option_by_tag(q: dict, tag: str):
    return next((oid for oid, option in q.get("options", {}).items() if tag in option["tags"]), None)


def label_lookup(profile: dict) -> dict:
    """Map every stored choice label (any language) back to its option id, per question."""
    table = {}
    for q in profile["questions"]:
        if q["type"] == "choice":
            table[q["id"]] = {text(o["label"], lang): oid for oid, o in q["options"].items() for lang in LANGS}
    return table


# ---------------------------------------------------------------- scanning

def path_key(path: Path) -> Path:
    return path.resolve()


def scan_videos(root: Path, report_error, excluded=()):
    blocked = tuple(ALWAYS_EXCLUDED) + tuple(excluded)

    def skipped(name: str) -> bool:
        folded = name.casefold()
        return folded.startswith("._") or any(word and word in folded for word in blocked)

    for directory, subdirs, filenames in os.walk(root, onerror=report_error, followlinks=False):
        folder = Path(directory)
        subdirs[:] = sorted((n for n in subdirs if not skipped(n) and not n.startswith(".")), key=str.casefold)
        for name in sorted(filenames, key=str.casefold):
            if Path(name).suffix.lower() in VIDEO_EXTENSIONS and not name.startswith("._"):
                yield folder / name


def parse_creation_time(value) -> datetime | None:
    if isinstance(value, str) and value and not value.startswith("1970") and not value.startswith("1904"):
        try:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return stamp.astimezone() if stamp.tzinfo else stamp
        except ValueError:
            pass
    return None


def fingerprint(path: Path) -> str:
    """Size plus the first and last MiB: survives renames, moves and drive-letter changes."""
    size = path.stat().st_size
    digest = hashlib.sha1(str(size).encode())
    with path.open("rb") as stream:
        digest.update(stream.read(1 << 20))
        if size > 2 << 20:
            stream.seek(-(1 << 20), os.SEEK_END)
            digest.update(stream.read(1 << 20))
    return digest.hexdigest()[:20]


def find_context(video: Path) -> Path | None:
    for suffix in CONTEXT_SUFFIXES:
        candidate = video.with_name(video.stem + suffix)
        if candidate.is_file() and candidate.stat().st_size < 2_000_000:
            return candidate
    return None


def read_context(path: Path) -> str:
    for encoding in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return path.read_text(encoding=encoding)[:CONTEXT_LIMIT]
        except UnicodeDecodeError:
            continue
    return ""


def folder_date(name: str, year: int) -> str | None:
    for match in DATE_TOKEN.finditer(name):
        token = match.group()
        if len(token) in (6, 8):
            year_length = len(token) - 4
            full_year = int(token[:year_length]) + (2000 if year_length == 2 else 0)
            try:
                return date(full_year, int(token[-4:-2]), int(token[-2:])).isoformat()
            except ValueError:
                continue
        first, second = int(token[:2]), int(token[2:])
        try:  # a valid MMDD wins when both readings are possible
            return date(year, first, second).isoformat()
        except ValueError:
            if first >= 13 and 1 <= second <= 12:
                return f"{2000 + first:04d}-{second:02d}"
    return None


# ---------------------------------------------------------------- where result tables live
SOURCE_NOTE = "来源文件夹.txt"


def _settings() -> dict:
    try:
        return json.loads((USER_HOME / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_setting(key: str, value) -> None:
    data = _settings()
    data[key] = value
    USER_HOME.mkdir(parents=True, exist_ok=True)
    (USER_HOME / "settings.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def tables_root() -> Path:
    """One place for every result table (a subfolder per footage folder). Changeable in Settings."""
    chosen = os.environ.get("SIFT_TABLES") or _settings().get("tables_dir")
    if chosen:
        return Path(chosen).expanduser()
    documents = Path.home() / "Documents"
    return (documents if documents.is_dir() else Path.home()) / "Sift 结果表格"


def table_dir(folder: Path, create: bool = False) -> Path:
    """The subfolder holding the tables of one footage folder: its name plus a short code, so two folders with the
    same name on different drives never share tables. A note inside says which folder it belongs to."""
    folder = Path(folder).expanduser()
    try:
        folder = folder.resolve()
    except OSError:
        pass
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", folder.name or folder.anchor.strip(":\\/") or "footage").strip(" .") or "footage"
    code = hashlib.sha1(str(folder).casefold().encode("utf-8")).hexdigest()[:6]
    target = tables_root() / f"{name[:60]}-{code}"
    if create:
        target.mkdir(parents=True, exist_ok=True)
        note = target / SOURCE_NOTE
        if not note.is_file():
            note.write_text(f"{folder}\n\n这个文件夹里的表格来自上面这个素材文件夹。\n"
                            f"Tables here belong to the footage folder above.\n", encoding="utf-8")
    return target


def folder_of_tables(directory: Path) -> Path | None:
    """The footage folder a table subfolder belongs to (None for tables kept inside the footage folder itself)."""
    try:
        first = (Path(directory) / SOURCE_NOTE).read_text(encoding="utf-8").splitlines()[0].strip()
        return Path(first) if first else None
    except (OSError, IndexError):
        return None


def default_table(folder: Path, profile_id: str, create: bool = False) -> Path:
    """Where a scenario table for this folder goes. A table already kept inside the footage folder (older Sift)
    is reused so earlier work resumes; new tables go to the central place."""
    legacy = Path(folder) / f"sift-{profile_id}.csv"
    if legacy.is_file():
        return legacy
    return table_dir(folder, create) / f"sift-{profile_id}.csv"


def source_folder(file_path: str) -> str:
    path = PureWindowsPath(file_path) if "\\" in file_path else Path(file_path)
    return str(path.parent)


def folder_fields(video: Path, root: Path, created: date | None, modified: date, profile: dict) -> dict:
    try:
        relative = video.relative_to(root)
    except ValueError:
        relative = Path(video.name)
    card = relative.parts[0] if len(relative.parts) > 1 else ""
    folders = [video.parent]
    while folders[-1] != root and folders[-1].parent != folders[-1]:
        folders.append(folders[-1].parent)
    shoot_date = None
    for folder in folders:
        if DATE_TOKEN.search(folder.name):
            year = created.year if created else modified.year
            if shoot_date := folder_date(folder.name, year):
                break
    names = [folder.name for folder in reversed(folders)] + [video.stem]
    fields = {"shoot_date": shoot_date or (created or modified).isoformat(), "file_name": video.name,
              "source_folder": str(video.parent), "rel_path": relative.as_posix(), "card": card}
    for tag in profile["folder_tags"]:
        found = dict.fromkeys(value for name in names for key, value in tag["keywords"].items() if key in name)
        fields[tag["column"]] = ",".join(found) or tag["default"]
    return fields


# ---------------------------------------------------------------- media

async def media_command(tool: Path, *args, timeout: float | None = None, progress=None) -> bytes:
    progress_args = ("-progress", "pipe:1", "-nostats") if progress else ()
    process = await asyncio.create_subprocess_exec(
        str(tool), *progress_args, *map(str, args),
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    async def read_progress():
        while line := await process.stdout.readline():
            key, _, value = line.strip().partition(b"=")
            if key == b"out_time_us" and value.lstrip(b"-").isdigit():
                progress(max(0, int(value)) / 1_000_000)
        return b""

    async def communicate():
        if progress is None:
            return await process.communicate()
        output, error, _ = await asyncio.gather(read_progress(), process.stderr.read(), process.wait())
        return output, error

    try:
        output, error = await asyncio.wait_for(communicate(), timeout)
    except (asyncio.CancelledError, asyncio.TimeoutError):
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        await process.communicate()
        raise
    if process.returncode:
        message = error.decode("utf-8", errors="replace").strip()
        if not message and os.name == "nt" and process.returncode & 0xFFFFFFFF == 0xC000013A:
            message = "Windows interrupted this media process (STATUS_CONTROL_C_EXIT)"
        raise RuntimeError(f"{tool.stem} exit {process.returncode}: {message[-3000:]}")
    return output


ORIENT = {"zh": {"portrait": "竖屏", "landscape": "横屏", "square": "方形"},
          "en": {"portrait": "Portrait", "landscape": "Landscape", "square": "Square"}}


def _rate(value) -> float | None:
    try:
        num, _, den = str(value).partition("/")
        rate = float(num) / float(den or 1)
        return round(rate, 3) if 0 < rate < 1000 else None
    except (ValueError, ZeroDivisionError):
        return None


def _rotation(stream: dict) -> int:
    for item in stream.get("side_data_list", []) or []:
        if "rotation" in item:
            try:
                return int(float(item["rotation"])) % 360
            except (TypeError, ValueError):
                pass
    try:
        return int(stream.get("tags", {}).get("rotate", 0)) % 360
    except (TypeError, ValueError):
        return 0


async def probe(video: Path, ffprobe: Path, lang: str = "zh") -> tuple[dict, bool, datetime | None]:
    payload = json.loads(await media_command(
        ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", video, timeout=60))
    streams = payload.get("streams", [])
    picture = next((s for s in streams if s.get("codec_type") == "video"
                    and not s.get("disposition", {}).get("attached_pic")), None)
    if picture is None or not picture.get("width") or not picture.get("height"):
        raise ValueError("找不到有效视频轨 / no video track")
    container = payload.get("format", {})
    for source in (picture, container):
        try:
            duration = float(source.get("duration"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(duration) and duration > 0:
            break
    else:
        raise ValueError("ffprobe 未提供有效时长 / no duration")
    ftags = {k.lower(): v for k, v in container.get("tags", {}).items()}
    ptags = {k.lower(): v for k, v in picture.get("tags", {}).items()}
    created = parse_creation_time(ftags.get("com.apple.quicktime.creationdate")) or \
        parse_creation_time(ftags.get("creation_time")) or parse_creation_time(ptags.get("creation_time"))
    width, height = int(picture["width"]), int(picture["height"])
    if _rotation(picture) in (90, 270):
        width, height = height, width
    orient = "square" if abs(width - height) <= min(width, height) * 0.05 else ("portrait" if height > width else "landscape")
    transfer, primaries = picture.get("color_transfer", ""), picture.get("color_primaries", "")
    color = {"arib-std-b67": "HDR HLG", "smpte2084": "HDR PQ"}.get(transfer) or ("BT.2020" if primaries == "bt2020" else "SDR")
    make = ftags.get("com.apple.quicktime.make") or ftags.get("make") or ""
    model = ftags.get("com.apple.quicktime.model") or ftags.get("model") or ""
    camera = " ".join(dict.fromkeys(x for x in (make, model) if x)).strip()
    if not camera:
        hint = " ".join(str(v) for v in (ftags.get("encoder", ""), ptags.get("handler_name", ""), ftags.get("major_brand", "")))
        for brand in ("DJI", "GoPro", "Insta360", "Sony", "Canon", "Panasonic", "FUJIFILM", "Nikon", "Blackmagic"):
            if brand.lower() in hint.lower():
                camera = brand
                break
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    try:
        bitrate = round(float(container.get("bit_rate")) / 1e6, 2)
    except (TypeError, ValueError):
        bitrate = ""
    row = {
        "duration_sec": round(duration, 3), "orientation": ORIENT[lang][orient],
        "resolution": f"{width}x{height}", "fps": _rate(picture.get("avg_frame_rate")) or _rate(picture.get("r_frame_rate")) or "",
        "video_codec": picture.get("codec_name", ""), "bitrate_mbps": bitrate, "color": color, "camera": camera,
        "timecode": ftags.get("timecode") or ptags.get("timecode") or "",
        "audio_channels": audio.get("channels", "") if audio else 0,
        "gps": next((tags[key] for tags in (ftags, ptags)
                     for key in ("com.apple.quicktime.location.iso6709", "location", "location-eng")
                     if tags.get(key)), ""),
        "location_name": next((tags[key] for tags in (ftags, ptags)
                               for key in ("com.apple.quicktime.location.name", "location_name")
                               if tags.get(key)), ""),
        "file_size_mb": round(video.stat().st_size / 1_000_000, 3),
    }
    if created:
        row["shoot_time"] = created.strftime("%H:%M:%S")
    return row, audio is not None, created


async def preview_proxy(video, meta, has_audio, ffmpeg, ffprobe, proxy, *, lite, frame_interval, progress):
    """Try a camera preview only when it matches the original clip."""
    for suffix in (".LRF", ".lrf"):
        preview = video.with_suffix(suffix)
        if not preview.is_file():
            continue
        try:
            info, preview_audio, _ = await probe(preview, ffprobe)
            width, height = map(int, info["resolution"].split("x"))
            source_w, source_h = map(int, meta["resolution"].split("x"))
            if (preview_audio != has_audio or info["audio_channels"] != meta["audio_channels"]
                    or abs(info["duration_sec"] - meta["duration_sec"]) > 0.25
                    or abs((width / height) / (source_w / source_h) - 1) > 0.02
                    or min(width, height) < (240 if lite else 360)
                    or info["file_size_mb"] >= meta["file_size_mb"]):
                return False
            await make_proxy(ffmpeg, preview, proxy, lite=lite, frame_interval=frame_interval,
                             progress=progress)
            return await proxy_has_coverage(ffprobe, proxy, meta["duration_sec"], has_audio, frame_interval)
        except (OSError, RuntimeError, ValueError, KeyError, TimeoutError):
            return False
    return False


async def dense_keyframes(ffprobe: Path, source: Path, duration: float, interval: float) -> bool:
    """Sample the start, middle and end before using the keyframe decoder."""
    for start in (0, duration / 2 - 3, duration - 7):
        raw = await media_command(
            ffprobe, "-v", "error", "-select_streams", "V:0",
            "-read_intervals", f"{start:.3f}%+6", "-show_packets",
            "-show_entries", "packet=pts_time,flags", "-of", "json", source, timeout=8,
        )
        timestamps = sorted({
            float(packet["pts_time"]) for packet in json.loads(raw).get("packets", [])
            if "K" in packet.get("flags", "") and packet.get("pts_time") not in (None, "N/A")
        })
        if len(timestamps) < 3 or timestamps[-1] - timestamps[0] < 3:
            return False
        if any(b - a > interval for a, b in zip(timestamps, timestamps[1:])):
            return False
    return True


async def proxy_has_coverage(ffprobe: Path, proxy: Path, duration: float, has_audio: bool,
                             frame_interval=None) -> bool:
    raw = await media_command(
        ffprobe, "-v", "error", "-show_entries", "stream=codec_type,duration",
        "-of", "json", proxy, timeout=10,
    )
    lengths = {s["codec_type"]: float(s["duration"]) for s in json.loads(raw)["streams"]}
    return lengths.get("video", 0) >= duration - max(3, frame_interval or 0) and (
        not has_audio or lengths.get("audio", 0) >= duration - 3
    )


async def make_proxy(ffmpeg: Path, source: Path, target: Path, *, progress=None, lite=False,
                     keyframes=False, seekable=False, frame_interval=None, hardware=None):
    frame_rate = f"1/{frame_interval}" if frame_interval else ("0.5" if lite else "1")
    height = 240 if lite else 360
    decoder = ("-hwaccel", hardware) if hardware else ()
    if hardware == "cuda":
        decoder += ("-hwaccel_output_format", "cuda")
    if keyframes:
        decoder += ("-skip_frame", "nokey")
    scale = (f"scale_cuda=-2:{height}:format=nv12,hwdownload,format=nv12"
             if hardware == "cuda" else f"scale=-2:{height}")
    await media_command(
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        *decoder, "-i", source,
        "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
        "-vf", f"fps={frame_rate},{scale}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "32", "-preset", "ultrafast", "-threads:v", "2",
        *(("-g", "8") if seekable else ()),
        "-c:a", "aac", "-ac", "1", "-ar", "16000", "-b:a", "32k",
        "-movflags", "+faststart", target, progress=progress)


def thumb_dir(csv_path: Path) -> Path:
    return csv_path.with_name(csv_path.stem + ".thumbs")


def thumb_path(csv_path: Path, video_key: str) -> Path:
    digest = hashlib.sha1(video_key.encode("utf-8")).hexdigest()[:20]
    return thumb_dir(csv_path) / f"{digest}.jpg"


def subs_path(csv_path: Path, video_key: str) -> Path:
    """Timed transcript (SRT) of a clip, kept with the table's preview pictures."""
    return thumb_path(csv_path, video_key).with_suffix(".srt")


def srt_text(segments: list) -> str:
    def stamp(t):
        ms = int(round(max(0.0, float(t)) * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    blocks = []
    for n, (start, end, text) in enumerate(segments, 1):
        end = max(float(end), float(start) + 0.3)
        blocks.append(f"{n}\n{stamp(start)} --> {stamp(end)}\n{text.strip()}\n")
    return "\n".join(blocks)


async def make_thumbnail(ffmpeg: Path, source: Path, duration: float, target: Path, *, at=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    await media_command(
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-ss", f"{duration / 3 if at is None else at:.3f}", "-i", source, "-frames:v", "1",
        "-vf", "scale=480:-2", "-q:v", "5", target, timeout=60)


def frame_path(cover: Path, index: int) -> Path:
    return cover if index == 1 else cover.with_name(f"{cover.stem}-{index}.jpg")


async def preview_frames(ffmpeg, source, duration, cover, interval):
    stamps = [math.floor(duration * fraction / interval) * interval for fraction in (0.1, 0.5, 0.9)]
    for i, stamp in enumerate(stamps):
        await make_thumbnail(ffmpeg, source, duration, frame_path(cover, i), at=stamp)
    return json.dumps(stamps)


async def cut(ffmpeg: Path, proxy: Path, start: float, seconds: float, *, picture: Path,
              audio: Path | None = None, keep_audio_in_picture: bool = False):
    args = ["-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{start:.3f}", "-i", proxy,
            "-t", f"{seconds:.3f}", "-map", "0:v:0"]
    if keep_audio_in_picture:
        args += ["-map", "0:a:0?", "-c:a", "aac", "-ac", "1", "-ar", "16000", "-b:a", "32k"]
    else:
        args += ["-an"]
    args += ["-c:v", "libx264", "-crf", "32", "-preset", "ultrafast", "-threads:v", "2", picture]
    if audio is not None:
        args += ["-t", f"{seconds:.3f}", "-map", "0:a:0", "-c:a", "aac", "-ac", "1", "-ar", "16000",
                 "-b:a", "32k", audio]
    await media_command(ffmpeg, *args)


async def sample_audio(ffmpeg: Path, proxy: Path, target: Path, start: float, end: float):
    """Collect short sound samples from the start, middle and end of a long clip."""
    length = min(AUDIO_SAMPLE_SECONDS, (end - start) / 3)
    starts = (start, (start + end - length) / 2, end - length)
    filters = [
        f"[0:a:0]atrim=start={offset:.3f}:duration={length:.3f},asetpts=PTS-STARTPTS[a{index}]"
        for index, offset in enumerate(starts)
    ]
    filters.append("[a0][a1][a2]concat=n=3:v=0:a=1[out]")
    await media_command(ffmpeg, "-v", "error", "-nostdin", "-y", "-i", proxy,
                        "-filter_complex", ";".join(filters), "-map", "[out]",
                        "-c:a", "aac", "-ac", "1", "-ar", "16000", "-b:a", "32k", target)
    return length * len(starts)

# ---------------------------------------------------------------- Gemini Decisions

def status_of(exc) -> int | None:
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return status if isinstance(status, int) else None


async def call_with_retry(operation, semaphore: asyncio.Semaphore, on_wait=None):
    for attempt in range(MAX_RETRIES + 1):
        try:
            async with semaphore:
                return await operation()
        except Exception as exc:
            status = status_of(exc)
            retryable = status is not None and (status == 429 or 500 <= status < 600)
            if not retryable or attempt == MAX_RETRIES:
                raise
            delay = (8 if status == 429 else 2) * 2 ** attempt + random.uniform(0, 0.8)
            if on_wait:
                on_wait(status, delay)
            await asyncio.sleep(delay)


def is_context_limit(exc: Exception) -> bool:
    message = str(exc).casefold()
    return status_of(exc) == 400 and "token" in message and ("exceed" in message or "too many" in message)


def number(value, low: float, high: float, field: str) -> float:
    if not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"Decisions 响应缺少有效的 {field}")
    return float(value)


class Decider:
    """Sends media to Gemini Decisions and returns raw per-question answers."""

    def __init__(self, client, model, api_slots, announce, report_error, on_wait):
        self.client, self.model, self.api_slots = client, model, api_slots
        self.announce, self.report_error, self.on_wait = announce, report_error, on_wait
        self.reservations = deque()
        self.budget_lock = asyncio.Lock()
        self.reported_input_tokens = 0
        self.usage_responses = 0

    async def reserve(self, tokens: int):
        if tokens > DECISION_TOKEN_BUDGET:
            raise ValueError(f"单次请求预计 {tokens:,} tokens，超出免费模式预算，请缩小分析区间。")
        loop = asyncio.get_running_loop()
        while True:
            async with self.budget_lock:
                now = loop.time()
                while self.reservations and now - self.reservations[0][0] >= 60:
                    self.reservations.popleft()
                used = sum(cost for _, cost in self.reservations)
                if used + tokens <= DECISION_TOKEN_BUDGET and len(self.reservations) < DECISION_REQUEST_BUDGET:
                    self.reservations.append((now, tokens))
                    return
                delay = max(0.05, 60 - (now - self.reservations[0][0]))
            if self.on_wait:
                self.on_wait(None, delay)
            await asyncio.sleep(delay)

    async def ask(self, path: Path, media: dict, questions: dict, extra_text: str = "", on_stage=None,
                  *, seconds: float, has_audio: bool = False) -> dict:
        uploaded = None
        media = dict(media)
        try:
            if path.stat().st_size <= INLINE_LIMIT:
                media["data"] = base64.b64encode(path.read_bytes()).decode("ascii")
            else:
                if on_stage:
                    on_stage("upload")
                uploaded = await call_with_retry(lambda: self.client.files.upload(
                    file=path, config={"mime_type": media["mime_type"], "display_name": path.name}),
                    self.api_slots, self.on_wait)
                deadline = asyncio.get_running_loop().time() + 600
                remote = uploaded
                while remote.state == "PROCESSING":
                    if asyncio.get_running_loop().time() >= deadline:
                        raise TimeoutError("Gemini Files API 处理超过 10 分钟")
                    await asyncio.sleep(2)
                    remote = await call_with_retry(lambda: self.client.files.get(name=uploaded.name),
                                                   self.api_slots, self.on_wait)
                if remote.state != "ACTIVE" or not remote.uri:
                    raise RuntimeError(f"Gemini Files API 状态异常：{remote.state}")
                media["uri"] = remote.uri
            blocks = [media] + ([{"type": "text", "text": extra_text}] if extra_text else [])
            if on_stage:
                on_stage("analyze")
            self.announce()
            video_fps = media.get("processing", {}).get("fps", 1) if media["type"] == "video" else 0
            audio_rate = 36 if has_audio or media["type"] == "audio" else 0
            text_bytes = len(extra_text.encode("utf-8")) + len(json.dumps(questions, ensure_ascii=False).encode("utf-8"))
            tokens = math.ceil(seconds * (80 * video_fps + audio_rate) + text_bytes + 256)

            async def request():
                await self.reserve(tokens)
                return await self.client.decisions.create(model=self.model, input=blocks, questions=questions)

            result = await call_with_retry(request, self.api_slots, self.on_wait)
            reported = getattr(getattr(result, "usage", None), "total_input_tokens", None)
            if isinstance(reported, int):
                self.reported_input_tokens += reported
                self.usage_responses += 1
            return dict(result.answers or {})
        finally:
            if uploaded and uploaded.name:
                try:
                    await call_with_retry(lambda: self.client.files.delete(name=uploaded.name), self.api_slots)
                except Exception as exc:
                    self.report_error(RuntimeError(f"无法删除 Gemini 临时文件 {uploaded.name}：{exc}"))


def parse_answers(profile: dict, answers: dict) -> dict:
    """Turn SDK answer objects into {qid: {kind, value, p, conf}}."""
    parsed = {}
    for q in profile["questions"]:
        answer = answers.get(q["id"])
        if answer is None:
            continue
        conf = number(answer.confidence, 0, 1, f"{q['id']}.confidence")
        if q["type"] == "yes_no":
            p = number(answer.noul, 0, 1, f"{q['id']}.noul")
            parsed[q["id"]] = {"p": p, "conf": conf}
        elif q["type"] == "choice":
            if answer.choice not in q["options"]:
                raise ValueError(f"Decisions 返回了未知选项 {q['id']}={answer.choice}")
            parsed[q["id"]] = {"choice": answer.choice, "conf": conf}
        else:
            top = len(q["levels"]) - 1
            parsed[q["id"]] = {"score": number(answer.score, 0, top, f"{q['id']}.score"), "conf": conf}
    return parsed


def combine(profile: dict, parts: list[tuple[float, float, dict]], timeline: bool) -> dict:
    """Merge window answers. parts: (start, end, parsed). Timeline mode keeps where things happen."""
    if len(parts) == 1 and not timeline:
        return parts[0][2]
    merged = {}
    total = sum(end - start for start, end, _ in parts) or 1.0
    for q in profile["questions"]:
        rows = [(start, end, data[q["id"]]) for start, end, data in parts if q["id"] in data]
        if not rows:
            continue
        if q["type"] == "yes_no":
            if timeline:
                best = max(rows, key=lambda r: r[2]["p"])
                ranges = [(s, e) for s, e, a in rows if a["p"] >= q["threshold"]]
                merged[q["id"]] = {"p": best[2]["p"], "conf": best[2]["conf"], "times": merge_ranges(ranges)}
                if q["role"] == "junk":
                    # the clip is unusable only when most of it is; the ranges say which parts
                    share = sum(e - s for s, e in ranges) / total
                    merged[q["id"]]["p"] = max(share, min(a["p"] for _, _, a in rows))
                    merged["__usable"] = merge_ranges([(s, e) for s, e, a in rows if a["p"] < q["threshold"]])
            else:
                merged[q["id"]] = {
                    "p": sum((e - s) * a["p"] for s, e, a in rows) / total,
                    "conf": sum((e - s) * a["conf"] for s, e, a in rows) / total}
        elif q["type"] == "choice":
            votes, support = {}, {}
            for s, e, a in rows:
                votes[a["choice"]] = votes.get(a["choice"], 0) + (e - s)
                support[a["choice"]] = support.get(a["choice"], 0) + (e - s) * a["conf"]
            winner = max(votes, key=lambda c: (votes[c], support[c]))
            merged[q["id"]] = {"choice": winner, "conf": support[winner] / total}
        else:
            merged[q["id"]] = {"score": sum((e - s) * a["score"] for s, e, a in rows) / total,
                               "conf": sum((e - s) * a["conf"] for s, e, a in rows) / total}
            if timeline and "__highlight" not in merged:
                line = q["highlight_at"] - 1
                merged["__highlight"] = merge_ranges([(s, e) for s, e, a in rows if a["score"] >= line])
    return merged


def merge_ranges(ranges):
    out = []
    for start, end in sorted(ranges):
        if out and start <= out[-1][1] + 0.5:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def clock(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_times(ranges) -> str:
    return "; ".join(f"{clock(s)}-{clock(e)}" for s, e in ranges)


def parse_times(value: str):
    out = []
    for part in (value or "").split(";"):
        part = part.strip()
        if "-" not in part:
            continue
        a, b = part.split("-", 1)
        try:
            out.append((_seconds(a), _seconds(b)))
        except ValueError:
            continue
    return out


def _seconds(value: str) -> float:
    total = 0.0
    for piece in value.strip().split(":"):
        total = total * 60 + float(piece)
    return total


async def decide(profile, decider: Decider, proxy: Path, duration: float, has_audio: bool, ffmpeg: Path,
                 media_slots: asyncio.Semaphore, lang: str, notify, on_stage=None, *, depth="standard",
                 context: str = "", frame_interval=None, transcript: str = "") -> dict:
    video_media = {"type": "video", "mime_type": "video/mp4", "resolution": "low"}
    if frame_interval:
        video_media["processing"] = {"type": "static", "fps": 1 / frame_interval}
    elif depth == "lite":
        video_media["processing"] = {"type": "static", "fps": 0.5}
    active = active_questions(profile, depth)
    all_questions = decision_questions(profile, lang, active)
    note = ""
    if context:
        note = ("参考脚本 / 提示词（判断“是否与脚本或提示词一致”时使用）：\n" if lang == "zh" else
                "Reference script / prompt (use it for questions about matching the script or prompt):\n") + context
    window = profile["timeline_seconds"] if depth != "lite" else 0
    if depth == "deep" and not window:
        window = DEEP_WINDOW_SECONDS
    if depth == "deep" and duration > FULL_FRAME_SECONDS:
        window = max(window, duration / MAX_TIMELINE_WINDOWS)

    if window and (duration > window * 1.2 or duration > COMBINED_MEDIA_SECONDS):
        proposed = max(1, math.ceil(duration / window))
        count = max(min(proposed, MAX_TIMELINE_WINDOWS), math.ceil(duration / COMBINED_MEDIA_SECONDS))
        if count < proposed:
            notify(f"素材较长，分段调整为约 {duration / count:.0f} 秒一段" if lang == "zh" else
                   f"Long clip: segments widened to about {duration / count:.0f} s")
        bounds = [(duration * i / count, duration * (i + 1) / count) for i in range(count)]
        workdir = Path(tempfile.mkdtemp(prefix="win-", dir=proxy.parent))
        done = [0]

        async def one(index, start, end):
            piece = workdir / f"w{index}.mp4"
            async with media_slots:
                await cut(ffmpeg, proxy, start, end - start, picture=piece, keep_audio_in_picture=True)
            answers = await decider.ask(piece, video_media, all_questions, note,
                                        seconds=end - start, has_audio=has_audio)
            piece.unlink(missing_ok=True)
            done[0] += 1
            if on_stage:
                on_stage("timeline", done[0] / count)
            return (start, end, parse_answers(profile, answers))

        try:
            if on_stage:
                on_stage("timeline", 0)
            parts = await asyncio.gather(*(one(i, s, e) for i, (s, e) in enumerate(bounds)))
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        return combine(profile, list(parts), timeline=True)

    if duration <= COMBINED_MEDIA_SECONDS:
        try:
            answers = await decider.ask(proxy, video_media, all_questions, note, on_stage=on_stage,
                                        seconds=duration, has_audio=has_audio)
            parsed = parse_answers(profile, answers)
            if window or depth == "deep":  # one short clip still gets its ranges
                return combine(profile, [(0.0, duration, parsed)], timeline=True)
            return parsed
        except Exception as exc:
            if not is_context_limit(exc):
                raise
            notify("输入超出上限，拆开音轨和画面后重试" if lang == "zh" else "Input too large; splitting sound and picture")

    sound_ids = [q["id"] for q in profile["questions"] if q["scope"] == "audio" and q["id"] in active]
    picture_ids = [q["id"] for q in profile["questions"] if q["scope"] != "audio" and q["id"] in active]
    sound_questions = decision_questions(profile, lang, set(sound_ids))
    picture_questions = decision_questions(profile, lang, set(picture_ids))

    async def window_answers(start: float, end: float):
        try:
            with tempfile.TemporaryDirectory(prefix="tracks-", dir=proxy.parent) as name:
                picture = Path(name) / "picture.mp4"
                audio = Path(name) / "audio.m4a" if has_audio and sound_questions else None
                audio_seconds = end - start
                async with media_slots:
                    if on_stage:
                        on_stage("split", start / duration)
                    await cut(ffmpeg, proxy, start, end - start, picture=picture,
                              audio=None if frame_interval else audio)
                    if audio is not None and frame_interval:
                        audio_seconds = await sample_audio(ffmpeg, proxy, audio, start, end)
                sound, hint = {}, ""
                if audio is not None:
                    sound_note = note
                    if frame_interval:
                        sound_note += "\n" + ("仅根据实际音频样本判断收音和声音类型。" if lang == "zh" else
                                               "Judge sound quality and type from the audio excerpts.")
                    sound = await decider.ask(audio, {"type": "audio", "mime_type": "audio/m4a"},
                                              sound_questions, sound_note, seconds=audio_seconds)
                    parsed = parse_answers(profile, sound)
                    hint = "; ".join(f"{text(q['label'], lang)}: {describe(q, parsed[q['id']], lang)}"
                                     for q in profile["questions"] if q["id"] in parsed)
                image = {}
                if picture_questions:
                    media = {**video_media, "processing": {"type": "static", "fps": min(
                        SPARSE_FPS, 1 / frame_interval if frame_interval else SPARSE_FPS,
                    )}}
                    extra = (("独立音轨的判断：" if lang == "zh" else "Separate audio track: ") + hint) if hint else ""
                    excerpt = transcript_excerpt(transcript)
                    if excerpt:
                        excerpt = ("本机转写摘录：" if lang == "zh" else "Local transcript excerpts: ") + excerpt
                    image = await decider.ask(picture, media, picture_questions,
                                              "\n\n".join(x for x in (extra, note, excerpt) if x),
                                              seconds=end - start)
                return [(start, end, parse_answers(profile, {**sound, **image}))]
        except Exception as exc:
            if not is_context_limit(exc) or end - start <= MIN_WINDOW_SECONDS:
                raise
            middle = (start + end) / 2
            notify(f"输入超限，缩短 {start:.0f}–{end:.0f} 秒的区间后重试")
            return await window_answers(start, middle) + await window_answers(middle, end)

    count = math.ceil(duration / (SPARSE_WINDOW_SECONDS if frame_interval else 600))
    parts = []
    for index in range(count):
        parts += await window_answers(duration * index / count, duration * (index + 1) / count)
    return combine(profile, parts, timeline=False)


def describe(q: dict, answer: dict, lang: str) -> str:
    if q["type"] == "yes_no":
        return text(q["yes"] if answer["p"] >= q["threshold"] else q["no"], lang)
    if q["type"] == "choice":
        return text(q["options"][answer["choice"]]["label"], lang)
    return f"{1 + answer['score']:.1f}"


def fill_row(profile: dict, row: dict, answers: dict, lang: str, has_audio: bool):
    """Write parsed answers into CSV fields and compute flags / needs_review."""
    if "__usable" in answers:
        row["usable_ranges"] = format_times(answers["__usable"])
    if "__highlight" in answers:
        row["highlight_ranges"] = format_times(answers["__highlight"])
    for q in profile["questions"]:
        qid = q["id"]
        answer = answers.get(qid)
        if answer is None:
            continue
        if not has_audio and q["scope"] == "audio":
            if q["type"] == "choice" and (silent := option_by_tag(q, "silent")):
                answer = {"choice": silent, "conf": None}
            elif q["type"] == "yes_no":
                answer = {"p": 0.0, "conf": None}
        if answer is None:
            continue
        conf = answer.get("conf")
        row[f"{qid}_conf"] = "" if conf is None else round(conf, 4)
        if q["type"] == "yes_no":
            row[qid] = "TRUE" if answer["p"] >= q["threshold"] else "FALSE"
            row[f"{qid}_p"] = round(answer["p"], 4)
            if "times" in answer:
                row[f"{qid}_times"] = format_times(answer["times"])
        elif q["type"] == "choice":
            row[qid] = text(q["options"][answer["choice"]]["label"], lang)
        else:
            row[qid] = round(1 + answer["score"], 3)
    labels = []
    for key in ("sift_subject", "sift_action", "sift_setting"):
        a = answers.get(key, {})
        if a.get("choice") not in (None, "other") and a.get("conf", 0) >= 0.6:
            labels.append(row[key])
    row["shot_summary"] = ("，" if lang == "zh" else " · ").join(labels)
    refresh_status(profile, row, lang)


def refresh_status(profile: dict, row: dict, lang: str, reviewed_ids=()):
    lookup = label_lookup(profile)
    flags, review = [], []
    for q in profile["questions"]:
        qid = q["id"]
        value = str(row.get(qid, ""))
        if q["type"] == "yes_no" and q["flag"] and value == "TRUE":
            flags.append(text(q["label"], lang))
        if q["type"] == "choice" and lookup[qid].get(value) in q["flag_options"]:
            flags.append(value)
        conf = row.get(f"{qid}_conf")
        try:
            low = conf not in ("", None) and float(conf) < q["review_below"]
        except ValueError:
            low = False
        if low and qid not in reviewed_ids:
            review.append(qid)
    row["flags"] = "; ".join(dict.fromkeys(flags))
    row["needs_review"] = ";".join(review)


def short_clip_row(profile: dict, row: dict, lang: str):
    for q in profile["questions"]:
        if q["role"] == "junk" and q["type"] == "yes_no":
            row.update({q["id"]: "TRUE", f"{q['id']}_p": 1.0, f"{q['id']}_conf": ""})
        elif q["type"] == "choice" and (junk := option_by_tag(q, "junk")):
            row[q["id"]] = text(q["options"][junk]["label"], lang)
    row["note"] = "短于 %.0f 秒，跳过分析" % profile["min_seconds"] if lang == "zh" else \
        "Shorter than %.0f s, not analyzed" % profile["min_seconds"]
    refresh_status(profile, row, lang)


NO_SPEECH = "（未识别到语音）"


def speech_language(profile: dict, row: dict):
    """Return (has_speech, whisper_language, multilingual) for a clip that has an audio track.

    Speech counts as heard when an answered option is tagged speech or lang_*, or when the spoken-language question
    got any answer other than its "silent" option ("other language"). A clip is skipped only when the template asked
    about voices and the answers say there are none; if it never asked, the clip is transcribed."""
    lookup = label_lookup(profile)
    asked = has_speech = multilingual = False
    language = None
    for q in profile["questions"]:
        if q["type"] != "choice":
            continue
        option_tags = [o.get("tags", []) for o in q["options"].values()]
        is_language = any(t.startswith("lang_") for tags in option_tags for t in tags)
        if not is_language and not any("speech" in tags for tags in option_tags):
            continue
        option = lookup[q["id"]].get(str(row.get(q["id"], "")))
        if option is None:
            continue
        asked = True
        tags = q["options"][option].get("tags", [])
        has_speech |= "speech" in tags or (is_language and "silent" not in tags)
        for tag in tags:
            if tag.startswith("lang_"):
                code = tag[5:]
                multilingual |= code == "mixed"
                language = None if code == "mixed" else code
    if not asked:
        return True, None, True
    return has_speech, language, multilingual


def transcript_excerpt(transcript: str) -> str:
    raw = transcript.encode("utf-8")
    if len(raw) <= 6_000:
        return transcript
    middle = len(raw) // 2
    return "\n…\n".join(part.decode("utf-8", errors="ignore") for part in
                         (raw[:2000], raw[middle-1000:middle+1000], raw[-2000:]))


def _has_onnxruntime() -> bool:
    """faster-whisper's VAD filter needs onnxruntime, which has no wheels for every Python version."""
    import importlib.util
    return importlib.util.find_spec("onnxruntime") is not None


WHISPER_WORKER = r'''
import json, sys
out, sys.stdout = sys.stdout, sys.stderr
try:  # faster-whisper <= 1.2 passes metadata_errors=, which PyAV 15+ no longer accepts
    import av
    _av_open = av.open

    def _open(*args, **kwargs):
        try:
            return _av_open(*args, **kwargs)
        except TypeError:
            if kwargs.pop("metadata_errors", None) is None:
                raise
            return _av_open(*args, **kwargs)

    av.open = _open
except Exception:
    pass
from faster_whisper import WhisperModel
try:
    import onnxruntime  # noqa: F401
    vad = True
except Exception:
    vad = False
device = "cpu"
try:
    from ctranslate2 import get_cuda_device_count
    if get_cuda_device_count() > 0:
        device = "cuda"
except Exception:
    pass
model = None
for line in sys.stdin:
    req = json.loads(line)
    try:
        for attempt in (0, 1):
            try:
                if model is None:
                    model = WhisperModel("small", device=device, compute_type="float16" if device == "cuda" else "int8")
                segments, _ = model.transcribe(req["path"], task="transcribe", language=req.get("language"),
                                               multilingual=bool(req.get("multilingual")), vad_filter=vad)
                parts = [[round(s.start, 2), round(s.end, 2), t] for s in segments if (t := s.text.strip())]
                text = " ".join(p[2] for p in parts)
                break
            except RuntimeError:
                if device == "cpu" or attempt:
                    raise
                model, device = None, "cpu"
        res = {"ok": True, "text": text, "segments": parts, "device": device}
    except Exception as exc:
        res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    out.write(json.dumps(res, ensure_ascii=False) + "\n")
    out.flush()
'''


def _python_candidates() -> list[str]:
    """Python interpreters on this computer that might have faster-whisper (the packaged app has its own Python)."""
    seen, out = set(), []

    def add(path):
        if path and str(path) not in seen and Path(path).is_file():
            seen.add(str(path))
            out.append(str(path))

    add(os.environ.get("SIFT_WHISPER_PYTHON"))
    for folder in (APP_DIR, HERE, APP_DIR.parent, HERE.parent):
        for venv in ("whisper-venv", ".venv", "venv"):
            add(folder / venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python3"))
    home = Path.home()
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        for pattern in ("Python/pythoncore-*/python.exe", "Programs/Python/Python3*/python.exe"):
            for exe in sorted(local.glob(pattern), reverse=True):
                add(exe)
        for exe in sorted(Path("C:/").glob("Python3*/python.exe"), reverse=True):
            add(exe)
        for root in (home / "miniconda3", home / "anaconda3", local / "miniconda3", local / "anaconda3"):
            add(root / "python.exe")
        for name in ("python.exe", "python3.exe"):
            found = shutil.which(name)
            if found and "WindowsApps" not in found:
                add(found)
    else:
        for exe in ("/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"):
            add(exe)
        for exe in sorted(Path("/Library/Frameworks/Python.framework/Versions").glob("*/bin/python3"), reverse=True):
            add(exe)
        for root in (home / "miniconda3", home / "anaconda3", home / "miniforge3"):
            add(root / "bin" / "python3")
        add(shutil.which("python3"))
    return out


_EXTERNAL_PYTHON: list = []


def whisper_python() -> str | None:
    """A Python on this computer that can import faster_whisper (checked once, remembered in the user folder)."""
    import time as _time
    if _EXTERNAL_PYTHON and (_EXTERNAL_PYTHON[0] or _time.monotonic() - _EXTERNAL_PYTHON[1] < 300):
        return _EXTERNAL_PYTHON[0]  # a miss is re-checked after 5 minutes, so a fresh install is picked up
    _EXTERNAL_PYTHON.clear()
    memo = USER_HOME / "whisper.json"
    try:
        known = json.loads(memo.read_text(encoding="utf-8")).get("python")
    except (OSError, ValueError):
        known = None
    candidates = _python_candidates()
    if known and Path(known).is_file():
        candidates.insert(0, known)
    found = None
    for exe in dict.fromkeys(candidates):
        if not getattr(sys, "frozen", False) and Path(exe).absolute() == Path(sys.executable).absolute():
            continue
        try:
            ok = subprocess.run([exe, "-c", "import faster_whisper"], capture_output=True, timeout=40,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if ok:
            found = exe
            break
    _EXTERNAL_PYTHON.extend([found, _time.monotonic()])
    try:
        USER_HOME.mkdir(parents=True, exist_ok=True)
        memo.write_text(json.dumps({"python": found}), encoding="utf-8")
    except OSError:
        pass
    return found


class Whisper:
    def __init__(self, notify):
        self.lock = asyncio.Lock()
        self.model = None
        self.device = "cpu"
        self.notify = notify
        self.worker = None
        self.external = None if _whisper_in_process() else whisper_python()

    def close(self):
        if self.worker:
            try:
                self.worker.stdin.close()
                self.worker.wait(timeout=10)
            except Exception:
                self.worker.kill()
            self.worker = None

    def _external_sync(self, proxy: Path, language, multilingual) -> str:
        if self.worker is None or self.worker.poll() is not None:
            self.notify(f"语音转写使用本机 Python：{self.external}")
            self.worker = subprocess.Popen(
                [self.external, "-u", "-c", WHISPER_WORKER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        request = {"path": str(proxy), "language": language, "multilingual": bool(multilingual)}
        self.worker.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
        self.worker.stdin.flush()
        line = self.worker.stdout.readline()
        if not line:
            self.worker = None
            raise RuntimeError("本机 faster-whisper 意外退出")
        reply = json.loads(line)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error") or "转写失败")
        return reply.get("text", ""), reply.get("segments") or []

    def transcribe_sync(self, proxy: Path, language, multilingual) -> tuple[str, list]:
        """Text plus timed segments [[start, end, text], ...] (seconds from the start of the clip)."""
        if self.external:
            return self._external_sync(proxy, language, multilingual)
        from faster_whisper import WhisperModel
        if self.model is None:
            try:
                from ctranslate2 import get_cuda_device_count
                if get_cuda_device_count() > 0:
                    self.device = "cuda"
            except Exception:
                self.device = "cpu"
        while True:
            try:
                if self.model is None:
                    compute = "float16" if self.device == "cuda" else "int8"
                    self.model = WhisperModel("small", device=self.device, compute_type=compute)
                segments, _ = self.model.transcribe(str(proxy), task="transcribe", language=language,
                                                    multilingual=multilingual, vad_filter=_has_onnxruntime())
                parts = [[round(x.start, 2), round(x.end, 2), t] for x in segments if (t := x.text.strip())]
                return " ".join(p[2] for p in parts), parts
            except RuntimeError as exc:
                if self.device == "cpu":
                    raise
                self.model, self.device = None, "cpu"
                self.notify(f"Whisper GPU 失败，改用 CPU：{exc}")

    async def transcribe(self, proxy: Path, language, multilingual) -> tuple[str, list]:
        async with self.lock:
            task = asyncio.create_task(asyncio.to_thread(self.transcribe_sync, proxy, language, multilingual))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await asyncio.gather(task, return_exceptions=True)
                raise


def _whisper_in_process() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("faster_whisper") is not None
    except Exception:
        return False


def whisper_available() -> bool:
    """faster-whisper in Sift's own Python, or in another Python installed on this computer."""
    return _whisper_in_process() or whisper_python() is not None


# ---------------------------------------------------------------- CSV

def csv_bytes(values) -> bytes:
    record = io.StringIO(newline="")
    csv.writer(record, quoting=csv.QUOTE_ALL).writerow(values)
    return record.getvalue().encode("utf-8")


class Catalog:
    def __init__(self, stream, columns: tuple):
        self.stream = stream
        self.columns = columns
        self.done = set()
        self.fingerprints = {}
        self.migrated = False
        self.load()

    def write(self, data: bytes):
        self.stream.write(data)
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def load(self):
        self.stream.seek(0, os.SEEK_END)
        size = self.stream.tell()
        if not size:
            self.write(codecs.BOM_UTF8 + csv_bytes(self.columns))
            return
        self.stream.seek(0)
        csv.field_size_limit(max(csv.field_size_limit(), 16 * 1024 * 1024))

        def lines():
            first = True
            while line := self.stream.readline():
                yield line.decode("utf-8-sig" if first else "utf-8")
                first = False

        reader = csv.reader(lines(), strict=True)
        try:
            existing = tuple(next(reader))
        except (StopIteration, UnicodeError, csv.Error) as exc:
            raise ValueError("已有 CSV 的表头无法读取") from exc
        if set(existing) < set(self.columns) and "file_path" in existing:
            self.migrate(existing)
            return self.load()
        if set(existing) != set(self.columns) or len(existing) != len(self.columns):
            raise ValueError("这个 CSV 是用别的场景模板生成的，请换一个新的 CSV 文件 / "
                             "This CSV was made with a different template; choose a new CSV")
        self.columns = existing
        key_index = self.columns.index("file_path")
        fp_index = self.columns.index("fingerprint")
        while (offset := self.stream.tell()) < size:
            try:
                values = next(reader)
                if len(values) != len(self.columns) or not values[key_index]:
                    raise ValueError("字段数或路径无效")
            except (ValueError, csv.Error) as exc:
                failed_at = self.stream.tell()
                self.stream.seek(-1, os.SEEK_END)
                if failed_at != size or self.stream.read(1) == b"\n":
                    raise ValueError(f"已有 CSV 无法解析，字节位置 {offset}：{exc}") from exc
                self.stream.truncate(offset)  # an interrupted append left a partial last record
                self.stream.seek(offset)
                self.write(b"")
                return
            self.done.add(path_key(Path(values[key_index])))
            if values[fp_index]:
                self.fingerprints.setdefault(values[fp_index], values[key_index])
        self.stream.seek(-1, os.SEEK_END)
        if self.stream.read(1) != b"\n":
            self.write(b"\r\n")

    def migrate(self, existing):
        """Add the columns of a newer Sift version to a table made by an older one, in place."""
        self.stream.seek(0)
        raw = self.stream.read().decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(raw, newline="")))
        self.stream.seek(0)
        self.stream.truncate()
        self.write(codecs.BOM_UTF8 + csv_bytes(self.columns))
        for row in rows:
            if row.get("file_path"):
                row.setdefault("file_name", Path(row["file_path"]).name)
                row.setdefault("source_folder", source_folder(row["file_path"]))
                self.write(csv_bytes(row.get(c) or "" for c in self.columns))
        self.migrated = True

    def rows(self) -> list[dict]:
        self.stream.seek(0)
        raw = self.stream.read().decode("utf-8-sig")
        self.stream.seek(0, os.SEEK_END)
        return [r for r in csv.DictReader(io.StringIO(raw, newline="")) if r.get("file_path")]

    def rewrite(self, rows: list[dict]):
        """Replace every record in place (the table stays locked by this run)."""
        data = codecs.BOM_UTF8 + csv_bytes(self.columns) + b"".join(
            csv_bytes(r.get(c) or "" for c in self.columns) for r in rows)
        self.stream.seek(0)
        self.stream.truncate()
        self.write(data)

    def append(self, row: dict):
        self.write(csv_bytes(row.get(field, "") for field in self.columns))
        self.done.add(Path(row["file_path"]))
        if row.get("fingerprint"):
            self.fingerprints.setdefault(row["fingerprint"], row["file_path"])


def lock_catalog(stream):
    try:
        if os.name == "nt":
            import msvcrt
            stream.seek(1 << 40)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        raise OSError("CSV 正被另一个 Sift 任务使用 / CSV is in use by another run") from exc


def read_catalog(path: Path) -> tuple[list[str], list[dict]]:
    csv.field_size_limit(max(csv.field_size_limit(), 16 * 1024 * 1024))
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "file_path" not in reader.fieldnames:
            raise ValueError("CSV 需要包含 file_path 列")
        return list(reader.fieldnames), [row for row in reader if row.get("file_path")]


def apply_review(path: Path, profile: dict, edits: dict, lang: str) -> int:
    """edits: {file_path: {qid: value}} where value is option id, True/False or score 1-n."""
    columns, rows = read_catalog(path)
    changed = 0
    for row in rows:
        edit = edits.get(row["file_path"])
        if not edit:
            continue
        for field in WORKFLOW_FIELDS:
            if field in edit:
                row[field] = str(edit[field] if edit[field] is not None else "")
        reviewed = set(filter(None, (row.get("reviewed") or "").split(";")))
        for q in profile["questions"]:
            if q["id"] not in edit:
                continue
            value = edit[q["id"]]
            if q["type"] == "yes_no":
                flag = bool(value)
                row[q["id"]] = "TRUE" if flag else "FALSE"
                row[f"{q['id']}_p"] = 1.0 if flag else 0.0
            elif q["type"] == "choice":
                if value not in q["options"]:
                    raise ValueError(f"未知选项 {value}")
                row[q["id"]] = text(q["options"][value]["label"], lang)
            else:
                row[q["id"]] = float(value)
            row[f"{q['id']}_conf"] = 1.0
            reviewed.add(q["id"])
        row["reviewed"] = ";".join(sorted(reviewed))
        if any(q["id"] in edit for q in profile["questions"]):
            refresh_status(profile, row, lang, reviewed)
        changed += 1
    write_catalog(path, columns, rows)
    return changed


def write_catalog(path: Path, columns, rows):
    temp = path.with_suffix(".csv.tmp")
    with temp.open("wb") as stream:
        stream.write(codecs.BOM_UTF8 + csv_bytes(columns))
        for row in rows:
            stream.write(csv_bytes(row.get(c, "") for c in columns))
    os.replace(temp, path)


def group_takes(path: Path, profile: dict, lang: str, gap_seconds: float = 180) -> int:
    """Group repeated takes: same folder, shot close together, same main answer. Marks the best one."""
    columns, rows = read_catalog(path)
    score_q = next((q for q in profile["questions"] if q["type"] == "score"), None)
    key_q = next((q for q in profile["questions"] if q["type"] == "choice" and q["scope"] != "audio"), None)
    junk_q = next((q for q in profile["questions"] if q["role"] == "junk"), None)

    def stamp(row):
        try:
            return datetime.fromisoformat(f"{row.get('shoot_date', '')}T{row.get('shoot_time') or '00:00:00'}").timestamp()
        except ValueError:
            return None

    for row in rows:
        row["take_group"], row["best_take"] = "", ""
    ordered = sorted((r for r in rows if not r.get("duplicate_of") and stamp(r) is not None),
                     key=lambda r: (str(Path(r["file_path"]).parent), stamp(r)))
    groups, current = [], []
    for row in ordered:
        if current:
            prev = current[-1]
            same = (Path(prev["file_path"]).parent == Path(row["file_path"]).parent
                    and stamp(row) - (stamp(prev) + float(prev.get("duration_sec") or 0)) <= gap_seconds
                    and (key_q is None or prev.get(key_q["id"]) == row.get(key_q["id"])))
            if not same:
                groups.append(current)
                current = []
        current.append(row)
    if current:
        groups.append(current)
    count = 0
    for group in (g for g in groups if len(g) > 1):
        count += 1
        name = f"T{count:03d}"
        for row in group:
            row["take_group"] = name

        def rank(r):
            junk = junk_q is not None and r.get(junk_q["id"]) == "TRUE"
            try:
                score = float(r.get(score_q["id"]) or 0) if score_q else 0
            except ValueError:
                score = 0
            return (not junk, score)

        best = max(group, key=rank)
        best["best_take"] = "TRUE"
        for row in group:
            if row is not best:
                row["best_take"] = "FALSE"
    write_catalog(path, columns, rows)
    return count


def detect_label_lang(profile: dict, rows: list[dict]) -> str:
    labels = {lang: {text(q["label"], lang) for q in profile["questions"]} for lang in LANGS}
    for row in rows[:200]:
        for flag in filter(None, (row.get("flags") or "").split("; ")):
            for lang in LANGS:
                if flag in labels[lang] and flag not in labels["zh" if lang == "en" else "en"]:
                    return lang
        if row.get("note"):
            return "en" if row["note"].startswith("Shorter") else "zh"
    for row in rows[:50]:
        for q in profile["questions"]:
            if q["type"] == "choice" and row.get(q["id"]):
                for lang in LANGS:
                    if any(text(o["label"], lang) == row[q["id"]] for o in q["options"].values()):
                        return lang
    return "zh"


# ---------------------------------------------------------------- run

LAST_SUMMARY: dict = {}


@dataclass
class Stats:
    scanned: int = 0
    existing: int = 0
    added: int = 0
    short: int = 0
    flagged: int = 0
    review: int = 0
    duplicates: int = 0
    errors: int = 0
    quota: int = 0


async def run_catalog(args, profile, client, tools, catalog: Catalog, api_key: str, on_event=None) -> int:
    from tqdm import tqdm
    lang = args.labels
    stats = Stats()
    error_log = args.output_csv.with_name(args.output_csv.stem + ".errors.log")
    api_slots = asyncio.Semaphore(args.concurrency)
    media_slots = asyncio.Semaphore(max(1, min(2, args.concurrency)))

    def emit(event, **data):
        if on_event:
            on_event(event, data)

    def scrub(message):
        return str(message).replace(api_key, "[API KEY]") if api_key else str(message)

    def notice(message):
        message = scrub(message)
        if on_event:
            emit("log", message=message)
        else:
            tqdm.write(message, file=sys.stderr if getattr(args, "json", False) else sys.stdout)

    def friendly(exc: Exception) -> str:
        raw = str(exc)
        zh = lang == "zh"
        if "moov atom not found" in raw or "Invalid data found" in raw or "no video track" in raw:
            return "文件损坏、没拍完或不是视频" if zh else "File is damaged, incomplete or not a video"
        if status_of(exc) in (401, 403) or "API key" in raw or "API_KEY" in raw:
            return "API Key 无效或没有权限" if zh else "API key is invalid or lacks access"
        if status_of(exc) == 429:
            return "免费额度用完或请求太快，稍后用同一个表格继续" if zh else "Quota reached; continue later with the same table"
        if isinstance(exc, PermissionError):
            return "没有读取权限" if zh else "No permission to read the file"
        return ""

    def log_error(path: Path, exc: Exception, stage: str):
        stats.errors += 1
        if status_of(exc) == 429:
            stats.quota += 1
        message = scrub(f"{type(exc).__name__}: {exc}")
        short = friendly(exc)
        record = {"time": datetime.now().astimezone().isoformat(), "file_path": str(path),
                  "stage": stage, "error": message}
        with error_log.open("a", encoding="utf-8", newline="\n") as log:
            print(json.dumps(record, ensure_ascii=False), file=log)
        line = f"[{stage}] {path.name} · {message.splitlines()[0][:300]}"
        if on_event:
            emit("log", message=line)
            emit("error", path=str(path), name=path.name, stage=stage, message=short or message.splitlines()[0][:200])
        else:
            tqdm.write(line, file=sys.stderr)

    def on_wait(status, delay):
        if status is None:
            notice(f"本地请求预算等待 {delay:.0f} 秒" if lang == "zh" else
                   f"Waiting {delay:.0f} s for local request budget")
        else:
            notice(f"接口限流或繁忙（{status}），{delay:.0f} 秒后重试" if lang == "zh" else
                   f"API busy or rate limited ({status}); retrying in {delay:.0f} s")
        emit("throttle", seconds=round(delay))

    announced = False

    def announce():
        nonlocal announced
        if not announced:
            notice(f"Gemini Decisions · {args.model}")
            announced = True

    whisper = None
    if args.whisper:
        if whisper_available():
            whisper = Whisper(notice)
        else:
            notice("没找到 faster-whisper（Sift 自带的和本机其他 Python 都没有），本次跳过转写。安装：pip install faster-whisper")

    speech_state = {"failures": 0, "told": False}

    async def safe_transcribe(proxy, language, multilingual, video_key: str | None = None) -> str:
        """A transcription problem never fails the clip: it is reported once, and after three failures in a row
        transcription is switched off for the rest of the run."""
        nonlocal whisper
        if whisper is None:
            return ""
        try:
            text, segments = await whisper.transcribe(proxy, language, multilingual)
            speech_state["failures"] = 0
            if video_key and segments:
                try:
                    target = subs_path(args.output_csv, video_key)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(srt_text(segments), encoding="utf-8")
                except OSError:
                    pass
            return text.strip() or NO_SPEECH  # marks the clip as done, so it is not transcribed again
        except Exception as exc:
            speech_state["failures"] += 1
            if not speech_state["told"]:
                notice(f"语音转写出错，这条先不带转写继续：{type(exc).__name__}: {exc}")
                speech_state["told"] = True
            if speech_state["failures"] >= 3:
                notice("语音转写连续失败 3 次，本次后面的素材不再转写。")
                whisper.close()
                whisper = None
            return ""

    async def backfill_transcripts():
        """Clips sifted earlier without transcription get their transcript now (needs audio and, if the template
        asked, a voice). Finished clips are otherwise skipped, so this is the only way to fill them in."""
        rows = catalog.rows()
        todo = []
        for row in rows:
            if row.get("duplicate_of") or str(row.get("audio_channels", "")).strip() in ("", "0"):
                continue
            has_text = bool(row.get("transcript"))
            if has_text and (row["transcript"] == NO_SPEECH or subs_path(args.output_csv, row["file_path"]).is_file()):
                continue  # done; a transcript without timing (older Sift) is redone once to get subtitles
            if not Path(row["file_path"]).is_file() or not speech_language(profile, row)[0]:
                continue
            todo.append(row)
        if not todo:
            return
        notice(f"给之前筛过的 {len(todo)} 条补上语音转写和字幕时间…")
        emit("stage", path="", name=f"补转写 {len(todo)} 条", stage="transcribe", fraction=None)
        filled = 0
        for row in todo:
            if whisper is None:
                break
            speech, language, multilingual = speech_language(profile, row)
            text = await safe_transcribe(Path(row["file_path"]), language, multilingual, row["file_path"])
            if text:
                row["transcript"] = text
                filled += 1
        if filled:
            catalog.rewrite(rows)
            notice(f"已补上 {filled} 条转写。")

    decider = Decider(client, args.model, api_slots, announce,
                      lambda exc: notice(str(exc)), on_wait)
    hardware = {"darwin": "videotoolbox", "win32": "cuda"}.get(sys.platform)
    if hardware == "cuda" and not shutil.which("nvidia-smi"):
        hardware = None
    if hardware:
        try:
            accelerators = await media_command(tools["ffmpeg"], "-hide_banner", "-hwaccels", timeout=5)
            if hardware.encode() not in accelerators.split():
                hardware = None
        except (OSError, RuntimeError, TimeoutError):
            hardware = None
    seen, seen_fp = set(catalog.done), dict(catalog.fingerprints)
    cataloged = {str(p) for p in catalog.done}
    total = 0

    async def candidates():
        nonlocal total
        emit("scan", scanned=0, existing=0)
        for video in scan_videos(args.input_dir, lambda exc: log_error(Path(exc.filename or args.input_dir), exc, "scan"),
                                 profile["exclude_folders"]):
            if stats.quota >= 2:  # the daily free quota is gone: stop asking, the table resumes next time
                notice("今天的免费额度看起来已经用完，已暂停。明天用同一个表格继续，会从断点接着跑。" if lang == "zh" else
                       "Today's free quota seems used up; paused. Continue tomorrow with the same table to resume.")
                emit("quota", errors=stats.errors)
                break
            stats.scanned += 1
            if on_event and stats.scanned % 50 == 0:
                emit("scan", scanned=stats.scanned, existing=stats.existing)
                await asyncio.sleep(0)
            try:
                key = path_key(video)
            except (OSError, RuntimeError) as exc:
                log_error(video, exc, "path")
                continue
            if key in seen:
                stats.existing += 1
                continue
            try:
                fp = await asyncio.to_thread(fingerprint, video)
            except OSError as exc:
                log_error(video, exc, "read")
                continue
            first = seen_fp.get(fp)
            if first and first in cataloged and not Path(first).exists():
                stats.existing += 1  # same file, moved or on another drive letter
                continue
            seen.add(key)
            seen_fp.setdefault(fp, str(key))
            total += 1
            emit("ready", scanned=stats.scanned, existing=stats.existing, total=total)
            yield video, fp, first or ""
            if args.limit and total >= args.limit:
                break

    analyzed_at = datetime.now().astimezone().isoformat(timespec="seconds")

    async def process(video: Path, fp: str, duplicate_of: str) -> dict:
        def stage(name, fraction=None):
            emit("stage", path=str(video), name=video.name, stage=name, fraction=fraction)

        stage("queue")
        async with media_slots:
            stage("probe")
            meta, has_audio, created = await probe(video, tools["ffprobe"], lang)
        stat = video.stat()
        modified = datetime.fromtimestamp(stat.st_mtime)
        row = {"file_path": str(path_key(video)), "profile": profile["id"], "depth": args.depth, "fingerprint": fp,
               "duplicate_of": duplicate_of, "batch_note": args.batch_note, "shoot_time": modified.strftime("%H:%M:%S"),
               **folder_fields(video, args.input_dir, created.date() if created else None, modified.date(), profile),
               **meta, "model": args.model, "template_version": profile["version"], "analyzed_at": analyzed_at}
        duration = meta["duration_sec"]
        thumbnail = thumb_path(args.output_csv, row["file_path"])
        if duplicate_of or duration < profile["min_seconds"]:
            try:
                async with media_slots:
                    await make_thumbnail(tools["ffmpeg"], video, duration, thumbnail)
            except (OSError, RuntimeError, TimeoutError):
                pass
        if duplicate_of:
            row["note"] = ("与另一条素材完全相同，未重复分析" if lang == "zh" else "Identical to another clip; not analyzed again")
            return row
        if duration < profile["min_seconds"]:
            short_clip_row(profile, row, lang)
            stats.short += 1
            return row
        context = ""
        if profile["context"] and (side := find_context(video)):
            context = read_context(side)
            row["context_file"] = side.name
        temporary = Path(tempfile.mkdtemp(prefix="sift-"))
        proxy = temporary / "proxy.mp4"
        try:
            async with media_slots:
                stage("encode", 0)
                lite = args.depth == "lite"
                seekable = args.depth == "deep" or (not lite and bool(profile["timeline_seconds"]))
                frame_interval = (30 if lite else 15) if duration >= 15 * 60 and not seekable else None
                if frame_interval:
                    notice(f"长片整理：每 {frame_interval} 秒取一帧，保留完整音轨" if lang == "zh" else
                           f"Long-clip cataloging: one frame every {frame_interval}s, with full audio")
                progress_update = (lambda s: stage("encode", min(s / duration, 1))) if on_event else None
                fast = False
                encode_start = asyncio.get_running_loop().time()
                if not seekable:
                    fast = await preview_proxy(video, meta, has_audio, tools["ffmpeg"], tools["ffprobe"],
                                               proxy, lite=lite, frame_interval=frame_interval, progress=progress_update)
                used_preview = fast
                if not fast and duration >= 20 and not seekable:
                    try:
                        fast = await dense_keyframes(tools["ffprobe"], video, duration, 2.05 if lite else 1.05)
                        if fast:
                            await make_proxy(tools["ffmpeg"], video, proxy, lite=lite,
                                             keyframes=True, progress=progress_update, frame_interval=frame_interval)
                            fast = await proxy_has_coverage(tools["ffprobe"], proxy, duration, has_audio, frame_interval)
                    except (OSError, RuntimeError, ValueError, KeyError, TimeoutError):
                        fast = False
                if used_preview:
                    notice(f"DJI LRF · {video.name}")
                elif fast:
                    notice("已使用关键帧快速代理" if lang == "zh" else "Used keyframe proxy encoding")
                else:
                    if hardware:
                        stage("encode", 0)
                        try:
                            await make_proxy(tools["ffmpeg"], video, proxy, lite=lite, seekable=seekable,
                                             progress=progress_update, frame_interval=frame_interval, hardware=hardware)
                            fast = await proxy_has_coverage(tools["ffprobe"], proxy, duration, has_audio, frame_interval)
                        except (OSError, RuntimeError, ValueError, KeyError, TimeoutError):
                            fast = False
                        if fast:
                            name = "VideoToolbox" if hardware == "videotoolbox" else "NVIDIA"
                            notice(f"已通过 {name} 生成代理" if lang == "zh" else f"Encoded proxy via {name}")
                if not fast:
                    stage("encode", 0)
                    await make_proxy(tools["ffmpeg"], video, proxy, lite=lite, seekable=seekable,
                                     progress=progress_update, frame_interval=frame_interval)
                encode_time = asyncio.get_running_loop().time() - encode_start
                notice(f"FFmpeg · {video.name} · {encode_time:.1f} s")
                try:
                    row["preview_times"] = await preview_frames(tools["ffmpeg"], proxy, duration, thumbnail,
                                                                 frame_interval or (2 if lite else 1))
                except (OSError, RuntimeError, TimeoutError):
                    pass
            local_transcript_attempted = bool(frame_interval and whisper is not None and has_audio and not lite)
            if local_transcript_attempted:
                stage("transcribe")
                row["transcript"] = await safe_transcribe(proxy, None, True, row["file_path"])
            answers = await decide(profile, decider, proxy, duration, has_audio, tools["ffmpeg"], media_slots,
                                   lang, notice, stage if on_event else None, depth=args.depth, context=context,
                                   frame_interval=frame_interval, transcript=row.get("transcript", ""))
            fill_row(profile, row, answers, lang, has_audio)
            if whisper is not None and has_audio and args.depth != "lite" and not local_transcript_attempted:
                speech, language, multilingual = speech_language(profile, row)
                if speech:
                    stage("transcribe")
                    row["transcript"] = await safe_transcribe(proxy, language, multilingual, row["file_path"])
            return row
        finally:
            shutil.rmtree(temporary, ignore_errors=True)

    started = asyncio.get_running_loop().time()
    with tqdm(total=None, desc="Sift", unit="clip", disable=bool(on_event)) as progress:
        processed = 0

        async def worker(video, fp, duplicate_of):
            nonlocal processed
            row = None
            if stats.quota >= 2:  # quota gone while this clip waited: leave it for the next run
                return
            try:
                row = await process(video, fp, duplicate_of)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log_error(video, exc, "process")
            else:
                catalog.append(row)
                stats.added += 1
                stats.flagged += bool(row.get("flags"))
                stats.review += bool(row.get("needs_review"))
                stats.duplicates += bool(row.get("duplicate_of"))
            processed += 1
            progress.update()
            emit("item_done", path=str(video), name=video.name, processed=processed,
                 elapsed=round(asyncio.get_running_loop().time() - started, 1),
                 clip_flags=(row or {}).get("flags", ""), clip_review=bool((row or {}).get("needs_review")),
                 ok=row is not None, **vars(stats))

        tasks = set()
        try:
            async for item in candidates():
                tasks.add(asyncio.create_task(worker(*item)))
                if len(tasks) >= args.concurrency:
                    finished, tasks = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    await asyncio.gather(*finished)
            progress.total = total
            emit("ready", scanned=stats.scanned, existing=stats.existing, total=total)
            if tasks:
                await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    if whisper is not None and not stats.quota:
        await backfill_transcripts()
    if stats.quota >= 2 or (stats.quota and not stats.added):
        emit("quota", errors=stats.errors)

    notice(f"完成：新增 {stats.added}，跳过 {stats.existing}，需要注意 {stats.flagged}，"
           f"待复核 {stats.review}，出错 {stats.errors}" if lang == "zh" else
           f"Done: {stats.added} added, {stats.existing} skipped, {stats.flagged} flagged, "
           f"{stats.review} to review, {stats.errors} errors")
    notice(f"CSV · {args.output_csv}")
    if decider.usage_responses:
        notice(f"Gemini 已报告的输入 tokens：{decider.reported_input_tokens:,}（{decider.usage_responses} 次响应）"
               if lang == "zh" else
               f"Gemini reported {decider.reported_input_tokens:,} input tokens across {decider.usage_responses} responses")
    if stats.errors:
        notice(f"{'错误日志' if lang == 'zh' else 'Error log'} · {error_log}")
    if whisper:
        whisper.close()
    LAST_SUMMARY.clear()
    LAST_SUMMARY.update(csv=str(args.output_csv), profile=profile["id"], depth=args.depth, errors_log=str(error_log),
                        reported_input_tokens=decider.reported_input_tokens, usage_responses=decider.usage_responses,
                        **vars(stats))
    return int(bool(stats.errors))


def positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        parsed = 0
    if parsed < 1:
        raise argparse.ArgumentTypeError("需要大于 0 的整数")
    return parsed


def find_tools(ffmpeg_dir: str | None = None) -> tuple[dict, list]:
    search_path = os.pathsep.join(str(p) for p in (APP_DIR / "ffmpeg", HERE / "ffmpeg") if p.is_dir())
    search_path = os.pathsep.join(x for x in (ffmpeg_dir, search_path, os.environ.get("PATH", "")) if x)
    found, missing = {}, []
    for name in ("ffmpeg", "ffprobe"):
        if executable := shutil.which(name, path=search_path):
            found[name] = Path(executable)
        else:
            missing.append(name)
    return found, missing


def load_env():
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for candidate in (Path.cwd() / ".env", APP_DIR / ".env", HERE / ".env", USER_HOME / ".env"):
        load_dotenv(candidate, encoding="utf-8-sig")


def valid_api_key_format(key: str) -> bool:
    return bool(key) and all(33 <= ord(char) <= 126 for char in key)


def save_api_key(key: str) -> Path:
    """Remember the Gemini key for this user (also read by the agent server)."""
    if not valid_api_key_format(key.strip()):
        raise ValueError("key_invalid_format")
    USER_HOME.mkdir(parents=True, exist_ok=True)
    target = USER_HOME / ".env"
    lines = []
    if target.is_file():
        lines = [l for l in target.read_text(encoding="utf-8-sig").splitlines() if not l.startswith("GEMINI_API_KEY=")]
    lines.append(f"GEMINI_API_KEY={key.strip()}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ["GEMINI_API_KEY"] = key.strip()
    return target


def main(argv=None, *, on_event=None, stop_requested=None, ffmpeg_dir=None, key_override=None, client_factory=None) -> int:
    class Parser(argparse.ArgumentParser):
        def error(self, message):
            if on_event:
                on_event("log", {"message": message})
                raise SystemExit(2)
            super().error(message)

    parser = Parser(prog="sift", description="Sift by ThinkDust · 用一份问题清单批量判断视频素材")
    parser.add_argument("--input-dir", type=Path, help="素材文件夹 / footage folder")
    parser.add_argument("--output-csv", type=Path, help="输出 CSV，默认放在素材文件夹里")
    parser.add_argument("--profile", default="general", help="场景模板 id，见 --list-profiles")
    parser.add_argument("--labels", choices=LANGS, default="zh", help="CSV 标签语言 / label language")
    parser.add_argument("--limit", type=int, default=0, help="最多处理多少条新素材（0 为不限）")
    parser.add_argument("--dry-run", action="store_true", help="试跑，等同 --limit 10")
    parser.add_argument("--concurrency", type=positive_int, default=2, help="同时请求数，免费额度建议 2")
    parser.add_argument("--depth", choices=DEPTHS, default="standard",
                        help="lite 轻度（只问关键题，最快）/ standard 标准 / deep 深度（逐段判断、可用区间、take 分组）")
    parser.add_argument("--whisper", action="store_true", help="对有人声的素材做本地转写（需另装 faster-whisper）")
    parser.add_argument("--json", action="store_true", help="结束时在标准输出打印 JSON 摘要（给 Agent 用）")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--batch-note", default="", help="本次新增素材共用的拍摄备注 / batch note")
    parser.add_argument("--list-profiles", action="store_true", help="列出所有场景模板")
    parser.add_argument("--list-models", action="store_true", help="列出 API Key 可见的模型")
    parser.add_argument("--version", action="version", version=f"Sift {__version__}")
    args = parser.parse_args(argv)
    if args.dry_run and not args.limit:
        args.limit = 10

    say = (lambda m: on_event("log", {"message": m})) if on_event else print
    profiles = load_profiles(say)
    if args.list_profiles:
        for pid, p in profiles.items():
            say(f"{pid:18} {text(p['name'], args.labels)} · {len(p['questions'])} 题")
        return 0
    if sys.version_info < (3, 11):
        parser.error("需要 Python 3.11 或更新版本")
    tools = {}
    profile = None
    if not args.list_models:
        if args.profile not in profiles:
            parser.error(f"找不到模板 {args.profile}，可用：{', '.join(profiles)}")
        profile = profiles[args.profile]
        if args.input_dir is None:
            parser.error("请指定 --input-dir")
        args.input_dir = args.input_dir.expanduser().resolve()
        if not args.input_dir.is_dir():
            parser.error(f"找不到素材文件夹：{args.input_dir}")
        if args.output_csv is None:
            args.output_csv = default_table(args.input_dir, profile["id"], create=True)
        args.output_csv = args.output_csv.expanduser().resolve()
        if args.output_csv.suffix.lower() != ".csv":
            parser.error("--output-csv 需要 .csv 扩展名")
        if args.output_csv.parent == table_dir(args.input_dir).resolve():
            table_dir(args.input_dir, create=True)  # the central subfolder, with its note on where the footage is
        args.output_csv.parent.mkdir(parents=True, exist_ok=True)
        tools, missing = find_tools(ffmpeg_dir)
        if missing:
            parser.error(f"找不到 {', '.join(missing)}，请安装 FFmpeg 或在界面里指定 FFmpeg 文件夹")

    load_env()
    api_key = (key_override or os.environ.get("GEMINI_API_KEY", "")).strip()
    if client_factory is None:
        if not api_key:
            parser.error("请在 .env 或环境变量里设置 GEMINI_API_KEY")
        if not valid_api_key_format(api_key):
            parser.error("Gemini API Key 格式无效，请从 Google AI Studio 复制实际密钥。")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            parser.error(f"缺少依赖，请运行 pip install -r requirements.txt（{exc}）")
        options = types.HttpOptions(base_url=API_BASE, api_version=API_VERSION, timeout=120_000,
                                    retry_options=types.HttpRetryOptions(attempts=1))

        def client_factory():
            return genai.Client(api_key=api_key, vertexai=False, http_options=options).aio

    async def execute():
        started = asyncio.get_running_loop().time()
        async with client_factory() as client:
            if not callable(getattr(getattr(client, "decisions", None), "create", None)):
                raise RuntimeError("SDK 缺少 Decisions API，请安装 google-genai>=3.2")
            if args.list_models:
                models = await client.models.list()
                async for model in models:
                    say(model.name)
                return 0
            args.output_csv.parent.mkdir(parents=True, exist_ok=True)
            with args.output_csv.open("a+b") as stream:
                lock_catalog(stream)
                catalog = Catalog(stream, profile_columns(profile))
                if catalog.migrated:
                    say("已把旧版表格升级为新列结构" if args.labels == "zh" else "Upgraded the table to the new columns")
                code = await run_catalog(args, profile, client, tools, catalog, api_key, on_event)
            if profile["group_takes"] or args.depth == "deep":
                groups = await asyncio.to_thread(group_takes, args.output_csv, profile, args.labels)
                LAST_SUMMARY["take_groups"] = groups
                if groups:
                    say(f"找到 {groups} 组重复拍摄，已标出每组最好的一条" if args.labels == "zh" else
                        f"Found {groups} groups of takes and marked the best of each")
            elapsed = round(asyncio.get_running_loop().time() - started, 1)
            LAST_SUMMARY["elapsed_seconds"] = elapsed
            say(f"整批总耗时 {elapsed:.1f} 秒（新增 {LAST_SUMMARY['added']} 条）" if args.labels == "zh" else
                f"Batch elapsed time: {elapsed:.1f} s ({LAST_SUMMARY['added']} added)")
            return code

    async def run():
        if stop_requested is None:
            return await execute()

        async def wait_for_stop():
            while not stop_requested():
                await asyncio.sleep(0.15)

        job, stop = asyncio.create_task(execute()), asyncio.create_task(wait_for_stop())
        try:
            await asyncio.wait((job, stop), return_when=asyncio.FIRST_COMPLETED)
            if job.done():
                return job.result()
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
            return 130
        finally:
            stop.cancel()
            await asyncio.gather(stop, return_exceptions=True)

    try:
        code = asyncio.run(run())
        if args.json and not on_event:
            print(json.dumps({"exit_code": code, **LAST_SUMMARY}, ensure_ascii=False))
        return code
    except KeyboardInterrupt:
        print("已中断。用同一个 CSV 再运行即可接着处理。", file=sys.stderr)
        return 130
    except Exception as exc:
        message = f"运行失败 · {str(exc).replace(api_key, '[API KEY]') if api_key else exc}"
        say(message) if on_event else print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
