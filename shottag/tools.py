"""Finds the bundled programs (ExifTool, FFmpeg) and runs them without console windows."""
import os, subprocess, sys
from pathlib import Path

NOWIN = 0x08000000 if os.name == "nt" else 0


def base_dir():
    """The app folder: the source tree, or the PyInstaller bundle."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def vendor(*parts):
    return base_dir().joinpath("vendor", *parts)


def exiftool_exe():
    return vendor("exiftool", "exiftool.exe")


def ffmpeg_exe():
    return vendor("ffmpeg", "bin", "ffmpeg.exe")


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=NOWIN, **kw)


def app_data():
    """Where ShotTag keeps its settings, journal and faces database. SHOTTAG_DATA overrides it (tests)."""
    root = os.environ.get("SHOTTAG_DATA") or os.path.join(os.environ.get("LOCALAPPDATA", str(Path.home())), "ShotTag")
    p = Path(root)
    p.mkdir(parents=True, exist_ok=True)
    return p
