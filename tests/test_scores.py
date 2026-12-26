"""Photo scores: four criteria of 25, a total out of 100, a top 10 per album. Generated photos and
invented names; the network is blocked in every test (a local server stands in for the AI)."""
import base64, http.server, io, json, socket, threading
from pathlib import Path
import numpy as np
import pytest
from PIL import Image, ImageFilter
from helpers.media import exiftool_json, image_data_hash, make_photo, sha256, tree_hashes
from helpers.videos import make_video
from shottag import ai, config, i18n, journal, keys, proposals as P, scan, score, settings, writer
from shottag.exif import ExifTool

ALBUM = "2024-11-05 au 07 - Porto"
OUTSIDE = []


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
                   top_by=score.SONNET if top else None), **k}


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
        assert items[0].score is None and score.needs(items[0], score.HAIKU)
        j = journal.Journal()
        plans = writer.plan([P.Proposal(str(f), P.SCORE, v, status="accepted")], {str(f): items[0]}, mode)
        batch = writer.apply(plans, j, et, root=tmp_path)
        assert plans[0].message.startswith("Written"), plans[0].message
        again = scan.read_items([f], tmp_path, et)[0]
    assert again.score == v and f"score-{config.MARKS['score']}" in again.done
    assert not score.needs(again, score.HAIKU) and score.needs(again, score.LOCAL)   # engines do not compare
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

def test_the_estimate_covers_both_steps_at_the_published_prices():
    its = [item(f"C:/lib/{ALBUM}/{i}.jpg") for i in range(163)]
    e = score.estimate(its, its, "claude")
    image = 36 * 27                                    # 4000x3000 sent as 1000x750, in 28-pixel squares
    first_in, second_in = 163 * (image + score.PROMPT_TOKENS), 25 * (image + score.LABEL_TOKENS) + score.PROMPT_TOKENS
    want = (first_in * .10 + 163 * score.SCORE_OUTPUT * .50 + second_in * 2 + score.COMPARE_OUTPUT * 10) / 1e6
    most = (first_in * .10 + 163 * score.SCORE_MAX * .50 + second_in * 2 + score.COMPARE_MAX * 10) / 1e6
    assert e.usd == pytest.approx(want) and e.usd_max == pytest.approx(most)
    assert e.compared == 25 and .05 < e.usd < e.usd_max < 1
    assert score.estimate(its, its, "local").usd_max == 0
    g = score.estimate(its, its, "gemini", "gemini-3.5-flash-lite")
    assert g.compared == 0 and g.usd > 0


def test_nothing_is_sent_without_an_approved_estimate(tmp_path):
    a, b = (item(make_photo(tmp_path / ALBUM / n)) for n in ("a.jpg", "b.jpg"))
    sent = []
    call = lambda *x: sent.append(x)
    with pytest.raises(ai.NotApproved):
        score.score([a], None, "k", call)
    yes = ai.approve(score.estimate([a], [a], "claude"))
    with pytest.raises(ai.NotApproved):
        score.score([a, b], yes, "k", call)
    with pytest.raises(ai.NotApproved):
        score.compare([a, b], {}, yes, "k", call)
    assert sent == []
    score.score([a], yes, "k", lambda *x: answer())
    with pytest.raises(ai.NotApproved):                # one yes, one time
        score.score([a], yes, "k", call)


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


def test_haiku_scores_at_low_effort(server):
    seen, H = server
    H.reply = answer(21, 20, 19, people=18)
    assert score.claude_score("k", score.HAIKU, b"jpeg") == H.reply
    [b] = seen
    assert b["model"] == "claude-haiku-5-5" and b["output_config"]["effort"] == "low"
    assert b["output_config"]["format"]["schema"] == score.SCHEMA and b["max_tokens"] == score.SCORE_MAX
    assert not {"thinking", "temperature", "top_p", "top_k", "tools", "tool_choice"} & b.keys()


