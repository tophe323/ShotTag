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
    "meme": N_("A meme: text over a picture, or a picture made to be shared."),
    "nearly_blank": N_("An almost uniform picture: probably taken by accident."),
    "no_detail": N_("Almost no detail: probably a finger over the lens or a shot taken by accident."),
    "receipt": N_("A receipt or a document."),
    "label": N_("A label or packaging."),
    "parking": N_("A parking space or ticket."),
    "accident": N_("Looks like a shot taken by accident."),
}

# Pictures with no value: what the local image model sees (SigLIP), against what people keep.
# A picture is suggested when its best "throwaway" description beats its best "worth keeping"
# one by NOVALUE_MARGIN, or when it is almost uniform / has almost no detail. Set on a labelled
# set to favour precision: on 239 real COCO photos worth keeping, none passes.
NOVALUE_MARGIN = 0.065
BLANK_CONTRAST = 4.0          # grey levels of spread on a 64x48 copy
NO_DETAIL = 8.0               # sharpness (variance of the Laplacian)
JUNK = {
    "receipt": ["a photo of a receipt", "a photo of a shopping receipt", "a photo of a document",
                "a photo of a page of text", "a photo of a form"],
    "label": ["a photo of a product label", "a photo of food packaging", "a photo of a barcode"],
    "parking": ["a photo of a parking space number", "a photo of a parking ticket"],
    "accident": ["a photo taken by accident inside a pocket", "a completely black photo", "a blurry photo of the floor",
                 "a photo of a finger covering the camera lens", "a blank photo of a plain wall"],
}
KEEP = ["a photo of people", "a photo of a person", "a photo of friends", "a photo of a family", "a photo of a landscape",
        "a photo of a city street", "a photo of an animal", "a photo of a meal", "a photo of a building", "a photo of nature",
        "a photo of a room", "a photo of a vehicle", "a photo of sports", "a photo of children", "a photo of a party"]
# Memes among received pictures: the model's "meme" against "photo", helped by the words Windows reads
MEME = ["a meme", "an internet meme with a caption", "a funny meme with text", "a picture with impact font text on it"]
PHOTO = ["a photo", "a photo of people", "a photo of an animal", "a photo of a street", "a photo of food", "a photo of a room"]
MEME_MARGIN = 0.01
MEME_WORDS, MEME_WORDS_MARGIN = 4, -0.02
# A screenshot of a meme is a meme; an ordinary screenshot (a chat, an app) is not. Screenshots
# always carry words, so for them only the model decides, with a stricter margin.
SCREENSHOT_MEME_MARGIN = 0.05
# A picture saved from an app with its date (no camera data) may be a forwarded photo of people:
# it needs the strict score too, with no word-count shortcut.
SAVED_MEME_MARGIN = 0.05


def _text_bank(model, name, texts):
    cache = model.__dict__.setdefault("_suggest_banks", {})
    if name not in cache:
        cache[name] = model.text_vectors(texts)
    return cache[name]


def _vectors(paths, model):
    vecs = model.image_vectors(list(paths))
    return {Path(p): v for p, v in zip(paths, vecs) if v is not None}


# A cover for an album: the picture most like a good photo and least like a document or an accident
COVER = ["a beautiful photo", "a great travel photo", "a stunning landscape photo", "a happy photo of friends",
         "a beautiful photo of a family", "a professional photograph", "a scenic view"]


def cover(items, model, qualities=None):
    """The album picture to propose as its cover, or None. Blurred, dark, blank or detail-free
    pictures are never proposed; among the rest, the image model chooses."""
    if model is None:
        return None
    qualities = qualities if qualities is not None else {}
    ok = []
    for it in items:
        if it.kind != "photo":
            continue
        q = qualities.get(str(it.path)) or quality(it.path)
        qualities[str(it.path)] = q
        if q and not q.reasons and q.contrast >= BLANK_CONTRAST and q.sharpness >= NO_DETAIL:
            ok.append(it.path)
    if not ok:
        return None
    vecs = _vectors(ok, model)
    keys = list(vecs)
    if not keys:
        return None
    V = np.stack([vecs[k] for k in keys])
    good = (V @ _text_bank(model, "cover", COVER).T).max(1)
    junk = np.max(np.stack([(V @ _text_bank(model, "junk_" + k, texts).T).max(1) for k, texts in JUNK.items()]), 0)
    return keys[int(np.argmax(good - junk))]


def no_value(paths, model=None, qualities=None):
    """{path: reason} for pictures that do not seem worth keeping. Image measures first (almost
    uniform, no detail); then, with the model, receipts, documents, labels and accidental shots."""
    qualities = qualities if qualities is not None else {}
    out, rest = {}, []
    for p in map(Path, paths):
        q = qualities.get(str(p)) or quality(p)
        qualities[str(p)] = q
        if not q:
            continue
        if q.contrast < BLANK_CONTRAST:
            out[p] = "nearly_blank"
        elif q.sharpness < NO_DETAIL:
            out[p] = "no_detail"
        else:
            rest.append(p)
    if model is not None and rest:
        vecs = _vectors(rest, model)
        keys = list(vecs)
        V = np.stack([vecs[k] for k in keys])
        keep = (V @ _text_bank(model, "keep", KEEP).T).max(1)
        best, best_kind = np.full(len(keys), -9.0), [None] * len(keys)
        for kind, texts in JUNK.items():
            sims = (V @ _text_bank(model, "junk_" + kind, texts).T).max(1)
            for i, v in enumerate(sims):
                if v > best[i]:
                    best[i], best_kind[i] = v, kind
        for i, k in enumerate(keys):
            if best[i] - keep[i] > NOVALUE_MARGIN:
                out[k] = best_kind[i]
    return out


