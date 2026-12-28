"""One open folder and its virtual folders: where each file would go if you applied now. Nothing here touches
a file; commit.py does, after the preview.

Each file is in exactly one folder: the Recycle Bin, else where you put it, else Review junk, Screenshots or
Memes, else its album (Organize: Yes) or its real folder (Organize: No).

A suggested album, Screenshots and Memes move nothing until you use them. Folder keys: album:..., small, shots,
memes, junk, bin, dir:<path>. None is all of them."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from . import copies, library, suggest
from .index import stamp

POOR = 30                       # a score below this, when nobody said what kind of picture it is
AI_KINDS = {"meme": "meme", "screenshot": "shot", "document": "receipt", "poor": "blurry"}
JUNK = ("copy", "blurry", "same", "receipt")
SAID = {"blurry": "Blurred, blank or taken by accident.", "receipt": "A receipt, a document or a label.",
        "meme": "A meme or a picture made to be shared.", "shot": "A screenshot."}
MIGHT = {
    "same_day_start": "Taken the same day the trip starts, before you got there.",
    "same_day_end": "Taken the same day the trip ends, after you left.",
    "on_the_way": "Taken on the way, far from where the trip happened.",
    "set_apart": "Taken hours apart from the rest of the trip.",
    "same_people": "Taken the same day, with people of this album.",
}


@dataclass
class Find:
    kind: str                   # copy, blurry, same, receipt, shot, meme
    reason: str
    ai: bool = False            # Cloud AI said so, else this computer
    best: str = None            # for "copy" and "same": the one to keep


@dataclass
class Folder:
    key: str
    name: str
    count: int
    group: str = ""             # the title it stands under
    sign: str = ""              # ? suggested, ✓ its moves are staged
    depth: int = 0
    tip: str = ""
    short: str = ""             # for a narrow list: the month and the name


def album_key(ev):
    return f"{ev.start}|{ev.end}|{ev.items[0].path.name}"


def find(items, scores, qualities, pictures=None):
    """{path: Find}: junk, screenshots and memes. scores: {path: what an AI or the file says}; qualities:
    {path: suggest.Quality}, for the photos measured on this computer; pictures: {path: hash of the picture data}. What Cloud AI saw wins over a guess."""
    out, rest = {p: Find("copy", why, False, best) for p, (best, why) in copies.duplicates(items, pictures or {}).items()}, []
    for it in items:
        if it.kind != "photo" or str(it.path) in out:
            continue
        path = str(it.path)
        v, q = scores.get(path), qualities.get(path)
        kind, ai = (v or {}).get("kind"), bool(v) and str(v.get("by")).split("-")[0] != "local"
        said = f" Score {v['score']}." if v else ""
        if kind in AI_KINDS:
            k = AI_KINDS[kind]
            out[path] = Find(k, SAID[k] + (said if k == "blurry" else ""), ai)
        elif kind is None and suggest.is_screenshot(it):
            out[path] = Find("shot", SAID["shot"])
        elif kind is None and v and v["score"] < POOR:
            out[path] = Find("blurry", "A very low score." + said, ai)
        elif kind is None and q and q.reasons and not suggest.is_received(it):
            out[path] = Find("blurry", suggest.REASONS[q.reasons[0]] + said)
        else:
            rest.append(it)
    groups = {}
    known = [i for i in rest if qualities.get(str(i.path))]
    for weak, best in suggest.near_duplicates(known, {str(i.path): qualities[str(i.path)] for i in known}).items():
        groups.setdefault(best, {best}).add(weak)
    score = lambda p: (scores.get(p) or {}).get("score", -1)
    for g in groups.values():                   # the score decides, else the sharpest
        best = max(sorted(g), key=lambda p: (score(p), qualities[p].sharpness))
        name = Path(best).name + (f" (score {score(best)})" if score(best) >= 0 else "")
        for p in g - {best}:
            out[p] = Find("same", f"Nearly the same as {name}.", False, best)
    return out


@dataclass
class Session:
    root: Path = None
    organize: bool = False
    plan: object = None                         # sorting.Plan
    library: Path = None
    layout: object = None
    destinations: dict = field(default_factory=dict)        # {"shots": folder or None, "memes": ...}
    saved: tuple = ()                           # [(path or "", stamp, value)] as workspace.choices gives them

    def __post_init__(self):
        self.items, self.where, self.finds, self.marked = {}, {}, {}, set()
        self.put, self.kept, self.binned = {}, set(), set()
        self.used, self.names, self.merged = set(), {}, {}
        self.stamps, self.waiting, self._input, self._lists = {}, [], None, {}
        self.albums, self.base, self.edges = {}, {}, {}
        for ev in (self.plan.events if self.organize and self.plan else []):
            key = "album:" + album_key(ev)
            self.albums[key] = ev
            self.base.update({str(i.path): key for i in ev.items})
            for e in ev.edge:
                self.edges.setdefault(str(e.item.path), (key, MIGHT.get(e.reason, "")))
        self._restore(self.saved)

    # --- where each file is
    def refresh(self, items, scores, qualities, marked, pictures=None):
        """The files, what is known of them, or the marks changed."""
        now = ([str(i.path) for i in items], scores, len(qualities), dict(pictures or {}))
        if now != self._input:
            self._input = now
            self.finds = find(items, scores, qualities, pictures)
        self.items = {str(i.path): i for i in items}
        self.marked = set(marked)
        self._place()

    def _place(self):
        self.where = {p: self._folder(p) for p in self.items}
        self._lists = {}
        for p, k in self.where.items():
            self._lists.setdefault(k, []).append(p)

    def _album(self, key):
        """The album this one ended in."""
        while key in self.merged:
            key = self.merged[key]
        return key

    def _home(self, path):
        """The folder it is in before anything is said about it."""
        if not self.organize:
            return f"dir:{Path(path).parent}"
        key = self.base.get(path)
        return self._album(key) if key else "small"

    def _folder(self, path):
        if path in self.binned:
            return "bin"
        if path in self.put:
            return self._album(self.put[path])
        f = self.finds.get(path)
        if f and self.is_junk(path):
            return "junk"
        if f and self.organize and f.kind in ("shot", "meme"):
            return "shots" if f.kind == "shot" else "memes"
        return self._home(path)

    def is_junk(self, path):
        """Worth a look before it goes. Never a photo you marked or kept, nor the last copy of a scene."""
        f = self.finds.get(path)
        return bool(f and f.kind in JUNK and path not in self.kept and path not in self.marked
                    and not (f.best and (f.best in self.binned or f.best not in self.items)))

    def paths(self, key=None):
        """The files of a folder. With Organize: No, Screenshots and Memes only filter: the file is in its folder too."""
        if key is None:
            return list(self.items)
        if not self.organize and key in ("shots", "memes"):
            kind = "shot" if key == "shots" else "meme"
            return [p for p, f in self.finds.items() if f.kind == kind and self.where.get(p) not in (None, "bin")]
        return list(self._lists.get(key, ()))

    def count(self, key=None):
        return len(self.paths(key))

    def might(self, path):
        """(album, why) when a file outside the albums may belong to one."""
        key, why = self.edges.get(path, (None, ""))
        return (self._album(key), why) if key and self.where.get(path) == "small" else None

    # --- the folders, as listed
    def folders(self):
        out = [Folder(None, "All photos", len(self.items))]
        add = lambda key, name, group="", **k: out.append(Folder(key, name, self.count(key), group, **k))
        if self.organize:
            for key in self.shown_albums():
                add(key, self.path_of(key).name, "ALBUMS", sign="✓" if key in self.used else "?", tip=str(self.path_of(key)),
                    short=f"{self.albums[key].start:%Y-%m} {self.album_name(key)}")
            add("small", "Small groups", "ALBUMS", tip="Too few photos for an album. They stay where they are unless you move them to one.")
        else:
            for d, depth in self._real_folders():
                add(f"dir:{d}", d.name or str(d), "FOLDERS", depth=depth, tip=str(d))
        for key, name in (("shots", "Screenshots"), ("memes", "Memes")):
            sign = "" if not self.organize else "✓" if key in self.used else "?" if self.count(key) else ""
            add(key, name, "OTHER" if self.organize else "SHOW ONLY", sign=sign)
        add("junk", "Review junk", "TO CHECK")
        add("bin", "Recycle Bin", "TO CHECK")
        return out

    def shown_albums(self):
        """The albums, by date, without the empty ones."""
        return [k for k, ev in sorted(self.albums.items(), key=lambda x: (x[1].start, x[0])) if k not in self.merged and self._lists.get(k)]

    def _real_folders(self):
        dirs = sorted({Path(k[4:]) for k in self._lists if k.startswith("dir:")} | {Path(p).parent for p in self.items},
                      key=lambda d: [x.casefold() for x in d.parts])
        return [(d, sum(o in d.parents for o in dirs)) for d in dirs]

    # --- albums
    def album_name(self, key):
        return self.names.get(key) or self.albums[key].name or "Album"

    def path_of(self, key):
        """Where the files of a folder go; None when they stay where they are."""
        if key in self.albums:
            ev = self.albums[key]
            if ev.existing:
                return Path(ev.folder)
            days = [ev] + [self.albums[k] for k in self.merged if self._album(k) == key]
            return Path(self.library) / library.render(self.layout, min(e.start for e in days), max(e.end for e in days),
                                                       self.album_name(key))
        if key in ("shots", "memes"):
            return Path(self.destinations[key]) if self.destinations.get(key) else None
        return Path(key[4:]) if key and key.startswith("dir:") else None

    def suggested(self, key):
        """A folder that waits for your yes."""
        return key not in self.used and (key in self.albums or self.organize and key in ("shots", "memes") and self.count(key) > 0)

    def can_use(self, key):
        return self.organize and self.path_of(key) is not None

    def use(self, key, yes=True):
        self.used.add(key) if yes else self.used.discard(key)

    def can_rename(self, key):
        return key in self.albums and not self.albums[key].existing

    def rename(self, key, name):
        if name.strip() and self.can_rename(key):
            self.names[key] = library.clean_name(name)

    def merge(self, key, into):
        """Every file of this album goes with the other. Files you put in it by hand too."""
        if key == into or key not in self.albums or into not in self.albums or self._album(into) == key:
            raise ValueError("an album is merged into another one")
        self.merged[key] = self._album(into)
        self.used.discard(key)
        self._place()

    # --- files
    def _said(self, paths):
        for p in paths:
            self.stamps[p] = _stamp(p)
        self._place()

    def move(self, paths, key):
        """Into another folder of this list. Never the bin, never Review junk."""
        assert key in ("small", "shots", "memes") or key in self.albums or key.startswith("dir:")
        for p in paths:
            self.binned.discard(p)
            self.kept.add(p)
            self.put[p] = key
            if self._home(p) == key and not self.finds.get(p):
                del self.put[p]
        self._said(paths)

    def keep(self, paths):
        """Not junk: back with the others."""
        self.kept.update(paths)
        self._said(paths)

    def bin(self, paths):
        self.binned.update(paths)
        self._said(paths)

    def put_back(self, paths):
        self.binned.difference_update(paths)
        self._said(paths)

    def set_marked(self, path, yes):
        if (path in self.marked) != yes:
            self.marked.add(path) if yes else self.marked.discard(path)
            self._place()

    # --- what is staged
    def moves(self):
        """[(file, folder it goes to, album or None)], for the files that change folder."""
        out, dest = [], {}
        for p, k in self.where.items():
            if k in self.used or k.startswith("dir:") and p in self.put:
                if k not in dest:
                    dest[k] = self.path_of(k)
                if dest[k] and _same(dest[k]) != _same(Path(p).parent):
                    out.append((p, dest[k], k if k in self.albums else None))
        return out

    def bins(self):
        return [p for p in self.items if p in self.binned]

    def staged(self):
        return len(self.moves()) + len(self.bins())

    def discard(self):
        """No move and nothing to the bin any more. Album names, merges and photos you kept stay."""
        self.used.clear()
        self.binned.clear()
        if not self.organize:
            self.put.clear()
        self._place()

    # --- taking the last decision back
    PARTS = ("put", "kept", "binned", "used", "names", "merged", "stamps")

    def snapshot(self):
        return {k: getattr(self, k).copy() for k in self.PARTS}

    def go_back(self, before):
        for k in self.PARTS:
            setattr(self, k, before[k].copy())
        self._place()

    # --- after Apply
    def moved(self, places):
        """{old path: new path} of files that left their folder: what was said of them is done."""
        for old, new in places.items():
            kept, k = old in self.kept, self.where.get(old)
            self.forget([old])
            if k in self.albums:
                self.base[new] = k
            if kept:
                self.kept.add(new)

    def forget(self, paths):
        """They are not in this folder any more."""
        for p in paths:
            for d in (self.put, self.stamps, self.base, self.edges):
                d.pop(p, None)
            self.kept.discard(p)
            self.binned.discard(p)

    def applied(self):
        """All that was staged is done. A photo that comes to one of these albums later is a new question."""
        self.used.clear()
        self._place()

    def leave(self, paths):
        """They stay in their real folder after all."""
        for p in paths:
            self.put.pop(p, None)
            if self.organize:
                self.put[p] = "small"
        self._said(paths)

    def written(self, paths):
        """ShotTag changed these files itself: what was said of them still holds."""
        for p in paths:
            if p in self.stamps:
                self.stamps[p] = _stamp(p)

    # --- kept between sessions
    def to_save(self):
        """[(path or "", stamp, value)]"""
        out = [(p, self.stamps.get(p) or _stamp(p), json.dumps(dict(put=self.put.get(p), kept=p in self.kept, bin=p in self.binned)))
               for p in sorted({*self.put, *self.kept, *self.binned})]
        asked = {k for k in self.put.values()} | set(self.merged.values())
        for key in sorted(self.albums):
            if key in self.used or key in self.names or key in self.merged or key in asked:
                out.append(("", key, json.dumps(dict(used=key in self.used, name=self.names.get(key), merged=self.merged.get(key),
                                                     files=[str(i.path) for i in self.albums[key].items]))))
        out += [("", k, json.dumps(dict(used=True))) for k in ("shots", "memes") if k in self.used]
        return out + self.waiting

    def _restore(self, rows):
        """An album is known again by its files, even when a new photo changed its dates."""
        albums, photos, now = {}, [], {}
        for path, st, value in rows:
            v = json.loads(value)
            (photos.append((path, st, v)) if path else albums.update({st: v}))
        mine = {}
        for path, key in self.base.items():
            mine.setdefault(key, set()).add(path)
        for old, v in albums.items():
            if old in ("shots", "memes"):
                self.used.add(old) if self.organize else self.waiting.append(("", old, json.dumps(v)))
                continue
            files = set(v["files"])
            best = max(mine, key=lambda k: len(mine[k] & files), default=None)
            if best and len(mine[best] & files) * 2 >= len(files) and best not in now.values():
                now[old] = best
            elif any(os.path.exists(f) for f in v["files"]):            # Organize is No for now, or the read was stopped
                self.waiting.append(("", old, json.dumps(v)))
        for old, key in now.items():
            v = albums[old]
            if v["used"]:
                self.used.add(key)
            if v["name"]:
                self.names[key] = v["name"]
            if v["merged"] in now and now[v["merged"]] != key:
                self.merged[key] = now[v["merged"]]
        for path, st, v in photos:
            if st != _stamp(path):                  # another program changed it since, or it is gone: asked again
                continue
            put = now.get(v["put"], v["put"])
            if put and (put.startswith("album:") and put not in self.albums or put.startswith("dir:") == self.organize):
                self.waiting.append((path, st, json.dumps(v)))
                continue
            self.stamps[path] = st
            if put:
                self.put[path] = put
            if v["kept"]:
                self.kept.add(path)
            if v["bin"]:
                self.binned.add(path)


def _stamp(path):
    try:
        return stamp(path)
    except OSError:
        return None


def _same(folder):
    return os.path.normcase(os.path.abspath(folder))
