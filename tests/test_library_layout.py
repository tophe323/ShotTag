"""The library layout: where albums go and how their folders are named, from variables any user
can arrange; reading folders named by hand; finding the layout from existing folders; the data
folder chosen at first run, moved without losing a face or a name, with a warning for cloud folders.
All names here are invented."""
import datetime as dt
import json
from pathlib import Path
import pytest
from shottag import library, tools

D = dt.date
FR = library.Layout(
    path="{YYYY}\\{range} - {name}",
    one_day="{YYYY}-{MM}-{DD}",
    same_month="{YYYY}-{MM}-{DD} au {DD2}",
    other_month="{YYYY}-{MM}-{DD} au {MM2}-{DD2}",
    other_year="{YYYY}-{MM}-{DD} au {YYYY2}-{MM2}-{DD2}",
)


@pytest.mark.parametrize("start, end, expected", [
    (D(2025, 3, 29), D(2025, 3, 29), "2025\\2025-03-29 - Fête des voisins"),
    (D(2025, 1, 12), D(2025, 1, 14), "2025\\2025-01-12 au 14 - Fête des voisins"),
    (D(2025, 1, 31), D(2025, 2, 4), "2025\\2025-01-31 au 02-04 - Fête des voisins"),
    (D(2024, 12, 30), D(2025, 1, 2), "2024\\2024-12-30 au 2025-01-02 - Fête des voisins"),
])
def test_the_four_date_cases_render_and_read_back(start, end, expected):
    assert library.render(FR, start, end, "Fête des voisins") == expected
    album = library.parse_album(FR, Path(expected).name)
    assert (album.start, album.end, album.name) == (start, end, "Fête des voisins")


@pytest.mark.parametrize("name, start, end, title", [
    ("2023-06-06 au 9 - Weekend chez Odile", D(2023, 6, 6), D(2023, 6, 9), "Weekend chez Odile"),     # not padded
    ("2022-06-27 & 28 - Salon du jardin", D(2022, 6, 27), D(2022, 6, 28), "Salon du jardin"),        # two days
    ("2021-06-27 & 28 - Salon & marché", D(2021, 6, 27), D(2021, 6, 28), "Salon & marché"),
    ("2020-07-06 Anniversaire Odile", D(2020, 7, 6), D(2020, 7, 6), "Anniversaire Odile"),           # no " - "
    ("2019-03-30 - 40 ans !", D(2019, 3, 30), D(2019, 3, 30), "40 ans !"),                            # a number in the name
    ("2018-01-27 au 02-01 - Salon @ Rotterdam", D(2018, 1, 27), D(2018, 2, 1), "Salon @ Rotterdam"),
    ("2005-01-29, 30 & 31 - Week-end ski", D(2005, 1, 29), D(2005, 1, 31), "Week-end ski"),            # a list of days
    ("2004-01-30, 31 & 02-01 - Carnaval", D(2004, 1, 30), D(2004, 2, 1), "Carnaval"),                  # ... into the next month
    ("2008-11 - Déménagement", D(2008, 11, 1), D(2008, 11, 30), "Déménagement"),                      # a whole month
])
def test_folders_typed_by_hand_are_read(name, start, end, title):
    album = library.parse_album(FR, name)
    assert (album.start, album.end, album.name) == (start, end, title)


def test_a_folder_that_is_not_an_album_is_not_read_as_one():
    for name in ("Divers", "Scans 1980s", "2019", "Vacances (à trier)", "2019-13-45 - Faux"):
        assert library.parse_album(FR, name) is None


def test_a_different_users_pattern():
    """Another user: albums flat under the root, dots in dates, "to" between them, name first."""
    other = library.Layout(path="{name} ({range})", one_day="{DD}.{MM}.{YYYY}",
                           same_month="{DD}-{DD2}.{MM}.{YYYY}", other_month="{DD}.{MM}-{DD2}.{MM2}.{YYYY}",
                           other_year="{DD}.{MM}.{YYYY} to {DD2}.{MM2}.{YYYY2}")
    cases = [(D(2024, 5, 1), D(2024, 5, 1), "Garden party (01.05.2024)"),
             (D(2024, 5, 3), D(2024, 5, 5), "Garden party (03-05.05.2024)"),
             (D(2024, 5, 30), D(2024, 6, 2), "Garden party (30.05-02.06.2024)"),
             (D(2024, 12, 31), D(2025, 1, 1), "Garden party (31.12.2024 to 01.01.2025)")]
    for start, end, expected in cases:
        assert library.render(other, start, end, "Garden party") == expected
        album = library.parse_album(other, expected)
        assert (album.start, album.end, album.name) == (start, end, "Garden party")


def test_a_name_that_cannot_be_a_folder_name_is_cleaned():
    assert library.render(FR, D(2025, 3, 29), D(2025, 3, 29), 'Match: A/B "final"?') == \
        "2025\\2025-03-29 - Match A-B final"


