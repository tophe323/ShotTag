"""What the AI says a picture is: Review junk, Memes and Screenshots among the virtual folders. The AI sorts,
you decide; deleting is always to the Recycle Bin, and only when you apply. Generated photos, invented names, no network."""
import subprocess
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from cloud_answers import reply, scan
from helpers.media import exiftool_json, make_photo
from shottag import moves
from test_photos_page import photo, window  # noqa: F401
from test_scores import no_network  # noqa: F401

KINDS = {"p0": "poor", "p1": "meme", "p2": "screenshot", "p3": "photo"}


def sort_all(w, kinds=KINDS, **k):
    return scan(w, lambda p: reply(kind=kinds.get(p.stem, "photo")), **k)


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


def count_of(w, key):
    return next(f.count for f in w.pages[3].tree.folders if f.key == key)


def put_in_bin_and_apply(w):
    w.pages[3].bin()
    return w.write_accepted(confirm=lambda d: True)


def test_each_folder_shows_its_photos_and_counts_them(window):
    sort_all(window)
    page = window.pages[3]
    for key, name in (("junk", "p0"), ("memes", "p1"), ("shots", "p2")):
        page.open(key)
        assert names(page.shown()) == [name] and count_of(window, key) == 1
    page.select(*page.shown())
    page.open("bin")
    assert page.shown() == [] and page.empty.isVisibleTo(window)
    page.open(None)
    assert len(page.shown()) == 5 and window.stack.currentIndex() == window.PHOTOS


def test_a_marked_photo_is_never_junk(window):
    sort_all(window)
    page = window.pages[3]
    page.select(photo(window, "p0.jpg"))
    page.mark("Favourite")
    page.open("junk")
    assert page.shown() == []


def test_the_kind_is_written_read_back_and_undone(window):
    sort_all(window)
    page = window.pages[3]
    page.approve_all()
    [batch] = window.write_accepted(confirm=lambda d: True).batches
    path = photo(window, "p1.jpg")
    assert exiftool_json(path, "XMP-shottag:Kind")["Kind"] == "meme"
    window.load_folder(window.lib, show_progress=False)
    page.open("memes")
    assert names(page.shown()) == ["p1"]
    from shottag import writer
    writer.undo(batch, window.journal())
    assert "Kind" not in exiftool_json(path, "XMP-shottag:Kind")


def test_a_mistake_of_the_ai_is_taken_out_of_the_folder(window):
    sort_all(window)
    page = window.pages[3]
    page.open("memes")
    page.select(*page.shown())
    page.not_this()
    assert page.shown() == [] and page.score_of(photo(window, "p1.jpg"))["kind"] == "photo"


def test_near_duplicates_keep_the_best_and_offer_the_others(window):
    folder = window.lib / "Twins"
    for i in range(3):
        make_photo(folder / f"t{i}.jpg", w=300, h=200, date=f"2024:11:05 12:00:0{i}", seed=1, color=(200 + i, 80, 40))     # not one the exact copy of another
    window.start_scan(window.lib, faces=False)
    page = window.pages[3]
    page.open("junk")
    page.kinds.choose("same")
    mine = [p for p in page.shown() if "Twins" in p]
    best = {window.session.finds[p].best for p in mine}
    assert len(mine) == 2 and len(best) == 1 and not best & set(page.shown())


def test_several_photos_go_to_the_recycle_bin_only_when_applied(window, bin):
    page = window.pages[3]
    a, b = page.shown()[:2]
    page.select(a, b)
    page.bin()
    assert not bin and Path(a).exists() and count_of(window, "bin") == 2
    asked = []
    window.write_accepted(confirm=lambda d: asked.append(d.said.text()) or False)
    assert not bin and Path(a).exists() and "2 files" in asked[0] and "Recycle Bin" in asked[0]
    window.write_accepted(confirm=lambda d: True)
    assert sorted(bin) == sorted([Path(a).name, Path(b).name])
    assert a not in page.shown() and a not in {str(i.path) for i in window.items} and a not in {p.path for p in window.proposals}
    assert len(page.shown()) == 3 and page.current() in page.shown()
    assert window.journal().batches()[0]["mode"] == "delete"


