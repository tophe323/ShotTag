"""0.7, the frame around every page: a menu that never changes, the open folder and its progress always
on screen, and accepted work that survives closing or opening another folder. Invented photos only."""
import json
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import keys, proposals as P

MENU = ["Folders", "Photos", "Dates & places", "People", "Search", "Journal", "Buy me a coffee", "Settings"]


@pytest.fixture
def folders(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    for i in range(3):
        make_photo(a / "2019-07 Lake" / f"a{i}.jpg", seed=i)            # no date: one suggestion each
        make_photo(b / "2020-08 Fair" / f"b{i}.jpg", seed=10 + i)
    return a, b


@pytest.fixture
def start(qapp_instance, monkeypatch):
    """Opens windows as the app would, one after the other, on the same data folder."""
    from shottag.ui import MainWindow
    monkeypatch.setattr(keys, "get", lambda p: "")
    made = []

    def new():
        w = MainWindow()
        w.show()
        QTest.qWaitForWindowExposed(w)
        made.append(w)
        return w
    yield new
    for w in made:
        w.close()


def rows(w):
    return [n for n in w.rail.rows if n.isVisibleTo(w)]


def accept(w, n=None, status="accepted"):
    """The first n dates, as the A key does."""
    page = w.pages[0]
    page._set([p for p in w.proposals if p.field == P.DATE][:n], status)


def by_name(w):
    from pathlib import Path
    return {Path(p.path).name: p.status for p in w.proposals if p.field == P.DATE}


# --- the menu

def test_the_menu_is_the_same_on_every_page(start, folders):
    w = start()
    assert [n.text() for n in rows(w)] == MENU
    w.load_folder(folders[0], show_progress=False)
    for i in range(w.stack.count()):
        w.go(i)
        assert [n.text() for n in rows(w)] == MENU, i
        assert sum(n.on for n in w.rail.rows) == 1, i            # one page is lit, whichever page is open


def test_the_whole_menu_fits_a_small_screen_without_scrolling(start):
    from PySide6.QtWidgets import QScrollArea
    w = start()
    w.resize(1280, 720)
    QApplication.processEvents()
    assert w.rail.width() == 260                                # the ORB menu
    assert not w.rail.findChildren(QScrollArea)
    for n in w.rail.rows:
        r = n.geometry().translated(n.parentWidget().mapTo(w.rail, n.parentWidget().rect().topLeft()))
        assert 0 <= r.top() and r.bottom() <= w.rail.height(), n.text()
    assert w.width() <= 1280 and w.height() <= 720


def test_pages_that_need_a_folder_say_so(start, folders):
    w = start()
    row = {n.text(): n for n in w.rail.rows}
    assert not row["Photos"].isEnabled() and not row["Dates & places"].isEnabled()
    assert "Open a folder" in row["Photos"].toolTip()
    row["People"].click()                                       # the people you know need no folder
    assert w.stack.currentIndex() == w.KNOWN
    w.load_folder(folders[0], show_progress=False)
    assert row["Photos"].isEnabled() and not row["Photos"].toolTip()
    row["People"].click()
    assert w.stack.currentIndex() == w.NAME


def test_what_was_in_the_menu_is_now_tabs_on_the_page(start, folders):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    w.go(1)
    assert w.tab_texts() == ["Dates 3", "Places"]
    w.tabs.choose("places")
    assert w.stack.currentIndex() == 2
    w.go(w.PHOTOS)
    assert w.tab_texts() == []                                  # its folders are beside the photos
    w.go(3)
    assert w.tab_texts() == ["Name new faces", "Confirm matches", "Known faces"]
    w.go(w.JOURNAL)
    assert w.tab_texts() == []


# --- the open folder and what was done to it

def test_the_folder_and_its_progress_are_on_every_page(start, folders):
    w = start()
    assert not w.strip.isVisibleTo(w) and not w.footer.isVisibleTo(w)       # nothing open: nothing to say
    w.load_folder(folders[0], show_progress=False)
    accept(w, 2)
    for i in range(w.stack.count()):
        w.go(i)
        assert w.strip.isVisibleTo(w) and w.footer.isVisibleTo(w), i
        assert w.strip.folder.toolTip() == str(folders[0]), i
    assert w.strip.texts() == ["Read 3", "Faces not run", "Cloud AI not run", "2 staged"]
    assert w.staged.text() == "2 staged: 2 details. Your files have not changed."


def test_a_long_folder_path_is_shortened_not_cut(start, tmp_path):
    from PySide6.QtGui import QFontDatabase
    for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):             # the test screen's own font is wider
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}")
    w = start()
    w.resize(1280, 800)
    deep = tmp_path / ("a long folder name " * 4).strip() / ("another long folder name " * 4).strip()
    make_photo(deep / "x.jpg")
    w.load_folder(deep, show_progress=False)
    QApplication.processEvents()
    assert "…" in w.strip.folder.shown() and w.strip.folder.toolTip() == str(deep)
    assert w.width() == 1280


