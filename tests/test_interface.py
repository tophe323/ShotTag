"""The interface, driven like a user would: 500 proposals in one folder validated in at most
3 actions, the dry run shown before anything is written, every page in English."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QTableWidget
from helpers.media import make_photo, tree_hashes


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
    w.show()
    QTest.qWaitForWindowExposed(w)
    yield w
    w.close()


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


def folders_of(page):
    return [page.folder_box.itemData(i) for i in range(page.folder_box.count())]


def test_500_proposals_in_one_folder_in_at_most_3_actions(window, big_folder):
    window.load_folder(big_folder, show_progress=False)
    window.go(1)
    page = window.pages[0]
    assert len([p for p in window.proposals if p.field == "date"]) == 503
    act = Actions()
    asked = []
    page.ask = lambda title, text: asked.append(text) or True
    page.folder_box.choose(next(g for g in folders_of(page) if "Corse" in g))
    act.n += 2                                    # open the list of folders, choose one
    act.key(page.grid, Qt.Key_A, Qt.ShiftModifier)
    assert len(asked) == 1 and "500" in asked[0]  # and one yes, to a question with the count
    corse_props = [p for p in window.proposals if p.group.endswith("2019-07 Corse")]
    assert len(corse_props) == 500
    assert all(p.status == "accepted" for p in corse_props)
    assert act.n <= 3
    # the other folder is untouched
    assert all(p.status == "pending" for p in window.proposals if p.group.endswith("Ski"))


def test_keys_accept_reject_and_next_group(window, big_folder):
    window.load_folder(big_folder, show_progress=False)
    window.go(1)
    page = window.pages[0]
    page.folder_box.choose(next(g for g in folders_of(page) if "Ski" in g))
    act = Actions()
    page.grid.setFocus()
    act.key(page.grid, Qt.Key_A)             # first row accepted, moves to the second
    act.key(page.grid, Qt.Key_R)             # second rejected
    assert [p.status for p in page.rows] == ["accepted", "rejected", "pending"]
    page.select(page.rows[0])
    act.key(page.grid, Qt.Key_N)             # to the next one that waits
    assert page.current() is page.rows[2]


def test_nothing_written_without_confirmation_then_written(window, big_folder, tmp_path):
    lib = tmp_path / "lib"
    for i in range(3):
        make_photo(lib / "2018-06-02 Mariage" / f"p{i}.jpg", seed=i)
    window.settings["mode"] = "sidecar"
    window.load_folder(lib, show_progress=False)
    window.go(1)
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
    assert seen["text"] == "Apply 3 changes" and seen["rows"] == 3
    batch = window.write_accepted(confirm=lambda dlg: True)
    assert batch
    after = tree_hashes(lib)
    assert all(after[k] == v for k, v in before.items())
    assert sum(k.endswith(".xmp") for k in after) == 3
    assert all(p.status == "written" for p in window.proposals)
    window.journal_page.reload()
    assert len(window.journal_page.rows) == 1


def test_every_page_opens_and_speaks_english(window, big_folder):
    """French and Dutch are gone, also for someone who used them."""
    from PySide6.QtWidgets import QAbstractButton, QLabel
    window.load_folder(big_folder, show_progress=False)
    window.set_up(big_folder)
    for n in range(window.stack.count()):
        window.go(n)
        page = window.stack.currentWidget()
        texts = [x.text() for kind in (QLabel, QAbstractButton) for x in page.findChildren(kind) if x.isVisibleTo(page) and x.text()]
        assert window.stack.currentIndex() == n and texts, n
        assert not [x for x in texts if set(x.lower().split()) & {"les", "vos", "une", "het", "een", "dossier", "bestanden"}], n


def test_journal_page_undoes_from_the_copy_when_the_main_journal_is_lost(qapp_instance, tmp_path):
    from shottag.ui import MainWindow
    from shottag import tools
    lib = tmp_path / "lib"
    for i in range(2):
        make_photo(lib / "2018-06-02 Mariage" / f"p{i}.jpg", seed=i)
    before = tree_hashes(lib)
    w = MainWindow()
    w.settings["mode"] = "infile"
    w.load_folder(lib, show_progress=False)
    w.go(1)
    for p in w.proposals:
        p.status = "accepted"
    assert w.write_accepted(confirm=lambda dlg: True)
    w.close()
    w._journal.close()
    (tools.app_data() / "journal.sqlite").unlink()          # the journal on C: is lost
    w2 = MainWindow()
    w2.load_folder(lib, show_progress=False)
    w2.go(1)
    page = w2.journal_page
    page.reload()
    assert len(page.rows) == 1
    assert "copy of the journal kept beside the photos" in page.source.text()
    page.ask = lambda *a: True
    page.undo()
    after = tree_hashes(lib)
    assert {k: v for k, v in after.items() if not k.startswith(".shottag")} == before
    w2.close()


def test_settings_detect_the_layout_preview_it_and_keep_it(window, tmp_path):
    """The names of the folders already there are the first example, and an own pattern shows what it gives."""
    from shottag import library, settings as S
    root = tmp_path / "Pictures"
    for n in ("2023-01-12 au 14 - Ski", "2023-01-31 au 02-04 - Salon", "2023-03-29 - Fête"):
        (root / "2023" / n).mkdir(parents=True)
    found = library.detect(root)
    assert found.albums == 3 and found.matched == 3
    page = window.settings_page
    page.ask_folder = lambda *a: str(root)
    page.root.choose_button.click()
    assert page.names.itemData(0)["same_month"] == "{YYYY}-{MM}-{DD} au {DD2}"
    page.names.setCurrentIndex(1)
    page.names.setCurrentIndex(page.names.count() - 1)
    page.edits["path"].setText("{YYYY}\\{range} - {name}")
    page.edits["same_month"].setText("{YYYY}-{MM}-{DD} → {DD2}")
    page.edits["same_month"].editingFinished.emit()
    assert "2025\\2025-01-12 → 14 - Lake week" in page.preview.text()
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


def test_reading_ends_on_the_photos_and_empty_pages_say_why(window, tmp_path):
    """A page with nothing to propose says why instead of showing an empty table; a folder with nothing left to
    review leaves the list."""
    lib = tmp_path / "lib"
    make_photo(lib / "2019-07 Corse" / "IMG_0001.jpg", w=16, h=12)                       # no date
    make_photo(lib / "Divers" / "IMG_0002.jpg", w=16, h=12, date="2019:07:03 10:00:00")
    window.load_folder(lib, show_progress=False)
    assert window.stack.currentIndex() == window.PHOTOS
    people = window.pages[2]
    assert people.empty.isVisibleTo(people) and "No match to confirm" in people.empty.text()
    assert not people.grid.isVisibleTo(people)
    dates = window.pages[0]
    assert not dates.empty.isVisibleTo(dates) and len(dates.rows) == 1
    for p in window.proposals:
        if p.field == "date":
            p.status = "accepted"
    window.go(2)
    window.go(1)
    assert not dates.rows and dates.empty.isVisibleTo(dates) and "Every date is checked: 1 accepted" in dates.empty.text()
