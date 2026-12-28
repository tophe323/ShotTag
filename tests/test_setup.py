"""0.7, Folders and the setup screen: two questions, neither answered for you, the count and the cost on
screen before Scan, and a folder's state that survives closing. Invented photos, no network, no real model."""
import datetime as dt, sqlite3
from pathlib import Path
import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from helpers.media import make_photo, tree_hashes
from shottag import answers, keys, look, proposals as P, scan, score
from test_cloud_look import reply
from test_pipeline import Faces
from test_scores import no_network      # noqa: F401
from test_shell import accept, start    # noqa: F401


@pytest.fixture
def lib(tmp_path):
    for i in range(4):
        make_photo(tmp_path / "Dump" / "2019-07 Lake" / f"p{i}.jpg", w=800, h=600, seed=i)
    return tmp_path / "Dump"


@pytest.fixture
def win(start, monkeypatch):          # noqa: F811
    """A window with a stand-in face model and AI, and a key store of its own."""
    from shottag.ui import MainWindow
    store, sent = {}, []
    monkeypatch.setattr(keys, "get", lambda p: store.get(p, ""))
    monkeypatch.setattr(keys, "set", lambda p, k: store.update({p: k}))
    monkeypatch.setattr(MainWindow, "face_model", lambda self: Faces())
    monkeypatch.setitem(look.TRANSPORTS, "claude", lambda key, model, jpeg: sent.append(key) or reply())
    monkeypatch.setitem(look.NAMERS, "claude", lambda key, model, text: {"name": "River weekend"})

    def new():
        w = start()
        w.store, w.sent = store, sent
        return w
    return new


def until(true, ms=5000):
    """Lets the window live until that is true."""
    for _ in range(ms // 10):
        if true():
            return True
        QTest.qWait(10)
    return bool(true())


def ready(page):
    assert until(lambda: page.listed, 5000)


def setup(w, folder, organize=None, cloud=None):
    w.set_up(folder)
    page = w.setup_page
    ready(page)
    if organize is not None:
        page.organize.choose(organize)
    if cloud is not None:
        page.cloud.choose(cloud)
    return page


def words(page):
    return " ".join(x.text() for x in page.findChildren(QLabel) if x.isVisibleTo(page))


# --- Folders

def test_the_first_screen_has_one_thing_to_do(win):
    w = win()
    page = w.folders_page
    assert w.stack.currentWidget() is page and page.open_button.isVisibleTo(w) and page.open_button.text() == "Open a folder"
    assert not w.recent.isVisibleTo(w)
    assert "Nothing" in words(page)                             # opening changes nothing


def test_a_folder_can_be_dropped_on_the_window(win, lib):
    w = win()
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(lib))])
    w.folders_page.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
    assert w.stack.currentWidget() is w.setup_page and w.setup_page.folder == lib


def test_setting_up_another_folder_shows_that_folder_only(win, lib, tmp_path):
    make_photo(tmp_path / "Other" / "o.jpg", seed=30)
    w = win()
    setup(w, lib, "no", "no").scan_button.click()
    accept(w, 1)
    page = setup(w, tmp_path / "Other", "no", "no")
    assert not w.strip.isVisibleTo(w) and not w.footer.isVisibleTo(w) and page.path.isVisibleTo(w)
    w.strip.setup.emit()                                        # back to the open one: its strip, and its path once
    ready(page)
    assert w.strip.isVisibleTo(w) and w.footer.isVisibleTo(w) and not page.path.isVisibleTo(w)
    w.go(w.PHOTOS)
    assert w.strip.isVisibleTo(w) and w.staged_count() == 1


def test_there_is_one_door_to_cloud_ai(win, lib):
    w = win()
    setup(w, lib, "no", "no").scan_button.click()
    w.strip.items["ai"].click()
    ready(w.setup_page)
    assert w.stack.currentWidget() is w.setup_page and w.setup_page.cloud.value() == "yes" and w.sent == []


# --- the two questions

def test_neither_question_is_answered_for_you(win, lib):
    w = win()
    page = setup(w, lib)
    assert page.organize.value() is None and page.cloud.value() is None
    assert not page.scan_button.isEnabled() and page.missing.text() == "Answer question 1 and question 2 to go on."
    assert "4 photos" in page.counts.text()
    page.organize.choose("no")
    assert page.missing.text() == "Answer question 2 to go on."
    page.cloud.choose("no")
    assert page.scan_button.isEnabled() and "Nothing in your files changes" in words(page)
    assert w.root is None                                       # nothing is read before Scan


