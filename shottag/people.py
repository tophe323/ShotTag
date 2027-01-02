"""People: every face of the library, stored with its fingerprint in faces.sqlite (on this
computer only). You name one face or one group of faces; every other face likely enough to be a
named person becomes a proposal "this is Ana", grouped by person for review.

How likely: a face is compared with what is typical of a person, never with one face alone, so that one wrong
name does not bring more wrong ones. The faces you named and refused say how often such a likeness was right:
that share is the percentage shown, and only faces at or above the limit chosen in Settings are proposed."""
import os, sqlite3
import numpy as np
from pathlib import Path
from . import faces as F, proposals as P, tools

SAME_FACE = 0.6         # the same face of the same photo, read again after the file changed
LIMIT = 0.8             # proposed from this chance on; Settings changes it
ODD = 0.25              # a named face less like the typical face of its person than this is not used to find others
NEARER = 0.05           # a face this much nearer to one you refused than to any named one is refused too
CLOSEST = 5             # a face is compared with the five nearest faces of a person, and with the middle of them all
CURVE = (35.0, -13.5)   # chance = 1 / (1 + exp(-(a * likeness + b))), before you named anyone

SCHEMA = """
CREATE TABLE IF NOT EXISTS faces (
  id INTEGER PRIMARY KEY, path TEXT, stamp TEXT, x REAL, y REAL, w REAL, h REAL, score REAL,
  emb BLOB, name TEXT, img_w INTEGER, img_h INTEGER);
CREATE INDEX IF NOT EXISTS faces_path ON faces(path);
CREATE TABLE IF NOT EXISTS done (path TEXT PRIMARY KEY, stamp TEXT, n INTEGER);
CREATE TABLE IF NOT EXISTS not_person (face INTEGER, name TEXT, PRIMARY KEY (face, name));
CREATE TABLE IF NOT EXISTS ignored (face INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS checked (face INTEGER PRIMARY KEY);
"""


def unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-9)


