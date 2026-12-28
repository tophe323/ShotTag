"""ExifTool can stop in the middle of a read (seen on a PC with a failing processor: the same photos
read well twice, then not). The rest is read, nothing stays stuck, and the error log says what happened."""
import logging, os, sys
from pathlib import Path
import pytest
from helpers.media import make_photo
from shottag import errors, scan, tools
from shottag.exif import ExifTool, ExifToolError
from shottag.shell import ReadDialog


def library(tmp_path, n=9):
    lib = tmp_path / "lib"
    return lib, [make_photo(lib / "2024-11-05 Porto" / f"p{i}.jpg", date=f"2024:11:05 10:00:0{i}", seed=i) for i in range(n)]


def stops(monkeypatch, when):
    """ExifTool stops for real (its process is killed) whenever when(paths) says so."""
    real, calls = ExifTool.execute, []

    def execute(self, *args):
        paths = [a for a in args if str(a).lower().endswith((".jpg", ".mp4", ".xmp"))]
        calls.append(len(paths))
        if when(paths):
            self.start()
            self.proc.kill()
            self.proc.wait()
            raise ExifToolError("ExifTool stopped: Modification of a read-only value attempted at Google.pm line 729")
        return real(self, *args)
    monkeypatch.setattr(ExifTool, "execute", execute)
    return calls


def test_exiftool_stopping_now_and_then_loses_no_photo(tmp_path, monkeypatch):
    lib, paths = library(tmp_path)
    n = [0]

    def twice(_paths):
        n[0] += 1
        return n[0] <= 2                # the first read, and the second try of the same files
    stops(monkeypatch, twice)
    lost = {}
    with ExifTool() as et:
        items = scan.scan(lib, et=et, unread=lost)
    assert [i.path.name for i in items] == [p.name for p in paths] and not lost
    assert all(i.date for i in items)


def test_a_photo_exiftool_never_reads_is_left_out_and_named(tmp_path, monkeypatch, caplog):
    """Left out, not kept empty: an empty date would be proposed as missing, over the photo's own."""
    lib, paths = library(tmp_path)
    stops(monkeypatch, lambda ps: any(Path(p).name == "p4.jpg" for p in ps))
    lost = {}
    with caplog.at_level(logging.INFO, "shottag"), ExifTool() as et:
        items = scan.scan(lib, et=et, unread=lost)
    assert [i.path.name for i in items] == [p.name for p in paths if p.name != "p4.jpg"]
    assert list(lost) == [str(paths[4])] and "line 729" in lost[str(paths[4])]
    assert "p4.jpg" in caplog.text


def test_a_sidecar_exiftool_never_reads_leaves_its_photo_out(tmp_path, monkeypatch):
    lib, paths = library(tmp_path, 3)
    Path(str(paths[1]) + ".xmp").write_text("<x:xmpmeta xmlns:x='adobe:ns:meta/'/>", encoding="utf-8")
    stops(monkeypatch, lambda ps: any(str(p).endswith(".xmp") for p in ps))
    lost = {}
    with ExifTool() as et:
        items = scan.scan(lib, et=et, unread=lost)
    assert [i.path.name for i in items] == ["p0.jpg", "p2.jpg"] and list(lost) == [str(paths[1])]


def test_no_exiftool_at_all_is_an_error_not_a_library_of_unreadable_photos(tmp_path):
    lib, _ = library(tmp_path, 2)
    with pytest.raises(OSError):
        scan.scan(lib, et=ExifTool(tmp_path / "nothing.exe"))


# --- the window

@pytest.fixture
def window(qapp_instance):
    from shottag.ui import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.close()


def test_the_strip_says_which_files_could_not_be_read(window, tmp_path, monkeypatch):
    lib, paths = library(tmp_path)
    stops(monkeypatch, lambda ps: any(Path(p).name == "p4.jpg" for p in ps))
    window.load_folder(lib)
    assert window.busy is None and len(window.items) == 8
    assert "Read 8, 1 unreadable" in window.strip.texts()
    box = window.show_read()
    assert box.isVisible() and box.head.text() == "8 photos and 0 videos read" and "1 file could not be read" in box.text.text()
    assert [box.list.item(n).toolTip() for n in range(box.list.count())] == [str(paths[4])] and box.list.item(0).text().endswith(paths[4].name) and not box.rest_button.isVisibleTo(box)
    monkeypatch.undo()
    box.again_button.click()
    assert len(window.items) == 9 and "Read 9" in window.strip.texts()


def test_a_reading_that_was_stopped_offers_the_rest(window, tmp_path):
    lib, _ = library(tmp_path)
    window.load_folder(lib)
    window.scan_stopped = "read"
    window.go(window.PHOTOS)
    assert "Read 9, stopped" in window.strip.texts()
    window.strip.items["read"].click()
    box = window.findChild(ReadDialog)
    assert "stopped before the end" in box.text.text()
    box.rest_button.click()
    assert not window.scan_stopped and "Read 9" in window.strip.texts()


def test_an_error_while_reading_closes_the_box(window, tmp_path, monkeypatch):
    lib, _ = library(tmp_path, 2)

    def broken(*a, **k):
        raise RuntimeError("something nobody thought of")
    monkeypatch.setattr(scan, "scan", broken)
    with pytest.raises(RuntimeError):
        window.load_folder(lib)
    assert window.busy is None and window.items == []


