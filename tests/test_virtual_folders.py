"""0.7, the Photos page: virtual folders, one photo beside them, Review junk, the virtual Recycle Bin, and Apply.
Nothing leaves the folder before a preview and a yes. Invented photos, no network."""
import datetime as dt
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QLabel, QPushButton
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import moves, proposals as P, shortcuts, sorting
from shottag.library import default_layout
from shottag.photosui import PhotosPage
from shottag.session import Session
from shottag.ui import ApplyPreview, MainWindow
from test_scores import no_network      # noqa: F401
from test_shell import start, x_button  # noqa: F401


def said(n, kind="photo", **k):
    return {**dict(score=n, technique=5, composition=5, people=None, emotion=5, by="claude-haiku-5-5", top=None, top_by=None, kind=kind), **k}


@pytest.fixture
def win(start, tmp_path, monkeypatch):  # noqa: F811
    """A camera dump with two suggested albums, junk, a screenshot and a meme, as a scan leaves it."""
    cam = tmp_path / "Dump"
    names = [f"lake{i}" for i in range(4)] + [f"fair{i}" for i in range(3)] + ["road", "cat", "dark", "ticket", "shot", "joke"]
    for i, n in enumerate(names):
        day = "2024:07:20" if n.startswith("fair") else "2024:05:12"
        make_photo(cam / f"{n}.jpg", w=90, h=60, date=f"{day} 10:{i:02}:00", seed=i)
    gone = []

    def recycle(paths):
        for p in paths:
            gone.append(Path(p).name)
            Path(p).unlink()
        return True
    monkeypatch.setattr(moves, "_recycle", recycle)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda p: True)
    scores = {"dark": said(11, "poor"), "ticket": said(40, "document"), "shot": said(40, "screenshot"), "joke": said(40, "meme"),
              "lake0": said(80), "lake1": said(74)}

    def new(organize=True):
        w = start()
        w.load_folder(cam, show_progress=False)
        item = {i.path.stem: i for i in w.items}
        for n, v in scores.items():
            item[n].score = v
        D = dt.date
        lake = sorting.Event([item[f"lake{i}"] for i in range(4)], D(2024, 5, 12), D(2024, 5, 12), "Lake week", Path("x"),
                             edge=[sorting.Edge(item["road"], "on_the_way", 60)])
        fair = sorting.Event([item[f"fair{i}"] for i in range(3)], D(2024, 7, 20), D(2024, 7, 20), "Fair", Path("x"))
        w.session = Session(cam, organize, sorting.Plan([lake, fair], None, 0) if organize else None, tmp_path / "Pictures",
                            default_layout(), {"shots": None, "memes": tmp_path / "Memes"}, w.workspace.choices(cam))
        w.set_proposals(w.proposals)
        w.go(w.PHOTOS)
        w.pages[3].open_first()
        w.activateWindow()
        QTest.qWaitForWindowActive(w)
        w.page, w.cam, w.gone = w.pages[3], cam, gone
        w.p = lambda n: str(cam / f"{n}.jpg")
        return w
    return new


def stems(paths):
    return sorted(Path(p).stem for p in paths)


def press(w, *keys):
    for k in keys:
        QTest.keySequence(w.page.grid, QKeySequence(k)) if isinstance(k, str) else QTest.keyClick(w.page.grid, k)
        QApplication.processEvents()


def at(w, key, *names):
    """The page on that folder, these photos selected, the keys with the photos."""
    w.page.open(key)
    if names:
        w.page.select(*(w.p(n) for n in names))
    w.page.grid.setFocus()


# --- the folders

def test_the_page_opens_on_the_first_suggested_album(win):
    w = win()
    assert w.page.tree.texts() == ["All photos 13", "? 2024-05-12 - Lake week 4", "? 2024-07-20 - Fair 3", "Small groups 2",
                                   "? Screenshots 1", "? Memes 1", "Review junk 2", "Recycle Bin 0"]
    assert stems(w.page.shown()) == ["lake0", "lake1", "lake2", "lake3"]
    assert w.page.use_button.isVisibleTo(w) and "Nothing moves until you use it" in w.page.about.text()
    assert not w.write_button.isEnabled() and w.staged.text() == "Nothing staged yet."


