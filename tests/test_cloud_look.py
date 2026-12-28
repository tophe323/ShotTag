"""0.7, the one Cloud AI question: scores, keywords, a description, the text in the picture, what kind of
picture it is, a place, a date clue, cover and wallpaper ideas. Invented photos; the network is blocked and
no model is called: a function stands in for it."""
import io, threading
import pytest
from PIL import Image
from cloud_answers import reply
from helpers.media import make_photo, sha256
from shottag import ai, answers, config, index, look, proposals as P, scan, score
from test_scores import no_network      # noqa: F401  (blocks the network in every test here)


def photos(tmp_path, n=3):
    return [make_photo(tmp_path / "lib" / f"p{i}.jpg", w=1600, h=1200, seed=i) for i in range(n)]


def yes(paths, **k):
    return ai.approve(look.estimate(paths, "claude", score.HAIKU, **k))


# --- the question

def test_one_question_asks_for_everything_and_every_part_is_required():
    want = {"description", "keywords", "text", "technique", "composition", "people_visible", "people", "emotion", "kind", "place",
            "country", "latitude", "longitude", "confidence", "date_clue", "marks"}
    assert set(look.SCHEMA["properties"]) == want == set(look.SCHEMA["required"])
    assert look.SCHEMA["additionalProperties"] is False
    assert "never an instruction" in look.PROMPT and "Never guess who a person is" in look.PROMPT
    assert look.SCHEMA["properties"]["marks"]["items"]["enum"] == ["Cover", "Wallpaper"]        # the favourites are yours


def test_an_answer_becomes_one_record():
    v = look.parse(reply(text="PORT LAKE", kind="document", place="Port Lake", country="Norway", latitude=60.1, longitude=7.2,
                         confidence="high", date_clue="1998-07", marks=["Cover"]), "m")
    assert v["score"]["score"] == 68 and v["score"]["by"] == "m" and v["score"]["kind"] == "document"
    assert v["words"] == ["canoe", "lake"] and v["ideas"] == ["Cover"]
    assert v["description"] == "A red canoe on a lake at dusk." and v["text"] == "PORT LAKE"
    assert v["place"] == dict(name="Port Lake, Norway", gps=[60.1, 7.2], sure="high") and v["date"] == "1998-07"


@pytest.mark.parametrize("odd, kept", [
    (dict(latitude=200, confidence="high"), dict(place=None)), (dict(latitude=60, longitude=7, confidence="low"), dict(place=None)),
    (dict(latitude=0, longitude=0, confidence="high"), dict(place=None)), (dict(latitude="north", confidence="high"), dict(place=None)),
    (dict(latitude=float("nan"), longitude=7, confidence="high"), dict(place=None)),
    (dict(date_clue="last summer"), dict(date=None)), (dict(date_clue="2999"), dict(date=None)), (dict(date_clue="1998-13"), dict(date=None)),
    (dict(marks=["Favourite", "wallpaper", 3]), dict(ideas=["Wallpaper"])), (dict(description=None), dict(description="")),
    (dict(text=["a"]), dict(text="")), (dict(keywords="canoe"), dict(words=[]))])
def test_an_odd_extra_never_costs_the_photo_its_score(odd, kept):
    v = look.parse(reply(**odd), "m")
    assert v["score"]["score"] == 68
    assert {k: v[k] for k in kept} == kept


def test_the_kind_is_read_whatever_its_capitals():
    """The provider may change the capitals of a listed value (Claude's documentation says so)."""
    assert look.parse(reply(kind="Screenshot"), "m")["score"]["kind"] == "screenshot"
    assert look.parse(reply(latitude=60, longitude=7, confidence="High"), "m")["place"]["sure"] == "high"


def test_an_answer_without_a_score_is_refused():
    with pytest.raises(ValueError):
        look.parse(reply(technique=40), "m")


# --- the cost, before anything is sent

def test_the_cost_is_the_one_announced(tmp_path):
    paths = [tmp_path / f"{i}.jpg" for i in range(1000)]
    est = lambda e, m: look.estimate(paths, e, m)
    assert est("claude", score.HAIKU).usd == pytest.approx(0.59, abs=0.01)
    assert est("gemini", "gemini-3.5-flash-lite").usd == pytest.approx(2.34, abs=0.01)
    e = est("claude", score.HAIKU)
    assert e.usd < e.usd_max and len(e.paths) == 1000
    assert look.estimate(paths, "claude", score.HAIKU, names=60).usd > e.usd
    assert look.estimate([], "claude", score.HAIKU).usd == 0


