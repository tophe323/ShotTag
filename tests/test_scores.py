"""Photo scores: four criteria of 25, a total out of 100, and the top 10 an older version may have written. Generated photos and
invented names; the network is blocked in every test (a local server stands in for the AI)."""
import http.server, io, json, socket, threading
from pathlib import Path
import pytest
from PIL import Image
from cloud_answers import reply, scan as cloud_scan
from helpers.media import exiftool_json, image_data_hash, make_photo, sha256, tree_hashes
from helpers.videos import make_video
from shottag import ai, config, journal, keys, look, proposals as P, scan, score, settings, writer
from shottag.exif import ExifTool

ALBUM = "2024-11-05 au 07 - Porto"
OUTSIDE = []
SONNET = "claude-sonnet-5-6"         # what 0.6 compared an album's best photos with


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Only this computer can be reached; any other attempt is recorded and refused."""
    OUTSIDE.clear()
    real = socket.socket.connect

    def connect(self, addr, *a):
        if isinstance(addr, tuple) and addr[0] not in ("127.0.0.1", "::1", "localhost"):
            OUTSIDE.append(addr)
            raise OSError("network blocked by the test")
        return real(self, addr, *a)
    monkeypatch.setattr(socket.socket, "connect", connect)
    lookup = socket.getaddrinfo

    def dns(host, *a, **k):
        if host not in ("127.0.0.1", "::1", "localhost", None):
            OUTSIDE.append(host)
            raise OSError("network blocked by the test")
        return lookup(host, *a, **k)
    monkeypatch.setattr(socket, "getaddrinfo", dns)
    yield
    assert OUTSIDE == []


def answer(t=20, c=15, e=10, people=None):
    return dict(technique=t, composition=c, people_visible=people is not None, people=people or 0, emotion=e)


def value(total=60, top=None, **k):
    return {**dict(score=total, technique=15, composition=15, people=15, emotion=15, by=score.HAIKU, top=top,
                   top_by=SONNET if top else None), **k}


def item(path, kind="photo", **k):
    return scan.Item(Path(path), (Path(path).parent.name,), kind, width=4000, height=3000, **k)


# --- the score

def test_four_criteria_add_up_to_a_hundred():
    v = score.from_answer(answer(25, 20, 18, people=22), "m")
    assert (v["score"], v["people"], v["by"], v["top"]) == (85, 22, "m", None)


def test_with_nobody_in_the_photo_the_other_three_count_for_everything():
    v = score.from_answer(answer(25, 25, 25), "m")
    assert v["score"] == 100 and v["people"] is None
    assert score.from_answer(answer(20, 15, 10), "m")["score"] == 60


@pytest.mark.parametrize("bad", [answer(26), answer(-1), {**answer(), "emotion": "high"}, {"technique": 3},
                                 {**answer(), "technique": True}, answer(people=40)])
def test_an_answer_outside_the_scale_is_refused(bad):
    with pytest.raises(ValueError):
        score.from_answer(bad, "m")


# --- the album

@pytest.mark.parametrize("parts,want", [
    (("lib", "2024", ALBUM, "Phone"), ALBUM),          # a camera's subfolder belongs to its event
    (("lib", "2024", ALBUM), ALBUM),
    (("lib", "2024", "Divers"), "Divers"),             # a year alone is not an album
    (("lib", "Cats"), "Cats"),
])
def test_an_album_is_the_event_folder_not_the_camera_s_subfolder(parts, want):
    p = Path("C:/").joinpath(*parts, "a.jpg")
    it = scan.Item(p, parts[1:], "photo", above=parts[:1])
    assert Path(score.album_of(it)).name == want


# --- in the file

@pytest.mark.parametrize("mode", ["infile", "sidecar"])
@pytest.mark.parametrize("people", [15, None])
def test_a_score_is_written_read_back_and_undone(tmp_path, mode, people):
    f = make_photo(tmp_path / "a.jpg")
    before, picture = sha256(f), image_data_hash(f)
    v = value(82, top=3, people=people)
    with ExifTool() as et:
        items = scan.read_items([f], tmp_path, et)
        assert items[0].score is None
        j = journal.Journal()
        plans = writer.plan([P.Proposal(str(f), P.SCORE, v, status="accepted")], {str(f): items[0]}, mode)
        batch = writer.apply(plans, j, et, root=tmp_path)
        assert plans[0].message.startswith("Written"), plans[0].message
        again = scan.read_items([f], tmp_path, et)[0]
    assert again.score == v and f"score-{config.MARKS['score']}" in again.done
    tags = exiftool_json(f if mode == "infile" else scan.sidecar_of(f), "XMP-shottag:all", "XMP-xmp:Rating")
    assert (tags["Score"], tags["ScoreTechnique"], tags["Top"]) == (82, 15, 3)
    assert ("ScorePeople" in tags) == (people is not None)
    assert "Rating" not in tags                        # the stars stay the user's favourites
    assert image_data_hash(f) == picture
    assert all(m == "Restored." for _p, m in writer.undo(batch, j))
    assert sha256(f) == before and not scan.sidecar_of(f).exists()


def test_a_photo_that_leaves_the_top_loses_its_place(tmp_path):
    f = make_photo(tmp_path / "a.jpg")
    with ExifTool() as et:
        for v in (value(82, top=3), value(82, people=None)):
            it = scan.read_items([f], tmp_path, et)[0]
            writer.apply(writer.plan([P.Proposal(str(f), P.SCORE, v, status="accepted")], {str(f): it}, "infile"),
                         journal.Journal(), et)
        it = scan.read_items([f], tmp_path, et)[0]
        assert it.score == v
        same = writer.plan([P.Proposal(str(f), P.SCORE, dict(v), status="accepted")], {str(f): it}, "infile")
    assert not same[0].possible and same[0].message.startswith("Already")
    assert not {"Top", "TopBy", "ScorePeople"} & exiftool_json(f, "XMP-shottag:all").keys()


def test_the_score_mark_is_not_written_when_the_score_was_not(tmp_path):
    """Rejecting a score, then writing a date, must not make the photo look scored."""
    f = make_photo(tmp_path / "a.jpg")
    it = scan.Item(f, (), "photo")
    [pl] = writer.plan([P.Proposal(str(f), P.DATE, "2024:11:05 10:00:00", status="accepted")], {str(f): it}, "infile")
    assert not any(m.startswith("score") for m in pl.marks)


# --- cost and consent

def test_the_photo_goes_out_small_and_without_metadata(tmp_path):
    f = make_photo(tmp_path / "secret name.jpg", w=2400, h=1800, date="2024:11:05 10:00:00", gps=(41.1, -8.6))
    jpeg = score.prepare(f)
    im = Image.open(io.BytesIO(jpeg))
    assert im.size == (1000, 750) and not im.getexif()
    assert b"TestCam" not in jpeg and b"Exif" not in jpeg and b"secret" not in jpeg


# --- the calls, as they go out

@pytest.fixture
def server(monkeypatch):
    """Answers like the Messages API, on this computer, and keeps what it was sent."""
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        reply, stop = {}, "end_turn"

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            out = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
                              "content": [{"type": "thinking", "thinking": "", "signature": "x"},
                                          {"type": "text", "text": json.dumps(H.reply)}],
                              "stop_reason": H.stop, "stop_sequence": None,
                              "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{s.server_port}")
    yield seen, H
    s.shutdown()
    s.server_close()


def test_haiku_looks_at_low_effort(server):
    seen, H = server
    H.reply = answer(21, 20, 19, people=18)
    assert look.claude_look("k", score.HAIKU, b"jpeg") == H.reply
    [b] = seen
    assert b["model"] == "claude-haiku-5-5" and b["output_config"]["effort"] == "low"
    assert b["output_config"]["format"]["schema"] == look.SCHEMA and b["max_tokens"] == look.MOST
    assert not {"thinking", "temperature", "top_p", "top_k", "tools", "tool_choice"} & b.keys()


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_answer_that_did_not_finish_is_an_error(server, stop):
    _seen, H = server
    H.reply, H.stop = answer(), stop
    try:
        with pytest.raises(RuntimeError):
            look.claude_look("k", score.HAIKU, b"jpeg")
    finally:
        H.stop = "end_turn"


def test_gemini_is_asked_the_same_question(monkeypatch):
    seen = []

    class R(io.BytesIO):
        pass

    def urlopen(req, timeout=0):
        seen.append(json.loads(req.data))
        return R(json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": json.dumps(answer())}]}}]}).encode())
    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    assert look.gemini_look("k", "gemini-3.5-flash-lite", b"jpeg") == answer()
    assert seen[0]["generationConfig"]["responseJsonSchema"] == look.SCHEMA
    assert seen[0]["generationConfig"]["maxOutputTokens"] == look.MOST


# --- on screen

@pytest.fixture
def window(qapp_instance, tmp_path, monkeypatch):
    from shottag.ui import MainWindow
    monkeypatch.setattr(keys, "get", lambda p: "test-key-not-real")
    lib = tmp_path / "lib"
    for i in range(6):
        make_photo(lib / ALBUM / ("Phone" if i % 2 else "Camera") / f"p{i}.jpg", date="2024:11:05 10:00:00", seed=i)
    make_photo(lib / "Cats" / "cat.jpg", date="2024:11:05 10:00:00")
    make_video(lib / ALBUM / "clip.mp4")
    w = MainWindow()
    w.show()
    w.load_folder(lib, show_progress=False)
    w.lib = lib
    yield w
    w.close()


def scored(w, sent=None):
    """p0 the lowest, p5 the best, the cat in between."""
    def one(p):
        if sent is not None:
            sent.append(p.name)
        return reply(technique=7 + 2 * int(p.stem[1:]) if p.stem != "cat" else 10)
    return cloud_scan(w, one)


def test_claude_is_the_default_and_none_is_kept(window):
    assert settings.DEFAULTS["score_ai"] == "claude"
    box = window.settings_page.engine
    assert list(box.buttons) == ["claude", "gemini", "local"] and box.buttons["local"].text() == "None"
    box.choose("local")
    assert settings.load()["score_ai"] == "local"


def test_score_review_write_reopen_and_undo(window):
    sent, page = [], window.pages[3]
    before = tree_hashes(window.lib)
    assert scored(window, sent) == 7
    page.open(None)
    assert tree_hashes(window.lib) == before             # proposals only
    names = [Path(p).stem for p in page.top_paths()]
    assert names[0] == "p5" and names[-1] == "p0" and len(names) == 7                 # the videos have no score
    page.filter.choose("top5")
    assert page.shown() == page.top_paths(5) and len(page.shown()) == 5
    page.filter.choose("all")
    assert "claude-haiku-5-5" in page.score_text(page.top_paths()[0])                 # who scored is said
    page.approve_all()
    assert window.write_accepted(confirm=lambda d: True)
    assert all(p.status == "written" for p in page.mine())
    first = page.top_paths()
    window.load_folder(window.lib, show_progress=False)
    assert page.top_paths() == first and page.mine() == []                 # read back from the files
    assert scored(window, sent) == 0 and len(sent) == 7                    # nothing is paid twice
    for b in window.journal().batches():
        assert all(m == "Restored." for _p, m in writer.undo(b["id"], window.journal()))
    after = tree_hashes(window.lib)
    assert {k: after[k] for k in before} == before


def test_a_new_photo_joins_an_album_already_scored(window):
    scored(window)
    window.pages[3].approve_all()
    window.write_accepted(confirm=lambda d: True)
    make_photo(window.lib / ALBUM / "Phone" / "p9.jpg", seed=99)
    window.load_folder(window.lib, show_progress=False)
    sent = []
    assert scored(window, sent) == 1 and sent == ["p9.jpg"]
    window.pages[3].open(None)
    assert Path(window.pages[3].top_paths()[0]).name == "p9.jpg" and len(window.pages[3].top_paths()) == 8


def test_the_order_an_older_version_compared_is_kept(window):
    """0.6 had a second model compare an album's best: its top stays the order shown."""
    page = window.pages[3]
    album = sorted(i.path for i in window.items if i.kind == "photo" and i.path.stem != "cat")
    window.set_proposals([P.Proposal(str(p), P.SCORE, value(90 - n, top=6 - n), None, "score_compared", dict(by="a", top=6 - n, top_by="b"),
                                     status="accepted") for n, p in enumerate(album)])
    window.write_accepted(confirm=lambda d: True)
    window.load_folder(window.lib, show_progress=False)
    page.open(None)
    assert [page.place(p) for p in page.top_paths()] == [1, 2, 3, 4, 5, 6]
    assert page.score_of(page.top_paths()[0])["score"] == 85 and "compared the best photos" in page.score_text(page.top_paths()[0])


def test_a_photo_left_to_review_is_not_written_and_its_answer_waits(window):
    scored(window)
    page = window.pages[3]
    page.open(None)
    second = page.top_paths()[1]
    order = page.top_paths()
    page.approve_all()
    page.select(second)
    page.skip()
    window.write_accepted(confirm=lambda d: True)
    window.load_folder(window.lib, show_progress=False)
    assert page._items[second].score is None and page.state(second) == "pending"
    assert page.top_paths() == order
