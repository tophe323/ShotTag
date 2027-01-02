"""0.7, People in three views: name new faces, confirm matches, known faces. Only the open folder is asked about, a name
you give is staged and never written before Apply, and every answer can be taken back. Invented fingerprints and names."""
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from helpers.media import exiftool_json, make_photo, tree_hashes
from shottag import people, proposals as P
from test_face_choices import JAN, ODILE, PASSER, turn
from test_face_review import add, near
from test_shell import start  # noqa: F401


@pytest.fixture(autouse=True)
def segoe(qapp_instance):
    """The app's own font, which the tests do not load: without it every button is too wide."""
    for f in ("segoeui", "segoeuib", "seguisb"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")


@pytest.fixture
def win(start, tmp_path):  # noqa: F811
    """Odile named once and seen on two more photos; a passer-by twice, Jan on three. One more Jan in another folder."""
    lib, away = tmp_path / "Album", tmp_path / "Other"
    for i in range(8):
        make_photo(lib / f"p{i}.jpg", w=90, h=60, date=f"2024:05:12 10:0{i}:00", color=(60 + 9 * i, 130, 140))
    make_photo(away / "far.jpg", seed=20)
    w = start()
    idx = w.face_index()
    p = lambda i: lib / f"p{i}.jpg"
    w.ids = dict(odile=add(idx, p(0), near(ODILE), "Odile"), again=[add(idx, p(i), near(ODILE, k)) for i, k in ((1, .2), (2, .9))],
                 passer=[add(idx, p(i), near(PASSER)) for i in (3, 4)], jan=[add(idx, p(i), near(JAN)) for i in (5, 6, 7)],
                 far=add(idx, away / "far.jpg", near(JAN)))
    idx.db.executemany("INSERT INTO done VALUES (?,?,1)", [(str(p(i)), people.stamp(p(i))) for i in range(8)])
    w.load_folder(lib, show_progress=False)
    w.lib, w.away = lib, away
    w.go(w.NAME)
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    w.names, w.confirm, w.known = w.name_page, w.pages[2], w.known_page
    return w


def press(page, *keys):
    for k in keys:
        QTest.keySequence(page.grid, QKeySequence(k))
        QApplication.processEvents()


def ids(rows):
    return [{f["id"] for f in g} for g in rows]


def regions(w):
    return {(Path(p.path).stem, p.person): p.status for p in w.proposals if p.field == P.REGIONS}


# --- name new faces

def test_only_the_faces_of_this_folder_most_frequent_first(win):
    assert ids(win.names.rows) == [set(win.ids["jan"]), set(win.ids["passer"])]
    assert win.tab_texts() == ["Name new faces 2", "Confirm matches 3", "Known faces 1"]
    assert win.names.said(win.names.rows[0]) == "3 photos"


def test_enter_saves_the_name_and_stages_only_those_faces(win):
    before, n = tree_hashes(win.lib), win.names
    n.who.setFocus()
    QTest.keyClicks(n.who, "Jan")
    QTest.keyClick(n.who, Qt.Key_Return)
    assert regions(win) == {("p0", "Odile"): "pending", ("p1", "Odile"): "pending", ("p2", "Odile"): "pending",
                            ("p5", "Jan"): "accepted", ("p6", "Jan"): "accepted", ("p7", "Jan"): "accepted"}
    assert win.staged_count() == 3 and tree_hashes(win.lib) == before
    assert ids(n.rows) == [set(win.ids["passer"])] and not n.who.text()
    named = {m["id"] for m in win.face_index().all()[0] if m["name"] == "Jan"}
    assert named == set(win.ids["jan"])                          # the other folder is not decided for you


def test_letters_typed_in_the_name_decide_nothing(win):
    n = win.names
    n.who.setFocus()
    QTest.keyClicks(n.who, "Ian Rand")
    assert n.who.text() == "Ian Rand" and not win.face_index().ignored() and len(n.rows) == 2


def test_a_face_left_out_is_not_that_person(win):
    n, out = win.names, win.ids["jan"][1]
    n.toggle_face(out)
    n.save_name("Jan")
    meta = {m["id"]: m["name"] for m in win.face_index().all()[0]}
    assert meta[out] is None and meta[win.ids["jan"][0]] == "Jan"
    assert "Jan" in win.face_index().rejected()[out] and ("p6", "Jan") not in regions(win)
    assert {out} in ids(n.rows)


def test_one_spelling_per_person_and_known_names_are_offered(win):
    n = win.names
    c = n.who.completer()
    c.setCompletionPrefix("dil")
    assert c.completionCount() == 1 and c.currentCompletion() == "Odile"
    n.who.setText(" odile ")
    n.save_button.click()
    assert win.face_index().names() == ["Odile"]


def test_an_empty_name_asks_for_one(win):
    win.names.save_button.click()
    assert win.face_index().names() == ["Odile"] and "name" in win.status.text()


def test_ignore_see_them_and_take_them_back(win):
    n = win.names
    n.select(n.rows[1])
    press(n, "I")
    assert win.face_index().ignored() == set(win.ids["passer"]) and ids(n.rows) == [set(win.ids["jan"])]
    assert "(1)" in n.ignored_button.text()
    n.ignored_button.click()
    assert ids(n.rows) == [set(win.ids["passer"])] and n.ignore_button.text() == "Stop ignoring"
    n.ignore_button.click()
    assert not win.face_index().ignored()
    n.ignored_button.click()
    assert len(n.rows) == 2


def test_two_rows_can_be_one_person(win):
    n = win.names
    n.grid.selectAll()
    n.save_name("Jan")
    assert {m["id"] for m in win.face_index().all()[0] if m["name"] == "Jan"} == {*win.ids["jan"], *win.ids["passer"]}


def test_undo_takes_back_a_name_an_ignore_and_a_rejection(win):
    idx, n = win.face_index(), win.names
    start_ = idx.answers()
    n.save_name("Jan")
    press(n, "I")
    win.go(3)
    press(win.confirm, "R")
    assert idx.answers() != start_
    for _ in range(3):
        press(win.confirm, "Ctrl+Z")
    assert idx.answers() == start_ and set(regions(win).values()) == {"pending"}
    assert not any(who == "Jan" for _p, who in regions(win))


def test_without_a_face_search_the_page_offers_one(win):
    win.face_index().db.execute("DELETE FROM done")
    win.face_index().db.execute("DELETE FROM faces")
    win.count_faces()
    win.update_people()
    win.go(win.NAME)
    n = win.names
    assert n.empty.isVisible() and n.find_button.isVisible() and "this PC" in n.empty.text()


# --- confirm matches

def test_matches_by_person_best_first(win):
    win.go(3)
    c = win.confirm
    assert [f.name for f in c.people.folders] == ["Odile"] and c.head.whole == "Is this Odile?"
    scores = [p.why_args["score"] for p in c.rows]
    assert scores == sorted(scores, reverse=True) and scores[0] == 100
    c.order.choose("weakest")
    assert [p.why_args["score"] for p in c.rows] == sorted(scores)


def test_reject_means_not_them_from_now_on(win):
    win.go(3)
    c, face = win.confirm, win.ids["again"][0]
    p = next(p for p in c.rows if p.face == face)
    c.select(p)
    press(c, "R")
    assert p.status == "rejected" and "Odile" in win.face_index().rejected()[face]
    win.go(win.NAME)
    assert {face} in ids(win.names.rows)                         # back among the faces to name
    win.update_people()
    assert ("p1", "Odile") not in regions(win)


def test_someone_else_gives_the_right_name_at_once(win):
    win.go(3)
    c, face = win.confirm, win.ids["again"][0]
    c.select(next(p for p in c.rows if p.face == face))
    c.ask_who = lambda title, without: "Marthe"
    c.someone_else()
    meta = {m["id"]: m["name"] for m in win.face_index().all()[0]}
    assert meta[face] == "Marthe" and regions(win)[("p1", "Marthe")] == "accepted" and ("p1", "Odile") not in regions(win)


def test_accept_all_asks_with_the_count_then_goes_to_the_next_person(win):
    win.face_index().name([win.ids["passer"][0]], "Zoe")
    win.update_people()
    win.go(3)
    c, asked = win.confirm, []
    assert c.person == "Odile"
    c.ask = lambda title, text: asked.append(text) or True
    press(c, "Shift+A")
    assert "3" in asked[0] and "Odile" in asked[0]
    assert {s for (_p, who), s in regions(win).items() if who == "Odile"} == {"accepted"} and c.person == "Zoe"


def test_the_face_has_a_box_and_the_photo_can_be_zoomed(win):
    win.go(3)
    c = win.confirm
    img = c.picture.pixmap.toImage()
    W, H = img.width(), img.height()
    red = lambda x, y: QColor(img.pixel(x, y)).red() > 180 and QColor(img.pixel(x, y)).green() < 90
    left = int(.5 * W - .2 * W * 1.25 / 2)
    assert any(red(x, H // 2) for x in range(left - 3, left + 4)) and not red(int(.1 * W), int(.1 * H))
    turn(c.picture, 120)
    assert c.picture.zoom > 1


def test_faces_come_in_three_sizes_and_the_choice_is_kept(win):
    from shottag import settings
    win.go(3)
    c, wide = win.confirm, []
    for _ in range(3):
        wide.append(c.grid.gridSize().width())
        c.bigger.click()
    assert wide[0] < wide[1] < wide[2] and settings.load()["faces_zoom"] == 400
    turn(c.grid.viewport(), -120, Qt.ControlModifier)
    assert settings.load()["faces_zoom"] == 200
    win.go(win.KNOWN)
    QApplication.processEvents()
    assert win.known.grid.gridSize().width() == c.grid.gridSize().width()


def test_delete_and_the_other_keys_never_bin(win):
    for i, page in ((win.NAME, win.names), (3, win.confirm), (win.KNOWN, win.known)):
        win.go(i)
        page.ask = lambda *a: True
        page.ask_who = lambda *a: ""
        page.ask_name = lambda *a: ""
        for k in [chr(x) for x in range(ord("A"), ord("Z") + 1)] + ["Shift+A", "Shift+R", "F2", "Delete"]:
            press(page, k)
            assert not win.session.bins(), k
        assert "Delete" in win.status.text() and "R" in win.status.text()


# --- known faces

def known(win, name="Odile"):
    win.go(win.KNOWN)
    win.known.open(name)
    return win.known


def test_known_faces_count_photos_and_find_a_name(win):
    win.face_index().name(win.ids["jan"], "Jan")
    k = known(win)
    assert [(f.name, f.count) for f in k.people.folders] == [("Jan", 4), ("Odile", 3)]     # from every folder
    k.find.setText("od")
    assert [f.name for f in k.people.folders] == ["Odile"] and k.person == "Odile"
    k.find.setText("zzz")
    assert not k.rows and k.empty.isVisible()


def test_not_them_and_ignore_on_a_known_face(win):
    k, idx = known(win), win.face_index()
    first, second = win.ids["again"]
    k.select(next(f for f in k.rows if f["id"] == first))
    assert k.reject_button.text() == "Not Odile"
    press(k, "R")
    assert "Odile" in idx.rejected()[first] and first not in {f["id"] for f in k.rows}
    k.select(next(f for f in k.rows if f["id"] == second))
    press(k, "I")
    assert second in idx.ignored() and [f["id"] for f in k.rows] == [win.ids["odile"]]


def test_rename_and_undo(win):
    k = known(win)
    k.ask_name = lambda now: "Odile Martin"
    press(k, "F2")
    assert win.face_index().names() == ["Odile Martin"] and k.person == "Odile Martin"
    press(k, "Ctrl+Z")
    assert win.face_index().names() == ["Odile"]


def test_merge_asks_then_joins_two_people(win):
    idx, asked = win.face_index(), []
    idx.name(win.ids["jan"], "Odil")
    k = known(win, "Odil")
    k.ask_who = lambda title, without: "Odile"
    k.ask = lambda title, text: asked.append(text) or False
    k.merge()
    assert "Odil" in asked[0] and idx.names() == ["Odil", "Odile"]
    k.ask = lambda title, text: True
    k.merge()
    assert idx.names() == ["Odile"] and k.person == "Odile"
    assert not any("Odile" in no for no in idx.rejected().values())


def test_renaming_replaces_the_name_in_the_photo_and_undo_brings_it_back(win):
    """Without this the photo would hold both names."""
    from shottag import writer
    photo = win.lib / "p0.jpg"
    keys = ("XMP-iptcExt:PersonInImage", "XMP-dc:Subject")
    who = lambda: exiftool_json(photo, *keys)
    p = next(p for p in win.proposals if p.path == str(photo) and p.field == P.REGIONS)
    p.status = "accepted"
    win.write_accepted(confirm=lambda d: True)
    first = who()
    assert first["PersonInImage"] in ("Odile", ["Odile"])
    k = known(win)
    k.ask_name = lambda now: "Odile Martin"
    k.rename()
    p = next(p for p in win.proposals if p.path == str(photo) and p.field == P.REGIONS and p.status == "pending")
    assert p.person == "Odile Martin" and p.why_args["was"] == "Odile"
    p.status = "accepted"
    win.write_accepted(confirm=lambda d: True)
    now = who()
    assert now["PersonInImage"] in ("Odile Martin", ["Odile Martin"]) and now["Subject"] in ("Odile Martin", ["Odile Martin"])
    names = [r["Name"] for r in exiftool_json(photo, "RegionInfo")["RegionInfo"]["RegionList"]]
    assert names == ["Odile Martin"]
    writer.undo(win.journal().batches()[0]["id"], win.journal())
    assert who() == first


def test_renaming_is_kept_when_the_photo_is_read_again(tmp_path):
    from test_face_choices import Model
    from shottag.scan import Item
    f = make_photo(tmp_path / "a.jpg")
    idx, e = people.FaceIndex(), near(ODILE)
    add(idx, f, e, "Odile")
    idx.rename("Odile", "Odile Martin")
    it = Item(f, (), "photo", width=64, height=48, regions=[dict(name="Odile", x=.5, y=.5, w=.2, h=.2)])
    idx.index([it], Model([e]))                                  # the file still says Odile
    assert idx.names() == ["Odile Martin"]
    idx.rename("Odile Martin", "Odile")                          # and back
    idx.db.execute("DELETE FROM done")
    idx.index([it], Model([e]))
    assert idx.names() == ["Odile"]
    idx.close()


def test_counts_and_faces_agree(win):
    idx = win.face_index()
    for name, (sure, like) in idx.counts().items():
        found = idx.faces_of(name)
        assert sure == len({f["path"] for f in found if f["named"]})
        assert sure + like == len({f["path"] for f in found})


def test_known_faces_need_no_folder_and_say_when_empty(start):  # noqa: F811
    w = start()
    w.go(w.KNOWN)
    k = w.known_page
    assert k.empty.isVisible() and not k.grid.isVisible() and "Nobody" in k.empty.text()


def test_people_opens_where_there_is_something_to_do(win):
    win.open_row("people")
    assert win.stack.currentIndex() == win.NAME
    win.face_index().ignore([*win.ids["jan"], *win.ids["passer"]])
    win.update_people()
    win.open_row("people")
    assert win.stack.currentIndex() == 3


def test_the_three_views_fit_a_small_window(win):
    win.resize(1280, 720)
    for i, page in ((win.NAME, win.names), (3, win.confirm), (win.KNOWN, win.known)):
        win.go(i)
        QApplication.processEvents()
        assert (win.width(), win.height()) == (1280, 720)
        for b in page.buttons():
            if b.isVisible():
                r = b.rect().translated(b.mapTo(win, b.rect().topLeft()))
                assert win.rect().contains(r) and b.sizeHint().width() <= b.width(), (i, b.text())


def test_the_faces_are_really_drawn(win):
    for i, lists in ((win.NAME, (win.name_page.grid, win.name_page.all)), (3, (win.pages[2].grid,)), (win.KNOWN, (win.known_page.grid,))):
        win.go(i)
        for _ in range(60):
            QApplication.processEvents()
        for grid in lists:
            first = grid.visualItemRect(grid.item(0))
            assert first.size() == grid.gridSize(), i
            im = grid.viewport().grab(first).toImage()
            assert len({im.pixel(x, y) for x in range(0, im.width(), 2) for y in range(0, im.height(), 2)}) > 5, i


# --- 0.8: names that are probably wrong, and the limit

def test_names_to_check_lists_the_odd_ones_and_only_you_change_them(win):
    idx = win.face_index()
    more = [add(idx, win.lib / "p0.jpg", near(ODILE, .1 * k)) for k in range(6)]
    idx.name(more, "Odile")
    cats = [add(idx, win.lib / "p3.jpg", near(PASSER, .1)), add(idx, win.lib / "p4.jpg", near(PASSER, .2))]
    idx.name(cats, "Odile")
    k = known(win)
    assert k.people.folders[0].name == "Names to check" and k.people.folders[0].count == 2 and k.person == "Odile"
    k.open(k.people.folders[0].key)
    assert {f["id"] for f in k.rows} == set(cats) and {k.text_of(f) for f in k.rows} == {"Odile"}
    assert not k.rename_button.isVisible() and k.right_button.isVisible() and k.reject_button.text() == "Not Odile"
    k.select(next(f for f in k.rows if f["id"] == cats[0]))
    press(k, "R")
    assert "Odile" in idx.rejected()[cats[0]] and [f["id"] for f in k.rows] == [cats[1]]
    k.select(k.rows[0])
    k.right_button.click()
    assert idx.odd() == [] and k.person == "Odile" and k.people.folders[0].name == "Odile"
    assert cats[1] in {f["id"] for f in idx.faces_of("Odile") if f["named"]} and not k.right_button.isVisible()
    press(k, "Ctrl+Z")
    assert [f["id"] for f in idx.odd()] == [cats[1]]


def test_the_limit_in_settings_counts_at_once(win):
    win.go(3)
    idx, matches = win.face_index(), [p for p in win.confirm.rows if p.why == "face"]
    assert idx.limit == .8 and matches and all(p.why_args["score"] >= 80 for p in matches)
    chances = {i: v[1] for i, v in idx.match().items()}
    win.settings_page.open_tab("faces")
    win.settings_page.sure.choose(95)
    assert idx.limit == .95 and win.settings["face_chance"] == 95
    win.go(3)
    assert {p.face for p in win.confirm.rows if p.why == "face"} == {i for i in win.ids["again"] if chances[i] >= .95}
