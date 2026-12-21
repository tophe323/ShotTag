"""The whole "Sort my pictures" flow on invented files: read a camera folder, propose albums,
move what you accepted into album folders, write each album's name into its files, and undo it
all back to the very same bytes."""
import datetime as dt
from pathlib import Path
from helpers.media import make_photo, sha256, tree_hashes
from shottag import journal, library, sortflow
from shottag.exif import ExifTool

HOME = (50.70, 4.60)
AWAY = (41.15, -8.61)
LAYOUT = library.default_layout("fr")


def camera(tmp_path):
    cam = tmp_path / "Camera"
    made = []
    for d in range(10):                                   # ordinary days at home
        t = dt.datetime(2024, 10, 1 + d, 18)
        made.append(make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"),
                               gps=HOME, seed=d))
    trip = []
    for k in range(20):                                   # a weekend away: 20 photos
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(hours=2.4 * k)
        trip.append(make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"),
                               gps=AWAY, seed=100 + k))
    return cam, made, trip


def pictures(root):
    return {k: v for k, v in tree_hashes(root).items() if ".shottag" not in k and not k.startswith("appdata")}


def test_sort_a_camera_folder_then_undo_everything(tmp_path):
    cam, home, trip = camera(tmp_path)
    root = tmp_path / "Pictures"
    root.mkdir()
    before = pictures(tmp_path)
    with ExifTool() as et:
        flow = sortflow.Flow(cam, root, LAYOUT, et=et)
        flow.read()
        assert len(flow.plan.events) == 1
        album = flow.plan.events[0]
        assert [i.path for i in album.items] == trip
        album.name = "Week-end à Porto"                       # renamed by you
        assert pictures(tmp_path) == before                  # reading and proposing touched nothing
        j = journal.Journal()
        done = flow.apply(j, mode="infile", confirm_delete=lambda text: False)
    folder = root / "2024" / "2024-11-05 au 07 - Week-end à Porto"
    assert sorted(p.name for p in folder.glob("*.jpg")) == sorted(p.name for p in trip)
    assert all(p.exists() for p in home)                        # ordinary days stay where they were
    assert not any(p.exists() for p in trip)
    with ExifTool() as et:
        from shottag import scan
        moved = scan.read_items(sorted(folder.glob("*.jpg")), folder, et)
    assert {i.event for i in moved} == {"2024-11-05 au 07 - Week-end à Porto"}
    results = sortflow.undo(done, journal.Journal())
    assert all(m == "Restored." for _p, m in results), results
    assert pictures(tmp_path) == before                          # every byte back where it was


def test_an_album_you_skip_is_not_moved(tmp_path):
    cam, home, trip = camera(tmp_path)
    root = tmp_path / "Pictures"
    root.mkdir()
    before = pictures(tmp_path)
    with ExifTool() as et:
        flow = sortflow.Flow(cam, root, LAYOUT, et=et)
        flow.read()
        flow.plan.events[0].accepted = False
        flow.apply(journal.Journal(), mode="infile", confirm_delete=lambda text: False)
    assert pictures(tmp_path) == before
