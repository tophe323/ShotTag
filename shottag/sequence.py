"""Dates of an action camera's files, from their numbers. A GoPro numbers photos and videos in the order
they are taken, so photos with a good date say when the videos between them were made.

What goes wrong with these cameras, and what is proposed:
- the videos' clock is a constant number of hours off from the photos' (a time zone): the same shift for all;
- a video has no usable date: a time between the photos before and after it;
- the whole camera has a wrong year (a flat battery): its files move together to the folder's date, so that
  their order, their days and the times between them stay."""
import datetime as dt
import re
from . import config, folderdate
from .scan import parse_date

NUMBER = re.compile(r"^(?:GOPR|GP\d\d|G[HXLS]\d\d|G\d{3})(\d{4})\.\w+$", re.I)     # GOPR0101.JPG, GX010102.MP4
SLACK = dt.timedelta(minutes=2)
REACH = dt.timedelta(days=31)               # further from the folder's date than this, the clock is wrong
GAP = dt.timedelta(hours=12)                # photos further apart than this say too little about a video between them
STEPS = [dt.timedelta(minutes=15 * n) for n in range(-56, 57)]                     # time zones: 14 hours each way


def number(item):
    m = NUMBER.match(item.path.name)
    return int(m.group(1)) if m else None


def usable(item):
    d = parse_date(item.date)
    return d if d and d.strftime("%Y:%m:%d") not in config.CAMERA_DEFAULT_DATES and d.year >= 1990 else None


def shift_text(s):
    minutes = round(abs(s.total_seconds()) / 60)
    h, m = divmod(minutes, 60)
    return " ".join(([f"{h} h"] if h else []) + ([f"{m} min"] if m or not h else []))


def _align(photos, videos):
    """{video index: (new date, why, args)} for the videos that do not fit between the photos.
    photos: [(number, date, name)], in order; videos: [(number, date or None, duration, name)], in order."""
    def around(n):
        return (next((p for p in reversed(photos) if p[0] < n), None), next((p for p in photos if p[0] > n), None))
    near = [around(v[0]) for v in videos]

    def fits(k, s):
        _n, t, length, _name = videos[k]
        a, b = near[k]
        return t is not None and (not a or t + s >= a[1] - SLACK) and (not b or t + s + length <= b[1] + SLACK)

    known = [k for k, v in enumerate(videos) if v[1] and any(near[k])]
    zero = dt.timedelta(0)
    count = {s: sum(fits(k, s) for k in known) for s in STEPS}
    best = max(STEPS, key=lambda s: (count[s], s == zero, s.total_seconds() % 3600 == 0, -abs(s))) if known else zero
    if not known or count[best] < max(1, 0.6 * len(known)):
        best = zero

    def files(k):
        return ", ".join(x for x in (near[k][0] and near[k][0][2], videos[k][3], near[k][1] and near[k][1][2]) if x)
    out, lost = {}, []
    for k, (_n, t, _length, _name) in enumerate(videos):
        if t is not None and (fits(k, best) or (best and not any(near[k]))):
            if best:
                out[k] = (t + best, "sequence", dict(shift=shift_text(best), files=files(k)))
        else:
            lost.append(k)
    runs = {}                               # the videos without a place, by the photos around them
    for k in lost:
        runs.setdefault(tuple(p and p[0] for p in near[k]), []).append(k)
    for ks in runs.values():
        a, b = near[ks[0]]
        if a and b and zero <= b[1] - a[1] <= GAP:
            free = max(b[1] - a[1] - sum((videos[k][2] for k in ks), zero), zero) / (len(ks) + 1)
            t = a[1]
            for k in ks:
                t += free
                out[k] = (t.replace(microsecond=0), "between", dict(files=files(k)))
                t += videos[k][2]
        else:                               # one side only: next to that photo, when the video has no date at all
            for i, k in enumerate(ks):
                if videos[k][1] is None and (a or b):
                    near_by = a[1] + dt.timedelta(minutes=i + 1) if a else b[1] - dt.timedelta(minutes=len(ks) - i)
                    out[k] = (near_by, "between", dict(files=files(k)))
    return out


def dates(items):
    """{path: (new date, why, args)}, or {path: None} when its own date is right, for the files of action
    cameras. Files this says nothing about are not in the answer."""
    groups = {}
    for it in items:
        if number(it) is not None:
            groups.setdefault(it.folder, []).append(it)
    out = {}
    for group in groups.values():
        group.sort(key=lambda i: (number(i), i.path.name.lower()))
        now = {id(i): usable(i) for i in group}
        why = {}
        photos = [i for i in group if i.kind == "photo" and now[id(i)]]
        ordered = sum(now[id(a)] <= now[id(b)] for a, b in zip(photos, photos[1:]))
        videos = [i for i in group if i.kind == "video"]
        if photos and videos and ordered >= 0.9 * (len(photos) - 1):
            keep, last = [], None
            for i in photos:                # a photo that goes back in time says nothing
                if last is None or now[id(i)] >= last:
                    keep.append((number(i), now[id(i)], i.path.name))
                    last = now[id(i)]
            found = _align(keep, [(number(v), now[id(v)], dt.timedelta(seconds=v.duration or 0), v.path.name) for v in videos])
            for k, (t, reason, args) in found.items():
                now[id(videos[k])], why[id(videos[k])] = t, (reason, args)
        fd = folderdate.for_path(group[0].above + group[0].rel_dirs)[0]
        move, last = None, None
        for i in group:
            t = now[id(i)]
            if t is None:
                continue                    # no date and nothing around it: the usual rule
            if fd and not (fd.start - REACH <= t.date() <= fd.end + REACH):
                if move is None or not (last - dt.timedelta(days=1) <= t <= last + REACH):
                    move = dt.timedelta(days=(fd.start - t.date()).days)      # a new run: the clock was reset
                last = t
                out[str(i.path)] = (t + move, "clock", {})
            else:
                reason = why.get(id(i))
                out[str(i.path)] = (t, *reason) if reason else None
    return out
