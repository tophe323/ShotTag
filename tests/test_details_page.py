"""0.7, Dates & places: one line per suggestion with its reason, the photo beside it, accept or reject. Nothing is
written before Apply, and Delete is not a key here. Invented photos, no network."""
import datetime as dt
from pathlib import Path
import pytest
from PySide6.QtGui import QFontDatabase, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import look, pipeline, proposals as P
from shottag.scan import Item
from test_shell import start, x_button  # noqa: F401


@pytest.fixture(autouse=True)
def segoe(qapp_instance):
    """The app's own font, which the tests do not load: without it every button is too wide."""
    for f in ("segoeui", "segoeuib", "seguisb"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")


@pytest.fixture
def win(start, tmp_path):  # noqa: F811
    lib = tmp_path / "Album"
    for i in range(3):
        make_photo(lib / "2019-07 Lake" / f"a{i}.jpg", seed=i)                         # no date
    make_photo(lib / "2020-08 Fair" / "b0.jpg", seed=9)
    w = start()
    w.load_folder(lib, show_progress=False)
    w.go(1)
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    w.page, w.lib = w.pages[0], lib
    return w


def press(w, *keys):
    for k in keys:
        QTest.keySequence(w.page.grid, QKeySequence(k))
        QApplication.processEvents()


def states(w):
    return {Path(p.path).stem: p.status for p in w.proposals if p.field == P.DATE}


def gps(w, name, where, why="neighbour"):
    path = next(str(i.path) for i in w.items if i.path.stem == name)
    return P.Proposal(path, P.GPS, where, None, why, dict(minutes=4, file="x.jpg", ai="Claude", **(dict(place="Durbuy, Belgium") if why == "scenery" else {})), group="g")


def test_each_line_says_now_new_and_why(win):
    page = win.page
    assert len(page.rows) == 4
    name, change, why = page.line(page.rows[0])
    assert name == "a0.jpg" and change.startswith("No date") and "July 2019" in change and why
    page.select(page.rows[1])
    assert page.name.whole == "a1.jpg" and page.now.text() == "No date" and "2019" in page.new.text() and page.why.text()


def test_accept_and_reject_go_on_to_the_next(win):
    before = tree_hashes(win.lib)
    press(win, "A", "R")
    assert states(win) == {"a0": "accepted", "a1": "rejected", "a2": "pending", "b0": "pending"}
    assert Path(win.page.current().path).stem == "a2" and win.staged_count() == 1
    assert len(win.page.rows) == 4                              # what you just decided stays in sight, with its answer
    press(win, "Ctrl+Z")
    assert states(win)["a1"] == "pending" and states(win)["a0"] == "accepted"
    assert tree_hashes(win.lib) == before


def test_the_list_can_show_what_was_decided(win):
    press(win, "A", "R")
    page = win.page
    page.show_box.choose("accepted")
    assert [Path(p.path).stem for p in page.rows] == ["a0"]
    press(win, "R")                                             # a change of mind
    assert states(win)["a0"] == "rejected"
    page.show_box.choose("rejected")
    assert len(page.rows) == 2
    page.show_box.choose("review")
    assert [Path(p.path).stem for p in page.rows] == ["a2", "b0"]
    page.show_box.choose("all")
    assert len(page.rows) == 4


def test_all_shown_asks_with_the_count_and_keeps_to_the_folder(win):
    page, asked = win.page, []
    page.folder_box.choose(page.folder_box.itemData(1))
    assert len(page.rows) == 3
    page.ask = lambda title, text: asked.append(text) or False
    press(win, "Shift+A")
    assert "3" in asked[0] and set(states(win).values()) == {"pending"}
    page.ask = lambda title, text: True
    press(win, "Shift+A")
    assert states(win) == {"a0": "accepted", "a1": "accepted", "a2": "accepted", "b0": "pending"}
    page.folder_box.choose("")
    press(win, "Shift+R")
    assert states(win)["b0"] == "rejected" and states(win)["a0"] == "accepted"


def test_nothing_left_says_so_and_offers_the_next_step(win):
    win.page.ask = lambda *a: True
    press(win, "Shift+A")
    page = win.page
    assert page.empty.isVisible() and "checked" in page.empty.text() and not page.grid.isVisible()
    page.next_button.click()
    assert win.stack.currentIndex() in (2, win.NAME, 3)


def test_a_date_can_be_typed(win, monkeypatch):
    page = win.page
    page.ask_date = lambda now: dt.datetime(2019, 7, 14, 9, 30)
    page.change_date()
    p = next(p for p in win.proposals if p.path.endswith("a0.jpg") and p.field == P.DATE)
    assert p.new == "2019:07:14 09:30:00" and p.status == "accepted" and "typed" in page.line(p)[2]
    press(win, "Ctrl+Z")
    p = next(p for p in win.proposals if p.path.endswith("a0.jpg") and p.field == P.DATE)
    assert p.status == "pending" and p.new != "2019:07:14 09:30:00"
    page.change_date()
    win.write_accepted(confirm=lambda d: True)
    assert exiftool_json(win.lib / "2019-07 Lake" / "a0.jpg", "DateTimeOriginal")["DateTimeOriginal"] == "2019:07:14 09:30:00"


def test_closing_the_date_question_changes_nothing(win):
    win.page.ask_date = lambda now: None
    win.page.change_date()
    assert set(states(win).values()) == {"pending"} and not win._undo


def test_no_key_but_delete_exists_for_the_bin_and_delete_does_nothing(win):
    page = win.page
    page.ask = lambda *a: True
    page.ask_date = lambda now: None
    for i in (1, 2):
        win.go(i)
        win.page = win.pages[i - 1]
        win.page.ask = lambda *a: True
        for k in [chr(c) for c in range(ord("A"), ord("Z") + 1)] + ["Shift+A", "Shift+R", "F2"]:
            press(win, k)
            assert not win.session.bins() and win.stack.currentIndex() == i, k
        press(win, "Delete")
        assert not win.session.bins() and "Delete" in win.status.text() and "R" in win.status.text()


def test_places_show_their_name_when_it_is_known(win):
    win.set_proposals([gps(win, "a0", [50.35, 5.45], "scenery"), gps(win, "a1", [50.35, 5.45])])
    win.go(2)
    page = win.pages[1]
    assert "Durbuy" in page.line(page.rows[0])[1] and page.line(page.rows[0])[1].startswith("No place")
    assert "near " in page.line(page.rows[1])[1].lower()                                  # the nearest town, found offline
    assert not page.change_button.isVisible()


def test_places_offer_cloud_ai_with_its_count_and_cost_first(win):
    win.go(2)
    page = win.pages[1]
    assert page.cloud_button.isVisible()
    page.cloud_button.click()
    assert win.stack.currentIndex() == win.SETUP                 # the screen that says how many photos and how much


def test_answers_are_there_after_closing(win, start, monkeypatch):  # noqa: F811
    press(win, "A", "R")
    lib, want = win.lib, states(win)
    asked = []
    monkeypatch.setattr(type(win), "ask_close", lambda self, n: asked.append(n) or "keep")
    x_button(win)
    assert asked == [1]
    w = start()
    w.load_folder(lib, show_progress=False)
    assert states(w) == want


@pytest.mark.parametrize("read, wanted", [("1985", "1985:01:01 12:00:00"), ("1985-07", "1985:07:01 12:00:00"),
                                          ("1985-07-14", "1985:07:14 12:00:00")])
def test_a_date_read_on_the_photo_is_suggested_when_there_is_none(tmp_path, read, wanted):
    it = Item(make_photo(tmp_path / "scan.jpg"), (), "photo")
    value = dict(score=dict(by="claude-haiku-5-5"), place=None, date=read, look=1)
    p = look.date_proposal(it, value)
    assert p.new == wanted and p.why == "date_seen" and p.why_args["text"] == read and p.status == "pending"
    it.date = "2001:01:01 10:00:00"
    assert look.date_proposal(it, value) is None                 # never against a date the file has


def test_the_scan_brings_that_date_unless_something_else_gives_one(tmp_path):
    items = [Item(make_photo(tmp_path / f"s{i}.jpg", seed=i), (), "photo") for i in range(2)]
    said = dict(score=dict(by="claude-haiku-5-5"), place=None, date="1985", look=1)

    class Store:
        def get(self, path):
            return said
    r = pipeline.Result(items=items, found=[P.Proposal(str(items[0].path), P.DATE, "1990:01:01 12:00:00", None, "name")])
    pipeline._seen_by_ai(Store(), r)
    assert [(Path(p.path).stem, p.new[:4]) for p in r.found if p.field == P.DATE] == [("s0", "1990"), ("s1", "1985")]


def test_the_page_fits_a_small_window(win):
    win.resize(1280, 720)
    QApplication.processEvents()
    assert (win.width(), win.height()) == (1280, 720)
    page = win.page
    for b in (page.accept_button, page.reject_button, page.change_button, page.all_button, page.none_button):
        r = b.rect().translated(b.mapTo(win, b.rect().topLeft()))
        assert win.rect().contains(r) and b.sizeHint().width() <= b.width(), b.text()


def test_the_lines_are_really_drawn(win):
    """A list whose cells have no size shows nothing, and every other check passes all the same."""
    page = win.pages[0]
    win.go(1)
    QApplication.processEvents()
    first = page.grid.visualItemRect(page.grid.item(0))
    assert first.size() == page.grid.gridSize() and first.width() > 300
    im = page.grid.viewport().grab(first).toImage()
    assert len({im.pixel(x, y) for x in range(0, im.width(), 3) for y in range(0, im.height(), 3)}) > 10


def test_why_says_where_the_new_date_comes_from():
    from shottag.review import reason
    p = lambda why, **k: P.Proposal("x.jpg", P.DATE, "2019:07:01 12:00:00", None, why, dict(old="2001-01-01", folder="2019-07 Lake", **k))
    assert "2019-07 Lake" in reason(p("missing")) and "2019-07 Lake" in reason(p("camera_default"))
    assert "file name" in reason(p("camera_default", by_name=True))


def test_the_date_box_speaks_english_and_shows_the_whole_week(win):
    from shottag.review import DateDialog
    d = DateDialog(win, dt.datetime(2019, 7, 14, 9, 30))
    assert d.box.text() == "14 July 2019  09:30"
    assert d.box.calendarWidget().minimumWidth() >= d.box.calendarWidget().sizeHint().width()
