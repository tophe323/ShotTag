"""The user's choices, saved in settings.json. A damaged file or unknown value falls back to the
default. What an older version kept here and this one does not use stays in the file, so that going
back to it works. API keys are not here: they live in Windows Credential Manager (see keys.py)."""
import json
from . import theme, tools

CHOICES = {
    "theme": theme.MODES,
    "mode": ("sidecar", "infile"),
    "score_ai": ("claude", "gemini", "local"),
    "album_language": ("fr", "en"),
    "faces_zoom": (100, 200, 400),
    "faces_order": ("folder", "best", "weakest"),
    "face_chance": (50, 60, 70, 80, 90, 95),
    "photo_sort": ("score", "name", "oldest", "newest"),
}
DEFAULTS = {
    "theme": "auto",         # "auto" follows Windows
    "mode": "infile",      # in the photo itself: what other programs read first
    "score_ai": "claude",    # which Cloud AI; "local": none
    "gemini_model": "gemini-3.5-flash-lite",
    "scan_claude": "claude-haiku-5-5",       # not claude_model, 0.6's for places: a dearer one chosen there does not raise the price here
    "last_folder": "",
    "faces_zoom": 100,       # the People page: how big its faces are, and their order
    "faces_order": "best",
    "face_chance": 80,       # a face is suggested as someone from this chance on, in percent
    "photo_size": 1,         # the Photos page: small, medium or big photos
    "photo_sort": "score",
    "side_width": 280,       # how wide the photo on the right is, on every page
    # Sorting pictures: where albums go and how their folders are named (library.Layout as a dict)
    "pictures_root": "",
    "layout": {},
    "album_language": "fr",  # of the names suggested for new albums; the app itself is in English
    "screenshots_folder": "",
    "memes_folder": "",
}


def path():
    return tools.app_data() / "settings.json"


def _in_file():
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load():
    s = dict(DEFAULTS)
    for k, v in _in_file().items():
        if k in DEFAULTS and isinstance(v, type(DEFAULTS[k])) and (k not in CHOICES or v in CHOICES[k]):
            s[k] = v
    return s


def save(s):
    path().write_text(json.dumps({**_in_file(), **{k: s[k] for k in DEFAULTS if k in s}}, indent=1, ensure_ascii=False), encoding="utf-8")
