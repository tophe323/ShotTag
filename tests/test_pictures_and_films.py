"""HEIC photos and videos on screen: small pictures, five pictures in turn for a video, and a video that plays.
Generated files only."""
import os
import time
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from helpers.media import make_photo, tree_hashes
from helpers.videos import ffmpeg
from shottag import faces, previews, suggest
from shottag.photosui import Large
from test_shell import start  # noqa: F401

COLOURS = ("red", "lime", "blue", "yellow", "white")


def film(path, size="320x180", colours=COLOURS):
    """A video of one second of each colour, with a sound."""
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = [x for colour in colours for x in ("-f", "lavfi", "-i", f"color={colour}:s={size}:r=25:d=1")]
    joined = "".join(f"[{n}:v]" for n in range(len(colours)))
    ffmpeg(*parts, "-f", "lavfi", "-i", f"sine=440:d={len(colours)}", "-filter_complex", f"{joined}concat=n={len(colours)}:v=1:a=0[v]",
           "-map", "[v]", "-map", f"{len(colours)}:a", "-pix_fmt", "yuv420p", "-shortest", str(path))
    return path


def heic(path, color=(200, 80, 40), w=400, h=300):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.full((h, w, 3), color, np.uint8)
    img[: h // 2, : w // 2] = 30
    Image.fromarray(img).save(path)
    return path


def until(ready, seconds=12):
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(.01)                 # qWait would keep Python's other threads waiting
    assert ready()


def middle(pix):
    c = pix.toImage().pixelColor(pix.width() // 2, pix.height() // 2)
    return c.red(), c.green(), c.blue()


@pytest.fixture
def films(qapp_instance):
    f = previews.Films()
    yield f
    if f.taker:
        f.taker.stop()


# --- HEIC

def test_a_heic_photo_is_read_everywhere(qapp_instance, tmp_path):
    p = heic(tmp_path / "a.HEIC")
    assert faces.load_image(p, 200).size == (200, 150)
    q = suggest.quality(p)
    assert q and q.fingerprint
    pix = previews.load_pixmap(p, 320)
    assert (pix.width(), pix.height()) == (320, 240)
    assert abs(pix.toImage().pixelColor(300, 200).red() - 200) < 12


def test_heic_photos_are_read_beside_the_window(qapp_instance, tmp_path):
    """Scrolling must not wait for them, and a damaged one leaves an empty place."""
    import threading
    at = {}

    def load(p):
        at[Path(p).name] = threading.current_thread() is threading.main_thread()
        return previews.read_image(p, 100)
    good = [str(heic(tmp_path / f"{n}.heic")) for n in range(4)]
    bad, jpg = tmp_path / "bad.heic", tmp_path / "x.jpg"
    bad.write_bytes(b"not a photo")
    make_photo(jpg)
    loader = previews.Loader(load, 50)
    everything = [*good, str(bad), str(jpg)]
    assert [loader.get(p) for p in everything] == [None] * 6
    until(lambda: len(loader.kept) == 6)
    assert at.pop("x.jpg") is True and set(at.values()) == {False}
    assert all(loader.get(p).width() == 100 for p in good) and loader.get(str(bad)).isNull()


def test_a_heic_photo_not_measured_before_is_measured_again_once(tmp_path):
    from shottag.workspace import Workspace
    ws, p = Workspace(tmp_path / "w.sqlite"), heic(tmp_path / "a.heic")
    ws.keep_qualities({str(p): None})
    ws.db.execute("PRAGMA user_version=0")
    ws.close()
    ws = Workspace(tmp_path / "w.sqlite")
    assert ws.qualities([p]) == {}
    ws.keep_qualities({str(p): None})
    ws.close()
    ws = Workspace(tmp_path / "w.sqlite")
    assert ws.qualities([p]) == {str(p): None}
    ws.close()


# --- five pictures of a video

@pytest.mark.parametrize("name", ["a.mp4", "b.MOV"])
def test_five_pictures_across_the_video_in_order(films, tmp_path, name):
    v = str(film(tmp_path / name))
    assert films.get(v) is None
    until(lambda: (v, False) in films.kept)
    got = [middle(p) for p in films.kept[v, False]]
    want = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 255, 255)]
    assert len(got) == 5 and all(max(abs(a - b) for a, b in zip(g, w)) < 60 for g, w in zip(got, want)), got
    seen = []
    for _ in range(5):
        seen.append(middle(films.get(v)))
        films._beat()
    assert len(set(seen)) == 5                          # it moves, and comes round


def test_the_pictures_are_kept_on_this_pc_and_follow_a_move(films, tmp_path):
    v = film(tmp_path / "a.mp4")
    before = tree_hashes(tmp_path / "lib") if (tmp_path / "lib").exists() else None
    films.get(v)
    until(lambda: films.kept)
    assert len(list(previews.folder().glob("*.jpg"))) == 1 and before is None
    assert [f.name for f in tmp_path.glob("*.mp4")] == ["a.mp4"]        # nothing beside the video
    (tmp_path / "new").mkdir()
    moved = v.rename(tmp_path / "new" / "a.mp4")
    again = previews.Films()
    again.get(moved, big=True)
    until(lambda: again.kept)
    assert again.taker is None                                          # read back, not taken again
    assert again.get(moved, big=True).width() == previews.SIDE