def test_the_count_the_cost_and_the_faces_are_on_screen_before_a_key_is_needed(win, lib):
    w = win()
    page = setup(w, lib, "no", "yes")
    text = words(page)
    assert "4 photos will be sent to Claude" in text and "under $0.01" in text
    assert "faces visible" in text and "never leave this PC" in text and "Videos are not sent" in text
    assert page.key.isVisibleTo(page) and not page.scan_button.isEnabled() and "key" in page.missing.text()
    page.key.setText("typed")
    assert page.scan_button.isEnabled()
    page.cloud.choose("no")
    assert "sent to Claude" not in words(page) and not page.key.isVisibleTo(page)


def test_yes_to_albums_needs_a_library_and_shows_an_example(win, lib, tmp_path):
    w = win()
    page = setup(w, lib, "yes", "no")
    assert not page.scan_button.isEnabled() and "library" in page.missing.text()
    (tmp_path / "Pictures" / "2024" / "2024-11-05 - Porto").mkdir(parents=True)
    page.use_library(tmp_path / "Pictures")
    assert page.scan_button.isEnabled() and w.settings["pictures_root"] == str(tmp_path / "Pictures")
    assert str(Path("2026", "2026-05-12 - Lake")) in page.names.currentText()
    n = page.names.count()
    assert n >= 3 and len({page.names.itemText(i) for i in range(n)}) == n
    assert not any("{" in page.names.itemText(i) for i in range(n))                          # examples, no codes


def test_scan_without_cloud_ai_sends_nothing_and_opens_the_photos(win, lib):
    w = win()
    before = tree_hashes(lib)
    setup(w, lib, "no", "no").scan_button.click()
    assert w.root == lib and w.stack.currentIndex() == w.PHOTOS and w.sent == [] and w.busy is None
    assert w.strip.texts() == ["Read 4", "Faces 4", "Cloud AI not run", "Nothing staged"]
    assert len([p for p in w.proposals if p.field == P.DATE]) == 4
    assert tree_hashes(lib) == before


def test_scan_with_cloud_ai_sends_what_was_announced(win, lib):
    w = win()
    page = setup(w, lib, "no", "yes")
    page.key.setText(" typed ")
    before = tree_hashes(lib)
    page.scan_button.click()
    assert w.sent == ["typed"] * 4 and w.store == {"claude": "typed"}
    assert "Cloud AI 4" in w.strip.texts() and tree_hashes(lib) == before
    assert {p.new["score"] for p in w.proposals if p.field == P.SCORE} == {68}
    assert {p.status for p in w.proposals} == {"pending"}                                    # the AI only suggests
    assert w.run_search("dusk")
    page = setup(w, lib, "no", "yes")                                                        # asked again: nothing left to send
    assert "already" in words(page) and "$" not in words(page) and not page.key.isVisibleTo(page)
    page.scan_button.click()
    assert len(w.sent) == 4


def test_yes_and_yes_ends_on_named_albums(win, tmp_path):
    cam = tmp_path / "Camera"
    for d in range(6):
        make_photo(cam / f"h{d}.jpg", date=f"2024:10:0{d + 1} 18:00:00", gps=(50.70, 4.60), seed=d)
    for k in range(18):
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(minutes=40 * k)
        make_photo(cam / f"t{k:02}.jpg", date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=(41.15, -8.61), seed=50 + k)
    (tmp_path / "Pictures").mkdir()
    w = win()
    w.store["claude"] = "k"
    page = setup(w, cam, "yes", "yes")
    page.use_library(tmp_path / "Pictures")
    before = tree_hashes(tmp_path / "Camera")
    page.scan_button.click()
    page, folders = w.pages[w.PHOTOS - 1], w.pages[w.PHOTOS - 1].tree.folders
    assert w.stack.currentIndex() == w.PHOTOS and page.folder == folders[1].key          # on the first suggested album
    assert "River weekend" in folders[1].name and folders[1].sign == "?" and folders[1].count == 18
    assert w.root == cam and tree_hashes(cam) == before and w.staged_count() == 0
    page.use()
    assert w.staged.text() == "18 staged: 18 moves. Your files have not changed." and tree_hashes(cam) == before
    done = w.write_accepted(confirm=lambda d: True)
    moved = sorted((tmp_path / "Pictures").rglob("*.jpg"))
    assert len(moved) == 18 and done
    store = answers.Answers()
    assert all(store.get(p)["description"] for p in moved)                                   # what was paid for followed them
    store.close()
    assert not any(i.path.name.startswith("t") for i in w.items)


def test_photos_scored_by_an_older_version_are_offered_apart_with_their_cost(win, lib):
    w = win()
    w.store["claude"] = "k"
    ps = scan.list_media(lib)
    for p in ps[:3]:
        w.answers.put(p, dict(score=score.from_answer(reply(), score.HAIKU), words=[], ideas=[]))
    page = setup(w, lib, "no", "yes")
    assert "1 photo will be sent" in words(page)
    assert page.again.isVisibleTo(page) and "3 photos" in page.again.text() and "$" in page.again.text()
    assert not page.again.isChecked()
    page.again.setChecked(True)
    assert "4 photos will be sent" in words(page)
    page.scan_button.click()
    assert len(w.sent) == 4


