"""0.7, the virtual folders of an open folder: each file is in exactly one, nothing is staged before you say so,
and what you decided survives closing. Invented photos, no network."""
import datetime as dt
from pathlib import Path
import pytest
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import commit, exif, journal, library, moves, proposals as P, scan, sorting, suggest, workspace
from shottag.scan import Item
from shottag.session import Session, find

LAYOUT = library.default_layout()


def item(path, date="2024:07:01 10:00:00", kind="photo", camera="TestCam", **k):
    return Item(Path(path), (), kind, date=date, camera=camera, width=4000, height=3000, **k)


def good(sharp=500, fingerprint=0):
    return suggest.Quality(sharpness=sharp, brightness=.5, contrast=40, fingerprint=fingerprint)


def scored(n, kind=None, by="claude-haiku-5-5"):
    return dict(score=n, technique=5, composition=5, people=None, emotion=5, by=by, top=None, top_by=None, **({"kind": kind} if kind else {}))


@pytest.fixture
def camp(tmp_path):
    """Two albums, a photo on the way to the first, a few loose ones, a video, a screenshot, a meme and a receipt."""
    cam = tmp_path / "Dump"
    cam.mkdir()

    def add(name, **k):
        (cam / name).write_bytes(name.encode())
        return item(cam / name, **k)
    a = [add(f"lake{i}.jpg", date=f"2024:05:12 10:{i:02}:00") for i in range(4)] + [add("lake.mp4", kind="video")]
    b = [add(f"fair{i}.jpg", date=f"2024:07:20 10:{i:02}:00") for i in range(3)]
    way = add("road.jpg", date="2024:05:12 07:00:00")
    rest = [way, add("cat.jpg"), add("shot.png", camera=""), add("joke.jpg"), add("ticket.jpg")]
    D = dt.date
    events = [sorting.Event(a, D(2024, 5, 12), D(2024, 5, 12), "Lake week", Path("x"), edge=[sorting.Edge(way, "on_the_way", 60)]),
              sorting.Event(b, D(2024, 7, 20), D(2024, 7, 20), "Fair", Path("x"))]
    items = a + b + rest
    scores = {str(cam / "joke.jpg"): scored(40, "meme"), str(cam / "ticket.jpg"): scored(40, "document"),
              str(cam / "shot.png"): scored(40, "screenshot")}

    def new(organize=True, ws=None):
        s = Session(cam, organize, sorting.Plan(events, None, 0) if organize else None, tmp_path / "Pictures", LAYOUT,
                    {"shots": tmp_path / "Shots", "memes": tmp_path / "Memes"}, saved=ws.choices(cam) if ws else ())
        s.refresh(items, scores, {}, set())
        return s
    new.cam, new.items, new.events = cam, items, events
    return new


def by_name(s):
    return {f.name: f for f in s.folders()}


def names(paths):
    return sorted(Path(p).name for p in paths)


# --- one place for each file

def test_each_file_is_in_exactly_one_folder(camp):
    s = camp()
    f = by_name(s)
    assert [(x.name, x.sign, x.count) for x in s.folders()] == [
        ("All photos", "", 13), ("2024-05-12 - Lake week", "?", 5), ("2024-07-20 - Fair", "?", 3), ("Small groups", "", 2),
        ("Screenshots", "?", 1), ("Memes", "?", 1), ("Review junk", "", 1), ("Recycle Bin", "", 0)]
    assert sum(x.count for x in s.folders()[1:]) == f["All photos"].count == len(camp.items)
    every = [p for x in s.folders()[1:] for p in s.paths(x.key)]
    assert len(every) == len(set(every)) == 13