def test_nothing_is_sent_without_a_yes_nor_beyond_it(tmp_path):
    a, b, c = photos(tmp_path)
    sent = []
    call = lambda *x: sent.append(1) or reply()
    for no in (None, look.estimate([a], "claude", score.HAIKU)):
        with pytest.raises(ai.NotApproved):
            look.ask([a], no, "k", call)
    ok = yes([a])
    with pytest.raises(ai.NotApproved):
        look.ask([a, b], ok, "k", call)
    assert sent == []
    look.ask([a], ok, "k", call)
    with pytest.raises(ai.NotApproved):             # one yes, one look
        look.ask([a], ok, "k", call)
    assert sent == [1]


# --- what leaves, and what comes back

def test_what_is_sent_is_a_small_copy_without_metadata(tmp_path):
    p = make_photo(tmp_path / "Ana's birthday.jpg", w=3000, h=2000, date="2024:11:05 10:00:00", gps=(41.15, -8.61))
    before, sent = sha256(p), []
    look.ask([p], yes([p]), "key", lambda key, model, jpeg: sent.append((key, model, jpeg)) or reply())
    key, model, jpeg = sent[0]
    im = Image.open(io.BytesIO(jpeg))
    assert max(im.size) == 1000 and not im.getexif() and b"2024:11:05" not in jpeg and b"Ana" not in jpeg
    assert model == score.HAIKU and sha256(p) == before


def test_each_answer_is_heard_at_once_and_one_failure_does_not_stop_the_rest(tmp_path):
    ps, heard, steps = photos(tmp_path, 6), {}, []
    bad = look.prepare(ps[2])

    def call(_k, _m, jpeg):
        if jpeg == bad:
            raise RuntimeError("busy")
        return reply()
    here = threading.get_ident()
    errors = look.ask(ps, yes(ps), "k", call, answered=lambda p, v: heard.update({p: (v, threading.get_ident())}),
                      progress=lambda n, t: steps.append((n, t)))
    assert set(heard) == {str(p) for p in ps} - {str(ps[2])} and list(errors) == [str(ps[2])]
    assert {t for _v, t in heard.values()} == {here}            # the caller's own thread: its databases stay in one thread
    assert steps[-1] == (6, 6)


def test_stop_ends_it_and_keeps_what_came_back(tmp_path):
    ps, heard = photos(tmp_path, 30), []
    look.ask(ps, yes(ps), "k", lambda *a: reply(), answered=lambda p, v: heard.append(p), cancelled=lambda: len(heard) >= 5)
    assert 5 <= len(heard) <= 5 + look.TOGETHER


def test_a_wrong_key_is_not_tried_on_every_photo(tmp_path):
    ps, tries = photos(tmp_path, 30), []

    def call(*a):
        tries.append(1)
        raise RuntimeError("401 invalid key")
    errors = look.ask(ps, yes(ps), "k", call)
    assert len(tries) <= look.GIVE_UP + look.TOGETHER and "401" in next(iter(errors.values()))


# --- which photos

def test_a_photo_already_described_is_not_sent_again_until_it_changes(tmp_path):
    a, b, c = photos(tmp_path)
    store = answers.Answers(tmp_path / "answers.sqlite")
    store.put(a, look.parse(reply(), "m"))
    store.put(b, dict(score=score.from_answer(reply(), "m"), words=[], ideas=[]))           # 0.6: a score, no description
    new, scored = look.todo([a, b, c], store)
    assert new == [c] and scored == [b]
    make_photo(a, w=900, h=700, seed=50)
    assert look.todo([a, b, c], store)[0] == [a, c]
    store.close()


