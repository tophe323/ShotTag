"""0.7, Search: every photo ShotTag has read, found by name, date, place, people, album, keywords and what Cloud AI said.
Marks and the bin work only on the open folder. Invented photos, no network."""
from pathlib import Path
import pytest
from PySide6.QtGui import QFontDatabase, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
from helpers.media import make_photo, tree_hashes
from shottag import index, proposals as P
from test_journal_page import face
from test_scores import no_network      # noqa: F401
from test_shell import start            # noqa: F401


@pytest.fixture(autouse=True)
def segoe(qapp_instance):
    for f in ("segoeui", "segoeuib", "seguisb"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")


@pytest.fixture
def win(start, tmp_path):  # noqa: F811
    """Two folders read one after the other: Lake is the open one, Fair was before."""
    fair, lake = tmp_path / "2020-08 Fair", tmp_path / "2024-05 Lake"
    for i in range(2):
        make_photo(fair / f"fair{i}.jpg", w=90, h=60, date=f"2020:08:01 10:0{i}:00", seed=i)
    for i in range(3):
        make_photo(lake / f"lake{i}.jpg", w=90, h=60, date=f"2024:05:12 10:0{i}:00", gps=(50.35, 5.45), seed=9 + i)
    w = start()
    w.load_folder(fair, show_progress=False)
    w.search_index().look(w.items[0], dict(description="A brass band", text="ENTRANCE", words=["Music"]))
    w.load_folder(lake, show_progress=False)
    w.fair, w.lake = fair, lake
    w.find()
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    w.page = w.search_page
    return w


def look_for(w, text):
    w.page.box.setText(text)
    QTest.keyClick(w.page.box, "\r")
    QApplication.processEvents()
    return sorted(Path(r.path).stem for r in w.page.rows)


def test_photos_of_every_folder_are_found_by_what_their_file_says(win):
    assert look_for(win, "lake") == ["lake0", "lake1", "lake2"]
    assert look_for(win, "may 2024") == ["lake0", "lake1", "lake2"]
    assert look_for(win, "2020-08-01") == ["fair0", "fair1"]
    assert look_for(win, "brass band") == ["fair0"] and look_for(win, "entrance") == ["fair0"]


def test_a_person_you_named_is_found_before_anything_is_written(win):
    face(win.face_index(), win.lake / "lake2.jpg", "Odile")
    assert look_for(win, "odile") == ["lake2"]
    win.face_index().rename("Odile", "Marthe")
    assert look_for(win, "odile") == [] and look_for(win, "marthe") == ["lake2"]


def test_only_this_folder(win):
    look_for(win, "2020")
    win.page.where.choose("here")
    assert not win.page.rows and "All folders" in win.page.empty.text()
    win.page.where.choose("all")
    assert len(win.page.rows) == 2


def test_the_model_of_older_versions_is_never_loaded(win):
    import sys
    assert not hasattr(win, "tagger") and "tokenizers" not in sys.modules
    assert look_for(win, "lake")


def test_nothing_found_says_what_can_be_looked_for(win):
    assert look_for(win, "zeppelin") == [] and "zeppelin" in win.page.empty.text() and "Cloud AI" in win.page.empty.text()
    win.page.box.clear()
    QTest.keyClick(win.page.box, "\r")
    assert not win.page.rows and "zeppelin" not in win.page.empty.text()


def test_a_photo_that_is_gone_is_not_shown(win):
    (win.lake / "lake1.jpg").unlink()
    assert look_for(win, "lake") == ["lake0", "lake2"] and "1 photo" in win.page.about.text()


def test_marks_and_the_bin_work_on_the_open_folder_and_stay_staged(win):
    before = tree_hashes(win.lake)
    look_for(win, "lake")
    win.page.grid.setFocus()
    here = win.page.current().path
    QTest.keySequence(win.page.grid, QKeySequence("F"))
    assert "Favourite" in win.pages[3].marks(here) and win.staged_count()
    QTest.keySequence(win.page.grid, QKeySequence("Ctrl+Z"))
    assert "Favourite" not in win.pages[3].marks(here)
    QTest.keySequence(win.page.grid, QKeySequence("Delete"))
    assert win.session.bins() == [here] and tree_hashes(win.lake) == before


def test_a_photo_of_another_folder_offers_its_folder_instead(win, monkeypatch):
    look_for(win, "fair0")
    page = win.page
    assert not page.fav.isVisibleTo(page) and page.open_button.isVisibleTo(page)
    page.grid.setFocus()
    for k in ("F", "W", "C", "Delete"):
        QTest.keySequence(page.grid, QKeySequence(k))
    assert not win.staged_count() and not win.session.bins() and "folder" in win.status.text()
    opened = []
    monkeypatch.setattr(win, "open_folder", lambda f: opened.append(Path(f)))
    page.open_button.click()
    assert opened == [win.fair]


def test_letters_in_the_box_are_only_letters(win):
    win.page.box.setFocus()
    QTest.keyClicks(win.page.box, "fwc")
    QTest.keySequence(win.page.box, QKeySequence("Delete"))
    assert win.page.box.text() == "fwc" and not win.staged_count()


def test_what_was_just_written_is_found(win):
    page = win.pages[3]
    page.set_words(str(win.lake / "lake0.jpg"), [])
    win.proposals.append(P.Proposal(str(win.lake / "lake0.jpg"), P.WORDS, ["Heron"], [], status="accepted"))
    win.set_proposals(win.proposals)
    win.write_accepted(confirm=lambda d: True)
    win.find()
    assert look_for(win, "heron") == ["lake0"]


def test_an_index_of_an_older_version_still_answers(tmp_path):
    db = index.Index()
    db.db.execute("INSERT INTO search VALUES (?,?)", (str(tmp_path / "old.jpg"), "old boulangerie"))
    assert [r["path"] for r in db.find("boulangerie")[0]] == [str(tmp_path / "old.jpg")]
    db.close()


def test_the_page_fits_a_small_window(win):
    for text in ("lake", "fair", "nothing at all"):
        look_for(win, text)
        for h in (800, 720):
            win.resize(1280, h)
            QApplication.processEvents()
            for b in win.page.findChildren(QPushButton):
                if b.isVisibleTo(win):
                    r = b.rect().translated(b.mapTo(win, b.rect().topLeft()))
                    assert win.rect().contains(r) and (b.sizeHint().width() <= b.width() or b.objectName().startswith("mark_")), b.text()


def test_no_key_but_delete_can_bin_a_photo(win, monkeypatch):
    from shottag import shortcuts
    from shottag.searchui import SearchPage
    assert [a for _k, a, *_ in shortcuts.SEARCH].count("bin") == 1
    monkeypatch.setattr(SearchPage, "large", lambda self: None)         # it opens something that waits for you
    look_for(win, "lake")
    keys = [chr(x) for x in range(ord("A"), ord("Z") + 1)] + ["Backspace", "Return", "Space", "Shift+Delete", "Shift+A", "Shift+R", "F2"]
    for k in keys:
        win.page.grid.setFocus()
        QTest.keySequence(win.page.grid, QKeySequence(k))
        assert not win.session.bins(), k


def test_a_full_file_name_is_found(win):
    look_for(win, "lake1.JPG")
    assert [Path(r.path).name for r in win.search_page.rows] == ["lake1.jpg"]
