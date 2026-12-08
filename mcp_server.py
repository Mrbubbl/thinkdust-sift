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

import export_nle
import sift as engine

PROTOCOL = "2025-06-18"
RUN_LOCK = threading.Lock()

TOOLS = [
    {
        "name": "sift_templates",
        "description": "List Sift scenario templates (id, name, depth levels and the questions each one asks).",
        "inputSchema": {"type": "object", "properties": {"lang": {"type": "string", "enum": ["zh", "en"]}}},
    },
    {
        "name": "sift_run",
        "description": ("Analyze every video in a folder with a scenario template using Gemini Decisions and write one CSV "
                        "row per clip. Re-running with the same CSV resumes. Use limit to try a few clips first. "
                        "Long folders can take a while; prefer depth 'lite' for a quick pass."),
        "inputSchema": {"type": "object", "required": ["folder"], "properties": {
            "folder": {"type": "string", "description": "Absolute path of the footage folder"},
            "template": {"type": "string", "description": "Template id from sift_templates, default general"},
            "depth": {"type": "string", "enum": list(engine.DEPTHS), "description": "lite, standard or deep"},
            "limit": {"type": "integer", "description": "Process at most this many new clips (0 = all)"},
            "output_csv": {"type": "string", "description": "Optional CSV path; default <folder>/sift-<template>.csv"},
            "labels": {"type": "string", "enum": ["zh", "en"]},
            "concurrency": {"type": "integer"}}},
    },
    {
        "name": "sift_query",
        "description": ("Read a Sift CSV and return matching clips. filter: all, review, flagged, highlight, speech, broll, "
                        "junk, portrait, landscape, best_take, duplicate. search matches any text in the row."),
        "inputSchema": {"type": "object", "required": ["csv"], "properties": {
            "csv": {"type": "string"}, "filter": {"type": "string"}, "search": {"type": "string"},
            "limit": {"type": "integer"}}},
    },
    {
        "name": "sift_export",
        "description": "Export a Sift CSV for DaVinci Resolve (metadata CSV) or Premiere Pro (FCP7 XML with markers).",
        "inputSchema": {"type": "object", "required": ["csv", "format"], "properties": {
            "csv": {"type": "string"}, "format": {"type": "string", "enum": list(export_nle.FORMATS)},
            "output": {"type": "string"}}},
    },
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


def tool_run(args):
    argv = ["--input-dir", args["folder"], "--profile", args.get("template") or "general",
            "--depth", args.get("depth") or "standard", "--labels", args.get("labels") or "zh",
            "--concurrency", str(args.get("concurrency") or 2)]
    if args.get("limit"):
        argv += ["--limit", str(int(args["limit"]))]
    if args.get("output_csv"):
        argv += ["--output-csv", args["output_csv"]]
    log = []
    if not RUN_LOCK.acquire(blocking=False):
        raise RuntimeError("Another Sift run is in progress")
    try:
        code = engine.main(argv, on_event=lambda kind, data: log.append(data["message"]) if kind == "log" else None)
    finally:
        RUN_LOCK.release()
    return {"exit_code": code, **engine.LAST_SUMMARY, "log": log[-15:]}


def tool_query(args):
    path = Path(args["csv"]).expanduser()
    _, rows = engine.read_catalog(path)
    import workspace  # reuse the same grouping rules as the app
    pid = next((r.get("profile") for r in rows if r.get("profile")), None)
    profile = engine.load_profiles().get(pid)
    lang = engine.detect_label_lang(profile, rows) if profile else "zh"
    wanted, terms = args.get("filter") or "all", (args.get("search") or "").casefold().split()
    limit = int(args.get("limit") or 50)
    matches = []
    for row in rows:
        view = workspace.describe_row(profile, row, lang, path)
        if wanted != "all" and wanted not in view["groups"]:
            continue
        if terms and not all(t in " ".join(row.values()).casefold() for t in terms):
            continue
        matches.append({k: v for k, v in row.items() if v and not k.endswith(("_p", "_conf"))})
    return {"total": len(rows), "matched": len(matches), "clips": matches[:limit]}


def tool_export(args):
    target = export_nle.export(Path(args["csv"]).expanduser(), args["format"],
                               Path(args["output"]).expanduser() if args.get("output") else None)
    return {"file": str(target)}


HANDLERS = {"sift_templates": tool_templates, "sift_run": tool_run, "sift_query": tool_query, "sift_export": tool_export}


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
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(json.loads(line))
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
