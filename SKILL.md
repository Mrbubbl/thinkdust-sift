---
name: sift
description: Run Sift by ThinkDust to answer a checklist of questions about every video in a folder (on-set check, privacy check, AI video and HeyGen-style avatar QA, footage organizing) with Gemini Decisions, then search or review the resulting CSV. Use when asked to sort, tag, screen or privacy-check video footage, resume a Sift run, or find clips in an existing Sift CSV.
---

# Sift

The scripts sit next to this file. Installation and the desktop workspace are described in [README.md](README.md).

- List templates with `python sift.py --list-profiles`. Pick the one that matches the request: `shoot-check` for unusable takes and on-set problems, `privacy` before publishing, `ai-video-qa` for generated clips, `general` or a genre template (`vlog`, `interview`, `event`, `wedding`, `product`, `talking-head`, `screen-recording`, `campus`) for organizing.
- Pick a depth with `--depth lite|standard|deep`: lite for a quick first pass over many clips, deep for usable/highlight ranges and take grouping. Start lite on large folders.
- For AI avatar (HeyGen, D-ID, Synthesia) or generated clips, use `ai-avatar` or `ai-video-qa`; a same-name `.script.txt` or `.prompt.txt` next to a video is checked against it.
- Process a folder with `python sift.py --input-dir "<folder>" --profile <id>`. Add `--dry-run` to try 10 clips, `--labels en` for English labels, `--whisper` for local transcription when faster-whisper is installed. Without `--output-csv` the table is `<folder>/sift-<id>.csv`. Running again with the same CSV resumes; a different template needs a new CSV.
- To answer questions about results, read the CSV (UTF-8 with BOM) instead of running Gemini again. `flags` lists answers needing attention, `needs_review` lists low-confidence questions, `<question>_times` holds time ranges for timeline templates. Report original file paths.
- Credentials come from `GEMINI_API_KEY` in the environment or `.env`. Never commit `.env`, footage, CSVs, `*.thumbs/` or `*.errors.log`.
- Report added, skipped, flagged, to-review and failed counts from the run summary. Per-clip failures are in `<csv-name>.errors.log`.
- Export for editors with `python export_nle.py <csv> --format resolve|premiere`. An MCP server (`mcp_server.py`) offers the same through tools; see docs/agents.md.
- Start the browser workspace with `python workspace.py` when the user wants to watch progress, browse thumbnails or review clips.
