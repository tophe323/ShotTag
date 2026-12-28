"""Sort my pictures: from a camera folder to event albums. Nothing here moves a file: it only
proposes. moves.py does the moving, after the dry run and your yes.

1. Every item gets a time (its metadata, else its name "2024-11-05 19.50.56", else the file's
   date) and a position (its GPS, else that of the closest item in time within 3 hours).
2. Home is where the most days were spent.
3. Sessions: items less than 90 minutes apart.
4. A trip is a run of sessions away from home (more than AWAY_KM), across nights.
   An evening or a day out is one session with many items, even close to home.
5. More than MIN_ITEMS items make an album. Items taken the same day a trip starts or ends,
   on the way (not at home, not yet there) are edge items: you are asked about each.
6. An album folder under the pictures root covering the same days gets the items instead of a
   new folder."""
import bisect
import datetime as dt
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from . import library
from .scan import parse_date

SESSION_GAP = dt.timedelta(minutes=90)
TRIP_GAP = dt.timedelta(hours=40)        # nights away do not end a trip
AWAY_KM = 40
HOME_KM = 8                              # closer than this is "at home"
MIN_ITEMS = 15                           # an album needs more than this
STRAY = 2                                # at most this many home pictures inside a trip
NAME_KM = 15                             # the biggest town this close names an album
TRANSIT_KM = 200                         # a trip's first or last pictures this far from where it happened: on the way
POSITION_REACH = dt.timedelta(hours=3)
NAME_TIME = re.compile(r"(\d{4})-(\d{2})-(\d{2})[ _](\d{2})[.\-](\d{2})[.\-](\d{2})")


def when(item):
    """When an item was taken: its metadata, else its file name, else its file's date."""
    d = parse_date(item.date) if item.date else None
    if d:
        return d
    m = NAME_TIME.search(Path(item.path).name)
    if m:
        try:
            return dt.datetime(*map(int, m.groups()))
        except ValueError:
            pass
    try:
        return dt.datetime.fromtimestamp(Path(item.path).stat().st_mtime)
    except OSError:
        return None


def instant(item):
    """When an item was taken in real (UTC) time, to order and space pictures across time zones.
    A photo's own offset (+01:00) when it has one; otherwise its time is taken as this PC's local
    time (that is also what ExifTool gives for videos, whose dates are stored in UTC)."""
    t = when(item)
    if t is None:
        return None
    off = getattr(item, "offset", None)
    if off:
        sign = -1 if off[0] == "-" else 1
        h, m = int(off[1:3]), int(off[4:6])
        return t - sign * dt.timedelta(hours=h, minutes=m)
    try:
        return t.astimezone(dt.timezone.utc).replace(tzinfo=None)
    except (OSError, OverflowError, ValueError):
        return t


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(min(1, math.sqrt(h)))


@dataclass
class Edge:
    item: object
    reason: str          # same_day_start, same_day_end, on_the_way, set_apart, same_people
    km: float = None     # how far from home, when known
    people: list = field(default_factory=list)      # people of the album also on this picture


def people_of(item):
    """Everyone known on a picture: names in its metadata and faces named in ShotTag (local)."""
    out = list(item.people or []) + [r.get("name") for r in (item.regions or []) if r.get("name")]
    out += list(getattr(item, "faces", []) or [])
    return sorted(set(n for n in out if n))


@dataclass
class Event:
    items: list
    start: dt.date
    end: dt.date
    name: str
    folder: Path
    existing: bool = False
    edge: list = field(default_factory=list)
    away: bool = False
    named: str = ""          # "calendar": the name is an event of yours


@dataclass
class Plan:
    events: list
    home: tuple
    loose: int           # items that stay where they are


def find_home(points):
    """The place where the most different days were spent: ~10 km squares."""
    days = {}
    for t, g in points:
        days.setdefault((round(g[0], 1), round(g[1], 1)), set()).add(t.date())
    if not days:
        return None
    cell = max(days, key=lambda c: len(days[c]))
    near = [g for t, g in points if (round(g[0], 1), round(g[1], 1)) == cell]
    return (sum(g[0] for g in near) / len(near), sum(g[1] for g in near) / len(near))


