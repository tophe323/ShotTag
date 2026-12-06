"""People as keywords and the place as text, the way Lightroom Classic writes them.

- Each name written also goes into IPTC Keywords and XMP dc:subject, next to the keywords
  already there, which are never removed; into lr:hierarchicalSubject only when the file uses it.
- City, province or state, country and country code are proposed offline from the position,
  never over place text already in the file.
- Every value reads back through ExifTool and Exiv2; undo gives every file back by hash.
- The reference file (a Lightroom export with 3 people and a place in Türkiye) reads as it should."""
from pathlib import Path
import pytest
from helpers.media import make_photo, sha256, image_data_hash, exiftool_json, exiv2, run, EXIFTOOL
from shottag import geocode, journal, places, proposals as P, scan, writer
from shottag.exif import ExifTool

REFERENCE = Path(__file__).parent / "real_samples" / "07082026-IMG_5867.jpg"
DATCA = (36.68604772, 27.37375108)          # the reference photo's position, on the Datça peninsula
THEIRS = ["Sujets", "Voyages"]               # keywords another program put there


def tag(path, *assignments):
    """Writes metadata the way another program would, with ExifTool run by the test itself."""
    r = run([EXIFTOOL, "-overwrite_original", "-charset", "filename=utf8", "-codedcharacterset=utf8",
             *assignments, str(path)])
    assert r.returncode == 0, r.stderr


def lightroom_like(path, hierarchical=False, gps=None):
    make_photo(path, gps=gps, date="2026:08:07 08:53:13")
    extra = [f"-XMP-lr:HierarchicalSubject={k}" for k in THEIRS] if hierarchical else []
    tag(path, *[f"-IPTC:Keywords={k}" for k in THEIRS], *[f"-XMP-dc:Subject={k}" for k in THEIRS], *extra)
    return path


def write(paths, props, mode="infile"):
    with ExifTool() as et:
        items = scan.read_items(paths, Path(paths[0]).parent, et)
        plans = writer.plan(props, {str(i.path): i for i in items}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, size_of=lambda p: (64, 48))
    return plans, batch, j


def as_list(v):
    return [] if v is None else v if isinstance(v, list) else [v]


@pytest.mark.parametrize("hierarchical", [False, True])
def test_names_become_keywords_next_to_the_old_ones(tmp_path, hierarchical):
    f = lightroom_like(tmp_path / "IMG_1.jpg", hierarchical)
    before, picture = sha256(f), image_data_hash(f)
    names = ["Léa Henrion", "Marie Paye"]
    plans, batch, j = write([f], [P.Proposal(str(f), P.PEOPLE, names, status="accepted")])
    assert plans[0].message.startswith("Written"), plans[0].message
    assert image_data_hash(f) == picture
    m = exiftool_json(f, "IPTC:Keywords", "XMP-dc:Subject", "XMP-lr:HierarchicalSubject", "PersonInImage",
                      "IPTC:CodedCharacterSet", extra=("-G1",))
    assert as_list(m["IPTC:Keywords"]) == THEIRS + names
    assert as_list(m["XMP-dc:Subject"]) == THEIRS + names
    assert sorted(as_list(m["XMP-iptcExt:PersonInImage"])) == names
    if hierarchical:
        assert as_list(m["XMP-lr:HierarchicalSubject"]) == THEIRS + names
    else:
        assert "XMP-lr:HierarchicalSubject" not in m      # not created where Lightroom did not use it
    x = exiv2(f)                                          # the second reader
    assert as_list(x["Iptc.Application2.Keywords"]) == THEIRS + names
    assert as_list(x["Xmp.dc.subject"]) == THEIRS + names
    # one more name: the others stay, nobody appears twice
    _plans, batch2, j2 = write([f], [P.Proposal(str(f), P.PEOPLE, names + ["Juliette Henrion"], status="accepted")])
    assert as_list(exiftool_json(f, "IPTC:Keywords", extra=("-G1",))["IPTC:Keywords"]) == THEIRS + names + ["Juliette Henrion"]
    # undo, newest batch first: the file is back exactly as it was
    assert all(msg == "Restored." for _, msg in writer.undo(batch2, j2))
    assert all(msg == "Restored." for _, msg in writer.undo(batch, j))
    assert sha256(f) == before


def test_names_in_a_sidecar_go_to_its_xmp_only(tmp_path):
    f = lightroom_like(tmp_path / "IMG_2.jpg")
    before = sha256(f)
    plans, batch, j = write([f], [P.Proposal(str(f), P.PEOPLE, ["Juliette Henrion"], status="accepted")], "sidecar")
    assert sha256(f) == before                                  # the photo itself is not opened for writing
    side = scan.sidecar_of(f)
    m = exiftool_json(side, "XMP-dc:Subject", extra=("-G1",))
    assert as_list(m["XMP-dc:Subject"]) == THEIRS + ["Juliette Henrion"]   # the photo's own keywords kept
    assert as_list(exiv2(side)["Xmp.dc.subject"]) == THEIRS + ["Juliette Henrion"]
    writer.undo(batch, j)
    assert not side.exists() and sha256(f) == before