@pytest.mark.parametrize("job", ["find_faces", "scan"])
def test_an_error_in_any_long_job_closes_the_box(window, tmp_path, monkeypatch, job):
    from shottag import workspace
    lib, _ = library(tmp_path, 2)
    window.load_folder(lib, show_progress=False)

    def broken(*a, **k):
        raise RuntimeError("something nobody thought of")
    monkeypatch.setattr(type(window), "face_model", broken)
    if job == "scan":
        monkeypatch.setattr(workspace.Workspace, "keep_items", broken)
        make_photo(lib / "new.jpg")
    with pytest.raises(RuntimeError):
        {"find_faces": window.find_faces, "scan": lambda: window.start_scan(lib, faces=False)}[job]()
    assert window.busy is None


def test_an_error_after_a_click_is_shown_and_logged(window, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(errors, "show", shown.append)
    monkeypatch.setattr(window, "run_search", lambda *_: 1 / 0)
    old = sys.excepthook
    errors.start()
    try:
        errors.hook()
        window.search_page.go_button.clicked.disconnect()
        window.search_page.go_button.clicked.connect(lambda: window.run_search("x"))
        window.search_page.go_button.click()
        text = errors.path().read_text(encoding="utf-8")
    finally:
        sys.excepthook = old
        errors.stop()
    assert len(shown) == 1 and "ZeroDivisionError" in shown[0]
    assert "ZeroDivisionError" in text and "test_reading_trouble.py" in text


# --- the log

def test_the_log_stays_on_this_computer_and_holds_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    errors.start()
    try:
        logging.getLogger("shottag").error("refused: %s and %s", "AIza" + "x" * 35, "sk-ant-api03-" + "y" * 40)
        text = errors.path().read_text(encoding="utf-8")
    finally:
        errors.stop()
    assert errors.path().is_relative_to(tmp_path / "Local" / "ShotTag")
    assert "refused" in text and "xxxx" not in text and "yyyy" not in text


def test_a_window_stuck_for_long_leaves_where_it_was_in_the_log(tmp_path):
    import threading, time
    errors.start()
    watch = errors.Watch(after=0.2, every=0.05)
    try:
        def deep_inside_a_long_read():
            time.sleep(0.8)
        watch.beat()
        deep_inside_a_long_read()
        text = errors.path().read_text(encoding="utf-8")
    finally:
        watch.stop()
        errors.stop()
    assert text.count("No answer for") == 1 and "deep_inside_a_long_read" in text


def test_moving_the_data_folder_leaves_the_open_log_alone(tmp_path, monkeypatch):
    monkeypatch.delenv("SHOTTAG_DATA")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    errors.start()
    try:
        logging.getLogger("shottag").info("hello")
        (tools.app_data() / "settings.json").write_text("{}", encoding="utf-8")
        tools.move_data_folder(tmp_path / "new")
        assert (tmp_path / "new" / "settings.json").exists() and errors.path().exists()
        assert not (tmp_path / "new" / "logs").exists()
    finally:
        errors.stop()


def test_a_data_folder_set_for_a_test_is_never_written_down_as_the_users(tmp_path, monkeypatch):
    """A test once left a real ShotTag pointing at a temporary folder."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert os.environ["SHOTTAG_DATA"]
    tools.move_data_folder(tmp_path / "elsewhere")
    assert not tools._pointer().exists()


def test_tests_never_see_the_users_own_folder(tmp_path):
    assert tools._local().is_relative_to(tmp_path)


def test_the_settings_open_the_log_folder(window, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(Path(u.toLocalFile())))
    window.settings_page.log_button.click()
    assert opened == [errors.path().parent] and opened[0].is_dir()


# --- long reads

def test_the_window_answers_while_exiftool_works(tmp_path):
    """A drone or GoPro video is read whole for its track: minutes, with the main thread waiting."""
    _lib, paths = library(tmp_path, 3)
    beats = []
    with ExifTool() as et:
        et.idle = lambda: beats.append(1)
        assert len(et.read(paths, ["DateTimeOriginal"])) == 3
        et.idle = None
        assert len(et.read(paths, ["DateTimeOriginal"])) == 3
        et.idle = lambda: beats.append(1)
        et.proc.kill()
        assert len(et.read(paths, ["DateTimeOriginal"])) == 3       # stopped under us: started again, as before
    assert beats


def test_stop_answers_between_two_videos_read_whole(tmp_path, monkeypatch):
    from helpers import videos as V
    src = tmp_path / "ride"
    for n in range(1, 5):
        V.make_gopro_like(src / f"GOPR000{n}.MP4", 45.9237, 6.8694)
    real, tracks, shown = ExifTool.read, [], []

    def read(self, paths, tags=(), extra=()):
        if "-ee3" in extra:
            tracks.append(len(paths))
        return real(self, paths, tags, extra)
    monkeypatch.setattr(ExifTool, "read", read)
    with ExifTool() as et:
        items = scan.scan(src, lambda d, n: shown.append((d, n)), lambda: len(tracks) >= 2, et)
    assert tracks == [1, 1]                                    # one at a time, and none after Stop
    assert len(items) == 4 and sum(i.track_gps is not None for i in items) == 2
    assert shown[:2] == [(1, 4), (2, 4)] and shown == sorted(shown)


def test_the_box_can_be_stopped_while_exiftool_works(window, tmp_path):
    lib, _ = library(tmp_path, 2)
    assert window.et.idle is not None
    window.load_folder(lib)
    assert len(window.items) == 2 and window.busy is None