def test_organize_no_shows_your_own_folders_and_files_stay(tmp_path):
    root = tmp_path / "Trip"
    items = [item(root / "a.jpg"), item(root / "Day 1" / "b.jpg"), item(root / "Day 1" / "Phone" / "c.jpg"),
             item(root / "Day 1" / "Phone" / "Screenshot_1.png", camera="")]
    s = Session(root, False)
    s.refresh(items, {}, {}, set())
    assert [(x.name, x.depth, x.sign, x.count) for x in s.folders()] == [
        ("All photos", 0, "", 4), ("Trip", 0, "", 1), ("Day 1", 1, "", 1), ("Phone", 2, "", 2),
        ("Screenshots", 0, "", 1), ("Memes", 0, "", 0), ("Review junk", 0, "", 0), ("Recycle Bin", 0, "", 0)]
    assert names(s.paths("shots")) == ["Screenshot_1.png"]                # a filter: the file is still in its folder
    assert s.moves() == [] and not s.can_use("shots")
    s.move([str(items[0].path)], f"dir:{root / 'Day 1'}")
    assert s.moves() == [(str(items[0].path), root / "Day 1", None)]


def test_a_photo_that_may_belong_to_an_album_stays_out_and_says_which(camp):
    s = camp()
    way = str(camp.cam / "road.jpg")
    album = by_name(s)["2024-05-12 - Lake week"].key
    assert s.where[way] == "small" and s.might(way) == (album, "Taken on the way, far from where the trip happened.")
    s.move([way], album)
    assert s.where[way] == album and s.might(way) is None


# --- nothing is staged before you say so

def test_a_suggested_album_moves_nothing_until_it_is_used(camp, tmp_path):
    s = camp()
    assert s.moves() == [] and s.bins() == []
    key = by_name(s)["2024-05-12 - Lake week"].key
    s.move([str(camp.cam / "cat.jpg")], key)                             # joins the suggestion, no more
    assert s.moves() == [] and s.count(key) == 6
    s.use(key)
    assert by_name(s)["2024-05-12 - Lake week"].sign == "✓"
    assert names(p for p, _f, _a in s.moves()) == ["cat.jpg", "lake.mp4", "lake0.jpg", "lake1.jpg", "lake2.jpg", "lake3.jpg"]
    assert {f for _p, f, _a in s.moves()} == {tmp_path / "Pictures" / "2024" / "2024-05-12 - Lake week"}
    s.use(key, False)
    assert s.moves() == []


def test_rename_and_merge(camp, tmp_path):
    s = camp()
    lake, fair = (by_name(s)[n].key for n in ("2024-05-12 - Lake week", "2024-07-20 - Fair"))
    s.rename(lake, "Lake: 2/3?")
    assert s.path_of(lake).name == "2024-05-12 - Lake 2-3"               # a name Windows accepts
    s.rename(lake, "  ")
    assert s.path_of(lake).name == "2024-05-12 - Lake 2-3"               # an empty name changes nothing
    s.use(fair)
    s.merge(fair, lake)
    f = s.folders()
    assert [x.count for x in f if x.group == "ALBUMS"] == [8, 2] and not [x for x in f if x.key == fair]
    assert s.path_of(lake).name.startswith("2024-05-12") and "07-20" in s.path_of(lake).name      # it covers both
    assert s.moves() == []                                               # the album they joined was not used yet
    with pytest.raises(ValueError):
        s.merge(lake, lake)


def test_screenshots_and_memes_need_a_folder_of_yours(camp, tmp_path):
    s = camp()
    s.use("memes")
    assert s.moves() == [(str(camp.cam / "joke.jpg"), tmp_path / "Memes", None)]
    s.destinations["shots"] = None
    assert not s.can_use("shots")


def test_a_file_already_in_its_album_is_not_a_move(camp, tmp_path):
    s = camp()
    key = by_name(s)["2024-07-20 - Fair"].key
    s.library = camp.cam.parent
    s.layout = library.Layout(path="Dump", one_day="{YYYY}", same_month="{YYYY}", other_month="{YYYY}", other_year="{YYYY}")
    s.use(key)
    assert s.path_of(key) == camp.cam and s.moves() == []


# --- junk