def test_every_page_fits_a_1280_by_800_screen_with_the_apply_bar(start, folders):
    """Seen in a screenshot: the People page pushed the window to 946 pixels, and Apply off the screen."""
    from PySide6.QtGui import QFontDatabase
    from test_face_review import ODILE, add, near
    for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}")
    a, _b = folders
    w = start()
    w.resize(1280, 800)
    add(w.face_index(), a / "2019-07 Lake" / "a0.jpg", ODILE, "Odile")
    add(w.face_index(), a / "2019-07 Lake" / "a1.jpg", near(ODILE))
    w.load_folder(a, show_progress=False)
    w.update_people()
    accept(w, 2)
    for look, high in (("light", 800), ("dark", 800), ("light", 720)):
        w.set_theme(look)
        w.resize(1280, high)
        for i in range(w.stack.count()):
            w.go(i)
            for _ in range(5):
                QApplication.processEvents()
            assert (w.width(), w.height()) == (1280, high), (look, i)
            low = w.write_button.mapTo(w, w.write_button.rect().bottomRight())
            assert low.x() < 1280 and low.y() < high, (look, i)
            page = w.stack.currentWidget()
            assert page.minimumSizeHint().height() <= page.height(), (look, high, i)      # nothing squeezed or overlapping
            if w.tabs.open:
                for b in w.tabs.rows[w.tabs.open].buttons.values():         # the chosen tab is bold, so wider
                    f = b.font()
                    f.setWeight(f.Weight.DemiBold)
                    from PySide6.QtGui import QFontMetrics
                    assert QFontMetrics(f).horizontalAdvance(b.text()) + 24 <= b.width(), b.text()


# --- accepted work is kept

def test_accepted_and_rejected_answers_survive_closing(start, folders):
    a, _b = folders
    before = tree_hashes(a)
    w = start()
    w.load_folder(a, show_progress=False)
    accept(w, 1)
    accept_these = [p for p in w.proposals if p.field == P.DATE]
    w.pages[0]._set(accept_these[1:2], "rejected")
    want = by_name(w)
    w.close()
    assert tree_hashes(a) == before                             # kept in the data folder, not in the photos
    w = start()
    w.load_folder(a, show_progress=False)
    assert by_name(w) == want and sorted(want.values()) == ["accepted", "pending", "rejected"]
    assert w.staged.text().startswith("1 staged: 1 detail.")


def test_opening_another_folder_loses_nothing(start, folders):
    a, b = folders
    w = start()
    w.load_folder(a, show_progress=False)
    accept(w)
    w.load_folder(b, show_progress=False)
    assert set(by_name(w).values()) == {"pending"}
    w.load_folder(a, show_progress=False)
    assert set(by_name(w).values()) == {"accepted"}


def test_marks_and_typed_keywords_are_kept_too(start, folders):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    w.go(w.PHOTOS)
    page = w.pages[3]
    path = page.current()
    page.mark("Wallpaper")
    page.add_word(path, "canoe")
    page.approve()
    w.close()
    w = start()
    w.load_folder(folders[0], show_progress=False)
    page = w.pages[3]
    assert page.marks(path) == ["Wallpaper"] and page.words(path) == ["canoe"] and page.kept(path) == ["canoe"]
    assert page.state(path) == "accepted"
    w.write_accepted(confirm=lambda d: True)
    t = exiftool_json(path, "XMP-shottag:Role", "XMP-dc:Subject")
    assert t["Role"] in ("Wallpaper", ["Wallpaper"]) and t["Subject"] in ("canoe", ["canoe"])