def test_address_from_the_position_offline():
    gz = geocode.shared()
    assert gz.address(*DATCA) == dict(city="Datça", state="Muğla", country="Türkiye", cc="TR")
    # Kos, 24 km away across the water, is Greek: the borders decide, not the nearest town
    assert gz.address(36.8930, 27.2877)["cc"] == "GR"
    assert gz.address(43.7384, 7.4246)["cc"] == "MC"
    assert gz.address(42.5679, 8.7570)["country"] == "France"   # Calvi, on the coast of Corsica
    assert gz.address(40.0, -40.0) is None                       # the middle of the Atlantic


def test_place_proposed_written_read_back_and_undone(tmp_path):
    f = lightroom_like(tmp_path / "IMG_3.jpg", gps=DATCA)
    before, picture = sha256(f), image_data_hash(f)
    with ExifTool() as et:
        items = scan.read_items([f], tmp_path, et)
    props = places.propose_address(items)
    assert [(p.field, p.new) for p in props] == [(P.PLACE, dict(city="Datça", state="Muğla", country="Türkiye", cc="TR"))]
    props[0].status = "accepted"
    plans, batch, j = write([f], props)
    assert plans[0].message.startswith("Written"), plans[0].message
    assert image_data_hash(f) == picture
    m = exiftool_json(f, "IPTC:all", "XMP-photoshop:all", "XMP-iptcCore:all", extra=("-G1",))
    # IPTC holds the code in a fixed 3-character field: ExifTool pads "TR" with a space
    assert (m["IPTC:City"], m["IPTC:Province-State"], m["IPTC:Country-PrimaryLocationName"],
            m["IPTC:Country-PrimaryLocationCode"].strip()) == ("Datça", "Muğla", "Türkiye", "TR")
    assert (m["XMP-photoshop:City"], m["XMP-photoshop:State"], m["XMP-photoshop:Country"],
            m["XMP-iptcCore:CountryCode"]) == ("Datça", "Muğla", "Türkiye", "TR")
    assert as_list(m["IPTC:Keywords"]) == THEIRS                # keywords untouched
    x = exiv2(f)
    assert (x["Iptc.Application2.City"], x["Iptc.Application2.ProvinceState"], x["Iptc.Application2.CountryName"],
            x["Iptc.Application2.CountryCode"].strip()) == ("Datça", "Muğla", "Türkiye", "TR")
    assert (x["Xmp.photoshop.City"], x["Xmp.photoshop.State"], x["Xmp.photoshop.Country"],
            x["Xmp.iptc.CountryCode"]) == ("Datça", "Muğla", "Türkiye", "TR")
    assert all(msg == "Restored." for _, msg in writer.undo(batch, j))
    assert sha256(f) == before


def test_place_text_already_there_is_never_replaced(tmp_path):
    f = lightroom_like(tmp_path / "IMG_4.jpg", gps=DATCA)
    tag(f, "-IPTC:City=Bodrum", "-XMP-photoshop:City=Bodrum")
    before = sha256(f)
    with ExifTool() as et:
        items = scan.read_items([f], tmp_path, et)
    assert items[0].place["city"] == "Bodrum"
    assert places.propose_address(items) == []
    # even a place proposal accepted by hand is left out of the write
    forced = P.Proposal(str(f), P.PLACE, dict(city="Datça", state="Muğla", country="Türkiye", cc="TR"), status="accepted")
    plans, _batch, _j = write([f], [forced])
    assert not plans[0].possible and plans[0].message == "Already in the file. Nothing was written."
    assert sha256(f) == before


def test_reading_the_lightroom_reference_file():
    assert REFERENCE.exists(), ("Copy the reference Lightroom export 07082026-IMG_5867.jpg into tests/real_samples "
                                "(git-ignored): this check reads its people and place.")
    before = sha256(REFERENCE)
    with ExifTool() as et:
        it = scan.read_items([REFERENCE], REFERENCE.parent, et)[0]
    assert sorted(it.people) == ["Juliette Henrion", "Léa Henrion", "Marie Paye"]
    assert sorted(r["name"] for r in it.regions) == ["Juliette Henrion", "Léa Henrion", "Marie Paye"]
    assert sorted(it.keywords) == ["Juliette Henrion", "Léa Henrion", "Marie Paye", "Sujets", "Voyages"]
    assert it.place == dict(city="Datça", state="Muğla", country="Türkiye", cc="TR", location="Yazıköy")
    assert abs(it.gps[0] - DATCA[0]) < 1e-6 and abs(it.gps[1] - DATCA[1]) < 1e-6
    # the offline lookup agrees with Lightroom's own, and nothing is proposed over it
    assert geocode.shared().address(*it.gps) == dict(city="Datça", state="Muğla", country="Türkiye", cc="TR")
    assert places.propose_address([it]) == []
    # the people already named there are not written twice
    plans = writer.plan([P.Proposal(str(REFERENCE), P.PEOPLE, ["Marie Paye"], status="accepted")],
                        {str(it.path): it}, "infile")
    assert not any(f == P.KEYWORDS for f, _o, _n in plans[0].changes)
    assert sha256(REFERENCE) == before                       # only read
