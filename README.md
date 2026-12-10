<p align="left"><img src="assets/thinkdust-mark.svg" width="44" alt="ThinkDust"></p>

# Sift

**Know which clips are usable minutes after you shoot.** Sift runs a checklist of closed questions over every video in a folder, such as "is it out of focus?", "is a licence plate readable?" or "what kind of shot is this?", and writes the answers to a spreadsheet with a confidence for each one. Clips the model is unsure about go to a review queue so a person can confirm them.

Made by [ThinkDust AI](https://thinkdustai.com). Free and open source (MIT). Website and downloads: **[thinkdustai.com/sift](https://thinkdustai.com/sift/)**

[中文说明](README.zh-CN.md)

Find a shot in one sentence, across a whole folder, even before sifting:

![Search by describing the shot](docs/screenshots/sift-search.webp)

Sifted clips sorted by tags, speech, B-roll and unusable takes; open one to see every answer and its transcript:

![The sifted library](docs/screenshots/sift-library.webp)

<sub>The footage in these screenshots is illustrative.</sub>

## Why it is fast

Sift uses **Gemini Decisions** (`gemini-decision-1`). The model does not write descriptions. It scores a list of options in one pass and returns calibrated probabilities, so there is nothing to generate and nothing to parse. One request can answer every question in a template at once. Sift sends a 1 fps, 360p proxy of each clip, so originals never leave your computer.

## Scenario templates

| Template | What it answers |
| --- | --- |
| On-set check | Unusable takes, focus, exposure, shake, gear in frame, bystanders looking at the lens, missing handles, sound problems |
| Privacy check | Faces, children, licence plates, addresses, shipping labels, private info on screens, ID and bank cards, badges, spoken personal details. Checked every 10 seconds, with time ranges |
| AI avatar video QA | For HeyGen, D-ID, Synthesia and similar: lip sync, face artefacts, robotic voice, mispronunciation, gaze, keying, captions, and whether the video matches its script |
| AI video QA | Whether the clip matches its prompt, malformed hands, warped faces, garbled text, objects popping in and out, impossible motion, identity drift, watermarks, flicker |
| General footage | Unusable clips, sound, language, scene, shot type and a 1–5 usability score |
| Lifestyle and travel vlog | Talking to camera, daily moments, scenery and food details, selfie angle |
| Interviews | Answers, questions, reactions and context shots, eyeline and sound issues |
| Events and performances | Stage, audience, booths and networking, plus highlight moments |
| Weddings | Getting ready, ceremony, vows and rings, speeches, reception, portraits, guests, details |
| Product and tutorial | Presenter, demo, in-use and detail shots, product visibility, reflections |
| Screen recordings | Which kind of app, private windows that slipped in, dead air. Checked every 20 seconds |
| Talking head and selling | Eye contact, reading a script, fumbles, price mentioned, call to action, product on screen |
| Campus and education | Campus, library, lab, classroom, fair and city scenes, with schools and activities read from folder names |

Every template is a YAML file in `profiles/`. To change one, use **Make my own copy** in the app, or copy the file to `~/.thinkdust-sift/profiles/` and edit it. A file with the same `id` replaces the built-in one.

## Get started

**The app (no Python, no terminal).** Download `Sift-Windows.zip` from Releases, unzip, and double-click `Sift`. FFmpeg is included. Paste your Gemini API key under **More settings** and click **Remember**. To build the app yourself on Windows, double-click `build_windows.cmd`: it creates `dist\Sift` and a desktop shortcut.

**Mac.** Download `Sift-macOS-AppleSilicon.zip` (M1–M4) or `Sift-macOS-Intel.zip`, unzip and drag `Sift.app` into Applications. Build both packages from Actions → Build Sift for macOS. These builds use FFmpeg installed on the recipient’s Mac (for example via Homebrew). The app is not signed: the first time, right-click it and choose Open, or allow it under System Settings > Privacy & Security. Sift runs from the menu bar side (no Dock icon) and opens in your browser; for agents, the server is `Sift.app/Contents/MacOS/sift-cli --mcp`.

**From source:**


You need Python 3.11 or newer, [FFmpeg](https://ffmpeg.org/download.html), and a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey). The Gemini Developer API has a free tier; check your project's current limits on the AI Studio rate-limit page.

1. Download or clone this repository.
2. Windows: double-click `start_windows.cmd`. macOS: double-click `start_mac.command` (the first time, right-click and choose Open). The first run sets up a `.venv` folder.
3. The workspace opens in your browser. Paste your API key under **More settings**, or copy `.env.example` to `.env` and fill in `GEMINI_API_KEY`.
4. Pick a scenario, choose a footage folder and start with **Try 10 clips**.

Install FFmpeg with `winget install ffmpeg` on Windows or `brew install ffmpeg` on macOS. If Sift still cannot find it, point to its folder under **More settings**.

## Three depths

| Depth | What it does | When |
| --- | --- | --- |
| Lite | Only the key questions of a template, on a 0.5 fps, 240p proxy | First pass over a full card or drive |
| Standard | The whole template | Most runs |
| Deep | Checks every 15 seconds and records usable and highlight ranges, groups repeated takes and marks the best one, transcribes if Whisper is installed | Interviews, talking heads, anything you will cut from |

Each question in a template declares the lowest depth that asks it (`depth: lite`, `standard` or `deep`).

## Scripts and prompts (HeyGen and other AI video tools)

Save a text file next to a video with the same name, such as `intro.mp4` + `intro.script.txt` or `shot_03.mp4` + `shot_03.prompt.txt`. Templates with `context: true` (AI avatar QA, AI video QA, talking head) send it with the video, so Sift can tell you whether the avatar said what the script says or the generated clip follows its prompt.

## Working with results

- **Library**: thumbnails, filters (to review, flagged, highlights, speech, B-roll, unusable), search across names, labels and transcripts, and an inline player. For timeline templates, click a time range to jump there.
- **Review queue**: only the low-confidence answers. Press 1–9 to choose, Enter to confirm and move on, → to skip. Corrections are written back to the CSV.
- **Export**: copy the clips in the current filter to another folder (originals are never moved), or save them as a new CSV.
- **Send to your editor**: export the current filter as a DaVinci Resolve metadata CSV (File > Import Metadata To > Media Pool) or as a Premiere Pro XML bin whose clips carry markers for usable, highlight and flagged ranges. Both formats can also be made with `python export_nle.py <table.csv> --format resolve|premiere`.
- **Log your decisions**: rate a clip, set its status (to edit, selected, used, rejected, blurred), note which edit used it, and add notes. These are saved in the table.
- **Resume**: run again with the same CSV and Sift skips clips it has already done. Stopping is safe at any time.

## Command line

```bash
python sift.py --list-profiles
python sift.py --input-dir "/Volumes/Card/DCIM" --profile shoot-check --dry-run
python sift.py --input-dir "D:\Footage" --profile privacy --labels en --concurrency 2
```

`--dry-run` processes at most 10 new clips. The CSV goes inside the footage folder as `sift-<template>.csv` unless you pass `--output-csv`.

Optional local transcription: `pip install -r requirements-whisper.txt`, then turn on **Transcribe speech** (or pass `--whisper`). It runs on your computer and only transcribes clips whose sound was labelled as speech.

## The CSV

One row per clip, in four groups:

- **Identity**: `file_path`, `file_name`, `rel_path`, `card` (first folder level), `fingerprint` (size plus the first and last MiB, so a clip is recognised after a move or a drive-letter change), `duplicate_of`.
- **Shoot and file**: `shoot_date`, `shoot_time`, `duration_sec`, `orientation`, `resolution`, `fps`, `video_codec`, `bitrate_mbps`, `color` (SDR, HDR HLG, HDR PQ), `camera`, `timecode`, `audio_channels`, `gps`, `file_size_mb`, `context_file`, plus any folder tags the template defines.
- **Answers**: for each question the answer and its confidence (`_conf`); yes/no questions add the probability (`_p`) and, for flags, time ranges (`_times`). `usable_ranges` and `highlight_ranges` come from deep runs.
- **Workflow and provenance**: `take_group`, `best_take`, `flags`, `needs_review`, `reviewed`, `rating`, `status`, `used_in`, `notes`, `transcript`, `model`, `template_version`, `analyzed_at`.

Tables made by an older version are upgraded in place the next time you run them. The file is UTF-8 with BOM so Excel opens it correctly.

## Writing a template

```yaml
id: my-check
name: {zh: 我的检查, en: My check}
description: {zh: ..., en: ...}
timeline_seconds: 0        # > 0 checks every N seconds and records time ranges
review_below: 0.6          # answers below this confidence go to the review queue
questions:
  - id: logo
    type: yes_no           # yes_no, choice or score
    label: {zh: 客户 logo, en: Client logo}
    ask: {zh: 画面里能看到客户的 logo 吗？, en: Is the client's logo visible?}
    flag: true             # "yes" counts as needing attention
    threshold: 0.5
  - id: shot
    type: choice
    scope: visual          # all, audio or visual
    label: {zh: 景别, en: Framing}
    ask: {zh: 这个镜头是什么景别？, en: How is this shot framed?}
    options:
      wide: {zh: 远景, en: Wide, tags: [establishing]}
      close: {zh: 特写, en: Close-up}
```

Option tags the app understands: `speech`, `silent`, `junk`, `establishing`, `flag`, and `lang_zh` / `lang_en` / `lang_mixed` for transcription.

## Privacy

Sift sends low-resolution proxies to Google's Gemini API. Under Google's terms, content sent through the free tier may be used to improve Google's products. For footage of clients, students or anyone who has not agreed to that, use a paid tier. Sift is a first pass, not a guarantee: the privacy template flags generously, but a person should still check anything before it is published.

## Use from Codex, Antigravity, WorkBuddy or Claude

Open the **Agents** tab in the app and click **Connect** next to Codex, Antigravity, WorkBuddy or Claude Desktop: Sift writes the agent's config (keeping a `.bak`), then you restart that app. Claude Code gets a ready-to-paste command. Under the hood `sift-cli --mcp` (or `python app.py --mcp`) is an MCP server with four tools: list templates, sift a folder, query a table and export for an editor. Setup for each agent is in [docs/agents.md](docs/agents.md); notes for agents are in [AGENTS.md](AGENTS.md). You can also put this folder in a skills directory so `SKILL.md` sits at its root.

---

Sift · [ThinkDust AI](https://thinkdustai.com) · MIT License

### Processing speed and clip locations

Lite and non-timeline Standard runs can build a proxy from a matching DJI LRF. Timeline templates such as Privacy Check build from the original and send multiple segment requests. Privacy Check targets 10-second segments in Standard mode. The run log distinguishes local budget waits from service retries and reports batch elapsed time.

Library cards and the CSV include the source folder. When the original contains supported location tags, the CSV also includes recorded coordinates (`gps`) and a place name (`location_name`). Missing tags leave these fields empty. Sift makes no external address lookup.
