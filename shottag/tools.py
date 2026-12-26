"""Finds the bundled programs (ExifTool, FFmpeg) and runs them without console windows."""
import hashlib, json, os, subprocess, sys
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


def _local():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ShotTag"


def _pointer():
    """Where the chosen data folder is written down. Only this and the error log stay in %LOCALAPPDATA%."""
    return _local() / "location.json"


def logs():
    """The error log's folder. Always on this computer: a data folder may be in a cloud."""
    return _local() / "logs"


def data_folder_chosen():
    return bool(os.environ.get("SHOTTAG_DATA")) or _pointer().is_file()


def default_data_folder():
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "ShotTag"


def app_data():
    """Where ShotTag keeps its settings, journal, face fingerprints and names: the folder chosen at
    first run (Documents\\ShotTag by default), else %LOCALAPPDATA%\\ShotTag as before.
    SHOTTAG_DATA overrides it (tests)."""
    if os.environ.get("SHOTTAG_DATA"):
        p = Path(os.environ["SHOTTAG_DATA"])
    else:
        p = _local()
        try:
            chosen = json.loads(_pointer().read_text(encoding="utf-8")).get("data_folder")
            if chosen:
                p = Path(chosen)
        except (OSError, ValueError, AttributeError):
            pass
    p.mkdir(parents=True, exist_ok=True)
    return p


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def move_data_folder(new):
    """Moves every data file to a new folder: each copy is checked by hash before its original is
    removed, then the new place is written down. Close the databases first."""
    import shutil
    old, new = app_data(), Path(new)
    new.mkdir(parents=True, exist_ok=True)
    if old.resolve() != new.resolve():
        moved = []
        for src in sorted(old.rglob("*")):
            if not src.is_file() or src == _pointer() or logs() in src.parents:
                continue
            dst = new / src.relative_to(old)
            if dst.exists():
                raise FileExistsError(f"{dst} already exists: nothing was moved")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if sha256(dst) != sha256(src):
                for d in moved + [dst]:
                    d.unlink(missing_ok=True)
                raise OSError(f"the copy of {src.name} differs: nothing was moved")
            moved.append(dst)
        for dst in moved:
            (old / dst.relative_to(new)).unlink()
    if os.environ.get("SHOTTAG_DATA"):      # a test's folder: never written down as the user's
        return new
    _pointer().parent.mkdir(parents=True, exist_ok=True)
    _pointer().write_text(json.dumps({"data_folder": str(new)}, ensure_ascii=False), encoding="utf-8")
    return new


CLOUD = (("google drive", "Google Drive"), ("my drive", "Google Drive"), ("mon drive", "Google Drive"),
         ("mijn drive", "Google Drive"), ("dropbox", "Dropbox"), ("icloud drive", "iCloud"), ("iclouddrive", "iCloud"),
         ("box", "Box"))


def cloud_service(path):
    """The cloud service a folder is synced by (OneDrive, Google Drive, Dropbox, iCloud), or None.
    Face fingerprints and names should stay on this computer unless you accept otherwise."""
    p = Path(path)
    full = str(p).lower()
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        root = os.environ.get(var)
        if root and (full + "\\").startswith(str(Path(root)).lower() + "\\"):
            return "OneDrive"
    for part in (x.lower() for x in p.parts):
        if part == "onedrive" or part.startswith("onedrive - "):
            return "OneDrive"
        for key, service in CLOUD:
            if part == key:
                return service
    return None
