"""Reviewing a person's faces: a face you say is not them is never proposed as them again, a
face named wrongly loses that name, and this is kept in the data folder between runs. Invented
fingerprints (no face model needed) and invented names."""
from pathlib import Path
import numpy as np
from helpers.media import make_photo
from shottag import people, proposals as P
from shottag.scan import Item

rng = np.random.default_rng(4)


def unit(v):
    return (v / np.linalg.norm(v)).astype("float32")


ODILE = unit(rng.normal(size=512))
OTHER = unit(rng.normal(size=512))


def near(v, k=0.25):
    return unit(v + k * unit(rng.normal(size=512)))


def add(idx, path, vec, name=None):
    return idx.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) "
                          "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (str(path), "1:1", .5, .5, .2, .2, .99, vec.tobytes(), name, 64, 48)).lastrowid


def library(tmp_path):
    files = [make_photo(tmp_path / f"p{i}.jpg", seed=i) for i in range(6)]
    idx = people.FaceIndex()
    named = add(idx, files[0], near(ODILE), "Odile")
    true_matches = [add(idx, f, near(ODILE)) for f in files[1:4]]
    # a look-alike: close enough to be proposed as Odile, but someone else
    lookalike_vec = unit(ODILE + 0.9 * OTHER)
    lookalike = add(idx, files[4], lookalike_vec)
    wrongly_named = add(idx, files[5], near(OTHER), "Odile")      # named Odile by mistake
    items = [Item(f, (), "photo", width=64, height=48) for f in files]
    return idx, items, named, true_matches, lookalike, wrongly_named


def proposed_ids(idx, items, name):
    meta, _ = idx.all()
    by_path = {m["path"]: m["id"] for m in meta if not m["name"]}
    return {by_path[p.path] for p in people.propose(idx, items) if p.person == name and p.path in by_path}


def test_a_face_that_is_not_them_stops_being_proposed(tmp_path):
    idx, items, named, true_matches, lookalike, wrongly_named = library(tmp_path)
    idx.name([wrongly_named], None)               # first, take the wrong name away the old way...
    idx.name([wrongly_named], "Odile")            # ...and put it back: the review must fix it
    before = proposed_ids(idx, items, "Odile")
    assert lookalike in before and set(true_matches) <= before
    review = {f["id"]: f for f in idx.faces_of("Odile")}
    assert set(review) == {named, wrongly_named, lookalike, *true_matches}
    assert review[named]["named"] and not review[lookalike]["named"]
    idx.not_this_person([lookalike, wrongly_named], "Odile")
    assert proposed_ids(idx, items, "Odile") == set(true_matches)        # the look-alike is gone
    meta, _ = idx.all()
    assert {m["id"]: m["name"] for m in meta}[wrongly_named] is None     # the wrong name is taken away
    assert wrongly_named not in proposed_ids(idx, items, "Odile")        # ...and not proposed back
    assert {f["id"] for f in idx.faces_of("Odile")} == {named, *true_matches}
    idx.close()
    # kept between runs, in the data folder
    again = people.FaceIndex()
    assert proposed_ids(again, items, "Odile") == set(true_matches)
    again.close()


def test_naming_a_face_again_on_purpose_wins(tmp_path):
    idx, items, named, true_matches, lookalike, wrongly_named = library(tmp_path)
    idx.not_this_person([lookalike], "Odile")
    idx.name([lookalike], "Odile")                 # you name it yourself: that is your answer now
    assert lookalike in {f["id"] for f in idx.faces_of("Odile")}
    idx.close()


def test_review_a_person_in_the_interface(qapp_instance, tmp_path):
    from PySide6.QtCore import Qt
    from shottag.ui import MainWindow
    from shottag import i18n
    idx, items, named, true_matches, lookalike, wrongly_named = library(tmp_path)
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w._face_index = idx
    w.items = items
    w.update_people()
    page = w.pages[2]
    assert any(p.person == "Odile" and p.path == str(items[4].path) for p in w.proposals)
    page.refresh_names()
    page.review_person.setCurrentText("Odile")
    shown = [page.review.item(i).data(Qt.UserRole) for i in range(page.review.count())]
    assert set(shown) == {named, wrongly_named, lookalike, *true_matches}
    for i in range(page.review.count()):
        page.review.item(i).setSelected(page.review.item(i).data(Qt.UserRole) in (lookalike, wrongly_named))
    page.not_this.click()
    assert not any(p.person == "Odile" and p.path == str(items[4].path) for p in w.proposals)
    assert {page.review.item(i).data(Qt.UserRole) for i in range(page.review.count())} == {named, *true_matches}
    w.close()
    i18n.set_language("en")


def test_the_proposed_face_has_a_red_box_in_the_preview(qapp_instance, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    from helpers.media import make_photo
    from shottag import proposals as P, scan
    from shottag.ui import MainWindow
    f = make_photo(tmp_path / "group.jpg", 400, 300, color=(200, 200, 200))
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.items = [scan.Item(f, (), "photo", width=400, height=300)]
    region = dict(name="Odile", x=0.75, y=0.25, w=0.1, h=0.1)              # a small face, top right
    w.set_proposals([P.Proposal(str(f), P.REGIONS, region, None, "face", dict(name="Odile", score=40),
                                group=str(tmp_path), person="Odile")])
    w.go(3)
    page = w.pages[2]
    page.table.selectRow(0)
    img = page.preview.pixmap().toImage()
    red = lambda x, y: QColor(img.pixel(x, y)).red() > 180 and QColor(img.pixel(x, y)).green() < 90
    W, H = img.width(), img.height()
    left = int(0.75 * W - 0.1 * W * 1.25 / 2)
    assert any(red(x, int(0.25 * H)) for x in range(left - 3, left + 4))        # the box's left side
    assert not red(int(0.25 * W), int(0.75 * H))                                 # nothing elsewhere
    w.close()
