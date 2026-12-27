"""Faces you do not want to name are ignored, a face joins someone already named without typing the
name again, and these answers survive the photo being written. Invented fingerprints and names."""
from pathlib import Path
import numpy as np
import pytest
from PySide6.QtCore import Qt
from helpers.media import make_photo
from shottag import faces as F, people, proposals as P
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


# --- the page

@pytest.fixture
def page(qapp_instance, faces):
    from shottag import i18n
    from shottag.ui import MainWindow
    idx, items, ids = faces
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w._face_index, w.items = idx, items
    w.update_people()
    w.resize(1280, 800)
    w.show()
    w.go(3)
    pg = w.pages[2]
    pg.ids = ids
    yield pg
    w.close()
    w.close_databases()
    i18n.set_language("en")


def choose(lst, ids):
    lst.clearSelection()
    for i in range(lst.count()):
        v = lst.item(i).data(Qt.UserRole)
        if set(v if isinstance(v, list) else [v]) & set(ids):
            lst.setCurrentItem(lst.item(i)) if not lst.selectedItems() else None
            lst.item(i).setSelected(True)


def listed(lst):
    out = set()
    for i in range(lst.count()):
        v = lst.item(i).data(Qt.UserRole)
        out |= set(v if isinstance(v, list) else [v])
    return out


def known(page):
    page.known_button.click()
    assert page.win.stack.currentIndex() == page.win.KNOWN
    return page.win.known_page


def test_known_faces_have_a_page_of_their_own(page):
    """Reached from the People page and from Settings; the way back is on it."""
    w = page.win
    assert "1" in page.known_button.text()                       # one person named
    k = known(page)
    assert k.isVisible() and k.person.currentText() == "Odile" and "Odile" in k.not_this.text()
    k.back_button.click()
    assert page.isVisible()
    w.go(w.SETTINGS)
    w.settings_page.known_button.click()
    assert k.isVisible()


def test_known_faces_says_so_when_nobody_is_named(page):
    page.win.face_index().name([page.ids["odile"]], None)
    k = known(page)
    assert k.empty.isVisible() and not k.faces.isVisible() and not k.not_this.isVisible()


def test_enter_gives_the_name_and_accepts_nothing(page):
    from PySide6.QtTest import QTest
    page.win.activateWindow()
    choose(page.faces, page.ids["jan"])
    page.name_edit.setFocus()
    QTest.keyClicks(page.name_edit, "Jan")
    QTest.keyClick(page.name_edit, Qt.Key_Return)
    assert "Jan" in page.win.face_index().names()
    assert not any(p.status == "accepted" for p in page.win.proposals)


def test_ignore_several_then_see_them_and_bring_one_back(page):
    ids = page.ids
    choose(page.faces, ids["passer"] + ids["jan"])
    page.ignore_button.click()
    assert not listed(page.faces) & set(ids["passer"] + ids["jan"])
    assert "2" in page.ignored_button.text()
    page.ignored_button.click()
    assert listed(page.faces) == set(ids["passer"] + ids["jan"])
    choose(page.faces, ids["jan"])
    page.ignore_button.click()                                   # now "Stop ignoring"
    assert listed(page.faces) == set(ids["passer"])
    page.ignored_button.click()
    assert set(ids["jan"]) <= listed(page.faces)


def test_link_to_someone_already_named_without_typing(page):
    ids = page.ids
    choose(page.faces, ids["jan"])
    menu = page.people_menu()
    assert [a.text() for a in menu.actions()] == ["Odile"]
    menu.actions()[0].trigger()
    assert set(ids["jan"]) <= {f["id"] for f in page.win.face_index().faces_of("Odile") if f["named"]}
    assert not listed(page.faces) & set(ids["jan"])


def test_the_name_box_knows_the_names_and_their_spelling(page):
    c = page.name_edit.completer()
    c.setCompletionPrefix("dil")
    assert c.completionCount() == 1 and c.currentCompletion() == "Odile"
    choose(page.faces, page.ids["jan"])
    page.name_edit.setText(" odile ")
    page.name_button.click()
    assert page.win.face_index().names() == ["Odile"]


def test_a_proposed_face_moves_to_someone_else_or_is_ignored(page):
    ids, idx = page.ids, page.win.face_index()
    idx.name(ids["jan"], "Jan")
    k = known(page)
    k.person.setCurrentText("Odile")
    assert not k.link_button.isEnabled()                         # until a face is chosen
    choose(k.faces, [ids["again"]])
    assert k.link_button.isEnabled()
    menu = k.people_menu("Odile")
    assert [a.text() for a in menu.actions()] == ["Jan"]
    menu.actions()[0].trigger()
    assert ids["again"] in {f["id"] for f in idx.faces_of("Jan") if f["named"]}
    assert k.person.currentText() == "Odile" and ids["again"] not in listed(k.faces)
    k.person.setCurrentText("Jan")
    choose(k.faces, [ids["again"]])
    k.ignore_button.click()
    assert ids["again"] in idx.ignored() and ids["again"] not in listed(k.faces)