def test_the_delete_key_and_the_right_click_menu(window, bin, monkeypatch):
    page, opened = window.pages[3], []
    path = page.shown()[0]
    page.select(path)
    monkeypatch.setattr(subprocess, "Popen", lambda a, **k: opened.append(a))
    menu = page.menu()
    texts = [a.text() for a in menu.actions() if a.text()]
    assert any("Recycle Bin" in t for t in texts) and any("folder" in t for t in texts)
    next(a for a in menu.actions() if "folder" in a.text()).trigger()
    assert Path(path).name in str(opened[0]) and "select" in str(opened[0])
    page.grid.setFocus()
    QTest.keyClick(page.grid, Qt.Key_Delete)
    assert bin == [] and window.session.bins() == [path]                 # the key only stages it


def test_a_photo_already_gone_is_dropped_without_a_fuss(window, bin):
    page = window.pages[3]
    path = page.shown()[0]
    Path(path).unlink()
    page.select(path)
    put_in_bin_and_apply(window)
    assert not bin and path not in page.shown()


def test_a_sidecar_goes_with_its_photo(window, bin):
    page = window.pages[3]
    path = page.shown()[0]
    Path(path + ".xmp").write_text("<x/>", encoding="utf-8")
    page.select(path)
    put_in_bin_and_apply(window)
    assert bin == [Path(path).name, Path(path).name + ".xmp"]


def test_a_folder_of_nothing_but_poor_photos_can_be_emptied_at_once(window, bin):
    for i in range(3):
        make_photo(window.lib / "Pocket" / f"x{i}.jpg", seed=20 + i)
    window.load_folder(window.lib, show_progress=False)
    page = window.pages[3]
    window.go(window.PHOTOS)
    page.open(f"dir:{window.lib / 'Pocket'}")
    sort_all(window, dict.fromkeys(("x0", "x1", "x2"), "poor"))
    page.open(f"dir:{window.lib / 'Pocket'}")
    page.open("junk")
    asked = []
    page.ask = lambda _t, text: asked.append(text) or True
    page.bin_shown()
    assert "all 3 files" in asked[0] and not bin
    window.write_accepted(confirm=lambda d: True)
    assert len(bin) == 3 and not (window.lib / "Pocket").exists() and window.lib.exists()


def test_photos_done_before_the_kinds_can_be_done_again(window):
    """0.4.1 gave a score and no kind. Asking again is a choice, on the setup screen, with its cost."""
    from shottag.exif import ExifTool
    page = window.pages[3]
    with ExifTool() as et:
        for p in page.shown():
            et.write(p, ["-XMP-shottag:Score=60", "-XMP-shottag:ScoreTechnique=15", "-XMP-shottag:ScoreComposition=15",
                         "-XMP-shottag:ScoreEmotion=15", "-XMP-shottag:ScoreBy=claude-haiku-5-5", "-XMP-shottag:Done=score-1"])
    window.load_folder(window.lib, show_progress=False)
    assert sort_all(window) == 0                                       # never sent again on its own
    assert sort_all(window, dict.fromkeys(("p0", "p1", "p2", "p3", "cat"), "meme"), again=True) == 5
    page.open("memes")
    assert len(page.shown()) == 5


def test_a_coffee_opens_ko_fi_as_in_clipshrink(window, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    window.settings_page.coffee.click()
    window.coffee_row.click()
    assert "Sponsor this project" in window.settings_page.coffee_text.text()
    window.settings_page.coffee_text.linkActivated.emit("https://ko-fi.com/tophe323")
    assert opened == ["https://ko-fi.com/tophe323"] * 3