def meme_candidate_screenshot(item):
    """A cropped screenshot (not the size of a screen, not phone-tall) can be a meme; a full-screen
    screenshot of an app almost never is."""
    w, h = item.width, item.height
    if not w or not h or (w, h) in SCREEN_SIZES or (h, w) in SCREEN_SIZES:
        return False
    return max(w, h) / min(w, h) < 1.7


def memes(items, model, margin=MEME_MARGIN, use_words=True):
    """The pictures among items that are memes."""
    from . import ocr
    items = list(items)
    if not items or model is None:
        return []
    vecs = _vectors([i.path for i in items], model)
    keys = [i for i in items if Path(i.path) in vecs]
    if not keys:
        return []
    V = np.stack([vecs[Path(i.path)] for i in keys])
    score = (V @ _text_bank(model, "meme", MEME).T).max(1) - (V @ _text_bank(model, "photo", PHOTO).T).max(1)
    out = []
    for it, m in zip(keys, score):
        if m > margin:
            out.append(it)
        elif use_words and m > MEME_WORDS_MARGIN and len(ocr.normalise(ocr.read_text(it.path)).split()) >= MEME_WORDS:
            out.append(it)                      # text on it, and not far from a meme
    return out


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
    # phone-tall with no camera: a phone screen at a size the list does not know (1080x2412...)
    if w and h and max(w, h) / min(w, h) >= 1.9 and 600 <= min(w, h) <= 1600:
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
    contrast: float = 0.0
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
    small = np.asarray(Image.fromarray(g.astype("uint8")).resize((64, 48), Image.BILINEAR), np.float32)
    q = Quality(sharpness=sharp, brightness=mean, fingerprint=_fingerprint(g), contrast=float(small.std()))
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


def suggest(items, progress=None, cancelled=lambda: False, model=None):
    """{"screenshots", "memes", "received", "quality", "novalue"}: lists of sortflow.Suggestion,
    one per picture at most, each with its reason. With the local image model (tagger.Tagger),
    memes are told from other received pictures and throwaway shots are recognised."""
    from .sortflow import Suggestion
    out = {"screenshots": [], "memes": [], "received": [], "quality": [], "novalue": []}
    qualities = {}
    taken = set()
    received, shots, saved = [], [], []
    photos = [i for i in items if i.kind == "photo"]
    for n, it in enumerate(photos):
        if cancelled():
            break
        r = is_screenshot(it)
        if r:
            shots.append((it, r))
            taken.add(str(it.path))
            continue
        if is_received(it):
            received.append(it)
            taken.add(str(it.path))
            continue
        if not _has_camera(it) and not it.gps:
            saved.append(it)               # saved from an app with a date: may be a meme too
        qualities[str(it.path)] = quality(it.path)
        if progress and n % 50 == 0:
            progress(n, len(photos))
    # Memes: among every picture without a camera behind it, not only the ones without a date
    meme_paths = {str(i.path) for i in memes(received, model)}
    meme_paths |= {str(i.path) for i in memes(saved, model, SAVED_MEME_MARGIN, use_words=False)}
    meme_paths |= {str(i.path) for i in memes([it for it, _r in shots if meme_candidate_screenshot(it)], model,
                                              SCREENSHOT_MEME_MARGIN, use_words=False)}
    for it, r in shots:
        if str(it.path) in meme_paths:
            out["memes"].append(Suggestion(it.path, REASONS["meme"]))
        else:
            out["screenshots"].append(Suggestion(it.path, REASONS[r]))
    for it in received:
        if str(it.path) in meme_paths:
            out["memes"].append(Suggestion(it.path, REASONS["meme"]))
        else:
            out["received"].append(Suggestion(it.path, REASONS["received"]))
    for it in saved:
        if str(it.path) in meme_paths:
            out["memes"].append(Suggestion(it.path, REASONS["meme"]))
            taken.add(str(it.path))
    camera = [i for i in photos if str(i.path) not in taken]
    worthless = no_value([i.path for i in camera if qualities.get(str(i.path))], model, qualities)
    for p, why in worthless.items():
        out["novalue"].append(Suggestion(Path(p), REASONS[why]))
        taken.add(str(p))
    for it in camera:
        q = qualities.get(str(it.path))
        if str(it.path) not in taken and q and q.reasons:
            out["quality"].append(Suggestion(it.path, REASONS[q.reasons[0]]))
            taken.add(str(it.path))
    rest = [i for i in camera if str(i.path) not in taken]
    for weaker, _best in near_duplicates(rest, qualities).items():
        out["quality"].append(Suggestion(Path(weaker), REASONS["duplicate"]))
    return out