def test_a_photo_changed_elsewhere_is_asked_about_again(start, folders):
    a, _b = folders
    w = start()
    w.load_folder(a, show_progress=False)
    accept(w)
    w.close()
    make_photo(a / "2019-07 Lake" / "a0.jpg", w=70, h=50, seed=99)      # another program saved over it
    w = start()
    w.load_folder(a, show_progress=False)
    assert by_name(w) == {"a0.jpg": "pending", "a1.jpg": "accepted", "a2.jpg": "accepted"}


def test_what_was_applied_or_discarded_does_not_come_back(start, folders):
    a, b = folders
    w = start()
    w.load_folder(a, show_progress=False)
    accept(w)
    w.write_accepted(confirm=lambda d: True)
    assert w.staged_count() == 0
    w.load_folder(b, show_progress=False)
    accept(w)
    assert w.discard(confirm=lambda text: False) is None and w.staged_count() == 3
    asked = []
    w.discard(confirm=lambda text: asked.append(text) or True)
    assert "3 staged changes" in asked[0] and w.staged_count() == 0
    w.close()
    w = start()
    for f in (a, b):
        w.load_folder(f, show_progress=False)
        assert w.staged_count() == 0


def test_stopping_a_read_forgets_no_saved_answer(start, folders, monkeypatch):
    """Stop pressed early: the files not read this time keep what was accepted for them."""
    from shottag import scan
    a, _b = folders
    w = start()
    w.load_folder(a, show_progress=False)
    accept(w)
    real = scan.scan
    monkeypatch.setattr(scan, "scan", lambda *x, **k: real(*x, **k)[:1])
    w.load_folder(a, show_progress=False)
    monkeypatch.setattr(scan, "scan", real)
    w.load_folder(a, show_progress=False)
    assert set(by_name(w).values()) == {"accepted"}


# --- closing

def x_button(w):
    """The window's own X. Qt marks a real click on it as spontaneous, which no test can send
    (checked by hand on Windows: WM_SYSCOMMAND SC_CLOSE gives spontaneous = True)."""
    w.closed_by_user = lambda _e: True
    w.close()
    QApplication.processEvents()


def test_closing_with_staged_work_asks_first(start, folders, monkeypatch):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    accept(w)
    asked = []
    for answer, still_open in (("cancel", True), ("keep", False)):
        monkeypatch.setattr(w, "ask_close", lambda n, a=answer: asked.append(n) or a)
        x_button(w)
        assert w.isVisible() == still_open
    assert asked == [3, 3]


def test_the_program_closing_itself_asks_nothing(start, folders, monkeypatch):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    accept(w)
    monkeypatch.setattr(w, "ask_close", lambda n: pytest.fail("nobody to ask"))
    w.close()
    assert not w.isVisible()


def test_closing_with_nothing_staged_asks_nothing(start, folders, monkeypatch):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    monkeypatch.setattr(w, "ask_close", lambda n: pytest.fail("nothing to ask"))
    x_button(w)
    assert not w.isVisible()


def test_apply_from_the_closing_question(start, folders, monkeypatch):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    accept(w)
    monkeypatch.setattr(w, "ask_close", lambda n: "apply")
    write = w.write_accepted
    monkeypatch.setattr(w, "write_accepted", lambda: write(confirm=lambda d: False))
    x_button(w)
    assert w.isVisible() and w.staged_count() == 3                     # the preview was cancelled: still here
    monkeypatch.setattr(w, "write_accepted", lambda: write(confirm=lambda d: True))
    x_button(w)
    assert not w.isVisible() and w.staged_count() == 0


def test_the_closing_question_says_the_work_is_kept(start):
    from shottag.shell import CloseQuestion
    w = start()                                                        # a dialog without a window outlives Qt and crashes the exit
    box = CloseQuestion(w, 37)
    assert "37 changes are not applied yet" in box.head.text() and "saved" in box.text.text()
    assert [b.text() for b in box.buttons] == ["Close and keep them", "Apply changes…", "Cancel"]
    assert box.answer == "cancel"                                      # Escape changes nothing
    box.buttons[0].click()
    assert box.answer == "keep"


