"""People: every face of the library, stored with its fingerprint in faces.sqlite (on this
computer only). You name one face or one group of faces; every other face close enough to a
named one becomes a proposal "this is Ana", grouped by person for review."""
import os, sqlite3
import numpy as np
from pathlib import Path
from . import faces as F, proposals as P, tools

SCHEMA = """
CREATE TABLE IF NOT EXISTS faces (
  id INTEGER PRIMARY KEY, path TEXT, stamp TEXT, x REAL, y REAL, w REAL, h REAL, score REAL,
  emb BLOB, name TEXT, img_w INTEGER, img_h INTEGER);
CREATE INDEX IF NOT EXISTS faces_path ON faces(path);
CREATE TABLE IF NOT EXISTS done (path TEXT PRIMARY KEY, stamp TEXT, n INTEGER);
CREATE TABLE IF NOT EXISTS not_person (face INTEGER, name TEXT, PRIMARY KEY (face, name));
"""


def stamp(path):
    st = os.stat(path)
    return f"{st.st_size}:{int(st.st_mtime)}"


class FaceIndex:
    def __init__(self, path=None):
        self.path = Path(path or tools.app_data() / "faces.sqlite")
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def needs(self, path):
        row = self.db.execute("SELECT stamp FROM done WHERE path=?", (str(path),)).fetchone()
        return not row or row[0] != stamp(path)

    def index(self, items, model, progress=None, cancelled=lambda: False):
        """Finds and fingerprints the faces of every photo not done yet. Returns faces added."""
        todo = [i for i in items if i.kind == "photo" and self.needs(i.path)]
        added = 0
        for n, it in enumerate(todo):
            if cancelled():
                break
            try:
                img = F.load_image(it.path)
                dets, embs = model.faces_in(img)
            except Exception:
                dets, embs = [], []
            st = stamp(it.path)
            self.db.execute("BEGIN")
            self.db.execute("DELETE FROM faces WHERE path=?", (str(it.path),))
            for (box, score, _k), e in zip(dets, embs):
                r = F.region_of(box, img.size)
                name = _existing_name(it, r)
                self.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) "
                                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (str(it.path), st, r["x"], r["y"], r["w"], r["h"], score,
                                 np.asarray(e, np.float32).tobytes(), name, img.size[0], img.size[1]))
                added += 1
            self.db.execute("INSERT OR REPLACE INTO done VALUES (?,?,?)", (str(it.path), st, len(dets)))
            self.db.execute("COMMIT")
            if progress:
                progress(n + 1, len(todo))
        return added

    def all(self):
        rows = self.db.execute("SELECT id, path, x, y, w, h, score, emb, name FROM faces ORDER BY id").fetchall()
        if not rows:
            return [], np.zeros((0, 512), np.float32)
        meta = [dict(id=r[0], path=r[1], x=r[2], y=r[3], w=r[4], h=r[5], score=r[6], name=r[8]) for r in rows]
        return meta, np.stack([np.frombuffer(r[7], np.float32) for r in rows])

    def name(self, face_ids, name):
        self.db.executemany("UPDATE faces SET name=? WHERE id=?", [(name or None, i) for i in face_ids])
        if name:      # naming a face yourself overrides an earlier "not this person"
            self.db.executemany("DELETE FROM not_person WHERE face=? AND name=?", [(i, name) for i in face_ids])

    def not_this_person(self, face_ids, name):
        """These faces are not this person: a face named so loses the name, and none of them is
        proposed as this person again. Kept in faces.sqlite, in the data folder."""
        self.db.execute("BEGIN")
        self.db.executemany("INSERT OR IGNORE INTO not_person VALUES (?,?)", [(i, name) for i in face_ids])
        self.db.executemany("UPDATE faces SET name=NULL WHERE id=? AND name=?", [(i, name) for i in face_ids])
        self.db.execute("COMMIT")

    def rejected(self):
        """{face id: {names it is not}}"""
        out = {}
        for f, n in self.db.execute("SELECT face, name FROM not_person"):
            out.setdefault(f, set()).add(n)
        return out

    def faces_of(self, name):
        """Every face of a person: the ones named so, and the ones that would be proposed as them,
        best match first. [face meta + named (bool) + score]."""
        meta, embs = self.all()
        out = []
        named = [i for i, m in enumerate(meta) if m["name"] == name]
        if not named:
            return out
        ref = embs[named]
        others = [i for i, m in enumerate(meta) if m["name"] and m["name"] != name]
        no = self.rejected()
        for i, m in enumerate(meta):
            if m["name"] == name:
                out.append(dict(m, named=True, score=1.0))
            elif not m["name"] and name not in no.get(m["id"], ()):
                s = float((ref @ embs[i]).max())
                if s >= F.MATCH and (not others or s >= float((embs[others] @ embs[i]).max())):
                    out.append(dict(m, named=False, score=s))
        out.sort(key=lambda f: (not f["named"], -f["score"]))
        return out

    def names(self):
        return [r[0] for r in self.db.execute("SELECT DISTINCT name FROM faces WHERE name IS NOT NULL ORDER BY name")]

    def unknown_groups(self, limit=None):
        """Unnamed faces grouped by likeness, biggest group first: [[face meta, ...], ...]."""
        meta, embs = self.all()
        idx = [i for i, m in enumerate(meta) if not m["name"]]
        idx.sort(key=lambda i: -meta[i]["score"])
        cents, groups = [], []
        for i in idx:
            e = embs[i]
            if cents:
                sims = np.stack(cents) @ e
                j = int(sims.argmax())
                if sims[j] >= F.MATCH:
                    groups[j].append(i)
                    c = embs[groups[j]].mean(0)
                    cents[j] = c / np.linalg.norm(c)
                    continue
            cents.append(e.copy())
            groups.append([i])
        groups.sort(key=len, reverse=True)
        out = [[meta[i] for i in g] for g in groups]
        return out[:limit] if limit else out