def test_an_unreadable_video_says_so_and_the_next_one_still_comes(films, tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"\0" * 5000)
    good, gone = film(tmp_path / "a.mp4"), tmp_path / "gone.mp4"
    for p in (good, bad, gone):
        films.get(p)
    until(lambda: len(films.kept) == 3, 25)
    assert films.get(bad).isNull() and films.get(gone).isNull() and not films.get(good).isNull()


def test_nothing_holds_a_video_while_files_are_written(films, tmp_path):
    vs = [film(tmp_path / f"{n}.mp4") for n in range(3)]
    for v in vs:
        films.get(v)
    until(films._taking)
    with films.rest():
        for v in vs:
            v.rename(v.with_suffix(".x"))               # Windows refuses it while a program reads the file
            v.with_suffix(".x").rename(v)
        n = len(films.kept)
        QTest.qWait(300)
        assert len(films.kept) == n and not films._taking()
    until(lambda: len(films.kept) == 3, 25)


def test_nothing_runs_without_a_video_on_screen(films, tmp_path):
    v = film(tmp_path / "a.mp4")
    films.get(v)
    until(lambda: films.kept)
    for _ in range(6):
        films._beat()
    assert not films.clock.isActive()


def test_the_oldest_previews_go_when_they_take_too_much_room():
    previews.folder().mkdir(parents=True)
    for n in range(5):
        f = previews.folder() / f"{n}.jpg"
        f.write_bytes(b"x" * 1000)
        os.utime(f, (1000 + n, 1000 + n))
    previews.tidy(room=2500)
    assert sorted(f.name for f in previews.folder().iterdir()) == ["3.jpg", "4.jpg"]


# --- on the pages

@pytest.fixture
def win(start, tmp_path):  # noqa: F811
    lib = tmp_path / "Lake"
    make_photo(lib / "b10.jpg", date="2024:05:12 10:00:00", seed=1)
    make_photo(lib / "b2.jpg", date="2024:05:14 10:00:00", seed=2)
    heic(lib / "c.heic")
    film(lib / "a.mov")
    w = start()
    w.load_folder(lib, show_progress=False)
    w.lib, w.page = lib, w.pages[w.PHOTOS - 1]
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    return w


def names(page):
    return [Path(p).name for p in page.shown()]


def test_the_photos_page_shows_heic_and_moving_videos(win):
    page, heic_at, video = win.page, str(win.lib / "c.heic"), str(win.lib / "a.mov")
    until(lambda: page.thumbs.kept.get(heic_at) is not None and (video, False) in win.films.kept)
    assert not page.thumbs.kept[heic_at].isNull()
    page.select(heic_at)
    assert not page.picture.pixmap.isNull() and not page.picture.play.isVisible()
    page.select(video)
    until(lambda: not page.picture.pixmap.isNull())
    first = middle(page.picture.pixmap)
    until(lambda: middle(page.picture.pixmap) != first, 4)              # by itself, the mouse elsewhere
    assert page.picture.play.isVisible() and not page.picture.corner.isVisible()


def test_a_video_plays_pauses_and_lets_the_file_go(win):
    page, video = win.page, win.lib / "a.mov"
    before = tree_hashes(win.lib)
    page.select(str(video))
    QTest.mouseClick(page.picture.play, Qt.LeftButton)
    v = next(x for x in win.findChildren(Large) if x.isVisible())
    player = v.film.player
    until(lambda: player.position() > 200)
    assert player.playbackState() == v.film.state.PlayingState and v.film.play_button.text() == "Pause"
    assert "Space: pause" in v.hint.text() and v.film.time.text().endswith("/ 0:05")
    QTest.keyClick(v, Qt.Key_Space)
    assert player.playbackState() == v.film.state.PausedState and v.film.play_button.text() == "Play"
    v.film.mute(True)
    assert v.film.sound.isMuted() and v.film.sound_button.text() == "Sound on"
    v.film.bar.sliderMoved.emit(3000)
    until(lambda: abs(player.position() - 3000) < 300)
    page.select(str(win.lib / "b2.jpg"))
    v.show_it()                                                         # a photo after it: the player is put away
    assert v.picture.isVisible() and not v.film.isVisible() and player.source().isEmpty()
    v.close()
    with win.films.rest():
        video.rename(win.lib / "x.mov").rename(video)
    assert tree_hashes(win.lib) == before


# --- the order of the photos

def test_photos_in_the_order_chosen(win):
    page, s = win.page, win.settings
    assert page.sort.value() == "score" and names(page)[-1] == "a.mov"          # no score: the video last, as before
    page.sort.choose("name")
    assert names(page) == ["a.mov", "b2.jpg", "b10.jpg", "c.heic"]              # 2 before 10
    dated = [n for n in names(page) if page._items[str(win.lib / n)].date]
    page.sort.choose("oldest")
    oldest = names(page)
    page.sort.choose("newest")
    newest = names(page)
    assert oldest.index("b10.jpg") < oldest.index("b2.jpg") and newest.index("b2.jpg") < newest.index("b10.jpg")
    assert set(oldest[len(dated):]) == set(newest[len(dated):]) == {"a.mov", "b2.jpg", "b10.jpg", "c.heic"} - set(dated)   # no date: last
    from shottag import settings
    assert s["photo_sort"] == "newest" and settings.load()["photo_sort"] == "newest"
    assert [page.grid.item(n).data(Qt.UserRole) for n in range(4)] == page.shown()


