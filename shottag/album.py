"""What the other photos of an album say about one that has no place or no time.

An album is the folder named after an event, with everything under it: "2024-07-06 - BBQ" holds "Phone", "GoPro" and the
folders of the friends who shared their photos. A folder inside an album says who or which camera took a photo, not where,
so the photos of all of them are compared. The time of day of a photo without a date comes from the same place."""
import bisect
import datetime as dt
import re
from . import folderdate
from .sorting import km

VAGUE = ("year", "years", "decade")         # a folder "2024" holds albums; it is not one
CAMERA = re.compile(r"(?i)^(dcim|camera|phone|gsm|photos?|pictures?|vid[eé]os?|raw|jpe?g|mp4|\d{3}[a-z_]{2,5}|gopro.*|dji.*|pixel.*|iphone.*|"
                    r"samsung.*|galaxy.*|canon.*|nikon.*|sony.*|insta ?360.*|drone.*|osmo.*)$")
NEAR = 60                                   # minutes: someone at the same event was in the same place
SAME_KM = 10                                # the photos before and after this close: it was taken there too
AREA_KM = 15                                # what counts as around one place
DAY, WHOLE = .6, .8                         # the share of a day's photos, or of the album's, that must agree
FEW = 3                                     # fewer photos with a position than this say nothing about the rest
LONGEST = dt.timedelta(days=31)             # a camera roll of years is not one event
REACH = 4                                   # hours: further from every photo with a position, the day says too little
PAUSE = dt.timedelta(hours=3)               # nobody took a photo for this long: no estimate falls in it
NUMBERS = 50                                # file numbers this far apart still say something


def parts_of(item):
    return tuple(item.above) + tuple(item.rel_dirs)


def scopes(parts):
    """The albums a folder belongs to, as folder paths, the closest one first."""
    dated, year, parent = [], None, None
    for n, part in enumerate(parts, 1):
        fd, text = folderdate.parse(part, parent)
        if fd:
            parent = fd
            if fd.precision not in VAGUE:
                dated.append(parts[:n])
            elif text:
                year = parts[:n]
    if dated:
        return dated[::-1]
    if year:
        return [year]
    n = len(parts)
    while n > 1 and CAMERA.match(parts[n - 1]):
        n -= 1
    return [parts[:n]] if n else []


def groups(items):
    """{album: its files}, each file in every album around it."""
    known, out = {}, {}
    for it in items:
        p = parts_of(it)
        if p not in known:
            known[p] = scopes(p)
        for s in known[p]:
            out.setdefault(s, []).append(it)
    return out, known


# --- where

