"""A photo's score, as Cloud AI gives it (look.py asks): technique, composition, people, emotion and memory, 0 to 25
each, out of 100 together. With nobody in the photo, People is left out and the other three are scaled back to 100, so a
landscape is not penalised.

A score written by an older version may also hold the photo's place in its album's top (Top, TopBy) and "local-siglip" as
its author: the picture model of 0.6, which 0.7 no longer has."""
import io, math, re
from pathlib import Path
from . import ai, folderdate

HAIKU, LOCAL = "claude-haiku-5-5", "local-siglip"
SIDE = 1000               # the longest side of the copy that is sent
TOP = 10
GIVE_UP = 5               # failures in a row (a wrong key, no network): the rest is not tried
WORDS = 8                 # keywords kept per photo, at most
KINDS = ("photo", "poor", "meme", "screenshot", "document")


def words_of(a):
    """Clean keywords, none twice, at most WORDS."""
    raw = a.get("keywords") if isinstance(a, dict) else None
    out = []
    for w in raw if isinstance(raw, list) else []:
        w = " ".join(w.split()) if isinstance(w, str) else ""
        if w and len(w) <= 40 and not re.search(r"[;|<>{}\[\]]", w) and w.casefold() not in {x.casefold() for x in out}:
            out.append(w)
    return out[:WORDS]


# --- A score, as a plain dict (it is also what the file holds)

def from_answer(a, by):
    """The score of one answer. ValueError when it is not four whole numbers from 0 to 25."""
    def part(k):
        v = a.get(k) if isinstance(a, dict) else None
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 25:
            raise ValueError(f"{k}: {v!r} is not a whole number from 0 to 25")
        return v
    t, c, e = part("technique"), part("composition"), part("emotion")
    if not isinstance(a.get("people_visible"), bool):
        raise ValueError("people_visible is missing")
    p = part("people") if a["people_visible"] else None
    total = t + c + e + p if p is not None else round((t + c + e) * 100 / 75)
    return dict(score=total, technique=t, composition=c, people=p, emotion=e, by=by, top=None, top_by=None,
                **({"kind": a["kind"]} if a.get("kind") in KINDS else {}))


def album_of(item):
    """The album a photo belongs to: its innermost folder with a date of its own ("2024-11-05 au 07 -
    Porto"), so that a camera's subfolder counts with its event; else simply its folder."""
    parts = tuple(item.above) + tuple(item.rel_dirs)
    parent, best = None, None
    for i, part in enumerate(parts):
        fd, _ = folderdate.parse(part, parent)
        if fd:
            parent = fd
            if fd.precision not in ("year", "years", "decade"):
                best = i
    folder = Path(item.path).parent
    for _ in range(len(parts) - 1 - best if best is not None else 0):
        folder = folder.parent
    return str(folder)


# --- Cost, known before anything is sent

def image_tokens(engine, w, h):
    if engine == "gemini":
        return ai.GEMINI_IMAGE_TOKENS
    s = min(1.0, SIDE / max(w, h)) if w and h else 1.0
    w, h = (max(1, round(w * s)), max(1, round(h * s))) if w and h else (SIDE, SIDE)
    return math.ceil(w / 28) * math.ceil(h / 28)


def prepare(path):
    """The JPEG bytes that are sent: small, upright, no metadata."""
    from . import faces
    img = faces.load_image(path, SIDE)
    img.thumbnail((SIDE, SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)          # no exif= argument: no metadata goes out
    return buf.getvalue()

