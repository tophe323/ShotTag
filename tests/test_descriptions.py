"""The description Cloud AI gives a photo: shown first, written with your yes, never over a text of yours,
and undone byte for byte. The text read in the picture never goes into the file."""
import pytest
from cloud_answers import reply, scan
from helpers.media import exiftool_json, exiv2, jpeg_image_data, make_photo, tree_hashes
from shottag import keys, proposals as P, writer
from test_scores import no_network  # noqa: F401  (the network is blocked here too)

SAID = "A red canoe on a lake, près de l'été."
TAGS = ("XMP-dc:Description", "IPTC:Caption-Abstract", "EXIF:ImageDescription")


@pytest.fixture
def w(qapp_instance, tmp_path, monkeypatch):
    from shottag.ui import MainWindow
    monkeypatch.setattr(keys, "get", lambda p: "test-key-not-real")
    lib = tmp_path / "lib"
    for i in range(3):
        make_photo(lib / f"p{i}.jpg", date="2024:11:05 10:00:00", seed=i)
    w = MainWindow()
    w.show()
    w.lib = lib
    yield w
    w.close()


def look(w):
    w.load_folder(w.lib, show_progress=False)
    scan(w, lambda p: reply(description=SAID, text="CARD 4000 1234"))
    page = w.pages[3]
    page.open(f"dir:{w.lib}")
    return page


def test_it_waits_for_a_yes_then_every_reader_finds_it_and_undo_is_exact(w):
    page, p = look(w), str(w.lib / "p0.jpg")
    before, picture = tree_hashes(w.lib), jpeg_image_data(p)
    page.select(p)
    assert page.about_photo.text() == SAID and page.write_about.isChecked()
    assert w.staged_count() == 0                                    # shown, not accepted yet
    page.approve()
    seen = []
    [batch] = w.write_accepted(confirm=lambda d: seen.extend(tuple(d.table.item(r, c).text() for c in range(4)) for r in range(d.table.rowCount())) or True).batches
    assert ("p0.jpg", "Description", "—", SAID) in seen             # the preview names it
    t = exiftool_json(p, *TAGS)
    assert {t["Description"], t["Caption-Abstract"], t["ImageDescription"]} == {SAID}
    assert SAID in str(exiv2(p))                               # another program reads it too
    assert jpeg_image_data(p) == picture and b"CARD 4000" not in (w.lib / "p0.jpg").read_bytes()
    assert not {"Description"} & set(exiftool_json(w.lib / "p1.jpg", *TAGS))
    assert all(m == "Restored." for _p, m in writer.undo(batch, w.journal()))
    after = tree_hashes(w.lib)
    assert {k: after[k] for k in before} == before


@pytest.mark.parametrize("tag", TAGS)
def test_a_text_of_yours_is_never_replaced(w, tag):
    from shottag.exif import ExifTool
    p = str(w.lib / "p0.jpg")
    with ExifTool() as et:
        et.write(p, [f"-{tag}=Grandpa's first boat"])
    page = look(w)
    page.select(p)
    assert page.about_photo.text() == "Grandpa's first boat" and page.write_about.isHidden()
    page.approve()
    w.write_accepted(confirm=lambda d: True)
    t = exiftool_json(p, *TAGS, "XMP-shottag:Score")
    assert t.pop("Score") and SAID not in t.values() and "Grandpa's first boat" in t.values()


def test_one_you_leave_out_is_not_written_and_stays_out(w):
    page, p = look(w), str(w.lib / "p0.jpg")
    page.select(p)
    page.write_about.click()
    page.approve()
    w.load_folder(w.lib, show_progress=False)                       # closed and opened again
    page.select(p)
    assert not page.write_about.isChecked() and page.about_photo.text() == SAID
    w.write_accepted(confirm=lambda d: True)
    t = exiftool_json(p, *TAGS, "XMP-shottag:Score")
    assert t["Score"] and "Description" not in t
    assert w.search_index().find("canoe")[1] == 3                   # still found by it


def test_beside_the_file_it_goes_into_the_sidecar(w):
    w.settings["mode"] = writer.SIDECAR
    page, p = look(w), w.lib / "p0.jpg"
    before = tree_hashes(w.lib)
    page.select(str(p))
    page.approve()
    w.write_accepted(confirm=lambda d: True)
    assert exiftool_json(f"{p}.xmp", "XMP-dc:Description")["Description"] == SAID
    assert tree_hashes(w.lib)["p0.jpg"] == before["p0.jpg"]


def test_the_ctrl_z_brings_back_the_tick(w):
    page, p = look(w), str(w.lib / "p0.jpg")
    page.select(p)
    page.write_about.click()
    assert page.prop(p, P.ABOUT) is None
    w.undo()
    assert page.write_about.isChecked()
