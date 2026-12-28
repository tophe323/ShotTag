"""The journal: every change ShotTag writes, with the old value, the file's hash before and
after, and what is needed to put it back: the sidecar's old bytes, or for a file written in
place only the bytes that changed (its old metadata), never a copy of the whole file.
SQLite; each entry is on disk before the next file is touched."""
import ctypes, datetime as dt, json, os, sqlite3, uuid
from pathlib import Path
from . import tools

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, started TEXT, mode TEXT, root TEXT, undone TEXT);
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY, batch INTEGER, path TEXT, target TEXT, mode TEXT, existed INTEGER,
  before_hash TEXT, after_hash TEXT, media_hash TEXT, before_blob BLOB, backup TEXT,
  changes TEXT, status TEXT, message TEXT, time TEXT, undone TEXT);
CREATE TABLE IF NOT EXISTS moves (
  id INTEGER PRIMARY KEY, batch INTEGER, src TEXT, dst TEXT, size INTEGER, mtime INTEGER, sha256 TEXT,
  status TEXT, message TEXT, time TEXT, undone TEXT);
"""
# Columns added since the first version, added to older journals when they are opened
# parts: which bytes come from patch and which are in the file still, at another place (writer.moved_parts)
LATER_COLUMNS = {"patch": "BLOB", "keep_start": "INTEGER", "keep_end": "INTEGER", "parts": "TEXT"}
# uid names a batch the same way in the journal and in its copies; run is the same for all that one Apply did
LATER_BATCH_COLUMNS = {"uid": "TEXT", "run": "TEXT"}
LIGHT = ("id", "batch", "path", "target", "mode", "existed", "before_hash", "after_hash", "changes", "status", "message", "time",
         "undone", "keep_start", "keep_end", "parts", "backup")         # an entry without its old bytes
INDEXES = """
CREATE INDEX IF NOT EXISTS entries_batch ON entries(batch);
CREATE INDEX IF NOT EXISTS moves_batch ON moves(batch);
"""
COPY_FOLDER = ".shottag"                   # beside the photos; folders starting with a dot are not read as photos
COPY_NAME = "journal.sqlite"


def copy_path(root):
    """Where the journal copy for a library folder lives."""
    return Path(root) / COPY_FOLDER / COPY_NAME


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


class Journal:
    def __init__(self, path=None):
        self.path = Path(path or tools.app_data() / "journal.sqlite")
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.executescript(SCHEMA)
        have = {r[1] for r in self.db.execute("PRAGMA table_info(entries)")}
        for col, kind in LATER_COLUMNS.items():
            if col not in have:
                self.db.execute(f"ALTER TABLE entries ADD COLUMN {col} {kind}")
        have = {r[1] for r in self.db.execute("PRAGMA table_info(batches)")}
        for col, kind in LATER_BATCH_COLUMNS.items():
            if col not in have:
                self.db.execute(f"ALTER TABLE batches ADD COLUMN {col} {kind}")
        self.db.execute("UPDATE batches SET uid=lower(hex(randomblob(16))) WHERE uid IS NULL")
        if self.path.parent.name != COPY_FOLDER:            # the copy beside the photos stays as small as it can
            self.db.executescript(INDEXES)

    def close(self):
        self.db.close()

    def new_batch(self, mode, root="", run=None):
        return self.db.execute("INSERT INTO batches (started, mode, root, uid, run) VALUES (?,?,?,?,?)",
                               (now(), mode, str(root), uuid.uuid4().hex, run)).lastrowid

    def add(self, batch, **e):
        e.setdefault("time", now())
        e["changes"] = json.dumps(e.get("changes", []), ensure_ascii=False)
        cols = ",".join(e)
        return self.db.execute(f"INSERT INTO entries (batch,{cols}) VALUES (?{',?' * len(e)})",
                               (batch, *e.values())).lastrowid

    def add_move(self, batch, **m):
        m.setdefault("time", now())
        cols = ",".join(m)
        return self.db.execute(f"INSERT INTO moves (batch,{cols}) VALUES (?{',?' * len(m)})", (batch, *m.values())).lastrowid

    def update_move(self, move_id, **fields):
        sets = ",".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE moves SET {sets} WHERE id=?", (*fields.values(), move_id))

    def moves(self, batch):
        cur = self.db.execute("SELECT * FROM moves WHERE batch=? ORDER BY id", (batch,))
        names = [c[0] for c in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def update(self, entry_id, **fields):
        sets = ",".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE entries SET {sets} WHERE id=?", (*fields.values(), entry_id))

    def entries(self, batch=None, light=False):
        """light: without the old bytes, which can be large; blobs() has them."""
        q = f"SELECT {', '.join(LIGHT) if light else '*'} FROM entries" + (" WHERE batch=?" if batch else "") + " ORDER BY id"
        cur = self.db.execute(q, (batch,) if batch else ())
        names = [c[0] for c in cur.description]
        out = []
        for row in cur.fetchall():
            d = dict(zip(names, row))
            d["changes"] = json.loads(d["changes"] or "[]")
            out.append(d)
        return out

    def blobs(self, entry_id):
        """(before_blob, patch) of one entry."""
        return self.db.execute("SELECT before_blob, patch FROM entries WHERE id=?", (entry_id,)).fetchone()

    def runs(self):
        """One dict for each Apply, the last one first: its batches in the order they were done (parts), how many files
        were moved, written and binned, how many of them can be undone (can) and whether they are (undone: "", "part",
        "all"). A batch of an older version stands alone."""
        of = {}
        for b, wrote, back in self.db.execute("SELECT batch, SUM(status='written'), SUM(status='written' AND undone IS NOT NULL) "
                                              "FROM entries GROUP BY batch"):
            of[b] = [0, wrote, 0, wrote, back]
        for b, moved, binned, all_moved, back in self.db.execute(
                "SELECT batch, SUM(status='moved' AND src NOT LIKE '%.xmp'), SUM(status='recycled' AND src NOT LIKE '%.xmp'), "
                "SUM(status='moved'), SUM(status='moved' AND undone IS NOT NULL) FROM moves GROUP BY batch"):
            n = of.setdefault(b, [0, 0, 0, 0, 0])
            of[b] = [moved, n[1], binned, n[3] + all_moved, n[4] + back]
        out = {}
        for i, started, mode, root, uid, run in self.db.execute("SELECT id, started, mode, root, uid, run FROM batches ORDER BY id"):
            r = out.setdefault(run or uid, dict(key=run or uid, started=started, root=root, parts=[], moved=0, written=0, binned=0, can=0, back=0))
            r["parts"].append(dict(id=i, mode=mode))
            for k, n in zip(("moved", "written", "binned", "can", "back"), of.get(i, (0,) * 5)):
                r[k] += n
        for r in out.values():
            r["undone"] = "" if not r["back"] else "all" if r["back"] == r["can"] else "part"
            r["can"] -= r.pop("back")
        return sorted((r for r in out.values() if r["moved"] or r["written"] or r["binned"]), key=lambda r: -r["parts"][-1]["id"])

    def files(self, run):
        """[(file, what changed, before, after, "" or "Undone" or why not, where it is)] of one Apply, in the order it was done."""
        from .commit import FIELD_NAMES
        from .ui import show_value
        out = []
        for b in run["parts"]:
            for m in self.moves(b["id"]):
                src, dst = Path(m["src"]), Path(m["dst"] or "")
                if src.suffix.lower() == ".xmp":
                    continue
                state = "Undone" if m["undone"] else "" if m["status"] in ("moved", "recycled") else "Not done"
                if b["mode"] == "delete":
                    out.append((src.name, "Recycle Bin", src.parent.name, "Windows Recycle Bin", state, str(src)))
                else:
                    out.append((src.name, "Folder", src.parent.name, dst.parent.name, state, str(src if m["undone"] else dst)))
            for e in self.entries(b["id"], light=True):
                state = "Undone" if e["undone"] else "" if e["status"] == "written" else "Not done"
                out += [(Path(e["path"]).name, FIELD_NAMES.get(f, f), show_value(f, old), show_value(f, new), state, e["path"])
                        for f, old, new in e["changes"]]
        return out

    def later(self, run):
        """The files of this Apply that a later one changed and that are still so: they are undone from there first."""
        ids = [b["id"] for b in run["parts"]]
        marks = ",".join("?" * len(ids))
        mine = {r[0] for r in self.db.execute(f"SELECT dst FROM moves WHERE batch IN ({marks}) AND status='moved' AND undone IS NULL", ids)}
        mine |= {r[0] for r in self.db.execute(f"SELECT path FROM entries WHERE batch IN ({marks}) AND status='written' AND undone IS NULL", ids)}
        after = {r[0] for r in self.db.execute("SELECT src FROM moves WHERE batch>? AND status IN ('moved', 'recycled') AND undone IS NULL", (max(ids),))}
        after |= {r[0] for r in self.db.execute("SELECT path FROM entries WHERE batch>? AND status='written' AND undone IS NULL", (max(ids),))}
        return sorted(p for p in mine & after if not p.lower().endswith(".xmp"))

    def size(self):
        """Bytes of the journal on this PC."""
        return self.path.stat().st_size

    def batches(self):
        cur = self.db.execute("SELECT b.id, b.started, b.mode, b.root, b.undone, "
                              "(SELECT COUNT(*) FROM entries e WHERE e.batch=b.id AND e.status='written') + "
                              "(SELECT COUNT(*) FROM moves m WHERE m.batch=b.id AND m.status IN ('moved', 'recycled')), b.uid "
                              "FROM batches b ORDER BY b.id DESC")
        return [dict(id=r[0], started=r[1], mode=r[2], root=r[3], undone=r[4], written=r[5], uid=r[6])
                for r in cur.fetchall()]

    def batch_root(self, batch):
        r = self.db.execute("SELECT root FROM batches WHERE id=?", (batch,)).fetchone()
        return r[0] if r else ""

    def export(self, root, tidy=False):
        """Brings the journal copy beside the photos (root/.shottag/journal.sqlite) up to date with this folder's
        batches: new rows are added, the ones undone since are replaced, the others are left alone. Only journal
        rows go there: old values, hashes and old metadata bytes, never a photo. tidy: gives freed room back to
        the drive. Returns the copy's path."""
        dest = copy_path(root)
        if dest.exists() and self.path.resolve() == dest.resolve():
            return dest         # this is the copy itself (an undo made from it)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            ctypes.windll.kernel32.SetFileAttributesW(str(dest.parent), 0x2)     # hidden, like .git
        copy = Journal(dest)
        try:
            tables = {t: [r[1] for r in self.db.execute(f"PRAGMA table_info({t})") if r[1] not in ("id", "batch")]
                      for t in ("entries", "moves")}
            state = "id, status, undone, " + "{}"
            for b in self.db.execute("SELECT id, started, mode, root, undone, uid, run FROM batches WHERE root=?",
                                     (str(root),)).fetchall():
                bid, started, mode, broot, undone, uid, run = b
                row = copy.db.execute("SELECT id FROM batches WHERE uid=?", (uid,)).fetchone()
                copy.db.execute("BEGIN")
                if row:
                    did = row[0]
                    copy.db.execute("UPDATE batches SET undone=?, run=? WHERE id=?", (undone, run, did))
                else:
                    did = copy.db.execute("INSERT INTO batches (started, mode, root, undone, uid, run) VALUES (?,?,?,?,?,?)",
                                          (started, mode, broot, undone, uid, run)).lastrowid
                for t, cols in tables.items():
                    # rows are only ever added, in the same order here and there
                    q = f"SELECT {state.format('length(patch)' if t == 'entries' else 'dst')} FROM {t} WHERE batch=? ORDER BY id"
                    mine, there = self.db.execute(q, (bid,)).fetchall(), copy.db.execute(q, (did,)).fetchall()
                    names = ",".join(cols)
                    for k, row in enumerate(mine):
                        if k < len(there) and there[k][1:] == row[1:]:
                            continue
                        e = self.db.execute(f"SELECT {names} FROM {t} WHERE id=?", (row[0],)).fetchone()
                        if k < len(there):
                            copy.db.execute(f"UPDATE {t} SET {','.join(c + '=?' for c in cols)} WHERE id=?", (*e, there[k][0]))
                        else:
                            copy.db.execute(f"INSERT INTO {t} (batch,{names}) VALUES (?{',?' * len(cols)})", (did, *e))
                copy.db.execute("COMMIT")
            if tidy:
                copy.db.execute("VACUUM")
        finally:
            copy.close()
        return dest

    def mark_undone(self, entry_id):
        self.db.execute("UPDATE entries SET undone=? WHERE id=?", (now(), entry_id))

    def mark_batch_undone(self, batch):
        self.db.execute("UPDATE batches SET undone=? WHERE id=?", (now(), batch))
