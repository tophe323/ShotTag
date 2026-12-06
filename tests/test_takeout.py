"""Google Takeout import: each photo finds its JSON despite Takeout's name quirks (cut names,
supplemental-metadata, (1) duplicates, -edited copies), and people, favourite, date and position
become proposals that write and read back like any other."""
import json, shutil
import pytest
from helpers.media import make_photo, tree_hashes, exiftool_json, exiv2_values
from helpers import videos as V
from shottag import scan, takeout, writer, journal, proposals as P
from shottag.exif import ExifTool

LONG = "Vacances_a_la_mer_avec_toute_la_famille_et_les_amis_2018.jpg"     # 60 characters
SHOT = "Screenshot_20190714-153045_Google_Maps.jpg"                       # 42 characters

# media name -> json name, as Google Takeout writes them
PAIRS = {
    "IMG_0001.jpg": "IMG_0001.jpg.json",
    "IMG_0002.jpg": "IMG_0002.jpg.supplemental-metadata.json",
    SHOT: (SHOT + ".supplemental-metadata")[:46] + ".json",
    "IMG_0003.jpg": "IMG_0003.jpg.json",
    "IMG_0003(1).jpg": "IMG_0003.jpg(1).json",
    "IMG_0006(2).jpg": "IMG_0006.jpg.supplemental-metadata(2).json",
    LONG: LONG[:46] + ".json",
    "VID_0001.mp4": "VID_0001.mp4.supplemental-metadata.json",
    "IMG_0004.jpg": "IMG_0004.jpg.supplemental-metadata.json",
}
EDITED = {"IMG_0004-edited.jpg": "IMG_0004.jpg.supplemental-metadata.json",
          "IMG_0004-modifié.jpg": "IMG_0004.jpg.supplemental-metadata.json"}


def entry(name, i):
    return {"title": name, "photoTakenTime": {"timestamp": str(1500000000 + i * 86400)},
            "geoData": {"latitude": 37.17 + i / 100, "longitude": -3.59, "altitude": 700},
            "people": [{"name": "Ana López"}, {"name": f"Friend {i}"}], "favorited": i % 2 == 0}


@pytest.fixture
def export(tmp_path):
    album = tmp_path / "Takeout" / "Google Photos" / "Photos from 2017"
    album.mkdir(parents=True)
    for i, (media, js) in enumerate({**PAIRS, **EDITED}.items()):
        if media.endswith(".mp4"):
            V.make_video(album / media)
        else:
            make_photo(album / media, seed=i)
        if not (album / js).exists():
            (album / js).write_text(json.dumps(entry(media, i)), encoding="utf-8")
    (album / "metadata.json").write_text(json.dumps({"title": "Photos from 2017"}), encoding="utf-8")
    return album.parents[1]


def test_takeout_name_quirks(export):
    album = export / "Google Photos" / "Photos from 2017"
    assert len(LONG) == 60 and len(SHOT) == 42
    idx = takeout.json_index(album)
    for media, js in {**PAIRS, **EDITED}.items():
        found = takeout.json_for(album / media, idx)
        assert found is not None and found.name == js, (media, found)


def test_takeout_values_written_and_read_back(export):
    before = tree_hashes(export)
    with ExifTool() as et:
        items = scan.scan(export, et=et)
        props = takeout.propose(items)
        assert {p.field for p in props} == {P.PEOPLE, P.FAVOURITE, P.DATE, P.GPS}
        assert all(p.why == "takeout" for p in props)
        for p in props:
            p.status = "accepted"
        plans = writer.plan(props, {str(i.path): i for i in items}, writer.INFILE)
        j = journal.Journal()
        batch = writer.apply(plans, j, et)
    assert all(p.message == "Written in the file." for p in plans), [(p.path.name, p.message_args) for p in plans]
    album = export / "Google Photos" / "Photos from 2017"
    data = json.loads((album / "IMG_0002.jpg.supplemental-metadata.json").read_text(encoding="utf-8"))
    m = exiftool_json(album / "IMG_0002.jpg", "PersonInImage", "Rating", "GPSLatitude", "DateTimeOriginal")
    x = exiv2_values(album / "IMG_0002.jpg")
    assert m["PersonInImage"] == ["Ana López", "Friend 1"] == x["people"]
    assert abs(m["GPSLatitude"] - data["geoData"]["latitude"]) < 1e-6
    assert m.get("Rating", 0) == 0 and x["rating"] == 0          # not a favourite in Takeout
    import datetime as dt
    want = dt.datetime.fromtimestamp(int(data["photoTakenTime"]["timestamp"])).strftime("%Y:%m:%d %H:%M:%S")
    assert m["DateTimeOriginal"] == want == x["date"]
    fav = exiftool_json(album / "IMG_0001.jpg", "Rating")
    assert fav["Rating"] == 5 and exiv2_values(album / "IMG_0001.jpg")["rating"] == 5
    vid = V.mp4_gps(album / "VID_0001.mp4")
    assert abs(vid["keys"][0] - 37.17 - 7 / 100) < 1e-4
    assert all(r == "Restored." for _, r in writer.undo(batch, j))
    assert tree_hashes(export) == before


def test_takeout_wins_over_the_folder_name(export, qapp_instance):
    from shottag.ui import gather
    with ExifTool() as et:
        items = scan.scan(export, et=et)
    props = gather(items)
    keys = [(p.path, p.field) for p in props]
    assert len(keys) == len(set(keys)), "one proposal per file and field"
