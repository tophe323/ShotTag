"""Reads the date and time that cameras, phones and apps write in a file name, such as
IMG_20240216_093441.jpg, "2024-02-16 09.34.41.jpg" or LIFT-20240216-093441-E007.jpg."""
import datetime as dt, re
from pathlib import Path

_STAMP = re.compile(
    r"(?<!\d)(?P<y>(?:19|20)\d\d)(?P<s>[-_.]?)(?P<m>0[1-9]|1[0-2])(?P=s)(?P<d>0[1-9]|[12]\d|3[01])"
    r"(?:(?:[-_ T.]| at | à )?(?P<H>[01]\d|2[0-3])(?P<t>[-_.:]?)(?P<M>[0-5]\d)(?P=t)(?P<S>[0-5]\d)(?:\d{3})?)?(?!\d)")


def parse(name):
    """(datetime, True when the name gives the time too) or None. With no time: noon."""
    stem = Path(name).stem
    for m in _STAMP.finditer(stem):
        timed = m["H"] is not None
        try:
            when = dt.datetime(int(m["y"]), int(m["m"]), int(m["d"]),
                               *((int(m["H"]), int(m["M"]), int(m["S"])) if timed else (12, 0, 0)))
        except ValueError:
            continue
        if timed and stem.upper().startswith("PXL_"):      # Pixel phones name their files in UTC
            when = when.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
        if when.year >= 1990 and when.date() <= dt.date.today():
            return when, timed
    return None
