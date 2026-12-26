"""Descriptive keywords, text inside pictures, and search, all on this computer.

- Keyword precision is measured on a labelled set of COCO 2017 validation pictures
  (tests/data/coco_tags.json, fetched to vendor/coco by setup and checked by hash): thresholds
  were set on the calibration half (even ids); this test measures the other half.
  Stated threshold: precision >= 0.85 and recall >= 0.60 over the measured keywords.
- Text recall is measured on pictures made here with number plates and signs.
  Stated threshold: word recall >= 0.85.
- Keywords are written in the interface language next to the ones already there, never
  removing any; text stays in the local index only (see ocr.py for why)."""
import json
import random
from pathlib import Path
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from helpers.media import make_photo, sha256, exiftool_json
from helpers.gpu import NEED_GPU
from shottag import config, i18n, index, journal, ocr, proposals as P, scan, tagger, writer
from shottag.exif import ExifTool

ROOT = Path(__file__).resolve().parents[1]
COCO = json.loads((ROOT / "tests" / "data" / "coco_tags.json").read_text(encoding="utf-8"))["images"]


@pytest.fixture(scope="module")
def model():
    t = tagger.Tagger()
    assert t.gpu or not NEED_GPU, "SigLIP must run on the graphics card"
    return t


@pytest.fixture(scope="module")
def coco_vectors(model):
    files = [ROOT / "vendor" / "coco" / r["file"] for r in COCO]
    assert all(f.is_file() for f in files), "run tools/fetch_vendor.py to fetch the labelled COCO pictures"
    return model.image_vectors(files)


def test_keyword_precision_on_the_held_out_half(model, coco_vectors):
    held_out = [i for i, r in enumerate(COCO) if r["id"] % 2 == 1]
    found = model.keywords([coco_vectors[i] for i in held_out])
    tp = fp = fn = 0
    for i, kws in zip(held_out, found):
        truth = set(COCO[i]["labels"]) & tagger.MEASURED
        got = set(kws) & tagger.MEASURED
        tp += len(got & truth)
        fp += len(got - truth)
        fn += len(truth - got)
    precision, recall = tp / (tp + fp), tp / (tp + fn)
    print(f"keywords on the held-out half: precision {precision:.2f}, recall {recall:.2f} ({tp} right, {fp} wrong, {fn} missed)")
    assert precision >= 0.85 and recall >= 0.60


def test_search_in_plain_words(model, coco_vectors):
    hits = model.search("a cat", coco_vectors)
    top = [COCO[i] for i, _p in hits[:5]]
    assert len(top) == 5 and sum("Cat" in r["labels"] for r in top) >= 4


# --- text inside pictures

PLATES = ["1-ABC-234", "2-XYZ-987", "AB-123-CD", "GX-404-ZB", "1-KLM-552", "HB 4527", "M-ST 2041", "7-PQR-310"]
SIGNS = ["Rue de la Gare", "Boulangerie", "Gare du Nord", "Sortie", "Place du Marché", "Parking", "Hotel Central",
         "Kerkstraat", "Avenue Louise", "Pharmacie"]
FONTS = ["arialbd.ttf", "arial.ttf", "verdana.ttf", "times.ttf", "tahoma.ttf", "calibri.ttf"]


def text_picture(path, words, seed):
    rnd = random.Random(seed)
    img = Image.new("RGB", (1400, 900), tuple(rnd.randint(40, 200) for _ in range(3)))
    d = ImageDraw.Draw(img)
    for _ in range(30):
        x, y, r = rnd.randint(0, 1400), rnd.randint(0, 900), rnd.randint(20, 120)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    font = ImageFont.truetype("C:/Windows/Fonts/" + FONTS[seed % len(FONTS)], rnd.randint(60, 110))
    x0, y0, x1, y1 = d.textbbox((0, 0), words, font=font)
    w, h = x1 - x0, y1 - y0
    px, py = rnd.randint(40, 1400 - w - 60), rnd.randint(40, 900 - h - 60)
    light = rnd.random() < 0.5
    d.rectangle([px - 25, py - 20, px + w + 25, py + h + 30], fill=(250, 250, 245) if light else (20, 60, 140),
                outline=(0, 0, 0), width=5)
    d.text((px - x0, py - y0), words, fill=(15, 15, 15) if light else (255, 255, 255), font=font)
    img = img.rotate(rnd.uniform(-4, 4), resample=Image.BICUBIC, fillcolor=(90, 90, 90))
    img.save(path, quality=88)
    return path


def test_text_recall_on_plates_and_signs(tmp_path):
    truth = {}
    for k, words in enumerate(PLATES + SIGNS):
        truth[text_picture(tmp_path / f"t{k}.jpg", words, k)] = words
    hit = total = 0
    for p, words in truth.items():
        read = ocr.normalise(ocr.read_text(p))
        for w in ocr.normalise(words).split():
            total += 1
            hit += w in read.split() or w in read.replace(" ", "")
    recall = hit / total
    print(f"text in pictures: word recall {recall:.2f} ({hit} of {total})")
    assert recall >= 0.85


