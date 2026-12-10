"""Screenshots of the real Sift interface for the website, made from drawn demo footage (no real videos).

    python tests/demo_screens.py OUT_DIR

Draws ten illustrated "clips", sifts them with the General template (answers scripted, no Gemini calls),
runs an AI search for 在雪山散步的镜头 and saves two screenshots (Chinese UI) into OUT_DIR.
"""
from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import cairocffi as cairo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screens").resolve()
OUT.mkdir(parents=True, exist_ok=True)
FOOTAGE = Path("/Users/demo/Movies/2026-12 雪山旅拍")
os.environ["SIFT_HOME"] = tempfile.mkdtemp(prefix="sift-demo-home-")
os.environ["SIFT_TABLES"] = "/Users/demo/Documents/Sift 结果表格"
sys.path[:0] = [str(ROOT), str(HERE)]

W, H = 1280, 720
rng = random.Random(7)


# ---------------------------------------------------------------- drawn scenes
def gradient(ctx, top, bottom, y0=0, y1=H):
    g = cairo.LinearGradient(0, y0, 0, y1)
    g.add_color_stop_rgb(0, *top)
    g.add_color_stop_rgb(1, *bottom)
    ctx.set_source(g)
    ctx.rectangle(0, y0, W, y1 - y0)
    ctx.fill()


def poly(ctx, pts, rgb):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.close_path()
    ctx.set_source_rgb(*rgb)
    ctx.fill()


def person(ctx, x, y, s, rgb=(0.12, 0.13, 0.17), walking=True, backpack=False):
    ctx.set_source_rgb(*rgb)
    ctx.arc(x, y - 7.2 * s, 1.1 * s, 0, 2 * math.pi)
    ctx.fill()
    ctx.set_line_width(1.1 * s)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(x, y - 6 * s); ctx.line_to(x, y - 2.6 * s); ctx.stroke()
    swing = 1.4 * s if walking else 0.4 * s
    ctx.move_to(x, y - 2.6 * s); ctx.line_to(x - swing, y); ctx.stroke()
    ctx.move_to(x, y - 2.6 * s); ctx.line_to(x + swing, y); ctx.stroke()
    ctx.move_to(x, y - 5.4 * s); ctx.line_to(x - swing, y - 3.4 * s); ctx.stroke()
    ctx.move_to(x, y - 5.4 * s); ctx.line_to(x + swing * 0.8, y - 3.2 * s); ctx.stroke()
    if backpack:
        ctx.rectangle(x - 1.9 * s, y - 6.0 * s, 1.2 * s, 2.4 * s); ctx.fill()


def mountains(ctx, base, peaks, rgb, snow=None):
    for x, h, w in peaks:
        poly(ctx, [(x - w, base), (x, base - h), (x + w, base)], rgb)
        if snow:
            poly(ctx, [(x - w * 0.32, base - h * 0.68), (x, base - h), (x + w * 0.32, base - h * 0.68),
                       (x + w * 0.12, base - h * 0.62), (x - w * 0.05, base - h * 0.7)], snow)


def snow_ground(ctx, y):
    gradient(ctx, (0.93, 0.95, 0.98), (0.84, 0.88, 0.94), y, H)


def scene_snow_walk(ctx):
    gradient(ctx, (0.45, 0.66, 0.89), (0.80, 0.88, 0.97), 0, 470)
    mountains(ctx, 470, [(260, 300, 330), (690, 380, 380), (1100, 290, 320)], (0.50, 0.58, 0.70), (0.97, 0.98, 1))
    mountains(ctx, 500, [(470, 170, 300), (930, 150, 280)], (0.62, 0.69, 0.80), (0.96, 0.97, 1))
    snow_ground(ctx, 480)
    ctx.set_source_rgb(0.78, 0.83, 0.9); ctx.set_line_width(3)
    for i in range(9):
        ctx.arc(640 - i * 38, 690 - i * 22, 4, 0, 2 * math.pi); ctx.fill()
    person(ctx, 655, 600, 15, backpack=True)


