"""0.7.2, the same photo or video twice under other names: found by its picture data, whatever its details say. The
copy with the most details stays, the others wait in Review junk. Generated files, no network."""
import shutil
import pytest
from helpers.media import exiftool_json, make_photo, tree_hashes
from helpers.videos import make_video
from shottag import copies, exif, pipeline, workspace
from shottag.session import Session
from test_pipeline import job
from test_scores import no_network      # noqa: F401
from test_session import good, item
from test_virtual_folders import at, start, win     # noqa: F401


def tag(path, *args):
    et = exif.ExifTool()
    try:
        et.execute("-overwrite_original", *args, str(path))
    finally:
        et.close()


@pytest.fixture
def dump(tmp_path):
    """boat.jpg; its copy with details, in another folder; one copied as it is; and two photos of their own."""
    d = tmp_path / "Dump"
    make_photo(d / "boat.jpg", w=400, h=300, date="2024:07:01 10:00:00", seed=1)
    (d / "Phone").mkdir()
    shutil.copy(d / "boat.jpg", d / "Phone" / "IMG_7.jpg")
    tag(d / "Phone" / "IMG_7.jpg", "-XMP-dc:Subject=boat", "-XMP-dc:Description=A boat.")
    shutil.copy(d / "boat.jpg", d / "boat (1).jpg")
    make_photo(d / "tree.jpg", w=420, h=300, date="2024:07:01 10:00:00", seed=2)
    make_photo(d / "house.jpg", w=440, h=300, date="2024:09:01 10:00:00", seed=3)
    return d


def scan_of(d):
    r = pipeline.run(job(d, cloud=False))
    s = Session(d, False)
    s.refresh(r.items, {}, r.qualities, set(), r.pictures)
    return r, s


def found(s):
    return {p.name: s.finds[str(p)] for p in (i.path for i in s.items.values()) if str(p) in s.finds and s.finds[str(p)].kind == "copy"}


def test_the_copy_with_the_details_is_kept(dump):
    before = tree_hashes(dump)
    r, s = scan_of(dump)
    got = found(s)
    assert set(got) == {"boat.jpg", "boat (1).jpg"} and {f.best for f in got.values()} == {str(dump / "Phone" / "IMG_7.jpg")}
    assert "IMG_7.jpg" in got["boat.jpg"].reason and "keywords" in got["boat.jpg"].reason and "description" in got["boat.jpg"].reason
    assert all(s.where[str(dump / n)] == "junk" for n in got) and s.bins() == [] and tree_hashes(dump) == before


def test_pictures_are_read_once_and_only_where_a_copy_is_possible(dump, monkeypatch):
    from shottag import writer
    read, real = [], writer.picture_hash
    monkeypatch.setattr(writer, "picture_hash", lambda et, p: read.append(p.name) or real(et, p))
    r, _s = scan_of(dump)
    assert sorted(read) == ["IMG_7.jpg", "boat (1).jpg", "boat.jpg"]
    assert scan_of(dump)[0].pictures == r.pictures and len(read) == 3


def test_a_video_copied_under_another_name(tmp_path):
    d = tmp_path / "Dump"
    d.mkdir()
    make_video(d / "a.mp4")
    shutil.copy(d / "a.mp4", d / "b.mp4")
    tag(d / "b.mp4", "-XMP-dc:Description=The lake.")
    _r, s = scan_of(d)
    assert set(found(s)) == {"a.mp4"}


def test_videos_of_the_same_length_are_not_read_whole(tmp_path):
    """Seen on a real folder: a camera's clips all have the same size and length, and reading them all took 110 GB."""
    items = []
    for n, colour in enumerate(("red", "blue", "red")):
        p = tmp_path / f"{n}.mp4"
        make_video(p)
        data = bytearray(p.read_bytes())
        at = data.index(b"mdat") + 4
        data[at + 40:at + 44] = colour.ljust(4).encode()[:4]
        p.write_bytes(data)
        items.append(item(p, kind="video"))
        items[-1].duration = 1.0
    tag(tmp_path / "2.mp4", "-XMP-dc:Description=A long text about the lake.", "-Keys:Title=Lake")
    assert [i.path.name for i in copies.candidates(items, {})] == ["0.mp4", "2.mp4"]
    (tmp_path / "0.mp4").unlink()
    assert copies.candidates(items, {}) == []


