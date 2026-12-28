"""Places and times from the other photos of the same album, whoever took them. Invented names and places."""
import datetime as dt
from pathlib import Path
import pytest
from helpers.media import exiftool_json, make_photo
from shottag import album, geocode, journal, pipeline, places, proposals as P, scan, writer
from shottag.exif import ExifTool
from shottag.scan import Item, parse_date
from shottag.sorting import km

GHENT, BRUGES, NAMUR = (51.05, 3.72), (51.21, 3.22), (50.467, 4.867)
BBQ = "2023-07-08 - Garden BBQ"


def item(folder, name, date=None, gps=None, **k):
    dirs = tuple(folder.split("/"))
    return Item(Path("C:/lib").joinpath(*dirs, name), dirs, "photo", date=date, gps=gps, **k)


def where(items, **k):
    return {Path(p.path).name: p for p in places.propose_gps(items, **k)}


def dates(items):
    return {Path(p.path).name: p for p in P.propose_dates(items)}


def phone(folder=BBQ + "/Phone", day="2023:07:08", hours=range(12, 20), at=GHENT):
    return [item(folder, f"IMG_{h}00.jpg", f"{day} {h}:00:00", at) for h in hours]


# --- where

@pytest.mark.parametrize("friend", ["Luna", "Bruno", "Vera", "Adelaide", "Sofia"])
def test_a_friend_s_folder_is_not_a_town(friend):
    alone = [item(f"{BBQ}/{friend}", "a.jpg", "2023:07:08 14:10:00")]
    # a library with photos in the countries where such villages are
    far = [item("2020-01-04 - Walk", f"{n}.jpg", "2020:01:04 10:00:00", at) for n, at in
           enumerate([(48.85, 2.35), (52.37, 4.9), (43.36, -8.41), (43.77, 11.25), (42.7, 23.3)])]
    assert "a.jpg" not in where(alone + far)
    p = where(alone + far + phone())["a.jpg"]
    assert km(p.new, GHENT) < 1 and p.why == "album_near" and p.why_args["minutes"] == 10


def test_a_person_you_named_is_not_a_town():
    it = [item("2023-07 - Summer/Barcelona", "a.jpg", "2023:07:08 14:10:00")]
    assert where(it)["a.jpg"].why == "folder_place"
    assert where(it, people=["Barcelona Jones"]) == {}


def test_a_town_inside_an_album_near_the_album_s_own_still_counts():
    got = where([item("2023-07 - Gent/Brugge", "a.jpg", "2023:07:08 14:10:00")])["a.jpg"]
    assert km(got.new, BRUGES) < 10


@pytest.mark.parametrize("name, town", [("2023-02 - Ski club @ Gent", GHENT), ("2023-02 - Namur chez Adelaide", NAMUR)])
def test_the_place_after_the_at_sign_and_no_host(name, town):
    assert km(where([item(name, "a.jpg", "2023:02:08 14:10:00")])["a.jpg"].new, town) < 10


def test_a_photo_between_two_close_ones_and_one_of_that_day():
    lone = item(f"{BBQ}/Luna", "a.jpg", "2023:07:08 15:00:00")
    around = [item(f"{BBQ}/Phone", f"{h}.jpg", f"2023:07:08 {h}:00:00", GHENT) for h in (12, 13, 17)]
    p = where([lone] + around)["a.jpg"]
    assert p.why == "album_between" and km(p.new, GHENT) < 1
    late = item(f"{BBQ}/Luna", "b.jpg", "2023:07:08 19:00:00")
    p = where([late] + around)["b.jpg"]
    assert p.why == "album_day" and p.why_args == dict(n=3, total=3)


def test_no_guess_when_the_day_was_spent_in_two_places():
    trip = "2023-07-08 - Outing"
    its = [item(trip + "/Phone", f"{h}.jpg", f"2023:07:08 {h}:00:00", at) for h, at in ((9, GHENT), (10, GHENT), (16, NAMUR), (17, NAMUR))]
    assert "x.jpg" not in where(its + [item(trip + "/Luna", "x.jpg", "2023:07:08 13:00:00")])


def test_one_day_with_positions_says_nothing_of_the_week_after():
    trip = "2023-07-08 au 16 - Holiday"
    its = phone(trip + "/Phone")
    assert "x.jpg" not in where(its + [item(trip + "/Luna", "x.jpg", "2023:07:14 13:00:00")])


def test_another_album_the_same_day_does_not_count():
    assert "x.jpg" not in where(phone() + [item("2023-07-08 - Night walk", "x.jpg", "2023:07:08 14:00:00")])


