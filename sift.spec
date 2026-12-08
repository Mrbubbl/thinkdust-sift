# PyInstaller spec: builds one folder with two programs sharing the same files.
#   Sift(.exe)      opens the workspace, no console window
#   sift-cli(.exe)  console program: file dialogs, MCP server (--mcp), command line (cli ...)
# Put ffmpeg and ffprobe in build/ffmpeg/ before building to ship them inside the app.
import sys
from pathlib import Path

root = Path(SPECPATH)
datas = [(str(root / "ui"), "ui"), (str(root / "profiles"), "profiles"), (str(root / "assets"), "assets")]
binaries = []
ffmpeg_dir = root / "build" / "ffmpeg"
if ffmpeg_dir.is_dir():
    for item in ffmpeg_dir.iterdir():
        if item.name.lower().startswith(("ffmpeg", "ffprobe")):
            binaries.append((str(item), "ffmpeg"))
icon = str(root / "assets" / ("icon.ico" if sys.platform == "win32" else "icon.png"))

a = Analysis([str(root / "app.py")], pathex=[str(root)], datas=datas, binaries=binaries,
             hiddenimports=["workspace", "mcp_server", "export_nle", "agents", "sift", "ask", "yaml", "dotenv", "tkinter",
                            "tkinter.filedialog"],
             excludes=["faster_whisper", "ctranslate2", "torch", "pkg_resources", "setuptools"], noarchive=False)
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Sift", console=False, icon=icon)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="sift-cli", console=True, icon=icon)
coll = COLLECT(gui, cli, a.binaries, a.datas, name="Sift")
if sys.platform == "darwin":
    # A real Sift.app: double-click opens the workspace in the browser, no Terminal window.
    app = BUNDLE(coll, name="Sift.app", icon=icon, bundle_identifier="com.thinkdust.sift",
                 info_plist={"CFBundleDisplayName": "Sift", "CFBundleShortVersionString": "1.2.0",
                             "LSUIElement": True, "NSHighResolutionCapable": True})
