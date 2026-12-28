"""0.7, one line in the Journal per Apply, and one undo that takes it back in reverse order: details first, then the
moves. What is known of a photo (faces, search, AI answers) follows it both ways. Invented photos, no network."""
import sqlite3
from pathlib import Path
import numpy as np
import pytest
from PySide6.QtGui import QFontDatabase, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
from helpers.media import make_photo, tree_hashes
from helpers.videos import make_video
from shottag import commit, exif, journal as J, moves, people, proposals as P, tools, writer
from test_scores import no_network      # noqa: F401
from test_shell import start            # noqa: F401
from test_virtual_folders import said, win    # noqa: F401


@pytest.fixture(autouse=True)
def segoe(qapp_instance):
    for f in ("segoeui", "segoeuib", "seguisb"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")


def yes(_dlg):
    return True


@pytest.fixture
def applied(win, tmp_path):  # noqa: F811
    """One Apply: the lake album moved, one of its photos a favourite, one photo to the bin."""
    w = win()
    w.before = tree_hashes(w.cam)
    page = w.page
    page.open(w.session.folders()[1].key)
    page.use()
    page.select(w.p("lake0"))
    page.favourite()
    w.session.bin([w.p("dark")])
    page._changed()
    w.write_accepted(confirm=yes)
    w.go(w.JOURNAL)
    w.log = w.journal_page
    w.log.ask = lambda title, text: w.asked.append(text) or True
    w.asked = []
    w.album = tmp_path / "Pictures" / "2024" / "2024-05-12 - Lake week"
    return w


# --- one line for one Apply

def test_one_apply_is_one_line(applied):
    w = applied
    assert len(w.log.rows) == 1
    run = w.log.rows[0]
    assert (run["moved"], run["written"], run["binned"]) == (4, 4, 1) and [b["mode"] for b in run["parts"]] == ["move", "infile", "delete"]
    said = " ".join(w.log.line(run))
    assert "4 files moved" in said and "4 written" in said and "1 to the Recycle Bin" in said


def test_one_undo_takes_back_the_details_then_the_moves(applied):
    w = applied
    w.log.undo_button.click()
    assert len(w.asked) == 1 and "Recycle Bin" in w.asked[0]                  # said before: a deleted file is not brought back here
    after = {k: v for k, v in tree_hashes(w.cam).items() if not k.startswith(".shottag")}
    assert after == {k: v for k, v in w.before.items() if k != "dark.jpg"}
    assert not w.album.exists()
    run = w.log.rows[0]
    assert run["undone"] == "all" and not w.log.undo_button.isEnabled()
    assert w.stack.currentIndex() == w.JOURNAL and "back" in w.status.text()
    assert {i.path.stem for i in w.items} >= {"lake0", "lake1", "lake2", "lake3"}      # the open folder has them again
    assert not w.staged_count()                                                  # and nothing is staged by itself


def test_a_no_undoes_nothing(applied):
    w = applied
    w.log.ask = lambda *a: False
    here = tree_hashes(w.album)
    w.log.undo_button.click()
    assert tree_hashes(w.album) == here and w.log.rows[0]["undone"] == ""


def test_a_file_changed_since_is_left_alone_and_named(applied):
    w = applied
    changed = w.album / "lake1.jpg"
    make_photo(changed, w=70, h=50, seed=77)
    mine = tools.sha256(changed)
    told = []
    w.log.tell = lambda title, text, details="": told.append(text + details)
    w.log.undo_button.click()
    assert tools.sha256(changed) == mine and changed.exists()
    assert len(told) == 1 and told[0].count("lake1.jpg") == 1
    assert w.log.rows[0]["undone"] == "part" and w.log.undo_button.isEnabled()
    assert (w.cam / "lake0.jpg").exists() and (w.cam / "lake2.jpg").exists()


def test_a_newer_change_to_the_same_files_is_said_before(applied):
    w = applied
    et = exif.ExifTool()
    p = w.album / "lake2.jpg"
    from shottag import scan
    it = scan.read_items([p], w.album, et)[0]
    writer.apply(writer.plan([P.Proposal(str(p), P.KEYWORDS, ["Canoe"], status="accepted")], {str(p): it}, "infile"), w.journal(), et, w.album)
    et.close()
    w.log.reload()
    w.log.select(w.log.rows[1])
    assert "again later" in w.log.later.text() and "1 " in w.log.later.text()


def test_every_file_can_be_read_in_a_table(applied):
    w = applied
    rows = w.journal().files(w.log.rows[0])
    assert ("lake0.jpg", "Folder", "Dump", "2024-05-12 - Lake week") in [r[:4] for r in rows]
    assert ("dark.jpg", "Recycle Bin", "Dump", "Windows Recycle Bin") in [r[:4] for r in rows]
    assert any(r[0] == "lake0.jpg" and r[1] == "Marks" and "Favourite" in r[3] for r in rows)


def test_lines_of_older_versions_stay_and_can_be_undone(applied, tmp_path):
    w = applied
    f = make_photo(tmp_path / "Old" / "o.jpg", seed=5)
    was = tools.sha256(f)
    b = moves.apply(moves.plan_moves([f], tmp_path / "Older"), w.journal(), tmp_path / "Old")
    w.journal().db.execute("UPDATE batches SET run=NULL WHERE id=?", (b,))
    w.log.reload()
    assert len(w.log.rows) == 2 and w.log.rows[0]["moved"] == 1
    w.log.select(w.log.rows[0])
    w.log.undo_button.click()
    assert tools.sha256(f) == was


def test_only_deleted_files_have_nothing_to_undo_here(win):  # noqa: F811
    w = win()
    w.session.bin([w.p("dark")])
    w.page._changed()
    w.write_accepted(confirm=yes)
    w.go(w.JOURNAL)
    page = w.journal_page
    assert not page.undo_button.isEnabled() and "Recycle Bin" in page.can.text()


def test_an_empty_journal_says_why(start):  # noqa: F811
    w = start()
    w.go(w.JOURNAL)
    assert not w.journal_page.rows and "Apply" in w.journal_page.empty.text()


def test_stop_in_the_middle_of_an_undo_keeps_the_rest_undoable(applied):
    w = applied
    run, n = w.log.rows[0], [0]

    def stop():
        n[0] += 1
        return n[0] > 2
    out = commit.undo(run, w.journal(), cancelled=stop)
    assert out.stopped and w.journal().runs()[0]["undone"] == "part"
    out = commit.undo(w.journal().runs()[0], w.journal())
    assert not out.stopped and w.journal().runs()[0]["undone"] == "all"
    after = {k: v for k, v in tree_hashes(w.cam).items() if not k.startswith(".shottag")}
    assert after == {k: v for k, v in w.before.items() if k != "dark.jpg"}


def test_the_keys_of_the_journal_change_nothing(applied):
    w = applied
    here = tree_hashes(w.album)
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    for k in ("Delete", "A", "R", "F", "Shift+A", "Ctrl+Z"):
        QTest.keySequence(w.log.grid, QKeySequence(k))
    assert tree_hashes(w.album) == here and not w.asked and not w.staged_count()


# --- what is known of a photo follows it

def face(idx, path, name=None):
    e = np.zeros(512, np.float32)
    e[1] = 1
    f = idx.db.execute("INSERT INTO faces (path,stamp,x,y,w,h,score,emb,name,img_w,img_h) VALUES (?,?,.5,.5,.2,.2,.9,?,?,90,60)",
                       (str(path), people.stamp(path), e.tobytes(), name)).lastrowid
    idx.db.execute("INSERT OR REPLACE INTO done VALUES (?,?,1)", (str(path), people.stamp(path)))
    return f


def test_faces_search_and_answers_follow_a_moved_photo_there_and_back(win, tmp_path):  # noqa: F811
    w = win()
    idx, old = w.face_index(), w.p("lake1")
    f = face(idx, old, "Odile")
    w.answers.put(old, dict(look=1, score=said(70), description="A red canoe", words=["Canoe"], ideas=[], text=""))
    w.search_index().look(w.item_at(old), dict(description="A red canoe", text="", words=["Canoe"]))
    w.page.open(w.session.folders()[1].key)
    w.page.use()
    w.write_accepted(confirm=yes)
    new = str(tmp_path / "Pictures" / "2024" / "2024-05-12 - Lake week" / "lake1.jpg")
    assert [m["path"] for m in idx.all()[0] if m["id"] == f] == [new]
    assert not idx.needs(new)                                   # the picture is the same: its faces are not read again
    assert w.answers.get(new)["description"] == "A red canoe" and w.answers.get(old) is None
    assert [r["path"] for r in w.search_index().find("canoe")[0]] == [new]
    w.go(w.JOURNAL)
    w.journal_page.ask = lambda *a: True
    w.journal_page.undo()
    assert [m["path"] for m in idx.all()[0] if m["id"] == f] == [old]
    assert w.answers.get(old)["description"] == "A red canoe"
    assert [r["path"] for r in w.search_index().find("canoe")[0]] == [old]


def test_two_photos_that_change_places_keep_their_own_faces(tmp_path):
    idx = people.FaceIndex()
    a, b = make_photo(tmp_path / "a.jpg", seed=1), make_photo(tmp_path / "b.jpg", seed=2)
    fa, fb, ghost = face(idx, a, "Odile"), face(idx, b, "Jan"), face(idx, make_photo(tmp_path / "c.jpg", seed=3), "Marthe")
    idx.not_this_person([ghost], "Jan")
    idx.moved({str(a): str(b), str(b): str(tmp_path / "c.jpg")})
    at = {m["id"]: (Path(m["path"]).name, m["name"]) for m in idx.all()[0]}
    assert at == {fa: ("b.jpg", "Odile"), fb: ("c.jpg", "Jan")}        # c.jpg held another photo before: its faces go
    assert ghost not in idx.rejected()
    idx.close()


def test_a_confirmed_face_is_named_and_not_read_again_after_writing(win):  # noqa: F811
    w = win()
    idx = w.face_index()
    face(idx, w.p("road"), "Odile")
    f = face(idx, w.p("cat"))
    w.update_people()
    for p in w.proposals:
        p.status = "accepted" if p.field == P.REGIONS and p.path == w.p("cat") else "rejected"
    w.write_accepted(confirm=yes)
    assert {m["id"]: m["name"] for m in idx.all()[0]}[f] == "Odile" and not idx.needs(w.p("cat"))


# --- the size of the journal

def big_video(tmp_path):
    """A clip whose picture data comes before its tags, as an action camera writes it: ExifTool puts it after them."""
    return make_video(tmp_path / "Clips" / "clip.mp4", seconds=20, extra=("-crf", "0"))


def write_date(j, video, how="infile"):
    from shottag import scan
    with exif.ExifTool() as et:
        it = scan.read_items([video], video.parent, et)[0]
        props = [P.Proposal(str(video), P.DATE, "2024:05:12 10:00:00", it.date, status="accepted")]
        plans = writer.plan(props, {str(video): it}, how)
        batch = writer.apply(plans, j, et, video.parent)
    assert plans[0].message.startswith("Written"), plans[0].message
    return batch


def kept(j):
    return j.db.execute("SELECT SUM(length(patch)) FROM entries").fetchone()[0]


def test_a_video_whose_data_only_moved_takes_little_room_and_comes_back(tmp_path):
    v, j = big_video(tmp_path), J.Journal()
    size, before = v.stat().st_size, tools.sha256(v)
    assert size > 1_500_000
    b = write_date(j, v)
    assert kept(j) < size / 20
    assert [m for _p, m in writer.undo(b, j)] == ["Restored."] and tools.sha256(v) == before
    j.close()


def test_a_journal_of_an_older_version_is_made_smaller_and_still_undoes(tmp_path, monkeypatch):
    v, j = big_video(tmp_path), J.Journal()
    size, before = v.stat().st_size, tools.sha256(v)
    with monkeypatch.context() as m:
        m.setattr(writer, "moved_parts", lambda *a: None)        # as 0.6.2 wrote it: the whole clip in the journal
        b = write_date(j, v)
    copy = J.copy_path(v.parent)
    assert kept(j) > size / 2 and j.path.stat().st_size > size / 2 and copy.stat().st_size > size / 2
    now = tools.sha256(v)
    was, left = writer.shrink(j, least=1_000_000)
    assert was > size / 2 and left == 0
    assert kept(j) < size / 20 and j.path.stat().st_size < size / 5 and copy.stat().st_size < size / 5
    assert tools.sha256(v) == now                               # only the journal changed
    assert [m for _p, m in writer.undo(b, j)] == ["Restored."] and tools.sha256(v) == before
    j.close()


def test_a_video_changed_since_keeps_its_whole_entry(tmp_path, monkeypatch):
    v, j = big_video(tmp_path), J.Journal()
    with monkeypatch.context() as m:
        m.setattr(writer, "moved_parts", lambda *a: None)
        write_date(j, v)
    n = kept(j)
    v.write_bytes(v.read_bytes() + b"\0\0\0\x08free")
    assert writer.shrink(j, least=1_000_000)[1] == 1 and kept(j) == n
    j.close()


def test_the_copy_beside_the_photos_is_only_brought_up_to_date(tmp_path):
    """It used to be written whole again after every Apply."""
    j, lib = J.Journal(), tmp_path / "Lib"
    f = [make_photo(lib / f"{i}.jpg", seed=i) for i in range(2)]
    first = moves.apply(moves.plan_moves([f[0]], lib / "a"), j, lib)
    copy = sqlite3.connect(J.copy_path(lib))
    ids = lambda: [r[0] for r in copy.execute("SELECT id FROM moves ORDER BY id")]
    copy.execute("UPDATE moves SET message='mine'")
    copy.commit()
    moves.apply(moves.plan_moves([f[1]], lib / "a"), j, lib)
    assert len(ids()) == 2 and copy.execute("SELECT message FROM moves ORDER BY id").fetchone()[0] == "mine"
    moves.undo(first, j)
    assert copy.execute("SELECT COUNT(*) FROM moves WHERE undone IS NOT NULL").fetchone()[0] == 1
    copy.close()
    j.close()


def test_the_journal_fits_a_small_window(applied):
    w = applied
    for h in (800, 720):
        w.resize(1280, h)
        QApplication.processEvents()
        for b in w.log.findChildren(QPushButton):
            if b.isVisibleTo(w):
                r = b.rect().translated(b.mapTo(w, b.rect().topLeft()))
                assert w.rect().contains(r) and b.sizeHint().width() <= b.width(), b.text()
    im = w.log.grid.viewport().grab(w.log.grid.visualItemRect(w.log.grid.item(0))).toImage()
    assert len({im.pixel(x, y) for x in range(0, im.width(), 3) for y in range(0, im.height(), 3)}) > 5
