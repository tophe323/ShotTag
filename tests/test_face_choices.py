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
    pg = w.pages[2]
    pg.refresh_unknown()
    pg.refresh_names()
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


def test_ignore_several_then_see_them_and_bring_one_back(page):
    ids = page.ids
    choose(page.unknown, ids["passer"] + ids["jan"])
    page.ignore_button.click()
    assert not listed(page.unknown) & set(ids["passer"] + ids["jan"])
    assert "2" in page.ignored_button.text()
    page.ignored_button.click()
    assert listed(page.unknown) == set(ids["passer"] + ids["jan"])
    choose(page.unknown, ids["jan"])
    page.ignore_button.click()                                   # now "Stop ignoring"
    assert listed(page.unknown) == set(ids["passer"])
    page.ignored_button.click()
    assert set(ids["jan"]) <= listed(page.unknown)


def test_link_to_someone_already_named_without_typing(page):
    ids = page.ids
    choose(page.unknown, ids["jan"])
    menu = page.people_menu(page.link)
    assert [a.text() for a in menu.actions()] == ["Odile"]
    menu.actions()[0].trigger()
    assert set(ids["jan"]) <= {f["id"] for f in page.win.face_index().faces_of("Odile") if f["named"]}
    assert not listed(page.unknown) & set(ids["jan"])


def test_the_name_box_knows_the_names_and_their_spelling(page):
    c = page.name_edit.completer()
    c.setCompletionPrefix("dil")
    assert c.completionCount() == 1 and c.currentCompletion() == "Odile"
    choose(page.unknown, page.ids["jan"])
    page.name_edit.setText(" odile ")
    page.name_button.click()
    assert page.win.face_index().names() == ["Odile"]


def test_a_proposed_face_moves_to_someone_else_or_is_ignored(page):
    ids, idx = page.ids, page.win.face_index()
    idx.name(ids["jan"], "Jan")
    page.refresh_names()
    page.review_person.setCurrentText("Odile")
    choose(page.review, [ids["again"]])
    menu = page.people_menu(page.give_to, leave_out="Odile")
    assert [a.text() for a in menu.actions()] == ["Jan"]
    menu.actions()[0].trigger()
    assert ids["again"] in {f["id"] for f in idx.faces_of("Jan") if f["named"]}
    assert ids["again"] not in listed(page.review)
    page.review_person.setCurrentText("Jan")
    choose(page.review, [ids["again"]])
    page.review_ignore.click()
    assert ids["again"] in idx.ignored() and ids["again"] not in listed(page.review)


def test_right_click_offers_the_same(page):
    choose(page.unknown, page.ids["jan"])
    assert [a.text() for a in page.face_menu(page.unknown).actions() if a.text()] == ["Link to someone", "Ignore"]
    page.review_person.setCurrentText("Odile")
    choose(page.review, [page.ids["again"]])
    assert [a.text() for a in page.face_menu(page.review).actions() if a.text()] == \
        ["Not this person (X)", "Link to someone", "Ignore"]
