"""Dates of a GoPro's or other action camera's files: numbered in the order they were taken, so photos
with a good clock date the videos between them. Invented names, no real files."""
import datetime as dt
from pathlib import Path
from shottag import proposals as P, scan


def item(name, date, folder=("2024-04-25 - Porto", "gopro"), duration=0.0):
    it = scan.Item(Path("C:/lib", *folder, name), folder, scan.kind_of(name), above=("lib",))
    it.date, it.duration = date, duration
    return it


def dates(items):
    return {Path(p.path).name: p for p in P.propose_dates(items)}


def test_a_video_clock_hours_off_is_put_right_from_the_photos_around():
    got = dates([item("GOPR0101.JPG", "2024:04:25 14:20:05"), item("GX010102.MP4", "2024:04:25 12:25:20", duration=67),
                 item("GX010103.MP4", "2024:04:25 12:26:45", duration=32), item("GOPR0105.JPG", "2024:04:25 14:28:30"),
                 item("GX010109.MP4", "2024:04:25 12:30:10", duration=19), item("GOPR0119.JPG", "2024:04:25 14:41:00"),
                 item("GX010131.MP4", "2024:04:25 12:52:15", duration=42)])
    assert {n: p.new for n, p in got.items()} == {
        "GX010102.MP4": "2024:04:25 14:25:20", "GX010103.MP4": "2024:04:25 14:26:45",
        "GX010109.MP4": "2024:04:25 14:30:10", "GX010131.MP4": "2024:04:25 14:52:15"}     # the last one too: same clock
    assert got["GX010102.MP4"].why == "sequence"


def test_good_clocks_are_left_alone_even_two_days_into_the_trip():
    """The folder says the day the trip began; the camera knows the day of each file."""
    assert not dates([item("GOPR0001.JPG", "2024:04:27 10:00:00"), item("GX010002.MP4", "2024:04:27 10:05:00", duration=30),
                      item("GOPR0003.JPG", "2024:04:28 09:00:00")])


def test_a_video_with_no_usable_date_goes_between_its_photos():
    got = dates([item("GOPR0010.JPG", "2024:04:25 10:00:00"), item("GX010011.MP4", None, duration=60),
                 item("GX010012.MP4", "2016:01:01 00:00:10", duration=60), item("GOPR0013.JPG", "2024:04:25 10:30:00")])
    a, b = got["GX010011.MP4"], got["GX010012.MP4"]
    assert a.why == b.why == "between"
    assert "2024:04:25 10:00:00" < a.new < b.new < "2024:04:25 10:29:00"


def test_a_wrong_year_moves_every_file_together():
    got = dates([item("GOPR0201.MP4", "2013:01:04 06:10:00"), item("GOPR0202.MP4", "2013:01:05 09:30:00"),
                 item("GOPR0203.JPG", "2013:01:05 09:41:00")])
    assert [got[n].new for n in sorted(got)] == ["2024:04:25 06:10:00", "2024:04:26 09:30:00", "2024:04:26 09:41:00"]
    assert {p.why for p in got.values()} == {"clock"}


def test_a_clock_reset_in_the_middle_starts_again_from_the_folder():
    got = dates([item("GH010301.MP4", "2023:03:11 15:00:20"), item("GH010302.MP4", "2020:01:01 13:00:00"),
                 item("GH010303.MP4", "2023:03:12 15:00:20")])
    assert got["GH010301.MP4"].new[:10] == "2024:04:25" and got["GH010302.MP4"].new[:10] == "2024:04:25"


def test_photos_out_of_order_prove_nothing():
    items = [item(f"GOPR00{n}.JPG", f"2024:04:25 {h}:00:00") for n, h in ((10, 15), (12, 9), (14, 13), (16, 8))]
    assert not dates(items + [item("GX010011.MP4", "2024:04:25 08:00:00", duration=5)])


def test_other_cameras_keep_the_old_rule():
    got = dates([item("IMG_0001.JPG", "2019:01:01 10:00:00", ("2024-04-25 - Porto",))])
    assert got["IMG_0001.JPG"].why == "outside" and got["IMG_0001.JPG"].new == "2024:04:25 10:00:00"


def test_every_reason_is_a_full_sentence():
    for p in dates([item("GOPR0101.JPG", "2024:04:25 14:20:05"), item("GX010102.MP4", "2024:04:25 12:25:20", duration=67),
                    item("GOPR0105.JPG", "2024:04:25 14:28:30")]).values():
        text = P.WHY[p.why].format(**p.why_args)
        assert "GOPR0101.JPG" in text and "GOPR0105.JPG" in text and "2 h" in text
