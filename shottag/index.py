"""The search index, in the data folder (index.sqlite): for every photo and video ShotTag has read, its name,
folder, date, place, people, album and keywords, and what Cloud AI said of it.

What 0.6 left here (the tables pictures and search: what its picture model saw, the text Windows read) is still found.
The tables stay as they were, so that 0.6 still opens this file."""
import json
import os
import re
import sqlite3
import unicodedata
from pathlib import Path
from . import config, tools

SCHEMA = """
CREATE TABLE IF NOT EXISTS pictures (path TEXT PRIMARY KEY, stamp TEXT, vec BLOB, keywords TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS looks (path TEXT PRIMARY KEY, body TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(path UNINDEXED, body);
CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, path TEXT UNIQUE, date TEXT, about TEXT, body TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(body);
"""             # words: one row for each row of files, with the same number
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
KIND = re.compile(r"(?<=\w)(?:" + "|".join(re.escape(e) for e in sorted(config.PHOTO_EXT | config.VIDEO_EXT)) + r")\b", re.I)
MOST = 500      # photos shown for one search


def stamp(path):
    st = Path(path).stat()
    return f"{st.st_size}:{int(st.st_mtime)}"


def normalise(text):
    """Lower case, accents and punctuation away, separate words. A lone "I" at a word's start reads as "l": what 0.6
    kept of the text in pictures was folded that way."""
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"\bi(?=[a-z])", "l", t.translate({ord("|"): "l", ord("!"): "l"}).lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def date_words(date):
    """"2024:05:12 ..." as it may be typed: 2024-05-12, 2024-05, 2024, May 2024."""
    m = re.match(r"(\d{4}):(\d\d):(\d\d)", date or "")
    return f"{m[1]}{m[2]}{m[3]} {MONTHS[int(m[2]) - 1]}" if m and 1 <= int(m[2]) <= 12 else ""


def query_words(query):
    """The words of a search; a date typed 2024-05-12 or 2024-05 is one word, and IMG_510.jpg is found by its name."""
    query = KIND.sub("", query or "")
    text = re.sub(r"\b(\d{4})[-:./](\d\d)(?:[-:./](\d\d))?\b", lambda m: m[1] + m[2] + (m[3] or ""), query)
    return normalise(text).split()


