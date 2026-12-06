"""The journal: every change ShotTag writes, with the old value, the file's hash before and
after, and what is needed to put it back: the sidecar's old bytes, or for a file written in
place only the bytes that changed (its old metadata), never a copy of the whole file.
SQLite; each entry is on disk before the next file is touched."""
import datetime as dt, json, sqlite3
from pathlib import Path
from . import tools

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, started TEXT, mode TEXT, root TEXT, undone TEXT);
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY, batch INTEGER, path TEXT, target TEXT, mode TEXT, existed INTEGER,
  before_hash TEXT, after_hash TEXT, media_hash TEXT, before_blob BLOB, backup TEXT,
  changes TEXT, status TEXT, message TEXT, time TEXT, undone TEXT);
"""
# Columns added since the first version, added to older journals when they are opened
LATER_COLUMNS = {"patch": "BLOB", "keep_start": "INTEGER", "keep_end": "INTEGER"}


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

    def close(self):
        self.db.close()

    def new_batch(self, mode, root=""):
        return self.db.execute("INSERT INTO batches (started, mode, root) VALUES (?,?,?)", (now(), mode, str(root))).lastrowid

    def add(self, batch, **e):
        e.setdefault("time", now())
        e["changes"] = json.dumps(e.get("changes", []), ensure_ascii=False)
        cols = ",".join(e)
        return self.db.execute(f"INSERT INTO entries (batch,{cols}) VALUES (?{',?' * len(e)})",
                               (batch, *e.values())).lastrowid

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
                              "(SELECT COUNT(*) FROM entries e WHERE e.batch=b.id AND e.status='written') "
                              "FROM batches b ORDER BY b.id DESC")
        return [dict(id=r[0], started=r[1], mode=r[2], root=r[3], undone=r[4], written=r[5]) for r in cur.fetchall()]

    def mark_undone(self, entry_id):
        self.db.execute("UPDATE entries SET undone=? WHERE id=?", (now(), entry_id))

    def mark_batch_undone(self, batch):
        self.db.execute("UPDATE batches SET undone=? WHERE id=?", (now(), batch))
