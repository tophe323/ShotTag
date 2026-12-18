"""Two guards against a bug that would damage a good photo.

1. Before the written file replaces the original, its picture (or video) data must be the same
   as the original's, compared without metadata. Any difference, or a format where that cannot
   be checked, leaves the original as it was and marks the file failed.
2. After each batch, a copy of the journal is kept beside the photos (.shottag folder). Undo
   works from it alone when the journal on C: is gone. It holds metadata bytes, never photos."""
import os, shutil, sqlite3
from pathlib import Path
import pytest
from helpers.media import make_photo, sha256, image_data_hash, tree_hashes
from helpers.videos import make_video, media_data_hash
from shottag import journal, proposals as P, scan, tools, writer
from shottag.exif import ExifTool

DATE = "1987:07:14 15:30:00"


def write(paths, root, mode="infile"):
    with ExifTool() as et:
        items = scan.read_items(paths, root, et)
        props = [P.Proposal(str(i.path), P.DATE, DATE, status="accepted") for i in items]
        plans = writer.plan(props, {str(i.path): i for i in items}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, root=root, size_of=lambda p: (64, 48))
    return plans, batch, j


def flip_in_picture(path):
    """Changes one byte inside the picture or video data, not in the metadata."""
    data = bytearray(Path(path).read_bytes())
    ext = Path(path).suffix.lower()
    if ext in (".jpg", ".jpeg"):
        sos = data.index(b"\xff\xda")
        i = sos + 2 + int.from_bytes(data[sos + 2:sos + 4], "big") + 10
    elif ext == ".png":
        i = data.index(b"IDAT") + 10
    elif ext == ".gif":
        i = data.rindex(b"\x2c") + 14          # inside the last image's LZW data
    else:                                       # MP4, MOV: inside the mdat box
        i = data.index(b"mdat") + 40
    data[i] ^= 0x01
    Path(path).write_bytes(bytes(data))


@pytest.mark.parametrize("ext", [".jpg", ".png", ".gif", ".mp4"])
def test_a_changed_picture_never_replaces_the_original(tmp_path, monkeypatch, ext):
    f = make_video(tmp_path / f"clip{ext}") if ext == ".mp4" else \
        make_photo(tmp_path / f"photo{ext}", date="2015:03:01 10:00:00", fmt={".gif": "GIF"}.get(ext))
    before = sha256(f)
    real = writer.read_back

    def corrupting(et, target, kind):            # a bug between writing and checking
        if Path(target) != f:
            flip_in_picture(target)
        return real(et, target, kind)
    monkeypatch.setattr(writer, "read_back", corrupting)
    plans, batch, j = write([f], tmp_path)
    assert plans[0].message.startswith("Failed, file restored"), plans[0].message
    assert "picture" in plans[0].message_args["error"]
    assert sha256(f) == before                                   # the original was never replaced
    assert [p.name for p in tmp_path.iterdir() if ".shottag-" in p.name] == []
    e = j.entries(batch)[0]
    assert e["status"] == "failed" and "picture" in e["message"]
    assert all(p.status == "failed" for p in plans[0].proposals)


WRITABLE = [".jpg", ".png", ".tif", ".webp", ".gif", ".mp4", ".mov", ".m4v", ".3gp"]


@pytest.mark.parametrize("ext", WRITABLE)
def test_every_format_passes_the_picture_check_on_a_real_write(tmp_path, ext):
    if ext in (".mp4", ".mov", ".m4v", ".3gp"):
        f = make_video(tmp_path / f"clip{ext}")
        same = media_data_hash
    else:
        f = make_photo(tmp_path / f"photo{ext}", date="2015:03:01 10:00:00",
                       fmt={".gif": "GIF", ".tif": "TIFF", ".webp": "WEBP", ".png": "PNG"}.get(ext))
        same = image_data_hash if ext in (".jpg", ".png") else None
    before_data = same(f) if same else None
    plans, batch, j = write([f], tmp_path)
    assert plans[0].message == "Written in the file.", plans[0].message
    if same:
        assert same(f) == before_data                            # the independent reader agrees
    with ExifTool() as et:
        assert writer.picture_hash(et, f) == writer.picture_hash(et, f)
        assert writer.picture_hash(et, f)                        # the check really ran


def test_a_format_the_check_cannot_read_is_not_written(tmp_path, monkeypatch):
    f = make_photo(tmp_path / "photo.jpg", date="2015:03:01 10:00:00")
    before = sha256(f)
    monkeypatch.setattr(writer, "picture_hash", lambda et, path: None)
    plans, _batch, j = write([f], tmp_path)
    assert plans[0].message.startswith("Failed, file restored")
    assert "could not be checked" in plans[0].message_args["error"]
    assert sha256(f) == before


def test_undo_from_the_journal_copy_beside_the_photos(tmp_path):
    lib = tmp_path / "lib"
    files = [make_photo(lib / "2019 Corse" / f"p{i}.jpg", w=1600, h=1200, date="2015:03:01 10:00:00", seed=i)
             for i in range(3)]
    before = tree_hashes(lib)
    plans, batch, j = write(files, lib)
    assert all(p.message == "Written in the file." for p in plans)
    copy = lib / ".shottag" / "journal.sqlite"
    assert copy.is_file()
    # metadata bytes only: nothing in it near the size of a photo, no photo inside
    with sqlite3.connect(copy) as db:
        blobs = [b for (b,) in db.execute("SELECT patch FROM entries") if b] + \
                [b for (b,) in db.execute("SELECT before_blob FROM entries") if b]
    smallest = min(f.stat().st_size for f in files)
    assert blobs and all(len(b) < smallest // 10 for b in blobs)
    assert copy.stat().st_size < sum(f.stat().st_size for f in files) // 5
    # the copy is not taken for a photo when the folder is read again
    with ExifTool() as et:
        assert sorted(i.path.name for i in scan.scan(lib, et=et)) == ["p0.jpg", "p1.jpg", "p2.jpg"]
    # the journal on C: is lost
    j.close()
    main = tools.app_data() / "journal.sqlite"
    main.unlink()
    assert not main.exists()
    cj = journal.Journal(copy)
    [b] = cj.batches()
    assert b["written"] == 3
    results = writer.undo(b["id"], cj)
    assert all(m == "Restored." for _, m in results), results
    after = tree_hashes(lib)
    assert {k: v for k, v in after.items() if not k.startswith(".shottag")} == before


def test_the_copy_follows_every_batch_and_undo(tmp_path):
    lib = tmp_path / "lib"
    f = make_photo(lib / "a.jpg", date="2015:03:01 10:00:00")
    before = sha256(f)
    _plans, batch, j = write([f], lib)
    copy = lib / ".shottag" / "journal.sqlite"
    assert len(journal.Journal(copy).batches()) == 1
    writer.undo(batch, j)                       # undone from the main journal: the copy says so too
    assert sha256(f) == before
    [b] = journal.Journal(copy).batches()
    assert b["undone"]
    _plans, batch2, _j = write([f], lib)        # a second batch is added, the first one kept
    assert len(journal.Journal(copy).batches()) == 2
