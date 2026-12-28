"""0.7, the keyboard: every key of every page is in one table, each does what the table says, and none but Delete, on
Photos and Search, can put a file in the Recycle Bin. Every page of the window is tried. Invented photos, no network."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QMessageBox
from helpers.media import tree_hashes
from shottag import people, peopleui, photosui, proposals as P, review, searchui, shortcuts, ui
from test_face_choices import JAN, ODILE
from test_face_review import add, near
from test_scores import no_network      # noqa: F401
from test_virtual_folders import start, win    # noqa: F401  (win needs start)

LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]
KEYS = LETTERS + [f"Shift+{c}" for c in LETTERS] + [f"Ctrl+{c}" for c in LETTERS] + [str(n) for n in range(10)] + [f"F{n}" for n in range(1, 13)] + [
    "Backspace", "Shift+Backspace", "Ctrl+Backspace", "Shift+Delete", "Ctrl+Delete", "Alt+Delete", "Return", "Space", "Tab", "Escape", "Up", "Down",
    "Left", "Right", "Home", "End", "PgUp", "PgDown", "+", "-"]
OPENS = {"large", "move_menu", "choose_folder", "write_accepted"}      # these wait for you: whether they run is enough
TABLES = {"photos": shortcuts.PHOTOS, "review": shortcuts.REVIEW, "names": shortcuts.NAMES, "known": shortcuts.KNOWN, "search": shortcuts.SEARCH,
          "window": shortcuts.WINDOW}


def norm(key):
    return QKeySequence(key).toString()


CLASSES = (photosui.PhotosPage, review.DetailsPage, peopleui.ConfirmPage, peopleui.NamePage, peopleui.KnownPage, searchui.SearchPage, ui.MainWindow)


@pytest.fixture
def made(win, monkeypatch):     # noqa: F811
    """The camera dump, with someone to name, a match to confirm and a known person, so that no page is empty. The keys
    are tied to the methods when a page is made: what is watched instead of run is said before."""
    ran = []

    def new(watch=OPENS):
        for cls in CLASSES:
            for name in watch | OPENS | {"ask_date", "ask_who"}:
                if hasattr(cls, name):
                    monkeypatch.setattr(cls, name, lambda self, *a, _n=name, **k: ran.append(_n))
        w = win()
        idx = w.face_index()
        for n, who, name in (("lake0", ODILE, "Odile"), ("lake1", ODILE, None), ("fair0", JAN, None), ("fair1", JAN, None)):
            add(idx, w.cam / f"{n}.jpg", near(who, .1 if name is None else 0), name)
        idx.db.executemany("INSERT OR REPLACE INTO done VALUES (?,?,1)", [(str(i.path), people.stamp(i.path)) for i in w.items])
        w.set_proposals([p for n in ("cat", "road") for p in (      # a date and a place to check
            P.Proposal(w.p(n), P.DATE, "2024:05:13 10:00:00", "2024:05:12 10:00:00", "typed", group=str(w.cam)),
            P.Proposal(w.p(n), P.GPS, [50.7, 4.6], None, "neighbour", dict(minutes=3, file="lake0.jpg"), group=str(w.cam)))])
        w.faces_changed()
        w.journal().add_move(w.journal().new_batch("move", w.cam), src=str(w.cam / "gone.jpg"), dst=str(w.cam / "there.jpg"), status="moved")
        w.run_search("lake")
        w.ran = ran
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)       # yes to everything
        monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.Close)
        monkeypatch.setattr(QMenu, "exec", lambda self, *a: None)
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Someone", True))
        monkeypatch.setattr(photosui.PhotosPage, "ask_folder", lambda *a: "")
        monkeypatch.setattr(w, "ask_close", lambda n: "cancel")
        w.activateWindow()
        QTest.qWaitForWindowActive(w)
        return w
    return new


@pytest.fixture
def full(made):
    return made()


def show(w, i):
    """Page i with its list in hand, as after a click on a photo."""
    w.go(i)
    page = w.stack.widget(i)
    target = getattr(page, "grid", None) or page
    if page is w.pages[w.PHOTOS - 1]:
        page.open(None)
        page.select(page.shown()[0])
    target.setFocus()
    QApplication.processEvents()
    return page, target


def binned(w):
    return w.session.bins()


def test_no_key_of_any_page_reaches_the_bin_but_delete_on_photos_and_search(full):
    w, before = full, tree_hashes(full.cam)
    empty = []
    for i in range(w.stack.count()):
        page, target = show(w, i)
        if hasattr(page, "grid") and not page.grid.count():
            empty.append(type(page).__name__)
        for k in KEYS:
            QTest.keySequence(target, QKeySequence(k))
            assert not binned(w), (i, type(page).__name__, k)
            if w._undo:
                while w._undo:
                    w.undo()                    # every key starts from the same folder
                show(w, i)
            elif w.stack.currentIndex() != i or QApplication.focusWidget() is not target:
                show(w, i)
    assert not empty                            # a key pressed on an empty page proves nothing
    assert tree_hashes(w.cam) == before


def test_delete_bins_on_photos_and_search_only_and_only_in_the_app(full):
    w, before, reached = full, tree_hashes(full.cam), set()
    for i in range(w.stack.count()):
        _page, target = show(w, i)
        QTest.keyClick(target, Qt.Key_Delete)
        QApplication.processEvents()
        if binned(w):
            reached.add(i)
            QTest.keySequence(target, QKeySequence("Ctrl+Z"))
        assert not binned(w)
    assert reached == {w.PHOTOS, w.SEARCH}
    assert tree_hashes(w.cam) == before


def test_no_key_does_two_things_on_a_page():
    for name, table in TABLES.items():
        keys = [norm(k) for t in ((table,) if name == "window" else (table, shortcuts.WINDOW)) for ks, *_ in t for k in ks]
        assert len(keys) == len(set(keys)), name


def test_only_delete_is_tied_to_the_bin():
    assert {(name, k) for name, table in TABLES.items() for ks, action, *_ in table for k in ks if "bin" in action} == \
        {("photos", "Delete"), ("search", "Delete")}


def test_a_key_means_the_same_everywhere():
    """A says yes, R says no, F W C mark, Space shows large, Delete never does anything but the bin."""
    means = {"A": {"use", "accept"}, "R": {"refuse", "reject"}, "F": {"favourite"}, "W": {"wallpaper"}, "C": {"cover"}, "Space": {"large"},
             "I": {"ignore"}, "N": {"next_to_check", "next_face"}, "F2": {"rename_album", "rename"}, "M": {"move_menu"},
             "Delete": {"bin", "no_delete"}}
    for name, table in TABLES.items():
        for ks, action, *_ in table:
            for k in ks:
                assert action in means.get(k, {action}), (name, k)


def test_every_shortcut_of_the_window_comes_from_the_table(full):
    """A key added somewhere else would escape the tests above."""
    known = {norm(k) for table in TABLES.values() for ks, *_ in table for k in ks}
    found = {sc.key().toString() for sc in full.findChildren(QShortcut)}
    assert found and found <= known


@pytest.mark.parametrize("name", list(TABLES))
def test_every_key_of_the_table_does_what_it_says(made, name):
    w = made({action for _ks, action, *_ in TABLES[name]})
    page = {"photos": w.PHOTOS, "review": 1, "names": w.NAME, "known": w.KNOWN, "search": w.SEARCH, "window": w.PHOTOS}[name]
    _page, target = show(w, page)
    for ks, action, *_ in TABLES[name]:
        for k in ks:
            w.ran.clear()
            QTest.keySequence(target, QKeySequence(k))
            assert w.ran == [action], (name, k)


def test_letters_typed_in_a_box_do_nothing_else(full):
    w = full
    for i, box in ((w.SEARCH, w.search_page.box), (w.NAME, w.name_page.who), (w.KNOWN, w.known_page.find), (w.PHOTOS, w.pages[w.PHOTOS - 1].new_word)):
        show(w, i)
        box.clear()
        box.setFocus()
        QTest.keyClicks(box, "farwcnim")
        QTest.keyClick(box, Qt.Key_Delete)
        assert box.text() == "farwcnim" and not w.staged_count() and not binned(w), i
        box.clear()
    assert {p.status for p in w.proposals if p.field == P.REGIONS} == {"pending"}
