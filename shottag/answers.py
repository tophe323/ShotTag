"""What an AI answered about each photo, kept in the data folder (answers.sqlite) as soon as it arrives:
an answer paid for is not lost when the app closes before Write, and is not asked for twice. An
answer counts only for the very same file (size and time); once written, the file itself holds it."""
import json
import sqlite3
from . import tools
from .index import stamp


class Answers:
    def __init__(self, path=None):
        self.db = sqlite3.connect(path or tools.app_data() / "answers.sqlite", isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS answers (path TEXT PRIMARY KEY, stamp TEXT, value TEXT)")

    def close(self):
        self.db.close()

    def put(self, path, value):
        try:
            self.db.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?)", (str(path), stamp(path), json.dumps(value)))
        except OSError:                 # the photo went away meanwhile
            pass

    def get(self, path):
        row = self.db.execute("SELECT stamp, value FROM answers WHERE path=?", (str(path),)).fetchone()
        try:
            return json.loads(row[1]) if row and row[0] == stamp(path) else None
        except (OSError, ValueError):
            return None

    def written(self, paths, done=True):
        """These photos were just written: their size changed. What the file does not hold (the description, the
        text in the picture) stays here; a plain score now lives in the file. done=False: the score itself
        was not among what was written, and still waits."""
        for p in map(str, paths):
            row = self.db.execute("SELECT value FROM answers WHERE path=?", (p,)).fetchone()
            value = json.loads(row[0]) if row else {}
            if not done and value:
                self.put(p, value)
            elif value.get("look"):
                self.put(p, {**value, "written": True})
            else:
                self.drop([p])

    def undone(self, paths):
        """These photos were put back as they were: their score waits again."""
        for p in map(str, paths):
            row = self.db.execute("SELECT value FROM answers WHERE path=?", (p,)).fetchone()
            if row:
                self.put(p, {k: v for k, v in json.loads(row[0]).items() if k != "written"})

    def moved(self, places):
        """{old path: new path} of photos ShotTag moved."""
        for old, new in places.items():
            row = self.db.execute("SELECT value FROM answers WHERE path=?", (str(old),)).fetchone()
            if row:
                self.put(new, json.loads(row[0]))
                self.drop([old])

    def drop(self, paths):
        self.db.executemany("DELETE FROM answers WHERE path=?", [(str(p),) for p in paths])