# --- the photo on the right, bigger

def drag(grip, by):
    at = QPoint(grip.width() // 2, grip.height() // 2)
    QTest.mousePress(grip, Qt.LeftButton, Qt.NoModifier, at)
    QTest.mouseMove(grip, at - QPoint(by, 0))
    QApplication.processEvents()
    QTest.mouseRelease(grip, Qt.LeftButton)
    QApplication.processEvents()


def test_dragging_the_edge_makes_the_photo_bigger_on_every_page(win):
    from shottag import settings
    page = win.page
    win.resize(1500, 900)
    QApplication.processEvents()
    wide, high = page.panel.width(), page.picture.height()
    assert wide == 280
    drag(page.grip, 200)
    assert page.panel.width() == 480 and page.picture.height() > high * 1.5 and page.picture.width() > 440
    assert settings.load()["side_width"] == 480
    win.find()
    win.search_box.setText("b2")
    win.search_page.search()
    QApplication.processEvents()
    assert win.search_page.card.width() == 480 and win.search_page.picture.height() > 250
    win.go(win.PHOTOS)
    drag(page.grip, 5000)
    assert page.grid.width() >= 200 and page.panel.width() < page.width() * .7          # the photos keep their room
    QTest.mouseDClick(page.grip, Qt.LeftButton)
    assert page.panel.width() == 280 and settings.load()["side_width"] == 280
    page.grip.setFocus()
    QTest.keyClick(page.grip, Qt.Key_Left)
    assert page.panel.width() == 320


def test_a_small_window_takes_the_width_back_without_forgetting_it(win):
    win.resize(1600, 900)
    QApplication.processEvents()
    drag(win.page.grip, 400)
    wide = win.page.panel.width()
    assert wide > 600
    win.resize(1040, 720)
    QApplication.processEvents()
    assert win.width() == 1040 and win.page.panel.width() < wide and win.page.grid.width() >= 200
    win.resize(1600, 900)
    QApplication.processEvents()
    assert win.page.panel.width() == wide


# --- names and words written into a HEIC photo

@pytest.mark.parametrize("turn", [1, 6, 8, 3])
def test_a_heic_photo_is_written_and_undone_like_a_jpeg(start, tmp_path, turn):  # noqa: F811
    """As phones make them: the pixels lie on their side and the file says how to turn them."""
    from helpers.media import exiftool_json
    from shottag import people, proposals as P, writer
    lib = tmp_path / "Lake"
    p = heic(lib / "phone.heic")
    exif = Image.Exif()
    exif[274] = turn
    img = Image.open(p).convert("RGB")
    img.save(p, exif=exif.tobytes(), quality=95)
    up = faces.load_image(p, 400)
    assert up.size == ((300, 400) if turn in (6, 8) else (400, 300))
    w = start()
    w.load_folder(lib, show_progress=False)
    idx, rng = w.face_index(), np.random.default_rng(3)
    where = dict(x=.3, y=.2, w=.1, h=.2)                                # on the photo seen upright
    idx.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) VALUES (?,?,?,?,?,?,.9,?,'Odile',?,?)",
                   (str(p), people.stamp(p), *where.values(), people.unit(rng.standard_normal(512)).astype(np.float32).tobytes(), *up.size))
    w.update_people()
    w.proposals.append(P.Proposal(str(p), P.DATE, "2024:05:12 10:00:00", status="accepted"))
    w.proposals.append(P.Proposal(str(p), P.WORDS, ["lake"], status="accepted"))
    for x in w.proposals:
        x.status = "accepted"
    before, pixels = tree_hashes(lib), np.asarray(up)
    [batch] = w.write_accepted(confirm=lambda d: True).batches
    t = exiftool_json(p, "XMP-dc:Subject", "XMP-iptcExt:PersonInImage", "EXIF:DateTimeOriginal", "XMP-mwg-rs:all")
    assert t["PersonInImage"] in ("Odile", ["Odile"]) and sorted(t["Subject"]) == ["Odile", "lake"] and t["DateTimeOriginal"] == "2024:05:12 10:00:00"
    assert np.array_equal(np.asarray(faces.load_image(p, 400)), pixels)          # the picture is the same
    w.load_folder(lib, show_progress=False)
    [region] = w.items[0].regions
    back = faces.to_upright(region, w.items[0].orientation)
    assert region["name"] == "Odile" and abs(back["x"] - .3) < .001 and abs(back["y"] - .2) < .001
    assert all(m == "Restored." for _p, m in writer.undo(batch, w.journal()))
    after = tree_hashes(lib)
    assert {k: after[k] for k in before} == before
