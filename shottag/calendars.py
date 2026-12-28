"""Your calendar, to name an album after what you did that day. It is read from its private address (Google Calendar:
"Secret address in iCal format"), which is kept with the keys and never shown in an error or the log. The events stay in
memory for one scan. Nothing of them is sent to Cloud AI: an album named here is not asked about.

Repeated events are left out: a weekly lesson or a birthday every year is seldom what the photos show."""
import datetime as dt
import re
import urllib.request
from dataclasses import dataclass
from . import keys, library

KEY = "calendar"                        # where keys.py keeps the addresses, one after the other
HELP = "https://support.google.com/calendar/answer/37648"
MOST = 50_000_000                       # bytes
SHARE = .5                              # this part of an album's photos was taken during the event
BEFORE, AFTER = dt.timedelta(hours=1), dt.timedelta(hours=2)       # an evening starts earlier and ends later than planned
SAYS_NOTHING = {"conge", "conges", "vacances", "vacation", "holiday", "holidays", "verlof", "vakantie", "off", "day off", "out of office", "ooo",
                "leave", "busy", "occupe", "bezet", "private", "prive", "travail", "work", "werk", "absent", "reserve"}
UNITS = {"W": "weeks", "D": "days", "H": "hours", "M": "minutes", "S": "seconds"}


class Trouble(Exception):
    """What went wrong, in words, without the address."""


@dataclass
class Event:
    title: str
    start: dt.datetime                  # local time of this PC
    end: dt.datetime
    all_day: bool = False


def _time(params, value):
    """(local time, whether it is a day). A named time zone is taken as this PC's own."""
    if "VALUE=DATE" in params.upper().split(";") or len(value) == 8:
        return dt.datetime.strptime(value, "%Y%m%d"), True
    t = dt.datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")
    return t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None) if value.endswith("Z") else t, False


def _length(text):
    return dt.timedelta(**{UNITS[u]: int(n) for n, u in re.findall(r"(\d+)([WDHMS])", text)})


def _event(fields):
    if {"RRULE", "RDATE", "RECURRENCE-ID"} & fields.keys() or fields.get("STATUS", ("", ""))[1].upper() == "CANCELLED":
        return None
    title = re.sub(r"\\(.)", lambda m: " " if m[1] in "nN" else m[1], fields.get("SUMMARY", ("", ""))[1])
    title = " ".join(title.split())
    if not title or "DTSTART" not in fields:
        return None
    try:
        start, day = _time(*fields["DTSTART"])
        if "DTEND" in fields:
            end = _time(*fields["DTEND"])[0]
        else:
            end = start + (_length(fields["DURATION"][1]) if "DURATION" in fields else dt.timedelta(days=1 if day else 0))
    except (ValueError, OSError, OverflowError):
        return None
    return Event(title, start, max(end, start), day)


def parse(text):
    """The events of an iCal file that happen once."""
    out, fields, inside = [], None, 0
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        name, _, value = line.partition(":")
        name, _, params = name.partition(";")
        name = name.upper()
        if name == "BEGIN":
            if fields is not None:
                inside += 1             # an alarm, with a text of its own
            elif value.strip().upper() == "VEVENT":
                fields = {}
        elif name == "END" and fields is not None:
            if inside:
                inside -= 1
                continue
            e = _event(fields)
            out += [e] if e else []
            fields = None
        elif fields is not None and not inside:
            fields.setdefault(name, (params, value.strip()))
    return out


def read(address, opener=urllib.request.urlopen):
    """The events behind a private address."""
    address = re.sub(r"^webcals?://", "https://", address.strip(), flags=re.I)
    if not address.lower().startswith("https://"):
        raise Trouble("This is not a calendar address: it starts with https://")
    try:
        with opener(urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            safe, data = r.geturl().lower().startswith("https://"), r.read(MOST + 1)
    except Exception as e:              # its own words may hold the address
        code = getattr(e, "code", None)
        raise Trouble(f"The calendar did not answer ({f'error {code}' if code else type(e).__name__}).") from None
    if not safe or len(data) > MOST or b"BEGIN:VCALENDAR" not in data[:2000]:
        raise Trouble("There is no calendar at this address.")
    return parse(data.decode("utf-8", "replace"))


def read_all(addresses):
    return [e for a in addresses.split() for e in read(a)]


def source():
    """What reads the calendars you gave, or None."""
    addresses = keys.get(KEY)
    return (lambda: read_all(addresses)) if addresses.split() else None


def _says_nothing(title):
    from .geocode import fold
    return " ".join(re.findall(r"\w+", fold(title))) in SAYS_NOTHING


def name_for(events, items):
    """The title of the event these photos were taken at, or "". Of several, the one that fits closest."""
    from .sorting import instant, when
    times = [(when(i), instant(i)) for i in items if when(i)]
    if not times:
        return ""
    first, last = min(t for t, _u in times), max(t for t, _u in times)
    days = (last.date() - first.date()).days + 1
    longest = dt.timedelta(days=max(3 * days, days + 6))
    best = None
    for e in events:
        if e.end < first - dt.timedelta(days=2) or e.start > last + dt.timedelta(days=2) or e.end - e.start > longest or _says_nothing(e.title):
            continue
        if e.all_day:
            share = sum(e.start <= t < e.end for t, _u in times) / len(times)
        else:                           # in real time: the photo may come from another time zone
            a, b = (x.astimezone(dt.timezone.utc).replace(tzinfo=None) for x in (e.start - BEFORE, e.end + AFTER))
            share = sum(a <= u <= b for _t, u in times) / len(times)
        if share >= SHARE:
            fit = ((e.end - e.start + (dt.timedelta() if e.all_day else BEFORE + AFTER)).total_seconds() / share ** 2, e.title)
            best = min(best or fit, fit)
    return library.clean_name(best[1][:60].strip()) if best else ""
