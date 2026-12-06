"""Video GPS. Each kind of video either gets a position that reads back (ExifTool, and the
MP4 box reader in helpers) with its picture, sound and telemetry samples untouched, or is
reported "not possible" by name. Never silently nothing."""
import pytest
from helpers import videos as V
from helpers.media import sha256, tree_hashes, exiftool_json, exiv2_values
from shottag import scan, writer, journal, places, proposals as P
from shottag.exif import ExifTool

POS = (43.7101728, 7.2619532)
WRITABLE = {"phone.mp4", "camera.mov", "itunes.m4v", "old phone.3gp", "GOPR0001.MP4", "DJI_0001.MP4"}
NOT_POSSIBLE = {"camcorder.avi": "AVI", "camcorder.mts": "MTS", "dvd.mpg": "MPG", "windows.wmv": "WMV",
                "download.mkv": "MKV"}


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    src = tmp_path_factory.mktemp("videos_src")
    names = {"phone.mp4": ".mp4", "camera.mov": ".mov", "itunes.m4v": ".m4v", "old phone.3gp": ".3gp",
             "camcorder.avi": ".avi", "camcorder.mts": ".mts", "dvd.mpg": ".mpg", "windows.wmv": ".wmv",
             "download.mkv": ".mkv"}
    for name in names:
        V.make_video(src / name)
    V.make_gopro_like(src / "GOPR0001.MP4", 45.9237, 6.8694)
    V.make_dji_like(src / "DJI_0001.MP4")
    return src


def library(made, tmp_path):
    import shutil
    lib = tmp_path / "lib" / "2021-08 Nice"
    shutil.copytree(made, lib)
    return lib.parent


def gps_proposals(items):
    return [P.Proposal(str(i.path), P.GPS, list(POS), status="accepted", group=i.folder) for i in items]


def test_every_video_kind_in_file(made, tmp_path):
    lib = library(made, tmp_path)
    before = tree_hashes(lib)
    media = {p.name: V.media_data_hash(p) for p in lib.rglob("*") if p.suffix.lower() in (".mp4", ".mov", ".m4v", ".3gp")}
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        assert {i.path.name for i in items} == WRITABLE | set(NOT_POSSIBLE)
        plans = writer.plan(gps_proposals(items), {str(i.path): i for i in items}, writer.INFILE)
        j = journal.Journal()
        batch = writer.apply(plans, j, et)
    by = {p.path.name: p for p in plans}
    for name in WRITABLE:
        assert by[name].message == "Written in the file.", (name, by[name].message_args)
        path = lib / "2021-08 Nice" / name
        m = exiftool_json(path, "GPSLatitude", "GPSLongitude", extra=("-api", "QuickTimeUTC"))
        assert abs(m["GPSLatitude"] - POS[0]) < 1e-4 and abs(m["GPSLongitude"] - POS[1]) < 1e-4, name
        own = V.mp4_gps(path)
        assert own.get("udta") and abs(own["udta"][0] - POS[0]) < 1e-3 and abs(own["udta"][1] - POS[1]) < 1e-3, (name, own)
        if not name.endswith(".3gp"):       # 3GP holds it in user data only, like Android phones write it
            assert own.get("keys") and abs(own["keys"][0] - POS[0]) < 1e-4 and abs(own["keys"][1] - POS[1]) < 1e-4, (name, own)
        assert V.media_data_hash(path) == media[name], f"{name}: samples changed"
    for name, ext in NOT_POSSIBLE.items():
        assert not by[name].possible
        assert by[name].message == "Not possible: a {ext} file cannot store this. Nothing was written."
        assert by[name].message_args == {"ext": ext}
        assert sha256(lib / "2021-08 Nice" / name) == before[f"2021-08 Nice\\{name}"]
    # the GoPro's own track is still there and still readable
    g = exiftool_json(lib / "2021-08 Nice" / "GOPR0001.MP4", "GPSLatitude", extra=("-ee3", "-G3", "-a"))
    assert any(k.startswith("Doc") and abs(v - 45.9237) < 1e-4 for k, v in g.items() if k.endswith("GPSLatitude"))
    # every file named in the journal: written or impossible, nothing silent
    entries = {e["path"].split("\\")[-1]: e["status"] for e in j.entries(batch)}
    assert entries == {**{n: "written" for n in WRITABLE}, **{n: "impossible" for n in NOT_POSSIBLE}}
    assert all(m == "Restored." for _, m in writer.undo(batch, j))
    assert tree_hashes(lib) == before


def test_every_video_kind_in_sidecar(made, tmp_path):
    lib = library(made, tmp_path)
    before = tree_hashes(lib)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        plans = writer.plan(gps_proposals(items), {str(i.path): i for i in items}, writer.SIDECAR)
        writer.apply(plans, journal.Journal(), et)
    for p in plans:
        assert p.message.startswith("Written in the sidecar"), p.path.name
        car = str(p.path) + ".xmp"
        m = exiftool_json(car, "GPSLatitude", "GPSLongitude")
        assert abs(m["GPSLatitude"] - POS[0]) < 1e-6
        assert abs(exiv2_values(car)["gps"][1] - POS[1]) < 1e-5
    after = tree_hashes(lib)
    assert all(after[k] == v for k, v in before.items())


def test_gopro_track_becomes_a_proposal(made, tmp_path):
    lib = library(made, tmp_path)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    gopro = next(i for i in items if i.path.name == "GOPR0001.MP4")
    assert gopro.gps is None and abs(gopro.track_gps[0] - 45.9237) < 1e-4
    props = [p for p in places.propose_gps(items) if p.path == str(gopro.path)]
    assert len(props) == 1 and props[0].why == "telemetry"
    assert abs(props[0].new[1] - 6.8694) < 1e-4


def test_video_date_in_file(made, tmp_path):
    lib = library(made, tmp_path)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        phone = [i for i in items if i.path.name == "phone.mp4"]
        props = [P.Proposal(str(phone[0].path), P.DATE, "2021:08:14 18:30:00", status="accepted")]
        plans = writer.plan(props, {str(i.path): i for i in items}, writer.INFILE)
        writer.apply(plans, journal.Journal(), et)
    assert plans[0].message == "Written in the file."
    m = exiftool_json(phone[0].path, "QuickTime:CreateDate", extra=("-api", "QuickTimeUTC"))
    assert m["CreateDate"].startswith("2021:08:14 18:30:00")
