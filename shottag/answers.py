"""What an AI answered about each photo, kept in the data folder (answers.sqlite) as soon as it arrives:
an answer paid for is not lost when the app closes before Write, and is not asked for twice. An
answer counts only for the very same file (size and time); once written, the file itself holds it."""
import json
import sqlite3
from pathlib import Path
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

    def drop(self, paths):
        self.db.executemany("DELETE FROM answers WHERE path=?", [(str(p),) for p in paths])
