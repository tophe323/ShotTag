"""The Photos page: a scan with Cloud AI gives keywords, a score and suggested marks; you check each
photo, mark it (Favourite, Wallpaper, Cover) and approve it. Generated photos, invented names, no network."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from cloud_answers import reply, scan
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import keys, proposals as P, score, writer
from test_scores import ALBUM, no_network  # noqa: F401  (the network is blocked here too)


# --- the answer

def test_keywords_are_cleaned():
    raw = ["Plage", " plage ", "mer\n", "", 7, "x" * 60, "coucher  de soleil", "a;b"] + [f"mot{i}" for i in range(20)]
    words = score.words_of({"keywords": raw})
    assert words[:3] == ["Plage", "mer", "coucher de soleil"]          # none twice, no blank, no sentence
    assert len(words) == score.WORDS and "a;b" not in words
    assert score.words_of({}) == [] and score.words_of({"keywords": "mer"}) == []


# --- on screen

@pytest.fixture
def window(qapp_instance, tmp_path, monkeypatch):
    from shottag.ui import MainWindow
    monkeypatch.setattr(keys, "get", lambda p: "test-key-not-real")
    lib = tmp_path / "lib"
    for i in range(4):
        make_photo(lib / ALBUM / f"p{i}.jpg", date="2024:11:05 10:00:00", seed=i)
    make_photo(lib / "Cats" / "cat.jpg", date="2024:11:05 10:00:00", seed=9)
    w = MainWindow()
    w.show()
    w.activateWindow()
    assert QTest.qWaitForWindowActive(w)                               # the keys go to the active window
    w.load_folder(lib, show_progress=False)
    w.go(w.PHOTOS)
    w.lib = lib
    yield w
    w.close()


def analyse(w, words=("beach", "sea"), marks=("Wallpaper",), again=False):
    """Cloud AI for the album: p3 gets the best score, p0 the lowest."""
    done = scan(w, lambda p: reply(keywords=list(words), marks=list(marks), technique=10 + 2 * int(p.stem[1:])),
                [p for p in map(str, (i.path for i in w.items)) if ALBUM in p], again)
    w.pages[3].open(f"dir:{w.lib / ALBUM}")
    w.activateWindow()                                  # Windows does it when the progress window closes
    assert QTest.qWaitForWindowActive(w)
    return done


def photo(w, name):
    return next(str(i.path) for i in w.items if i.path.name == name)


def tags(path):
    return exiftool_json(path, "XMP-dc:Subject", "XMP-shottag:all", "XMP-xmp:Rating")


def test_the_menu_has_one_photos_page_instead_of_three(window):
    shown = [n.text() for n in window.rail.rows if n.isVisibleTo(window)]
    assert shown[:2] == ["Folders", "Photos"] and not {"Favourites", "Keywords", "Highlights"} & set(shown)


def test_one_look_gives_keywords_a_score_and_ideas_and_writes_nothing(window):
    before = tree_hashes(window.lib)
    assert analyse(window) == 4
    page, p = window.pages[3], photo(window, "p3.jpg")
    assert page.shown()[0] == p and page.shown() == sorted(page.shown(), key=lambda x: -page.score_of(x)["score"])
    assert page.words(p) == ["beach", "sea"] and page.ideas(p) == ["Wallpaper"]
    assert page.marks(p) == []                                         # an idea is never a mark by itself
    assert page.state(p) == "pending" and tree_hashes(window.lib) == before
    assert not window.write_button.isEnabled()


def test_enter_approves_and_goes_on_then_write_puts_everything_in_the_file(window):
    analyse(window)
    page = window.pages[3]
    before = tree_hashes(window.lib)
    first, second = page.shown()[:2]
    page.select(first)
    page.grid.setFocus()
    QTest.keyClick(page.grid, Qt.Key_F)
    QTest.keyClick(page.grid, Qt.Key_W)
    page.toggle_word(first, "sea")
    page.new_word.setFocus()
    page.new_word.setText("cerf-volant")
    QTest.keyClick(page.new_word, Qt.Key_Return)
    assert page.current() == first                                     # Enter in the box adds the word, no more
    page.grid.setFocus()
    QTest.keyClick(page.grid, Qt.Key_Return)
    assert page.state(first) == "accepted" and page.current() == second and page.state(second) == "pending"
    assert window.staged.text() == "4 staged: 4 details. Your files have not changed." and window.write_button.isEnabled()
    [batch] = window.write_accepted(confirm=lambda d: True).batches
    t = tags(first)
    assert sorted(t["Subject"]) == ["beach", "cerf-volant"] and t["Rating"] == 5
    assert sorted(t["Role"]) == ["Favourite", "Wallpaper"] and t["Score"] == page.score_of(first)["score"]
    assert page.state(first) == "written" and "Score" not in tags(second)
    assert all(m == "Restored." for _p, m in writer.undo(batch, window.journal()))
    after = tree_hashes(window.lib)
    assert {k: after[k] for k in before} == before


def test_a_keyword_is_written_as_it_is(window):
    """The name of a screen as a keyword is a keyword like another."""
    analyse(window, words=["Places"])
    page, p = window.pages[3], photo(window, "p0.jpg")
    page.select(p)
    page.approve()
    window.write_accepted(confirm=lambda d: True)
    assert tags(p)["Subject"] in ("Places", ["Places"])


def test_marks_work_without_any_ai_and_on_several_photos(window):
    page = window.pages[3]
    a, b = photo(window, "p0.jpg"), photo(window, "p1.jpg")
    page.select(a, b)
    page.mark("Wallpaper")
    assert page.marks(a) == page.marks(b) == ["Wallpaper"] and page.state(a) == "accepted"     # your own yes: staged at once
    page.mark("Wallpaper")
    assert page.marks(a) == [] and page.state(a) == "none"             # taken back: nothing left to write
    page.mark("Wallpaper")
    window.write_accepted(confirm=lambda d: True)
    assert tags(a)["Role"] == tags(b)["Role"] == ["Wallpaper"] and "Score" not in tags(a)


def test_a_favourite_taken_away_loses_its_stars_and_its_mark(window):
    page, p = window.pages[3], photo(window, "p0.jpg")
    for want in (["Favourite"], []):
        page.select(p)
        page.mark("Favourite")
        window.write_accepted(confirm=lambda d: True)
        assert page.marks(p) == want
        window.load_folder(window.lib, show_progress=False)
        assert page.marks(p) == want
    assert tags(p).get("Rating", 0) == 0 and "Role" not in tags(p)


def test_an_album_has_one_cover(window):
    page = window.pages[3]
    a, b = photo(window, "p0.jpg"), photo(window, "p1.jpg")
    page.select(a)
    page.mark("Cover")
    window.write_accepted(confirm=lambda d: True)
    page.select(b)
    page.mark("Cover")
    assert page.marks(a) == [] and page.marks(b) == ["Cover"]
    window.write_accepted(confirm=lambda d: True)
    assert "Role" not in tags(a) and tags(b)["Role"] == ["Cover"]


def test_a_photo_can_wait_and_a_yes_can_be_taken_back(window):
    analyse(window)
    page = window.pages[3]
    p = page.shown()[0]
    page.select(p)
    page.next_to_check()
    assert page.state(p) == "pending" and page.current() != p
    page.select(p)
    page.approve()
    page.select(p)
    page.skip()
    assert page.state(p) == "pending" and not window.write_button.isEnabled()


def test_the_filters_and_approve_all(window):
    analyse(window)
    page = window.pages[3]
    page.filter.choose("top5")
    assert page.shown() == page.top_paths(5)
    page.filter.choose("review")
    assert len(page.shown()) == 4
    page.approve_all()
    assert page.shown() == [] and page.empty.isVisibleTo(page)
    page.filter.choose("all")
    assert [page.state(p) for p in page.shown()] == ["accepted"] * 4
    page.select(page.shown()[0])
    page.mark("Wallpaper")
    assert page.state(page.shown()[0]) == "accepted"                   # a mark added later needs no second yes


def test_keywords_already_in_the_file_are_not_proposed_again(window):
    from shottag.exif import ExifTool
    p = photo(window, "p0.jpg")
    with ExifTool() as et:
        et.write(p, ["-XMP-dc:Subject=Sea"])
    window.load_folder(window.lib, show_progress=False)
    analyse(window)
    assert window.pages[3].words(p) == ["beach"]


def test_google_photos_favourites_are_only_ideas(window):
    side = window.lib / ALBUM / "p0.jpg.json"
    side.write_text('{"title": "p0.jpg", "favorited": true, "photoTakenTime": {"timestamp": "1730800800"}}', encoding="utf-8")
    window.load_folder(window.lib, show_progress=False)
    page, p = window.pages[3], photo(window, "p0.jpg")
    assert page.ideas(p) == ["Favourite"] and page.marks(p) == []
    assert not [x for x in window.proposals if x.field == P.FAVOURITE]


def test_a_photo_that_could_not_be_written_says_so_and_can_be_tried_again(window):
    page, p = window.pages[3], photo(window, "p0.jpg")
    page.select(p)
    page.mark("Wallpaper")
    prop = next(x for x in page.mine() if x.path == p)
    prop.status, prop.result = "failed", "Already in the file. Nothing was written."
    page.reload()
    assert page.state(p) == "failed" and p in page.shown("review")
    page.select(p)
    page.approve()
    assert page.state(p) == "accepted"


def test_keywords_found_later_wait_for_a_yes_even_on_an_approved_photo(window):
    page = window.pages[3]
    path = page.shown()[0]
    page.add_word(path, "phare")
    assert page.state(path) == "accepted"
    page.offer(path, ["voilier"], [])
    page.reload()
    assert page.state(path) == "pending" and page.kept(path) == ["phare", "voilier"]
