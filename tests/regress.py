"""End-to-end regression test for Sift: workspace HTTP API, MCP server and the browser UI.

Runs offline: the Gemini SDK client is replaced by tests/fake_gemini.py. Needs ffmpeg on PATH.
    python tests/regress.py            # backend + MCP
    python tests/regress.py --ui       # also the UI in headless Chromium (needs playwright)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = Path(tempfile.mkdtemp(prefix="sift-regress-"))
os.environ["SIFT_HOME"] = str(WORK / "home")
os.environ["SIFT_TABLES"] = str(WORK / "tables")
os.environ.pop("FAKE_GEMINI_FAIL", None)
sys.path[:0] = [str(ROOT), str(HERE)]

import fake_gemini  # noqa: E402

fake_gemini.install()
import sift as engine  # noqa: E402
import workspace  # noqa: E402

workspace.open_path = lambda *a, **k: None  # never open Finder/Explorer windows during tests

RESULTS: list[tuple[str, bool, str]] = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)[:300]))
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  -> {detail}"), flush=True)
    return ok


def make_video(path: Path, color: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=320x240:d=3",
                    "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-shortest", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)], check=True)


FX = WORK / "footage"
A, B, C = FX / "A", FX / "B", FX / "C"
for p, c in [(A / "snow_walk_mountain.mp4", "white"), (A / "city_night.mp4", "navy"), (A / "beach_day.mp4", "yellow"),
             (B / "forest_trail.mp4", "green"), (B / "snow_ridge.mp4", "white"),
             (C / "desk.mp4", "gray"), (C / "street.mp4", "red")]:
    make_video(p, c)

# ---------------------------------------------------------------- start the workspace server
threading.Thread(target=workspace.main, args=(["--no-browser", "--port", "0"],), daemon=True).start()
marker = engine.USER_HOME / "workspace.json"
for _ in range(100):
    if marker.is_file():
        break
    time.sleep(0.1)
URL = json.loads(marker.read_text())["url"]
HOST = URL.split("/")[2]


def get(name):
    with urllib.request.urlopen(URL + name, timeout=30) as r:
        return json.loads(r.read())


def post(action, data=None):
    body = json.dumps(data or {}).encode()
    req = urllib.request.Request(URL + action, body, {"Content-Type": "application/json", "Origin": "http://" + HOST})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def wait_run(timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        st = get("state")
        if not st.get("running"):
            return st
        time.sleep(0.4)
    return get("state")


def wait_ask(timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        st = post("ask_status")
        if st.get("status") != "running":
            return st
        time.sleep(0.3)
    return post("ask_status")


def ids_named(lib, *names):
    return [r["id"] for r in lib["rows"] if any(n in r.get("name", "") + r.get("path", "") for n in names)]


print("backend")
cfg = get("config")
check("config reports version", cfg.get("version") == engine.__version__, cfg)
check("health ok", "key" in get("health"), get("health"))

# quick index + library before any sifting
q = post("quick_index", {"input": str(A)})
lib = post("library", {"output": q["output"]})
check("quick index lists every video", lib.get("total") == 3, lib)
check("quick view is merged ('all')", lib.get("all") is True, lib.keys())
ft = post("folder_tables", {"input": str(A)})
check("folder_tables counts videos", ft.get("videos") == 3, ft)
cov = post("make_covers", {"output": q["output"]})
check("make_covers schedules covers", cov.get("todo") == 3, cov)
time.sleep(3)
lib = post("library", {"output": q["output"]})
check("covers appear in quick view", all(r.get("thumb") for r in lib["rows"]), [r.get("thumb") for r in lib["rows"]])

# estimate -> run -> estimate
est = post("estimate", {"input": str(A), "output": str(A / "sift-general.csv"), "depth": "lite"})
check("estimate before run", est.get("new") == 3 and est.get("done") == 0 and est.get("requests") == 3, est)
r = post("start", {"input": str(A), "output": str(A / "sift-general.csv"), "profile": "general", "depth": "lite", "labels": "zh"})
check("start accepted", "error" not in r, r)
st = wait_run()
check("run finishes", st.get("status") == "done", {k: st.get(k) for k in ("status", "counts", "errors", "log")})
table = A / "sift-general.csv"
_, rows = engine.read_catalog(table)
check("table has one row per clip", len(rows) == 3, len(rows))
est = post("estimate", {"input": str(A), "output": str(table), "depth": "lite"})
check("estimate after run: nothing new", est.get("new") == 0 and est.get("done") == 3, est)
lib = post("library", {"output": str(table)})
check("table library", lib.get("total") == 3 and lib.get("missing") == 0 and lib.get("busy") is False, {k: lib.get(k) for k in ("total", "missing", "busy")})
lib_q = post("library", {"output": q["output"]})
merged = next((r for r in lib_q["rows"] if "snow_walk" in r.get("path", "")), {})
import sources  # noqa: E402
borrowed = {r["file_path"]: r for r, _ in sources.merged_items(Path(q["output"]))}
check("quick view borrows the sifted analysis", all(r.get("fingerprint") and r.get("profile") == "general" for r in borrowed.values()) and lib_q["total"] == 3,
      list(borrowed.values())[:1])

# AI search: visual index path
srch = post("smart_search", {"output": q["output"], "query": "在雪山散步的镜头"})
done = wait_ask()
snow_id = ids_named(lib_q, "snow_walk")[0]
check("AI search (index) finds the snowy clip", done.get("status") == "done" and [m[0] for m in done.get("matches", [])] == [snow_id], done)
check("AI search used the visual index", done.get("engine") == "index", done.get("engine"))
index_files = list((engine.USER_HOME / "index").glob("*.json"))
check("visual index saved on this computer", len(index_files) == 1, index_files)
calls = fake_gemini.CALLS["embed"]
post("smart_search", {"output": q["output"], "query": "snow mountain walk"})
wait_ask()
check("second search reuses the index (only the query is embedded)", fake_gemini.CALLS["embed"] == calls + 1, fake_gemini.CALLS)

# AI search: fallback when embedding is unavailable
os.environ["FAKE_GEMINI_FAIL"] = "embed"
post("smart_search", {"output": str(table), "query": "雪地 snow"})
done = wait_ask()
os.environ.pop("FAKE_GEMINI_FAIL")
check("AI search falls back to frame scan", done.get("engine") == "scan" and [m[0] for m in done.get("matches", [])] == [snow_id], done)

# ask on a real table writes a column
lib = post("library", {"output": str(table)})
r = post("ask_start", {"output": str(table), "ids": [x["id"] for x in lib["rows"]], "question": "画面里有人吗"})
done = wait_ask()
cols, _ = engine.read_catalog(table)
check("ask writes a column into the table", done.get("status") == "done" and any("画面里有人吗" in c for c in cols), (done, cols[-3:]))

# collections across folders
post("quick_index", {"input": str(B)})
libB = post("library", {"output": str(engine.table_dir(B) / "sift-quick.csv")})
col = post("collection_save", {"name": "雪景", "ids": ids_named(libB, "snow_ridge")})
lib = post("library", {"output": str(table)})
col = post("collection_save", {"name": "雪景", "ids": [snow_id]})
check("collection saved with clips from two folders", col.get("count") == 2, col)
cols_list = post("collections")["collections"]
check("collections listed", len(cols_list) == 1 and cols_list[0]["name"] == "雪景", cols_list)
check("collections stored locally", (engine.USER_HOME / "collections.json").is_file())
libC = post("library", {"collection": col["id"]})
check("open collection", libC.get("total") == 2 and libC.get("collection", {}).get("name") == "雪景", libC.get("total"))
exp = WORK / "export.csv"
r = post("export", {"collection": col["id"], "target": str(exp), "ids": [x["id"] for x in libC["rows"]]})
check("export a collection", r.get("exported") == 2 and exp.is_file(), r)
r = post("nle", {"collection": col["id"], "format": "premiere", "ids": [x["id"] for x in libC["rows"]]})
check("Premiere XML from a collection", r.get("path") and Path(r["path"]).is_file(), r)
sel = post("collection_save", {"id": col["id"], "remove_ids": [snow_id]})
check("remove from collection", sel.get("count") == 1, sel)

# projects
pr = post("project_save", {"name": "冬季项目", "folders": [str(A), str(B)]})
libP = post("library", {"project": pr["id"]})
check("project shows clips of both folders", libP.get("total") == 5 and libP.get("project", {}).get("name") == "冬季项目", libP.get("total"))
check("projects stored locally", (engine.USER_HOME / "projects.json").is_file())

# busy guard + remove
with table.open("rb+") as hold:
    engine.lock_catalog(hold)
    busy = post("library", {"output": str(table)})
    rem = post("remove", {"output": str(table), "ids": [snow_id]})
check("busy table is detected", busy.get("busy") is True, busy.get("busy"))
check("remove refuses a busy table", rem.get("error") == "busy_csv", rem)
post("library", {"output": str(table)})
rem = post("remove", {"output": str(table), "ids": ids_named(post("library", {"output": str(table)}), "beach")})
check("remove one record", rem.get("removed") == 1, rem)
est = post("estimate", {"input": str(A), "output": str(table), "depth": "lite"})
check("removed clip counts as new again", est.get("new") == 1, est)

# relink after moving the drive
A2 = FX / "A-moved"
shutil.move(str(A), str(A2))
lib = post("library", {"output": str(A2 / "sift-general.csv")})
check("moved footage reported missing", lib.get("missing") == 2, lib.get("missing"))
rl = post("relink", {"output": str(A2 / "sift-general.csv"), "folder": str(A2)})
lib = post("library", {"output": str(A2 / "sift-general.csv")})
check("relink fixes paths", rl.get("fixed") == 2 and lib.get("missing") == 0, (rl, lib.get("missing")))
check("relink keeps the covers", all(r.get("thumb") for r in lib["rows"]), [r.get("thumb") for r in lib["rows"]])
_, relinked = engine.read_catalog(A2 / "sift-general.csv")
check("relink updates the folder column too", all(r["source_folder"] == engine.source_folder(r["file_path"]) for r in relinked),
      [r["source_folder"] for r in relinked])
libQ2 = post("library", {"output": str(engine.table_dir(A2) / "sift-quick.csv")})
check("relink also fixes the folder's other tables", libQ2.get("missing") == 0, libQ2.get("missing"))

# queue: two folders one after another
post("queue_set", {"folders": [str(C)]})
post("start", {"input": str(B), "output": "", "profile": "general", "depth": "lite", "labels": "zh"})
st = wait_run()
time.sleep(1)
st = wait_run()
check("queued folder runs after the first", engine.default_table(B, "general").is_file() and engine.default_table(C, "general").is_file(),
      [str(p) for p in (WORK / "tables").rglob("*.csv")])

# one place for all tables
check("new tables go to the central place, one subfolder per footage folder",
      engine.default_table(B, "general").parent.parent == WORK / "tables" and engine.default_table(B, "general").parent.name.startswith("B-"))
check("each subfolder says which footage folder it belongs to", engine.folder_of_tables(engine.table_dir(B)) == B.resolve())
check("no tables written into the footage folder", not list(B.glob("sift-*.csv")), list(B.glob("sift-*.csv")))
libBt = post("library", {"output": str(engine.default_table(B, "general"))})
check("library reports the footage folder of a central table", libBt.get("folder") == str(B.resolve()), libBt.get("folder"))
ftB = post("folder_tables", {"input": str(B)})
check("folder lists its central tables", {t["profile"] for t in ftB["tables"]} >= {"general", "quick"}, ftB["tables"])
check("older tables kept inside a footage folder still belong to it", any(t["path"] == str(A2 / "sift-general.csv") for t in post("folder_tables", {"input": str(A2)})["tables"]))
place = post("tables_place")
check("table place shown in settings", place.get("path") == str(WORK / "tables"), place)
os.environ.pop("SIFT_TABLES")
other = WORK / "elsewhere"
other.mkdir()
check("table place can be changed", post("tables_place", {"set": str(other)}).get("path") == str(other))
check("…and reset", post("tables_place", {"set": ""}).get("custom") is False)
os.environ["SIFT_TABLES"] = str(WORK / "tables")
# a renamed footage folder: its central tables follow after relinking
J = FX / "J"
for i, color in enumerate(["khaki", "salmon"]):
    make_video(J / f"j{i}.mp4", color)
post("start", {"input": str(J), "output": "", "profile": "general", "depth": "lite", "labels": "zh"})
wait_run()
old_table = engine.default_table(J, "general")
libJ = post("library", {"output": str(engine.default_table(J, "general"))})
colJ = post("collection_save", {"name": "J picks", "ids": [libJ["rows"][0]["id"]]})
J2 = FX / "J-renamed"
shutil.move(str(J), str(J2))
rl = post("relink", {"output": str(old_table), "folder": str(J2)})
check("relink moves central tables to the renamed folder", rl.get("fixed") == 2 and rl.get("table") == str(engine.table_dir(J2) / "sift-general.csv")
      and engine.folder_of_tables(engine.table_dir(J2)) == J2.resolve(), rl)
libCJ = post("library", {"collection": colJ["id"]})
check("relink also updates collections", rl.get("collections_fixed") == 1 and libCJ.get("missing") == 0 and libCJ["total"] == 1, (rl, libCJ.get("missing")))

# quota: stops early, resumable
D = FX / "D"
for i, color in enumerate(["blue", "purple", "pink", "brown", "cyan"]):
    make_video(D / f"clip{i}.mp4", color)
os.environ["FAKE_GEMINI_FAIL"] = "quota"
before = fake_gemini.CALLS["decisions"]
post("start", {"input": str(D), "output": "", "profile": "general", "depth": "lite", "labels": "zh", "concurrency": 1})
st = wait_run()
os.environ.pop("FAKE_GEMINI_FAIL")
check("quota pauses the run", st.get("status") == "quota", st.get("status"))
check("quota stops sending requests", fake_gemini.CALLS["decisions"] - before <= 3, fake_gemini.CALLS["decisions"] - before)
post("start", {"input": str(D), "output": "", "profile": "general", "depth": "lite", "labels": "zh"})
st = wait_run()
_, rows = engine.read_catalog(engine.default_table(D, "general"))
check("resume after quota sifts everything", st.get("status") == "done" and len(rows) == 5 and not any(r.get("error") for r in rows),
      (st.get("status"), len(rows)))

# speech: faster-whisper living in another Python on this computer (like the packaged app on Windows)
stub = WORK / "whisper-python"
subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(stub)], check=True)
site = next((stub / "lib").glob("python3*/site-packages")) if (stub / "lib").is_dir() else stub / "Lib" / "site-packages"
(site / "faster_whisper").mkdir(parents=True)
(site / "av").mkdir()
(site / "av" / "__init__.py").write_text(  # like PyAV 15+: no metadata_errors argument any more
    "def open(path, mode='r', **kwargs):\n"
    "    if kwargs: raise TypeError(\"open() got an unexpected keyword argument 'metadata_errors'\")\n"
    "    return None\n", encoding="utf-8")
(site / "faster_whisper" / "__init__.py").write_text(  # like faster-whisper 1.2.1, which still passes it
    "import os\n"
    "from types import SimpleNamespace\n"
    "import av\n"
    "class WhisperModel:\n"
    "    def __init__(self, *a, **k): pass\n"
    "    def transcribe(self, path, **k):\n"
    "        av.open(path, mode='r', metadata_errors='ignore')\n"
    "        if os.environ.get('STUB_WHISPER_BROKEN'): raise RuntimeError('model files are damaged')\n"
    "        return [SimpleNamespace(start=0.0, end=1.5, text='在雪山上散步')], None\n", encoding="utf-8")
stub_python = stub / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
os.environ["SIFT_WHISPER_PYTHON"] = str(stub_python)
engine._EXTERNAL_PYTHON.clear()  # forget the earlier "not installed" answer, as a restart would
check("faster-whisper found in another Python", engine.whisper_python() == str(stub_python), engine.whisper_python())
check("health reports transcription available", post("health").get("whisper") is True, post("health"))
check("choice remembered in the user folder", json.loads((engine.USER_HOME / "whisper.json").read_text())["python"] == str(stub_python))
F = FX / "F"
make_video(F / "talk.mp4", "olive")
os.environ["FAKE_GEMINI_SPEECH"] = "1"
post("start", {"input": str(F), "output": "", "profile": "general", "depth": "standard", "labels": "zh", "whisper": True})
st = wait_run()
os.environ.pop("FAKE_GEMINI_SPEECH")
_, rows = engine.read_catalog(engine.default_table(F, "general"))
check("transcript comes from the external faster-whisper (works with new PyAV)", rows and rows[0].get("transcript") == "在雪山上散步",
      (st.get("status"), st.get("log", [])[-5:], rows[0].get("transcript") if rows else None))

H = FX / "H"
for i, color in enumerate(["coral", "gold", "plum"]):
    make_video(H / f"room{i}.mp4", color)
os.environ["SIFT_WHISPER_PYTHON"] = "/nonexistent"
engine._EXTERNAL_PYTHON.clear()
(engine.USER_HOME / "whisper.json").unlink()
post("start", {"input": str(H), "output": "", "profile": "privacy", "depth": "standard", "labels": "zh", "whisper": True})
wait_run()
_, rows = engine.read_catalog(engine.default_table(H, "privacy"))
check("without faster-whisper the run still finishes, no transcripts", len(rows) == 3 and not any(r.get("transcript") for r in rows))
os.environ["SIFT_WHISPER_PYTHON"] = str(stub_python)
engine._EXTERNAL_PYTHON.clear()
post("start", {"input": str(H), "output": "", "profile": "privacy", "depth": "standard", "labels": "zh", "whisper": True})
st = wait_run()
_, rows = engine.read_catalog(engine.default_table(H, "privacy"))
check("re-run fills in transcripts of clips sifted earlier", len(rows) == 3 and all(r.get("transcript") == "在雪山上散步" for r in rows),
      (st.get("status"), [r.get("transcript") for r in rows], st.get("log", [])[-4:]))
check("other columns kept when filling in", all(r.get("fingerprint") and r.get("analyzed_at") for r in rows))
h_table = engine.default_table(H, "privacy")
check("timed subtitles saved with the table", all(engine.subs_path(h_table, r["file_path"]).is_file() for r in rows))
libH = post("library", {"output": str(h_table)})
subs_dir = WORK / "subs"
subs_dir.mkdir()
r = post("subtitles", {"ids": [x["id"] for x in libH["rows"]], "target": str(subs_dir)})
srt = (subs_dir / "room0.srt").read_text(encoding="utf-8-sig") if (subs_dir / "room0.srt").is_file() else ""
check("export subtitles to a folder", r.get("exported") == 3 and "00:00:00,000 --> 00:00:01,500" in srt and "在雪山上散步" in srt, (r, srt[:80]))
r = post("subtitles", {"ids": [libH["rows"][0]["id"]], "target": "beside"})
check("export subtitles next to the video", r.get("exported") == 1 and any(H.glob("*.srt")), r)

G = FX / "G"
for i, color in enumerate(["teal", "maroon", "lime", "silver"]):
    make_video(G / f"talk{i}.mp4", color)
os.environ.update(FAKE_GEMINI_SPEECH="1", STUB_WHISPER_BROKEN="1")
post("start", {"input": str(G), "output": "", "profile": "general", "depth": "standard", "labels": "zh", "whisper": True, "concurrency": 1})
st = wait_run()
for k in ("FAKE_GEMINI_SPEECH", "STUB_WHISPER_BROKEN"):
    os.environ.pop(k)
_, rows = engine.read_catalog(engine.default_table(G, "general"))
check("a transcription failure does not fail the clip", st.get("status") == "done" and len(rows) == 4 and not any(r.get("error") for r in rows),
      (st.get("status"), [r.get("error") for r in rows]))
check("the failure is reported in the run log", any("语音转写出错" in line for line in st.get("log", [])), st.get("log", [])[-6:])

# when to transcribe
profiles = engine.load_profiles()
general, privacy = profiles["general"], profiles["privacy"]
check("music with Mandarin heard is transcribed", engine.speech_language(general, {"audio": "音乐为主", "language": "普通话"})[:2] == (True, "zh"),
      engine.speech_language(general, {"audio": "音乐为主", "language": "普通话"}))
check("'other language' is transcribed", engine.speech_language(general, {"audio": "环境声", "language": "其他语言"})[0] is True)
check("no voice heard is skipped", engine.speech_language(general, {"audio": "音乐为主", "language": "无人声"})[0] is False)
check("a template that never asks about voices still transcribes", engine.speech_language(privacy, {})[0] is True)

# large libraries: show more, select everything that matches
workspace.MAX_ROWS = 2
libA = post("library", {"output": str(A2 / "sift-general.csv")})
check("library pages large tables", libA["shown"] == 2 and libA["matched"] == libA["total"] and len(libA["match_ids"]) == libA["total"],
      {k: libA.get(k) for k in ("shown", "matched", "total")})
libA = post("library", {"output": str(A2 / "sift-general.csv"), "limit": 10})
check("show more", libA["shown"] == libA["matched"])
workspace.MAX_ROWS = 400

# search: frames of long clips, find more, quota, full-scan guard
S_ = FX / "S"
make_video(S_ / "white_a.mp4", "white")
make_video(S_ / "white_b.mp4", "#f8f8f8")
make_video(S_ / "night.mp4", "black")
long_clip = S_ / "trail_long.mp4"  # dark for 25 s, then 15 s of white: the cover (at 1/3) is dark
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=25", "-f", "lavfi",
                "-i", "color=c=white:s=320x240:d=15", "-filter_complex", "[0][1]concat=n=2:v=1", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", str(long_clip)], check=True)
qS = post("quick_index", {"input": str(S_)})
libS = post("library", {"output": qS["output"]})
ids = {r["name"]: r["id"] for r in libS["rows"]}
post("smart_search", {"output": qS["output"], "query": "snowy white mountain"})
done = wait_ask()
found = [m[0] for m in done.get("matches", [])]
check("long clip found by a frame near its end", ids.get("trail_long.mp4") in found, (done.get("matches"), ids))
check("search reports how many candidates were checked", done.get("checked") == done.get("candidates") == 3, done)
import ask as asker  # noqa: E402
asker.VERIFY_TOP = 1
post("smart_search", {"output": qS["output"], "query": "white snow field"})
first = wait_ask()
check("first batch checks one candidate", first.get("checked") == 1 and first.get("candidates") == 3 and len(first["matches"]) == 1, first)
post("smart_search", {"output": qS["output"], "query": "white snow field", "offset": 1})
second = wait_ask()
check("find more checks the next batch and keeps earlier matches", second.get("checked") == 2 and len(second["matches"]) == 2, second)
asker.VERIFY_TOP = 32
make_video(S_ / "white_c.mp4", "#fbfbfb")
os.environ["FAKE_GEMINI_FAIL"] = "embedquota"
post("smart_search", {"output": post("quick_index", {"input": str(S_)})["output"], "query": "snow again"})
quota = wait_ask()
os.environ.pop("FAKE_GEMINI_FAIL")
check("clips left out by the quota are reported", quota.get("status") == "done" and quota.get("unindexed") == 1 and quota.get("quota") is True, quota)
os.environ["FAKE_GEMINI_FAIL"] = "embedquota_all"
post("smart_search", {"output": qS["output"], "query": "snow once more"})
allq = wait_ask()
os.environ.pop("FAKE_GEMINI_FAIL")
check("no embedding quota at all: falls back to looking at frames", allq.get("status") == "done" and allq.get("engine") == "scan" and allq.get("quota") is True, allq)
workspace.SCAN_CONFIRM = 2
os.environ["FAKE_GEMINI_FAIL"] = "embed"
post("smart_search", {"output": qS["output"], "query": "anything white snow"})
guard_state = wait_ask()
check("a large full scan asks first", guard_state.get("status") == "confirm_scan" and guard_state.get("clips") == 5, guard_state)
post("smart_search", {"output": qS["output"], "query": "anything white snow", "allow_scan": True})
scan = wait_ask()
os.environ.pop("FAKE_GEMINI_FAIL")
workspace.SCAN_CONFIRM = 150
check("…and scans when allowed", scan.get("status") == "done" and scan.get("engine") == "scan" and len(scan["matches"]) == 4, scan)
idx = json.loads(asker.index_file(str(Path(post("library", {"output": str(engine.default_table(H, "privacy"))})["csv"]))).read_text()) \
    if False else None
post("smart_search", {"output": str(engine.default_table(H, "privacy")), "query": "雪山 transcript"})
wait_ask()
hidx = asker.load_index(str(engine.default_table(H, "privacy").resolve()))
check("sifted, transcribed clips get a text vector", hidx and all(e.get("tv") for e in hidx.values()), list(hidx.values())[:1] and list(list(hidx.values())[0].keys()))
before_embed = fake_gemini.CALLS["embed"]
post("smart_search", {"output": str(engine.default_table(H, "privacy")), "query": "雪山 again"})
wait_ask()
check("an unchanged index is reused (only the query is embedded)", fake_gemini.CALLS["embed"] == before_embed + 1, fake_gemini.CALLS["embed"] - before_embed)

# agents
at = post("agent_test")
check("agent connection test (MCP handshake)", at.get("ok") and len(at.get("tools", [])) == 12, at)

# single instance
env = {**os.environ, "PYTHONPATH": str(ROOT)}
out = subprocess.run([sys.executable, str(ROOT / "workspace.py"), "--no-browser"], capture_output=True, text=True, timeout=20, env=env)
check("second launch reuses the running window", URL in out.stdout, out.stdout + out.stderr)

# ---------------------------------------------------------------- MCP server
print("mcp")
proc = subprocess.Popen([sys.executable, str(HERE / "mcp_fake.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": f"{ROOT}{os.pathsep}{HERE}"})
seq = [0]


def rpc(method, params=None, notify=False):
    msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if not notify:
        seq[0] += 1
        msg["id"] = seq[0]
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    if notify:
        return None
    line = proc.stdout.readline()
    return json.loads(line)


def tool(tool_name, **args):
    res = rpc("tools/call", {"name": tool_name, "arguments": args})["result"]
    text = res["content"][0]["text"]
    try:
        return json.loads(text), res.get("isError")
    except ValueError:
        return text, res.get("isError")


init = rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "regress", "version": "1"}})
check("mcp initialize", init.get("result", {}).get("serverInfo"), init)
rpc("notifications/initialized", notify=True)
names = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
check("mcp tools/list", len(names) == 12 and "sift_search" in names, names)
E = FX / "E"
for n, c in [("snowfield.mp4", "white"), ("kitchen.mp4", "orange")]:
    make_video(E / n, c)
r, err = tool("sift_folder", folder=str(E))
check("mcp sift_folder", not err and r.get("videos") == 2, r)
r, err = tool("sift_estimate", folder=str(E), depth="lite")
check("mcp sift_estimate", not err and r.get("new") == 2, r)
r, err = tool("sift_run", folder=str(E), depth="lite", wait_seconds=1)
job = r.get("job_id") if isinstance(r, dict) else None
check("mcp sift_run returns a job", job and not err, r)
r, err = tool("sift_status", job_id=job, wait_seconds=50)
check("mcp sift_status reaches done", isinstance(r, dict) and r.get("status") == "done", r)
r, err = tool("sift_search", query="雪地里的镜头", folder=str(E), wait_seconds=50)
files = [m.get("file") for m in (r.get("result", {}).get("clips") or [])] if isinstance(r, dict) else []
check("mcp sift_search finds the snowy clip", files and files[0].endswith("snowfield.mp4") and len(files) == 1, r)
r, err = tool("sift_query", folder=str(E), limit=5)
check("mcp sift_query by folder", isinstance(r, dict) and len(r.get("clips", [])) == 2, r)
r, err = tool("sift_collection", action="create", name="agent picks", files=[str(E / "snowfield.mp4")])
cid = r.get("id") if isinstance(r, dict) else None
check("mcp sift_collection create", cid and not err, r)
r, err = tool("sift_export", collection=cid, format="resolve", output=str(WORK / "agent.csv"))
check("mcp sift_export collection", not err and (WORK / "agent.csv").is_file(), r)
r, err = tool("sift_ask", question="有人吗", files=[str(E / "kitchen.mp4")], folder=str(E), wait_seconds=50)
check("mcp sift_ask", isinstance(r, dict) and r.get("status") == "done", r)
proc.stdin.close()
proc.wait(10)

# ---------------------------------------------------------------- UI
if "--ui" in sys.argv:
    print("ui")
    from playwright.sync_api import sync_playwright

    shots = WORK / "shots"
    shots.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for label, size in [("desktop", {"width": 1440, "height": 900}), ("narrow", {"width": 420, "height": 860})]:
            page = browser.new_page(viewport=size)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(URL + "?folder=" + urllib.request.quote(str(A2)))
            page.wait_for_selector(".cardwrap", timeout=15000)
            check(f"[{label}] folder opens on All videos (no clip hidden)", page.locator(".cardwrap").count() == 3, page.locator(".cardwrap").count())
            check(f"[{label}] version in header", page.locator("#ver").inner_text().startswith("v"), page.locator("#ver").inner_text())
            page.screenshot(path=str(shots / f"{label}-library.png"))
            if label == "desktop":
                page.locator(".cardwrap").first.hover()
                page.locator(".cardwrap .sel").first.click()
                page.locator(".cardwrap .sel").nth(2).click(modifiers=["Shift"])
                check("shift-select a range", "已选 3" in page.locator("#shownCount").inner_text() or "3 selected" in page.locator("#shownCount").inner_text(),
                      page.locator("#shownCount").inner_text())
                page.locator("#selAll").click()
                page.fill("#query", "在雪山散步的镜头")
                page.click("#aiSearch")
                page.wait_for_function("() => document.querySelector('#smartBar .bar')", timeout=15000)
                page.wait_for_function("() => !document.querySelector('#smartBar .bar')", timeout=90000)
                time.sleep(1.5)
                page.screenshot(path=str(shots / "desktop-search.png"))
                check("AI search shows the snowy clip", page.locator(".cardwrap").count() == 1 and "snow_walk" in page.locator(".cardwrap").first.inner_html(),
                      page.locator(".cardwrap").count())
                page.click("#openBins")
                page.wait_for_selector("#bins[open]")
                check("collections dialog lists the collection", "雪景" in page.locator("#binList").inner_text(), page.locator("#binList").inner_text())
                check("projects dialog lists the project", "冬季项目" in page.locator("#projList").inner_text(), page.locator("#projList").inner_text())
                page.screenshot(path=str(shots / "desktop-bins.png"))
                page.locator("#projList .binrow button").first.click()
                page.wait_for_function("() => document.querySelector('#libTitle')?.textContent.includes('冬季项目')", timeout=10000)
                time.sleep(1)
                page.screenshot(path=str(shots / "desktop-project.png"))
                check("open a project (folder A was moved away, so only B)", page.locator(".cardwrap").count() == 2, (page.locator(".cardwrap").count(), errors, page.locator("#libTitle").inner_text(), page.locator("#cards").inner_text()[:200]))
                page.locator(".cardwrap .card").first.click()
                page.keyboard.press("ArrowRight")
                page.keyboard.press("x")
                check("keyboard: x selects", page.locator(".cardwrap.picked").count() == 1, page.locator(".cardwrap.picked").count())
                check("shortcut hint shown", page.locator(".kbd-hint").count() == 1)
                page.keyboard.press("Escape")
                page.click("button.tpl >> nth=4")
                time.sleep(1)
                check("choosing a scenario opens the run panel", page.locator(".mode-run").count() == 1)
                check("folder info line", page.locator("#folderInfo").inner_text().strip() != "", page.locator("#folderInfo").inner_text())
                page.screenshot(path=str(shots / "desktop-run.png"))
                page.locator("[data-t='agents'], #openAgents").first.click() if page.locator("#openAgents").count() else None
                page.evaluate("document.getElementById('agentTest').click()")
                page.wait_for_function("() => /可以用|Works|没连上|Failed/.test(document.getElementById('agentTestOut').textContent)", timeout=30000)
                check("agent test button", "可以用" in page.locator("#agentTestOut").inner_text() or "Works" in page.locator("#agentTestOut").inner_text(),
                      page.locator("#agentTestOut").inner_text())
            check(f"[{label}] no script errors", not errors, errors)
            page.close()
        browser.close()
    print("screenshots:", shots)

failed = [r for r in RESULTS if not r[1]]
print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed · work dir {WORK}")
sys.exit(1 if failed else 0)
