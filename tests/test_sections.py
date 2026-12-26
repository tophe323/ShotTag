"""The sections under Photos: worth deleting, memes, screenshots, near-duplicates, documents. The AI sorts,
you decide; deleting is always to the Recycle Bin. Generated photos, invented names, no network."""
import subprocess
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from helpers.media import exiftool_json, make_photo
from shottag import moves, score
from test_photos_page import photo, seen, window  # noqa: F401
from test_scores import no_network  # noqa: F401

KINDS = {"p0": "poor", "p1": "meme", "p2": "screenshot", "p3": "photo"}


def sort_all(w, kinds=("poor", "meme", "screenshot", "photo")):
    left = list(kinds)
    w.analyse_photos(confirm=lambda t: True, transport=lambda *a: {**seen(marks=()), "kind": left.pop(0)},
                     compare=lambda *a: [1, 2, 3, 4])


@pytest.fixture
def bin(monkeypatch, tmp_path):
    gone = []

    def recycle(paths):
        for p in paths:
            gone.append(Path(p).name)
            Path(p).unlink()
        return True
    monkeypatch.setattr(moves, "_recycle", recycle)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda p: True)
    return gone


def names(paths):
    return sorted(Path(p).stem for p in paths)


def test_the_ai_is_asked_what_kind_of_picture_it_is():
    assert score.SCHEMA["properties"]["kind"]["enum"] == list(score.KINDS)
    assert "kind" in score.SCHEMA["required"] and "kind" in score.prompt()
    a = seen()
    assert score.from_answer({**a, "kind": "meme"}, "m")["kind"] == "meme"
    assert score.from_answer({**a, "kind": "banana"}, "m").get("kind") is None and "kind" not in score.from_answer(a, "m")


def test_each_section_shows_its_photos_and_the_menu_counts_them(window):
    sort_all(window)
    page = window.pages[3]
    for key, name in (("poor", "p0"), ("meme", "p1"), ("screenshot", "p2")):
        window.open_section(key)
        assert names(page.shown()) == [name]
        item = next(n for n in window.nav if n.section == key)
        assert item.on and item.note == "1" and item.isVisibleTo(window)
    window.open_section("document")
    assert page.shown() == [] and page.empty.isVisibleTo(window)
    window.open_section(None)
    assert len(page.shown()) == 4 and window.stack.currentIndex() == window.PHOTOS


def test_a_kept_photo_is_never_worth_deleting(window):
    sort_all(window)
    page = window.pages[3]
    page.select(photo(window, "p0.jpg"))
    page.mark("Favourite")
    window.open_section("poor")
    assert page.shown() == []


def test_the_kind_is_written_read_back_and_undone(window):
    sort_all(window)
    page = window.pages[3]
    page.approve_all()
    batch = window.write_accepted(confirm=lambda d: True)
    path = photo(window, "p1.jpg")
    assert exiftool_json(path, "XMP-shottag:Kind")["Kind"] == "meme"
    window.load_folder(window.lib, show_progress=False)
    window.open_section("meme")
    assert names(page.shown()) == ["p1"]
    from shottag import writer
    writer.undo(batch, window.journal())
    assert "Kind" not in exiftool_json(path, "XMP-shottag:Kind")


def test_a_mistake_of_the_ai_is_taken_out_of_the_section(window):
    sort_all(window)
    window.open_section("meme")
    page = window.pages[3]
    page.select(*page.shown())
    page.not_this()
    assert page.shown() == [] and page.score_of(photo(window, "p1.jpg"))["kind"] == "photo"


def test_near_duplicates_keep_the_best_and_select_the_others(window):
    folder = window.lib / "Twins"
    for i in range(3):
        make_photo(folder / f"t{i}.jpg", w=300, h=200, date=f"2024:11:05 12:00:0{i}", seed=1)
    window.load_folder(window.lib, show_progress=False)
    window.open_section("twins")
    page = window.pages[3]
    mine = [p for p in page.shown() if "Twins" in p]
    assert names(mine) == ["t0", "t1", "t2"]
    page.select_suggested()
    weaker = [p for p in page.selected() if "Twins" in p]
    assert len(weaker) == 2 and page.best_of(weaker[0]) not in page.selected()