def _fill_positions(rows):
    """rows: [(time, item, gps or None)] sorted. Missing positions from the closest in time."""
    known = [(t, g) for t, _i, g in rows if g]
    out = []
    j = 0
    for t, it, g in rows:
        if g is None and known:
            while j + 1 < len(known) and known[j + 1][0] <= t:
                j += 1
            cands = [known[k] for k in (j, j + 1) if 0 <= k < len(known)]
            best = min(cands, key=lambda c: abs((c[0] - t).total_seconds()))
            if abs(best[0] - t) <= POSITION_REACH:
                g = best[1]
        out.append((t, it, g))
    return out


def _middle(points):
    """The middle of a set of positions (median of latitudes and of longitudes), or None."""
    if not points:
        return None
    la = sorted(p[0] for p in points)
    lo = sorted(p[1] for p in points)
    return la[len(la) // 2], lo[len(lo) // 2]


def _median_km(session, home):
    d = sorted(km(g, home) for _t, _i, g in session if g)
    return d[len(d) // 2] if d else None


def _sessions(rows):
    out, cur = [], []
    for r in rows:
        if cur and r[0] - cur[-1][0] > SESSION_GAP:
            out.append(cur)
            cur = []
        cur.append(r)
    if cur:
        out.append(cur)
    return out


def suggest_name(rows, home, gz=None, language="en"):
    """A name to start from: the places of a trip, or the day."""
    if home:
        towns = Counter()
        try:
            from . import geocode
            gz = gz or geocode.shared()
            seen = 0
            for _t, _i, g in rows[:: max(1, len(rows) // 12)]:
                if g and km(g, home) > HOME_KM:
                    # GeoNames lists districts as towns: the biggest place within reach names the trip
                    near = gz.towns_near(g[0], g[1], NAME_KM)
                    if near:
                        town = max(near, key=lambda d_p: d_p[1].population)[1]
                        towns[gz.town_name(town, language)] += 1
                        seen += 1
        except Exception:
            pass
        if towns:
            (first, n1), *rest = towns.most_common(2)
            # a second place only when it holds a good share of the pictures
            return first + (f" & {rest[0][0]}" if rest and rest[0][1] * 3 >= n1 else "")
    return ""


def plan(items, layout, root, gz=None, name_for=None, language="en"):
    """Album proposals for a camera folder. name_for(rows, home) may replace the suggested name."""
    rows = []
    for it in items:
        t = instant(it)
        if t:
            rows.append((t, it, tuple(it.gps) if it.gps else None))
    rows.sort(key=lambda r: r[0])
    rows = _fill_positions(rows)
    home = find_home([(t, g) for t, _i, g in rows if g])
    sessions = _sessions(rows)
    times = [t for t, _i, _g in rows]
    info = []
    for s in sessions:
        d = _median_km(s, home) if home else None
        info.append(dict(rows=s, km=d, away=d is not None and d > AWAY_KM))
    # trips: consecutive away sessions, nights included. One or two pictures placed at home in
    # between (a forwarded image) do not end a trip; they are left out of it.
    groups = []
    skipped = []
    for k, s in enumerate(info):
        if s["away"] and groups and groups[-1]["away"] and s["rows"][0][0] - groups[-1]["rows"][-1][0] <= TRIP_GAP \
                and all(len(info[j]["rows"]) <= STRAY for j in range(groups[-1]["last"] + 1, k)):
            groups[-1]["rows"] += s["rows"]
            groups[-1]["last"] = k
            groups[-1]["sessions"].append(k)
            skipped.clear()
        elif not s["away"] and len(s["rows"]) <= STRAY and groups and groups[-1]["away"]:
            skipped.append(k)                 # may be a stray inside a trip: decided by what follows
        else:
            for j in skipped:
                groups.append(dict(rows=list(info[j]["rows"]), away=False, first=j, last=j, sessions=[j]))
            skipped.clear()
            groups.append(dict(rows=list(s["rows"]), away=s["away"], first=k, last=k, sessions=[k]))
    existing = library.albums(layout, root) if root else []
    events = []
    used = set()
    for g in groups:
        edge = []
        if g["away"] and home:
            sess = [list(info[k]["rows"]) for k in g["sessions"]]
            # inside a trip far away, a picture whose own position is home was received, not taken there
            sess = [[x for x in ss if not (x[1].gps and km(tuple(x[1].gps), home) <= HOME_KM)] for ss in sess]
            sess = [ss for ss in sess if ss]
            main = _middle([x[2] for ss in sess for x in ss if x[2]])
            # The way there and back, and lone pictures set apart: asked about, not taken for sure
            for ends in (0, -1):
                apart = False
                while len(sess) > 1:
                    ss = sess[ends]
                    nxt = sess[1 if ends == 0 else -2]
                    mid = _middle([x[2] for x in ss if x[2]])
                    if main and mid and km(mid, main) > TRANSIT_KM:
                        reason = "on_the_way"
                    elif not apart and len(ss) <= STRAY and (len(nxt) > STRAY or not any(it.gps for _t, it, _g in ss)):
                        reason, apart = "set_apart", True       # one lone picture apart, or with no place of its own
                    else:
                        break
                    edge += [Edge(it, reason, km(gp, home) if gp else None) for _t, it, gp in ss]
                    sess.pop(ends)
            r = [x for ss in sess for x in ss]
        else:
            r = g["rows"]
        if len(r) <= MIN_ITEMS:
            continue
        days = sorted(when(x[1]).date() for x in r)
        start, end = days[0], days[-1]
        if g["away"]:
            # The same day the trip starts or ends, just before or after it: on the way, not at home
            for k, reason in ((g["first"] - 1, "same_day_start"), (g["last"] + 1, "same_day_end")):
                if 0 <= k < len(info) and not info[k]["away"]:
                    day = start if reason == "same_day_start" else end
                    edge_days = {when(e.item).date() for e in edge} | {day}
                    for t, it, gp in info[k]["rows"]:
                        dist = km(gp, home) if gp and home else None
                        if when(it).date() in edge_days and (dist is None or dist > HOME_KM):
                            edge.append(Edge(it, reason, dist))
        # The same people as in the album, on pictures taken the same day just before or after it
        counts = Counter(n for _t, it, _g in r for n in people_of(it))
        album_people = {n for n, c in counts.items() if c >= 2}
        if album_people:
            in_album = {id(x[1]) for x in r} | {id(e.item) for e in edge}
            for e in edge:
                e.people = sorted(set(people_of(e.item)) & album_people)
            lo = bisect.bisect_left(times, r[0][0] - dt.timedelta(hours=24))
            hi = bisect.bisect_right(times, r[-1][0] + dt.timedelta(hours=24))
            for t, it, gp in rows[lo:hi]:
                if id(it) in in_album or id(it) in used:
                    continue
                d = when(it).date()
                if (d == start and t < r[0][0]) or (d == end and t > r[-1][0]):
                    shared = sorted(set(people_of(it)) & album_people)
                    if shared:
                        edge.append(Edge(it, "same_people", km(gp, home) if gp and home else None, shared))
        edge.sort(key=lambda e: instant(e.item))
        match = next((a for a in existing if a.start <= start <= a.end + dt.timedelta(days=1)
                      and a.start - dt.timedelta(days=1) <= end <= a.end + dt.timedelta(days=1)), None)
        if r[-1][0] - r[0][0] < dt.timedelta(hours=24):
            end = start            # a party past midnight is dated by the day it started, one album, one day
        if match:
            folder, name, ex = match.folder, match.name, True
        else:
            name = (name_for(r, home) if name_for else suggest_name(r, home, gz, language)) or ""
            folder = Path(root) / library.render(layout, start, end, name or "Album")
            ex = False
        ev = Event([it for _t, it, _g in r], start, end, name, folder, ex, edge, g["away"])
        events.append(ev)
        used.update(id(i) for i in ev.items)
        used.update(id(e.item) for e in edge)
    loose = sum(1 for _t, it, _g in rows if id(it) not in used)
    return Plan(events, home, loose)
