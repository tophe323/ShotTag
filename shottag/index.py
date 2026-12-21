"""The search index, in the data folder (index.sqlite): for each picture, what SigLIP sees (its
fingerprint and keywords), the text Windows reads in it, and its people, place, album and name.

Search ranks pictures whose words match first (text inside the picture, keywords, people,
place, album, file name), then pictures that look like the words you typed ("a cat on a sofa")."""
import json
import sqlite3
from pathlib import Path
import numpy as np
from . import ocr, tools
from .i18n import tr

SCHEMA = """
CREATE TABLE IF NOT EXISTS pictures (path TEXT PRIMARY KEY, stamp TEXT, vec BLOB, keywords TEXT, text TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(path UNINDEXED, body);
"""


def stamp(path):
    st = Path(path).stat()
    return f"{st.st_size}:{int(st.st_mtime)}"


class Index:
    def __init__(self, path=None):
        self.path = Path(path or tools.app_data() / "index.sqlite")
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.executescript(SCHEMA)
        self._vecs = None

    def close(self):
        self.db.close()

    def needs(self, path):
        row = self.db.execute("SELECT stamp FROM pictures WHERE path=?", (str(path),)).fetchone()
        try:
            return not row or row[0] != stamp(path)
        except OSError:
            return False

    def update(self, items, tagger, progress=None, cancelled=lambda: False, read_text=True, batch=32):
        """Fingerprints, keywords and text for every photo not indexed yet (or changed).
        Returns {path: [English keywords]} for the photos looked at."""
        todo = [i for i in items if i.kind == "photo" and self.needs(i.path)]
        found = {}
        for k in range(0, len(todo), batch):
            if cancelled():
                break
            chunk = todo[k:k + batch]
            vecs = tagger.image_vectors([i.path for i in chunk])
            ok = [(it, v) for it, v in zip(chunk, vecs) if v is not None]
            kws = tagger.keywords([v for _i, v in ok]) if ok else []
            self.db.execute("BEGIN")
            for (it, v), kw in zip(ok, kws):
                text = ocr.read_text(it.path) if read_text else ""
                self.db.execute("INSERT OR REPLACE INTO pictures VALUES (?,?,?,?,?)",
                                (str(it.path), stamp(it.path), v.astype(np.float16).tobytes(), json.dumps(kw), text))
                self.db.execute("DELETE FROM search WHERE path=?", (str(it.path),))
                self.db.execute("INSERT INTO search VALUES (?,?)", (str(it.path), self._words(it, kw, text)))
                found[str(it.path)] = kw
            self.db.execute("COMMIT")
            if progress:
                progress(min(k + batch, len(todo)), len(todo))
        self._vecs = None
        return found

    @staticmethod
    def _words(it, keywords, text):
        bits = [text, Path(it.path).stem, " ".join(it.people or []), it.event or "",
                " ".join(str(v) for v in (it.place or {}).values())]
        bits += keywords + [tr(k) for k in keywords]          # English and the interface language
        return ocr.normalise(" ".join(bits))

    def keywords(self, path):
        row = self.db.execute("SELECT keywords FROM pictures WHERE path=?", (str(path),)).fetchone()
        return json.loads(row[0]) if row else []

    def _all_vectors(self):
        if self._vecs is None:
            rows = self.db.execute("SELECT path, vec FROM pictures").fetchall()
            self._vecs = ([r[0] for r in rows],
                          np.stack([np.frombuffer(r[1], np.float16).astype(np.float32) for r in rows]) if rows else None)
        return self._vecs

    def search(self, query, tagger=None, limit=60):
        """Paths of the pictures that match, best first."""
        out = []
        q = ocr.normalise(query)
        if q:
            match = " AND ".join(f'"{w}"*' for w in q.split())
            try:
                out = [r[0] for r in self.db.execute(
                    "SELECT path FROM search WHERE search MATCH ? ORDER BY bm25(search) LIMIT ?", (match, limit))]
            except sqlite3.OperationalError:
                out = []
        if tagger is not None:
            paths, vecs = self._all_vectors()
            if vecs is not None:
                seen = set(out)
                for i, _p in tagger.search(query, list(vecs)):
                    if paths[i] not in seen:
                        out.append(paths[i])
                        seen.add(paths[i])
                    if len(out) >= limit:
                        break
        return out[:limit]