def test_an_empty_position_is_no_position(tmp_path):
    """Some cameras write 0,0 when they had no signal. Written over with your yes, and undone."""
    lib = tmp_path / "lib"
    bad = make_photo(lib / BBQ / "Cam360" / "a.jpg", date="2023:07:08 14:05:00", gps=(0.0, 0.0))
    good = make_photo(lib / BBQ / "Phone" / "b.jpg", date="2023:07:08 14:00:00", gps=GHENT, seed=2)
    before = exiftool_json(bad, "GPSLatitude", "GPSLongitude")
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        props = places.propose_gps(items)
        assert [p.path for p in props] == [str(bad)] and km(props[0].new, GHENT) < 1
        props[0].status = "accepted"
        j = journal.Journal()
        batch = writer.apply(writer.plan(props, {str(i.path): i for i in items}, writer.INFILE), j, et)
    m = exiftool_json(bad, "GPSLatitude", "GPSLongitude")
    assert km((m["GPSLatitude"], m["GPSLongitude"]), GHENT) < 1
    assert all(m == "Restored." for _, m in writer.undo(batch, j))
    assert exiftool_json(bad, "GPSLatitude", "GPSLongitude") == before and good.exists()


# --- when

def test_photos_without_a_time_are_spread_over_the_party_in_the_order_of_their_names():
    folder = "2023-07-08 - Garden party"
    its = [item(folder, f"{n}-150_{2000 + n}.jpg") for n in range(1, 41)]
    its += [item(folder, f"PXL_{h}.jpg", f"2023:07:08 {h}:30:00") for h in (13, 15, 16, 18)]
    got = dates(its)
    t = [parse_date(got[f"{n}-150_{2000 + n}.jpg"].new) for n in range(1, 41)]
    assert t == sorted(set(t)), "each its own time, 2 before 10"
    assert dt.datetime(2023, 7, 8, 13, 30) <= t[0] and t[-1] <= dt.datetime(2023, 7, 8, 18, 30) and t[-1] - t[0] > dt.timedelta(hours=4)
    p = got["1-150_2001.jpg"]
    assert p.why == "spread" and p.why_args["first"] == "13:30" and p.why_args["last"] == "18:30"


def test_the_hours_of_the_other_cameras_count_too():
    p = dates(phone(hours=range(17, 23)) + [item(f"{BBQ}/Luna", "scan a.jpg")])["scan a.jpg"]
    assert 17 <= parse_date(p.new).hour <= 22 and p.new.startswith("2023:07:08")


def test_the_camera_s_own_numbers_say_more():
    its = [item(f"{BBQ}/Vera", "IMG_3310.jpg", "2023:07:08 20:40:00"), item(f"{BBQ}/Vera", "IMG_3314.jpg", "2023:07:08 20:44:00"),
           item(f"{BBQ}/Vera", "IMG_3312 Vera.jpeg")]
    p = dates(its + phone())["IMG_3312 Vera.jpeg"]
    assert p.new == "2023:07:08 20:42:00" and p.why == "between"


def test_a_chat_picture_gets_an_hour_of_its_own_day():
    trip = "2023-07-08 au 16 - Holiday"
    its = phone(trip + "/Phone") + phone(trip + "/Phone", "2023:07:10", range(8, 11)) + [item(trip, "IMG-20230710-WA0003.jpg")]
    assert "2023:07:10 08:00:00" <= dates(its)["IMG-20230710-WA0003.jpg"].new <= "2023:07:10 10:00:00"


def test_no_estimate_in_the_middle_of_the_night():
    trip = "2023-07-08 au 09 - Weekend"
    its = phone(trip) + phone(trip, "2023:07:09") + [item(trip, f"scan{n:02}.jpg") for n in range(30)]
    got = [parse_date(p.new) for p in dates(its).values()]
    assert len(got) == 30 and all(12 <= t.hour < 20 for t in got) and {t.day for t in got} == {8, 9}


def test_with_nothing_to_compare_they_keep_their_order():
    got = dates([item("1987 - Holiday", f"scan{n}.jpg") for n in (10, 2, 1)])
    assert [got[f"scan{n}.jpg"].new for n in (1, 2, 10)] == ["1987:01:01 12:00:00", "1987:01:01 12:01:00", "1987:01:01 12:02:00"]
    assert {p.why for p in got.values()} == {"missing"}


def test_an_estimated_time_is_not_used_to_say_where():
    """The day is known, the hour is a guess: the place comes from the day, not from the minute."""
    its = phone() + [item(f"{BBQ}/Luna", "a.jpg")]
    p = {(Path(p.path).name, p.field): p for p in pipeline.gather(its)}
    assert p["a.jpg", P.DATE].why == "spread" and p["a.jpg", P.GPS].why == "album_day"


def test_the_album_is_the_folder_of_the_event():
    assert album.scopes(("2023", BBQ, "GoPro", "Bruno")) == [("2023", BBQ)]
    assert album.scopes(("2023-07 - Summer", "2023-07-08 - BBQ", "Luna")) == [("2023-07 - Summer", "2023-07-08 - BBQ"), ("2023-07 - Summer",)]
    assert album.scopes(("1987 - Holiday", "Luna")) == [("1987 - Holiday",)]
    assert album.scopes(("Lisbon", "GoPro 12")) == [("Lisbon",)]


def test_every_reason_reads_as_a_sentence():
    from shottag.review import reason
    its = phone() + [item(f"{BBQ}/Luna", "a.jpg"), item(f"{BBQ}/Luna", "b.jpg", "2023:07:08 14:10:00")]
    for p in pipeline.gather(its):
        assert "{" not in reason(p) and reason(p).endswith("."), reason(p)