def test_junk_goes_to_review_junk_first_never_to_the_bin(camp):
    s = camp()
    ticket = str(camp.cam / "ticket.jpg")
    assert s.where[ticket] == "junk" and s.bins() == []
    s.keep([ticket])
    assert s.where[ticket] == "small" and s.staged() == 0
    s.bin([ticket])
    assert s.where[ticket] == "bin" and s.bins() == [ticket] and s.staged() == 1
    s.put_back([ticket])
    assert s.where[ticket] == "small"                                    # it was kept before


def test_what_goes_in_the_bin_comes_back_where_it_was(camp):
    s = camp()
    key = by_name(s)["2024-07-20 - Fair"].key
    p = str(camp.cam / "fair0.jpg")
    s.use(key)
    s.bin([p])
    assert s.count(key) == 2 and p not in [x for x, _f, _a in s.moves()]
    s.put_back([p])
    assert s.where[p] == key and len(s.moves()) == 3


def test_what_is_found_and_who_says_so(tmp_path):
    P_ = lambda n: str(tmp_path / n)
    items = [item(P_("poor.jpg")), item(P_("dark.jpg")), item(P_("low.jpg")), item(P_("fine.jpg")), item(P_("blur.jpg"))]
    dark, blur = good(), good(20)
    dark.reasons, blur.reasons = ["too_dark"], ["blurred"]
    got = find(items, {P_("poor.jpg"): scored(11, "poor"), P_("low.jpg"): scored(12), P_("blur.jpg"): scored(70, "photo")},
               {P_("dark.jpg"): dark, P_("blur.jpg"): blur})
    assert {Path(p).name: (f.kind, f.ai) for p, f in got.items()} == {
        "poor.jpg": ("blurry", True), "dark.jpg": ("blurry", False), "low.jpg": ("blurry", True)}
    assert "dark" in got[P_("dark.jpg")].reason and "Score 11" in got[P_("poor.jpg")].reason
    # blur.jpg: the AI looked at the picture and found it worth keeping


def test_nearly_the_same_keeps_the_best_by_score(tmp_path):
    items = [item(tmp_path / f"t{i}.jpg", date=f"2024:07:01 10:00:0{i}") for i in range(3)]
    q = {str(i.path): good(900 - 100 * n) for n, i in enumerate(items)}
    got = find(items, {str(items[1].path): scored(74, "photo"), str(items[0].path): scored(50, "photo")}, q)
    best = str(items[1].path)
    assert {f.kind for f in got.values()} == {"same"} and best not in got and {f.best for f in got.values()} == {best}
    assert "Nearly the same as t1.jpg (score 74)" in got[str(items[0].path)].reason
    s = Session(tmp_path, False)
    s.refresh(items, {}, q, set())
    s.bin([str(items[0].path)])                                          # the best one goes: the others are no longer spare
    assert s.count("junk") == 0


def test_a_marked_photo_is_never_junk(camp):
    s = camp()
    ticket = str(camp.cam / "ticket.jpg")
    s.set_marked(ticket, True)
    assert s.where[ticket] == "small"


# --- taking back, discarding, coming back later

def test_a_decision_can_be_taken_back(camp):
    s = camp()
    before = s.snapshot()
    key = s.folders()[1].key
    s.use(key)
    s.bin([str(camp.cam / "cat.jpg")])
    s.go_back(before)
    assert s.staged() == 0 and s.where[str(camp.cam / "cat.jpg")] == "small"


def test_discard_takes_back_moves_and_bin_but_not_names(camp):
    s = camp()
    key = s.folders()[1].key
    s.rename(key, "Canoe")
    s.use(key)
    s.bin([str(camp.cam / "cat.jpg")])
    s.keep([str(camp.cam / "ticket.jpg")])
    s.discard()
    assert s.staged() == 0 and "Canoe" in s.path_of(key).name and s.count("junk") == 0


