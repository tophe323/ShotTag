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
LATER_COLUMNS = {"patch": "BLOB", "keep_start": "INTEGER", "keep_end": "INTEGER"}
LATER_BATCH_COLUMNS = {"uid": "TEXT"}      # names a batch the same way in the journal and in its copies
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

    def close(self):
        self.db.close()

    def new_batch(self, mode, root=""):
        return self.db.execute("INSERT INTO batches (started, mode, root, uid) VALUES (?,?,?,?)",
                               (now(), mode, str(root), uuid.uuid4().hex)).lastrowid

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

    def entries(self, batch=None):
        q = "SELECT * FROM entries" + (" WHERE batch=?" if batch else "") + " ORDER BY id"
        cur = self.db.execute(q, (batch,) if batch else ())
        names = [c[0] for c in cur.description]
        out = []
        for row in cur.fetchall():
            d = dict(zip(names, row))
            d["changes"] = json.loads(d["changes"] or "[]")
            out.append(d)
        return out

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

    def export(self, root):
        """Copies this folder's batches into the journal copy beside the photos
        (root/.shottag/journal.sqlite), refreshing those already there. Only journal rows go there:
        old values, hashes and old metadata bytes, never a photo. Returns the copy's path."""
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
            for b in self.db.execute("SELECT id, started, mode, root, undone, uid FROM batches WHERE root=?",
                                     (str(root),)).fetchall():
                bid, started, mode, broot, undone, uid = b
                row = copy.db.execute("SELECT id FROM batches WHERE uid=?", (uid,)).fetchone()
                copy.db.execute("BEGIN")
                if row:
                    did = row[0]
                    copy.db.execute("UPDATE batches SET undone=? WHERE id=?", (undone, did))
                    for t in tables:
                        copy.db.execute(f"DELETE FROM {t} WHERE batch=?", (did,))
                else:
                    did = copy.db.execute("INSERT INTO batches (started, mode, root, undone, uid) VALUES (?,?,?,?,?)",
                                          (started, mode, broot, undone, uid)).lastrowid
                for t, cols in tables.items():
                    for e in self.db.execute(f"SELECT {','.join(cols)} FROM {t} WHERE batch=? ORDER BY id", (bid,)):
                        copy.db.execute(f"INSERT INTO {t} (batch,{','.join(cols)}) VALUES (?{',?' * len(cols)})",
                                        (did, *e))
                copy.db.execute("COMMIT")
        finally:
            copy.close()
        return dest

    def mark_undone(self, entry_id):
        self.db.execute("UPDATE entries SET undone=? WHERE id=?", (now(), entry_id))

    def mark_batch_undone(self, batch):
        self.db.execute("UPDATE batches SET undone=? WHERE id=?", (now(), batch))
