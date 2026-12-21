"""Suggestions for "Sort my pictures": screenshots, pictures received from others (often memes),
and pictures of poor quality. Suggestions only: you keep or delete each one; nothing here
touches a file.

- A screenshot has no camera behind it: no maker in its metadata, the size of a screen, or
  "Screenshot" in its name.
- A received picture has no camera data either, and a chat app's name or no date taken.
- Quality is measured on a small grey copy: sharpness (variance of the Laplacian), brightness
  (too dark or too bright overall), and near-duplicates (a 64-bit picture fingerprint, for
  pictures taken within two minutes of each other; the sharpest one is the one to keep)."""
import re
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from PIL import Image
from .i18n import N_

SCREEN_SIZES = {(720, 1280), (720, 1600), (750, 1334), (828, 1792), (1080, 1920), (1080, 2160), (1080, 2220),
                (1080, 2280), (1080, 2340), (1080, 2400), (1080, 2408), (1125, 2436), (1170, 2532), (1179, 2556),
                (1242, 2688), (1284, 2778), (1290, 2796), (1440, 2560), (1440, 2960), (1440, 3040), (1440, 3088),
                (1440, 3120), (1440, 3200), (1366, 768), (1280, 720), (1600, 900), (1920, 1080), (1920, 1200),
                (2560, 1440), (2560, 1600), (2880, 1800), (3840, 2160), (1536, 2048), (1620, 2160), (1668, 2388)}
SCREEN_WORDS = re.compile(r"screenshot|screen shot|capture d.?[ée]cran|schermafbeelding|bildschirmfoto|captura", re.I)
RECEIVED_NAMES = re.compile(r"(^IMG-\d{8}-WA\d+)|(^FB_IMG_)|(^received_)|(^Screenshot_.*Instagram)|(-WA\d{4})", re.I)
BLUR = 70          # below this sharpness a picture is suggested as blurred (measured on the labelled set)
DARK, BRIGHT = 0.10, 0.90
DUPLICATE_SECONDS = 120
DUPLICATE_BITS = 10

REASONS = {
    "screenshot": N_("A screenshot: no camera, the size of a screen."),
    "screenshot_name": N_("A screenshot, by its name."),
    "received": N_("Received or saved from an app: no camera data."),
    "blurred": N_("Blurred."),
    "too_dark": N_("Too dark."),
    "too_bright": N_("Too bright."),
    "duplicate": N_("A near-duplicate of a better shot taken just before or after."),
}


def _has_camera(item):
    cam = (getattr(item, "camera", "") or "").strip()
    return bool(cam) and not cam.lower().startswith(("handler", "core media"))


def is_screenshot(item):
    """The reason when an item looks like a screenshot, else None."""
    if item.kind != "photo":
        return None
    if SCREEN_WORDS.search(item.path.name) or SCREEN_WORDS.search(item.path.parent.name):
        return "screenshot_name"
    if _has_camera(item) or item.gps:
        return None
    w, h = item.width, item.height
    if (w, h) in SCREEN_SIZES or (h, w) in SCREEN_SIZES:
        return "screenshot"
    return None


def is_received(item):
    """The reason when an item looks received or saved from an app, else None."""
    if item.kind != "photo" or _has_camera(item) or item.gps:
        return None
    if RECEIVED_NAMES.search(item.path.name) or not item.date:
        return "received"
    return None


@dataclass
class Quality:
    reasons: list = field(default_factory=list)
    sharpness: float = 0.0
    brightness: float = 0.0
    fingerprint: int = 0


def _grey(path, side=512):
    with Image.open(path) as im:
        im.draft("L", (side, side))
        im = im.convert("L")
        im.thumbnail((side, side))
        return np.asarray(im, np.float32)


def _fingerprint(g):
    """dHash: 64 bits saying where the picture gets brighter from left to right."""
    small = np.asarray(Image.fromarray(g.astype("uint8")).resize((9, 8), Image.BILINEAR), np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def quality(path):
    """Sharpness, brightness and fingerprint of one picture, with what looks wrong."""
    try:
        g = _grey(path)
    except Exception:
        return None
    lap = g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:] - 4 * g[1:-1, 1:-1]
    sharp = float(lap.var())
    light = g / 255.0
    mean, p05, p95 = float(light.mean()), float(np.percentile(light, 5)), float(np.percentile(light, 95))
    q = Quality(sharpness=sharp, brightness=mean, fingerprint=_fingerprint(g))
    if mean < DARK and p95 < 0.35:
        q.reasons.append("too_dark")
    elif mean > BRIGHT and p05 > 0.70:
        q.reasons.append("too_bright")
    elif sharp < BLUR:
        q.reasons.append("blurred")
    return q


def near_duplicates(items, qualities=None):
    """{path of a weaker shot: path of the best one} for pictures taken within two minutes of each
    other that look the same."""
    from .sorting import instant
    photos = sorted(((instant(i), i) for i in items if i.kind == "photo" and instant(i)), key=lambda x: x[0])
    qualities = qualities if qualities is not None else {}
    for _t, i in photos:
        if str(i.path) not in qualities:
            qualities[str(i.path)] = quality(i.path)
    out = {}
    group = []

    def close(group):
        if len(group) > 1:
            best = max(group, key=lambda p: qualities[p].sharpness)
            for p in group:
                if p != best:
                    out[p] = best

    for k, (t, i) in enumerate(photos):
        q = qualities.get(str(i.path))
        if not q:
            continue
        if group:
            t0, last = group_meta[-1]
            same = (t - t0).total_seconds() <= DUPLICATE_SECONDS and \
                bin(qualities[last].fingerprint ^ q.fingerprint).count("1") <= DUPLICATE_BITS
            if same:
                group.append(str(i.path))
                group_meta.append((t, str(i.path)))
                continue
            close(group)
        group = [str(i.path)]
        group_meta = [(t, str(i.path))]
    close(group)
    return out


def suggest(items, progress=None, cancelled=lambda: False):
    """{"screenshots": [...], "memes": [...], "quality": [...]} of sortflow.Suggestion, one per
    picture at most, each with its reason."""
    from .sortflow import Suggestion
    out = {"screenshots": [], "memes": [], "quality": []}
    qualities = {}
    taken = set()
    photos = [i for i in items if i.kind == "photo"]
    for n, it in enumerate(photos):
        if cancelled():
            break
        r = is_screenshot(it)
        if r:
            out["screenshots"].append(Suggestion(it.path, REASONS[r]))
            taken.add(str(it.path))
            continue
        r = is_received(it)
        if r:
            out["memes"].append(Suggestion(it.path, REASONS[r]))
            taken.add(str(it.path))
            continue
        q = quality(it.path)
        qualities[str(it.path)] = q
        if q and q.reasons:
            out["quality"].append(Suggestion(it.path, REASONS[q.reasons[0]]))
            taken.add(str(it.path))
        if progress and n % 50 == 0:
            progress(n, len(photos))
    camera = [i for i in photos if str(i.path) not in taken]
    for weaker, _best in near_duplicates(camera, qualities).items():
        out["quality"].append(Suggestion(Path(weaker), REASONS["duplicate"]))
    return out
