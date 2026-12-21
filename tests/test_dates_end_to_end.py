"""The smallest whole path: scan a library, propose dates from folder names, accept, write a
sidecar, read it back, undo."""
from pathlib import Path
from helpers.media import make_photo, tree_hashes, exiv2_values, exiftool_json
from shottag import scan, proposals as P, writer, journal
from shottag.exif import ExifTool


def test_scan_finds_photos_first_in_all_subfolders(tmp_path):
    lib = tmp_path / "lib"
    (lib / "a" / "b").mkdir(parents=True)
    (lib / "a" / "b" / "clip.mp4").write_bytes(b"\0\0\0\x18ftypmp42")
    make_photo(lib / "z" / "photo.jpg")
    make_photo(lib / "a" / "b" / "ünï cödé.png", fmt="PNG")
    (lib / "notes.txt").write_text("x")
    paths = scan.list_media(lib)
    assert [p.name for p in paths] == ["ünï cödé.png", "photo.jpg", "clip.mp4"]


def test_folder_dates_proposed_written_and_undone(tmp_path):
    lib = tmp_path / "lib"
    ok = make_photo(lib / "2022-05 - Malaga & Barcelona" / "fine.jpg", date="2022:05:14 18:00:00")
    none = make_photo(lib / "2022-05 - Malaga & Barcelona" / "nodate.jpg")
    scanned = make_photo(lib / "1987 - Vacances" / "scan.jpg", date="2015:03:01 21:10:00")
    clock = make_photo(lib / "Noël 2010" / "old cam.jpg", date="2000:01:01 00:03:00")
    nofolder = make_photo(lib / "Divers" / "x.jpg")
    before = tree_hashes(lib)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        props = {p.path: p for p in P.propose_dates(items)}
        assert str(ok) not in props and str(nofolder) not in props
        assert props[str(none)].new == "2022:05:01 12:00:00" and props[str(none)].why == "missing"
        assert props[str(scanned)].new == "1987:01:01 21:10:00" and props[str(scanned)].why == "outside"
        assert props[str(clock)].why == "camera_default" and props[str(clock)].new == "2010:12:18 12:00:00"
        for p in props.values():
            p.status = "accepted"
        plans = writer.plan(list(props.values()), {str(i.path): i for i in items}, writer.SIDECAR)
        j = journal.Journal()
        batch = writer.apply(plans, j, et)
    for path, p in props.items():
        car = path + ".xmp"
        assert exiftool_json(car, "DateTimeOriginal")["DateTimeOriginal"] == p.new
        assert exiv2_values(car)["date"] == p.new
    after = tree_hashes(lib)
    assert all(after[k] == v for k, v in before.items())
    assert all(m == "Restored." for _, m in writer.undo(batch, j))
    assert tree_hashes(lib) == before


def test_rescan_sees_the_sidecar(tmp_path):
    lib = tmp_path / "lib"
    make_photo(lib / "2011-08 Texel" / "a.jpg")
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        props = P.propose_dates(items)
        assert len(props) == 1
        props[0].status = "accepted"
        writer.apply(writer.plan(props, {str(i.path): i for i in items}, writer.SIDECAR), journal.Journal(), et)
        again = scan.scan(lib, et=et)
    assert again[0].date == "2011:08:01 12:00:00"
    assert P.propose_dates(again) == []


def test_the_chosen_folder_s_own_name_gives_the_date(tmp_path):
    """You pick the event folder itself ("2024-11-05 au 07 - Porto"), its pictures in a camera
    subfolder: the chosen folder's name still dates them."""
    from helpers.media import make_photo
    from shottag import proposals as P, scan
    from shottag.exif import ExifTool
    event = tmp_path / "2024-11-05 au 07 - Porto"
    f = make_photo(event / "Phone" / "IMG_0001.jpg")
    with ExifTool() as et:
        items = scan.scan(event, et=et)
    props = P.propose_dates(items)
    assert [Path(p.path).name for p in props] == ["IMG_0001.jpg"]
    assert props[0].new.startswith("2024:11:05")
