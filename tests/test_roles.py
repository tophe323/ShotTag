"""The part a picture plays, in ShotTag's own XMP field shottag:Role: Cover (one per album),
Favourite, Wallpaper, Print, Share, Private. Marked while reviewing an album, written into the
files when the album is made, read back, undone with the rest. Invented names and files."""
import pytest
from helpers.media import make_photo, sha256, exiftool_json, exiv2
from helpers.videos import make_video
from shottag import journal, proposals as P, scan, writer
from shottag.exif import ExifTool


def write_roles(path, root, roles, mode="infile"):
    with ExifTool() as et:
        items = scan.read_items([path], root, et)
        props = [P.Proposal(str(path), P.ROLES, list(roles), status="accepted")]
        plans = writer.plan(props, {str(i.path): i for i in items}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, root=root)
    return plans[0], batch, j


def roles_of(path, root):
    with ExifTool() as et:
        return scan.read_items([path], root, et)[0].roles


def as_list(v):
    return v if isinstance(v, list) else [v]


@pytest.mark.parametrize("mode", ["infile", "sidecar"])
def test_roles_in_a_photo(tmp_path, mode):
    f = make_photo(tmp_path / "IMG_1.jpg")
    before = sha256(f)
    plan, batch, j = write_roles(f, tmp_path, ["Cover", "Favourite"], mode)
    assert plan.message.startswith("Written"), plan.message
    target = f if mode == "infile" else scan.sidecar_of(f)
    assert sorted(as_list(exiftool_json(target, "XMP-shottag:Role")["Role"])) == ["Cover", "Favourite"]
    assert any(k.startswith("Xmp.shottag.Role") for k in exiv2(target))     # other readers see it
    assert sorted(roles_of(f, tmp_path)) == ["Cover", "Favourite"]
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(f) == before and not scan.sidecar_of(f).exists()


def test_roles_in_a_video(tmp_path):
    v = make_video(tmp_path / "clip.mp4")
    before = sha256(v)
    plan, batch, j = write_roles(v, tmp_path, ["Share"])
    assert plan.message == "Written in the file.", plan.message
    assert roles_of(v, tmp_path) == ["Share"]
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(v) == before


def test_roles_can_be_taken_away_and_the_same_roles_write_nothing(tmp_path):
    f = make_photo(tmp_path / "IMG_2.jpg")
    write_roles(f, tmp_path, ["Wallpaper", "Print"])
    before = sha256(f)
    plan, _b, _j = write_roles(f, tmp_path, ["Print", "Wallpaper"])
    assert plan.message == "Already in the file. Nothing was written." and sha256(f) == before
    write_roles(f, tmp_path, ["Print"])
    assert roles_of(f, tmp_path) == ["Print"]
    write_roles(f, tmp_path, [])
    assert roles_of(f, tmp_path) == []


def test_unknown_roles_are_refused():
    with pytest.raises(ValueError):
        P.check_roles(["Cover", "Wallpapr"])
    assert P.check_roles(["Private", "Cover"]) == ["Cover", "Private"]      # in a fixed order
