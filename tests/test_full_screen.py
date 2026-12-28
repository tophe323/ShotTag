"""The button on the photo at the right: full screen, and back. And an ignored person who comes back."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shottag.photosui import Large
from test_people_page import ids, segoe, win  # noqa: F401
from test_shell import start  # noqa: F401


def viewer(w):
    QApplication.processEvents()
    return next((x for x in w.findChildren(Large) if x.isVisible()), None)


def test_the_button_on_the_photo_opens_it_full_screen(win):  # noqa: F811
    for page, at in ((win.confirm, win.CONFIRM), (win.pages[win.PHOTOS - 1], win.PHOTOS)):
        win.go(at)
        QApplication.processEvents()
        b = page.picture.corner
        assert b.isVisible() and b.accessibleName().startswith("Full screen")
        assert page.picture.rect().contains(b.geometry())
        QTest.mouseClick(b, Qt.LeftButton)
        v = viewer(win)
        assert v and v.isFullScreen() and v.picture.corner.isVisible()
        QTest.mouseClick(v.picture.corner, Qt.LeftButton)
        assert viewer(win) is None


def test_the_keys_work_in_full_screen(win):  # noqa: F811
    """Pressed where the keyboard really is: the cross must not keep them."""
    page = win.pages[win.PHOTOS - 1]
    win.go(win.PHOTOS)
    first = page.current()
    page.picture.corner.click()
    v = viewer(win)
    press = lambda key: (QTest.keyClick(v.focusWidget() or v, key), QApplication.processEvents())
    press(Qt.Key_Right)
    assert viewer(win) is v and page.current() != first
    press(Qt.Key_Left)
    assert page.current() == first
    press(Qt.Key_Escape)
    assert viewer(win) is None


def test_an_ignored_person_is_one_click_away_above_the_list(win):  # noqa: F811
    n = win.names
    someone = ids(n.rows)[0]
    n.ignore_button.click()
    assert someone not in ids(n.rows) and n.ignored_button.isVisible()
    assert n.ignored_button.mapTo(n, n.ignored_button.rect().topLeft()).y() < n.grid.mapTo(n, n.grid.rect().topLeft()).y()
    n.ignored_button.click()
    assert someone in ids(n.rows) and n.ignore_button.text() == "Stop ignoring" and "Stop ignoring" in n.about.text()
    n.ignore_button.click()
    assert someone in ids(n.rows) and not n.ignored_button.isVisible()
