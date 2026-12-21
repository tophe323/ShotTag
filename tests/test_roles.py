"""The part a picture plays, in ShotTag's own XMP field shottag:Role: Cover (one per album),
Favourite, Wallpaper, Print, Share, Private. Marked while reviewing an album, written into the
files when the album is made, read back, undone with the rest. Invented names and files."""
import datetime as dt
import json
import shutil
from pathlib import Path
import pytest
from PIL import Image, ImageDraw
from helpers.media import make_photo, sha256, exiftool_json, exiv2, tree_hashes
from helpers.videos import make_video
from shottag import journal, library, proposals as P, scan, sortflow, writer
from shottag.exif import ExifTool

ROOT = Path(__file__).resolve().parents[1]
COCO = json.loads((ROOT / "tests" / "data" / "coco_tags.json").read_text(encoding="utf-8"))["images"]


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


# --- marking while reviewing an album

class Ev:
    def __init__(self, paths):
        self.items = [scan.Item(Path(p), (), "photo") for p in paths]
        self.edge, self.roles = [], {}


def test_marking_adds_to_all_selected_or_takes_away_when_all_have_it():
    ev = Ev(["a.jpg", "b.jpg", "c.jpg"])
    a, b, c = (i.path for i in ev.items)
    sortflow.toggle_role(ev, [a, b], "Favourite")
    assert sortflow.roles_in(ev, a) == ["Favourite"] and sortflow.roles_in(ev, b) == ["Favourite"]
    sortflow.toggle_role(ev, [a, c], "Favourite")              # c lacks it: added to both
    assert sortflow.roles_in(ev, c) == ["Favourite"] and sortflow.roles_in(ev, a) == ["Favourite"]
    sortflow.toggle_role(ev, [a, b, c], "Favourite")           # all have it: taken away
    assert not any(sortflow.roles_in(ev, p) for p in (a, b, c))


def test_an_album_has_one_cover():
    ev = Ev(["a.jpg", "b.jpg"])
    a, b = (i.path for i in ev.items)
    sortflow.toggle_role(ev, [a], "Cover")
    sortflow.toggle_role(ev, [b, a], "Cover")                  # several selected: the first one
    assert sortflow.roles_in(ev, b) == ["Cover"] and sortflow.roles_in(ev, a) == []
    assert sortflow.cover_of(ev) == b
    sortflow.toggle_role(ev, [b], "Cover")
    assert sortflow.cover_of(ev) is None


def camera(tmp_path):
    cam = tmp_path / "Camera"
    trip = []
    for k in range(18):
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(minutes=40 * k)
        trip.append(make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"),
                               gps=(41.15, -8.61), seed=200 + k))
    return cam, trip


def test_roles_marked_in_an_album_are_written_when_it_is_made_and_undone(tmp_path):
    cam, trip = camera(tmp_path)
    root = tmp_path / "Pictures"
    root.mkdir()
    before = {k: v for k, v in tree_hashes(tmp_path).items() if k.startswith(("Camera", "Pictures")) and ".shottag" not in k}
    with ExifTool() as et:
        flow = sortflow.Flow(cam, root, library.default_layout("fr"), et=et)
        flow.read()
        ev = flow.plan.events[0]
        ev.name = "Porto"
        sortflow.toggle_role(ev, [trip[3]], "Cover")
        sortflow.toggle_role(ev, [trip[3], trip[5]], "Wallpaper")
        j = journal.Journal()
        done = flow.apply(j, mode="infile")
        folder = flow.folder_of(ev)
        got = {i.path.name: sorted(i.roles) for i in scan.read_items(sorted(folder.glob("*.jpg")), folder, et)}
    assert got[trip[3].name] == ["Cover", "Wallpaper"] and got[trip[5].name] == ["Wallpaper"]
    assert sum(bool(r) for r in got.values()) == 2
    assert all(m == "Restored." for _p, m in sortflow.undo(done, journal.Journal()))
    assert {k: v for k, v in tree_hashes(tmp_path).items() if k.startswith(("Camera", "Pictures")) and ".shottag" not in k} == before


