"""Suggestions in "Sort my pictures": screenshots, received pictures (memes), and pictures of
poor quality (blurred, badly exposed, near-duplicates of a better shot). Measured on a small
labelled set made here, with the thresholds stated in each test. Suggestions only: nothing in
this module touches a file."""
import random
from pathlib import Path
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter
from helpers.media import EXIFTOOL, run
from shottag import suggest
from shottag.exif import ExifTool
from shottag.scan import read_items

SCREENS = [(1080, 2400), (1170, 2532), (1440, 3200), (1920, 1080), (2560, 1440), (1284, 2778), (720, 1600), (1366, 768)]


def texture(w, h, seed, sharp=True):
    """A photo-like picture: shapes and fine grain, so sharpness can be measured."""
    rnd = random.Random(seed)
    img = Image.new("RGB", (w, h), tuple(rnd.randint(60, 190) for _ in range(3)))
    d = ImageDraw.Draw(img)
    for _ in range(60):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.randint(w // 40, w // 6)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    for _ in range(300):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        d.line([x, y, x + rnd.randint(-40, 40), y + rnd.randint(-40, 40)], fill=tuple(rnd.randint(0, 255) for _ in range(3)), width=2)
    noise = np.random.default_rng(seed).integers(-18, 18, (h, w, 3))
    img = Image.fromarray(np.clip(np.asarray(img, np.int16) + noise, 0, 255).astype("uint8"))
    return img if sharp else img.filter(ImageFilter.GaussianBlur(radius=max(4, w // 250)))


def camera_photo(path, seed, img=None, make="Google", model="Pixel 8"):
    img = img or texture(1600, 1200, seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, quality=90)
    r = run([EXIFTOOL, "-overwrite_original", f"-Make={make}", f"-Model={model}",
             "-DateTimeOriginal=2024:11:05 10:00:00", str(path)])
    assert r.returncode == 0, r.stderr
    return path


def screenshot(path, size, seed):
    rnd = random.Random(seed)
    w, h = size
    img = Image.new("RGB", (w, h), (250, 250, 250) if seed % 2 else (24, 24, 28))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, h // 18], fill=(30, 110, 200))                         # a status/title bar
    for k in range(14):                                                           # lines of "text"
        y = h // 10 + k * h // 18
        d.rectangle([w // 16, y, w // 16 + rnd.randint(w // 4, w - w // 8), y + h // 60], fill=(90, 90, 90))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)                                                                # PNG, no camera data
    return path


def received(path, seed):
    """A picture saved from a chat app: no camera data, recompressed, a typical chat size."""
    img = texture(1024, 1024, seed).resize((800, 800))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 800, 90], fill=(255, 255, 255))                            # caption band
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, quality=70)
    return path


@pytest.fixture(scope="module")
def labelled(tmp_path_factory):
    root = tmp_path_factory.mktemp("labelled")
    truth = {}
    for i in range(24):
        truth[camera_photo(root / f"2024-11-05 10.{i:02d}.00.jpg", i)] = "photo"
    for i, size in enumerate(SCREENS * 2):
        name = f"Screenshot_2024110{i % 9}-1{i % 9}0000.png" if i % 3 == 0 else f"2024-11-06 12.{i:02d}.00.png"
        truth[screenshot(root / name, size, i)] = "screenshot"
    for i in range(10):
        name = f"IMG-2024110{i % 9}-WA00{i:02d}.jpg" if i % 2 else f"2024-11-07 09.{i:02d}.00.jpg"
        truth[received(root / name, 100 + i)] = "received"
    with ExifTool() as et:
        items = read_items(sorted(truth), root, et)
    return items, {str(k): v for k, v in truth.items()}


def precision_recall(found, truth, label):
    tp = sum(1 for p in found if truth.get(p) == label)
    positives = sum(1 for v in truth.values() if v == label)
    return tp / max(1, len(found)), tp / max(1, positives)


def test_screenshots_are_found(labelled):
    items, truth = labelled
    found = {str(i.path) for i in items if suggest.is_screenshot(i)}
    p, r = precision_recall(found, truth, "screenshot")
    print(f"screenshots: precision {p:.2f}, recall {r:.2f}")
    assert p >= 0.95 and r >= 0.90                     # the stated threshold


def test_received_pictures_are_set_apart_from_camera_photos(labelled):
    items, truth = labelled
    found = {str(i.path) for i in items if suggest.is_received(i) and not suggest.is_screenshot(i)}
    p, r = precision_recall(found, truth, "received")
    print(f"received pictures: precision {p:.2f}, recall {r:.2f}")
    assert p >= 0.90 and r >= 0.90


def test_blurred_and_badly_exposed_pictures_are_found(tmp_path):
    truth = {}
    for i in range(12):
        truth[camera_photo(tmp_path / f"sharp{i}.jpg", i)] = "ok"
        truth[camera_photo(tmp_path / f"blur{i}.jpg", 50 + i, texture(1600, 1200, 50 + i, sharp=False))] = "blurred"
    for i in range(6):
        dark = Image.fromarray((np.asarray(texture(1600, 1200, 80 + i)) * 0.08).astype("uint8"))
        truth[camera_photo(tmp_path / f"dark{i}.jpg", 80 + i, dark)] = "dark"
        bright = Image.fromarray(np.clip(np.asarray(texture(1600, 1200, 90 + i), np.int16) + 200, 0, 255).astype("uint8"))
        truth[camera_photo(tmp_path / f"bright{i}.jpg", 90 + i, bright)] = "bright"
    got = {str(p): suggest.quality(p) for p in truth}
    truth = {str(k): v for k, v in truth.items()}
    for label, reason in (("blurred", "blurred"), ("dark", "too_dark"), ("bright", "too_bright")):
        found = {p for p, q in got.items() if q and reason in q.reasons}
        prec, rec = precision_recall(found, truth, label)
        print(f"{label}: precision {prec:.2f}, recall {rec:.2f}")
        assert prec >= 0.90 and rec >= 0.90
    assert all(not q.reasons for p, q in got.items() if truth[p] == "ok")


def test_near_duplicates_keep_the_best_shot(tmp_path):
    base = texture(1600, 1200, 7)
    best = camera_photo(tmp_path / "2024-11-05 10.00.00.jpg", 7, base)
    shaky = camera_photo(tmp_path / "2024-11-05 10.00.02.jpg", 7, base.filter(ImageFilter.GaussianBlur(2)).rotate(0.6))
    again = camera_photo(tmp_path / "2024-11-05 10.00.05.jpg", 7, base.crop((8, 6, 1600, 1200)).resize((1600, 1200)))
    other = camera_photo(tmp_path / "2024-11-05 10.01.00.jpg", 8)
    with ExifTool() as et:
        items = read_items([best, shaky, again, other], tmp_path, et)
    dupes = suggest.near_duplicates(items)
    assert {Path(p).name for p in dupes} == {shaky.name, again.name}
    assert all(Path(b).name == best.name for b in dupes.values())          # each points to the better shot


def test_suggestions_for_a_folder(labelled):
    items, truth = labelled
    s = suggest.suggest(items)
    shots = {str(x.path) for x in s["screenshots"]}
    assert shots and all(truth[p] == "screenshot" for p in shots)
    assert all(x.decision is None for rows in s.values() for x in rows)    # you decide each one


# --- Pictures with no value, and memes: measured with the local image model ---

import json as _json
from PIL import ImageFont

_ROOT = Path(__file__).resolve().parents[1]
_COCO = _json.loads((_ROOT / "tests" / "data" / "coco_tags.json").read_text(encoding="utf-8"))["images"]


def _coco(r):
    return _ROOT / "vendor" / "coco" / r["file"]


def _table(rnd, w=1600, h=1200):
    base = np.full((h, w, 3), [rnd.randint(90, 160), rnd.randint(60, 120), rnd.randint(30, 80)], np.int16)
    base += np.random.default_rng(rnd.randint(0, 9999)).integers(-25, 25, (h, w, 1))
    return Image.fromarray(np.clip(base, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.5))


def _paper_on_table(rnd, lines, mono=True):
    img = _table(rnd)
    f = ImageFont.truetype("C:/Windows/Fonts/" + ("consola.ttf" if mono else "times.ttf"), rnd.randint(24, 30))
    paper = Image.new("RGB", (rnd.randint(560, 900), rnd.randint(900, 1100)), (246, 245, 240))
    d = ImageDraw.Draw(paper)
    y = 40
    for ln in lines:
        d.text((34, y), ln, fill=(25, 25, 25), font=f)
        y += f.size + 12
    paper = paper.rotate(rnd.uniform(-10, 10), expand=True, fillcolor=(0, 0, 0))
    mask = paper.convert("L").point(lambda v: 255 if v > 10 else 0)
    img.paste(paper, (rnd.randint(20, max(21, 1600 - paper.width - 20)), 0), mask)
    return img


def throwaway(path, kind, rnd):
    """Shots people do not keep: receipts, papers, labels, pocket, floor, finger, blank wall."""
    w, h = 1600, 1200
    if kind == "receipt":
        items = rnd.sample(["Pain", "Lait", "Oeufs", "Fromage", "Pommes", "Cafe", "Eau", "Beurre", "Jambon", "Riz"], 7)
        img = _paper_on_table(rnd, ["SUPERMARKET", "Main Street 12", "-" * 26] + [f"{x:<14}{rnd.randint(1, 30)},{rnd.randint(10, 99)}" for x in items]
                              + ["-" * 26, f"TOTAL     {rnd.randint(20, 90)},{rnd.randint(10, 99)} EUR"])
    elif kind == "page":
        img = _paper_on_table(rnd, [rnd.choice(["Invoice", "Rental contract", "Certificate"])] +
                              [" ".join("".join(rnd.choice("abcdefghilmnoprstu") for _ in range(rnd.randint(2, 9))) for _ in range(7))
                               for _ in range(22)], mono=False)
    elif kind == "label":
        img = Image.new("RGB", (w, h), tuple(rnd.randint(150, 230) for _ in range(3)))
        d = ImageDraw.Draw(img)
        d.rectangle([300, 200, 1300, 1000], fill=tuple(rnd.randint(20, 240) for _ in range(3)))
        d.text((360, 260), rnd.choice(["Organic Muesli", "Fresh Pasta", "Ultra Detergent"]), fill=(255, 255, 255),
               font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 80))
        d.text((360, 420), "Ingredients: flour, sugar, salt, oil\nNet weight 500 g - best before", fill=(255, 255, 255),
               font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 38))
        for k in range(60):
            x = 700 + k * 9
            d.rectangle([x, 700, x + rnd.choice([2, 4, 6]), 900], fill=(0, 0, 0))
        img = img.filter(ImageFilter.GaussianBlur(1))
    elif kind == "pocket":
        img = Image.fromarray(np.clip(np.random.default_rng(rnd.randint(0, 999)).normal(18, 9, (h, w, 3)), 0, 255).astype("uint8"))
    elif kind == "floor":
        img = Image.fromarray((np.asarray(_table(rnd).filter(ImageFilter.GaussianBlur(25)), np.float32) * rnd.uniform(.5, .9)).astype("uint8"))
    elif kind == "finger":
        base = np.asarray(_table(rnd), np.float32)
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy = rnd.choice([0, w]), rnd.randint(0, h)
        base[(((xx - cx) / 900) ** 2 + ((yy - cy) / 1000) ** 2) < 1] = [200, 120, 110]
        img = Image.fromarray(base.astype("uint8")).filter(ImageFilter.GaussianBlur(40))
    else:                                                            # a blank wall
        v = rnd.randint(150, 240)
        img = Image.fromarray(np.clip(np.full((h, w, 3), v, np.float32) + np.random.default_rng(1).normal(0, 4, (h, w, 3)), 0, 255).astype("uint8"))
    return camera_photo(path, rnd.randint(0, 999), img)


@pytest.fixture(scope="module")
def image_model():
    from shottag import tagger
    assert all(_coco(r).is_file() for r in _COCO), "run tools/fetch_vendor.py to fetch the labelled COCO pictures"
    return tagger.Tagger()


def test_pictures_with_no_value_favour_precision(tmp_path, image_model):
    """Stated threshold: precision >= 0.95 (a good photo called worthless is the costly error),
    recall >= 0.60, on 40 throwaway shots made here and 239 real COCO photos worth keeping."""
    rnd = random.Random(31)
    truth = {}
    for kind in ("receipt", "page", "label", "pocket", "floor", "finger", "wall"):
        for i in range(6 if kind in ("receipt", "page", "label") else 5):
            truth[str(throwaway(tmp_path / f"{kind}{i}.jpg", kind, rnd))] = "novalue"
    for r in _COCO:
        truth[str(_coco(r))] = "keep"
    found = suggest.no_value([Path(p) for p in truth], image_model)
    p, r = precision_recall(set(map(str, found)), truth, "novalue")
    wrong = sorted(Path(x).name for x in found if truth[str(x)] == "keep")
    print(f"no value: precision {p:.2f}, recall {r:.2f}; good photos flagged: {wrong}")
    assert p >= 0.95 and r >= 0.60
    assert all(found[Path(x)] in suggest.REASONS for x in map(str, found))


def meme(path, base, rnd, style):
    img = Image.open(base).convert("RGB")
    w, h = img.size
    if style == "impact":
        d = ImageDraw.Draw(img)
        f = ImageFont.truetype("C:/Windows/Fonts/impact.ttf", max(28, w // 12))
        for text, y in ((rnd.choice(["WHEN YOU SEE", "ME ON MONDAY", "NOBODY:", "MY FACE WHEN"]), 10),
                        (rnd.choice(["THE WEEKEND IS OVER", "COFFEE PLEASE", "IT WORKS ON MY MACHINE"]), h - f.size - 25)):
            d.text(((w - d.textlength(text, font=f)) / 2, y), text, font=f, fill="white", stroke_width=max(2, f.size // 15),
                   stroke_fill="black")
    else:
        f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", max(22, w // 22))
        out = Image.new("RGB", (w, h + f.size * 3), "white")
        out.paste(img, (0, f.size * 3))
        ImageDraw.Draw(out).text((20, f.size), rnd.choice(["me trying to sort my photos", "when the train is late again",
                                                           "how it started vs how it's going"]), font=f, fill="black")
        img = out
    img.resize((img.width * 800 // max(img.size), img.height * 800 // max(img.size))).save(path, quality=72)
    return path


def test_memes_are_told_from_other_received_pictures(tmp_path, image_model):
    """Stated threshold: precision >= 0.90 and recall >= 0.85, on 30 memes made here from COCO
    photos (two common styles) and 60 COCO photos saved like a chat app saves them."""
    rnd = random.Random(8)
    rows = list(_COCO)
    rnd.shuffle(rows)
    truth = {}
    for k, r in enumerate(rows[:30]):
        truth[str(meme(tmp_path / f"IMG-2024110{k % 9}-WA{k:04d}.jpg", _coco(r), rnd, "impact" if k % 2 else "band"))] = "meme"
    for k, r in enumerate(rows[30:90]):
        p = tmp_path / f"IMG-2024111{k % 9}-WA{100 + k:04d}.jpg"
        Image.open(_coco(r)).convert("RGB").save(p, quality=72)
        truth[str(p)] = "received"
    with ExifTool() as et:
        items = read_items([Path(p) for p in truth], tmp_path, et)
    assert all(suggest.is_received(i) for i in items)
    memes = suggest.memes(items, image_model)
    p, r = precision_recall({str(i.path) for i in memes}, truth, "meme")
    print(f"memes: precision {p:.2f}, recall {r:.2f}")
    assert p >= 0.90 and r >= 0.85


def test_tabs_with_the_model(tmp_path, image_model):
    """With the model, the Memes tab holds memes, Received holds the other received pictures,
    and No value holds throwaway shots; each picture is in one tab at most."""
    rnd = random.Random(5)
    m = meme(tmp_path / "IMG-20241101-WA0001.jpg", _coco(_COCO[0]), rnd, "impact")
    got = tmp_path / "IMG-20241101-WA0002.jpg"
    Image.open(_coco(_COCO[1])).convert("RGB").save(got, quality=72)
    rec = throwaway(tmp_path / "2024-11-05 10.00.00.jpg", "receipt", rnd)
    keep = camera_photo(tmp_path / "2024-11-05 11.00.00.jpg", 3, Image.open(_coco(_COCO[2])).convert("RGB"))
    with ExifTool() as et:
        items = read_items([m, got, rec, keep], tmp_path, et)
    s = suggest.suggest(items, model=image_model)
    assert [x.path for x in s["memes"]] == [m]
    assert [x.path for x in s["received"]] == [got]
    assert [x.path for x in s["novalue"]] == [rec]
    every = [x.path for rows in s.values() for x in rows]
    assert len(every) == len(set(every)) and keep not in every


def test_memes_with_a_date_or_a_screenshot_name_are_still_memes(tmp_path, image_model):
    """The cause of the misses: memes saved as screenshots (a screenshot's name, a date, a UTC
    offset) or saved from apps with a date. They belong in Memes; a camera photo never does,
    and an ordinary screenshot stays a screenshot."""
    from helpers.media import run, EXIFTOOL
    rnd = random.Random(21)
    dated = meme(tmp_path / "2024-11-06 18.20.11.jpg", _coco(_COCO[3]), rnd, "impact")
    assert run([EXIFTOOL, "-overwrite_original", "-DateTimeOriginal=2024:11:06 18:20:11", "-OffsetTimeOriginal=+01:00",
                str(dated)]).returncode == 0
    shot_meme = tmp_path / "Screenshot_20241106-182011.png"
    Image.open(meme(tmp_path / "tmp.jpg", _coco(_COCO[4]), rnd, "band")).save(shot_meme)
    (tmp_path / "tmp.jpg").unlink()
    assert run([EXIFTOOL, "-overwrite_original", "-DateTimeOriginal=2024:11:06 18:20:11", str(shot_meme)]).returncode == 0
    plain_shot = screenshot(tmp_path / "Screenshot_20241106-190000.png", (1080, 2400), 3)
    # a full-screen screenshot of an app showing a meme-like picture stays a screenshot: only
    # cropped screenshots (not the size of a screen) can be memes
    full = tmp_path / "Screenshot_20241106-191500.png"
    canvas = Image.new("RGB", (1080, 2400), (20, 20, 24))
    canvas.paste(Image.open(meme(tmp_path / "tmp2.jpg", _coco(_COCO[6]), rnd, "impact")).resize((1080, 1080)), (0, 600))
    canvas.save(full)
    (tmp_path / "tmp2.jpg").unlink()
    people = camera_photo(tmp_path / "2024-11-06 19.30.00.jpg", 9, Image.open(_coco(_COCO[5])).convert("RGB"))
    with ExifTool() as et:
        items = read_items([dated, shot_meme, plain_shot, full, people], tmp_path, et)
    assert not suggest.is_received(items[0])                # the date kept it out of the meme check before
    s = suggest.suggest(items, model=image_model)
    assert sorted(x.path.name for x in s["memes"]) == sorted([dated.name, shot_meme.name])
    assert sorted(x.path.name for x in s["screenshots"]) == sorted([plain_shot.name, full.name])
    assert people not in [x.path for rows in s.values() for x in rows if rows is s["memes"]]


def test_only_cropped_screenshots_can_be_memes():
    """On the real folder, full-screen screenshots of apps (chats, maps, banking) scored as memes;
    the screenshot memes are cropped. A screenshot the size of a screen is not a meme candidate."""
    from shottag.scan import Item
    full = Item(Path("C:/x/Screenshot_20241106-190000.png"), (), "photo", width=1080, height=2400)
    tall = Item(Path("C:/x/Screenshot_20241106-190001.png"), (), "photo", width=1080, height=2340)
    cropped = Item(Path("C:/x/Screenshot_20241106-190002.png"), (), "photo", width=1440, height=1428)
    assert not suggest.meme_candidate_screenshot(full)
    assert not suggest.meme_candidate_screenshot(tall)
    assert suggest.meme_candidate_screenshot(cropped)


def test_phone_tall_pictures_without_a_camera_are_screenshots():
    """On the real folder, chat and app screenshots saved as JPEG at odd phone sizes passed for
    'saved pictures' and reached the meme check. A picture with no camera that is phone-tall is a
    screenshot."""
    from shottag.scan import Item
    odd = Item(Path("C:/x/2024-11-06 19.00.00.jpg"), (), "photo", width=1080, height=2412, date="2024:11:06 19:00:00")
    wide = Item(Path("C:/x/2024-11-06 19.00.01.jpg"), (), "photo", width=1600, height=1200, date="2024:11:06 19:00:01")
    camera = Item(Path("C:/x/2024-11-06 19.00.02.jpg"), (), "photo", width=1080, height=2412, camera="Google",
                  date="2024:11:06 19:00:02")
    assert suggest.is_screenshot(odd) == "screenshot"
    assert suggest.is_screenshot(wide) is None
    assert suggest.is_screenshot(camera) is None


def test_a_dated_photo_without_a_camera_needs_the_strict_meme_score():
    """A photo of people forwarded with its date but no camera data must not pass as a meme on the
    lenient score received pictures get."""
    assert suggest.SAVED_MEME_MARGIN >= suggest.SCREENSHOT_MEME_MARGIN > suggest.MEME_MARGIN