def test_what_shottag_wrote_wins_then_the_plainest_name(tmp_path):
    a = item(tmp_path / "x.jpg", keywords=["a"], about="b", gps=(50.1, 4.2))
    b = item(tmp_path / "y.jpg", keywords=["a"], shottag_version="0.7.1")
    out = copies.duplicates([a, b], {str(a.path): "h", str(b.path): "h"})
    assert list(out) == [str(a.path)] and out[str(a.path)][0] == str(b.path)
    assert "This one has a description and a place" in out[str(a.path)][1]                # said before anything can be lost
    c, d = item(tmp_path / "IMG_1 (1).jpg"), item(tmp_path / "IMG_1.jpg")
    assert list(copies.duplicates([c, d], {str(c.path): "h", str(d.path): "h"})) == [str(c.path)]
    assert copies.duplicates([c, d], {str(c.path): None, str(d.path): None}) == {}      # could not be compared
    assert copies.duplicates([c, d], {str(c.path): "h", str(d.path): "k"}) == {}


def test_a_marked_or_last_copy_is_never_suggested(tmp_path):
    a, b = item(tmp_path / "a.jpg"), item(tmp_path / "b.jpg", keywords=["x"])
    for i in (a, b):
        i.path.write_bytes(b"x")
    pa, pb = str(a.path), str(b.path)
    q, h = {pa: good(), pb: good()}, {pa: "h", pb: "h"}
    s = Session(tmp_path, False)
    s.refresh([a, b], {}, q, {pa}, h)
    assert s.count("junk") == 0
    s.refresh([a, b], {}, q, set(), h)
    s.set_marked(pa, False)
    assert s.where[pa] == "junk"
    s.bin([pb])
    assert s.where[pa] != "junk"                                         # the other one goes: this is the last


def test_stop_while_comparing_keeps_what_is_done(dump):
    hit = []
    r = pipeline.run(job(dump, cloud=False), lambda s, n, t: hit.append(1) if s == "copies" and n >= 1 else None, lambda: bool(hit))
    assert r.stopped == "copies" and 1 <= len(r.pictures) < 3
    assert len(scan_of(dump)[0].pictures) == 3


def test_review_junk_shows_identical_files_with_the_one_to_keep(win):       # noqa: F811
    w = win()
    a, b = w.p("cat"), w.p("road")
    w.pictures = {a: "h", b: "h"}
    w.set_proposals(w.proposals)
    lost = next(p for p, f in w.session.finds.items() if f.kind == "copy")
    at(w, "junk", "cat" if lost == a else "road")
    assert any(t.startswith("Copies") and "1" in t for t in w.page.kinds.texts())
    assert "Exactly the same photo" in w.page.why.text() and w.page.best.isVisibleTo(w)


def test_the_kinds_of_junk_fit_with_hundreds_of_each(win):       # noqa: F811
    from PySide6.QtGui import QFontDatabase
    for f in ("segoeui", "segoeuib", "seguisb"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")
    w = win()
    w.resize(1280, 800)
    at(w, "junk")
    kinds = w.page.kinds
    assert [k for k, b in kinds.buttons.items() if b.isVisibleTo(w)] == ["all", "blurry", "receipt"]      # the empty ones do not show
    for b in kinds.buttons.values():
        b.show()
    kinds.set_texts(["All", "Copies 888", "Blurry 888", "Alike 888", "Receipts 888"])
    assert kinds.minimumSizeHint().width() <= w.page.grid.width()