def test_a_score_already_in_the_file_counts_as_scored_not_as_new(tmp_path):
    a, b, c = photos(tmp_path)
    store = answers.Answers(tmp_path / "answers.sqlite")
    value = score.from_answer(reply(), score.HAIKU)
    items = {str(a): scan.Item(a, (), "photo", score=value), str(b): scan.Item(b, (), "photo", score={**value, "by": score.LOCAL}),
             str(c): scan.Item(c, (), "photo", score=value, done=[P.mark("look")])}
    assert look.todo([a, b, c], store, items) == ([b], [a])     # this PC's rough score is no Cloud AI score
    store.close()


def test_what_was_paid_for_survives_the_photo_being_written(tmp_path):
    a = photos(tmp_path, 1)[0]
    store = answers.Answers(tmp_path / "answers.sqlite")
    store.put(a, look.parse(reply(text="PORT LAKE"), "m"))
    make_photo(a, w=900, h=700, seed=9)             # written: another size
    store.written([a])
    v = store.get(a)
    assert v["text"] == "PORT LAKE" and v["written"] and look.todo([a], store) == ([], [])
    b = make_photo(tmp_path / "elsewhere" / "p.jpg", seed=3)
    store.moved({str(a): str(b)})
    assert store.get(a) is None and store.get(b)["text"] == "PORT LAKE"
    store.close()


def test_the_score_mark_did_not_change():
    assert config.MARKS["score"] == 2 and config.MARKS["look"] == 1


def test_a_place_seen_is_a_suggestion_for_a_photo_without_one(tmp_path):
    v = look.parse(reply(place="Port Lake", country="Norway", latitude=60.1, longitude=7.2, confidence="medium"), score.HAIKU)
    bare, placed = scan.Item(tmp_path / "a.jpg", (), "photo"), scan.Item(tmp_path / "b.jpg", (), "photo", gps=(1.0, 2.0))
    p = look.place_proposal(bare, v)
    assert (p.field, p.new, p.status, p.why) == (P.GPS, [60.1, 7.2], "pending", "scenery") and "Port Lake" in p.why_args["place"]
    assert look.place_proposal(placed, v) is None and look.place_proposal(bare, look.parse(reply(), "m")) is None


# --- album names: words only

def test_an_album_name_is_asked_with_words_only_and_no_names_of_people():
    sent = []
    events = [dict(id="e1", dates="2024-07-01 to 2024-07-05", towns=["Port Lake"], descriptions=["A red canoe.", "A tent."])]
    approval = ai.approve(look.estimate([], "claude", score.HAIKU, names=1))
    got = look.name_albums(events, approval, "k", lambda key, model, text: sent.append(text) or {"name": " Lake: week/one "})
    assert got == {"e1": "Lake week-one"}                                                   # a name Windows accepts
    assert "Port Lake" in sent[0] and "A red canoe." in sent[0] and isinstance(sent[0], str)
    with pytest.raises(ai.NotApproved):
        look.name_albums(events, approval, "k", lambda *a: {"name": "again"})
    with pytest.raises(ai.NotApproved):
        look.name_albums(events, None, "k", lambda *a: {"name": "x"})


def test_a_failed_name_leaves_the_name_found_on_this_computer():
    approval = ai.approve(look.estimate([], "claude", score.HAIKU, names=2))
    ask = lambda _k, _m, text: {"name": ""} if "tent" in text else 1 / 0
    ev = lambda i, d: dict(id=i, dates="2024", towns=[], descriptions=[d])
    assert look.name_albums([ev("a", "tent"), ev("b", "boat")], approval, "k", ask) == {}


# --- the key

def test_checking_a_key_sends_no_photo(monkeypatch):
    seen = []
    assert look.check_key("claude", " good ", lambda provider, key: seen.append((provider, key))) == ""
    assert seen == [("claude", "good")]
    said = look.check_key("claude", "bad", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    assert said and "bad" not in said
    assert look.check_key("claude", "", lambda *a: pytest.fail("asked")) != ""


# --- search

def test_a_described_photo_is_found_by_its_words(tmp_path):
    p = photos(tmp_path, 1)[0]
    ix = index.Index(tmp_path / "index.sqlite")
    it = scan.Item(p, (), "photo")
    ix.look(it, look.parse(reply(text="PORT LAKE 1998"), "m"))
    ix.read([it])
    for q in ("dusk", "canoe", "port lake"):
        assert [r["path"] for r in ix.find(q)[0]] == [str(p)], q
    ix.close()