def middle(positions, share):
    """(position, how many are around it) when at least this share of them are around one place, else None."""
    if len(positions) < FEW:
        return None
    some = positions[::max(1, len(positions) // 60)]
    best = max(some, key=lambda a: sum(km(a, b) <= AREA_KM for b in some))
    n = sum(km(best, b) <= AREA_KM for b in positions)
    return (best, n) if n >= share * len(positions) else None


class Located:
    """The files of one album that have a position."""

    def __init__(self, files, when):
        """files: [(item, position)]; when(item): its date, or None."""
        rows = sorted(((when(i), pos, i) for i, pos in files if when(i)), key=lambda r: r[0])
        self.rows, self.times = rows, [r[0] for r in rows]
        self.event = bool(rows) and rows[-1][0] - rows[0][0] <= LONGEST

    def guess(self, item, t, day=None):
        """(position, why, its arguments) or None. t: when the file was taken; day: when only that is known."""
        if not self.rows:
            return None
        if t:
            k = bisect.bisect_left(self.times, t)
            around = [self.rows[n] for n in (k - 1, k) if 0 <= n < len(self.rows)]
            gap, near = min(((abs((r[0] - t).total_seconds()) / 60, r) for r in around), key=lambda x: x[0])
            if gap <= NEAR:
                same = near[2].folder == item.folder
                return near[1], "neighbour" if same else "album_near", dict(minutes=int(round(gap)), file=near[2].path.name,
                                                                          where=near[2].path.parent.name)
            if len(around) == 2 and self.event and around[1][0] - around[0][0] <= dt.timedelta(days=1) and km(around[0][1], around[1][1]) <= SAME_KM:
                return near[1], "album_between", dict(files=", ".join(r[2].path.name for r in around))
            day = t.date() if gap <= REACH * 60 else None
        if not self.event:
            return None
        that = [r[1] for r in self.rows if r[0].date() == day] if day else []
        moment = t or day and dt.datetime.combine(day, dt.time(12))
        whole = not moment or self.times[0] <= moment <= self.times[-1]         # one day at the beach says nothing of the week after
        for rows, share, why in ((that, DAY, "album_day"), ([r[1] for r in self.rows] if whole else [], WHOLE, "album_most")):
            found = middle(rows, share)
            if found:
                return found[0], why, dict(n=found[1], total=len(rows))
        return None


# --- when

def natural(name):
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", name.lower()) if x]


def _number(name):
    """("img_", 3312) for "IMG_3312 Mia.jpeg"."""
    m = re.match(r"(?i)([a-z_]*?)(\d{3,6})(?!\d)", name)
    return (m[1].lower(), int(m[2])) if m else None


def _by_number(item, dated):
    """(time, files) from the camera's own numbering: the photos just before and after it in the same folder."""
    mine = _number(item.path.name)
    if not mine:
        return None
    before = after = None
    for t, other in dated:
        n = _number(other.path.name)
        if n and n[0] == mine[0] and 0 < abs(n[1] - mine[1]) <= NUMBERS:
            if n[1] < mine[1] and (not before or n[1] > before[0]):
                before = n[1], t, other
            if n[1] > mine[1] and (not after or n[1] < after[0]):
                after = n[1], t, other
    if before and after:
        if not dt.timedelta(0) <= after[1] - before[1] <= dt.timedelta(hours=12):
            return None                     # numbers and times disagree
        t = before[1] + (after[1] - before[1]) * ((mine[1] - before[0]) / (after[0] - before[0]))
    elif before:
        t = before[1] + dt.timedelta(seconds=10 * (mine[1] - before[0]))
    elif after:
        t = after[1] - dt.timedelta(seconds=10 * (after[0] - mine[1]))
    else:
        return None
    return t.replace(microsecond=0), ", ".join(x.path.name for x in (before and before[2], item, after and after[2]) if x)


def spread(n, times):
    """n moments in order, where the album's own photos were taken: many where it has many, none in its long pauses."""
    if len(times) == 1:
        return [times[0] + dt.timedelta(minutes=k) for k in range(n)]
    out = []
    for k in range(n):
        at = (k + .5) / n * (len(times) - 1)
        a, b = times[int(at)], times[min(int(at) + 1, len(times) - 1)]
        f = at - int(at)
        t = (a if f < .5 else b) if b - a > PAUSE else a + (b - a) * f
        t = t.replace(microsecond=0)
        if out and t <= out[-1]:
            t = out[-1] + dt.timedelta(seconds=1)
        out.append(t)
    return out


def times(files, dated):
    """The time of day of files without one. files: [(item, first day, last day, event)], event when those days are one event's;
    dated: [(date, item)] of all files with a good date. {path: (date, why, arguments)}. Files of one folder keep the
    order of their names. With nothing to compare, they start at noon, a minute apart at most."""
    of, albums = groups([i for _t, i in dated])
    when = {id(i): t for t, i in dated}
    folder, out, series = {}, {}, {}
    for t, i in dated:
        folder.setdefault(i.folder, []).append((t, i))
    for it, first, last, event in files:
        near = _by_number(it, folder.get(it.folder, ()))
        if near and first <= near[0].date() <= last:
            out[str(it.path)] = near[0], "between", dict(files=near[1])
        else:
            series.setdefault((it.folder, first, last, event), []).append(it)
    for (_folder, first, last, event), its in series.items():
        its.sort(key=lambda i: natural(i.path.name))
        known = []
        for s in scopes(parts_of(its[0])) if event else ():
            known = sorted(t for t in (when[id(i)] for i in of.get(s, ())) if first <= t.date() <= last)
            if len(known) >= (1 if first == last else 2):       # one photo does not say which day the others were taken
                break
            known = []
        if known:
            for it, t in zip(its, spread(len(its), known)):
                if first == last:
                    t = min(t, dt.datetime.combine(first, dt.time(23, 59, 59)))
                out[str(it.path)] = t, "spread", dict(first=f"{known[0]:%H:%M}", last=f"{known[-1]:%H:%M}", n=len(known))
        else:
            step = min(60, 6 * 3600 // len(its))
            for k, it in enumerate(its):
                out[str(it.path)] = dt.datetime.combine(first, dt.time(12)) + dt.timedelta(seconds=k * step), "", {}
    return out
