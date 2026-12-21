"""Writing never damages an original: picture data byte-identical after an in-file write, whole
file identical in sidecar mode, every value reads back through ExifTool and Exiv2, undo restores
every file exactly (by hash), and the dry run touches nothing."""
import shutil
from pathlib import Path
import pytest
from helpers.media import (make_photo, sha256, tree_hashes, image_data_hash, pixels, exiv2_values,
                           exiftool_json)
from shottag import writer, scan, journal, proposals as P
from shottag.exif import ExifTool

FORMATS = [".jpg", ".png", ".tif", ".webp"]
VALUES = [
    (P.DATE, "1987:07:14 15:30:00"),
    (P.GPS, [-33.8567844, 151.2152967]),
    (P.FAVOURITE, True),
    (P.PEOPLE, ["Anaïs Dupont", "Jan, de Vries"]),
    (P.REGIONS, [dict(name="Anaïs Dupont", x=0.3, y=0.4, w=0.2, h=0.25)]),
]


def library(tmp_path, n_each=1):
    lib = tmp_path / "lib"
    for ext in FORMATS:
        for i in range(n_each):
            make_photo(lib / "2019 été" / f"photo é {i}{ext}", date="2015:03:01 10:00:00", seed=i)
    return lib


def accepted(items):
    out = []
    for it in items:
        for f, v in VALUES:
            out.append(P.Proposal(str(it.path), f, v, status="accepted", group=it.folder))
    return out


def write_all(lib, mode):
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        props = accepted(items)
        plans = writer.plan(props, {str(i.path): i for i in items}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, size_of=lambda p: (64, 48))
    return items, plans, batch, j


def check_values(path, regions=True):
    """Every value written reads back through ExifTool and through Exiv2."""
    m = exiftool_json(path, "DateTimeOriginal", "GPSLatitude", "GPSLongitude", "Rating", "PersonInImage", "RegionInfo")
    assert str(m["DateTimeOriginal"])[:19] == "1987:07:14 15:30:00"
    assert abs(m["GPSLatitude"] - -33.8567844) < 1e-6 and abs(m["GPSLongitude"] - 151.2152967) < 1e-6
    assert m["Rating"] == 5
    assert sorted(m["PersonInImage"]) == ["Anaïs Dupont", "Jan, de Vries"]
    assert [r["Name"] for r in m["RegionInfo"]["RegionList"]] == ["Anaïs Dupont"]
    x = exiv2_values(path)
    assert x["date"] == "1987:07:14 15:30:00"
    assert abs(x["gps"][0] - -33.8567844) < 1e-5 and abs(x["gps"][1] - 151.2152967) < 1e-5
    assert x["rating"] == 5
    assert sorted(x["people"]) == ["Anaïs Dupont", "Jan, de Vries"]
    if regions:
        assert x["regions"] == ["Anaïs Dupont"]


def test_dry_run_touches_nothing(tmp_path):
    lib = library(tmp_path)
    before = tree_hashes(lib)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    plans = writer.plan(accepted(items), {str(i.path): i for i in items}, writer.INFILE)
    assert len(plans) == len(FORMATS) and all(p.possible for p in plans)
    # the five proposed values, and the people's names as keywords
    assert all(sorted(f for f, _o, _n in p.changes) == sorted([f for f, _ in VALUES] + [P.KEYWORDS]) for p in plans)
    for p in plans:
        assert writer.assignments(p)
    assert tree_hashes(lib) == before


def test_sidecar_mode_leaves_every_original_identical(tmp_path):
    lib = library(tmp_path)
    before = tree_hashes(lib)
    items, plans, batch, j = write_all(lib, writer.SIDECAR)
    assert all(p.message.startswith("Written in the sidecar") for p in plans), [p.message_args for p in plans]
    after = tree_hashes(lib)
    for rel, h in before.items():
        assert after[rel] == h, f"{rel} changed in sidecar mode"
    assert sorted(set(after) - set(before)) == sorted(r + ".xmp" for r in before)
    for it in items:
        check_values(it.sidecar)


@pytest.mark.parametrize("ext", FORMATS)
def test_in_file_keeps_picture_data_byte_identical(tmp_path, ext):
    lib = tmp_path / "lib"
    src = make_photo(lib / "2020" / f"a{ext}", date="2001:01:01 00:00:00")
    data, px = image_data_hash(src), pixels(src)
    items, plans, batch, j = write_all(lib, writer.INFILE)
    assert plans[0].message == "Written in the file.", plans[0].message_args
    assert image_data_hash(src) == data
    assert pixels(src) == px
    check_values(src)


