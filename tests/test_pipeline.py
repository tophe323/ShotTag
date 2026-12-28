"""0.7, one scan: read, faces, Cloud AI, albums, off the window's thread, and one Stop that keeps everything
done. Invented photos; the face model and the AI are stand-ins, the network is blocked."""
import datetime as dt, threading
from pathlib import Path
import numpy as np
import pytest
from helpers.media import make_photo, tree_hashes
from shottag import ai, answers, look, library, people, pipeline, proposals as P, scan, score, session, workspace
from test_cloud_look import reply
from test_scores import no_network      # noqa: F401


class Faces:
    """One invented face per photo."""
    def __init__(self):
        self.seen = 0

    def faces_in(self, img):
        self.seen += 1
        e = np.zeros(512, np.float32)
        e[self.seen % 512] = 1
        s = min(img.size)
        return [(np.array([s * .2, s * .2, s * .6, s * .6]), 0.9, None)], [e]


@pytest.fixture
def lib(tmp_path):
    for i in range(6):
        make_photo(tmp_path / "Dump" / f"p{i}.jpg", w=800, h=600, date=f"2024:07:01 10:0{i}:00", seed=i)
    return tmp_path / "Dump"


def job(root, cloud=True, call=None, faces=None, **k):
    paths = scan.list_media(root)
    if cloud:
        k.update(approval=ai.approve(look.estimate(paths, "claude", score.HAIKU, names=k.pop("names", 0))), key="k",
                 call=call or (lambda *a: reply()))
    model = faces or Faces()
    return pipeline.Job(root, face_model=lambda: model, **k)


def stop_after(stage, n):
    """(say, cancelled): Stop is pressed when that stage has done n."""
    hit = []

    def say(s, done, total):
        if s == stage and done >= n:
            hit.append(1)
    return say, lambda: bool(hit)


def described(paths):
    store = answers.Answers()
    try:
        return [Path(p).name for p in paths if (store.get(p) or {}).get("look")]
    finally:
        store.close()


def faces_done(paths):
    ix = people.FaceIndex()
    try:
        return ix.read_count(paths)
    finally:
        ix.close()


def test_one_scan_does_everything_and_changes_no_file(lib):
    before, stages = tree_hashes(lib), []
    r = pipeline.run(job(lib), lambda s, n, t: stages.append(s) if s not in stages else None)
    assert stages == ["read", "faces", "junk", "copies", "cloud"] and r.stopped == "" and not r.trouble
    paths = [i.path for i in r.items]
    assert len(paths) == 6 == len(described(paths)) == faces_done(paths) == r.looked
    assert tree_hashes(lib) == before


def test_without_cloud_ai_nothing_is_asked(lib, monkeypatch):
    monkeypatch.setattr(look, "ask", lambda *a, **k: pytest.fail("asked"))
    monkeypatch.setattr(look, "name_albums", lambda *a, **k: pytest.fail("asked"))
    r = pipeline.run(job(lib, cloud=False))
    assert len(r.items) == 6 and faces_done([i.path for i in r.items]) == 6


@pytest.mark.parametrize("stage", ["faces", "cloud"])
def test_stop_keeps_what_is_done_and_the_next_scan_does_only_the_rest(lib, stage):
    paths = scan.list_media(lib)
    r = pipeline.run(job(lib), *stop_after(stage, 2))
    assert r.stopped == stage and len(r.items) == 6
    did = faces_done(paths) if stage == "faces" else len(described(paths))
    assert 2 <= did <= 6 and (stage == "cloud" or (did == 2 and described(paths) == []))
    sent, faces = [], Faces()
    rest = [p for p in paths if p.name not in described(paths)]
    k = pipeline.Job(lib, face_model=lambda: faces, approval=ai.approve(look.estimate(rest, "claude", score.HAIKU)), key="k",
                     call=lambda *a: sent.append(1) or reply())
    assert pipeline.run(k).stopped == ""
    assert len(sent) == len(rest) and faces.seen == (6 - did if stage == "faces" else 0)
    assert len(described(paths)) == 6 == faces_done(paths)


def test_stop_while_reading_goes_no_further(tmp_path, monkeypatch):
    monkeypatch.setattr("shottag.config.SCAN_CHUNK", 2)
    for i in range(6):
        make_photo(tmp_path / "Dump" / f"p{i}.jpg", seed=i)
    sent = []
    r = pipeline.run(job(tmp_path / "Dump", call=lambda *a: sent.append(1) or reply()), *stop_after("read", 2))
    assert r.stopped == "read" and len(r.items) == 2 and not sent


