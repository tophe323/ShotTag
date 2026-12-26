"""The ORB look: its colours in light and dark, one place for them, and the Auto / Light / Dark switch."""
import json, re
from pathlib import Path
import pytest
from shottag import i18n, settings, theme


def light_of(colour):
    n = int(colour.lstrip("#"), 16)
    ch = [((n >> s) & 255) / 255 for s in (16, 8, 0)]
    ch = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in ch]
    return .2126 * ch[0] + .7152 * ch[1] + .0722 * ch[2]


def contrast(a, b):
    hi, lo = sorted((light_of(a), light_of(b)), reverse=True)
    return (hi + .05) / (lo + .05)


@pytest.fixture
def window(qapp_instance, monkeypatch):
    from shottag.ui import MainWindow
    monkeypatch.setattr(theme, "windows_is_dark", lambda: False)
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    yield w
    w.close()
    theme.apply_theme(qapp_instance, "light")
    i18n.set_language("en")


def test_both_looks_name_the_same_colours_and_the_style_uses_no_other():
    assert theme.LIGHT.keys() == theme.DARK.keys()
    assert set(re.findall(r"@([a-z_0-9]+)", theme.STYLE)) <= theme.LIGHT.keys()
    assert not re.search(r"#[0-9a-fA-F]{6}", theme.STYLE)
    for mode in ("light", "dark"):
        theme.use(mode)
        assert "@" not in theme.stylesheet()
    theme.use("light")


@pytest.mark.parametrize("look", [theme.LIGHT, theme.DARK], ids=["light", "dark"])
def test_text_is_readable_in_both_looks(look):
    for text, back in (("text", "page"), ("text", "card"), ("hint", "page"), ("hint", "card"), ("accent", "button"),
                       ("accent", "button_hover"), ("on_solid", "solid"), ("on_solid", "danger"), ("bad", "page"), ("bad", "card"),
                       ("good", "card"), ("nav_text", "nav"), ("nav_hint", "nav"), ("nav_group", "nav"), ("on_solid", "nav_on"),
                       ("chip_text", "chip"), ("hint", "button"), ("text", "selected"), ("text", "field"), ("hint", "field"),
                       ("text", "segment"), ("text", "button")):
        assert contrast(look[text], look[back]) >= 4.5, (text, back)
    for back, fore in theme.PILLS.values():
        assert contrast(look[back], look[fore]) >= 4.5, (back, fore)


def test_the_values_are_the_orb_s():
    assert (theme.LIGHT["page"], theme.LIGHT["card"], theme.LIGHT["solid"]) == ("#f6f5f1", "#ffffff", "#c2570a")
    assert (theme.DARK["page"], theme.DARK["card"], theme.DARK["accent"]) == ("#121211", "#222220", "#ffa14d")
    assert theme.LIGHT["nav"] == theme.DARK["nav"] == "#1d1d1b"          # the menu is dark in both


def test_choosing_dark_changes_the_window_at_once_and_is_remembered(window, qapp_instance):
    from PySide6.QtGui import QPalette
    box = window.settings_page.look
    assert box.texts() == ["Auto", "Light", "Dark"] and box.value() == "auto"
    box.choose("dark")
    assert theme.name() == "dark" and theme.DARK["page"] in window.styleSheet()
    assert qapp_instance.palette().color(QPalette.Window).name() == theme.DARK["page"]
    assert settings.load()["theme"] == "dark"
    box.choose("light")
    assert theme.name() == "light" and theme.DARK["page"] not in window.styleSheet()


def test_auto_follows_windows_and_a_choice_does_not(window, monkeypatch):
    assert window.settings["theme"] == "auto" and theme.name() == "light"
    monkeypatch.setattr(theme, "windows_is_dark", lambda: True)
    window.follow_windows()
    assert theme.name() == "dark"
    window.set_theme("light")
    window.follow_windows()
    assert theme.name() == "light"


def test_an_unknown_look_in_the_settings_file_is_ignored():
    settings.path().write_text(json.dumps({"theme": "pink"}), encoding="utf-8")
    assert settings.load()["theme"] == "auto"


def test_no_colour_is_written_outside_theme():
    """A colour set on one widget would stay the same in the other look."""
    root = Path(theme.__file__).parent
    for f in ("ui.py", "sortui.py", "photosui.py", "widgets.py"):
        for line in (root / f).read_text(encoding="utf-8").splitlines():
            assert not re.search(r"#[0-9a-fA-F]{6}\b|QColor\(\d", line), (f, line)


def test_the_app_is_named_as_every_orb_app(window):
    from shottag import config
    assert window.windowTitle() == f"ORB > ShotTag {config.VERSION}"


def test_the_small_pictures_of_the_look_exist_and_go_in_the_installer():
    build = (Path(theme.__file__).parents[1] / "build.bat").read_text()
    files = [Path(f) for f in re.findall(r"url\((.+?)\)", theme.stylesheet())]
    assert files
    for f in files:
        assert f.is_file() and f"shottag\\data\\{f.name};" in build, f


def test_the_window_fits_a_small_screen_in_every_language(window):
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QSplitter
    for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):            # the test screen has no fonts of its own
        assert QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}") >= 0
    window.apply_look()
    for part in window.findChildren(QSplitter):
        part.show()                                                     # the tables, hidden while there is nothing to review
    room = 1280 - 260 - 48                                              # the screen, less the menu and the margins
    for n in range(window.lang_box.count()):
        window.lang_box.setCurrentIndex(n)
        for i in range(window.stack.count()):
            assert window.stack.widget(i).minimumSizeHint().width() <= room, (n, i)
