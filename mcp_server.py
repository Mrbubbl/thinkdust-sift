"""Sift by ThinkDust as an MCP server (stdio, no extra dependencies).

Lets coding agents such as Codex, Antigravity and Claude Code sift a folder, read the results and
export them for an editing app. Register it with:  python mcp_server.py
"""
from __future__ import annotations

import io
import json
import sys
import threading
from contextlib import redirect_stdout
from pathlib import Path

import asyncio

import ask
import export_nle
import sift as engine
import sources

PROTOCOL = "2025-06-18"
RUN_LOCK = threading.Lock()

TOOLS = [
    {"name": "sift_templates",
     "description": "List Sift scenario templates (id, name, depth levels and the questions each one asks).",
     "inputSchema": {"type": "object", "properties": {"lang": {"type": "string", "enum": ["zh", "en"]}}}},
    {"name": "sift_folder",
     "description": "Overview of a footage folder: how many videos it holds and which Sift result tables exist (clips per table). Start here.",
     "inputSchema": {"type": "object", "required": ["folder"], "properties": {"folder": {"type": "string"}}}},
    {"name": "sift_estimate",
     "description": "Before sifting: how many clips are new, roughly how many Gemini requests and minutes it would take. Ask the user before large runs.",
     "inputSchema": {"type": "object", "required": ["folder"], "properties": {
         "folder": {"type": "string"}, "template": {"type": "string"}, "depth": {"type": "string", "enum": list(engine.DEPTHS)}}}},
    {"name": "sift_run",
     "description": ("Start sifting a folder in the background (returns a job_id at once; poll sift_status). One CSV row per clip; "
                     "re-running resumes and only does new clips. Use limit for a trial. Ask the user first when sift_estimate shows many requests."),
     "inputSchema": {"type": "object", "required": ["folder"], "properties": {
         "folder": {"type": "string", "description": "Absolute path of the footage folder"},
         "template": {"type": "string", "description": "Template id from sift_templates, default general"},
         "depth": {"type": "string", "enum": list(engine.DEPTHS)},
         "limit": {"type": "integer", "description": "At most this many new clips (0 = all)"},
         "output_csv": {"type": "string"}, "labels": {"type": "string", "enum": ["zh", "en"]},
         "transcribe": {"type": "boolean", "description": "Transcribe speech locally with faster-whisper (adds transcripts and subtitles; also fills them in for clips sifted earlier)"},
         "concurrency": {"type": "integer"}, "wait_seconds": {"type": "number", "description": "Wait up to this long for a short run"}}}},
    {"name": "sift_status",
     "description": "Progress or result of a background job (run, search, ask). Without job_id lists all jobs. wait_seconds (max 50) waits for it to finish.",
     "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}, "wait_seconds": {"type": "number"}}}},
    {"name": "sift_cancel", "description": "Stop a background job; finished clips stay in the table.",
     "inputSchema": {"type": "object", "required": ["job_id"], "properties": {"job_id": {"type": "string"}}}},
    {"name": "sift_search",
     "description": ("Find clips by describing the shot in plain words (e.g. 'walking on a snowy mountain'). Works on a whole folder even before "
                     "sifting: it looks at frames of every clip plus its text and transcript (visual index), then Gemini checks the 32 best "
                     "candidates. If more_available is true, call again with offset=checked_candidates to check the next 32. "
                     "Returns files, scores, covers, time ranges."),
     "inputSchema": {"type": "object", "required": ["query"], "properties": {
         "query": {"type": "string"}, "folder": {"type": "string"}, "csv": {"type": "string"}, "collection": {"type": "string"},
         "offset": {"type": "integer"}, "allow_full_scan": {"type": "boolean"},
         "limit": {"type": "integer"}, "lang": {"type": "string", "enum": ["zh", "en"]}, "wait_seconds": {"type": "number"}}}},
    {"name": "sift_ask",
     "description": ("Ask one new yes/no question about specific clips; Gemini watches each clip again (slow, uses more quota). "
                     "Pass files (from sift_search or sift_query) to keep it small."),
     "inputSchema": {"type": "object", "required": ["question"], "properties": {
         "question": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}},
         "folder": {"type": "string"}, "csv": {"type": "string"}, "collection": {"type": "string"},
         "max_clips": {"type": "integer"}, "lang": {"type": "string"}, "wait_seconds": {"type": "number"}}}},
    {"name": "sift_query",
     "description": ("Read results without calling Gemini. filter: all, review, flagged, highlight, speech, broll, junk, portrait, landscape, "
                     "best_take, duplicate. search matches any text. Give csv, or folder for every clip in it."),
     "inputSchema": {"type": "object", "properties": {
         "csv": {"type": "string"}, "folder": {"type": "string"}, "filter": {"type": "string"}, "search": {"type": "string"},
         "limit": {"type": "integer"}}}},
    {"name": "sift_collection",
     "description": "Collections of picked clips kept on this computer. action: list, create, add, remove, delete. files are absolute paths.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["list", "create", "add", "remove", "delete"]}, "id": {"type": "string"},
         "name": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "sift_export",
     "description": ("Export a table or a collection for DaVinci Resolve (metadata CSV), Premiere Pro (FCP7 XML with markers), "
                     "or subtitles: format srt writes <video name>.srt for each clip with a timed transcript, into output (a folder) "
                     "or next to each video when output is omitted. files limits it to some clips."),
     "inputSchema": {"type": "object", "required": ["format"], "properties": {
         "csv": {"type": "string"}, "collection": {"type": "string"},
         "format": {"type": "string", "enum": list(export_nle.FORMATS) + ["srt"]}, "output": {"type": "string"},
         "files": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "sift_open",
     "description": "Show a table, folder or collection in the Sift app for the user to look at (starts the app if needed).",
     "inputSchema": {"type": "object", "properties": {
         "csv": {"type": "string"}, "folder": {"type": "string"}, "collection": {"type": "string"}, "q": {"type": "string"}}}},
]


def tool_templates(args):
    lang = args.get("lang", "zh")
    out = []
    for p in engine.load_profiles().values():
        out.append({"id": p["id"], "name": engine.text(p["name"], lang), "description": engine.text(p["description"], lang),
                    "reads_script_or_prompt": p["context"], "groups_takes": p["group_takes"],
                    "questions": {d: [engine.text(q["label"], lang) for q in p["questions"] if q["id"] in engine.active_questions(p, d)]
                                  for d in engine.DEPTHS}})
    return out


JOBS: dict[str, dict] = {}


def _job(kind, target, **info):
    """Run `target(job)` in the background; agents poll sift_status instead of waiting on one long call."""
    import uuid
    job = {"id": uuid.uuid4().hex[:8], "kind": kind, "status": "running", "progress": {}, "log": [],
           "cancel": threading.Event(), **info}
    JOBS[job["id"]] = job

    def body():
        try:
            job["result"] = target(job)
            job["status"] = "stopped" if job["cancel"].is_set() else "done"
        except Exception as exc:
            job["status"], job["error"] = "error", f"{type(exc).__name__}: {exc}"

    job["thread"] = threading.Thread(target=body, daemon=True, name=f"sift-{kind}")
    job["thread"].start()
    return job


def _public(job, wait=0.0):
    if wait:
        job["thread"].join(timeout=wait)
    out = {k: v for k, v in job.items() if k not in ("thread", "cancel")}
    out["job_id"] = job["id"]
    out["log"] = job["log"][-12:]
    return out


def tool_run(args):
    folder = Path(args["folder"]).expanduser()
    template = args.get("template") or "general"
    depth = args.get("depth") or "standard"
    output = Path(args["output_csv"]).expanduser() if args.get("output_csv") else engine.default_table(folder, template, create=True)
    estimate = sources.estimate(folder, output, depth)
    if output.is_file() and sources.table_busy(output):
        raise RuntimeError("This table is being written by another Sift task (the app or another agent)")
    argv = ["--input-dir", str(folder), "--profile", template, "--depth", depth, "--labels", args.get("labels") or "zh",
            "--concurrency", str(args.get("concurrency") or 2), "--output-csv", str(output)]
    if args.get("limit"):
        argv += ["--limit", str(int(args["limit"]))]
    if args.get("transcribe"):
        argv.append("--whisper")

    def work(job):
        def event(kind, data):
            if kind == "log":
                job["log"].append(data["message"])
            elif kind == "quota":
                job["quota"] = True
            job["progress"].update({k: v for k, v in data.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
        if not RUN_LOCK.acquire(blocking=False):
            raise RuntimeError("Another Sift run started by this agent is in progress")
        try:
            code = engine.main(argv, on_event=event, stop_requested=job["cancel"].is_set)
        finally:
            RUN_LOCK.release()
        return {"exit_code": code, **engine.LAST_SUMMARY}

    job = _job("run", work, csv=str(output), estimate=estimate)
    return _public(job, wait=float(args.get("wait_seconds") or 0))


def tool_status(args):
    if args.get("job_id"):
        job = JOBS.get(args["job_id"])
        if job is None:
            raise ValueError("Unknown job_id")
        return _public(job, wait=min(float(args.get("wait_seconds") or 0), 50))
    return {"jobs": [_public(j) for j in JOBS.values()]}


def tool_cancel(args):
    job = JOBS.get(args.get("job_id", ""))
    if job is None:
        raise ValueError("Unknown job_id")
    job["cancel"].set()
    return {"job_id": job["id"], "status": "stopping"}


def tool_folder(args):
    folder = Path(args["folder"]).expanduser()
    tables = []
    for table in sources.folder_tables(folder):
        rows = engine.read_catalog(table)[1]
        tables.append({"csv": str(table), "template": table.stem[5:], "clips": len(rows), "busy": sources.table_busy(table)})
    videos = sum(1 for _ in engine.scan_videos(folder, lambda exc: None)) if folder.is_dir() else 0
    return {"folder": str(folder), "videos": videos, "tables": tables}


def tool_estimate(args):
    folder = Path(args["folder"]).expanduser()
    template = args.get("template") or "general"
    return sources.estimate(folder, engine.default_table(folder, template), args.get("depth") or "standard")


def _items(args):
    """(scope, [(row, table)]) for a table, a whole folder or a collection."""
    if args.get("collection"):
        item, items = sources.collection_items(args["collection"])
        return "collection:" + item["id"], items
    if args.get("csv"):
        table = Path(args["csv"]).expanduser()
        if table.name != sources.QUICK:
            return str(table), [(r, table) for r in engine.read_catalog(table)[1]]
        return str(table), sources.merged_items(table)
    folder = Path(args["folder"]).expanduser()
    quick = ask.quick_index(folder)
    return str(quick), sources.merged_items(quick)


def _clip(row, table, score=None):
    out = {"file": row["file_path"], "name": row.get("file_name") or Path(row["file_path"]).name}
    for key in ("shot_summary", "duration_sec", "shoot_date", "orientation", "flags", "keywords", "location_name"):
        if row.get(key):
            out[key] = row[key]
    times = {k[:-6]: v for k, v in row.items() if k.endswith("_times") and v}
    if times:
        out["times"] = times
    cover = engine.thumb_path(table, row["file_path"])
    if cover.is_file():
        out["cover"] = str(cover)
    if score is not None:
        out["score"] = round(score, 3)
    return out


def tool_search(args):
    query = (args.get("query") or "").strip()
    if not query:
        raise ValueError("query is required")
    key = ask.api_key()
    tools, _ = engine.find_tools(None)
    scope, items = _items(args)
    limit = int(args.get("limit") or 20)

    def work(job):
        progress = lambda done, total: job["progress"].update(done=done, total=total)
        notes = {}
        try:
            out = asyncio.run(ask.indexed_search(scope, items, query, args.get("lang") or "zh", key, tools.get("ffmpeg"),
                                                 progress, job["cancel"].is_set, offset=int(args.get("offset") or 0)))
            found = out["matches"]
            notes = {"checked_candidates": out["checked"], "candidates": out["candidates"],
                     "more_available": out["checked"] < out["candidates"], "not_indexed": out["unindexed"]}
            if out["quota"]:
                notes["note"] = "Embedding quota ran out; clips not indexed yet were left out. Search again later."
        except Exception as exc:
            if engine.status_of(exc) not in (400, 401, 403, 404, 429):
                raise
            if len(items) > 150 and not args.get("allow_full_scan"):
                raise RuntimeError(f"The visual index is unavailable; a full scan would look at {len(items)} clips "
                                   f"(~{-(-len(items) // ask.VISUAL_BATCH)} requests). Ask the user, then pass allow_full_scan=true.")
            found = asyncio.run(ask.smart_search([r for r, _ in items], query, args.get("lang") or "zh", key, progress,
                                                 csv_for={r["file_path"]: t for r, t in items}, ffmpeg=tools.get("ffmpeg"),
                                                 stop=job["cancel"].is_set))
        table_of = {r["file_path"]: (r, t) for r, t in items}
        ranked = sorted(found.items(), key=lambda kv: -kv[1])[:limit]
        return {"query": query, "matched": len(found), **notes,
                "clips": [_clip(*table_of[p], s) for p, s in ranked if p in table_of]}

    job = _job("search", work, query=query, clips_in_scope=len(items))
    return _public(job, wait=float(args.get("wait_seconds") or 45))


def tool_ask(args):
    question = (args.get("question") or "").strip()
    if not question:
        raise ValueError("question is required")
    key = ask.api_key()
    tools, missing = engine.find_tools(None)
    if missing:
        raise RuntimeError("FFmpeg not found")
    _, items = _items(args)
    wanted = set(args.get("files") or [])
    picked = [(r, t) for r, t in items if not wanted or r["file_path"] in wanted]
    if len(picked) > int(args.get("max_clips") or 50):
        raise ValueError(f"{len(picked)} clips selected; narrow it down (files or sift_search first) or raise max_clips")

    def work(job):
        progress = lambda done, total: job["progress"].update(done=done, total=total)
        res = asyncio.run(ask.ask_videos([{"path": r["file_path"], "duration": ask._float(r.get("duration_sec"))} for r, _ in picked],
                                         question, args.get("lang") or "zh", key, tools, progress, job["cancel"].is_set))
        return {"question": question, "answers": [{"file": p, "yes": v >= 0.5, "p": round(v, 3)} if isinstance(v, float)
                                                  else {"file": p, "error": v} for p, v in res.items()]}

    job = _job("ask", work, question=question, clips=len(picked))
    return _public(job, wait=float(args.get("wait_seconds") or 45))


def tool_collection(args):
    action = args.get("action") or "list"
    if action == "list":
        return {"collections": [{"id": c["id"], "name": c["name"], "count": len(c["items"])} for c in sources.collections()]}
    if action == "delete":
        sources.collection_delete(args["id"])
        return {"deleted": args["id"]}
    item = sources.collection_save(args.get("id"), args.get("name"),
                                   args.get("files") if action == "add" else (), args.get("files") if action == "remove" else ())
    return {"id": item["id"], "name": item["name"], "count": len(item["items"])}


def tool_open(args):
    """Show something in the Sift app window (starts the app when it is not running)."""
    import urllib.parse
    import webbrowser
    params = {k: args[k] for k in ("csv", "folder", "collection", "q") if args.get(k)}
    try:
        known = json.loads((engine.USER_HOME / "workspace.json").read_text(encoding="utf-8"))
        url = known["url"] + "?" + urllib.parse.urlencode(params)
        webbrowser.open(url)
        return {"opened": url}
    except (OSError, ValueError, KeyError):
        import subprocess
        import workspace
        cmd = [*workspace.self_command()]
        if args.get("folder"):
            cmd += ["--input-dir", args["folder"]]
        if args.get("csv"):
            cmd += ["--output-csv", args["csv"]]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"started": True}


def tool_query(args):
    import workspace  # reuse the same grouping rules as the app
    if args.get("csv"):
        path = Path(args["csv"]).expanduser()
        items = sources.merged_items(path) if path.name == sources.QUICK else [(r, path) for r in engine.read_catalog(path)[1]]
    else:
        items = sources.merged_items(ask.quick_index(Path(args["folder"]).expanduser()))
    profiles = engine.load_profiles()
    wanted, terms = args.get("filter") or "all", (args.get("search") or "").casefold().split()
    limit = int(args.get("limit") or 50)
    matches = []
    for row, table in items:
        profile = profiles.get(row.get("profile"))
        view = workspace.describe_row(profile, row, "zh", table)
        if wanted != "all" and wanted not in view["groups"]:
            continue
        if terms and not all(t in " ".join(row.values()).casefold() for t in terms):
            continue
        clip = {k: v for k, v in row.items() if v and not k.endswith(("_p", "_conf"))}
        cover = engine.thumb_path(table, row["file_path"])
        if cover.is_file():
            clip["cover"] = str(cover)
        matches.append(clip)
    return {"total": len(items), "matched": len(matches), "clips": matches[:limit]}


def tool_export(args):
    if args.get("format") == "srt":
        if args.get("collection"):
            _, items = sources.collection_items(args["collection"])
        else:
            table = Path(args["csv"]).expanduser()
            items = [(r, table) for r in engine.read_catalog(table)[1]]
        wanted = set(args.get("files") or [])
        picked = [(r["file_path"], t) for r, t in items if not wanted or r["file_path"] in wanted]
        folder = Path(args["output"]).expanduser() if args.get("output") else None
        if folder is not None:
            folder.mkdir(parents=True, exist_ok=True)
        result = sources.export_subtitles(picked, folder)
        if result["missing"]:
            result["note"] = "Clips without timed transcripts: run sift_run again with transcription to create them."
        return result
    if args.get("collection"):
        path = sources.collection_csv(args["collection"])
    else:
        path = Path(args["csv"]).expanduser()
    target = export_nle.export(path, args["format"], Path(args["output"]).expanduser() if args.get("output") else None)
    return {"file": str(target)}


HANDLERS = {"sift_templates": tool_templates, "sift_run": tool_run, "sift_status": tool_status, "sift_cancel": tool_cancel,
            "sift_folder": tool_folder, "sift_estimate": tool_estimate, "sift_query": tool_query, "sift_search": tool_search,
            "sift_ask": tool_ask, "sift_collection": tool_collection, "sift_export": tool_export, "sift_open": tool_open}


def handle(message):
    method, mid = message.get("method"), message.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": message.get("params", {}).get("protocolVersion", PROTOCOL),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "sift", "title": "Sift by ThinkDust", "version": engine.__version__}}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params", {})
        handler = HANDLERS.get(params.get("name"))
        if handler is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "Unknown tool"}}
        try:
            with redirect_stdout(io.StringIO()):  # keep stdout clean for JSON-RPC
                result = handler(params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=1)}]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "isError": True, "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}]}}
    if mid is None:
        return None  # notification
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main():
    out = sys.stdout
    sys.stdout = sys.stderr  # background jobs may print; only JSON-RPC goes to the real stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(json.loads(line))
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            out.write(json.dumps(reply, ensure_ascii=False) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