@pytest.mark.parametrize("mode", [writer.SIDECAR, writer.INFILE])
def test_undo_restores_every_file_by_hash(tmp_path, mode):
    lib = library(tmp_path, n_each=2)
    # One sidecar exists already, written by another program: undo must give it back exactly.
    old_car = next(lib.rglob("*.jpg")).with_name(next(lib.rglob("*.jpg")).name + ".xmp")
    from helpers.media import EXIFTOOL, run
    run([EXIFTOOL, "-o", old_car, "-XMP-dc:Title=keep me", "-XMP-xmp:Rating=2"])
    before = tree_hashes(lib)
    items, plans, batch, j = write_all(lib, mode)
    assert tree_hashes(lib) != before
    results = writer.undo(batch, j)
    assert results and all(m == "Restored." for _, m in results), results
    assert tree_hashes(lib) == before


def test_undo_refuses_a_file_changed_since(tmp_path):
    lib = library(tmp_path)
    items, plans, batch, j = write_all(lib, writer.INFILE)
    victim = items[0].path
    with open(victim, "ab") as f:
        f.write(b"\0")
    changed = sha256(victim)
    results = dict(writer.undo(batch, j))
    assert results[str(victim)] == "Not restored: the file changed after ShotTag wrote it."
    assert sha256(victim) == changed
    assert sum(m == "Restored." for m in results.values()) == len(items) - 1


def test_journal_keeps_old_values(tmp_path):
    lib = library(tmp_path)
    items, plans, batch, j = write_all(lib, writer.INFILE)
    entries = j.entries(batch)
    assert len(entries) == len(FORMATS)
    for e in entries:
        ch = {c[0]: c for c in e["changes"]}
        assert ch[P.DATE][1] == "2015:03:01 10:00:00" and ch[P.DATE][2] == "1987:07:14 15:30:00"
        assert e["before_hash"] and e["after_hash"] and e["before_hash"] != e["after_hash"]
        # no copy of the original: the journal keeps only the bytes that differ
        assert e["backup"] is None and e["patch"] is not None
        assert len(e["patch"]) < Path(e["path"]).stat().st_size


def test_no_copy_of_the_original_is_kept(tmp_path):
    """In-file writing keeps no backup copy anywhere: only the old metadata, a small part of
    a full-size photo, is in the journal. Undo still gives the file back exactly."""
    import os
    from shottag import tools
    src = make_photo(tmp_path / "lib" / "big.jpg", w=2400, h=1600, date="2015:03:01 10:00:00")
    before = sha256(src)
    items, plans, batch, j = write_all(tmp_path / "lib", writer.INFILE)
    assert plans[0].message == "Written in the file."
    data = tools.app_data()
    copies = [p for p in data.rglob("*") if p.is_file() and p.stat().st_size >= src.stat().st_size // 2]
    assert copies == [], copies                                   # nothing near the photo's size
    assert not any(sha256(p) == before for p in data.rglob("*") if p.is_file())
    assert not list(src.parent.glob("*.shottag-*"))               # no temporary file left beside it
    e = j.entries(batch)[0]
    assert len(e["patch"]) < src.stat().st_size // 20, len(e["patch"])
    assert all(m == "Restored." for _, m in writer.undo(batch, j))
    assert sha256(src) == before


def test_failed_write_restores_the_file(tmp_path):
    lib = tmp_path / "lib"
    src = make_photo(lib / "a.jpg")
    before = sha256(src)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        bad = P.Proposal(str(src), P.DATE, "not a date at all", status="accepted")
        plans = writer.plan([bad], {str(i.path): i for i in items}, writer.INFILE)
        writer.apply(plans, journal.Journal(), et)
    assert plans[0].message.startswith("Failed, file restored")
    assert sha256(src) == before


def test_formats_that_cannot_hold_metadata_are_reported(tmp_path):
    f = tmp_path / "clip.avi"
    f.write_bytes(b"RIFF\0\0\0\0AVI ")
    plans = writer.plan([P.Proposal(str(f), P.GPS, [1.0, 2.0], status="accepted")], {}, writer.INFILE)
    assert not plans[0].possible
    assert plans[0].message_args == {"ext": "AVI"}


def test_a_png_reads_its_size(tmp_path):
    """PNG files have no File:ImageWidth: their size comes from ExifTool's ImageSize."""
    f = make_photo(tmp_path / "a.png", w=64, h=48)
    with ExifTool() as et:
        it = scan.read_items([f], tmp_path, et)[0]
    assert (it.width, it.height) == (64, 48)