def test_a_key_is_checked_without_sending_a_photo(win, lib, monkeypatch):
    w = win()
    page = setup(w, lib, "no", "yes")
    said = iter(["The key was refused.", ""])
    monkeypatch.setattr(look, "check_key", lambda provider, key: next(said))
    page.key.setText("typed")
    page.check_button.click()
    assert until(lambda: "refused" in page.key_state.text(), 3000) and w.store == {}
    page.check_button.click()
    assert until(lambda: "works" in page.key_state.text(), 3000) and w.store == {"claude": "typed"}
    assert w.sent == []


# --- Stop, and coming back

def test_stop_is_remembered_and_said_everywhere(win, lib):
    w = win()
    w.store["claude"] = "k"
    page = setup(w, lib, "no", "yes")

    def call(key, model, jpeg):
        w.sent.append(key)
        w.busy._stopped = True                  # as Stop does; its button belongs to the window's thread
        return reply()
    look.TRANSPORTS["claude"] = call
    page.scan_button.click()
    n = len(w.sent)
    assert w.busy is None and 1 <= n <= 4
    look.TRANSPORTS["claude"] = lambda key, *a: w.sent.append(key) or reply()
    if n < 4:
        assert f"Cloud AI stopped at {n}" in w.strip.texts()
    w.close()
    w = win()
    state = w.recent.lines()[0][1]
    assert "Scanned · 4 photos" in state and (n == 4 or f"Cloud AI stopped at {n}" in state)
    w.recent.buttons[0].click()
    assert w.root == lib and w.stack.currentIndex() == w.PHOTOS and len(w.sent) == n        # going on sends nothing by itself


def test_a_scan_cannot_be_stopped_halfway_and_called_complete(win, lib, monkeypatch):
    from shottag import config
    monkeypatch.setattr(config, "SCAN_CHUNK", 2)
    w = win()
    page = setup(w, lib, "no", "no")
    real = scan.read_items

    def read(*a, **k):
        out = real(*a, **k)
        w.busy._stopped = True
        return out
    monkeypatch.setattr(scan, "read_items", read)
    page.scan_button.click()
    assert w.strip.texts()[0] == "Read 2, stopped"
    assert w.workspace.folders()[0]["whole"] is False


def test_continue_reads_only_what_changed_and_keeps_your_answers(win, lib, monkeypatch):
    w = win()
    setup(w, lib, "no", "no").scan_button.click()
    accept(w, 2)
    w.close()
    w = win()
    assert w.recent.lines()[0][1] == "Scanned · 4 photos · 2 staged" and w.recent.buttons[0].text() == "Continue"
    make_photo(lib / "2019-07 Lake" / "new.jpg", seed=60)
    read, real = [], scan.read_items
    monkeypatch.setattr(scan, "read_items", lambda paths, *a, **k: read.extend(Path(p).name for p in paths) or real(paths, *a, **k))
    w.recent.buttons[0].click()
    assert read == ["new.jpg"] and w.staged_count() == 2 and len(w.items) == 5
    assert "Faces 5" in w.strip.texts()                         # the new photo is searched too


def test_a_file_just_written_is_read_again(win, lib):
    """Written with the same size and time, a file would pass for the one read before."""
    w = win()
    setup(w, lib, "no", "no").scan_button.click()
    accept(w)
    w.write_accepted(confirm=lambda d: True)
    w.reopen(lib)
    assert all(i.date for i in w.items) and not [p for p in w.proposals if p.field == P.DATE]


def test_opening_a_folder_already_set_up_goes_straight_on(win, lib):
    w = win()
    setup(w, lib, "no", "no").scan_button.click()
    w.go(w.FOLDERS)
    w.open_folder(lib)
    assert w.stack.currentIndex() == w.PHOTOS
    w.strip.setup_button.click()                                # change your mind: the answers you gave, ready to change
    ready(w.setup_page)
    assert w.setup_page.organize.value() == "no" and w.setup_page.cloud.value() == "no"


def test_cloud_ai_can_be_added_later_from_folders_or_the_strip(win, lib):
    w = win()
    setup(w, lib, "no", "no").scan_button.click()
    w.go(w.FOLDERS)
    assert "Cloud AI has not been run" in words(w.recent)
    w.recent.add_buttons[0].click()
    ready(w.setup_page)
    assert w.stack.currentWidget() is w.setup_page and w.setup_page.cloud.value() == "yes" and w.sent == []
    w.go(w.PHOTOS)
    w.strip.items["ai"].click()
    assert w.stack.currentWidget() is w.setup_page and w.sent == []