def scene_snow_wide(ctx):
    gradient(ctx, (0.98, 0.72, 0.55), (0.62, 0.70, 0.88), 0, 520)
    mountains(ctx, 520, [(180, 260, 300), (560, 420, 420), (980, 330, 360), (1260, 240, 260)], (0.42, 0.45, 0.60), (0.99, 0.93, 0.90))
    snow_ground(ctx, 510)
    for x in range(40, W, 90):
        poly(ctx, [(x, 560 + rng.random() * 30), (x + 18, 500 + rng.random() * 20), (x + 36, 560 + rng.random() * 30)], (0.22, 0.32, 0.36))


def scene_snow_talk(ctx):
    gradient(ctx, (0.55, 0.72, 0.92), (0.85, 0.91, 0.98), 0, 430)
    mountains(ctx, 430, [(300, 250, 380), (900, 300, 420)], (0.55, 0.62, 0.74), (0.98, 0.98, 1))
    snow_ground(ctx, 420)
    ctx.set_source_rgb(0.80, 0.28, 0.24)
    ctx.rectangle(560, 360, 170, 260); ctx.fill()
    ctx.set_source_rgb(0.93, 0.80, 0.70)
    ctx.arc(645, 300, 62, 0, 2 * math.pi); ctx.fill()
    ctx.set_source_rgb(0.20, 0.20, 0.24)
    ctx.arc(645, 268, 64, math.pi, 2 * math.pi); ctx.fill()
    ctx.set_source_rgb(0.2, 0.2, 0.22)
    ctx.arc(624, 300, 6, 0, 2 * math.pi); ctx.fill(); ctx.arc(668, 300, 6, 0, 2 * math.pi); ctx.fill()
    ctx.set_line_width(5); ctx.arc(646, 322, 18, 0.15 * math.pi, 0.85 * math.pi); ctx.stroke()


def scene_beach(ctx):
    gradient(ctx, (0.98, 0.55, 0.35), (1.0, 0.82, 0.55), 0, 400)
    ctx.set_source_rgb(1.0, 0.93, 0.70); ctx.arc(820, 380, 70, 0, 2 * math.pi); ctx.fill()
    gradient(ctx, (0.30, 0.42, 0.62), (0.45, 0.55, 0.70), 400, 540)
    ctx.set_source_rgba(1, 0.85, 0.6, 0.6)
    for i in range(8):
        ctx.rectangle(760 + rng.random() * 40, 410 + i * 16, 120 - i * 10, 4); ctx.fill()
    gradient(ctx, (0.92, 0.80, 0.62), (0.85, 0.70, 0.52), 540, H)
    person(ctx, 380, 640, 11, rgb=(0.25, 0.18, 0.16)); person(ctx, 420, 642, 10, rgb=(0.25, 0.18, 0.16))


def scene_city(ctx):
    gradient(ctx, (0.05, 0.07, 0.18), (0.18, 0.16, 0.35), 0, H)
    x = 0
    while x < W:
        w = 70 + rng.random() * 90; h = 200 + rng.random() * 340
        ctx.set_source_rgb(0.08 + rng.random() * 0.05, 0.09, 0.16 + rng.random() * 0.06)
        ctx.rectangle(x, H - h - 80, w - 8, h); ctx.fill()
        for wy in range(int(H - h - 60), H - 100, 26):
            for wx in range(int(x + 10), int(x + w - 20), 20):
                if rng.random() < 0.55:
                    ctx.set_source_rgb(1.0, 0.82 - rng.random() * 0.2, 0.45); ctx.rectangle(wx, wy, 9, 12); ctx.fill()
        x += w
    ctx.set_source_rgb(0.12, 0.12, 0.16); ctx.rectangle(0, H - 80, W, 80); ctx.fill()
    for i in range(14):
        ctx.set_source_rgba(1, 0.3 + 0.5 * (i % 2), 0.2, 0.8); ctx.rectangle(i * 95, H - 48, 50, 5); ctx.fill()