def test_a_click_on_a_folder_shows_it(win):
    w = win()
    tree = w.page.tree
    row = next(r for r in range(tree.count()) if tree.item(r).data(Qt.UserRole) == "junk")
    QTest.mouseClick(tree.viewport(), Qt.LeftButton, pos=tree.visualItemRect(tree.item(row)).center())
    assert w.page.folder == "junk" and stems(w.page.shown()) == ["dark", "ticket"]
    w.page.grid.setFocus()
    assert w.page.grid.hasFocus()


def test_use_rename_merge(win, monkeypatch):
    w = win()
    lake, fair = [f.key for f in w.page.tree.folders[1:3]]
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Canoe", True))
    press(w, "F2")
    assert w.page.tree.texts()[1] == "? 2024-05-12 - Canoe 4"
    press(w, "A")
    assert w.page.tree.texts()[1] == "✓ 2024-05-12 - Canoe 4" and w.staged.text().startswith("4 staged: 4 moves.")
    assert not w.page.use_button.isVisibleTo(w) and w.page.leave_button.isVisibleTo(w)
    press(w, "R")
    assert w.staged_count() == 0
    at(w, fair)
    assert w.page.others() == [(lake, "2024-05-12 - Canoe")]
    w.page.merge_into(lake)
    assert w.page.folder == lake and len(w.page.shown()) == 7 and fair not in [f.key for f in w.page.tree.folders]
    press(w, "Ctrl+Z")
    assert [f.key for f in w.page.tree.folders[1:3]] == [lake, fair]


def test_memes_go_to_the_folder_you_choose_once(win, monkeypatch, tmp_path):
    w = win()
    at(w, "memes")
    w.page.use_button.click()
    assert w.session.moves() == [(w.p("joke"), tmp_path / "Memes", None)]
    monkeypatch.setattr(w.page, "ask_folder", lambda title: "")
    at(w, "shots")
    w.page.use_button.click()
    assert w.staged_count() == 1                                        # no folder chosen: nothing staged
    monkeypatch.setattr(w.page, "ask_folder", lambda title: str(tmp_path / "Shots"))
    w.page.use_button.click()
    assert w.staged_count() == 2 and w.settings["screenshots_folder"] == str(tmp_path / "Shots")


def test_a_small_group_says_which_album_and_joins_it_in_one_click(win):
    w = win()
    at(w, "small", "road")
    assert "May belong to 2024-05-12 - Lake week" in w.page.why.text() and w.page.might_button.isVisibleTo(w)
    w.page.might_button.click()
    assert stems(w.page.shown()) == ["cat"] and w.page.tree.texts()[1] == "? 2024-05-12 - Lake week 5"
    assert w.staged_count() == 0
    keys = [k for k, _n in w.page.places()]
    assert "bin" not in keys and "junk" not in keys and "small" not in keys
    w.page.move_to(keys[1])
    assert w.page.tree.texts()[2] == "? 2024-07-20 - Fair 4"


def test_without_albums_the_real_folders_are_shown(win):
    w = win(organize=False)
    assert w.page.tree.texts() == ["All photos 13", "Dump 11", "Screenshots 1", "Memes 1", "Review junk 2", "Recycle Bin 0"]
    at(w, "shots")
    assert "stay in their folder" in w.page.about.text() and not w.page.use_button.isVisibleTo(w)


# --- one photo

def test_three_marks_and_the_older_ones_stay_in_the_file(win):
    w = win()
    assert list(w.page.tiles) == ["Favourite", "Wallpaper", "Cover"]
    w.page._items[w.p("lake0")].roles = ["Print", "Private"]
    at(w, w.page.folder, "lake0")
    press(w, "W")
    assert set(w.page.marks(w.p("lake0"))) == {"Print", "Private", "Wallpaper"}
    [mark] = [p for p in w.proposals if p.field == P.ROLES]
    assert mark.status == "accepted" and {"Print", "Private"} <= set(mark.new)
    assert w.staged.text().startswith("1 staged: 1 detail.")


