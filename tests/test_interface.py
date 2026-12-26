"""The interface, driven like a user would: 500 proposals in one folder validated in at most
3 actions, the dry run shown before anything is written, every page in each language."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QTableWidget
from helpers.media import make_photo, tree_hashes
from shottag import i18n


@pytest.fixture(scope="module")
def big_folder(tmp_path_factory):
    lib = tmp_path_factory.mktemp("ui") / "lib"
    for i in range(500):
        make_photo(lib / "2019-07 Corse" / f"IMG_{i:04d}.jpg", w=16, h=12, seed=i)   # no date: 500 proposals
    for i in range(3):
        make_photo(lib / "2020-01 Ski" / f"IMG_{i:04d}.jpg", w=16, h=12, date="2005:01:01 10:00:00", seed=i)
    return lib


@pytest.fixture
def window(qapp_instance):
    from shottag.ui import MainWindow
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)     # the tests read English labels
    w.show()
    QTest.qWaitForWindowExposed(w)
    yield w
    w.close()
    i18n.set_language("en")


class Actions:
    """Counts what the user does: each click or key press is one action."""

    def __init__(self):
        self.n = 0

    def click_item(self, lst, row):
        self.n += 1
        rect = lst.visualItemRect(lst.item(row))
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())

    def key(self, widget, key, mod=Qt.NoModifier):
        self.n += 1
        QTest.keyClick(widget, key, mod)


def test_500_proposals_in_one_folder_in_at_most_3_actions(window, big_folder):
    window.load_folder(big_folder, show_progress=False)
    window.go(1)                                  # Next: the dates (reading stays on step 1)
    page = window.pages[0]
    assert len([p for p in window.proposals if p.field == "date"]) == 503
    act = Actions()
    corse = [i for i in range(page.groups.count()) if "Corse" in page.groups.item(i).text()][0]
    act.click_item(page.groups, corse)
    act.key(page.groups, Qt.Key_A, Qt.ShiftModifier)
    corse_props = [p for p in window.proposals if p.group.endswith("2019-07 Corse")]
    assert len(corse_props) == 500
    assert all(p.status == "accepted" for p in corse_props)
    assert act.n <= 3
    # the other folder is untouched
    assert all(p.status == "pending" for p in window.proposals if p.group.endswith("Ski"))


def test_keys_accept_reject_and_next_group(window, big_folder):
    window.load_folder(big_folder, show_progress=False)
    window.go(1)                                  # Next: the dates (reading stays on step 1)
    page = window.pages[0]
    ski = [i for i in range(page.groups.count()) if "Ski" in page.groups.item(i).text()][0]
    act = Actions()
    act.click_item(page.groups, ski)
    page.table.setFocus()
    act.key(page.table, Qt.Key_A)            # first row accepted, moves to the second
    act.key(page.table, Qt.Key_R)            # second rejected
    rows = page.model.rows
    assert [p.status for p in rows] == ["accepted", "rejected", "pending"]
    act.key(page.table, Qt.Key_N)
    assert "Corse" in page.groups.currentItem().text()


def test_nothing_written_without_confirmation_then_written(window, big_folder, tmp_path):
    lib = tmp_path / "lib"
    for i in range(3):
        make_photo(lib / "2018-06-02 Mariage" / f"p{i}.jpg", seed=i)
    window.settings["mode"] = "sidecar"
    window.load_folder(lib, show_progress=False)
    window.go(1)                                  # Next: the dates (reading stays on step 1)
    for p in window.proposals:
        p.status = "accepted"
    before = tree_hashes(lib)
    seen = {}

    def cancel(dlg):
        seen["rows"] = dlg.findChild(QTableWidget, "dryrun").rowCount()
        seen["text"] = dlg.write_button.text()
        return False

    assert window.write_accepted(confirm=cancel) is None
    assert tree_hashes(lib) == before
    assert seen["text"] == "Write 3 files" and seen["rows"] == 3
    batch = window.write_accepted(confirm=lambda dlg: True)
    assert batch
    after = tree_hashes(lib)
    assert all(after[k] == v for k, v in before.items())
    assert sum(k.endswith(".xmp") for k in after) == 3
    assert all(p.status == "written" for p in window.proposals)
    window.journal_page.reload()
    assert window.journal_page.table.rowCount() == 1


@pytest.mark.parametrize("code", list(i18n.LANGUAGES))
def test_every_page_in_each_language(window, big_folder, code):
    window.load_folder(big_folder, show_progress=False)
    window.go(1)                                  # Next: the dates (reading stays on step 1)
    idx = list(i18n.LANGUAGES).index(code)
    window.lang_box.setCurrentIndex(idx)
    assert i18n.language() == code
    texts = window.page_titles()       # the steps in the left pane, as shown
    if code == "fr":
        assert texts[1] == "Dates" and texts[3] == "Personnes"
        assert window.pages[0].buttons["accept"].text() == "Accepter (A)"
    if code == "nl":
        assert texts[1] == "Datums"
    window.lang_box.setCurrentIndex(0)


def test_journal_page_undoes_from_the_copy_when_the_main_journal_is_lost(qapp_instance, tmp_path):
    from shottag.ui import MainWindow
    from shottag import tools
    lib = tmp_path / "lib"
    for i in range(2):
        make_photo(lib / "2018-06-02 Mariage" / f"p{i}.jpg", seed=i)
    before = tree_hashes(lib)
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.settings["mode"] = "infile"
    w.load_folder(lib, show_progress=False)
    w.go(1)                                  # Next: the dates (reading stays on step 1)
    for p in w.proposals:
        p.status = "accepted"
    assert w.write_accepted(confirm=lambda dlg: True)
    w.close()
    w._journal.close()
    (tools.app_data() / "journal.sqlite").unlink()          # the journal on C: is lost
    w2 = MainWindow()
    w2.lang_box.setCurrentIndex(0)
    w2.load_folder(lib, show_progress=False)
    w2.go(1)                                  # Next: the dates (reading stays on step 1)
    page = w2.journal_page
    page.reload()
    assert page.table.rowCount() == 1
    assert "journal copy beside the photos" in page.table.item(0, 2).text()
    page.table.setCurrentCell(0, 0)
    from PySide6.QtWidgets import QMessageBox
    import pytest as _pytest
    mp = _pytest.MonkeyPatch()
    mp.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    mp.setattr(QMessageBox, "information", lambda *a, **k: None)
    try:
        page.undo()
    finally:
        mp.undo()
    after = tree_hashes(lib)
    assert {k: v for k, v in after.items() if not k.startswith(".shottag")} == before
    w2.close()
    i18n.set_language("en")


def test_settings_detect_the_layout_preview_it_and_save_it(window, tmp_path):
    from shottag import library, settings as S
    root = tmp_path / "Pictures"
    for n in ("2023-01-12 au 14 - Ski", "2023-01-31 au 02-04 - Salon", "2023-03-29 - Fête"):
        (root / "2023" / n).mkdir(parents=True)
    card = window.settings_page.library
    card.edits["pictures_root"].setText(str(root))
    found = card.detect()
    assert found.albums == 3 and found.matched == 3
    assert card.edits["same_month"].text() == "{YYYY}-{MM}-{DD} au {DD2}"
    assert "2025\\2025-01-12 au 14 - Event name" in card.preview.text()
    card.edits["same_month"].setText("{YYYY}-{MM}-{DD} → {DD2}")          # live preview follows every key press
    assert "2025\\2025-01-12 → 14 - Event name" in card.preview.text()
    window.settings_page.save()
    saved = S.load()
    assert saved["pictures_root"] == str(root)
    assert library.Layout.from_dict(saved["layout"]).same_month == "{YYYY}-{MM}-{DD} → {DD2}"


def test_a_cloud_data_folder_needs_a_yes(qapp_instance, tmp_path):
    from shottag.ui import DataFolderDialog
    dlg = DataFolderDialog(None, tmp_path / "Documents" / "ShotTag")
    assert dlg.ok.isEnabled() and not dlg.warning.isVisibleTo(dlg)
    dlg.path.setText(r"D:\Google Drive\ShotTag")
    assert not dlg.ok.isEnabled() and dlg.warning.isVisibleTo(dlg)
    assert "Google Drive" in dlg.warning.text()
    dlg.accept_cloud.setChecked(True)
    assert dlg.ok.isEnabled()


def test_sort_my_pictures_through_the_interface(qapp_instance, tmp_path):
    """Start page -> Sort my pictures -> folder read -> album renamed by typing -> moved after the
    dry run -> undone from the journal page, every byte back."""
    import datetime as dt
    from PySide6.QtWidgets import QMessageBox
    from shottag.ui import MainWindow
    cam = tmp_path / "Camera"
    for d in range(8):
        t = dt.datetime(2024, 10, 1 + d, 18)
        make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=(50.70, 4.60), seed=d)
    for k in range(18):
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(minutes=40 * k)
        make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=(41.15, -8.61),
                   seed=50 + k)
    root = tmp_path / "Pictures"
    root.mkdir()
    before = {k: v for k, v in tree_hashes(tmp_path).items() if k.startswith(("Camera", "Pictures"))}
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.settings["pictures_root"] = str(root)
    w.settings["mode"] = "infile"
    w.show()
    QTest.mouseClick(w.choice_buttons["sort"], Qt.LeftButton)              # 1 click on the start page
    assert w.stack.currentIndex() == w.SORT and w.page_titles()[1] == "Albums"
    w.start_sorting(cam, show_progress=False)
    page = w.sort_pages[1]
    w.go(w.SORT + 1)
    assert page.albums.count() == 1
    page.name.setFocus()
    page.name.selectAll()
    QTest.keyClicks(page.name, "Porto")
    assert "2024-11-05 - Porto" in page.where.text()
    assert w.sorting_pending() == 0
    seen = {}

    def look(dlg):
        seen["rows"] = dlg.findChild(QTableWidget, "move_dryrun").rowCount()
        return True
    done = w.apply_sorting(confirm=look, confirm_delete=lambda text: False)
    assert seen["rows"] == 18 and done
    album = root / "2024" / "2024-11-05 - Porto"
    assert len(list(album.glob("*.jpg"))) == 18
    assert w.sort_pages[-1].improve.isVisibleTo(w.sort_pages[-1])       # the last step: Move
    jp = w.journal_page
    jp.reload()
    mp = pytest.MonkeyPatch()
    mp.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    mp.setattr(QMessageBox, "information", lambda *a, **k: None)
    try:
        for r in range(jp.table.rowCount()):        # newest first: the album names, then the moves
            jp.table.setCurrentCell(0 if r == 0 else r, 0)
            jp.undo()
    finally:
        mp.undo()
    after = {k: v for k, v in tree_hashes(tmp_path).items() if k.startswith(("Camera", "Pictures")) and ".shottag" not in k}
    assert after == before
    w.close()
    i18n.set_language("en")


def test_reading_stays_on_step_one_and_empty_steps_say_why(window, tmp_path):
    """After reading, the summary stays in front (Next goes on). A step with nothing to propose
    says why instead of showing an empty table; a group with nothing left to review leaves the list."""
    lib = tmp_path / "lib"
    make_photo(lib / "2019-07 Corse" / "IMG_0001.jpg", w=16, h=12)                       # no date
    make_photo(lib / "Divers" / "IMG_0002.jpg", w=16, h=12, date="2019:07:03 10:00:00")
    window.load_folder(lib, show_progress=False)
    assert window.stack.currentIndex() == window.READ
    people = window.pages[2]
    assert people.empty.isVisibleTo(people) and "No one to propose yet" in people.empty.text()
    assert not people._split.isVisibleTo(people)
    dates = window.pages[0]
    assert not dates.empty.isVisibleTo(dates) and dates.groups.count() == 1
    for p in window.proposals:
        if p.field == "date":
            p.status = "accepted"
    window.go(2)
    window.go(1)
    assert dates.groups.count() == 0 and "No date to propose" in dates.empty.text()
