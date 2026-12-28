"""A camera folder, whole, on invented files: scan it, use the album suggested, apply, then undo from the journal back
to the very same bytes. Through the window, as a user does."""
import datetime as dt
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import moves, people
from test_scores import no_network      # noqa: F401
from test_shell import start            # noqa: F401

HOME = (50.70, 4.60)
AWAY = (41.15, -8.61)


@pytest.fixture
def camera(tmp_path):
    """(folder, days at home, a weekend away)"""
    cam, home, trip = tmp_path / "Camera", [], []
    (tmp_path / "Pictures").mkdir()
    for d in range(10):
        t = dt.datetime(2024, 10, 1 + d, 18)
        home.append(make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=HOME, seed=d))
    for k in range(20):
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(hours=2.4 * k)
        trip.append(make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=AWAY, seed=100 + k))
    return cam, home, trip


@pytest.fixture
def opened(start, camera, tmp_path):  # noqa: F811
    """The folder scanned with "Organize: Yes"; the page is on the album suggested."""
    def new():
        w = start()
        w.settings.update(pictures_root=str(tmp_path / "Pictures"), mode="infile", screenshots_folder=str(tmp_path / "Pictures" / "Screenshots"))
        w.start_scan(camera[0], organize=True, faces=False)
        return w, w.pages[w.PHOTOS - 1]
    return new


def pictures(root):
    return {k: v for k, v in tree_hashes(root).items() if ".shottag" not in k and k.startswith(("Camera", "Pictures"))}


def test_sort_a_camera_folder_then_undo_everything(opened, camera, tmp_path):
    cam, home, trip = camera
    before = pictures(tmp_path)
    w, page = opened()
    assert sorted(page.shown()) == sorted(map(str, trip)) and page.session.suggested(page.folder)
    page.session.rename(page.folder, "Week-end à Porto")          # renamed by you
    page.use()
    page.select(str(trip[3]))
    page.mark("Cover")
    page.select(str(trip[3]), str(trip[5]))
    page.mark("Wallpaper")
    assert pictures(tmp_path) == before                          # reading, proposing and staging touch nothing
    assert w.write_accepted(confirm=lambda d: False) is None and pictures(tmp_path) == before
    assert w.write_accepted(confirm=lambda d: True)
    folder = tmp_path / "Pictures" / "2024" / "2024-11-05 to 07 - Week-end à Porto"
    assert sorted(p.name for p in folder.glob("*.jpg")) == sorted(p.name for p in trip)
    assert all(p.exists() for p in home) and not any(p.exists() for p in trip)        # ordinary days stay where they were
    for n, roles in ((3, ["Cover", "Wallpaper"]), (5, ["Wallpaper"]), (0, None)):
        t = exiftool_json(folder / trip[n].name, "XMP-iptcExt:Event", "XMP-dc:Subject", "XMP-shottag:Role")
        assert t["Event"] == folder.name and "Travel" in t["Subject"] and t.get("Role") in (roles, roles and roles[0])
    page = w.journal_page
    page.reload()
    page.ask = lambda *a: True
    assert len(page.rows) == 1                                    # one yes, one line in the journal, one undo
    page.undo()
    assert pictures(tmp_path) == before                          # every byte back where it was


def test_an_album_you_do_not_use_is_not_moved(opened, tmp_path):
    before = pictures(tmp_path)
    w, page = opened()
    assert w.staged_count() == 0
    w.write_accepted(confirm=lambda d: True)
    assert pictures(tmp_path) == before


def test_screenshots_go_to_their_folder_and_received_ones_can_go_to_the_bin(opened, camera, tmp_path, monkeypatch):
    cam = camera[0]
    shot, got = cam / "2024-11-06 12.00.00.png", cam / "IMG-20241105-WA0001.jpg"
    Image.new("RGB", (1080, 2400), (250, 250, 250)).save(shot)
    Image.new("RGB", (800, 800), (200, 30, 30)).save(got, quality=70)
    binned = []

    def fake_bin(paths):
        binned.extend(Path(p).name for p in paths)
        for p in paths:
            Path(p).unlink()
        return True
    monkeypatch.setattr(moves, "_recycle", fake_bin)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda p: True)
    w, page = opened()
    page.open("shots")
    assert page.shown() == [str(shot)]
    page.use()
    page.open("junk")
    assert page.shown() == []                                      # without Cloud AI, a flat picture from a chat is not called junk
    page.open(None)
    page.select(str(got))
    page.bin()
    assert binned == [] and got.exists() and shot.exists()
    w.write_accepted(confirm=lambda d: True)
    assert (tmp_path / "Pictures" / "Screenshots" / shot.name).is_file() and not shot.exists() and binned == [got.name]


def test_people_named_in_the_face_index_count_as_a_reason(opened, camera):
    """A face named in ShotTag (in its own index, not in the file) on a picture taken at home the morning the trip
    starts: the photo stays out of the album, which offers to take it."""
    cam, home, trip = camera
    t = dt.datetime(2024, 11, 5, 7, 30)
    morning = make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=HOME, seed=77)
    idx = people.FaceIndex()
    vec = np.ones(512, "float32") / np.sqrt(512)
    for p in [morning] + trip[:4]:
        idx.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (str(p), "1:1", .5, .5, .2, .2, .99, vec.tobytes(), "Ana Lopes", 64, 48))
    idx.close()
    w, page = opened()
    key, why = page.session.might(str(morning))
    assert key == page.folder and "people of this album" in why
    assert str(morning) not in page.shown() and w.staged_count() == 0      # a proposal: you decide
