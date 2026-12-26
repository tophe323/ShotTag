"""Proposals: one suggested change to one file, waiting for the user's yes or no.
Nothing here writes to a file."""
import datetime as dt
from dataclasses import dataclass, field
from . import config, filedate, folderdate
from .i18n import N_
from .scan import parse_date

# Fields a proposal can change
DATE, GPS, PEOPLE, FAVOURITE, REGIONS = "date", "gps", "people", "favourite", "regions"
PLACE = "place"            # {city, state, country, cc}: the address, as text
EVENT = "event"            # the album's name (XMP-iptcExt:Event), written when a file joins an album
TAGS = "tags"              # ShotTag's own keywords (English keys, written in the interface language)
WORDS = "words"            # keywords for what is seen, or typed by the user: written exactly as they are
KEYWORDS = "keywords"      # never proposed alone: the people's names, added when people are written
SCORE = "score"            # {score, technique, composition, people, emotion, by, top, top_by} (score.py)
ROLES = "roles"            # the part a picture plays (shottag:Role): the whole list, in ROLE_NAMES order

# Roles, as written in the file (English), with how they are shown. Cover: one per album.
ROLE_NAMES = {"Cover": N_("Cover"), "Favourite": N_("Favourite"), "Wallpaper": N_("Wallpaper"),
              "Print": N_("Print"), "Share": N_("Share"), "Private": N_("Private")}


def check_roles(roles):
    """The roles in their fixed order; an unknown one is a mistake, not something to write."""
    bad = [r for r in roles if r not in ROLE_NAMES]
    if bad:
        raise ValueError(f"unknown roles: {bad}")
    return [r for r in ROLE_NAMES if r in set(roles)]



def mark(name):
    """"seen-1": an analysis as this build writes it in ShotTag's mark (XMP-shottag:Done)."""
    return f"{name}-{config.MARKS[name]}"


def needs(item, name):
    """True unless the file's mark says this build's version of that analysis already went through it."""
    return mark(name) not in (item.done or [])


def merged_marks(done, ran):
    """The file's marks after this session: an analysis run now replaces its older number; marks
    of analyses this build does not know (written by a newer one) stay."""
    ran = {r for r in ran if r in config.MARKS}
    keep = [d for d in done or [] if d.rsplit("-", 1)[0] not in ran]
    return sorted(set(keep) | {mark(r) for r in ran})


# Why a date is proposed. Stored in English, translated when shown.
WHY = {
    "missing": N_("The file has no date."),
    "camera_default": N_("The camera's clock was never set ({old})."),
    "outside": N_("Day changes from {old_day} to {new_day}, to fit the folder “{folder}”."),
    "name": N_("No date in the file. Its name gives one."),
    "name_outside": N_("The file says {old_day}. Its name says {new_day}, which fits the folder “{folder}”."),
    "folder_place": N_("From the folder name “{text}”: {place}."),
    "folder_places": N_("From the folder name “{text}”: {place}. Also named: {others}."),
    "sequence": N_("The video clock is {shift} off from the photos. The file numbers show it: {files}."),
    "between": N_("Estimated from the file numbers: {files}."),
    "clock": N_("The camera's clock was wrong. Its files move together, so their order and the time between them stay."),
    "telemetry": N_("From the camera's own GPS track, copied where other programs read it."),
    "neighbour": N_("Taken {minutes} min from {file}, which has a position."),
    "scenery": N_("Recognised from the scenery by {ai}: {place}."),
    "takeout": N_("From Google Takeout ({file})."),
    "face": N_("Face matches {name} ({score} %)."),
    "face_named": N_("You named this face {name}."),
    "address": N_("Looked up offline from the position in the file."),
    "seen": N_("Seen in the picture, on this computer."),
    "score": N_("Scored by {by}."),
    "score_place": N_("Scored by {by}. Place {top} in the album's top, by score."),
    "score_compared": N_("Scored by {by}. Place {top} in the album's top: {top_by} compared the best photos side by side."),
}


@dataclass
class Proposal:
    path: str
    field: str
    new: object
    old: object = None
    why: str = ""                 # key of WHY
    why_args: dict = field(default_factory=dict)
    group: str = ""               # the folder, for "accept the whole folder"
    person: str = ""              # for face proposals: "accept everything for this person"
    status: str = "pending"       # pending, accepted, rejected, written, failed
    result: str = ""              # what happened when written
    result_args: dict = field(default_factory=dict)
    id: int = 0


def proposed_date(fd, current):
    """The date to write: the folder's first day, keeping the time of day the file had."""
    t = current.time() if current else dt.time(12, 0, 0)
    day = fd.start
    if current and fd.precision in ("month", "months", "season", "year", "years", "decade", "days"):
        # Keep the day of the month when it fits inside the folder's span
        try:
            cand = dt.date(fd.start.year, fd.start.month, current.day)
            if fd.precision != "decade" and fd.contains(cand):
                day = cand
        except ValueError:
            pass
    return dt.datetime.combine(day, t).strftime("%Y:%m:%d %H:%M:%S")


def date_problem(fd, item_date):
    """None when the date fits the folder; else the reason key."""
    cur = parse_date(item_date)
    if not cur:
        return "missing"
    if cur.strftime("%Y:%m:%d") in config.CAMERA_DEFAULT_DATES or cur.year < 1826:
        return "camera_default"
    slack = dt.timedelta(days=1)
    if fd.start - slack <= cur.date() <= fd.end + slack:
        return None
    return "outside"


NAME_REACH = dt.timedelta(days=31)


def _near(fd, day, reach):
    return fd.start - reach <= day <= fd.end + reach


def propose_dates(items):
    """From the date in the file's own name, then from its folders. The folder decides when they
    are far apart: the name of a scanned print says when it was scanned."""
    from . import sequence
    out, numbered = [], sequence.dates(items)
    for it in items:
        if str(it.path) in numbered:        # a GoPro's files date each other
            found = numbered[str(it.path)]
            if found:
                out.append(Proposal(str(it.path), DATE, found[0].strftime("%Y:%m:%d %H:%M:%S"), it.date, found[1],
                                    found[2], group=it.folder))
            continue
        fd, _place, where = folderdate.for_path(it.above + it.rel_dirs)
        named = filedate.parse(it.path.name)
        cur = parse_date(it.date)
        if fd:
            why = date_problem(fd, it.date)
        else:
            why = "missing" if named and not cur else None
        if not why:
            continue
        if why == "outside" and named and abs(named[0].date() - cur.date()) <= dt.timedelta(days=1) \
                and _near(fd, cur.date(), NAME_REACH):
            continue            # the name confirms the camera's date: a picture from just before or after the event
        if named and (not fd or _near(fd, named[0].date(), dt.timedelta(days=1))):
            new = named[0].strftime("%Y:%m:%d %H:%M:%S")
            why = {"missing": "name", "outside": "name_outside"}.get(why, why)
        else:
            new = proposed_date(fd, cur if why == "outside" else None)
        day = lambda d: (d or "")[:10].replace(":", "-")
        out.append(Proposal(str(it.path), DATE, new, it.date, why,
                            dict(old=it.date or "", folder=where, text=fd.text if fd else "",
                                 old_day=day(it.date), new_day=day(new)), group=it.folder))
    return out


def number(proposals):
    for i, p in enumerate(proposals, 1):
        p.id = i
    return proposals