def _existing_name(item, r):
    """A face already named in the file (MWG region from Picasa, digiKam, Lightroom...) keeps its name."""
    for reg in item.regions or []:
        reg = F.to_upright(reg, item.orientation)
        if reg.get("name") and abs(reg["x"] - r["x"]) < r["w"] / 2 and abs(reg["y"] - r["y"]) < r["h"] / 2:
            return reg["name"]
    return None


def propose(index, items):
    """Region proposals for every unnamed face that matches a named one."""
    meta, embs = index.all()
    if not meta:
        return []
    named = [i for i, m in enumerate(meta) if m["name"]]
    if not named:
        return []
    ref = embs[named]
    ref_names = [meta[i]["name"] for i in named]
    by_path = {str(i.path): i for i in items}
    no = index.rejected() if hasattr(index, "rejected") else {}
    out = []
    for i, m in enumerate(meta):
        if m["name"]:
            continue
        sims = ref @ embs[i]
        best = {}
        for s, n in zip(sims, ref_names):
            if n not in no.get(m["id"], ()):        # you said this face is not them
                best[n] = max(best.get(n, -1), float(s))
        if not best:
            continue
        name, score = max(best.items(), key=lambda kv: kv[1])
        if score < F.MATCH:
            continue
        it = by_path.get(m["path"])
        if it and (name in it.people or any(r.get("name") == name for r in it.regions)):
            continue
        region = F.to_stored(dict(name=name, x=m["x"], y=m["y"], w=m["w"], h=m["h"]), it.orientation if it else 1)
        out.append(P.Proposal(m["path"], P.REGIONS, region, None, "face",
                              dict(name=name, score=int(round(score * 100))), group=str(Path(m["path"]).parent),
                              person=name))
    # one proposal per person per photo: the best face
    keep = {}
    for p in out:
        k = (p.path, p.person)
        if k not in keep or p.why_args["score"] > keep[k].why_args["score"]:
            keep[k] = p
    return list(keep.values())


def crop(path, m, size=96):
    """A square thumbnail of one face, for naming."""
    img = F.load_image(path, 800)
    w, h = img.size
    cx, cy, fw, fh = m["x"] * w, m["y"] * h, m["w"] * w, m["h"] * h
    s = max(fw, fh) * 1.3 / 2
    box = (int(cx - s), int(cy - s), int(cx + s), int(cy + s))
    return img.crop(box).resize((size, size))