def typical(embs):
    """(middle, which of these faces are like it): the wrong names among a person's faces stay out. It starts from the
    face with the most faces like it, and goes on from there. Never more than half of them are left out."""
    some = embs[::max(1, len(embs) // 1500)]
    alike = some @ some.T >= F.MATCH
    middle, keep = unit(some[alike[alike.sum(1).argmax()]].mean(0)), np.ones(len(embs), bool)
    for _ in range(6):
        like = embs @ middle >= ODD
        if like.sum() * 2 < len(embs):
            return unit(embs.mean(0)), np.ones(len(embs), bool)
        if (like == keep).all():
            break
        keep, middle = like, unit(embs[like].mean(0))
    return middle, keep


def likeness(faces, middle, refs):
    """How much each face looks like a person: half the nearest named faces, half the middle of them all."""
    sims = faces @ refs.T
    if sims.shape[1] > CLOSEST:
        sims = np.partition(sims, -CLOSEST, axis=1)[:, -CLOSEST:]
    return (sims.mean(1) + faces @ middle) / 2


def chance(s, curve):
    return 1 / (1 + np.exp(-np.clip(curve[0] * np.asarray(s, float) + curve[1], -50, 50)))


def fit(right, wrong):
    """The curve from likeness to chance that fits the answers. A little of CURVE stays in, so that few answers, or
    answers without a single mistake, do not give a silly one."""
    at = np.arange(.05, .96, .05)
    x = np.concatenate([right, wrong, at, at])
    y = np.concatenate([np.ones(len(right)), np.zeros(len(wrong) + len(at)), np.ones(len(at))])
    known = chance(at, CURVE)
    weight = np.concatenate([np.ones(len(right) + len(wrong)), 4 * (1 - known), 4 * known])
    a, b = CURVE
    for _ in range(50):
        p = chance(x, (a, b))
        g, h = weight * (y - p), weight * p * (1 - p) + 1e-9
        haa, hab, hbb = (h * x * x).sum(), (h * x).sum(), h.sum()
        det = haa * hbb - hab * hab
        da, db = (hbb * (g * x).sum() - hab * g.sum()) / det, (haa * g.sum() - hab * (g * x).sum()) / det
        step = min(1.0, 10 / max(abs(da), 1e-9))
        a, b = a + step * da, b + step * db
        if abs(da) < 1e-6:
            break
    return (float(a), float(b)) if a > 1 and np.isfinite(a + b) else CURVE


def stamp(path):
    st = os.stat(path)
    return f"{st.st_size}:{int(st.st_mtime)}"


class FaceIndex:
    def __init__(self, path=None):
        self.path = Path(path or tools.app_data() / "faces.sqlite")
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.executescript(SCHEMA)
        self.limit, self._matches = LIMIT, None
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:    # before 0.8 no HEIC photo could be read: look again
            self.db.execute("DELETE FROM done WHERE n=0 AND (path LIKE '%.heic' OR path LIKE '%.heif')")
            self.db.execute("PRAGMA user_version=1")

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
        for table in ("not_person", "ignored", "checked"):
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
            for table in ("not_person", "ignored", "checked"):      # numbers are used again: no answer may stay behind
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
                    if known["checked"] and name == known["name"]:
                        self.db.execute("INSERT INTO checked VALUES (?)", (new,))
                added += 1
            self.db.execute("INSERT OR REPLACE INTO done VALUES (?,?,?)", (str(it.path), st, len(dets)))
            self.db.execute("COMMIT")
            if progress:
                progress(n + 1, len(todo))
        return added

    def _answers_of(self, path):
        """What you said about each face of a photo: its name, who it is not, whether it is ignored."""
        no, ignored, checked = self.rejected(), self.ignored(), self.checked()
        return [dict(emb=np.frombuffer(e, np.float32), name=n, no=no.get(i, set()), ignored=i in ignored, checked=i in checked)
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

    # --- who each face looks like
    def match(self):
        """{face id: (name, chance, likeness)} of every face without a name that you did not ignore: who it looks like
        most, people you said it is not left out. Worked out again only after something changed."""
        return self._worked_out()[0]

    def _worked_out(self):
        now = self.db.total_changes, self.db.execute("PRAGMA data_version").fetchone()[0]
        if not self._matches or self._matches[0] != now:
            self._matches = (now, self._work_out())
        return self._matches[1]

    def _work_out(self):
        meta, embs = self.all()
        groups = {}
        for i, m in enumerate(meta):
            if m["name"]:
                groups.setdefault(m["name"], []).append(i)
        if not groups:
            return {}, {}, CURVE
        at, odd, people = {m["id"]: i for i, m in enumerate(meta)}, {}, {}
        for name, rows in groups.items():
            rows = np.array(rows)
            middle, keep = typical(embs[rows])
            people[name] = middle, embs[rows[keep]]
            odd.update({meta[i]["id"]: float(embs[i] @ middle) for i in rows[~keep]})
        refused = {}
        for face, names in self.rejected().items():
            for n in names:
                if n in people and face in at:
                    refused.setdefault(n, []).append(at[face])
        ignored = self.ignored()
        rest = np.array([i for i, m in enumerate(meta) if not m["name"] and m["id"] not in ignored], int)
        names, best, second = self._best(embs[rest], people, {n: embs[r] for n, r in refused.items()},
                                         {n: np.isin(rest, r) for n, r in refused.items()})
        curve = self._learn(embs, groups, people, refused, [at[i] for i in ignored if i in at])
        out = {meta[i]["id"]: (n, float(p), float(s)) for i, n, p, s in zip(rest, names, chance(best, curve), best) if n is not None}
        return out, odd, curve

    @staticmethod
    def _best(faces, people, refused=None, never=None):
        """(name, likeness, likeness of the next person) for each face. refused: {name: faces you said are not them}: a face
        nearer to one of these than to any of theirs is not them either. never: {name: which faces it cannot be}."""
        names, best, second = np.full(len(faces), None, object), np.full(len(faces), -1.0), np.full(len(faces), -1.0)
        for n, (middle, refs) in people.items():
            s = np.concatenate([likeness(faces[k:k + 4000], middle, refs) for k in range(0, len(faces), 4000)]) if len(faces) else np.zeros(0)
            if refused and n in refused and len(faces):
                near = np.flatnonzero((s > .15) & ~never[n])
                s[never[n]] = -1
                s[near[(faces[near] @ refused[n].T).max(1) > (faces[near] @ refs.T).max(1) + NEARER]] = -1
            better = s > best
            second = np.where(better, best, np.maximum(second, s))
            names[better], best = n, np.maximum(best, s)
        return names, best, second

    def _learn(self, embs, groups, people, refused, ignored):
        """The curve of chances from your own answers: each named face against the other faces of its person, as if it
        had no name yet, then against everyone else; and the faces you refused or ignored."""
        right, wrong, sample = [], [], []
        for name, rows in groups.items():
            middle, refs = people[name]
            mine = [i for i in rows if embs[i] @ middle >= ODD] if len(rows) > 1 else list(rows)
            for i in mine[::max(1, len(mine) // 60)]:
                sample.append((i, name))
                if len(refs) > 1:
                    e = embs[i]
                    sims = np.sort(refs @ e)[:-1][-CLOSEST:]                # the best one is the face itself
                    right.append((sims.mean() + float(unit(refs.sum(0) - e) @ e)) / 2)
        for n, rows in refused.items():
            # one that your other refusals would have kept away is no mistake the match still makes
            e, (middle, refs) = embs[rows], people[n]
            others = e @ e.T
            np.fill_diagonal(others, -1)
            wrong.extend(likeness(e, middle, refs)[others.max(1) <= (e @ refs.T).max(1) + NEARER])
        who, best, second = self._best(embs[[i for i, _n in sample]], people)
        wrong.extend(s if n != name else t for (_i, name), n, s, t in zip(sample, who, best, second) if (s if n != name else t) > -1)
        if ignored:
            wrong.extend(self._best(embs[ignored[:500]], people)[1])
        return fit(np.array(right, float), np.array(wrong, float))

    def odd(self):
        """The named faces that look nothing like the other faces of their person and that you did not check, least like
        first: [face meta + named + score (their likeness)]. They are not used to find others."""
        odd, checked = self._worked_out()[1], self.checked()
        meta, _embs = self.all()
        return sorted((dict(m, named=True, score=odd[m["id"]]) for m in meta if m["id"] in odd and m["id"] not in checked), key=lambda f: f["score"])

    def checked(self):
        """The odd faces you said are right."""
        return {r[0] for r in self.db.execute("SELECT face FROM checked")}

    def check(self, face_ids):
        self.db.executemany("INSERT OR IGNORE INTO checked VALUES (?)", [(i,) for i in face_ids])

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
        meta, _embs = self.all()
        if not any(m["name"] == name for m in meta):
            return []
        like, out = self.match(), []
        for m in meta:
            who, p, _s = like.get(m["id"], (None, 0, 0))
            if m["name"] == name:
                out.append(dict(m, named=True, score=1.0))
            elif who == name and p >= self.limit:
                out.append(dict(m, named=False, score=p))
        out.sort(key=lambda f: (not f["named"], -f["score"]))
        return out

    def counts(self):
        """{name: (photos with a face named so, more photos with a face that looks like them)}: what faces_of lists."""
        meta, _embs = self.all()
        sure, like, found = {}, {}, self.match()
        for m in meta:
            name, p, _s = found.get(m["id"], (None, 0, 0))
            if m["name"]:
                sure.setdefault(m["name"], set()).add(m["path"])
            elif name and p >= self.limit:
                like.setdefault(name, set()).add(m["path"])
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
                rows("SELECT face, name FROM not_person ORDER BY face, name"), rows("SELECT face FROM ignored ORDER BY face"),
                rows("SELECT face FROM checked ORDER BY face"))

    def put_back(self, answers):
        names, no, ignored, checked = answers
        self.db.execute("BEGIN")
        self.db.execute("UPDATE faces SET name=NULL WHERE name IS NOT NULL")
        self.db.executemany("UPDATE faces SET name=? WHERE id=?", [(n, i) for i, n in names])
        self.db.execute("DELETE FROM not_person")
        self.db.executemany("INSERT INTO not_person VALUES (?,?)", no)
        self.db.execute("DELETE FROM ignored")
        self.db.executemany("INSERT INTO ignored VALUES (?)", ignored)
        self.db.execute("DELETE FROM checked")
        self.db.executemany("INSERT INTO checked VALUES (?)", checked)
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
        out, found = set(rows), self.match()
        whose = {i: found.get(meta[i]["id"], (None, 0, -1.0)) for i in idx}
        proposed = {i for i, (name, p, _s) in whose.items() if name and p >= self.limit}
        other = np.array([whose[i][2] for i in idx])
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
    unnamed face likely enough to be someone you named."""
    meta, _embs = index.all()
    if not any(m["name"] for m in meta):
        return []
    by_path = {str(i.path): i for i in items}
    found, ignored = index.match(), index.ignored()
    out = []
    for m in meta:
        name, score = m["name"], 1.0
        it = by_path.get(m["path"])
        if not it or m["id"] in ignored:        # a photo of another folder: its names were not read, so nothing may be written there
            continue
        if not name:
            name, score, _s = found.get(m["id"], (None, 0, 0))
            if not name or score < index.limit:
                continue
        was = _existing_name(it, m) if m["name"] else None      # the photo says someone else for this very face
        was = was if was != name else None
        if not was and (name in it.people or any(r.get("name") == name for r in it.regions)):
            continue
        region = F.to_stored(dict(name=name, x=m["x"], y=m["y"], w=m["w"], h=m["h"]), it.orientation)
        out.append(P.Proposal(m["path"], P.REGIONS, region, None, "face_other" if was else "face_named" if m["name"] else "face",
                              dict(name=name, score=100 if m["name"] else percent(score), **({"was": was} if was else {})),
                              group=str(Path(m["path"]).parent), person=name, face=m["id"]))
    # one proposal per person per photo: the best face
    keep = {}
    for p in out:
        k = (p.path, p.person)
        if k not in keep or p.why_args["score"] > keep[k].why_args["score"]:
            keep[k] = p
    return list(keep.values())


def percent(p):
    """A chance as it is shown. Only a name you gave yourself is 100 %."""
    return min(int(p * 100), 99)


def crop(path, m, size=96, side=800):
    """A square thumbnail of one face, for naming. side: how big the photo is read."""
    img = F.load_image(path, side)
    w, h = img.size
    cx, cy, fw, fh = m["x"] * w, m["y"] * h, m["w"] * w, m["h"] * h
    s = max(fw, fh) * 1.3 / 2
    box = (int(cx - s), int(cy - s), int(cx + s), int(cy + s))
    return img.crop(box).resize((size, size))
