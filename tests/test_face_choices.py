"""Faces you do not want to name are ignored, a face joins someone already named without typing the
name again, and these answers survive the photo being written. Invented fingerprints and names."""
import numpy as np
import pytest
from PySide6.QtCore import Qt
from helpers.media import make_photo
from shottag import faces as F, people
from shottag.scan import Item
from test_face_review import add, near, unit

rng = np.random.default_rng(11)
ODILE, PASSER, JAN = (unit(rng.normal(size=512)) for _ in range(3))


@pytest.fixture
def faces(tmp_path):
    """Odile named on one photo; on the others two more of her... a passer-by twice, Jan twice."""
    files = [make_photo(tmp_path / f"p{i}.jpg", seed=i) for i in range(6)]
    idx = people.FaceIndex()
    ids = dict(odile=add(idx, files[0], near(ODILE), "Odile"), again=add(idx, files[1], near(ODILE)),
               passer=[add(idx, f, near(PASSER)) for f in files[2:4]], jan=[add(idx, f, near(JAN)) for f in files[4:6]])
    return idx, [Item(f, (), "photo", width=64, height=48) for f in files], ids


def groups(idx, **k):
    return [{m["id"] for m in g} for g in idx.unknown_groups(**k)]


def test_an_ignored_face_leaves_the_list_and_can_come_back(faces):
    idx, items, ids = faces
    assert set(ids["passer"]) in groups(idx)
    idx.ignore(ids["passer"])
    assert set(ids["passer"]) not in groups(idx) and set(ids["jan"]) in groups(idx)
    assert groups(idx, ignored=True) == [set(ids["passer"])]
    idx.close()
    idx = people.FaceIndex()                                    # kept between runs
    assert groups(idx, ignored=True) == [set(ids["passer"])]
    idx.stop_ignoring(ids["passer"])
    assert set(ids["passer"]) in groups(idx) and not groups(idx, ignored=True)
    idx.close()


def test_new_photos_of_an_ignored_face_are_ignored_too(faces, tmp_path):
    idx, items, ids = faces
    idx.ignore(ids["passer"][:1])
    assert groups(idx, ignored=True) == [set(ids["passer"])]
    idx.stop_ignoring(ids["passer"][1:])                         # through the one that only looks alike
    assert not groups(idx, ignored=True)
    idx.close()


def test_an_ignored_face_is_proposed_as_nobody(faces):
    idx, items, ids = faces
    assert any(p.path == str(items[1].path) for p in people.propose(idx, items))
    idx.ignore([ids["again"]])
    assert not any(p.path == str(items[1].path) for p in people.propose(idx, items))
    assert ids["again"] not in {f["id"] for f in idx.faces_of("Odile")}
    idx.name([ids["again"]], "Odile")                            # naming it wins
    assert not groups(idx, ignored=True) and ids["again"] in {f["id"] for f in idx.faces_of("Odile")}
    idx.close()


def test_a_face_already_proposed_as_someone_is_not_asked_again(faces):
    """It is among that person's faces. Said not to be them, it comes back to the faces to name."""
    idx, items, ids = faces
    assert {ids["again"]} not in groups(idx) and ids["again"] in {f["id"] for f in idx.faces_of("Odile")}
    idx.not_this_person([ids["again"]], "Odile")
    assert {ids["again"]} in groups(idx)
    idx.close()


def test_a_face_you_named_is_proposed_for_its_own_photo_too(faces):
    idx, items, ids = faces
    idx.name(ids["jan"], "Jan")
    mine = [p for p in people.propose(idx, items) if p.person == "Jan"]
    assert {p.path for p in mine} == {str(i.path) for i in items[4:6]}
    assert all(p.status == "pending" and p.new["name"] == "Jan" and p.why == "face_named" for p in mine)
    items[4].regions = [dict(name="Jan", x=.5, y=.5, w=.2, h=.2)]       # already in the file: nothing to add
    assert [p.path for p in people.propose(idx, items) if p.person == "Jan"] == [str(items[5].path)]
    idx.close()


class Model:
    """Finds the same invented faces again, as after a photo was written."""
    def __init__(self, vecs):
        self.vecs = vecs

    def faces_in(self, img):
        w, h = img.size
        box = np.array([.4 * w, .4 * h, .6 * w, .6 * h])
        return [(box, .99, None) for _ in self.vecs], np.stack(self.vecs)


def test_answers_survive_the_photo_being_written(faces):
    idx, items, ids = faces
    a, b, c = near(ODILE), near(PASSER), near(JAN)
    f = items[0].path
    idx.db.execute("DELETE FROM faces WHERE path=?", (str(f),))
    ia, ib, ic = add(idx, f, a, "Odile"), add(idx, f, b), add(idx, f, c)
    idx.ignore([ib])
    idx.not_this_person([ic], "Odile")
    assert idx.index(items[:1], Model([c, a, b])) == 3            # the file changed: read again, in another order
    meta, _ = idx.all()
    here = [m for m in meta if m["path"] == str(f)]
    assert [m["name"] for m in here] == [None, "Odile", None]
    assert idx.ignored() == {here[2]["id"]} and idx.rejected() == {here[0]["id"]: {"Odile"}}
    idx.close()


def test_a_photo_that_cannot_be_opened_now_keeps_its_faces(faces, monkeypatch):
    idx, items, ids = faces

    def locked(*a):
        raise OSError("in use")
    monkeypatch.setattr(F, "load_image", locked)
    idx.index(items[:1], Model([ODILE]))
    assert idx.names() == ["Odile"] and idx.needs(items[0].path)
    idx.close()


# --- looking into a photo

def turn(widget, steps, keys=Qt.NoModifier, at=None):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    at = at or QPointF(widget.rect().center())
    QApplication.sendEvent(widget, QWheelEvent(at, widget.mapToGlobal(at), QPoint(), QPoint(0, steps), Qt.NoButton, keys,
                                               Qt.NoScrollPhase, False))


def test_the_wheel_zooms_where_the_mouse_is(qapp_instance):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPixmap
    from PySide6.QtTest import QTest
    from shottag.widgets import ZoomPicture
    v = ZoomPicture(200)
    v.resize(400, 200)
    v.show()
    v.show_picture(QPixmap(300, 200))
    whole, at = v.place(), QPointF(v.width() / 2 + 40, v.height() / 2 + 20)
    under = lambda r: ((at.x() - r.x()) / r.width(), (at.y() - r.y()) / r.height())
    for _ in range(8):
        turn(v, 120, at=at)
    big = v.place()
    assert big.width() > 4 * whole.width()
    assert under(big) == pytest.approx(under(whole), abs=.02)    # the same point of the photo is under the mouse
    QTest.mouseDClick(v, Qt.LeftButton, pos=at.toPoint())
    assert v.zoom == 1 and v.place() == whole
    for _ in range(8):
        turn(v, 120)
    v.show_picture(QPixmap(300, 200))
    assert v.zoom == 1                                           # another photo starts whole
    turn(v, -120)
    assert v.zoom == 1                                           # never smaller than whole


def test_the_sharp_photo_is_loaded_at_the_first_zoom_only(qapp_instance):
    from PySide6.QtGui import QPixmap
    from shottag.widgets import ZoomPicture
    v, asked = ZoomPicture(200), []
    v.resize(300, 200)
    v.show_picture(QPixmap(60, 40), "", lambda: asked.append(1) or QPixmap(600, 400))
    assert not asked
    v.zoom_at(150, 100, 2)
    v.zoom_at(150, 100, 3)
    assert asked == [1] and v.pixmap.width() == 600
