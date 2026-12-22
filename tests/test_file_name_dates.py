"""The date and time a camera, a phone or a ski lift wrote in the file name."""
import datetime as dt
from pathlib import Path
import pytest
from shottag import filedate, proposals as P
from shottag.scan import Item

D = dt.datetime


@pytest.mark.parametrize("name,when,timed", [
    ("SUMMIT-PM_EAST_EXPRESS-20240217-111201-CA24021711120600.jpg", D(2024, 2, 17, 11, 12, 1), True),
    ("VALLEY-PM_NORTH-20240216-093441-E00781501890671F.jpg", D(2024, 2, 16, 9, 34, 41), True),
    ("IMG_20240216_093441.jpg", D(2024, 2, 16, 9, 34, 41), True),
    ("VID_20240216_093441123.mp4", D(2024, 2, 16, 9, 34, 41), True),
    ("DJI_20240216093441_0001_D.JPG", D(2024, 2, 16, 9, 34, 41), True),
    ("2024-02-16 09.34.41.jpg", D(2024, 2, 16, 9, 34, 41), True),
    ("WhatsApp Image 2024-02-16 at 09.34.41.jpeg", D(2024, 2, 16, 9, 34, 41), True),
    ("IMG-20240216-WA0003.jpg", D(2024, 2, 16, 12, 0, 0), False),
])
def test_read_from_the_name(name, when, timed):
    assert filedate.parse(name) == (when, timed)


@pytest.mark.parametrize("name", ["IMG_2045.jpg", "E00781501890671F.jpg", "CA24021711120600.jpg", "1920x1080.jpg",
                                  "20241345_101010.jpg", "IMG_20990101_101010.jpg", "photo.jpg", "120240216.jpg"])
def test_other_numbers_are_not_dates(name):
    assert filedate.parse(name) is None


def test_a_pixel_name_is_in_utc():
    want = D(2024, 2, 14, 16, 31, 43, tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    assert filedate.parse("PXL_20240214_163143832.jpg") == (want, True)


def item(folder, name, date=None):
    return Item(Path("C:/lib") / folder / name, (folder,), "photo", date=date)


SKI = "2024-02-16 au 19 - Ski"


def test_the_name_beats_the_folder_s_first_day():
    p, = P.propose_dates([item(SKI, "SUMMIT-PM_EAST-20240217-111201-CA24021711120600.jpg")])
    assert (p.new, p.why) == ("2024:02:17 11:12:01", "name")


def test_the_name_is_enough_without_a_folder_date():
    p, = P.propose_dates([item("Divers", "IMG_20240216_093441.jpg")])
    assert (p.new, p.why) == ("2024:02:16 09:34:41", "name")


def test_a_photo_named_and_dated_the_same_just_outside_the_folder_is_left_alone():
    assert P.propose_dates([item(SKI, "PXL_20240214_163143832.jpg", "2024:02:14 17:31:43")]) == []


def test_a_name_inside_the_folder_corrects_a_wrong_clock():
    p, = P.propose_dates([item(SKI, "IMG_20240217_101112.jpg", "2021:05:05 08:00:00")])
    assert (p.new, p.why) == ("2024:02:17 10:11:12", "name_outside")


def test_a_scan_of_an_old_print_still_gets_the_folder_s_date():
    """The name says when it was scanned, not when it was taken."""
    a, b = P.propose_dates([item("1987 - Vacances", "IMG_20150301_211000.jpg", "2015:03:01 21:10:00"),
                            item("1987 - Vacances", "IMG_20150301_211000.jpg")])
    assert a.new == "1987:01:01 21:10:00" and b.new == "1987:01:01 12:00:00"


def test_the_reason_shows_which_day_changes():
    from shottag.ui import why_text
    p, = P.propose_dates([item(SKI, "photo.jpg", "2024:02:12 17:31:43")])
    assert "2024-02-12" in why_text(p) and "2024-02-16" in why_text(p)