def test_only_the_approved_photos_are_sent(lib):
    """A photo that arrives between the question and the scan is read, not sent."""
    j, sent = job(lib), []
    j.call = lambda *a: sent.append(1) or reply()
    make_photo(lib / "late.jpg", seed=99)
    r = pipeline.run(j)
    assert len(r.items) == 7 and len(sent) == 6 and "late.jpg" not in described([i.path for i in r.items])


def test_a_photo_scored_by_another_version_is_not_sent_unless_asked(lib):
    paths = scan.list_media(lib)
    store = answers.Answers()
    store.put(paths[0], dict(score=score.from_answer(reply(), score.HAIKU), words=[], ideas=[]))
    store.close()
    sent = []
    j = job(lib, call=lambda *a: sent.append(1) or reply())
    pipeline.run(j)
    assert len(sent) == 5
    j = job(lib, call=lambda *a: sent.append(1) or reply())
    j.again = True
    pipeline.run(j)
    assert len(sent) == 6


def test_reading_again_reads_only_new_and_changed_files(lib, monkeypatch):
    first = pipeline.run(job(lib, cloud=False))
    read, real = [], scan.read_items
    monkeypatch.setattr(scan, "read_items", lambda paths, *a, **k: read.extend(Path(p).name for p in paths) or real(paths, *a, **k))
    again = pipeline.run(job(lib, cloud=False))
    assert read == []
    strip = lambda items: [(i.path, i.date, i.gps, i.kind, i.width, i.rel_dirs, i.above, i.camera, i.done) for i in items]
    assert strip(again.items) == strip(first.items)
    make_photo(lib / "p1.jpg", w=900, h=700, date="2020:01:01 10:00:00", seed=70)
    make_photo(lib / "new.jpg", seed=71)
    (lib / "p2.jpg.xmp").write_text("<x:xmpmeta xmlns:x='adobe:ns:meta/'/>", encoding="utf-8")
    (lib / "p3.jpg").unlink()
    third = pipeline.run(job(lib, cloud=False))
    assert sorted(read) == ["new.jpg", "p1.jpg", "p2.jpg"]
    assert [i.path.name for i in third.items] == ["new.jpg", "p0.jpg", "p1.jpg", "p2.jpg", "p4.jpg", "p5.jpg"]
    assert next(i for i in third.items if i.path.name == "p1.jpg").date.startswith("2020")


def test_every_part_of_what_was_read_comes_back(tmp_path):
    it = scan.Item(tmp_path / "a.jpg", ("x", "y"), "photo", date="2024:01:01 10:00:00", gps=(1.5, 2.5), rating=5, people=["Odile"],
                   regions=[dict(name="Odile", x=.1, y=.2, w=.3, h=.4)], width=3, height=4, track_gps=(3.0, 4.0), keywords=["été"],
                   place=dict(city="Lake"), above=("lib",), score=dict(score=60, by="m"), done=["look-1"], ran={"dates"})
    back = workspace.item_from(workspace.item_text(it))
    it.ran = set()                      # what ran in a session belongs to that session
    assert back == it and type(back.gps) is tuple and type(back.rel_dirs) is tuple


def test_a_face_model_that_fails_does_not_lose_the_scan(lib):
    j = job(lib)
    j.face_model = lambda: 1 / 0
    r = pipeline.run(j)
    assert r.looked == 6 and "Faces" in r.trouble and r.stopped == ""


def test_a_refused_key_is_said_and_costs_no_reading(lib):
    def call(*a):
        raise RuntimeError("401 invalid key")
    r = pipeline.run(job(lib, call=call))
    assert len(r.items) == 6 and r.looked == 0 and "Cloud AI" in r.trouble and "401" in r.trouble


def test_dates_places_and_what_the_ai_saw_become_suggestions(lib):
    r = pipeline.run(job(lib, call=lambda *a: reply(place="Port Lake", latitude=60.1, longitude=7.2, confidence="high")))
    gps = [p for p in r.found if p.field == P.GPS]
    assert len(gps) == 6 and {p.status for p in gps} == {"pending"} and gps[0].why == "scenery"


# --- albums

def scores(items):
    store = answers.Answers()
    try:
        return {str(i.path): a["score"] for i in items if (a := store.get(i.path))}
    finally:
        store.close()


