# Sift by ThinkDust · notes for coding agents

This folder is a self-contained tool. Codex, Antigravity, Claude Code and similar agents can drive it in two ways.

## 1. MCP server (recommended)

`mcp_server.py` speaks MCP over stdio and needs nothing beyond `requirements.txt`. Tools:

| Tool | Use |
| --- | --- |
| `sift_templates` | List scenario templates and the questions asked at each depth |
| `sift_run` | Sift a folder: `folder`, `template`, `depth` (`lite` / `standard` / `deep`), `limit`, `output_csv`, `labels` |
| `sift_query` | Read a result CSV: `filter` (`review`, `flagged`, `highlight`, `speech`, `broll`, `junk`, `best_take`, `portrait`, `landscape`, `duplicate`), `search`, `limit` |
| `sift_export` | Write a DaVinci Resolve metadata CSV (`resolve`) or a Premiere Pro XML with markers (`premiere`) |

Setup for each agent is in [docs/agents.md](docs/agents.md).

## 2. Command line

```bash
python sift.py --list-profiles
python sift.py --input-dir "<folder>" --profile shoot-check --depth lite --limit 10 --json
python export_nle.py "<folder>/sift-shoot-check.csv" --format premiere
```

`--json` prints a one-line JSON summary to stdout at the end; progress goes to stderr.

## Rules for agents

- The key comes from `GEMINI_API_KEY` (environment or `.env` in this folder). Never print it, commit it or write it anywhere else.
- Answer questions about results from the CSV; do not run Gemini again for something already in the table.
- Start with `depth: lite` and a `limit` on large folders, then ask before a full deep run: deep sends many more requests.
- Results never move or delete footage. Copying selected clips is done from the app or by the user.
- A different template needs a different CSV. Re-running with the same CSV resumes and skips finished clips.