def test_sonnet_compares_at_medium_effort_what_it_accepts(server):
    seen, H = server
    H.reply = {"ranking": [2, 1, 3]}
    assert score.claude_compare("k", score.SONNET, [b"a", b"b", b"c"], 3) == [2, 1, 3]
    [b] = seen
    assert b["model"] == "claude-sonnet-5-6" and b["output_config"]["effort"] == "medium"
    # Sonnet 5.6 answers 400 to each of these
    assert not {"thinking", "temperature", "top_p", "top_k", "tool_choice"} & b.keys()
    assert [m["role"] for m in b["messages"]] == ["user"]
    parts = b["messages"][0]["content"]
    assert [base64.b64decode(p["source"]["data"]) for p in parts if p["type"] == "image"] == [b"a", b"b", b"c"]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_answer_that_did_not_finish_is_an_error(server, stop):
    _seen, H = server
    H.reply, H.stop = answer(), stop
    try:
        with pytest.raises(RuntimeError):
            score.claude_score("k", score.HAIKU, b"jpeg")
    finally:
        H.stop = "end_turn"


def test_gemini_scores_with_the_same_question(monkeypatch):
    seen = []

    class R(io.BytesIO):
        pass

    def urlopen(req, timeout=0):
        seen.append(json.loads(req.data))
        return R(json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": json.dumps(answer())}]}}]}).encode())
    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    assert score.gemini_score("k", "gemini-3.5-flash-lite", b"jpeg") == answer()
    assert seen[0]["generationConfig"]["responseJsonSchema"] == score.SCHEMA
    assert seen[0]["generationConfig"]["maxOutputTokens"] == score.SCORE_MAX


# --- the top

def test_the_best_are_compared_and_the_comparison_sets_the_top(tmp_path):
    its = [item(make_photo(tmp_path / ALBUM / f"{i:02}.jpg", seed=i)) for i in range(30)]
    values = {str(it.path): value(40 + n) for n, it in enumerate(its)}
    sent = []

    def call(key, model, jpegs, n):
        sent.append((model, len(jpegs), n))
        return [3, 1, 3, 99, 2]                          # a repeat and a photo that does not exist
    yes = ai.approve(score.estimate([], its, "claude"))
    order = score.compare(its, values, yes, "k", call)
    assert sent == [(score.SONNET, 25, 10)]
    best = [str(i.path) for i in reversed(its)]
    assert order == [best[2], best[0], best[1]] + best[3:10]      # what it left out follows by score
    ranked = score.with_places(values, order, score.SONNET)
    assert ranked[best[2]]["top"] == 1 and ranked[best[2]]["score"] == values[best[2]]["score"]
    assert ranked[best[10]]["top"] is None and ranked[best[10]]["top_by"] is None


def test_without_a_comparison_the_top_follows_the_scores():
    values = {f"{i}": value(i, by="gemini-3.5-flash-lite") for i in range(12)}
    order = score.by_score(values)
    assert order == [str(i) for i in range(11, 1, -1)]


def test_repeated_failures_stop_the_run(tmp_path):
    its = [item(make_photo(tmp_path / f"{i}.jpg")) for i in range(9)]
    n = []

    def call(*a):
        n.append(1)
        raise OSError("bad key")
    got, _seen, errors = score.score(its, ai.approve(score.estimate(its, its, "claude")), "k", call)
    assert got == {} and len(n) == score.GIVE_UP == len(errors)


# --- the local engine

class FakeModel:
    """Text vectors along the axis their bank names; a picture's vector is set by its name."""
    def text_vectors(self, texts):
        out = np.zeros((len(texts), 8), np.float32)
        for i, t in enumerate(texts):
            for k, (good, plain) in enumerate(score.LOCAL_BANKS.values()):
                if t in good:
                    out[i, 2 * k] = 1
                if t in plain:
                    out[i, 2 * k + 1] = 1
        return out

    def image_vectors(self, paths):
        out = []
        for p in paths:
            v = np.zeros(8, np.float32)
            v[[0, 6]] = .04 if "good" in p.name else 0
            v[[1, 7]] = 0 if "good" in p.name else .04
            v[2 if "people" in p.name else 3] = .1
            out.append(v)
        return out


def test_the_local_model_scores_without_sending_anything(tmp_path):
    rnd = np.random.default_rng(1)
    noise = Image.fromarray(rnd.integers(40, 215, (300, 400, 3), np.uint8))
    paths = {}
    for n in ("good people.jpg", "good view.jpg", "plain view.jpg"):
        noise.save(tmp_path / n, quality=95)
        paths[n] = tmp_path / n
    noise.filter(ImageFilter.GaussianBlur(6)).save(tmp_path / "good blurred.jpg")
    paths["good blurred.jpg"] = tmp_path / "good blurred.jpg"
    got, errors = score.score_local([item(p) for p in paths.values()], FakeModel())
    v = {n: got[str(p)] for n, p in paths.items()}
    assert errors == {} and all(0 <= x["score"] <= 100 and x["by"] == score.LOCAL for x in v.values())
    assert v["good people.jpg"]["people"] is not None and v["good view.jpg"]["people"] is None
    assert v["good view.jpg"]["score"] > v["plain view.jpg"]["score"]
    assert v["good view.jpg"]["technique"] > v["good blurred.jpg"]["technique"]


def test_the_real_local_model_gives_a_blurred_copy_less_for_technique(tmp_path):
    from shottag import tagger
    from test_suggest import _COCO, _coco
    model = tagger.Tagger()
    seen = _COCO[::40][:6]
    assert len(seen) == 6
    src = [_coco(r) for r in seen]
    soft = []
    for p in src:
        q = tmp_path / p.name
        Image.open(p).convert("RGB").filter(ImageFilter.GaussianBlur(8)).save(q)
        soft.append(q)
    sharp, _e = score.score_local([item(p) for p in src], model)
    blurred, _e = score.score_local([item(p) for p in soft], model)
    assert all(sharp[str(a)]["technique"] > blurred[str(b)]["technique"] for a, b in zip(src, soft))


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
    w.lang_box.setCurrentIndex(0)
    w.show()
    w.load_folder(lib, show_progress=False)
    w.go(w.PHOTOS)
    w.lib = lib
    yield w
    w.close()
    i18n.set_language("en")


def scorer(sent):
    def call(key, model, jpeg):
        sent.append(model)
        return answer(10 + 2 * len(sent), 15, 15, people=15 if len(sent) % 2 else None)    # each one better
    return call


def test_claude_is_the_default_and_places_keep_their_own_engine(window):
    assert settings.DEFAULTS["score_ai"] == "claude" and settings.DEFAULTS["place_ai"] == "gemini"
    box = window.settings_page.scorer
    assert [box.itemData(i) for i in range(box.count())] == ["claude", "gemini", "local"]
    box.setCurrentIndex(2)
    window.settings_page.save()
    assert settings.load()["score_ai"] == "local" and settings.load()["place_ai"] == "gemini"


def test_the_confirmation_says_what_leaves_and_no_sends_nothing(window):
    texts, sent = [], []
    before = tree_hashes(window.lib)
    assert window.analyse_photos(confirm=lambda t: texts.append(t) or False, transport=scorer(sent)) is None
    [t] = texts
    assert "6 photos" in t and "claude-haiku-5-5" in t and "claude-sonnet-5-6" in t
    assert "US dollars" in t and "faces" in t and "Anthropic" in t
    assert sent == [] and window.pages[3].mine() == [] and tree_hashes(window.lib) == before


def test_score_review_write_reopen_and_undo(window):
    sent, compared = [], []
    before = tree_hashes(window.lib)

    def compare(key, model, jpegs, n):
        compared.append((model, len(jpegs)))
        return [6, 5, 4, 3, 2, 1]
    page = window.pages[3]
    assert page.current_album().endswith(ALBUM)
    assert window.analyse_photos(confirm=lambda t: True, transport=scorer(sent), compare=compare) == 6
    assert sent == [score.HAIKU] * 6 and compared == [(score.SONNET, 6)]
    assert tree_hashes(window.lib) == before             # proposals only
    worst = min((p for p in page.mine() if p.field == P.SCORE), key=lambda p: p.new["score"])
    assert worst.new["top"] == 1 and page.top_paths()[0] == worst.path     # the comparison decides
    page.filter.choose("top5")
    assert page.shown() == page.top_paths(5) and len(page.shown()) == 5
    page.filter.choose("top10")
    assert page.shown() == page.top_paths() and len(page.shown()) == 6
    assert page.place(worst.path) == 1
    page.approve_all()
    assert window.write_accepted(confirm=lambda d: True)
    assert all(p.status == "written" for p in page.mine())
    first = page.top_paths()
    window.load_folder(window.lib, show_progress=False)
    assert page.top_paths() == first and page.mine() == []                 # read back from the files
    assert window.analyse_photos(confirm=lambda t: pytest.fail("asked again"), transport=scorer(sent)) == 0
    assert len(sent) == 6                                                  # nothing is paid twice
    for b in window.journal().batches():
        assert all(m == "Restored." for _p, m in writer.undo(b["id"], window.journal()))
    after = tree_hashes(window.lib)
    assert {k: after[k] for k in before} == before


def test_a_new_photo_joins_an_album_already_scored(window):
    window.analyse_photos(confirm=lambda t: True, transport=scorer([]), compare=lambda *a: [1, 2, 3, 4, 5, 6])
    window.pages[3].approve_all()
    window.write_accepted(confirm=lambda d: True)
    make_photo(window.lib / ALBUM / "Phone" / "late.jpg", seed=99)
    window.load_folder(window.lib, show_progress=False)
    sent, seen = [], []
    window.analyse_photos(confirm=lambda t: seen.append(t) or True, transport=scorer(sent),
                        compare=lambda k, m, jpegs, n: list(range(len(jpegs), 0, -1)))
    assert len(sent) == 1 and "6 photos already done" in seen[0]
    tops = [p.new["top"] for p in window.pages[3].mine() if p.field == P.SCORE]
    assert len(tops) == 6 or len(tops) == 7                                # every photo whose place moved
    assert len(window.pages[3].top_paths()) == 7


def test_when_the_comparison_fails_the_top_follows_the_scores_and_says_so(window):
    def broken(*a):
        raise OSError("down")
    assert window.analyse_photos(confirm=lambda t: True, transport=scorer([]), compare=broken) == 6
    page = window.pages[3]
    best = max((p for p in page.mine() if p.field == P.SCORE), key=lambda p: p.new["score"])
    assert best.new["top"] == 1 and best.new["top_by"] == score.HAIKU
    assert "down" in page.result.text() and page.result.isVisibleTo(page)


def test_every_album_can_be_done_at_once_and_each_has_its_own_top(window):
    page = window.pages[3]
    page.albums.setCurrentIndex(page.albums.count() - 1)
    assert page.current_album() is None and "All" in page.albums.currentText()
    assert window.analyse_photos(confirm=lambda t: True, transport=scorer([]), compare=lambda *a: []) == 7
    assert len(page.shown()) == 7
    for i, n in ((0, 6), (1, 1)):
        page.albums.setCurrentIndex(i)
        assert len(page.shown()) == n and page.place(page.top_paths()[0]) == 1
        assert {score.album_of(x) for x in window.items if str(x.path) in page.shown()} == {page.current_album()}
    assert score.HAIKU in page.score_text(page.top_paths()[0])           # who scored is said


def test_a_photo_left_to_review_is_not_written_and_the_others_keep_their_place(window):
    window.analyse_photos(confirm=lambda t: True, transport=scorer([]), compare=lambda *a: [1, 2, 3, 4, 5, 6])
    page = window.pages[3]
    second = page.top_paths()[1]
    page.approve_all()
    page.select(second)
    page.skip()
    window.write_accepted(confirm=lambda d: True)
    window.load_folder(window.lib, show_progress=False)
    in_files = {p: page._items[p].score for p in page._items}
    assert in_files.pop(second) is None                               # nothing in its file
    assert sorted(v["top"] for v in in_files.values() if v) == [1, 3, 4, 5, 6]
    assert page.state(second) == "pending" and page.place(second) == 2      # its answer waits for a review
    assert [page.place(p) for p in page.top_paths()] == [1, 2, 3, 4, 5, 6]


def test_the_local_engine_asks_nothing_and_needs_no_key(window, monkeypatch):
    monkeypatch.setattr(keys, "get", lambda p: "")
    monkeypatch.setattr(type(window), "tagger", lambda self: FakeModel())

    class Seen:                                       # the search index: keywords found on this computer
        def update(self, *a, **k):
            return {}

        def keywords(self, path):
            return ["Cat", "Sea"]

        def close(self):
            pass
    window._search_index = Seen()
    window.settings["score_ai"] = "local"
    assert window.analyse_photos(confirm=lambda t: pytest.fail("nothing is sent: no question")) == 6
    page = window.pages[3]
    assert {p.new["by"] for p in page.mine() if p.field == P.SCORE} == {score.LOCAL}
    assert all(page.words(p) == ["Cat", "Sea"] for p in page.shown())


def test_without_a_key_nothing_starts(window, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    said = []
    monkeypatch.setattr(keys, "get", lambda p: "")
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: said.append(a[-1]))
    assert window.analyse_photos(confirm=lambda t: pytest.fail("asked")) is None
    assert "key" in said[0]
