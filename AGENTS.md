# Sift by ThinkDust · notes for coding agents

This folder is a self-contained tool. Codex, Antigravity, Claude Code and similar agents can drive it in two ways.

## 1. MCP server (recommended)

`mcp_server.py` speaks MCP over stdio and needs nothing beyond `requirements.txt`. Tools:

| Tool | Use |
| --- | --- |
| `sift_folder` | Start here: how many videos a folder holds and which result tables exist |
| `sift_templates` | Scenario templates and the questions asked at each depth |
| `sift_estimate` | New clips, Gemini requests and minutes a run would take — ask the user before large runs |
| `sift_run` | Start sifting in the background; returns a `job_id` immediately. `transcribe: true` adds local speech transcripts and subtitles |
| `sift_status` / `sift_cancel` | Progress or result of a background job (`wait_seconds` up to 50); stop it |
| `sift_search` | Describe a shot in plain words; works on a whole folder even before sifting (visual index of frames, text and transcripts + Gemini check of the best 32). If `more_available`, call again with `offset` |
| `sift_ask` | One new yes/no question about specific clips (Gemini watches them again; keep it small) |
| `sift_query` | Read results without calling Gemini: `filter`, `search`, `limit`; by `csv` or whole `folder` |
| `sift_collection` | Collections of picked clips on this computer: `list`, `create`, `add`, `remove`, `delete` |
| `sift_export` | DaVinci Resolve metadata CSV, Premiere Pro XML with markers, or `srt` subtitles (next to each video or into a folder), from a table or a collection |
| `sift_open` | Show a folder, table or collection in the Sift app for the user |

Setup for each agent is in [docs/agents.md](docs/agents.md).

## 2. Command line

```bash
python sift.py --list-profiles
python sift.py --input-dir "<folder>" --profile shoot-check --depth lite --limit 10 --json
python export_nle.py "<folder>/sift-shoot-check.csv" --format premiere
```

`--json` prints a one-line JSON summary to stdout at the end; progress goes to stderr.

## Typical flow

1. `sift_folder` → see what exists. 2. `sift_search` "a person walking on a snowy mountain" → files with scores and covers.
3. Optionally `sift_ask` on those files. 4. `sift_collection` add the picks → `sift_export` premiere → `sift_open` to show the user.
For new footage: `sift_estimate` → confirm with the user → `sift_run` → poll `sift_status`.

## Rules for agents

- The key comes from `GEMINI_API_KEY` (environment or `.env` in this folder). Never print it, commit it or write it anywhere else.
- Answer questions about results from the CSV; do not run Gemini again for something already in the table.
- Start with `depth: lite` and a `limit` on large folders. Call `sift_estimate` and ask the user before runs of more than ~50 new clips.
- Long work runs in the background: poll `sift_status` instead of calling `sift_run` again.
- If a table is busy (the app or another agent is writing it), wait; do not write to it.
- Results never move or delete footage. Copying selected clips is done from the app or by the user.
- A different template needs a different CSV. Re-running with the same CSV resumes and skips finished clips.
- Result tables live in one place (default `Documents/Sift 结果表格`, set in the app's Settings or `SIFT_TABLES`), one subfolder per footage folder with a `来源文件夹.txt` naming it. Tables that older versions kept inside a footage folder are still used.
