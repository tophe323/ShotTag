"""What you decided and have not applied yet, for each folder, in the data folder (workspace.sqlite), so
closing the app or opening another folder loses nothing. Nothing here touches a photo.

An answer belongs to the very same file (size and time). When another program changed the file since,
what you had accepted is asked again instead of being applied to a file you have not seen."""
import datetime as dt
import json
import logging
import os
import sqlite3
from dataclasses import asdict, fields
from pathlib import Path
from . import proposals as P, tools
from .index import stamp
from .scan import Item, sidecar_of

log = logging.getLogger("shottag")
KEPT = ("accepted", "rejected")
NAMES = {f.name for f in fields(P.Proposal)}
SCHEMA = """
CREATE TABLE IF NOT EXISTS folders (root TEXT PRIMARY KEY, shown TEXT, opened TEXT, photos INTEGER, videos INTEGER, whole INTEGER);
CREATE TABLE IF NOT EXISTS items (path TEXT, root TEXT, stamp TEXT, value TEXT, PRIMARY KEY (root, path));
CREATE TABLE IF NOT EXISTS names (root TEXT, key TEXT, name TEXT, PRIMARY KEY (root, key));
CREATE TABLE IF NOT EXISTS choices (root TEXT, path TEXT, stamp TEXT, value TEXT);
CREATE TABLE IF NOT EXISTS qualities (path TEXT PRIMARY KEY, stamp TEXT, value TEXT);
CREATE TABLE IF NOT EXISTS pictures (path TEXT PRIMARY KEY, stamp TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS answers (root TEXT, path TEXT, field TEXT, person TEXT, status TEXT, stamp TEXT, value TEXT,
  PRIMARY KEY (root, path, field, person));
"""


# What the setup screen was told and how far the scan went, added in the second step of 0.7
ADDED = {"organize": "TEXT", "cloud": "TEXT", "faces": "INTEGER DEFAULT 0", "looked": "INTEGER DEFAULT 0", "stopped": "TEXT DEFAULT ''",
         "moving": "INTEGER DEFAULT 0"}          # files staged to move or to the bin (third step)
READING = 2             # raise it when scan.py reads more from a file: every file is then read once more
TUPLES = ("rel_dirs", "gps", "track_gps", "above")


def read_stamp(path):
    """Changes when the file or its sidecar does. None when the file is gone."""
    st = stamp_or_none(path)
    return st and f"{READING}|{st}|{stamp_or_none(sidecar_of(path))}"


def item_text(item):
    d = {f.name: getattr(item, f.name) for f in fields(item) if f.name != "ran"}
    return json.dumps({**d, "path": str(item.path)}, ensure_ascii=False)


def item_from(text):
    d = json.loads(text)
    d.update({k: tuple(d[k]) for k in TUPLES if d[k] is not None}, path=Path(d["path"]))
    return Item(**d)


def root_key(root):
    return os.path.normcase(os.path.abspath(root))


def stamp_or_none(path):
    try:
        return stamp(path)
    except OSError:
        return None


def key_of(p):
    return p.path, p.field, p.person