def test_roles_already_in_the_files_show_when_the_album_is_proposed(tmp_path):
    cam, trip = camera(tmp_path)
    write_roles(trip[2], cam, ["Favourite"])
    root = tmp_path / "Pictures"
    root.mkdir()
    with ExifTool() as et:
        flow = sortflow.Flow(cam, root, library.default_layout("fr"), et=et)
        flow.read()
    assert sortflow.roles_in(flow.plan.events[0], trip[2]) == ["Favourite"]


# --- a cover proposed by the local image model

def receipt(path):
    img = Image.new("RGB", (480, 640), "white")
    d = ImageDraw.Draw(img)
    for k in range(18):
        d.text((30, 30 + 32 * k), f"ARTICLE {k:02d} ........ {k * 1.37:6.2f} EUR", fill="black")
    img.save(path, quality=92)
    return path


def test_the_proposed_cover_is_a_real_photo_not_a_receipt_or_a_blank(tmp_path):
    from shottag import suggest, tagger
    model = tagger.Tagger()
    photos = []
    for r in COCO[:12]:
        p = tmp_path / r["file"]
        shutil.copy(ROOT / "vendor" / "coco" / r["file"], p)
        photos.append(p)
    junk = [receipt(tmp_path / "receipt.jpg"), make_photo(tmp_path / "blank.jpg", 640, 480, color=(128, 128, 128))]
    items = [scan.Item(p, (), "photo") for p in junk + photos]
    cover = suggest.cover(items, model)
    assert cover in photos


def test_no_cover_is_proposed_without_photos(tmp_path):
    from shottag import suggest
    assert suggest.cover([scan.Item(tmp_path / "clip.mp4", (), "video")], model=None) is None


def test_marking_pictures_in_the_album_grid(qapp_instance, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shottag.ui import MainWindow
    cam, trip = camera(tmp_path)
    root = tmp_path / "Pictures"
    root.mkdir()
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w.settings["pictures_root"] = str(root)
    w.settings["mode"] = "infile"
    w.show()
    w.start_sorting(cam, show_progress=False)
    w.go(w.SORT + 1)
    page = w.sort_pages[1]
    page.tabs.setCurrentIndex(1)
    assert page.grid.count() == 18                                     # every picture of the album
    assert [page.role_buttons[r].text() for r in P.ROLE_NAMES] == \
        ["Cover (C)", "Favourite (F)", "Wallpaper (W)", "Print (P)", "Share (S)", "Private (H)"]
    ev = w.sort_flow.plan.events[0]
    page.grid.setFocus()
    page.grid.item(0).setSelected(True)
    page.grid.item(1).setSelected(True)
    QTest.keyClick(page.grid, Qt.Key_F)
    assert sortflow.roles_in(ev, trip[0]) == ["Favourite"] and sortflow.roles_in(ev, trip[1]) == ["Favourite"]
    assert "Favourite" in page.grid.item(0).text()
    page.grid.clearSelection()
    page.grid.item(2).setSelected(True)
    QTest.keyClick(page.grid, Qt.Key_C)
    assert sortflow.cover_of(ev) == trip[2] and "Cover" in page.grid.item(2).text()
    page.role_buttons["Private"].click()
    assert sortflow.roles_in(ev, trip[2]) == ["Cover", "Private"]
    page.name.setFocus()
    page.name.selectAll()
    QTest.keyClicks(page.name, "Porto")
    done = w.apply_sorting(confirm=lambda dlg: True, confirm_delete=lambda text: False)
    assert done
    folder = root / "2024" / "2024-11-05 - Porto"
    assert roles_of(folder / trip[2].name, folder) == ["Cover", "Private"]
    assert roles_of(folder / trip[0].name, folder) == ["Favourite"]
    w.close()
