"""The user's choices, saved in settings.json. A damaged file or unknown value falls back to the
default. API keys are not here: they live in Windows Credential Manager (see secrets.py)."""
import json
from . import i18n, theme, tools

CHOICES = {
    "language": tuple(i18n.LANGUAGES),
    "theme": theme.MODES,
    "mode": ("sidecar", "infile"),
    "place_ai": ("gemini", "claude"),
    "score_ai": ("claude", "gemini", "local"),
    "faces_view": ("list", "thumbs"),
    "faces_zoom": (100, 200, 400),
    "faces_order": ("folder", "best", "weakest"),
}
DEFAULTS = {
    "language": "fr",
    "theme": "auto",         # "auto" follows Windows
    "mode": "infile",      # in the photo itself: what other programs read first
    "place_ai": "gemini",
    "score_ai": "claude",    # keywords, score and ideas: Haiku looks, Sonnet compares the best (score.py)
    "gemini_model": "gemini-3.5-flash-lite",
    "claude_model": "claude-haiku-5-5",
    "last_folder": "",
    "faces_view": "list",    # the People page: a list or thumbnails, their size, and their order
    "faces_zoom": 100,
    "faces_order": "folder",
    "skip_welcome": False,
    # Sorting pictures: where albums go and how their folders are named (library.Layout as a dict)
    "pictures_root": "",
    "layout": {},
    "screenshots_folder": "",
    "memes_folder": "",
}


def path():
    return tools.app_data() / "settings.json"


def load():
    s = dict(DEFAULTS)
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if k not in DEFAULTS or not isinstance(v, type(DEFAULTS[k])):
                continue
            if k in CHOICES and v not in CHOICES[k]:
                continue
            s[k] = v
    return s


def save(s):
    path().write_text(json.dumps({k: s[k] for k in DEFAULTS if k in s}, indent=1, ensure_ascii=False), encoding="utf-8")