class Index:
    def __init__(self, path=None):
        self.path = Path(path or tools.app_data() / "index.sqlite")
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def _words(self, it, keywords, text):
        seen = self.db.execute("SELECT body FROM looks WHERE path=?", (str(it.path),)).fetchone()
        return normalise(" ".join([text, seen[0] if seen else "", Path(it.path).stem, *(it.people or []), it.event or "",
                                   *(str(v) for v in (it.place or {}).values()), *keywords]))

    def look(self, item, value):
        """What Cloud AI said of a photo: its description, keywords and text are found too."""
        path = str(item.path)
        self.db.execute("INSERT OR REPLACE INTO looks VALUES (?,?)",
                        (path, " ".join([value["description"], value["text"], *value["words"]])))
        row = self.db.execute("SELECT keywords, text FROM pictures WHERE path=?", (path,)).fetchone()
        self.db.execute("DELETE FROM search WHERE path=?", (path,))
        self.db.execute("INSERT INTO search VALUES (?,?)",
                        (path, self._words(item, json.loads(row[0]) if row else [], row[1] if row else "")))
        self.read([item])

    # --- every photo read, for find()
    def read(self, items, places=None, root=None):
        """These files were read: they can be found by what they hold. places: {path: town} for photos with a
        position whose file does not name the town yet. root: these are all the files below it, the others are gone."""
        rows = []
        looks, seen = dict(self.db.execute("SELECT path, body FROM looks")), {}
        for path, kw, text in self.db.execute("SELECT path, keywords, text FROM pictures"):
            seen[path] = " ".join([*json.loads(kw or "[]"), text or ""])
        have = {p: (i, body, about) for i, p, body, about in self.db.execute("SELECT id, path, body, about FROM files")}
        for it in items:
            path = str(it.path)
            town = ", ".join(str(v) for k, v in (it.place or {}).items() if v and k in ("city", "country")) or (places or {}).get(path, "")
            about = json.dumps(dict(place=town, people=list(it.people or []), event=it.event or "", keywords=list(it.keywords or [])), ensure_ascii=False)
            body = normalise(" ".join([Path(path).stem, Path(path).parent.name, date_words(it.date), town, " ".join(str(v) for v in (it.place or {}).values() if v),
                                           " ".join(it.people or []), it.event or "", " ".join(it.keywords or []), it.about, looks.get(path, ""), seen.get(path, "")]))
            if path not in have or have[path][1:] != (body, about):
                rows.append((have.get(path, (None,))[0], path, it.date, about, body))
        if root:
            below, here = os.path.normcase(str(root)).rstrip("\\/") + os.sep, {str(i.path) for i in items}
            self.drop([p for p in have if p not in here and os.path.normcase(p).startswith(below)])
        self._put(rows)
        return len(rows)

    def _put(self, rows):
        if not rows:
            return
        self.db.execute("BEGIN")
        for i, path, date, about, body in rows:
            i = self.db.execute("INSERT OR REPLACE INTO files (id, path, date, about, body) VALUES (?,?,?,?,?)", (i, path, date, about, body)).lastrowid
            self.db.execute("DELETE FROM words WHERE rowid=?", (i,))
            self.db.execute("INSERT INTO words (rowid, body) VALUES (?,?)", (i, body))
        self.db.execute("COMMIT")

    def moved(self, places):
        """{old path: new path} of files ShotTag moved: they are found where they are now, by their new folder too."""
        places = {str(a): str(b) for a, b in places.items() if str(a) != str(b)}
        if not places:
            return
        rows, change = [], [(old, new) for old, new in places.items()]
        self.db.execute("CREATE TEMP TABLE IF NOT EXISTS going (old TEXT PRIMARY KEY, new TEXT)")
        self.db.execute("BEGIN")
        self.db.execute("DELETE FROM going")
        self.db.executemany("INSERT INTO going VALUES (?,?)", change)
        for t in ("pictures", "looks", "files"):    # another photo was there before: it is not any more
            self.db.execute(f"DELETE FROM {t} WHERE path IN (SELECT new FROM going) AND path NOT IN (SELECT old FROM going)")
            self.db.execute(f"UPDATE {t} SET path='moving:' || path WHERE path IN (SELECT old FROM going)")
            self.db.execute(f"UPDATE {t} SET path=(SELECT new FROM going WHERE 'moving:' || old = {t}.path) WHERE path LIKE 'moving:%'")
        self.db.execute("DELETE FROM search WHERE path IN (SELECT new FROM going) AND path NOT IN (SELECT old FROM going)")
        self.db.execute("UPDATE search SET path=(SELECT new FROM going WHERE old=search.path) WHERE path IN (SELECT old FROM going)")
        self.db.execute("COMMIT")
        for old, new in change:
            row = self.db.execute("SELECT id, date, about, body FROM files WHERE path=?", (new,)).fetchone()
            if row:
                a, b = (normalise(f"{Path(p).stem} {Path(p).parent.name}") for p in (old, new))
                rows.append((row[0], new, row[1], row[2], b + row[3][len(a):] if row[3].startswith(a) else f"{b} {row[3]}"))
        self._put(rows)
        self.db.execute("DELETE FROM words WHERE rowid NOT IN (SELECT id FROM files)")

    def drop(self, paths):
        """These files are in the Recycle Bin."""
        for p in map(str, paths):
            for i, in self.db.execute("SELECT id FROM files WHERE path=?", (p,)).fetchall():
                self.db.execute("DELETE FROM words WHERE rowid=?", (i,))
                self.db.execute("DELETE FROM files WHERE id=?", (i,))

    def find(self, query, people=None, inside=None, most=MOST):
        """([what is known of each file that matches every word], how many match), the newest first. people: {path: names}
        you gave to faces. inside: only below this folder."""
        words = query_words(query)
        if not words:
            return [], 0
        left, mine, day = None, {}, {}
        for i, p, date in self.db.execute("SELECT id, path, date FROM files"):
            mine[i], day[i] = p, date or ""
        here = {p: i for i, p in mine.items()}
        said = {p: normalise(" ".join(n)).split() for p, n in (people or {}).items()}
        for w in words:
            got = {r[0] for r in self.db.execute("SELECT rowid FROM words WHERE words MATCH ?", (f'"{w}"*',))}
            got |= {here[p] for p, names in said.items() if p in here and any(n.startswith(w) for n in names)}
            left = got if left is None else left & got
        root = os.path.normcase(str(inside)).rstrip("\\/") + os.sep if inside else ""
        ids = [i for i in left if i in mine and os.path.normcase(mine[i]).startswith(root)]
        ids.sort(key=lambda i: mine[i].lower())
        ids.sort(key=lambda i: day[i], reverse=True)
        rows, n = [], len(ids)
        for i in ids[:most]:
            about, = self.db.execute("SELECT about FROM files WHERE id=?", (i,)).fetchone()
            rows.append(dict(path=mine[i], date=day[i] or None, **json.loads(about)))
        # photos only an older version read, until their folder is opened again
        for path, in self.db.execute("SELECT path FROM search WHERE search MATCH ?", (" AND ".join(f'"{w}"*' for w in words),)):
            if path not in here and os.path.normcase(path).startswith(root):
                rows.append(dict(path=path, date=None, place="", people=[], event="", keywords=[]))
                n += 1
        return rows[:most], n