def test_a_mark_counts_for_every_photo_selected_except_the_cover(win):
    w = win()
    at(w, w.page.folder, "lake0", "lake1")
    press(w, "F")
    assert w.page.marks(w.p("lake0")) == w.page.marks(w.p("lake1")) == ["Favourite"]
    press(w, "C")
    assert sum("Cover" in w.page.marks(w.p(n)) for n in ("lake0", "lake1")) == 1


# --- Review junk and the Recycle Bin

def test_review_junk_says_why_and_who(win):
    w = win()
    at(w, "junk", "dark")
    assert w.page.kinds.texts() == ["All 2", "Blurry 1", "Nearly the same 0", "Receipts 1"]
    assert "Score 11" in w.page.why.text() and "Nothing here is deleted" in w.page.note.text()
    w.page.kinds.choose("receipt")
    assert stems(w.page.shown()) == ["ticket"]
    press(w, "A")
    assert w.session.where[w.p("ticket")] == "junk" and "R keeps" in w.status.text()     # A does nothing here
    press(w, "R")
    assert w.session.where[w.p("ticket")] == "small" and w.staged_count() == 0
    w.page.kinds.choose("all")
    at(w, "junk", "dark")
    press(w, Qt.Key_Delete)
    assert w.session.bins() == [w.p("dark")] and Path(w.p("dark")).exists() and w.staged.text().startswith("1 staged: 1 to bin.")


def test_keep_or_bin_everything_shown_asks_with_the_count(win, monkeypatch):
    w = win()
    asked = []
    monkeypatch.setattr(w.page, "ask", lambda title, text: asked.append(text) or len(asked) > 1)
    at(w, "junk")
    w.page.bin_all.click()
    assert "2 files" in asked[0] and w.session.bins() == []              # no
    w.page.bin_all.click()
    assert len(w.session.bins()) == 2
    at(w, "bin")
    w.page.back_all.click()
    assert w.session.bins() == [] and w.page.tree.texts()[-2:] == ["Review junk 2", "Recycle Bin 0"]
    at(w, "junk")
    press(w, "Shift+R")
    assert "2 files" in asked[-1] and w.session.count("junk") == 0


def test_the_next_photo_is_ready_after_each_decision(win):
    w = win()
    order = list(w.page.shown())
    at(w, w.page.folder, Path(order[1]).stem)
    press(w, Qt.Key_Delete)
    assert w.page.current() == order[2] and w.page.selected() == {order[2]}
    w.page.select(order[3])
    w.page.grid.setFocus()
    press(w, Qt.Key_Delete)
    assert w.page.current() == order[2]                                 # the last one: the one before


# --- keys

def test_every_key_of_the_table_works_once_and_only_delete_bins(win, monkeypatch):
    """Each key does what the table says, none is used twice, and none but Delete can put a photo in the bin."""
    keys = [QKeySequence(k).toString() for t in (shortcuts.PHOTOS, shortcuts.WINDOW) for ks, *_ in t for k in ks]
    assert len(keys) == len(set(keys))
    ran = []
    for table, cls in ((shortcuts.PHOTOS, PhotosPage), (shortcuts.WINDOW, MainWindow)):
        for _ks, action, *_ in table:
            monkeypatch.setattr(cls, action, lambda self, a=action: ran.append(a))
    w = win()
    at(w, "small", "cat")
    for table in (shortcuts.PHOTOS, shortcuts.WINDOW):
        for ks, action, *_ in table:
            for k in ks:
                ran.clear()
                press(w, k)
                assert ran == [action], k
    monkeypatch.undo()


def test_no_other_key_can_bin_a_photo(win, monkeypatch):
    w = win()
    monkeypatch.setattr(w.page, "ask", lambda *a: True)
    monkeypatch.setattr(w.page, "ask_name", lambda text: "")
    monkeypatch.setattr(w.page, "move_menu", lambda: None)
    for sc in w.page.findChildren(QShortcut):
        if sc.key().toString() in ("M", "Space"):
            sc.setEnabled(False)                                        # these open something that waits for you
    for folder in ("junk", "small", None):
        for k in [chr(c) for c in range(ord("A"), ord("Z") + 1)] + ["Backspace", "Return", "Shift+R", "Shift+A", "F2", "Shift+Delete"]:
            at(w, folder)
            press(w, k)
            assert w.session.bins() == [], (folder, k)
    assert w.root and tree_hashes(w.cam)


