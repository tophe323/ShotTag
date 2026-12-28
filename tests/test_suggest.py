"""What Review junk is made of: screenshots, received pictures (memes), and pictures of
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