# --- coming back

def test_recent_folders_say_what_waits_and_open_in_one_click(start, folders):
    a, b = folders
    w = start()
    assert not w.recent.isVisibleTo(w)
    w.load_folder(a, show_progress=False)
    accept(w, 2)
    w.load_folder(b, show_progress=False)
    w.close()
    w = start()
    assert w.stack.currentIndex() == w.FOLDERS and w.recent.isVisibleTo(w)
    assert w.recent.lines() == [(str(b), "Scanned · 3 photos · nothing staged"), (str(a), "Scanned · 3 photos · 2 staged")]
    w.recent.buttons[1].click()
    assert w.root == a and w.staged_count() == 2
    assert w.stack.currentIndex() == w.PHOTOS                          # straight into the workspace


def test_a_folder_on_a_missing_drive_is_shown_but_not_offered(start, folders):
    import shutil
    w = start()
    w.load_folder(folders[0], show_progress=False)
    w.close()
    shutil.rmtree(folders[0])
    w = start()
    assert w.recent.lines()[0][1] == "Not found: is its drive connected?" and not w.recent.buttons[0].isEnabled()


def test_a_damaged_workspace_file_does_not_stop_the_app(start, folders, own_data_folder):
    (own_data_folder / "workspace.sqlite").write_bytes(b"not a database at all" * 100)
    w = start()
    w.load_folder(folders[0], show_progress=False)
    accept(w)
    assert w.staged_count() == 3
    assert list(own_data_folder.glob("workspace-damaged*.sqlite"))      # set aside, not thrown away


# --- faces of other folders

def test_a_face_in_another_folder_is_never_written_from_here(start, folders):
    """0.6.2 replaced the names already in such a photo: it had not read them."""
    import subprocess
    from shottag import tools
    from test_face_review import ODILE, add, near
    a, b = folders
    here, away = a / "2019-07 Lake" / "a0.jpg", b / "2020-08 Fair" / "b0.jpg"
    subprocess.run([str(tools.exiftool_exe()), "-overwrite_original", "-XMP-iptcExt:PersonInImage=Marthe", str(away)],
                   capture_output=True, check=True)
    before = tree_hashes(b)
    w = start()
    idx = w.face_index()
    add(idx, here, ODILE, "Odile")
    add(idx, away, near(ODILE))
    w.load_folder(a, show_progress=False)
    w.update_people()
    found = [p for p in w.proposals if p.field == P.REGIONS]
    assert [p.path for p in found] == [str(here)]
    for p in found:
        p.status = "accepted"
    w.write_accepted(confirm=lambda d: True)
    assert tree_hashes(b) == before
    w.load_folder(b, show_progress=False)                              # opened, it is offered, and Marthe stays
    w.update_people()
    for p in w.proposals:
        if p.field == P.REGIONS:
            p.status = "accepted"
    w.write_accepted(confirm=lambda d: True)
    assert sorted(exiftool_json(away, "XMP-iptcExt:PersonInImage")["PersonInImage"]) == ["Marthe", "Odile"]


# --- one language, and no surprise from a key

def test_the_app_is_in_english_whatever_was_chosen_before(start):
    from shottag import settings
    s = settings.load()
    s.update(language="fr", claude_model="claude-sonnet-5-5")
    settings.path().write_text(json.dumps(s), encoding="utf-8")
    w = start()
    assert w.settings_page.title.text() == "Settings"
    w.save_settings()
    kept = json.loads(settings.path().read_text(encoding="utf-8"))
    assert kept["language"] == "fr" and kept["claude_model"] == "claude-sonnet-5-5"    # going back to 0.6.2 finds them


def test_delete_changes_nothing_on_a_review_page(start, folders):
    w = start()
    w.load_folder(folders[0], show_progress=False)
    w.go(1)
    w.activateWindow()
    assert QTest.qWaitForWindowActive(w)
    page = w.pages[0]
    page.grid.setFocus()
    before = tree_hashes(folders[0])
    QTest.keyClick(page.grid, Qt.Key_Delete)
    assert set(by_name(w).values()) == {"pending"} and tree_hashes(folders[0]) == before
    assert "R" in w.status.text() and "Delete" in w.status.text()