def test_right_click_offers_the_same(page):
    texts = lambda pg: [a.text() for a in pg.face_menu().actions() if a.text()]
    choose(page.faces, page.ids["jan"])
    assert texts(page) == ["Link to someone", "Ignore"]
    k = known(page)
    choose(k.faces, [page.ids["again"]])
    assert texts(k) == ["Not Odile (X)", "Link to someone", "Ignore"]


# --- the photos of the People page: thumbnails, their size and their order

@pytest.fixture
def scored(page):
    """Three faces proposed as Odile, 61, 93 and 75 %."""
    ps = [P.Proposal(str(i.path), P.REGIONS, dict(name="Odile", x=.5, y=.5, w=.2, h=.2), None, "face",
                     dict(name="Odile", score=n), group="g", person="Odile")
          for i, n in zip(page.win.items, (61, 93, 75))]
    page.win.set_proposals(ps)
    return page


def shown(page):
    return [p.why_args["score"] for p in page.model.rows]


def by(page, key):
    page.order.setCurrentIndex(page.order.findData(key))
    return shown(page)


def test_photos_sort_by_how_sure_the_face_is(scored):
    assert shown(scored) == [61, 93, 75]
    assert by(scored, "best") == [93, 75, 61]
    assert by(scored, "weakest") == [61, 75, 93]
    scored.reload()
    assert shown(scored) == [61, 75, 93]                         # kept when the page is drawn again
    assert by(scored, "folder") == [61, 93, 75]


def test_known_faces_sort_too(page):
    k = known(page)
    texts = lambda: [k.faces.item(i).text() for i in range(k.faces.count())]
    assert texts()[0] == "named" and texts()[1].endswith("%")
    k.order.setCurrentIndex(k.order.findData("weakest"))
    assert texts()[0].endswith("%") and texts()[1] == "named"


def test_thumbnails_replace_the_list_at_three_sizes(scored):
    from PySide6.QtTest import QTest
    assert scored.table.isVisible() and not scored.thumbs.isVisible() and not scored.size.isVisible()
    scored.view.buttons["thumbs"].click()
    assert scored.thumbs.isVisible() and scored.size.isVisible() and not scored.table.isVisible()
    assert scored.size.texts() == ["100 %", "200 %", "400 %"]
    widths = []
    for n, b in scored.size.buttons.items():
        b.click()
        QTest.qWait(50)
        widths.append(scored.thumbs.visualRect(scored.model.index(0, 0)).width())
        photo = scored.thumbs.photo(scored.model.rows[0])
        assert photo is None or max(photo.width(), photo.height()) <= scored.thumbs.SIDE * n // 100
    assert widths[0] < widths[1] < widths[2] and widths[2] > 3 * widths[0]
    from shottag import settings
    kept = settings.load()                                       # the next start opens the same way
    assert (kept["faces_view"], kept["faces_zoom"]) == ("thumbs", 400)


def test_ctrl_and_the_wheel_change_the_size(scored):
    scored.view.buttons["thumbs"].click()
    turn(scored.thumbs.viewport(), 120, Qt.ControlModifier)
    assert scored.size.value() == 200
    turn(scored.thumbs.viewport(), -120, Qt.ControlModifier)
    turn(scored.thumbs.viewport(), -120, Qt.ControlModifier)
    assert scored.size.value() == 100


def test_thumbnails_are_accepted_and_rejected_like_the_list(scored):
    scored.view.buttons["thumbs"].click()
    by(scored, "weakest")
    sel = scored.thumbs.selectionModel()
    sel.clearSelection()
    for r in (0, 1):
        sel.select(scored.model.index(r, 0), sel.SelectionFlag.Select)
    scored.buttons["reject"].click()
    assert {p.why_args["score"]: p.status for p in scored.win.proposals} == {61: "rejected", 75: "rejected", 93: "pending"}


def test_hiding_the_faces_gives_the_photos_more_room(scored):
    scored.view.buttons["thumbs"].click()
    before = scored.thumbs.height()
    scored.fold_button.click()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    assert not scored.faces.isVisible() and scored.thumbs.height() > before + 100
    scored.fold_button.click()
    assert scored.faces.isVisible()


# --- looking into a photo

def turn(widget, steps, keys=Qt.NoModifier, at=None):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    at = at or QPointF(widget.rect().center())
    QApplication.sendEvent(widget, QWheelEvent(at, widget.mapToGlobal(at), QPoint(), QPoint(0, steps), Qt.NoButton, keys,
                                               Qt.NoScrollPhase, False))


def test_the_wheel_zooms_where_the_mouse_is(scored):
    from PySide6.QtCore import QPointF
    from PySide6.QtTest import QTest
    scored.table.selectRow(0)
    v = scored.preview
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
    scored.table.selectRow(1)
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
