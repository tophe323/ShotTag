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