def test_everything_decided_is_there_after_closing(camp):
    ws = workspace.Workspace()
    s = camp()
    lake, fair = s.folders()[1].key, s.folders()[2].key
    s.rename(lake, "Canoe")
    s.use(lake)
    s.move([str(camp.cam / "cat.jpg")], lake)
    s.bin([str(camp.cam / "fair0.jpg")])
    s.keep([str(camp.cam / "ticket.jpg")])
    ws.keep_choices(camp.cam, s.to_save())
    ws.close()
    ws = workspace.Workspace()
    again = camp(ws=ws)
    assert again.where == s.where and again.moves() == s.moves() and again.bins() == s.bins() and again.staged() == 7
    # one photo more the next day: the album has another date and is still the same album
    ev = camp.events[0]
    ev.items.append(camp.items[-4])
    ev.end = dt.date(2024, 5, 13)
    more = camp(ws=ws)
    assert "Canoe" in more.folders()[1].name and more.folders()[1].sign == "✓"
    ws.close()


def test_a_photo_changed_elsewhere_leaves_the_bin(camp):
    ws = workspace.Workspace()
    s = camp()
    p = camp.cam / "cat.jpg"
    s.bin([str(p), str(camp.cam / "fair0.jpg")])
    ws.keep_choices(camp.cam, s.to_save())
    p.write_bytes(b"another picture")
    assert names(camp(ws=ws).bins()) == ["fair0.jpg"]
    ws.close()


def test_choices_for_albums_wait_while_organize_is_no(camp):
    ws = workspace.Workspace()
    s = camp()
    s.use(s.folders()[1].key)
    ws.keep_choices(camp.cam, s.to_save())
    plain = camp(organize=False, ws=ws)
    assert plain.staged() == 0
    ws.keep_choices(camp.cam, plain.to_save())
    assert camp(ws=ws).folders()[1].sign == "✓"
    ws.close()


# --- Apply: moves, then details, then the Recycle Bin

@pytest.fixture
def real(tmp_path, monkeypatch):
    cam = tmp_path / "Dump"
    for i in range(3):
        make_photo(cam / f"p{i}.jpg", date=f"2024:07:20 10:0{i}:00", seed=i)
    make_photo(cam / "Sub" / "old.jpg", date="2024:03:01 10:00:00", seed=9)
    gone = []

    def recycle(paths):
        for p in paths:
            gone.append(Path(p).name)
            Path(p).unlink()
        return True
    monkeypatch.setattr(moves, "_recycle", recycle)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda p: True)
    et = exif.ExifTool()
    items = scan.scan(cam, et=et)
    ev = sorting.Event([i for i in items if i.path.name.startswith("p")], dt.date(2024, 7, 20), dt.date(2024, 7, 20), "Fair", Path("x"))
    s = Session(cam, True, sorting.Plan([ev], None, 0), tmp_path / "Pictures", LAYOUT, {})
    s.refresh(items, {}, {}, set())
    yield cam, s, items, et, gone
    et.close()