def scene_kitchen(ctx):
    gradient(ctx, (0.93, 0.91, 0.86), (0.88, 0.85, 0.80), 0, 420)
    ctx.set_source_rgb(0.84, 0.81, 0.76); ctx.set_line_width(2)
    for y in range(0, 420, 60):
        ctx.move_to(0, y); ctx.line_to(W, y); ctx.stroke()
    ctx.set_source_rgb(0.42, 0.33, 0.27); ctx.rectangle(0, 420, W, H - 420); ctx.fill()
    ctx.set_source_rgb(0.78, 0.62, 0.42); ctx.rectangle(300, 470, 420, 180); ctx.fill()
    for i, c in enumerate([(0.9, 0.2, 0.2), (0.95, 0.85, 0.3), (0.3, 0.65, 0.3)]):
        ctx.set_source_rgb(*c); ctx.arc(380 + i * 120, 560, 38, 0, 2 * math.pi); ctx.fill()
    ctx.set_source_rgb(0.15, 0.15, 0.17); ctx.arc(960, 540, 120, 0, 2 * math.pi); ctx.fill()
    ctx.rectangle(1070, 525, 200, 26); ctx.fill()
    ctx.set_source_rgb(0.95, 0.75, 0.3); ctx.arc(960, 540, 80, 0, 2 * math.pi); ctx.fill()


def scene_cafe(ctx):
    gradient(ctx, (0.55, 0.38, 0.26), (0.36, 0.24, 0.17), 0, H)
    ctx.set_source_rgba(1, 0.9, 0.7, 0.25)
    for x in (200, 640, 1080):
        ctx.arc(x, 60, 40, 0, 2 * math.pi); ctx.fill()
    ctx.set_source_rgb(0.85, 0.75, 0.62); ctx.rectangle(240, 470, 800, 40); ctx.fill()
    for x, shirt in ((360, (0.25, 0.42, 0.62)), (920, (0.72, 0.36, 0.30))):
        ctx.set_source_rgb(*shirt); ctx.rectangle(x - 90, 300, 180, 175); ctx.fill()
        ctx.set_source_rgb(0.93, 0.78, 0.66); ctx.arc(x, 250, 58, 0, 2 * math.pi); ctx.fill()
        ctx.set_source_rgb(0.15, 0.12, 0.12); ctx.arc(x, 222, 60, math.pi, 2 * math.pi); ctx.fill()
    for x in (560, 720):
        ctx.set_source_rgb(0.97, 0.97, 0.95); ctx.rectangle(x - 26, 420, 52, 52); ctx.fill()


def scene_forest(ctx):
    gradient(ctx, (0.75, 0.88, 0.80), (0.55, 0.72, 0.58), 0, H)
    for i in range(26):
        x = rng.random() * W; s = 0.6 + rng.random() * 0.9
        ctx.set_source_rgb(0.36, 0.25, 0.18); ctx.rectangle(x - 6 * s, 560 - 40 * s, 12 * s, 120 * s); ctx.fill()
        poly(ctx, [(x - 70 * s, 540 - 40 * s), (x, 540 - 300 * s), (x + 70 * s, 540 - 40 * s)], (0.16, 0.38 + rng.random() * 0.1, 0.24))
    poly(ctx, [(520, H), (610, 520), (670, 520), (820, H)], (0.72, 0.62, 0.46))
    person(ctx, 640, 600, 11, backpack=True)


def scene_shaky(ctx):
    gradient(ctx, (0.40, 0.42, 0.45), (0.22, 0.23, 0.25), 0, H)
    for i in range(60):
        ctx.set_source_rgba(rng.random(), rng.random(), rng.random(), 0.18)
        ctx.rectangle(rng.random() * W, rng.random() * H, 80 + rng.random() * 300, 12); ctx.fill()


def scene_market(ctx):
    gradient(ctx, (0.85, 0.90, 0.95), (0.80, 0.84, 0.88), 0, 300)
    ctx.set_source_rgb(0.62, 0.60, 0.58); ctx.rectangle(0, 300, W, H - 300); ctx.fill()
    for i, c in enumerate([(0.85, 0.25, 0.25), (0.25, 0.55, 0.80), (0.95, 0.70, 0.20), (0.35, 0.65, 0.40)]):
        x = 40 + i * 310
        for k in range(6):
            ctx.set_source_rgb(*(c if k % 2 == 0 else (0.97, 0.97, 0.95)))
            ctx.rectangle(x + k * 45, 230, 45, 60); ctx.fill()
        ctx.set_source_rgb(0.45, 0.36, 0.28); ctx.rectangle(x, 380, 270, 90); ctx.fill()
    for i in range(12):
        person(ctx, 60 + i * 105 + rng.random() * 30, 640 + rng.random() * 30, 10 + rng.random() * 3,
               rgb=(rng.random() * 0.4, rng.random() * 0.3, rng.random() * 0.4))