def test_search_finds_text_people_place_and_what_is_seen(tmp_path, model):
    plate = text_picture(tmp_path / "car.jpg", "1-ABC-234", 3)
    sign = text_picture(tmp_path / "sign.jpg", "Boulangerie", 4)
    cat = ROOT / "vendor" / "coco" / next(r["file"] for r in COCO if r["labels"] == ["Animals", "Cat"])
    with ExifTool() as et:
        items = scan.read_items([plate, sign, cat], tmp_path, et)
    idx = index.Index()
    idx.update(items, model, progress=None)
    assert [Path(p).name for p in idx.search("1-ABC-234", model)][:1] == ["car.jpg"]
    assert [Path(p).name for p in idx.search("abc 234", model)][:1] == ["car.jpg"]        # as typed, any case
    assert [Path(p).name for p in idx.search("boulangerie", model)][:1] == ["sign.jpg"]
    assert Path(idx.search("cat", model)[0]).name == cat.name                              # what is seen
    idx.close()
    again = index.Index()                                                                  # kept in the data folder
    assert [Path(p).name for p in again.search("1-ABC-234", model)][:1] == ["car.jpg"]
    again.close()


def test_keywords_are_written_in_the_interface_language_next_to_yours(tmp_path):
    f = make_photo(tmp_path / "IMG_1.jpg")
    from helpers.media import run, EXIFTOOL
    assert run([EXIFTOOL, "-overwrite_original", "-codedcharacterset=utf8", "-IPTC:Keywords=Mes vacances",
                "-XMP-dc:Subject=Mes vacances", str(f)]).returncode == 0
    before = sha256(f)
    i18n.set_language("fr")
    try:
        with ExifTool() as et:
            items = scan.read_items([f], tmp_path, et)
            plans = writer.plan([P.Proposal(str(f), P.TAGS, ["Cat", "Beach", "Travel"], status="accepted")],
                                {str(i.path): i for i in items}, "infile")
            j = journal.Journal()
            batch = writer.apply(plans, j, et, root=tmp_path)
    finally:
        i18n.set_language("en")
    assert plans[0].message == "Written in the file.", plans[0].message
    m = exiftool_json(f, "IPTC:Keywords", "XMP-dc:Subject", extra=("-G1",))
    assert m["XMP-dc:Subject"] == ["Mes vacances", "Chat", "Plage", "Voyages"]
    assert m["IPTC:Keywords"] == ["Mes vacances", "Chat", "Plage", "Voyages"]
    assert all(r == "Restored." for _p, r in writer.undo(batch, j))
    assert sha256(f) == before


def test_keywords_step_and_search_box_in_the_interface(qapp_instance, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shottag.ui import MainWindow
    import shutil
    sign = text_picture(tmp_path / "sign.jpg", "Boulangerie", 4)
    cat_row = next(r for r in COCO if r["labels"] == ["Animals", "Cat"])
    cat = tmp_path / "cat.jpg"
    shutil.copy(ROOT / "vendor" / "coco" / cat_row["file"], cat)
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.load_folder(tmp_path, show_progress=False)
    w.go(1)                                  # Next: the dates (reading stays on step 1)
    w.go(w.PHOTOS)
    w.settings["score_ai"] = "local"
    n = w.analyse_photos()
    tags = {Path(p.path).name: p.new for p in w.proposals if p.field == P.WORDS}
    assert n >= 1 and "Cat" in tags.get("cat.jpg", [])
    w.search_box.setFocus()
    QTest.keyClicks(w.search_box, "boulangerie")
    QTest.keyClick(w.search_box, Qt.Key_Return)
    assert w.stack.currentIndex() == w.SEARCH
    first = w.search_page.results.item(0).data(Qt.UserRole)
    assert Path(first).name == "sign.jpg"
    w.close()
    i18n.set_language("en")


def test_keywords_this_build_already_proposed_are_not_proposed_again(qapp_instance, tmp_path):
    """ShotTag's mark says "seen-N": the file went through this build's keywords, so none are proposed.
    A file marked by an older kind of the analysis gets proposals again."""
    from shottag.exif import ExifTool
    from shottag.ui import MainWindow
    import shutil
    cat_row = next(r for r in COCO if r["labels"] == ["Animals", "Cat"])
    done, old = tmp_path / "done.jpg", tmp_path / "old.jpg"
    for f, mark in ((done, f"seen-{config.MARKS['seen']}"), (old, f"seen-{config.MARKS['seen'] - 1}")):
        shutil.copy(ROOT / "vendor" / "coco" / cat_row["file"], f)
        with ExifTool() as et:
            et.write(f, [f"-XMP-shottag:Done={mark}"])
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.load_folder(tmp_path, show_progress=False)
    w.go(1)                                  # Next: the dates (reading stays on step 1)
    w.settings["score_ai"] = "local"
    w.analyse_photos()
    tags = {Path(p.path).name: p.new for p in w.proposals if p.field == P.WORDS}
    assert "done.jpg" not in tags
    assert "Cat" in tags.get("old.jpg", [])
    w.close()


def test_the_search_reads_your_pictures_from_its_own_page(qapp_instance, tmp_path):
    """With Claude or Gemini doing the keywords, the text inside pictures still has to be read here."""
    from shottag.ui import MainWindow
    sign = text_picture(tmp_path / "sign.jpg", "Boulangerie", 4)
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.load_folder(tmp_path, show_progress=False)
    assert w.run_search("boulangerie") == [] and w.search_page.read_button.isEnabled()
    assert w.read_for_search(show_progress=False) == 1
    assert w.run_search("boulangerie")[0] == str(sign)
    w.close()
    i18n.set_language("en")