def test_a_workspace_from_the_first_step_of_0_7_still_opens(win, lib, own_data_folder):
    db = sqlite3.connect(own_data_folder / "workspace.sqlite")
    db.executescript("CREATE TABLE folders (root TEXT PRIMARY KEY, shown TEXT, opened TEXT, photos INTEGER, videos INTEGER, whole INTEGER);"
                     "CREATE TABLE answers (root TEXT, path TEXT, field TEXT, person TEXT, status TEXT, stamp TEXT, value TEXT, "
                     "PRIMARY KEY (root, path, field, person));")
    db.execute("INSERT INTO folders VALUES (?,?,?,4,0,1)", (str(lib).lower(), str(lib), "2026-12-27T10:00:00"))
    db.commit()
    db.close()
    w = win()
    assert w.recent.lines()[0] == (str(lib), "Scanned · 4 photos · nothing staged")
    w.recent.buttons[0].click()
    assert w.root == lib and len(w.items) == 4


def test_an_empty_folder_says_so(win, tmp_path):
    (tmp_path / "Empty").mkdir()
    w = win()
    page = setup(w, tmp_path / "Empty", "no", "no")
    assert not page.scan_button.isEnabled() and "No photo or video" in page.missing.text()


@pytest.mark.parametrize("already_open", [False, True])
def test_setup_fits_1280_by_800_with_everything_on_it(win, lib, tmp_path, already_open):
    from PySide6.QtGui import QFontDatabase
    for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}")
    w = win()
    w.settings["pictures_root"] = str(tmp_path)
    page = setup(w, lib, "yes", "yes")
    if already_open:                                            # with its strip above and the apply bar under it
        w.root = lib
        w.go(w.SETUP)
    page._scored = [page._new.pop()]                            # everything the screen can say at once
    page.key.setText("typed")
    page.key_state.setText("This key works. It is kept in Windows Credential Manager.")
    page.refresh()
    for h in (800, 720):
        w.resize(1280, h)
        for _ in range(20):
            QApplication.processEvents()
        for x in page.findChildren(QLabel) + [page.key, page.check_button, page.again, page.names]:
            if x.isVisibleTo(page) and x.text() if isinstance(x, QLabel) else x.isVisibleTo(page):
                need = x.heightForWidth(x.width()) if x.hasHeightForWidth() else x.sizeHint().height()
                assert x.height() >= need, (h, x.metaObject().className(), x.height(), need)
        assert (w.width(), w.height()) == (1280, h)
        for x in (page.scan_button, page.key, page.get_key):
            r = x.rect().translated(x.mapTo(w, x.rect().topLeft()))
            assert x.isVisibleTo(w) and r.right() <= 1280 and r.bottom() <= h, x


def test_undo_does_not_lose_what_was_paid_for(win, lib, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    w = win()
    w.store["claude"] = "k"
    setup(w, lib, "no", "yes").scan_button.click()
    for p in w.proposals:
        p.status = "accepted" if p.field == P.SCORE else "rejected"
    w.write_accepted(confirm=lambda d: True)
    w.reopen(lib)
    assert all(i.score and "look-1" in i.done for i in w.items) and not [p for p in w.proposals if p.field == P.SCORE]
    w.go(w.JOURNAL)
    w.journal_page.undo()
    w.reopen(lib)
    assert not any(i.score for i in w.items) and len([p for p in w.proposals if p.field == P.SCORE]) == 4
    page = setup(w, lib, "no", "yes")
    assert "Nothing to send" in words(page) and len(w.sent) == 4


def dump_with_an_album(tmp_path):
    """18 photos of a day out and 3 loose ones."""
    cam = tmp_path / "Camera"
    for d in range(6):
        make_photo(cam / f"h{d}.jpg", date=f"2024:10:0{d + 1} 18:00:00", gps=(50.70, 4.60), seed=d)
    for k in range(18):
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(minutes=40 * k)
        make_photo(cam / f"t{k:02}.jpg", date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=(41.15, -8.61), seed=50 + k)
    (tmp_path / "Pictures").mkdir()
    return cam


def test_albums_and_bin_are_there_after_closing(win, tmp_path):
    cam = dump_with_an_album(tmp_path)
    w = win()
    w.settings["pictures_root"] = str(tmp_path / "Pictures")
    setup(w, cam, "yes", "no").scan_button.click()
    page = w.pages[w.PHOTOS - 1]
    key = page.folder
    w.session.rename(key, "River")
    page.use()
    page.open("small")
    page.select(page.shown()[0])
    page.bin()
    assert w.staged_count() == 19
    w.close()
    w = win()
    assert w.recent.lines()[0][1].endswith("19 staged")
    w.recent.buttons[0].click()
    page = w.pages[w.PHOTOS - 1]
    assert w.staged_count() == 19 and "River" in page.tree.folders[1].name and page.tree.folders[1].sign == "✓"
    w.reopen(cam)                                               # read again while it is open: nothing is lost either
    assert w.staged_count() == 19