@pytest.fixture
def camera(tmp_path):
    cam = tmp_path / "Camera"
    for d in range(8):
        t = dt.datetime(2024, 10, 1 + d, 18)
        make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=(50.70, 4.60), seed=d)
    for k in range(18):
        t = dt.datetime(2024, 11, 5, 10) + dt.timedelta(minutes=40 * k)
        make_photo(cam / t.strftime("%Y-%m-%d %H.%M.%S.jpg"), date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=(41.15, -8.61), seed=50 + k)
    (tmp_path / "Pictures").mkdir()
    return cam, pipeline.Albums(tmp_path / "Pictures", library.default_layout())


def test_albums_are_proposed_and_named_from_the_descriptions(camera, tmp_path):
    cam, albums = camera
    asked, before = [], tree_hashes(cam)
    r = pipeline.run(job(cam, albums=albums, names=3, name_call=lambda _k, _m, text: asked.append(text) or {"name": "Weekend by the river"}))
    assert [e.name for e in albums.plan.events] == ["Weekend by the river"]
    [ev] = albums.plan.events
    folder = str(library.render(albums.layout, ev.start, ev.end, ev.name))
    assert "2024-11-05 - Weekend by the river" in folder
    assert "A red canoe" in asked[0] and str(tmp_path) not in asked[0] and ".jpg" not in asked[0]
    assert {i.path for i in ev.items} <= {i.path for i in r.items} and tree_hashes(cam) == before


def test_what_the_ai_saw_sorts_memes_screenshots_and_junk(camera):
    cam, albums = camera
    kinds = iter(["meme", "screenshot", "document", "poor"] + ["photo"] * 40)
    r = pipeline.run(job(cam, albums=albums, call=lambda *a: reply(kind=next(kinds))))
    s = session.Session(cam, True, albums.plan, albums.root, albums.layout, {})
    s.refresh(r.items, {p.path: p.new for p in r.found if p.field == P.SCORE} or scores(r.items), r.qualities, set())
    assert (s.count("memes"), s.count("shots")) == (1, 1) and s.count("junk") >= 2
    assert s.staged() == 0                                             # suggested, never decided
    paths = [p for f in s.folders() if f.key for p in s.paths(f.key)]
    assert len(paths) == len(set(paths))


def test_album_names_found_before_are_not_asked_twice(camera):
    cam, albums = camera
    asked = []
    pipeline.run(job(cam, albums=albums, names=3, name_call=lambda *a: asked.append(1) or {"name": "River"}))
    again = pipeline.Albums(albums.root, albums.layout)
    pipeline.run(pipeline.Job(cam, albums=again))
    assert [e.name for e in again.plan.events] == ["River"] and asked == [1]


def test_photos_are_measured_once(lib, monkeypatch):
    from shottag import suggest
    r = pipeline.run(job(lib, cloud=False))
    assert len(r.qualities) == 6 and all(q.sharpness > 0 for q in r.qualities.values())
    monkeypatch.setattr(suggest, "quality", lambda p: pytest.fail("measured again"))
    again = pipeline.run(job(lib, cloud=False))
    assert again.qualities == r.qualities


# --- off the window's thread

def test_the_scan_runs_beside_the_window(qapp_instance, lib):
    from PySide6.QtCore import QEventLoop, QTimer
    here, seen, ticks, loop = threading.get_ident(), [], [], QEventLoop()

    def slow(*a):
        seen.append(threading.get_ident())
        threading.Event().wait(0.1)
        return reply()
    s = pipeline.Scan(job(lib, call=slow))
    s.over.connect(lambda: loop.quit())
    beat = QTimer()
    beat.timeout.connect(lambda: ticks.append(1))
    beat.start(10)
    s.start()
    loop.exec()
    assert s.result.looked == 6 and here not in seen and len(ticks) >= 5
    s = pipeline.Scan(pipeline.Job(lib / "nowhere"))
    s.over.connect(lambda: loop.quit())
    s.start()
    loop.exec()
    assert s.error is None and s.result.items == []


def test_an_error_in_the_scan_reaches_the_window(qapp_instance, lib, monkeypatch):
    from PySide6.QtCore import QEventLoop
    monkeypatch.setattr(scan, "list_media", lambda *_: 1 / 0)
    loop, s = QEventLoop(), pipeline.Scan(pipeline.Job(lib))
    s.over.connect(lambda: loop.quit())
    s.start()
    loop.exec()
    assert isinstance(s.error, ZeroDivisionError)