def test_apply_moves_then_writes_then_bins_and_all_but_the_bin_is_undone(real, tmp_path):
    cam, s, items, et, gone = real
    before = tree_hashes(cam)
    s.use(s.folders()[1].key)
    s.bin([str(cam / "Sub" / "old.jpg")])
    props = [P.Proposal(str(cam / "p0.jpg"), P.ROLES, ["Wallpaper"], [], status="accepted"),
             P.Proposal(str(cam / "Sub" / "old.jpg"), P.ROLES, ["Cover"], [], status="accepted")]
    plan = commit.plan(s, props, items, "infile")
    assert tree_hashes(cam) == before and plan.count == 5               # 3 moves, 1 detail, 1 to the bin
    rows = plan.rows()
    assert ("p0.jpg", "Folder", "Dump", "2024-07-20 - Fair") in rows and ("old.jpg", "Recycle Bin", "Sub", "Windows Recycle Bin") in rows
    assert ("p0.jpg", "Marks", "—", "Wallpaper") in rows and not [r for r in rows if r[0] == "old.jpg" and r[1] == "Marks"]
    assert ("p1.jpg", "Album", "—", "2024-07-20 - Fair") in rows         # what goes into the file is said too
    j = journal.Journal()
    done = commit.apply(plan, j, et, cam)
    album = tmp_path / "Pictures" / "2024" / "2024-07-20 - Fair"
    assert sorted(p.name for p in album.iterdir()) == ["p0.jpg", "p1.jpg", "p2.jpg"] and gone == ["old.jpg"]
    t = exiftool_json(album / "p0.jpg", "XMP-shottag:Role", "XMP-iptcExt:Event")
    assert t["Role"] in ("Wallpaper", ["Wallpaper"]) and t["Event"] == "2024-07-20 - Fair"
    assert props[0].status == "written" and props[0].path == str(album / "p0.jpg") and props[1].status == "accepted"
    assert not (cam / "Sub").exists() and cam.exists()                   # a folder left empty by the bin goes too
    assert [b["mode"] for b in j.batches()] == ["delete", "infile", "move"]
    from shottag import writer
    assert all(m == "Restored." for _p, m in writer.undo(done.batches[1], j) + moves.undo(done.batches[0], j))
    after = tree_hashes(cam)
    assert {k: after.get(k) for k in before if "old" not in k} == {k: v for k, v in before.items() if "old" not in k}


def test_stop_during_the_moves_leaves_the_rest_staged_and_finishes_what_moved(real, tmp_path):
    cam, s, items, et, gone = real
    s.use(s.folders()[1].key)
    s.bin([str(cam / "Sub" / "old.jpg")])
    props = [P.Proposal(str(cam / f"p{i}.jpg"), P.ROLES, ["Wallpaper"], [], status="accepted") for i in range(3)]
    n = []

    def say(stage, done, total):
        n.append(stage)
    done = commit.apply(commit.plan(s, props, items, "infile"), journal.Journal(), et, cam, say=say, cancelled=lambda: len(n) >= 2)
    assert len(done.moved) == 1 and gone == [] and done.stopped
    assert [p.status for p in props] == ["written", "accepted", "accepted"]          # the one that left is complete
    [new] = done.moved.values()
    assert exiftool_json(new, "XMP-iptcExt:Event")["Event"] == "2024-07-20 - Fair"


def test_a_file_that_disappeared_does_not_stop_the_others(real):
    cam, s, items, et, _gone = real
    s.use(s.folders()[1].key)
    plan = commit.plan(s, [], items, "infile")
    (cam / "p1.jpg").unlink()
    done = commit.apply(plan, journal.Journal(), et, cam)
    assert names(done.moved) == ["p0.jpg", "p2.jpg"] and names(done.not_moved) == ["p1.jpg"]


def test_the_same_picture_already_in_the_album_stays_and_is_no_longer_staged(real, tmp_path):
    import shutil
    cam, s, items, et, _gone = real
    album = tmp_path / "Pictures" / "2024" / "2024-07-20 - Fair"
    album.mkdir(parents=True)
    shutil.copy2(cam / "p0.jpg", album / "p0.jpg")
    s.use(s.folders()[1].key)
    plan = commit.plan(s, [], items, "infile")
    assert ("p0.jpg", "Folder", "Dump", "Already in 2024-07-20 - Fair: stays here") in plan.rows()
    done = commit.apply(plan, journal.Journal(), et, cam)
    assert names(done.there) == ["p0.jpg"] and (cam / "p0.jpg").exists()


def test_a_drive_without_a_recycle_bin_is_said_before(real, monkeypatch):
    cam, s, items, _et, _gone = real
    monkeypatch.setattr(moves, "has_recycle_bin", lambda p: False)
    s.bin([str(cam / "p0.jpg")])
    plan = commit.plan(s, [], items, "infile")
    assert names(plan.no_bin) == ["p0.jpg"] and ("p0.jpg", "Recycle Bin", "Dump", "Stays: its drive has no Recycle Bin") in plan.rows()
