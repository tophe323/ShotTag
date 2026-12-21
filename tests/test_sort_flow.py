"""The whole "Sort my pictures" flow on invented files: read a camera folder, propose albums,
move what you accepted into album folders, write each album's name into its files, and undo it
all back to the very same bytes."""
import datetime as dt
from pathlib import Path
import numpy as np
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
    assert all("Travel" in i.keywords for i in moved)          # away from home: a trip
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


def test_screenshots_kept_go_to_their_folder_and_received_ones_can_go_to_the_bin(tmp_path, monkeypatch):
    from PIL import Image
    from shottag import moves
    cam, home, trip = camera(tmp_path)
    shot = cam / "2024-11-06 12.00.00.png"
    Image.new("RGB", (1080, 2400), (250, 250, 250)).save(shot)
    got = cam / "IMG-20241105-WA0001.jpg"
    Image.new("RGB", (800, 800), (200, 30, 30)).save(got, quality=70)
    root = tmp_path / "Pictures"
    root.mkdir()
    shots_folder = tmp_path / "Pictures" / "Screenshots"
    binned = []

    def fake_bin(paths):
        binned.extend(paths)
        for p in paths:
            Path(p).unlink()
        return True
    monkeypatch.setattr(moves, "_recycle", fake_bin)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda p: True)
    with ExifTool() as et:
        flow = sortflow.Flow(cam, root, LAYOUT, et=et)
        flow.screenshots_folder = shots_folder
        flow.read()
        assert [s.path for s in flow.suggestions["screenshots"]] == [shot]
        assert [s.path for s in flow.suggestions["received"]] == [got]      # without the model: received, not a meme
        flow.suggestions["screenshots"][0].decision = "keep"
        flow.suggestions["received"][0].decision = "delete"
        for s in flow.suggestions["quality"]:
            s.decision = "keep"
        asked = []
        flow.apply(journal.Journal(), mode="infile", confirm_delete=lambda text: asked.append(text) or True)
    assert (shots_folder / shot.name).is_file() and not shot.exists()
    assert [Path(p).name for p in binned] == [got.name] and asked


def test_people_named_in_the_face_index_count_as_a_reason(tmp_path):
    """A face named in ShotTag (local index, not in the file) on a picture taken at home the
    morning the trip starts: offered to the album, with the name shown in the reason."""
    import datetime as dt
    from shottag import people, sortui
    cam, home, trip = camera(tmp_path)
    t = dt.datetime(2024, 11, 5, 7, 30)
    morning = make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=HOME, seed=77)
    idx = people.FaceIndex()
    vec = np.ones(512, "float32") / np.sqrt(512)
    for p in [morning] + trip[:4]:
        idx.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (str(p), "1:1", .5, .5, .2, .2, .99, vec.tobytes(), "Ana Lopes", 64, 48))
    idx.close()
    root = tmp_path / "Pictures"
    root.mkdir()
    with ExifTool() as et:
        flow = sortflow.Flow(cam, root, LAYOUT, et=et)
        flow.read()
    [ev] = flow.plan.events
    [e] = [e for e in ev.edge if e.item.path == morning]
    assert e.reason == "same_people" and e.people == ["Ana Lopes"]
    assert "Ana Lopes" in sortui.reason_text(e)
    assert e.include is None                                      # a proposal: you decide
