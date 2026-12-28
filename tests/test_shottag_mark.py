"""ShotTag's own mark in each file it writes: which version wrote it (XMP-shottag:Version) and
which analyses the file has been through (XMP-shottag:Done, "seen-1"...). A later build reads
the mark: what this build already did to a file is not proposed again, what a new analysis adds
is. Other programs read the field as any XMP; Undo removes it with the rest. Invented names."""
import pytest
from helpers.media import make_photo, sha256, exiftool_json, exiv2
from helpers.videos import make_video
from shottag import config, journal, proposals as P, scan, writer
from shottag.exif import ExifTool

NAME = "2024-11-05 au 07 - Week-end à Porto"


def write(paths, root, mode="infile", ran=(), field=P.EVENT, value=NAME):
    with ExifTool() as et:
        items = scan.read_items(paths, root, et)
        for i in items:
            i.ran = set(ran)
        props = [P.Proposal(str(i.path), field, value, status="accepted") for i in items]
        plans = writer.plan(props, {str(i.path): i for i in items}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, root=root)
    return plans, batch, j


def read(path, root):
    with ExifTool() as et:
        return scan.read_items([path], root, et)[0]


def as_list(v):
    return v if isinstance(v, list) else [v]


@pytest.mark.parametrize("mode", ["infile", "sidecar"])
def test_a_written_photo_carries_the_mark(tmp_path, mode):
    f = make_photo(tmp_path / "IMG_1.jpg")
    before = sha256(f)
    plans, batch, j = write([f], tmp_path, mode, ran={"dates", "seen"})
    assert plans[0].message.startswith("Written"), plans[0].message
    target = f if mode == "infile" else scan.sidecar_of(f)
    # any ExifTool, without ShotTag's definitions, reads it
    tags = exiftool_json(target, "XMP-shottag:all")
    assert tags["Version"] == config.VERSION
    assert sorted(as_list(tags["Done"])) == [f"dates-{config.MARKS['dates']}", f"seen-{config.MARKS['seen']}"]
    # and so does Exiv2, the other common reader
    assert any(k.startswith("Xmp.shottag.Version") for k in exiv2(target))
    it = read(f, tmp_path)
    assert it.shottag_version == config.VERSION
    assert set(it.done) == {f"dates-{config.MARKS['dates']}", f"seen-{config.MARKS['seen']}"}
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(f) == before and not scan.sidecar_of(f).exists()


def test_a_written_video_carries_the_mark(tmp_path):
    v = make_video(tmp_path / "clip.mp4")
    before = sha256(v)
    plans, batch, j = write([v], tmp_path, ran={"dates"})
    assert plans[0].message == "Written in the file.", plans[0].message
    assert exiftool_json(v, "XMP-shottag:all")["Version"] == config.VERSION
    it = read(v, tmp_path)
    assert it.shottag_version == config.VERSION and it.done == [f"dates-{config.MARKS['dates']}"]
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(v) == before


def test_the_mark_adds_up_and_a_newer_analysis_replaces_the_older(tmp_path, monkeypatch):
    f = make_photo(tmp_path / "IMG_2.jpg")
    write([f], tmp_path, ran={"dates", "seen"})
    monkeypatch.setitem(config.MARKS, "seen", config.MARKS["seen"] + 1)
    write([f], tmp_path, ran={"places", "seen"}, field=P.FAVOURITE, value=True)
    assert set(read(f, tmp_path).done) == {f"dates-{config.MARKS['dates']}", f"places-{config.MARKS['places']}",
                                           f"seen-{config.MARKS['seen']}"}


def test_nothing_is_written_only_for_the_mark(tmp_path):
    f = make_photo(tmp_path / "IMG_3.jpg")
    write([f], tmp_path, ran={"seen"}, field=P.WORDS, value=["beach"])
    before = sha256(f)
    plans, _b, _j = write([f], tmp_path, ran={"seen", "dates"}, field=P.WORDS, value=["beach"])   # already there
    assert plans[0].message == "Already in the file. Nothing was written."
    assert sha256(f) == before


def test_what_this_build_already_did_is_not_done_again():
    it = scan.Item(scan.Path("x.jpg"), (), "photo")
    assert P.needs(it, "seen")                                        # never seen by ShotTag
    it.done = [f"seen-{config.MARKS['seen'] - 1}"]
    assert P.needs(it, "seen")                                        # seen by an older analysis
    it.done = [f"seen-{config.MARKS['seen']}"]
    assert not P.needs(it, "seen")                                    # already done by this one
    assert P.needs(it, "places")


def test_an_unknown_mark_from_a_newer_build_is_kept(tmp_path, monkeypatch):
    f = make_photo(tmp_path / "IMG_4.jpg")
    monkeypatch.setitem(config.MARKS, "future", 1)
    write([f], tmp_path, ran={"future"})
    monkeypatch.delitem(config.MARKS, "future")
    write([f], tmp_path, ran={"dates"}, field=P.FAVOURITE, value=True)
    assert set(read(f, tmp_path).done) == {"future-1", f"dates-{config.MARKS['dates']}"}
