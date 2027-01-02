"""Who a face is: compared with what is typical of a person, said as a real chance, and never spread by one wrong name.
Invented faces: directions in the same 512 numbers the face model gives."""
import numpy as np
import pytest
from shottag import people
from shottag.scan import Item
from pathlib import Path


def face(rng, toward, like):
    """A face that is this much like that direction."""
    v = rng.standard_normal(512)
    v = people.unit(v - (v @ toward) * toward)
    return (like * toward + np.sqrt(1 - like * like) * v).astype(np.float32)


class Library:
    """Invented people, each with faces about as alike as those of one person really are."""

    def __init__(self, tmp_path, seed=1):
        self.rng, self.idx, self.n = np.random.default_rng(seed), people.FaceIndex(tmp_path / "faces.sqlite"), 0
        self.who = {}

    def person(self, name):
        if name not in self.who:
            self.who[name] = people.unit(self.rng.standard_normal(512))
        return self.who[name]

    def add(self, e, name=None, path=None):
        self.n += 1
        path = str(Path(path or f"C:/p/{self.n}.jpg"))
        return self.idx.db.execute("INSERT INTO faces (path, stamp, x, y, w, h, score, emb, name, img_w, img_h) VALUES (?,'',.5,.5,.2,.2,.8,?,?,800,600)",
                                   (path, np.asarray(e, np.float32).tobytes(), name)).lastrowid

    def faces(self, name, n, like=.8, named=True):
        return [self.add(face(self.rng, self.person(name), like), name if named else None) for _ in range(n)]


@pytest.fixture
def lib(tmp_path):
    lib = Library(tmp_path)
    yield lib
    lib.idx.close()


def test_one_wrong_name_does_not_spread(lib):
    """A cat named by mistake among someone's faces used to bring every cat with it."""
    lib.faces("Odile", 20)
    cat = lib.person("a cat")
    wrong = lib.add(face(lib.rng, cat, .8), "Odile")
    cats = lib.faces("a cat", 15, named=False)
    more = lib.faces("Odile", 10, named=False)
    lib.faces("Jan", 20)
    found = lib.idx.match()
    shown = {i for i, (n, p, _s) in found.items() if p >= lib.idx.limit}
    assert set(more) <= shown and not shown & set(cats)
    assert all(found[i][0] == "Odile" for i in more)
    assert [f["id"] for f in lib.idx.odd()] == [wrong]                  # said, never changed by itself
    assert lib.idx.db.execute("SELECT name FROM faces WHERE id=?", (wrong,)).fetchone()[0] == "Odile"
    lib.idx.check([wrong])
    assert lib.idx.odd() == [] and not {i for i, (_n, p, _s) in lib.idx.match().items() if p >= .8} & set(cats)


def test_a_refusal_keeps_the_ones_like_it_away(lib):
    """A look-alike you refused: their other photos are not proposed again either."""
    lib.faces("Odile", 20)
    odile = lib.person("Odile")
    twin = lib.who["twin"] = face(lib.rng, odile, .75)
    twins = lib.faces("twin", 8, like=.9, named=False)
    before = lib.idx.match()
    assert sum(before[i][1] >= .8 for i in twins) >= 6                  # really alike
    lib.idx.not_this_person(twins[:2], "Odile")
    after = lib.idx.match()
    assert not [i for i in twins[2:] if i in after and after[i][0] == "Odile" and after[i][1] >= .8]
    more = lib.faces("Odile", 10, named=False)
    assert all(lib.idx.match()[i][1] >= .8 for i in more)


def test_the_percentage_is_a_chance(lib):
    """Of the faces said to be about 80 % sure, about that many are right: here everything in between is hidden and counted."""
    names = [f"Person {n}" for n in range(12)]
    hidden = {}
    for n in names:
        lib.faces(n, 25, like=.62)
        hidden.update({i: n for i in lib.faces(n, 25, like=.5, named=False)})
    family = people.unit(sum(lib.person(n) for n in names[:4]))
    for _ in range(300):                                                # strangers who look a bit like some of them
        hidden[lib.add(face(lib.rng, family, .45))] = None
    found = lib.idx.match()
    sure = [found[i][0] == n for i, n in hidden.items() if found[i][1] >= .8]
    unsure = [found[i][0] == n for i, n in hidden.items() if found[i][1] < .3]
    assert len(sure) > 100 and np.mean(sure) >= .9
    assert np.mean(unsure) < .5


def test_the_limit_decides_what_is_proposed(lib):
    lib.faces("Odile", 20)
    lib.faces("Jan", 20)
    for like in np.linspace(.2, .8, 40):
        lib.add(face(lib.rng, lib.person("Odile"), like))
    paths = [r[0] for r in lib.idx.db.execute("SELECT path FROM faces")]
    items = [Item(Path(p), (), "photo") for p in paths]
    counts = []
    for limit in (.5, .8, .95):
        lib.idx.limit = limit
        made = [p for p in people.propose(lib.idx, items) if p.why == "face"]
        assert made and all(limit * 100 - 1 <= p.why_args["score"] <= 99 for p in made)
        assert {p.face for p in made} == {f["id"] for f in lib.idx.faces_of("Odile") if not f["named"]}
        assert lib.idx.counts()["Odile"] == (20, len(made))
        left = {f["id"] for g in lib.idx.unknown_groups() for f in g}
        assert not left & {p.face for p in made}
        assert left | {p.face for p in made} == {r[0] for r in lib.idx.db.execute("SELECT id FROM faces WHERE name IS NULL")}      # nobody is lost
        counts.append(len(made))
    assert counts[0] > counts[1] > counts[2]


def test_few_answers_still_work(lib):
    """One named face, then none at all."""
    a, b = lib.faces("Odile", 2, like=.85)
    lib.idx.name([b], None)
    assert lib.idx.match()[b][0] == "Odile" and lib.idx.match()[b][1] > .8
    lib.idx.name([a], None)
    assert lib.idx.match() == {} and lib.idx.odd() == [] and lib.idx.counts() == {}
    assert people.fit(np.array([.7, .8]), np.zeros(0))[0] > 1           # no mistake at all: still a curve


def test_heic_photos_are_looked_at_again_once(tmp_path):
    """Before 0.8 they could not be read and counted as photos without a face."""
    idx = people.FaceIndex(tmp_path / "f.sqlite")
    idx.db.execute("PRAGMA user_version=0")
    idx.db.executemany("INSERT INTO done VALUES (?,?,?)", [("C:/a.HEIC", "1", 0), ("C:/b.heic", "1", 2), ("C:/c.jpg", "1", 0)])
    idx.close()
    idx = people.FaceIndex(tmp_path / "f.sqlite")
    assert {r[0] for r in idx.db.execute("SELECT path FROM done")} == {"C:/b.heic", "C:/c.jpg"}
    idx.db.execute("INSERT INTO done VALUES ('C:/a.HEIC', '1', 0)")
    idx.close()
    idx = people.FaceIndex(tmp_path / "f.sqlite")
    assert idx.db.execute("SELECT count(*) FROM done").fetchone()[0] == 3      # once
    idx.close()


def test_undo_gives_the_checked_faces_back(lib):
    lib.faces("Odile", 10)
    wrong = lib.add(face(lib.rng, lib.person("a cat"), .8), "Odile")
    was = lib.idx.answers()
    lib.idx.check([wrong])
    lib.idx.put_back(was)
    assert [f["id"] for f in lib.idx.odd()] == [wrong]