def test_several_photos_go_to_the_recycle_bin_after_one_question(window, bin):
    page = window.pages[3]
    asked = []
    a, b = page.shown()[:2]
    page.select(a, b)
    page.delete(confirm=lambda t: asked.append(t) or False)
    assert not bin and Path(a).exists() and "2 files" in asked[0] and "Recycle Bin" in asked[0]
    page.delete(confirm=lambda t: True)
    assert sorted(bin) == sorted([Path(a).name, Path(b).name])
    assert a not in page.shown() and a not in {str(i.path) for i in window.items} and a not in {p.path for p in window.proposals}
    assert len(page.shown()) == 2 and page.current() in page.shown()
    assert window.journal().batches()[0]["mode"] == "delete"


def test_the_delete_key_and_the_right_click_menu(window, bin, monkeypatch):
    page, opened = window.pages[3], []
    path = page.shown()[0]
    page.select(path)
    monkeypatch.setattr(subprocess, "Popen", lambda a, **k: opened.append(a))
    menu = page.menu()
    texts = [a.text() for a in menu.actions() if a.text()]
    assert any("Delete" in t for t in texts) and any("folder" in t for t in texts)
    next(a for a in menu.actions() if "folder" in a.text()).trigger()
    assert Path(path).name in str(opened[0]) and "select" in str(opened[0])
    monkeypatch.setattr(page, "ask_delete", lambda t: True)
    page.grid.setFocus()
    QTest.keyClick(page.grid, Qt.Key_Delete)
    assert bin == [Path(path).name]


def test_a_photo_already_gone_is_dropped_without_a_fuss(window, bin):
    page = window.pages[3]
    path = page.shown()[0]
    Path(path).unlink()
    page.select(path)
    page.delete(confirm=lambda t: True)
    assert not bin and path not in page.shown()


def test_a_sidecar_goes_with_its_photo(window, bin):
    page = window.pages[3]
    path = page.shown()[0]
    Path(path + ".xmp").write_text("<x/>", encoding="utf-8")
    page.select(path)
    page.delete(confirm=lambda t: True)
    assert bin == [Path(path).name, Path(path).name + ".xmp"]


def test_a_folder_of_nothing_but_poor_photos_is_named_and_can_be_emptied(window, bin):
    for i in range(3):
        make_photo(window.lib / "Pocket" / f"x{i}.jpg", seed=20 + i)
    window.load_folder(window.lib, show_progress=False)
    page = window.pages[3]
    page.albums.setCurrentIndex(next(i for i in range(page.albums.count()) if "Pocket" in page.albums.itemText(i)))
    sort_all(window, ["poor"] * 3)
    window.open_section("poor")
    folder = str(window.lib / "Pocket")
    assert page.poor_folders() == [(folder, 3, 3)]
    page.select_folder(folder)
    assert len(page.selected()) == 3
    page.delete(confirm=lambda t: True)
    assert len(bin) == 3 and not Path(folder).exists() and window.lib.exists()


def test_photos_done_before_the_sections_can_be_sorted_on_request(window):
    window.analyse_photos(confirm=lambda t: True, transport=lambda *a: seen(), compare=lambda *a: [1, 2, 3, 4])
    window.open_section("meme")
    page = window.pages[3]
    assert page.sort_button.isVisibleTo(window) and "4" in page.sort_button.text()
    window.analyse_photos(confirm=lambda t: True, transport=lambda *a: {**seen(), "kind": "meme"},
                          compare=lambda *a: [1, 2, 3, 4], again=page.unsorted())
    assert len(page.shown()) == 4 and not page.sort_button.isVisibleTo(window)


def test_a_coffee_opens_ko_fi_as_in_clipshrink(window, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    window.settings_page.coffee.click()
    window.coffee_row.click()
    assert "Sponsor this project" in window.settings_page.coffee_text.text()
    window.settings_page.coffee_text.linkActivated.emit("https://ko-fi.com/tophe323")
    assert opened == ["https://ko-fi.com/tophe323"] * 3