def test_the_preview_shows_every_case():
    lines = library.preview(FR, "Event")
    assert lines == ["2025\\2025-03-29 - Event", "2025\\2025-01-12 au 14 - Event",
                     "2025\\2025-01-31 au 02-04 - Event", "2024\\2024-12-30 au 2025-01-02 - Event"]


def make_tree(root, names_by_year):
    for year, names in names_by_year.items():
        for n in names:
            (root / year / n).mkdir(parents=True)


def test_the_layout_is_found_from_existing_folders(tmp_path):
    make_tree(tmp_path, {
        "2023": ["2023-01-12 au 14 - Ski", "2023-01-31 au 02-04 - Salon", "2023-03-29 - Fête",
                 "2023-06-06 au 9 - Weekend", "2023-06-27 & 28 - Jardin", "2023-07-06 Anniversaire"],
        "2024": ["2024-02-02 - Musée", "2024-03-09 au 16 - Neige", "2024-05-01 au 05 - Mer"],
    })
    (tmp_path / "Divers").mkdir()
    found = library.detect(tmp_path)
    assert found.layout == FR
    assert found.albums == 9 and found.matched == 9
    assert [a.name for a in library.albums(found.layout, tmp_path) if a.start.year == 2024] == ["Musée", "Neige", "Mer"]


def test_the_layout_of_another_user_is_found(tmp_path):
    for n in ["2024-05-01 to 05-03 Garden", "2024-06-01 Fair", "2024-07-04 to 07 Lake", "2024-08-09 to 10 Hills"]:
        (tmp_path / n).mkdir()
    found = library.detect(tmp_path)
    assert found.layout.path == "{range} {name}"
    assert found.layout.same_month == "{YYYY}-{MM}-{DD} to {DD2}"
    assert library.render(found.layout, D(2025, 1, 31), D(2025, 2, 4), "Trip") == "2025-01-31 to 02-04 Trip"


# --- The data folder

@pytest.fixture
def fresh_pc(tmp_path, monkeypatch):
    """A PC where ShotTag ran before, with its data in %LOCALAPPDATA%\\ShotTag."""
    monkeypatch.delenv("SHOTTAG_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "me"))
    for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def test_first_run_asks_and_suggests_documents(fresh_pc):
    assert not tools.data_folder_chosen()
    assert tools.default_data_folder() == fresh_pc / "me" / "Documents" / "ShotTag"


def test_moving_the_data_folder_keeps_every_face_and_name(fresh_pc):
    from shottag import people, journal
    old = tools.app_data()
    assert old == fresh_pc / "Local" / "ShotTag"
    idx = people.FaceIndex()
    import numpy as np
    rng = np.random.default_rng(1)
    vecs = rng.normal(size=(4, 512)).astype("float32")
    ids = [idx.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, img_w, img_h) "
                          "VALUES (?,?,?,?,?,?,?,?,?,?)", ("C:/photos/a.jpg", "1:1", .5, .5, .1, .1, .99,
                                                            v.tobytes(), 64, 48)).lastrowid for v in vecs]
    idx.name(ids[:2], "Odile Martin")
    idx.name(ids[2:3], "Jan Peeters")
    before_names = idx.names()
    before_vecs = idx.all()
    idx.close()
    j = journal.Journal()
    j.new_batch("infile", "C:/photos")
    j.close()
    (old / "settings.json").write_text(json.dumps({"language": "nl"}), encoding="utf-8")
    hashes = {p.name: tools.sha256(p) for p in old.iterdir() if p.is_file()}
    new = fresh_pc / "me" / "Documents" / "ShotTag"
    tools.move_data_folder(new)
    assert tools.data_folder_chosen() and tools.app_data() == new
    assert {p.name: tools.sha256(p) for p in new.iterdir() if p.is_file() and p.name in hashes} == hashes
    assert not [p for p in old.iterdir() if p.is_file() and p.name in hashes]     # moved, not copied twice
    idx = people.FaceIndex()
    assert idx.names() == before_names
    meta, vecs_after = idx.all()
    assert [m["name"] for m in meta] == [m["name"] for m in before_vecs[0]]
    assert np.allclose(vecs_after, before_vecs[1])
    idx.close()
    assert len(journal.Journal().batches()) == 1
    # and again, after a restart: the choice is remembered
    assert tools.app_data() == new


def test_a_cloud_folder_is_named(fresh_pc, monkeypatch):
    monkeypatch.setenv("OneDrive", str(fresh_pc / "me" / "OneDrive"))
    assert tools.cloud_service(fresh_pc / "me" / "OneDrive" / "ShotTag") == "OneDrive"
    assert tools.cloud_service(Path("G:/My Drive/ShotTag")) == "Google Drive"
    assert tools.cloud_service(Path("D:/Google Drive/Apps/ShotTag")) == "Google Drive"
    assert tools.cloud_service(fresh_pc / "me" / "Dropbox" / "ShotTag") == "Dropbox"
    assert tools.cloud_service(fresh_pc / "me" / "Documents" / "ShotTag") is None