class Workspace:
    def __init__(self, path=None):
        self.path = Path(path or tools.app_data() / "workspace.sqlite")
        try:
            self._open()
        except sqlite3.DatabaseError:           # damaged: set aside, never thrown away, and the app still opens
            self.db.close()
            aside = self.path.with_name(f"workspace-damaged-{dt.datetime.now():%Y%m%d-%H%M%S}.sqlite")
            log.exception("workspace.sqlite is damaged: kept as %s", aside.name)
            os.replace(self.path, aside)
            self._open()
        self._known = {}                        # what is saved for the files on screen: {key: (status, value)}

    def _open(self):
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.executescript(SCHEMA)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:    # before 0.8 no HEIC photo could be read: look again
            self.db.execute("DELETE FROM qualities WHERE value='null' AND (path LIKE '%.heic' OR path LIKE '%.heif')")
            self.db.execute("PRAGMA user_version=1")
        have = {r[1] for r in self.db.execute("PRAGMA table_info(folders)")}
        for name, kind in ADDED.items():
            if name not in have:
                self.db.execute(f"ALTER TABLE folders ADD COLUMN {name} {kind}")

    def close(self):
        self.db.close()

    def opened(self, root, photos, videos, whole=True):
        """This folder was read now. whole: the read was not stopped."""
        self.db.execute("INSERT INTO folders (root, shown, opened, photos, videos, whole) VALUES (?,?,?,?,?,?) ON CONFLICT (root) "
                        "DO UPDATE SET shown=excluded.shown, opened=excluded.opened, photos=excluded.photos, "
                        "videos=excluded.videos, whole=excluded.whole",
                        (root_key(root), str(root), dt.datetime.now().isoformat(), photos, videos, int(whole)))

    def note(self, root, **what):
        """Keeps the setup answers (organize, cloud: "yes" or "no") and how far the scan went."""
        assert set(what) <= set(ADDED)
        self.db.execute(f"UPDATE folders SET {', '.join(k + '=?' for k in what)} WHERE root=?", (*what.values(), root_key(root)))

    def folder(self, root):
        """What is known of one folder, or None."""
        return next((f for f in self.folders(-1) if root_key(f["root"]) == root_key(root)), None)

    # --- the files as they were read, so that opening a folder again reads only what changed
    def items(self, root, paths):
        """{path: Item} for the files unchanged since they were read. The ones that are gone are forgotten."""
        root, want, out, gone = root_key(root), {str(p) for p in paths}, {}, []
        for path, st, value in self.db.execute("SELECT path, stamp, value FROM items WHERE root=?", (root,)).fetchall():
            if path not in want:
                gone.append((root, path))
            elif st == read_stamp(path):
                try:
                    out[path] = item_from(value)
                except (TypeError, KeyError, ValueError):       # kept by another version: read again
                    pass
        self.db.executemany("DELETE FROM items WHERE root=? AND path=?", gone)
        return out

    def keep_items(self, root, items, stamps):
        """stamps: {path: read_stamp} taken before reading, so a file changed meanwhile is read again."""
        self.db.execute("BEGIN")
        self.db.executemany("INSERT OR REPLACE INTO items (root, path, stamp, value) VALUES (?,?,?,?)",
                            [(root_key(root), str(i.path), stamps[str(i.path)], item_text(i)) for i in items])
        self.db.execute("COMMIT")

    def read_again(self, paths=None):
        """These files (or all) are read again next time: a write can leave a file its size and its time."""
        if paths is None:
            self.db.execute("DELETE FROM items")
        else:
            self.db.executemany("DELETE FROM items WHERE path=?", [(str(p),) for p in paths])

    def album_names(self, root):
        return dict(self.db.execute("SELECT key, name FROM names WHERE root=?", (root_key(root),)))

    def keep_album_names(self, root, names):
        self.db.executemany("INSERT OR REPLACE INTO names VALUES (?,?,?)", [(root_key(root), k, n) for k, n in names.items()])

    # --- the virtual folders (session.py)
    def choices(self, root):
        """[(path, stamp, value)]: albums used or renamed, photos moved, kept or put in the bin."""
        return self.db.execute("SELECT path, stamp, value FROM choices WHERE root=?", (root_key(root),)).fetchall()

    def keep_choices(self, root, rows):
        if sorted(rows, key=str) == sorted(self.choices(root), key=str):
            return
        self.db.execute("BEGIN")
        self.db.execute("DELETE FROM choices WHERE root=?", (root_key(root),))
        self.db.executemany("INSERT INTO choices VALUES (?,?,?,?)", [(root_key(root), *r) for r in rows])
        self.db.execute("COMMIT")

    # --- how sharp and how bright, measured once for each photo
    def qualities(self, paths):
        """{path: suggest.Quality, or None for one that cannot be read}, for the photos measured and unchanged since."""
        from .suggest import Quality
        want, out = {str(p) for p in paths}, {}
        for path, st, value in self.db.execute("SELECT path, stamp, value FROM qualities"):
            if path in want and st == stamp_or_none(path):
                d = json.loads(value)
                out[path] = Quality(**d) if d else None
        return out

    def keep_qualities(self, found):
        self.db.execute("BEGIN")
        self.db.executemany("INSERT OR REPLACE INTO qualities VALUES (?,?,?)",
                            [(p, stamp_or_none(p), json.dumps(asdict(q) if q else None)) for p, q in found.items()])
        self.db.execute("COMMIT")

    def pictures(self, paths):
        """{path: hash of its picture data, or None when it cannot be read}, for the files compared and unchanged since."""
        want = {str(p) for p in paths}
        return {path: h for path, st, h in self.db.execute("SELECT path, stamp, hash FROM pictures") if path in want and st == stamp_or_none(path)}

    def keep_pictures(self, found):
        self.db.executemany("INSERT OR REPLACE INTO pictures VALUES (?,?,?)", [(p, stamp_or_none(p), h) for p, h in found.items()])

    def restore(self, root, found, paths):
        """The suggestions just found, with what you had already answered. paths: the files read now; the
        answers of files not read (Stop was pressed) stay saved and wait."""
        root, paths = root_key(root), set(paths)
        self._known, saved, gone = {}, {}, []
        there = Path(root).is_dir()
        for path, field, person, status, st, value in self.db.execute(
                "SELECT path, field, person, status, stamp, value FROM answers WHERE root=?", (root,)).fetchall():
            key = (path, field, person)
            if path not in paths:
                if there and not Path(path).exists():
                    gone.append((root, *key))
                continue
            self._known[key] = (status, value)
            p = P.Proposal(**{k: v for k, v in json.loads(value).items() if k in NAMES})
            p.status = status
            if st != stamp_or_none(path):
                if status == "accepted":
                    p.status = "pending"
                    saved[key] = (p, True)
                continue
            saved[key] = (p, False)
        self.db.executemany("DELETE FROM answers WHERE root=? AND path=? AND field=? AND person=?", gone)
        out = []
        for p in found:
            mine, changed = saved.pop(key_of(p), (None, False))
            out.append(p if mine is None or changed else mine)      # changed elsewhere: the new suggestion, to check
        return out + [p for p, _changed in saved.values()]

    def save(self, root, proposals, again=()):
        """Writes the answers that differ from what is saved. again: files just written, whose size and time
        are new."""
        root, again = root_key(root), set(again)
        want = {}
        for p in proposals:
            if p.status in KEPT:
                d = asdict(p)
                d.update(id=0, result="", result_args={})
                want[key_of(p)] = (p.status, json.dumps(d, ensure_ascii=False, default=str))
        new = [k for k, v in want.items() if self._known.get(k) != v or k[0] in again]
        old = [k for k in self._known if k not in want]
        if new or old:
            self.db.execute("BEGIN")
            self.db.executemany("DELETE FROM answers WHERE root=? AND path=? AND field=? AND person=?",
                                [(root, *k) for k in old])
            self.db.executemany("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?,?,?)",
                                [(root, *k, want[k][0], stamp_or_none(k[0]), want[k][1]) for k in new])
            self.db.execute("COMMIT")
        self._known = want

    def folders(self, limit=4):
        """The folders read last, with how many accepted changes wait in each."""
        return [dict(root=Path(shown), photos=ph, videos=vi, whole=bool(whole), staged=n + (moving or 0), organize=org, cloud=cloud, faces=faces or 0,
                     looked=looked or 0, stopped=stopped or "")
                for shown, ph, vi, whole, org, cloud, faces, looked, stopped, moving, n in self.db.execute(
            "SELECT shown, photos, videos, whole, organize, cloud, faces, looked, stopped, moving, (SELECT COUNT(*) FROM answers a WHERE a.root=f.root AND a.status='accepted') "
            "FROM folders f ORDER BY opened DESC LIMIT ?", (limit,))]
