"""Local browser workspace for Sift by ThinkDust. Serves only on 127.0.0.1 behind a random token."""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import sift as engine
import ask as asker
import sources

ASSETS = engine.HERE / "ui"
STATIC = {
    "": ("index.html", "text/html; charset=utf-8"),
    "app.js": ("app.js", "text/javascript; charset=utf-8"),
    "app.css": ("app.css", "text/css; charset=utf-8"),
    "mark.svg": ("mark.svg", "image/svg+xml"),
}
FILTERS = ("all", "review", "flagged", "highlight", "speech", "broll", "junk", "best_take", "portrait", "landscape", "log", "duplicate", "error")
MAX_ROWS = 400
SCAN_CONFIRM = 150   # a full frame scan of more clips than this asks first


class Workspace:
    def __init__(self, options):
        self.options = vars(options)
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.running = False
        self.status = "idle"
        self.job = {}
        self.counts = {}
        self.files = {}
        self.done = deque(maxlen=4000)
        self.errors = deque(maxlen=200)
        self.log = deque(maxlen=200)
        self.started = None
        self.last_seen = time.monotonic()
        self.allowed_media: dict[str, Path] = {}
        self.catalog_profile = {}
        self.ask_state = {"status": "idle"}
        self.ask_cancel = threading.Event()
        self.search_cache = {}
        self.library_tables = {}
        self.quota = False
        self.queue = []

    # -- engine events
    def event(self, kind, data):
        with self.lock:
            if kind == "log":
                self.log.append(data["message"])
            elif kind == "stage":
                self.files[data["path"]] = data
            elif kind == "error":
                self.errors.append(data)
            elif kind == "quota":
                self.quota = True
            elif kind == "item_done":
                self.files.pop(data.get("path"), None)
                self.done.append({"name": data.get("name"), "flags": data.get("clip_flags", ""),
                                  "review": data.get("clip_review"), "ok": data.get("ok", True)})
                self.counts.update({k: v for k, v in data.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
            else:
                self.counts.update({k: v for k, v in data.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})

    def snapshot(self):
        with self.lock:
            return dict(status=self.status, running=self.running, counts=dict(self.counts), job=self.job,
                        queue=list(self.queue), quota=self.quota,
                        files=list(self.files.values()), done=list(self.done), errors=list(self.errors)[-20:],
                        log=list(self.log), elapsed=(time.monotonic() - self.started) if self.started else 0)

    def start(self, data):
        with self.lock:
            if self.running:
                raise ValueError("busy")
            if not data.get("input", "").strip():
                raise ValueError("missing_input")
            engine.load_env()
            key = (data.get("key") or os.environ.get("GEMINI_API_KEY", "")).strip()
            if key and not engine.valid_api_key_format(key):
                raise ValueError("key_invalid_format")
            args = ["--input-dir", data["input"], "--profile", data["profile"], "--labels", data.get("labels", "zh"),
                    "--depth", data.get("depth") or "standard",
                    "--concurrency", str(int(data.get("concurrency") or 2)), "--model", data.get("model") or engine.DEFAULT_MODEL]
            if data.get("output", "").strip():
                args += ["--output-csv", data["output"]]
            if data.get("trial"):
                args += ["--limit", "10"]
            if data.get("batch_note"):
                args.append("--batch-note=" + data["batch_note"])
            if data.get("whisper"):
                args.append("--whisper")
            if data.get("output", "").strip() and Path(data["output"]).is_file() and sources.table_busy(Path(data["output"])):
                raise ValueError("busy_csv")
            self.running, self.status, self.quota = True, "running", False
            self.cancel.clear()
            self.counts.clear(); self.files.clear(); self.done.clear(); self.errors.clear(); self.log.clear()
            self.job = {"profile": data["profile"], "input": data["input"], "output": data.get("output", ""),
                        "trial": bool(data.get("trial"))}
            self.started = time.monotonic()

        def run():
            code = 1
            try:
                code = engine.main(args, on_event=self.event, stop_requested=self.cancel.is_set,
                                   ffmpeg_dir=data.get("ffmpeg") or None, key_override=data.get("key") or None)
            except SystemExit as exc:
                code = exc.code
            except Exception as exc:
                self.event("log", {"message": f"{type(exc).__name__}: {exc}"})
            finally:
                with self.lock:
                    self.running = False
                    self.files.clear()
                    self.status = "quota" if self.quota else {0: "done", 130: "stopped"}.get(code, "error")
                    following = self.queue.pop(0) if self.queue and self.status in ("done", "error") else None
            if following:  # queued folders run one after another with the same settings
                try:
                    self.start({**data, "input": following, "output": ""})
                except Exception as exc:
                    self.event("log", {"message": f"{type(exc).__name__}: {exc}"})

        threading.Thread(target=run, daemon=True, name="sift-run").start()

    # -- library
    def library_items(self, data):
        """(path_for_cache, items[(row, table)], single_profile_id or None, title_hint)"""
        if data.get("collection"):
            item, items = sources.collection_items(data["collection"])
            return sources.collection_dir() / f"{item['id']}.csv", items, None, {"collection": item}
        if data.get("project"):
            project = next((p for p in sources.projects() if p["id"] == data["project"]), None)
            if project is None:
                raise ValueError("project_missing")
            items = []
            for folder in project["folders"]:
                folder = Path(folder)
                if folder.is_dir():
                    items += sources.merged_items(asker.quick_index(folder))
            target = engine.USER_HOME / "projects" / f"{project['id']}.csv"
            return target, items, None, {"project": project}
        path = csv_path(data.get("output"))
        if path.name == sources.QUICK:
            return path, sources.merged_items(path), None, {"all": True}
        _, rows = engine.read_catalog(path)
        pid = next((r.get("profile") for r in rows if r.get("profile")), None)
        return path, [(r, path) for r in rows], pid, {}

    def library(self, data):
        path, items, pid, hint = self.library_items(data)
        profiles = engine.load_profiles()
        profile = profiles.get(pid)
        rows = [r for r, _ in items]
        lang = engine.detect_label_lang(profile, rows) if profile else "zh"
        self.catalog_profile[str(path)] = (pid, lang)
        query = (data.get("query") or "").casefold().split()
        wanted = data.get("filter", "all")
        counts = dict.fromkeys(FILTERS, 0)
        out = []
        matched = []
        media = {}
        try:
            limit = max(MAX_ROWS, min(int(data.get("limit") or MAX_ROWS), 20000))
        except (TypeError, ValueError):
            limit = MAX_ROWS
        only = data.get("only")
        order = {p: i for i, p in enumerate(only)} if isinstance(only, list) else None
        if order is not None:
            items = sorted((it for it in items if item_id(it[0]["file_path"]) in order), key=lambda it: order[item_id(it[0]["file_path"])])
        missing = 0
        for row, table in items:
            row_profile = profile or profiles.get(row.get("profile"))
            view = describe_row(row_profile, row, lang, table)
            view["table"] = str(table)
            media[view["id"]] = Path(row["file_path"])
            if not Path(row["file_path"]).is_file():
                missing += 1
            for key in view["groups"]:
                counts[key] += 1
            counts["all"] += 1
            if wanted != "all" and wanted not in view["groups"]:
                continue
            haystack = " ".join(str(v) for v in row.values()).casefold()
            if query and not all(term in haystack for term in query):
                continue
            matched.append(view["id"])
            if len(out) < limit:
                out.append(view)
        with self.lock:
            self.allowed_media = media
            self.library_tables = {item_id(r["file_path"]): t for r, t in items}
        meta = None
        if profile:
            meta = {"id": profile["id"], "name": profile["name"], "timeline": bool(profile["timeline_seconds"]),
                    "questions": [question_meta(q) for q in profile["questions"]], "lang": lang}
        result = {"rows": out, "counts": counts, "profile": meta, "total": len(items), "shown": len(out),
                  "matched": len(matched), "match_ids": matched,
                  "csv": str(path), "missing": missing, "busy": path.is_file() and sources.table_busy(path)}
        if not hint.get("collection") and not hint.get("project"):
            owner = engine.folder_of_tables(path.parent)
            result["folder"] = str(owner if owner is not None else path.parent)
        if hint.get("collection"):
            result["collection"] = {"id": hint["collection"]["id"], "name": hint["collection"]["name"]}
        if hint.get("all"):
            result["all"] = True
        if hint.get("project"):
            result["project"] = {"id": hint["project"]["id"], "name": hint["project"]["name"], "folders": hint["project"]["folders"]}
        return result

    def media_path(self, item_id: str) -> Path:
        with self.lock:
            path = self.allowed_media.get(item_id)
        if path is None or not path.is_file():
            raise FileNotFoundError(item_id)
        return path


def selected_rows(ws, data, wanted):
    """Rows of the current view (table, folder, collection or project) whose file is in `wanted`."""
    _, items, _, _ = ws.library_items(data)
    rows = [r for r, _ in items if str(Path(r["file_path"])) in wanted]
    columns = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    return rows, columns or ["file_path"]


def data_table_path(ws, data, rows, columns) -> Path:
    """A real table on disk for exporters: the open table itself, or a copy for virtual views."""
    if data.get("output") and not data.get("collection") and not data.get("project"):
        path = csv_path(data["output"])
        if path.name != sources.QUICK:
            return path
    name = (data.get("collection") or data.get("project") or "folder")
    target = engine.USER_HOME / "exports" / f"sift-{name}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    engine.write_catalog(target, columns, rows)
    return target


def csv_path(value) -> Path:
    path = Path(str(value or "")).expanduser()
    if path.suffix.lower() != ".csv" or not path.is_file():
        raise ValueError("csv_missing")
    return path.resolve()


def item_id(file_path: str) -> str:
    import hashlib
    return hashlib.sha1(file_path.encode("utf-8")).hexdigest()[:16]


def question_meta(q):
    meta = {"id": q["id"], "type": q["type"], "label": q["label"], "ask": q["ask"], "scope": q["scope"], "depth": q["depth"]}
    if q["type"] == "choice":
        meta["options"] = [{"id": oid, "label": o["label"], "tags": o["tags"]} for oid, o in q["options"].items()]
    elif q["type"] == "score":
        meta["levels"] = q["levels"]
    else:
        meta["flag"] = q["flag"]
    return meta


def describe_row(profile, row, lang, csv_file: Path):
    rid = item_id(row["file_path"])
    thumb = engine.thumb_path(csv_file, row["file_path"])
    try:
        stamps = json.loads(row.get("preview_times") or "[]")
        frames = [{"index": i, "at": at} for i, at in enumerate(stamps[:3])
                  if isinstance(at, (float, int)) and at >= 0 and engine.frame_path(thumb, i).is_file()]
    except (ValueError, TypeError, KeyError):
        frames = []
    view = {"id": rid, "path": row["file_path"], "name": row.get("file_name") or Path(row["file_path"]).name,
            "folder": row.get("source_folder") or engine.source_folder(row["file_path"]),
            "frames": frames, "summary": row.get("shot_summary", ""), "batch_note": row.get("batch_note", ""),
            "duration": safe_float(row.get("duration_sec")), "date": row.get("shoot_date", ""),
            "resolution": row.get("resolution", ""), "note": row.get("note", ""),
            "transcript": row.get("transcript", ""), "thumb": thumb.is_file(),
            "meta": {k: row.get(k, "") for k in ("orientation", "fps", "video_codec", "bitrate_mbps", "color", "camera",
                                                  "timecode", "audio_channels", "gps", "location_name", "card", "rel_path", "context_file",
                                                  "duplicate_of", "depth", "shoot_time", "file_size_mb")},
            "work": {k: row.get(k, "") for k in engine.WORKFLOW_FIELDS},
            "take_group": row.get("take_group", ""), "best_take": row.get("best_take") == "TRUE",
            "usable": [{"start": s, "end": e} for s, e in engine.parse_times(row.get("usable_ranges", ""))],
            "highlight": [{"start": s, "end": e} for s, e in engine.parse_times(row.get("highlight_ranges", ""))],
            "flags": [f for f in (row.get("flags") or "").split("; ") if f],
            "review": [r for r in (row.get("needs_review") or "").split(";") if r],
            "reviewed": [r for r in (row.get("reviewed") or "").split(";") if r],
            "answers": [], "times": [], "groups": [], "score": None,
            "asked": [{"q": c[len(c.split("：")[0]) + 1:] if c.startswith("问：") else c[3:], "yes": v[0], "p": v[1]}
                      for c in asker.ask_columns(list(row)) if (v := asker.parse_cell(row.get(c, "")))]}
    groups = set()
    if view["best_take"]:
        groups.add("best_take")
    if row.get("duplicate_of"):
        groups.add("duplicate")
    if row.get("orientation") in ("竖屏", "Portrait"):
        groups.add("portrait")
    elif row.get("orientation") in ("横屏", "Landscape"):
        groups.add("landscape")
    if row.get("log_look") == "TRUE":
        groups.add("log")
    if view["flags"]:
        groups.add("flagged")
    if view["review"]:
        groups.add("review")
    if profile is None:
        view["groups"] = sorted(groups)
        return view
    lookup = engine.label_lookup(profile)
    for q in profile["questions"]:
        qid = q["id"]
        value = row.get(qid, "")
        if value in ("", None):
            continue
        answer = {"id": qid, "value": value, "conf": safe_float(row.get(f"{qid}_conf"))}
        if q["type"] == "yes_no":
            answer["yes"] = value == "TRUE"
            answer["p"] = safe_float(row.get(f"{qid}_p"))
            ranges = engine.parse_times(row.get(f"{qid}_times", ""))
            if ranges and answer["yes"] and q["role"] != "junk":
                view["times"] += [{"q": qid, "label": q["label"], "start": s, "end": e} for s, e in ranges]
            if q["role"] == "junk" and answer["yes"]:
                groups.add("junk")
        elif q["type"] == "choice":
            option = lookup[qid].get(value)
            answer["option"] = option
            tags = q["options"].get(option, {}).get("tags", []) if option else []
            if "speech" in tags:
                groups.add("speech")
            if "establishing" in tags:
                groups.add("broll")
            if "junk" in tags:
                groups.add("junk")
        else:
            score = safe_float(value)
            answer["score"] = score
            if score is not None and view["score"] is None:
                view["score"] = score
                if score >= q["highlight_at"]:
                    groups.add("highlight")
        view["answers"].append(answer)
    if "junk" in groups:
        groups.discard("highlight")
    view["groups"] = sorted(groups)
    return view


def safe_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def health(data=None):
    data = data or {}
    engine.load_env()
    tools, missing = engine.find_tools(data.get("ffmpeg") or None)
    raw = (data.get("key") or os.environ.get("GEMINI_API_KEY", "")).strip()
    key = bool(raw)
    try:
        import google.genai  # noqa: F401
        sdk = True
    except ImportError:
        sdk = False
    return {"key": key, "key_tail": raw[-4:] if len(raw) > 8 else "", "key_file": str(engine.USER_HOME / ".env"),
            "ffmpeg": not missing, "ffmpeg_path": str(tools.get("ffmpeg", "")), "missing": missing, "sdk": sdk,
            "whisper": engine.whisper_available(), "python": sys.version.split()[0],
            "version": engine.__version__, "user_profiles": str(engine.USER_PROFILES)}


def profiles_payload():
    out = []
    for p in engine.load_profiles().values():
        out.append({"id": p["id"], "name": p["name"], "description": p["description"], "group": p["group"],
                    "timeline": p["timeline_seconds"], "builtin": p["builtin"], "context": p["context"],
                    "takes": p["group_takes"],
                    "questions": [question_meta(q) for q in p["questions"]],
                    "folder_tags": [{"column": t["column"], "label": t["label"]} for t in p["folder_tags"]]})
    order = {"check": 0, "organize": 1}
    out.sort(key=lambda p: (order.get(p["group"], 2), 0 if p["id"] == "general" else 1))
    return out


def self_command() -> list[str]:
    """How to start this app again without a window (file dialogs, the MCP server)."""
    if getattr(sys, "frozen", False):
        cli = engine.APP_DIR / ("sift-cli.exe" if os.name == "nt" else "sift-cli")
        return [str(cli if cli.exists() else Path(sys.executable))]
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    return [str(python), str(Path(__file__).resolve().with_name("app.py"))]


def open_path(path: Path, reveal=False):
    if os.name == "nt":
        if reveal:
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)] if reveal else ["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent if reveal else path)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _pick_mac(kind):
    """Native macOS dialog via AppleScript; needs no Tk."""
    import subprocess
    if kind in ("input", "ffmpeg", "dest"):
        script = 'POSIX path of (choose folder)'
    elif kind in ("output", "export"):
        script = 'POSIX path of (choose file name default name "catalog.csv")'
    else:
        script = 'POSIX path of (choose file of type {"csv", "public.comma-separated-values-text"})'
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    value = proc.stdout.strip() if proc.returncode == 0 else ""
    if value and kind in ("output", "export") and not value.lower().endswith(".csv"):
        value += ".csv"
    if value.endswith("/") and len(value) > 1:
        value = value.rstrip("/")
    return value


def pick(kind):
    if sys.platform == "darwin":
        return _pick_mac(kind)
    try:
        import tkinter as tk
    except ImportError:
        return ""
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    if kind in ("input", "ffmpeg", "dest"):
        value = filedialog.askdirectory(parent=root)
    elif kind == "output":
        value = filedialog.asksaveasfilename(parent=root, defaultextension=".csv", confirmoverwrite=False,
                                            filetypes=[("CSV", "*.csv")])
    elif kind == "export":
        value = filedialog.asksaveasfilename(parent=root, defaultextension=".csv", filetypes=[("CSV", "*.csv")])
    else:
        value = filedialog.askopenfilename(parent=root, filetypes=[("CSV", "*.csv")])
    root.destroy()
    return value


def folder_tables(folder: Path, _profiles=None) -> dict:
    """Result tables that belong to a footage folder, newest first, plus how many videos the folder holds."""
    if not folder.is_dir():
        return {"tables": [], "videos": 0}
    names = {}
    try:
        for pid, prof in engine.load_profiles().items():
            names[pid] = prof.get("name")
    except Exception:
        pass
    tables = []
    for csv_file in sources.folder_tables(folder):
        try:
            _, rows = engine.read_catalog(csv_file)
        except Exception:
            continue
        pid = csv_file.stem[5:]
        tables.append({"path": str(csv_file), "profile": pid, "name": names.get(pid) or ({"zh": "全部视频", "en": "All videos"} if pid == "quick" else pid),
                       "rows": len(rows), "mtime": csv_file.stat().st_mtime})
    videos = sum(1 for _ in engine.scan_videos(folder, lambda exc: None))
    return {"tables": tables, "videos": videos}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sift by ThinkDust workspace")
    parser.add_argument("--input-dir", default="")
    parser.add_argument("--output-csv", default="")
    parser.add_argument("--ffmpeg-dir", default="")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--pick", choices=("input", "ffmpeg", "output", "catalog", "dest", "export"))
    options = parser.parse_args(argv)
    if options.pick:
        print(pick(options.pick))
        return
    marker = engine.USER_HOME / "workspace.json"
    if not options.port and not options.input_dir and not options.output_csv:
        try:  # already running: bring that window back instead of starting a second copy
            known = json.loads(marker.read_text(encoding="utf-8"))
            import urllib.request
            with urllib.request.urlopen(known["url"] + "config", timeout=1.5) as reply:
                if reply.status == 200:
                    if not options.no_browser:
                        webbrowser.open(known["url"])
                    print(f"Sift workspace · {known['url']}", flush=True)
                    return
        except Exception:
            pass
    ws = Workspace(options)
    token = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def headers_common(self, mime, length, status=200, extra=()):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(length))
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()

        def send(self, data, mime="application/json"):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            self.headers_common(mime, len(body))
            self.wfile.write(body)

        def allowed(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return (self.headers.get("Host") == host and self.path.startswith(token)
                    and self.headers.get("Origin", "http://" + host) == "http://" + host)

        def send_file(self, path: Path, mime: str):
            size = path.stat().st_size
            start, end = 0, size - 1
            status = 200
            rng = self.headers.get("Range")
            if rng and (m := re.match(r"bytes=(\d*)-(\d*)", rng)):
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                elif m.group(2):
                    start = max(0, size - int(m.group(2)))
                end = min(end, size - 1, start + 8 * 1024 * 1024 - 1)
                status = 206
            length = end - start + 1
            extra = [("Accept-Ranges", "bytes")]
            if status == 206:
                extra.append(("Content-Range", f"bytes {start}-{end}/{size}"))
            self.headers_common(mime, length, status, extra)
            with path.open("rb") as stream:
                stream.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = stream.read(min(1 << 20, remaining))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        return
                    remaining -= len(chunk)

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            ws.last_seen = time.monotonic()
            parts = urlsplit(self.path[len(token):])
            name, query = parts.path, parse_qs(parts.query)
            try:
                if name == "state":
                    return self.send(ws.snapshot())
                if name == "config":
                    return self.send({**ws.options, "version": engine.__version__})
                if name == "profiles":
                    return self.send(profiles_payload())
                if name == "health":
                    return self.send(health())
                if name in ("media", "thumb"):
                    item = query.get("id", [""])[0]
                    path = ws.media_path(item)
                    if name == "thumb":
                        with ws.lock:
                            csv_file = getattr(ws, "library_tables", {}).get(item)
                        if csv_file is None:
                            csv_file = csv_path(query.get("csv", [""])[0])
                        thumb = engine.thumb_path(csv_file, str(path))
                        index = query.get("frame", ["1"])[0]
                        if index not in ("0", "1", "2"):
                            return self.send_error(400)
                        thumb = engine.frame_path(thumb, int(index))
                        if not thumb.is_file():
                            return self.send_error(404)
                        return self.send_file(thumb, "image/jpeg")
                    mime = mimetypes.guess_type(path.name)[0] or "video/mp4"
                    if path.suffix.lower() in (".mov", ".m4v"):
                        mime = "video/mp4"
                    return self.send_file(path, mime)
                if name in STATIC:
                    file, mime = STATIC[name]
                    return self.send((ASSETS / file).read_bytes(), mime)
            except (FileNotFoundError, ValueError):
                return self.send_error(404)
            return self.send_error(404)

        def do_POST(self):
            if not self.allowed() or self.headers.get_content_type() != "application/json":
                return self.send_error(403)
            ws.last_seen = time.monotonic()
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 2_000_000:
                    return self.send_error(413)
                data = json.loads(self.rfile.read(size))
                action = self.path[len(token):]
                result = {}
                if action == "start":
                    ws.start(data)
                elif action == "stop":
                    ws.cancel.set()
                elif action == "health":
                    result = health(data)
                elif action == "save_key":
                    if not str(data.get("key", "")).strip():
                        raise ValueError("key_empty")
                    engine.save_api_key(data["key"])
                    result = health()
                elif action == "test_key":
                    given = str(data.get("key") or "").strip()
                    key = asker.api_key(given or None)
                    result.update(asyncio.run(asker.test_key(key)))
                    if result.get("ok") and given:
                        engine.save_api_key(given)
                    result["health"] = health({"ffmpeg": data.get("ffmpeg")})
                elif action == "remove_key":
                    target = engine.USER_HOME / ".env"
                    if target.is_file():
                        lines = [l for l in target.read_text(encoding="utf-8-sig").splitlines() if not l.startswith("GEMINI_API_KEY=")]
                        target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
                    os.environ.pop("GEMINI_API_KEY", None)
                    result = health({"ffmpeg": data.get("ffmpeg")})
                elif action == "agents":
                    import agents
                    result = {"agents": agents.status(self_command())}
                elif action == "agent_test":
                    import agents
                    result.update(agents.test(self_command()))
                elif action == "agent_install":
                    import agents
                    result = agents.install(data["id"], self_command())
                elif action == "pick":
                    result["path"] = subprocess.check_output(
                        [*self_command(), "--pick", data["kind"]], encoding="utf-8",
                        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
                elif action == "suggest":
                    folder = Path(data.get("input") or "").expanduser()
                    result["path"] = str(engine.default_table(folder, data.get("profile", "general"))) if folder.is_dir() else ""
                    result["exists"] = Path(result["path"]).is_file() if result["path"] else False
                elif action == "tables_place":
                    if data.get("set") is not None:
                        chosen = str(data["set"]).strip()
                        if chosen and not Path(chosen).expanduser().is_dir():
                            raise ValueError("not_folder")
                        engine.save_setting("tables_dir", chosen or None)
                    root = engine.tables_root()
                    result.update(path=str(root), custom=bool(engine._settings().get("tables_dir")))
                    if data.get("open"):
                        root.mkdir(parents=True, exist_ok=True)
                        open_path(root)
                elif action == "folder_tables":
                    result.update(folder_tables(Path(str(data.get("input") or "")).expanduser(), ws.profiles if hasattr(ws, "profiles") else None))
                elif action == "library":
                    result = ws.library(data)
                elif action == "open":
                    open_path(csv_path(data["output"]))
                elif action == "subtitles":
                    with ws.lock:
                        picked = [(ws.allowed_media[i], ws.library_tables.get(i)) for i in data.get("ids", [])
                                  if i in ws.allowed_media]
                    beside = data.get("target") == "beside"
                    folder = None if beside else Path(str(data.get("target") or "")).expanduser()
                    if folder is not None and not folder.is_dir():
                        raise ValueError("not_folder")
                    result.update(sources.export_subtitles(picked, folder))
                elif action == "reveal_table":
                    open_path(csv_path(data["output"]), reveal=True)
                elif action == "reveal":
                    open_path(ws.media_path(data["id"]), reveal=True)
                elif action == "review":
                    path = csv_path(data["output"])
                    if ws.running and Path(ws.job.get("output") or "").resolve() == path:
                        raise ValueError("busy_csv")
                    pid, lang = ws.catalog_profile.get(str(path), (None, "zh"))
                    profile = engine.load_profiles().get(pid) or {"questions": []}
                    id_to_path = {k: str(v) for k, v in ws.allowed_media.items()}
                    edits = {id_to_path[i]: v for i, v in data["edits"].items() if i in id_to_path}
                    result["changed"] = engine.apply_review(path, profile, edits, lang)
                elif action == "smart_search":
                    query = (data.get("query") or "").strip()
                    if not query:
                        raise ValueError("question_missing")
                    if ws.ask_state.get("status") == "running":
                        raise ValueError("busy")
                    path, items, pid, _ = ws.library_items(data)
                    offset = max(0, int(data.get("offset") or 0))
                    stamp = (str(path), path.stat().st_mtime if path.is_file() else len(items), query, offset)
                    earlier = ws.ask_state if offset and ws.ask_state.get("question") == query else {}
                    if stamp in ws.search_cache:
                        ws.ask_state = dict(ws.search_cache[stamp])
                        result.update(ws.ask_state)
                    else:
                        key = asker.api_key(data.get("key"))
                        tools, _ = engine.find_tools(data.get("ffmpeg") or None)
                        _, lang = ws.catalog_profile.get(str(path), (None, "zh"))
                        ws.ask_cancel.clear()
                        ws.ask_state = {"status": "running", "kind": "search", "question": query, "done": 0,
                                        "total": max(1, len(items)), "phase": "index"}
                        previous = {m[0]: m[1] for m in earlier.get("matches", [])}

                        def progress(done, total):
                            ws.ask_state.update(done=done, total=total)

                        def search_work():
                            try:
                                extra = {}
                                try:
                                    out = asyncio.run(asker.indexed_search(
                                        str(path), items, query, lang, key, tools.get("ffmpeg"), progress,
                                        ws.ask_cancel.is_set, offset=offset))
                                    found = out["matches"]
                                    extra = {"engine": "index", "checked": out["checked"], "candidates": out["candidates"],
                                             "unindexed": out["unindexed"], "quota": out["quota"]}
                                except Exception as exc:  # embedding model unavailable or out of quota: look at every clip
                                    if engine.status_of(exc) not in (400, 401, 403, 404, 429):
                                        raise
                                    if len(items) > SCAN_CONFIRM and not data.get("allow_scan"):
                                        ws.ask_state.update(status="confirm_scan", clips=len(items),
                                                            requests=-(-len(items) // asker.VISUAL_BATCH))
                                        return
                                    ws.ask_state.update(phase="scan", done=0)
                                    rows = [r for r, _ in items]
                                    found = asyncio.run(asker.smart_search(
                                        rows, query, lang, key, progress, csv_for={r["file_path"]: t for r, t in items},
                                        ffmpeg=tools.get("ffmpeg"), stop=ws.ask_cancel.is_set))
                                    extra = {"engine": "scan", "checked": len(items), "candidates": len(items),
                                             "quota": engine.status_of(exc) == 429}
                                merged = {**{p: v for p, v in previous.items()}, **{item_id(p): v for p, v in found.items()}}
                                ranked = [[i, round(v, 3)] for i, v in sorted(merged.items(), key=lambda kv: -kv[1])]
                                ws.ask_state.update(status="stopped" if ws.ask_cancel.is_set() else "done",
                                                    matches=ranked, yes=len(ranked), errors=0, **extra)
                                if not ws.ask_cancel.is_set():
                                    ws.search_cache = {stamp: dict(ws.ask_state)}
                            except Exception as exc:
                                ws.ask_state.update(status="error", error=f"{type(exc).__name__}: {exc}")

                        threading.Thread(target=search_work, daemon=True, name="sift-search").start()
                        result.update(ws.ask_state)
                elif action == "estimate":
                    folder = Path(str(data.get("input") or "")).expanduser()
                    table = Path(data["output"]) if data.get("output") else None
                    result.update(sources.estimate(folder, table, data.get("depth") or "standard"))
                elif action == "relink":
                    result.update(sources.relink(csv_path(data["output"]), Path(str(data.get("folder") or "")).expanduser()))
                elif action == "collections":
                    result["collections"] = [{"id": c["id"], "name": c["name"], "count": len(c["items"])} for c in sources.collections()]
                elif action == "collection_save":
                    with ws.lock:
                        paths = [str(ws.allowed_media[i]) for i in data.get("ids", []) if i in ws.allowed_media]
                        drop = [str(ws.allowed_media[i]) for i in data.get("remove_ids", []) if i in ws.allowed_media]
                    item = sources.collection_save(data.get("id"), data.get("name"), paths, drop)
                    result.update(id=item["id"], name=item["name"], count=len(item["items"]))
                elif action == "collection_delete":
                    sources.collection_delete(data["id"])
                elif action == "projects":
                    result["projects"] = sources.projects()
                elif action == "project_save":
                    item = sources.project_save(data.get("id"), data.get("name") or "", data.get("folders") or [])
                    result.update(item)
                elif action == "project_delete":
                    sources.project_delete(data["id"])
                elif action == "queue_set":
                    with ws.lock:
                        ws.queue = [f for f in data.get("folders", []) if Path(f).is_dir()]
                    result["queue"] = ws.queue
                elif action == "make_covers":
                    _, items, _, _ = ws.library_items(data)
                    tools, _ = engine.find_tools(data.get("ffmpeg") or None)
                    todo = [(r, t) for r, t in items if not engine.thumb_path(t, r["file_path"]).is_file()]
                    result["todo"] = len(todo)
                    if todo and tools.get("ffmpeg") and not getattr(ws, "covers_busy", False):
                        ws.covers_busy = True

                        def covers_work():
                            async def go():
                                slots = asyncio.Semaphore(4)
                                await asyncio.gather(*(asker.ensure_cover(t, r["file_path"], tools["ffmpeg"],
                                                                          asker._float(r.get("duration_sec")), slots) for r, t in todo))
                            try:
                                asyncio.run(go())
                            finally:
                                ws.covers_busy = False

                        threading.Thread(target=covers_work, daemon=True, name="sift-covers").start()
                elif action == "quick_index":
                    folder = Path(str(data.get("input") or "")).expanduser()
                    if not folder.is_dir():
                        raise ValueError("folder_missing")
                    result["output"] = str(asker.quick_index(folder.resolve()))
                elif action == "ask_start":
                    path, view_items, _, _ = ws.library_items(data)
                    writable = path.is_file() and not data.get("collection") and not data.get("project")
                    question = (data.get("question") or "").strip()
                    if not question:
                        raise ValueError("question_missing")
                    if ws.running or ws.ask_state.get("status") == "running":
                        raise ValueError("busy")
                    tools, missing = engine.find_tools(data.get("ffmpeg") or None)
                    if missing:
                        raise ValueError("ffmpeg_missing")
                    key = asker.api_key(data.get("key"))
                    with ws.lock:
                        wanted = [str(ws.allowed_media[i]) for i in data["ids"] if i in ws.allowed_media]
                    if writable and sources.table_busy(path):
                        raise ValueError("busy_csv")
                    by_path = {str(Path(r["file_path"])): r for r, _ in view_items}
                    items = [{"path": by_path[w]["file_path"], "duration": safe_float(by_path[w].get("duration_sec"))}
                             for w in wanted if w in by_path]
                    if not items:
                        raise ValueError("nothing_selected")
                    pid, lang = ws.catalog_profile.get(str(path), (None, "zh"))
                    ws.ask_cancel.clear()
                    ws.ask_state = {"status": "running", "kind": "ask", "done": 0, "total": len(items), "question": question}

                    def progress(done, total):
                        ws.ask_state.update(done=done, total=total)

                    def work():
                        try:
                            res = asyncio.run(asker.ask_videos(items, question, lang, key, tools, progress,
                                                               ws.ask_cancel.is_set))
                            if writable:
                                column, yes, errors = asker.write_answers(path, question, lang, res)
                            else:
                                column = asker.ask_column(question, lang)
                                yes = sum(1 for v in res.values() if isinstance(v, float) and v >= 0.5)
                                errors = sum(1 for v in res.values() if not isinstance(v, float))
                            ranked = sorted(((item_id(p), v) for p, v in res.items() if isinstance(v, float) and v >= 0.5),
                                            key=lambda kv: -kv[1])
                            ws.ask_state.update(status="stopped" if ws.ask_cancel.is_set() else "done", column=column,
                                                yes=yes, errors=errors, matches=[[i, round(v, 3)] for i, v in ranked])
                        except Exception as exc:
                            ws.ask_state.update(status="error", error=f"{type(exc).__name__}: {exc}")

                    threading.Thread(target=work, daemon=True, name="sift-ask").start()
                    result.update(ws.ask_state)
                elif action == "ask_status":
                    result.update(ws.ask_state)
                elif action == "ask_stop":
                    ws.ask_cancel.set()
                elif action == "remove":
                    path = csv_path(data["output"])
                    if sources.table_busy(path):
                        raise ValueError("busy_csv")
                    if ws.running and Path(ws.job.get("output") or "").resolve() == path:
                        raise ValueError("busy_csv")
                    with ws.lock:
                        drop = {str(ws.allowed_media[i]) for i in data["ids"] if i in ws.allowed_media}
                    columns, rows = engine.read_catalog(path)
                    kept = [r for r in rows if str(Path(r["file_path"])) not in drop]
                    if len(kept) != len(rows):
                        engine.write_catalog(path, columns, kept)
                    result["removed"] = len(rows) - len(kept)
                elif action == "copy":
                    dest = Path(data["dest"]).expanduser()
                    if not dest.is_dir():
                        raise ValueError("dest_missing")
                    copied = 0
                    for i in data["ids"]:
                        source = ws.media_path(i)
                        target = dest / source.name
                        n = 1
                        while target.exists():
                            target = dest / f"{source.stem} ({n}){source.suffix}"
                            n += 1
                        shutil.copy2(source, target)
                        copied += 1
                    result["copied"] = copied
                elif action == "export":
                    target = Path(data["target"]).expanduser()
                    wanted = {str(Path(p)) for p in (ws.allowed_media.get(i) for i in data["ids"]) if p}
                    rows, columns = selected_rows(ws, data, wanted)
                    with target.open("w", encoding="utf-8-sig", newline="") as stream:
                        writer = csv.DictWriter(stream, columns, quoting=csv.QUOTE_ALL, extrasaction="ignore")
                        writer.writeheader()
                        writer.writerows(rows)
                    result["exported"] = len(rows)
                elif action == "nle":
                    import export_nle
                    wanted = {str(Path(p)) for p in (ws.allowed_media.get(i) for i in data["ids"]) if p}
                    rows, columns = selected_rows(ws, data, wanted)
                    path = data_table_path(ws, data, rows, columns)
                    target = export_nle.export(path, data["format"], None, rows)
                    result["path"] = str(target)
                    open_path(target, reveal=True)
                elif action == "new_profile":
                    base = engine.load_profiles().get(data["from"])
                    if base is None:
                        raise ValueError("profile_missing")
                    engine.USER_PROFILES.mkdir(parents=True, exist_ok=True)
                    stem = f"{base['id']}-custom"
                    target = engine.USER_PROFILES / f"{stem}.yaml"
                    n = 2
                    while target.exists():
                        target = engine.USER_PROFILES / f"{stem}-{n}.yaml"
                        n += 1
                    content = Path(base["source"]).read_text(encoding="utf-8")
                    content = re.sub(r"(?m)^id: .*$", f"id: {target.stem}", content, count=1)
                    content = re.sub(r"(?m)^(name:\n  zh: )(.*)$", r"\1\2（自定义）", content, count=1)
                    target.write_text(content, encoding="utf-8")
                    open_path(target)
                    result["path"] = str(target)
                elif action == "open_profiles":
                    engine.USER_PROFILES.mkdir(parents=True, exist_ok=True)
                    open_path(engine.USER_PROFILES)
                else:
                    return self.send_error(404)
                self.send(result)
            except (ValueError, KeyError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
                self.send({"error": str(exc)})

    with ThreadingHTTPServer(("127.0.0.1", options.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}{token}"
        if sys.stdout:
            print(f"Sift workspace · {url}", flush=True)
        if not options.no_browser:
            webbrowser.open(url)
        try:
            engine.USER_HOME.mkdir(parents=True, exist_ok=True)
            marker.write_text(json.dumps({"url": url, "pid": os.getpid()}), encoding="utf-8")
        except OSError:
            pass
        server.timeout = 2
        try:
            while ws.running or ws.ask_state.get("status") == "running" or time.monotonic() - ws.last_seen < 600:
                server.handle_request()
        finally:
            try:
                if json.loads(marker.read_text(encoding="utf-8")).get("url") == url:
                    marker.unlink()
            except Exception:
                pass


if __name__ == "__main__":
    main()
