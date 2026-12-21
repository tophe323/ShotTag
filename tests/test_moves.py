"""Moving pictures into albums, and deleting the ones you choose: nothing lost, nothing
overwritten, nothing changed; every move journaled and undone exactly; deleting only after a
yes, and only into the Recycle Bin. Invented files only."""
import os
from pathlib import Path
import pytest
from helpers.media import make_photo, sha256, tree_hashes
from shottag import journal, moves


def pictures(root):
    """Every file under root except ShotTag's own journal files."""
    return {k: v for k, v in tree_hashes(root).items() if not k.startswith(("appdata", "Pictures\\.shottag"))
            and "\\.shottag\\" not in k}


def camera(tmp_path, n=6):
    src = tmp_path / "Camera"
    files = [make_photo(src / f"2024-11-05 19.5{i}.0{i}.jpg", seed=i) for i in range(n)]
    (src / (files[0].name + ".xmp")).write_text("<x:xmpmeta/>", encoding="utf-8")      # a sidecar travels along
    return src, files


def test_move_into_an_album_and_undo(tmp_path):
    src, files = camera(tmp_path)
    album = tmp_path / "Pictures" / "2024" / "2024-11-05 au 07 - Weekend"
    before = pictures(tmp_path)
    contents = sorted(sha256(f) for f in files)
    plan = moves.plan_moves(files, album)
    assert [m.dst.parent for m in plan] == [album] * (len(files) + 1)     # the sidecar too
    assert all(f.exists() for f in files)                          # the dry run touched nothing
    assert pictures(tmp_path) == before
    j = journal.Journal()
    batch = moves.apply(plan, j, root=tmp_path / "Pictures")
    assert not any(f.exists() for f in files)
    assert sorted(sha256(p) for p in album.glob("*.jpg")) == contents          # nothing lost, nothing changed
    assert (album / (files[0].name + ".xmp")).is_file()
    rows = j.moves(batch)
    assert len(rows) == len(files) + 1 and all(r["status"] == "moved" for r in rows)
    results = moves.undo(batch, j)
    assert all(m == "Restored." for _p, m in results), results
    assert pictures(tmp_path) == before
    assert not album.exists() or not any(album.iterdir())


def test_never_overwrite_an_existing_file(tmp_path):
    src, files = camera(tmp_path, 2)
    album = tmp_path / "Album"
    album.mkdir()
    other = make_photo(album / files[0].name, seed=99)               # same name, other picture
    other_hash = sha256(other)
    twin = album / files[1].name
    twin.write_bytes(files[1].read_bytes())                          # the very same picture already there
    plan = moves.plan_moves(files, album)
    by = {m.src: m for m in plan}
    assert by[files[0]].dst.name == files[0].stem + " (2)" + files[0].suffix
    assert by[files[1]].action == "already_there"
    moves.apply(plan, journal.Journal(), root=tmp_path)
    assert sha256(other) == other_hash                               # untouched
    assert files[1].exists()                                         # a duplicate is left where it was
    assert sha256(album / (files[0].stem + " (2)" + files[0].suffix))


def test_a_move_to_another_drive_is_copied_checked_then_removed(tmp_path, monkeypatch):
    src, files = camera(tmp_path, 3)
    album = tmp_path / "Other drive" / "Album"
    monkeypatch.setattr(moves, "same_drive", lambda a, b: False)
    contents = {f.name: sha256(f) for f in files}
    j = journal.Journal()
    batch = moves.apply(moves.plan_moves(files, album), j, root=tmp_path)
    assert {p.name: sha256(p) for p in album.glob("*.jpg")} == contents
    assert all(r["sha256"] for r in j.moves(batch) if r["src"].endswith(".jpg"))
    assert all(m == "Restored." for _p, m in moves.undo(batch, j))
    assert {f.name: sha256(f) for f in files} == contents


def test_a_bad_copy_keeps_the_original(tmp_path, monkeypatch):
    src, files = camera(tmp_path, 2)
    album = tmp_path / "Other drive" / "Album"
    monkeypatch.setattr(moves, "same_drive", lambda a, b: False)
    real = moves._copy

    def damaged(a, b):
        real(a, b)
        with open(b, "r+b") as f:
            f.seek(200)
            f.write(b"\x00")
    monkeypatch.setattr(moves, "_copy", damaged)
    before = tree_hashes(src)
    j = journal.Journal()
    batch = moves.apply(moves.plan_moves(files, album), j, root=tmp_path)
    assert tree_hashes(src) == before                                # originals still there, unchanged
    assert not list(album.glob("*.jpg"))                            # no damaged copy left behind
    assert all(r["status"] == "failed" for r in j.moves(batch))


def test_nothing_is_deleted_without_a_yes(tmp_path, monkeypatch):
    src, files = camera(tmp_path, 3)
    sent = []
    def fake_bin(paths):              # stands for the Recycle Bin: the file leaves its folder
        sent.extend(paths)
        for p in paths:
            Path(p).unlink()
        return True
    monkeypatch.setattr(moves, "_recycle", fake_bin)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda path: True)
    j = journal.Journal()
    assert moves.delete(files, j, confirm=lambda text: False) is None
    assert sent == [] and all(f.exists() for f in files)
    batch = moves.delete(files, j, confirm=lambda text: "Recycle Bin" in text)
    assert sorted(map(str, sent)) == sorted(map(str, files))
    assert [r["status"] for r in j.moves(batch)] == ["recycled"] * 3


def test_no_recycle_bin_means_no_delete(tmp_path, monkeypatch):
    src, files = camera(tmp_path, 2)
    monkeypatch.setattr(moves, "has_recycle_bin", lambda path: False)
    monkeypatch.setattr(moves, "_recycle", lambda paths: pytest.fail("must not delete"))
    asked = []
    j = journal.Journal()
    batch = moves.delete(files, j, confirm=lambda text: asked.append(text) or True)
    assert all(f.exists() for f in files)
    assert [r["status"] for r in j.moves(batch)] == ["no_recycle_bin"] * 2
    assert "no Recycle Bin" in asked[0]


def test_the_real_recycle_bin_receives_a_file(tmp_path):
    """One real call: the file leaves its folder and Windows says it went to the Recycle Bin."""
    f = tmp_path / "shottag-recycle-check.txt"
    f.write_text("ShotTag test file, safe to delete", encoding="utf-8")
    assert moves.has_recycle_bin(f)
    assert moves._recycle([f]) and not f.exists()