CLIPS = [  # file, drawing, seconds, scripted answers, transcript, search score
    ("DJI_0752.MP4", scene_snow_walk, 18, dict(audio="ambient", language="none", scene="nature", shot="action",
     sift_subject="person", sift_action="walk", sift_setting="nature", junk=0.04, log_look=0.1, quality=3.6), "", 0.95),
    ("DJI_0753.MP4", scene_snow_wide, 24, dict(audio="ambient", language="none", scene="nature", shot="wide",
     sift_subject="scenery", sift_action="still", sift_setting="nature", junk=0.03, log_look=0.7, quality=3.8), "", 0.66),
    ("DJI_0754.MP4", scene_snow_talk, 41, dict(audio="solo_speech", language="mandarin", scene="nature", shot="talking",
     sift_subject="person", sift_action="talk", sift_setting="nature", junk=0.05, log_look=0.1, quality=3.3),
     "今天风有点大，我们先沿着这条路往上走，到垭口那边就能看到整片雪山了。", 0.61),
    ("DJI_0755.MP4", scene_beach, 15, dict(audio="ambient", language="none", scene="nature", shot="wide",
     sift_subject="scenery", sift_action="still", sift_setting="nature", junk=0.04, log_look=0.2, quality=3.7), "", 0.08),
    ("DJI_0756.MP4", scene_city, 22, dict(audio="ambient", language="none", scene="street", shot="wide",
     sift_subject="building", sift_action="still", sift_setting="street", junk=0.06, log_look=0.1, quality=3.2), "", 0.05),
    ("DJI_0757.MP4", scene_kitchen, 36, dict(audio="solo_speech", language="mandarin", scene="home", shot="detail",
     sift_subject="object", sift_action="demo", sift_setting="home", junk=0.03, log_look=0.1, quality=3.4),
     "先把蒜切碎，油热了再下锅，这样香味才出得来。", 0.03),
    ("DJI_0758.MP4", scene_cafe, 52, dict(audio="group_speech", language="mandarin", scene="indoor", shot="talking",
     sift_subject="group", sift_action="talk", sift_setting="indoor", junk=0.05, log_look=0.1, quality=3.1),
     "下山以后找了家咖啡馆歇脚，聊聊明天要去哪条线。", 0.06),
    ("DJI_0759.MP4", scene_forest, 19, dict(audio="ambient", language="none", scene="nature", shot="action",
     sift_subject="person", sift_action="walk", sift_setting="nature", junk=0.04, log_look=0.1, quality=3.5), "", 0.31),
    ("DJI_0760.MP4", scene_shaky, 6, dict(audio="damaged", language="none", scene="other", shot="junk",
     sift_subject="other", sift_action="other", sift_setting="other", junk=0.93, log_look=0.0, quality=0.8), "", 0.02),
    ("IMG_2041.MOV", scene_market, 28, dict(audio="ambient", language="mixed", scene="street", shot="wide",
     sift_subject="group", sift_action="travel", sift_setting="street", junk=0.05, log_look=0.1, quality=3.3), "", 0.04),
]
BY_NAME = {c[0]: c for c in CLIPS}


def make_footage():
    FOOTAGE.mkdir(parents=True, exist_ok=True)
    for name, draw, seconds, *_ in CLIPS:
        target = FOOTAGE / name
        if target.is_file():
            continue
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        draw(cairo.Context(surface))
        png = Path(tempfile.mkdtemp()) / "f.png"
        surface.write_to_png(str(png))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-i", str(png), "-f", "lavfi", "-i",
                        "anullsrc=r=16000:cl=mono", "-t", str(seconds), "-vf",
                        "zoompan=z='1+0.0008*on':d=1:s=1280x720:fps=25,format=yuv420p", "-c:v", "libx264",
                        "-preset", "veryfast", "-c:a", "aac", "-shortest", str(target)], check=True)


make_footage()

# ---------------------------------------------------------------- Sift with scripted answers
import fake_gemini  # noqa: E402

fake_gemini.install()
import ask  # noqa: E402
import sift as engine  # noqa: E402
import workspace  # noqa: E402

