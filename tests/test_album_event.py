"""The album's name in each file that joins it: XMP-iptcExt:Event, the IPTC field for "the event
at which the photo was taken", shown by Lightroom Classic in its IPTC Extension panel. Written like
every other value: read back by two readers, undone by hash. Invented names."""
from pathlib import Path
import pytest
from helpers.media import make_photo, sha256, exiftool_json, exiv2
from helpers.videos import make_video
from shottag import journal, proposals as P, scan, writer
from shottag.exif import ExifTool

NAME = "2024-11-05 au 07 - Week-end à Porto"


def write_event(paths, root, mode):
    with ExifTool() as et:
        items = scan.read_items(paths, root, et)
        props = [P.Proposal(str(i.path), P.EVENT, NAME, status="accepted") for i in items]
        plans = writer.plan(props, {str(i.path): i for i in items}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, root=root)
    return plans, batch, j


@pytest.mark.parametrize("mode", ["infile", "sidecar"])
def test_album_name_in_a_photo(tmp_path, mode):
    f = make_photo(tmp_path / "IMG_1.jpg")
    before = sha256(f)
    plans, batch, j = write_event([f], tmp_path, mode)
    assert plans[0].message.startswith("Written"), plans[0].message
    target = f if mode == "infile" else scan.sidecar_of(f)
    assert exiftool_json(target, "XMP-iptcExt:Event")["Event"] == NAME
    ev = exiv2(target)["Xmp.iptcExt.Event"]                            # a language alternative
    assert (list(ev.values()) if isinstance(ev, dict) else [ev.split(" ", 1)[-1]]) == [NAME]
    with ExifTool() as et:
        assert scan.read_items([f], tmp_path, et)[0].event == NAME
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(f) == before and not scan.sidecar_of(f).exists()


def test_album_name_in_a_video(tmp_path):
    v = make_video(tmp_path / "clip.mp4")
    before = sha256(v)
    plans, batch, j = write_event([v], tmp_path, "infile")
    assert plans[0].message == "Written in the file.", plans[0].message
    assert exiftool_json(v, "XMP-iptcExt:Event")["Event"] == NAME
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(v) == before
