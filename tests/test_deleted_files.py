"""Files deleted, moved or locked while ShotTag works: they are skipped, the rest is written, and the
window never stays stuck. Also: writing can be stopped, and answers paid for are kept."""
import json
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from helpers.media import exiftool_json, make_photo
from shottag import answers, proposals as P, scan, writer
from test_photos_page import analyse, photo, seen, window  # noqa: F401
from test_scores import no_network  # noqa: F401


def plans_for(paths, root):
    from shottag import exif
    with exif.ExifTool() as et:
        items = {str(i.path): i for i in scan.read_items(paths, root, et)}
    props = [P.Proposal(str(p), P.WORDS, ["phare"], [], status="accepted") for p in paths]
    return writer.plan(props, items, writer.INFILE), props


def test_a_file_deleted_before_its_turn_is_skipped_and_the_rest_written(tmp_path):
    paths = [make_photo(tmp_path / f"p{i}.jpg", date="2024:11:05 10:00:00", seed=i) for i in range(3)]
    plans, props = plans_for(paths, tmp_path)
    Path(paths[1]).unlink()
    writer.apply(plans)
    assert [p.status for p in props] == ["written", "failed", "written"]
    assert plans[1].gone and "deleted" in plans[1].message
    assert not list(tmp_path.glob("*.shottag-new*"))


def test_a_file_deleted_in_the_middle_of_its_own_writing(tmp_path, monkeypatch):
    paths = [make_photo(tmp_path / f"p{i}.jpg", seed=i) for i in range(2)]
    plans, props = plans_for(paths, tmp_path)
    real = writer.read_back

    def vanish(et, target, kind):
        if "p0" in str(target):
            Path(paths[0]).unlink(missing_ok=True)
        return real(et, target, kind)
    monkeypatch.setattr(writer, "read_back", vanish)
    writer.apply(plans)
    assert [p.status for p in props] == ["failed", "written"] and plans[0].gone
    assert [f.name for f in tmp_path.glob("p*")] == ["p1.jpg"]          # not brought back, nothing left behind


def test_any_other_trouble_with_one_file_does_not_stop_the_rest(tmp_path, monkeypatch):
    paths = [make_photo(tmp_path / f"p{i}.jpg", seed=i) for i in range(2)]
    plans, props = plans_for(paths, tmp_path)
    real = writer.sha256

    def locked(path):
        if Path(path).name == "p0.jpg":
            raise PermissionError("in use by another program")
        return real(path)
    monkeypatch.setattr(writer, "sha256", locked)
    writer.apply(plans)
    assert [p.status for p in props] == ["failed", "written"] and not plans[0].gone
    assert "in use" in plans[0].message.format(**plans[0].message_args)


def test_the_window_says_so_and_goes_on(window):
    analyse(window)
    page = window.pages[3]
    page.approve_all()
    gone = photo(window, "p1.jpg")
    Path(gone).unlink()
    window.write_accepted(confirm=lambda d: True)
    assert window.isEnabled() and not window.busy
    assert "1 file was deleted or moved" in window.status.text()
    assert gone not in page.shown("all") and gone not in {p.path for p in window.proposals}
    assert exiftool_json(photo(window, "p2.jpg"), "XMP-shottag:Score")


def test_even_a_crash_in_the_writing_closes_the_mask(window, monkeypatch):
    analyse(window)
    window.pages[3].approve_all()
    monkeypatch.setattr(writer, "apply", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    window.write_accepted(confirm=lambda d: True)
    assert not window.busy and "boom" in window.status.text()


def test_writing_can_be_stopped_between_two_files(window, monkeypatch):
    analyse(window)
    page = window.pages[3]
    page.approve_all()
    real = writer._apply_one

    def then_stop(*a, **k):
        real(*a, **k)
        window.busy.cancel()
    monkeypatch.setattr(writer, "_apply_one", then_stop)
    window.write_accepted(confirm=lambda d: True)
    states = [page.state(p) for p in page.shown("all")]
    assert states.count("written") == 1 and states.count("accepted") == 3
    assert "3" in window.status.text()


def test_the_mask_covers_the_window_with_a_big_box(window):
    from shottag.widgets import Busy
    b = Busy("Writing…", "Stop", 0, 200, window)
    b.show()
    b.setValue(50)
    assert b.size() == window.size()
    assert b.card.width() >= 560 and b.card.height() >= 220           # Qt's own box was about 200 x 100
    assert "50" in b.count.text() and "200" in b.count.text()
    b.close()
    assert not b.isVisible()


# --- answers paid for are kept

def test_answers_not_written_yet_come_back_when_the_folder_is_read_again(window):
    analyse(window, words=("plage",), marks=("Wallpaper",))
    page = window.pages[3]
    before = {p: page.score_of(p) for p in page.shown("all")}
    window.load_folder(window.lib, show_progress=False)
    assert {p: page.score_of(p) for p in page.shown("all")} == before
    path = page.shown("all")[0]
    assert page.kept(path) == ["plage"] and "Wallpaper" in page.ideas(path) and page.state(path) == "pending"
    assert analyse(window) == 0                                          # nothing sent twice


def test_a_changed_file_does_not_get_an_old_answer(tmp_path):
    f = make_photo(tmp_path / "a.jpg")
    a = answers.Answers()
    a.put(f, dict(score=dict(score=50), words=["mer"], ideas=[]))
    assert a.get(f)["words"] == ["mer"]
    Path(f).write_bytes(Path(f).read_bytes() + b"x")
    assert a.get(f) is None and a.get(tmp_path / "none.jpg") is None


# --- photos already done

def test_photos_already_done_are_skipped_unless_you_want_them(window):
    analyse(window)
    sent, asked = [], []

    def again(answer):
        def choose(text):
            asked.append(text)
            return answer
        return window.analyse_photos(confirm=lambda t: True, transport=lambda *a: sent.append(1) or seen(),
                                     compare=lambda *a: [1, 2, 3, 4], choose=choose)
    assert again("skip") == 0 and not sent
    assert "4 photos" in asked[0] and "US dollars" in asked[0]
    assert again(None) is None and not sent
    assert again("again") == 4 and len(sent) == 4


def test_the_data_folder_can_still_move_with_answers_in_it(window, tmp_path):
    from shottag import tools
    analyse(window)
    window.close_databases()
    old = tools.app_data()
    tools.move_data_folder(tmp_path / "elsewhere")
    assert (tmp_path / "elsewhere" / "answers.sqlite").exists() and not (old / "answers.sqlite").exists()
