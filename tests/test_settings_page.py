"""Settings in four tabs with choices in plain words, kept as soon as they are made; and the Apply preview by kind."""
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from shottag import ai, keys, library, look, settings, writer
from test_scores import no_network      # noqa: F401
from test_shell import start            # noqa: F401
from test_virtual_folders import win    # noqa: F401


@pytest.fixture(autouse=True)
def segoe(qapp_instance):
    for f in ("segoeui", "segoeuib", "seguisb"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")


@pytest.fixture
def page(start, monkeypatch):  # noqa: F811
    store = {"claude": "old-key"}
    monkeypatch.setattr(keys, "get", lambda p: store.get(p, ""))
    monkeypatch.setattr(keys, "set", lambda p, k: store.update({p: k}))
    w = start()
    w.go(w.SETTINGS)
    w.settings_page.store = store
    return w.settings_page


def shown(page):
    return " ".join(x.text() for x in page.findChildren(QLabel) + page.findChildren(QPushButton) if x.isVisibleTo(page.win))


def test_four_tabs_and_each_shows_only_its_own(page):
    assert page.tabs.texts() == ["General", "Faces", "Cloud AI", "Advanced"]
    assert "My photo library" in shown(page) and ".xmp" not in shown(page) and "{YYYY}" not in shown(page)
    page.tabs.choose("cloud")
    assert "My photo library" not in shown(page) and "key" in shown(page).lower()
    page.tabs.choose("advanced")
    assert "Data folder" in shown(page)


def test_no_word_of_the_old_version_is_left(page):
    for t in ("general", "faces", "cloud", "advanced"):
        page.tabs.choose(t)
        for word in ("sidecar", "metadata", "pictures root", "analyse", "sort"):
            assert word not in shown(page).lower(), (t, word)


def test_album_folders_are_chosen_from_examples(page, tmp_path):
    root = tmp_path / "Pictures"
    (root / "2023" / "2023-01-12 au 14 - Ski").mkdir(parents=True)
    page.ask_folder = lambda *a: str(root)
    page.root.choose_button.click()
    assert settings.load()["pictures_root"] == str(root)
    texts = [page.names.itemText(i) for i in range(page.names.count())]
    assert all("{" not in t for t in texts) and any("2026-05-12 - Lake week" in t for t in texts)
    page.names.setCurrentIndex(1)
    kept = library.Layout.from_dict(settings.load()["layout"])
    assert kept == library.Layout.from_dict(page.names.itemData(1))


def test_an_own_pattern_lives_under_advanced(page):
    page.tabs.choose("advanced")
    page.edits["path"].setText("{range} {name}")
    page.edits["path"].editingFinished.emit()
    assert library.Layout.from_dict(settings.load()["layout"]).path == "{range} {name}" and "Lake week" in page.preview.text()
    good = settings.load()["layout"]
    page.edits["path"].setText("{range}")                       # without the name, two albums of a day would be one folder
    page.edits["path"].editingFinished.emit()
    assert settings.load()["layout"] == good and "{name}" in page.preview.text()


def test_an_empty_library_folder_can_be_taken_back(page, tmp_path):
    page.ask_folder = lambda *a: str(tmp_path)
    page.memes.choose_button.click()
    assert settings.load()["memes_folder"] == str(tmp_path)
    page.memes.clear_button.click()
    assert settings.load()["memes_folder"] == ""


def test_one_ai_and_its_own_key_and_model(page):
    page.tabs.choose("cloud")
    assert page.engine.value() == "claude" and page.key.text() == "old-key"
    assert page.model.currentData() == "claude-haiku-5-5" and "1,000 photos" in page.cost.text() and "$" in page.cost.text()
    page.engine.choose("gemini")
    assert settings.load()["score_ai"] == "gemini" and page.key.text() == ""
    assert {page.model.itemData(i) for i in range(page.model.count())} == set(ai.PROVIDERS["gemini"]["models"])
    page.engine.choose("local")
    assert settings.load()["score_ai"] == "local" and not page.key.isVisibleTo(page)


def test_the_faces_stay_visible_notice_is_there(page):
    page.tabs.choose("cloud")
    said = shown(page)
    assert "faces visible" in said and "asks you first" in said


def test_the_model_chosen_is_the_one_the_estimate_uses(page, tmp_path):
    page.tabs.choose("cloud")
    cheap = page.cost.text()
    page.model.setCurrentIndex(page.model.findData("claude-sonnet-5-6"))
    assert page.win.scan_model("claude") == "claude-sonnet-5-6" and page.cost.text() != cheap
    page.win.setup_page.folder = None
    assert page.win.setup_page._make_estimate([str(tmp_path / "a.jpg")]).model == "claude-sonnet-5-6"


def test_the_model_kept_by_an_older_version_does_not_raise_the_price(start):  # noqa: F811
    s = dict(settings.DEFAULTS, claude_model="claude-sonnet-5-6")
    settings.save(s)
    assert start().scan_model("claude") == "claude-haiku-5-5"


def test_a_key_is_checked_and_kept(page, monkeypatch):
    page.tabs.choose("cloud")
    monkeypatch.setattr(look, "check_key", lambda p, k: "" if k == "good" else "This key was refused.")
    for typed, says, stored in (("bad", "refused", "old-key"), ("good", "works", "good")):
        page.key.setText(typed)
        page.check_button.click()
        for _ in range(100):
            QApplication.processEvents()
            if says in page.key_state.text():
                break
            QTimer.singleShot(10, lambda: None)
            QApplication.instance().thread().msleep(10)
        assert says in page.key_state.text() and page.store["claude"] == stored


def test_where_details_go_is_an_advanced_choice(page):
    page.tabs.choose("advanced")
    assert page.mode.value() == "infile"
    page.mode.choose("sidecar")
    assert settings.load()["mode"] == "sidecar"


def test_the_journal_says_its_size_and_shrinks_only_when_that_helps(page, monkeypatch):
    page.tabs.choose("advanced")
    assert "MB" in page.journal_text.text() and not page.shrink_button.isVisibleTo(page)
    monkeypatch.setattr(writer, "can_shrink", lambda j: 2_100_000_000)
    ran = []
    monkeypatch.setattr(writer, "shrink", lambda j, progress=None, cancelled=None: ran.append(1) or (2_100_000_000, 0))
    page.reload()
    assert page.shrink_button.isVisibleTo(page) and "2.1 GB" in page.journal_text.text()
    page.ask = lambda *a: False
    page.shrink_button.click()
    assert not ran
    page.ask = lambda *a: True
    page.shrink_button.click()
    assert ran


def test_every_tab_fits_a_small_window(page):
    w = page.win
    for t in ("general", "faces", "cloud", "advanced"):
        page.tabs.choose(t)
        for h in (800, 720):
            w.resize(1280, h)
            QApplication.processEvents()
            for b in page.findChildren(QPushButton):
                if b.isVisibleTo(w):
                    r = b.rect().translated(b.mapTo(w, b.rect().topLeft()))
                    assert w.rect().contains(r) and b.sizeHint().width() <= b.width(), (t, b.text())


def test_the_chosen_segment_is_never_cut(page):
    """The chosen one is bold, so it needs more room than the others."""
    from PySide6.QtGui import QFont, QFontMetrics
    for t in ("general", "faces", "cloud", "advanced"):
        page.tabs.choose(t)
        QApplication.processEvents()
        for s in (page.tabs, page.look, page.engine, page.mode):
            for b in s.buttons.values():
                bold = QFont(b.font())
                bold.setWeight(QFont.DemiBold)
                if b.isVisibleTo(page):
                    assert b.width() >= QFontMetrics(bold).horizontalAdvance(b.text()) + 28, b.text()


def test_the_link_follows_light_and_dark(page):
    from shottag import theme
    for mode in ("dark", "light"):
        page.look.choose(mode)
        assert theme.c("accent") in page.coffee_text.text()


# --- the preview

def test_the_preview_can_show_one_kind_at_a_time(win):  # noqa: F811
    w = win()
    w.page.open(w.session.folders()[1].key)
    w.page.use()
    w.page.select(w.p("lake0"))
    w.page.favourite()
    w.session.bin([w.p("dark")])
    w.page._changed()
    seen = {}

    def look_at(d):
        seen["title"], seen["tabs"] = d.head.text(), d.kinds.texts()
        for k in ("moves", "bin", "details", "all"):
            d.kinds.choose(k)
            seen[k] = {d.table.item(r, 1).text() for r in range(d.table.rowCount()) if not d.table.isRowHidden(r)}
        return False
    w.write_accepted(confirm=look_at)
    assert "Dump" in seen["title"] and seen["tabs"][2] == "Moves 4" and seen["tabs"][3] == "Recycle Bin 1"
    assert seen["moves"] == {"Folder"} and seen["bin"] == {"Recycle Bin"} and "Folder" not in seen["details"]
    assert seen["all"] == seen["moves"] | seen["bin"] | seen["details"] and "Marks" in seen["details"]