def test_letters_are_typed_and_do_nothing_else(win):
    w = win()
    at(w, w.page.folder, "lake0")
    w.page.new_word.setFocus()
    QTest.keyClicks(w.page.new_word, "farwc")
    QTest.keyClick(w.page.new_word, Qt.Key_Delete)
    assert w.page.new_word.text() == "farwc" and w.staged_count() == 0 and w.page.marks(w.p("lake0")) == []


def test_delete_does_nothing_on_the_other_pages(win):
    w = win()
    w.go(1)
    w.pages[0].grid.setFocus()
    QTest.keyClick(w.pages[0].grid, Qt.Key_Delete)
    assert w.session.bins() == [] and "Press R" in w.status.text()


def test_ctrl_z_takes_back_one_decision_at_a_time(win):
    w = win()
    at(w, w.page.folder, "lake0")
    press(w, "F")
    press(w, Qt.Key_Delete)
    press(w, "A")
    assert w.staged_count() == 4                                        # 3 moves and 1 to the bin, which gets no detail
    press(w, "Ctrl+Z")
    assert w.session.moves() == [] and w.session.bins() == [w.p("lake0")]
    press(w, "Ctrl+Z")
    assert w.session.bins() == [] and w.page.marks(w.p("lake0")) == ["Favourite"]
    press(w, "Ctrl+Z")
    assert w.staged_count() == 0
    press(w, "Ctrl+Z")
    assert "Nothing to take back" in w.status.text()


# --- the staged bar, closing, coming back

def test_closing_warns_for_moves_and_the_bin_too(win, monkeypatch):
    w = win()
    at(w, w.page.folder)
    press(w, "A")
    at(w, "junk", "dark")
    press(w, Qt.Key_Delete)
    asked = []
    monkeypatch.setattr(w, "ask_close", lambda n: asked.append(n) or "cancel")
    x_button(w)
    assert asked == [5] and w.isVisible()


def test_what_is_staged_is_there_after_closing(win):
    w = win()
    at(w, w.page.folder)
    press(w, "A")
    at(w, "junk", "dark")
    press(w, Qt.Key_Delete)
    text, tree = w.staged.text(), w.page.tree.texts()
    assert text == "5 staged: 4 moves, 1 to bin. Your files have not changed."
    w.close()
    w = win()
    assert w.staged.text() == text and w.page.tree.texts() == tree
    assert w.strip.texts()[-1] == "5 staged"


def test_discard_and_ctrl_z(win):
    w = win()
    press(w, "A")
    at(w, "small", "cat")
    press(w, "F")
    assert w.staged_count() == 5
    asked = []
    w.discard(confirm=lambda t: asked.append(t) or True)
    assert "5 staged changes" in asked[0] and w.staged_count() == 0
    press(w, "Ctrl+Z")
    assert w.staged_count() == 5


# --- Apply

def test_the_preview_says_everything_and_enter_applies_nothing(win):
    w = win()
    press(w, "A")
    at(w, "small", "cat")
    press(w, "F")
    at(w, "junk", "dark")
    press(w, Qt.Key_Delete)
    before = tree_hashes(w.cam)
    seen = []

    def look(d):
        assert isinstance(d, ApplyPreview)
        d.show()
        seen.append((d.said.text(), d.write_button.text(), [d.table.horizontalHeaderItem(c).text() for c in range(4)]))
        QTest.keyClick(d, Qt.Key_Return)
        return d.result() == d.DialogCode.Accepted
    assert w.write_accepted(confirm=look) is None and tree_hashes(w.cam) == before
    text, button, head = seen[0]
    assert "4 files move to 1 folder" in text and "1 file goes to the Windows Recycle Bin" in text
    assert button.startswith("Apply ") and head == ["File", "What changes", "Now", "After"]
    done = []

    def go(d):
        d.open()                                        # as exec() does, without waiting
        for _ in range(50):
            if QApplication.activeWindow() is d:
                break
            d.activateWindow()
            QTest.qWait(20)
        assert QApplication.activeWindow() is d
        QTest.keyClick(d, Qt.Key_Return, Qt.ControlModifier)
        done.append(d.result())
        return False
    w.write_accepted(confirm=go)
    assert done == [ApplyPreview.DialogCode.Accepted]


