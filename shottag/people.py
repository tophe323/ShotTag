"""People: every face of the library, stored with its fingerprint in faces.sqlite (on this
computer only). You name one face or one group of faces; every other face close enough to a
named one becomes a proposal "this is Ana", grouped by person for review."""
import os, sqlite3
import numpy as np
from pathlib import Path
from . import faces as F, proposals as P, tools

SAME_FACE = 0.6         # the same face of the same photo, read again after the file changed

SCHEMA = """
CREATE TABLE IF NOT EXISTS faces (
  id INTEGER PRIMARY KEY, path TEXT, stamp TEXT, x REAL, y REAL, w REAL, h REAL, score REAL,
  emb BLOB, name TEXT, img_w INTEGER, img_h INTEGER);
CREATE INDEX IF NOT EXISTS faces_path ON faces(path);
CREATE TABLE IF NOT EXISTS done (path TEXT PRIMARY KEY, stamp TEXT, n INTEGER);
CREATE TABLE IF NOT EXISTS not_person (face INTEGER, name TEXT, PRIMARY KEY (face, name));
CREATE TABLE IF NOT EXISTS ignored (face INTEGER PRIMARY KEY);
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

    def moved(self, places):
        """{old path: new path} of photos ShotTag moved: their faces and your answers go with them. Another photo that
        was at a new path before is not there any more, and neither are its faces."""
        places = {str(a): str(b) for a, b in places.items() if str(a) != str(b)}
        self.db.execute("BEGIN")
        gone = [(p,) for p in places.values() if p not in places]
        for table in ("not_person", "ignored"):
            self.db.executemany(f"DELETE FROM {table} WHERE face IN (SELECT id FROM faces WHERE path=?)", gone)
        for table in ("faces", "done"):
            self.db.executemany(f"DELETE FROM {table} WHERE path=?", gone)
            # by way of a name no file has: two photos may change places
            self.db.executemany(f"UPDATE {table} SET path=? WHERE path=?", [("moving:" + new, old) for old, new in places.items()])
            self.db.executemany(f"UPDATE {table} SET path=? WHERE path=?", [(new, "moving:" + new) for new in places.values()])
        self.db.execute("COMMIT")

    def up_to_date(self, paths):
        """The ones of these photos whose faces are known and which did not change since."""
        out = []
        for p in map(str, paths):
            try:
                if not self.needs(p):
                    out.append(p)
            except OSError:
                pass
        return out

    def same_picture(self, paths):
        """ShotTag just wrote to these photos, or put them back: the picture is the same, so are its faces."""
        rows = []
        for p in map(str, paths):
            try:
                rows.append((stamp(p), p))
            except OSError:                     # gone meanwhile
                pass
        self.db.execute("BEGIN")
        for table in ("faces", "done"):
            self.db.executemany(f"UPDATE {table} SET stamp=? WHERE path=?", rows)
        self.db.execute("COMMIT")

    def people_on(self):
        """{path: [names]}: who you said is on each photo."""
        out = {}
        for path, name in self.db.execute("SELECT DISTINCT path, name FROM faces WHERE name IS NOT NULL"):
            out.setdefault(path, []).append(name)
        return out

    def read_count(self, paths):
        """How many of these photos were searched for faces."""
        done = {r[0] for r in self.db.execute("SELECT path FROM done")}
        return sum(str(p) in done for p in paths)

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
                if self.db.execute("SELECT 1 FROM faces WHERE path=?", (str(it.path),)).fetchone():
                    continue                # not readable just now: its faces and your answers stay
                dets, embs = [], []
            st = stamp(it.path)
            before = self._answers_of(str(it.path))
            self.db.execute("BEGIN")
            for table in ("not_person", "ignored"):         # numbers are used again: no answer may stay behind
                self.db.execute(f"DELETE FROM {table} WHERE face IN (SELECT id FROM faces WHERE path=?)", (str(it.path),))
            self.db.execute("DELETE FROM faces WHERE path=?", (str(it.path),))
            for (box, score, _k), e in zip(dets, embs):
                r = F.region_of(box, img.size)
                known = self._same_face(before, e)
                name = _existing_name(it, r)
                name = known["name"] if known and (not name or name in known["no"]) else name
                new = self.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) "
                                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (str(it.path), st, r["x"], r["y"], r["w"], r["h"], score,
                                 np.asarray(e, np.float32).tobytes(), name, img.size[0], img.size[1])).lastrowid
                if known:
                    self.db.executemany("INSERT INTO not_person VALUES (?,?)", [(new, n) for n in known["no"]])
                    if known["ignored"] and not name:
                        self.db.execute("INSERT INTO ignored VALUES (?)", (new,))
                added += 1
            self.db.execute("INSERT OR REPLACE INTO done VALUES (?,?,?)", (str(it.path), st, len(dets)))
            self.db.execute("COMMIT")
            if progress:
                progress(n + 1, len(todo))
        return added

    def _answers_of(self, path):
        """What you said about each face of a photo: its name, who it is not, whether it is ignored."""
        no, ignored = self.rejected(), self.ignored()
        return [dict(emb=np.frombuffer(e, np.float32), name=n, no=no.get(i, set()), ignored=i in ignored)
                for i, e, n in self.db.execute("SELECT id, emb, name FROM faces WHERE path=?", (path,))]

    @staticmethod
    def _same_face(before, emb):
        """Takes the answers of this very face out of before, or None for a new face."""
        best = max(before, key=lambda b: float(b["emb"] @ emb), default=None)
        if best is None or float(best["emb"] @ emb) < SAME_FACE:
            return None
        before[:] = [b for b in before if b is not best]
        return best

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
            self.db.executemany("DELETE FROM ignored WHERE face=?", [(i,) for i in face_ids])

    def ignored(self):
        """The faces you ignored yourself."""
        return {r[0] for r in self.db.execute("SELECT face FROM ignored")}

    def ignore(self, face_ids):
        """Someone you do not want to name: out of the list, with the faces like it, and nobody's proposal."""
        self.db.executemany("UPDATE faces SET name=NULL WHERE id=?", [(i,) for i in face_ids])
        self.db.executemany("INSERT OR IGNORE INTO ignored VALUES (?)", [(i,) for i in face_ids])

    def stop_ignoring(self, face_ids):
        """Back in the list, with the ignored faces like these."""
        meta, embs = self.all()
        of = {m["id"]: e for m, e in zip(meta, embs)}
        back = [of[i] for i in face_ids if i in of]
        gone = [i for i in self.ignored() if i in face_ids or i not in of or
                back and float((np.stack(back) @ of[i]).max()) >= F.MATCH]
        self.db.executemany("DELETE FROM ignored WHERE face=?", [(i,) for i in gone])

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
        others = [i for i, m in enumerate(meta) if m["name"] and m["name"] != name]
        no, ignored = self.rejected(), self.ignored()
        like = (embs @ embs[named].T).max(1)
        rival = (embs @ embs[others].T).max(1) if others else np.full(len(meta), -1.0)
        for i, m in enumerate(meta):
            if m["name"] == name:
                out.append(dict(m, named=True, score=1.0))
            elif not m["name"] and m["id"] not in ignored and name not in no.get(m["id"], ()):
                s = float(like[i])
                if s >= F.MATCH and s >= rival[i]:
                    out.append(dict(m, named=False, score=s))
        out.sort(key=lambda f: (not f["named"], -f["score"]))
        return out

    def counts(self):
        """{name: (photos with a face named so, more photos with a face that looks like them)}: what faces_of lists."""
        meta, embs = self.all()
        sure, like = {}, {}
        for m in meta:
            if m["name"]:
                sure.setdefault(m["name"], set()).add(m["path"])
        named = [i for i, m in enumerate(meta) if m["name"]]
        rest = [i for i, m in enumerate(meta) if not m["name"]]
        if named and rest:
            no, ignored = self.rejected(), self.ignored()
            sims = embs[rest] @ embs[named].T
            who = np.array([meta[i]["name"] for i in named])
            for i, row, best in zip(rest, sims, sims.max(1)):
                if best < F.MATCH or meta[i]["id"] in ignored:
                    continue
                for name in set(who[row >= best]):
                    if name not in no.get(meta[i]["id"], ()):
                        like.setdefault(name, set()).add(meta[i]["path"])
        return {n: (len(s), len(like.get(n, set()) - s)) for n, s in sorted(sure.items())}

    def rename(self, old, new):
        """Every face of old is new's, who may be known already. A photo that still says old, read again, keeps new."""
        ids = [r[0] for r in self.db.execute("SELECT id FROM faces WHERE name=?", (old,))]
        self.db.execute("BEGIN")
        self.db.execute("INSERT OR IGNORE INTO not_person SELECT face, ? FROM not_person WHERE name=?", (new, old))
        self.db.execute("DELETE FROM not_person WHERE name=?", (old,))
        self.db.executemany("UPDATE faces SET name=? WHERE id=?", [(new, i) for i in ids])
        self.db.executemany("DELETE FROM not_person WHERE face=? AND name=?", [(i, new) for i in ids])
        self.db.executemany("INSERT OR IGNORE INTO not_person VALUES (?,?)", [(i, old) for i in ids])
        self.db.execute("COMMIT")

    def answers(self):
        """Every answer you gave about faces, to take the last one back."""
        rows = lambda q: self.db.execute(q).fetchall()
        return (rows("SELECT id, name FROM faces WHERE name IS NOT NULL ORDER BY id"),
                rows("SELECT face, name FROM not_person ORDER BY face, name"), rows("SELECT face FROM ignored ORDER BY face"))

    def put_back(self, answers):
        names, no, ignored = answers
        self.db.execute("BEGIN")
        self.db.execute("UPDATE faces SET name=NULL WHERE name IS NOT NULL")
        self.db.executemany("UPDATE faces SET name=? WHERE id=?", [(n, i) for i, n in names])
        self.db.execute("DELETE FROM not_person")
        self.db.executemany("INSERT INTO not_person VALUES (?,?)", no)
        self.db.execute("DELETE FROM ignored")
        self.db.executemany("INSERT INTO ignored VALUES (?)", ignored)
        self.db.execute("COMMIT")

    def names(self):
        return [r[0] for r in self.db.execute("SELECT DISTINCT name FROM faces WHERE name IS NOT NULL ORDER BY name")]

    def unknown_groups(self, limit=None, ignored=False, paths=None):
        """Unnamed faces grouped by likeness, biggest group first: [[face meta, ...], ...]. Left out:
        faces already proposed as someone (faces_of has them), faces you ignored, and the ones more
        like them than like anyone named. ignored=True gives only the ignored ones. paths: only the faces
        of these photos."""
        meta, embs = self.all()
        idx = [i for i, m in enumerate(meta) if not m["name"]]
        mine = self.ignored()
        rows = [i for i in idx if meta[i]["id"] in mine]
        out, proposed = set(rows), set()
        named = [i for i, m in enumerate(meta) if m["name"]]
        other = np.full(len(idx), -1.0)
        if named and idx:
            sims, no = embs[idx] @ embs[named].T, self.rejected()
            other = sims.max(1)
            proposed = {i for i, s, j in zip(idx, other, sims.argmax(1))
                        if s >= F.MATCH and meta[named[j]]["name"] not in no.get(meta[i]["id"], ())}
        if rows:
            like = (embs[idx] @ embs[rows].T).max(1)
            out |= {i for i, a, b in zip(idx, like, other) if a >= F.MATCH and a > b}
        idx = [i for i in idx if (i in out if ignored else i not in out and i not in proposed) and
               (paths is None or meta[i]["path"] in paths)]
        idx.sort(key=lambda i: -meta[i]["score"])
        cents, groups = np.empty((len(idx), embs.shape[1] if len(idx) else 0), "float32"), []
        for i in idx:
            e = embs[i]
            if groups:
                sims = cents[:len(groups)] @ e
                j = int(sims.argmax())
                if sims[j] >= F.MATCH:
                    groups[j].append(i)
                    c = embs[groups[j]].mean(0)
                    cents[j] = c / np.linalg.norm(c)
                    continue
            cents[len(groups)] = e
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
    """Region proposals for every face you named whose photo does not say so yet, and for every
    unnamed face that matches a named one."""
    meta, embs = index.all()
    if not meta:
        return []
    named = [i for i, m in enumerate(meta) if m["name"]]
    if not named:
        return []
    ref = embs[named]
    ref_names = [meta[i]["name"] for i in named]
    by_path = {str(i.path): i for i in items}
    no, ignored = index.rejected(), index.ignored()
    out = []
    for i, m in enumerate(meta):
        name, score = m["name"], 1.0
        it = by_path.get(m["path"])
        if not it or m["id"] in ignored:        # a photo of another folder: its names were not read, so nothing may be written there
            continue
        if not name:
            best = {}
            for s, n in zip(ref @ embs[i], ref_names):
                if n not in no.get(m["id"], ()):        # you said this face is not them
                    best[n] = max(best.get(n, -1), float(s))
            if not best:
                continue
            name, score = max(best.items(), key=lambda kv: kv[1])
            if score < F.MATCH:
                continue
        was = _existing_name(it, m) if m["name"] else None      # the photo says someone else for this very face
        was = was if was != name else None
        if not was and (name in it.people or any(r.get("name") == name for r in it.regions)):
            continue
        region = F.to_stored(dict(name=name, x=m["x"], y=m["y"], w=m["w"], h=m["h"]), it.orientation)
        out.append(P.Proposal(m["path"], P.REGIONS, region, None, "face_other" if was else "face_named" if m["name"] else "face",
                              dict(name=name, score=int(round(score * 100)), **({"was": was} if was else {})),
                              group=str(Path(m["path"]).parent), person=name, face=m["id"]))
    # one proposal per person per photo: the best face
    keep = {}
    for p in out:
        k = (p.path, p.person)
        if k not in keep or p.why_args["score"] > keep[k].why_args["score"]:
            keep[k] = p
    return list(keep.values())


def crop(path, m, size=96, side=800):
    """A square thumbnail of one face, for naming. side: how big the photo is read."""
    img = F.load_image(path, side)
    w, h = img.size
    cx, cy, fw, fh = m["x"] * w, m["y"] * h, m["w"] * w, m["h"] * h
    s = max(fw, fh) * 1.3 / 2
    box = (int(cx - s), int(cy - s), int(cx + s), int(cy + s))
    return img.crop(box).resize((size, size))
