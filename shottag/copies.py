"""The same photo or video twice, under other names or in other folders. What counts is the picture data (the same
check as before every write, writer.picture_hash): the details in the files may differ. Files are only read.

Reading that data takes time, so only files that look the same at first sight are compared: photos with the same size
and fingerprint (suggest.py measured it), videos with the same size and length, and the same few parts of their data."""
import hashlib
import re
from pathlib import Path

AGAIN = re.compile(r"\(\d+\)$|[ _-]+(copy|copie|kopie)\b.*$|~\d+$", re.I)       # what Windows, Google and phones add to a second copy
HOLDS = (("keywords", lambda i: i.keywords), ("a description", lambda i: i.about), ("a place", lambda i: i.gps), ("a date", lambda i: i.date),
         ("people", lambda i: i.people), ("stars", lambda i: i.rating), ("a score", lambda i: i.score), ("marks", lambda i: i.roles),
         ("an album name", lambda i: i.event))


PART = 65536                                    # bytes read at the start, middle and end of a video's data


def glimpse(path):
    """The size of a video's data and a few parts of it, for a first comparison without reading it all. MP4 and MOV keep
    it in "mdat" boxes, which writing details may move but not change; other videos are never written: the whole file."""
    size = Path(path).stat().st_size
    with open(path, "rb") as f:
        spans, at = [], 0
        while at + 8 <= size:
            f.seek(at)
            head = f.read(16)
            n, kind, skip = int.from_bytes(head[:4], "big"), head[4:8], 8
            if n == 1:
                n, skip = int.from_bytes(head[8:16], "big"), 16
            elif n == 0:
                n = size - at
            if n < skip or at + n > size:
                break
            if kind == b"mdat":
                spans.append((at + skip, n - skip))
            at += n
        start, length = max(spans, key=lambda x: x[1], default=(0, size))
        h = hashlib.sha256()
        for k in (0, max(length // 2, 0), max(length - PART, 0)):
            f.seek(start + k)
            h.update(f.read(min(PART, length - k)))
    return length, h.hexdigest()


def candidates(items, qualities):
    """The files that have a possible copy."""
    groups = {}
    for i in items:
        q = qualities.get(str(i.path))
        same = round(i.duration, 1) if i.kind != "photo" else q.fingerprint if q else i.date
        if same is not None:
            groups.setdefault((i.kind, i.width, i.height, same), []).append(i)
    out = []
    for (kind, *_same), g in groups.items():
        if len(g) > 1 and kind != "photo":
            parts = {}
            for i in g:
                try:
                    parts.setdefault(glimpse(i.path), []).append(i)
                except OSError:                 # gone, or in use
                    continue
            out += [i for p in parts.values() if len(p) > 1 for i in p]
        elif len(g) > 1:
            out += g
    return out


def holds(item):
    return [name for name, has in HOLDS if has(item)]


def _rank(item):
    """The one to keep comes first: written by ShotTag, then the most details, then the plainest name."""
    name = item.path.stem
    return not (item.shottag_version or item.done), -len(holds(item)), bool(AGAIN.search(name)), len(name), str(item.path)


def _words(parts):
    return " and ".join([", ".join(parts[:-1])] * (len(parts) > 1) + parts[-1:])


def duplicates(items, pictures):
    """{path: (path of the copy to keep, why)}. pictures: {path: hash of the picture data, None when it cannot be read}."""
    groups, out = {}, {}
    for i in items:
        if pictures.get(str(i.path)):
            groups.setdefault((i.kind, pictures[str(i.path)]), []).append(i)
    for g in groups.values():
        best, *others = sorted(g, key=_rank)
        for o in others:
            more, less = [x for x in holds(best) if x not in holds(o)], [x for x in holds(o) if x not in holds(best)]
            where = f" in {best.path.parent.name}" if best.path.parent != o.path.parent else ""
            why = f"Exactly the same {o.kind} as {best.path.name}{where}" + (f", which also has {_words(more)}." if more else
                                                                            ", which ShotTag completed." if _rank(best)[0] < _rank(o)[0] else ".")
            out[str(o.path)] = str(best.path), why + (f" This one has {_words(less)}, the other does not." if less else "")
    return out


def compare(items, known, step=lambda n, total: None, cancelled=lambda: False, found=lambda part: None):
    """found({path: hash}) for each file that needs it. False when stopped."""
    from . import exif, writer
    todo = [i for i in items if str(i.path) not in known]
    if not todo:
        return True
    et = exif.ExifTool()
    try:
        step(0, len(todo))
        for n, i in enumerate(todo):
            if cancelled():
                return False
            try:
                h = writer.picture_hash(et, Path(i.path))
            except OSError:
                h = None
            found({str(i.path): h})
            step(n + 1, len(todo))
    finally:
        et.close()
    return True