def test_apply_moves_writes_and_bins(win, tmp_path):
    w = win()
    press(w, "A")
    at(w, w.page.folder, "lake0")
    press(w, "F")
    at(w, "junk", "dark")
    press(w, Qt.Key_Delete)
    done = w.write_accepted(confirm=lambda d: True)
    album = tmp_path / "Pictures" / "2024" / "2024-05-12 - Lake week"
    assert stems(album.iterdir()) == ["lake0", "lake1", "lake2", "lake3"] and w.gone == ["dark.jpg"] and len(done.batches) == 3
    assert exiftool_json(album / "lake0.jpg", "XMP-xmp:Rating")["Rating"] == 5
    assert w.staged_count() == 0 and w.staged.text() == "Nothing staged yet."
    assert not any(n.startswith("lake") for n in stems(w.page.shown())) and len(w.items) == 8
    assert "4 files moved." in w.status.text() and "1 file in the Recycle Bin." in w.status.text()
    w.save_answers()
    assert w.workspace.folder(w.cam)["staged"] == 0


def test_nothing_is_staged_by_itself_after_apply(win):
    """Seen on a real run: once the best shot had moved, its near copy left Review junk for the album still in use,
    and was staged with nobody asking."""
    from shottag import suggest
    w = win()
    sharp = {w.p(f"lake{i}"): suggest.Quality(sharpness=500 - i, brightness=.5, contrast=40, fingerprint=0) for i in range(2)}
    w.qualities = sharp
    for i in w.items:
        if i.path.stem in ("lake0", "lake1"):
            i.date = "2024:05:12 10:00:00"
    w.pages[3].reload()
    assert w.session.where[w.p("lake1")] == "junk"
    press(w, "A")
    assert w.staged_count() == 3
    w.write_accepted(confirm=lambda d: True)
    assert w.staged_count() == 0 and w.page.tree.texts()[1] == "? 2024-05-12 - Lake week 1"


# --- on a small screen

def test_nothing_is_cut_on_a_small_screen(win):
    for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}")
    w = win()
    w.page._ideas[w.p("lake0")] = {"Favourite"}
    w.page.offer(w.p("lake0"), ["canoe", "water", "summer"], [])
    w.set_proposals(w.proposals)
    lake = w.page.tree.folders[1].key
    for high in (800, 720):
        w.resize(1280, high)
        for key, names in ((lake, ["lake0"]), (lake, ["lake0", "lake1"]), ("small", ["road"]), ("junk", ["dark"]), ("bin", []), ("memes", ["joke"])):
            at(w, key, *names)
            for _ in range(4):
                QApplication.processEvents()
            assert (w.width(), w.height()) == (1280, high)
            assert w.page.tree.width() == 196 and w.page.panel.width() == 280
            for x in w.page.findChildren(QPushButton) + w.page.findChildren(QLabel):
                if not x.isVisibleTo(w) or not x.text() or w.page.panel.isAncestorOf(x) and x.parentWidget().objectName() == "clear":
                    continue                                            # inside the part that scrolls
                need = x.heightForWidth(x.width()) if x.hasHeightForWidth() else x.sizeHint().height()
                assert x.height() >= min(need, x.maximumHeight()), (high, key, x.text())
                if isinstance(x, QPushButton) and x.objectName() != "chip" and x not in w.page.tiles.values():
                    assert x.width() >= x.sizeHint().width() - 1, (high, key, x.text(), x.width(), x.sizeHint().width())
                right = x.mapTo(w, x.rect().bottomRight())
                assert right.x() < 1280 and right.y() < high, (high, key, x.text())