workspace.open_path = lambda *a, **k: None
ask.INDEX_MIN_SCORE = -1.0  # every clip goes to the (scripted) check


class Scripted(fake_gemini._Decisions):
    async def create(self, model, input, questions):
        import re
        if any(re.match(r"m\d+$", q) for q in questions):  # an AI search batch: score by file name
            answers, current = {}, None
            for b in input:
                if isinstance(b, dict) and b.get("type") == "text":
                    m = re.match(r"#(\d+)\s", b["text"])
                    if m:
                        name = next((n for n in BY_NAME if n in b["text"]), None)
                        answers[f"m{m.group(1)}"] = SimpleNamespace(noul=BY_NAME[name][5] if name else 0.0,
                                                                     confidence=0.9, choice=None, score=None)
            return SimpleNamespace(answers=answers, usage=SimpleNamespace(total_input_tokens=1000))
        return await super().create(model, input, questions)


fake_gemini.FakeAio.__init__ = (lambda self: (setattr(self, "decisions", Scripted()), setattr(self, "files", fake_gemini._Files()),
                                             setattr(self, "models", fake_gemini._Models())) and None)

threading.Thread(target=workspace.main, args=(["--no-browser", "--port", "0"],), daemon=True).start()
marker = engine.USER_HOME / "workspace.json"
while not marker.is_file():
    time.sleep(0.1)
URL = json.loads(marker.read_text())["url"]
HOST = URL.split("/")[2]


def post(action, data=None):
    req = urllib.request.Request(URL + action, json.dumps(data or {}).encode(),
                                 {"Content-Type": "application/json", "Origin": "http://" + HOST})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


table = engine.default_table(FOOTAGE, "general", create=True)
post("start", {"input": str(FOOTAGE), "output": str(table), "profile": "general", "depth": "standard", "labels": "zh"})
while json.loads(urllib.request.urlopen(URL + "state").read()).get("running"):
    time.sleep(0.5)

# write the scripted answers through Sift's own row filling, so labels and groups are exactly what Sift would show
profile = engine.load_profiles()["general"]
columns, rows = engine.read_catalog(table)
for row in rows:
    name, _, _, script, transcript, _ = BY_NAME[Path(row["file_path"]).name]
    answers = {}
    for q in profile["questions"]:
        value = script.get(q["id"])
        if value is None:
            continue
        if q["type"] == "choice":
            answers[q["id"]] = {"choice": value, "conf": 0.86}
        elif q["type"] == "score":
            answers[q["id"]] = {"score": value - 1, "conf": 0.8}
        else:
            answers[q["id"]] = {"p": value, "conf": 0.88}
    engine.fill_row(profile, row, answers, "zh", True)
    row["transcript"] = transcript or ("" if script["audio"] != "solo_speech" else engine.NO_SPEECH)
    row["error"] = ""
engine.write_catalog(table, columns, rows)
os.environ["FAKE_GEMINI_SPEECH"] = ""

# ---------------------------------------------------------------- screenshots
from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1240}, device_scale_factor=2, locale="zh-CN")
    page.goto(URL + "?folder=" + urllib.request.quote(str(FOOTAGE)) + "&csv=" + urllib.request.quote(str(table)))
    page.wait_for_selector(".cardwrap", timeout=20000)
    page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
    time.sleep(2)
    # 2: the sifted library, one clip open
    page.locator(".cardwrap", has_text="DJI_0754").locator(".card").click()
    time.sleep(1.5)
    page.evaluate("document.querySelector('#detail video')?.removeAttribute('controls')")
    page.screenshot(path=str(OUT / "sift-library.png"), clip={"x": 430, "y": 70, "width": 990, "height": 1160})
    page.keyboard.press("Escape")
    # 1: AI search
    page.fill("#query", "在雪山散步的镜头")
    page.click("#aiSearch")
    page.wait_for_selector("#smartBar .bar", timeout=15000)
    page.wait_for_function("() => !document.querySelector('#smartBar .bar')", timeout=90000)
    time.sleep(2)
    page.screenshot(path=str(OUT / "sift-search.png"), clip={"x": 430, "y": 70, "width": 990, "height": 830})
    browser.close()
print("saved", OUT)
