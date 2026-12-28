"""0.7.2, what a suggested album is called: the event of your calendar at that moment, else a name in French (or
English), asked of Cloud AI or made from the towns. Invented events and photos; the network is blocked."""
import datetime as dt
import io
from pathlib import Path
import pytest
from helpers.media import make_photo
from shottag import ai, calendars, keys, library, look, pipeline, score, settings, sorting, workspace
from shottag.scan import Item
from test_cloud_look import reply
from test_pipeline import job
from test_scores import no_network      # noqa: F401
from test_settings_page import page, shown, start     # noqa: F401


def ics(*events):
    return "\r\n".join(["BEGIN:VCALENDAR", *(line for e in events for line in ["BEGIN:VEVENT", *e, "END:VEVENT"]), "END:VCALENDAR", ""])


def utc(y, mo, d, h, mi=0):
    """A local time of this PC, as a calendar writes it."""
    return f"{dt.datetime(y, mo, d, h, mi).astimezone(dt.timezone.utc):%Y%m%dT%H%M%SZ}"


def shots(start, n=20, minutes=5):
    t = dt.datetime.fromisoformat(start)
    return [Item(Path(f"p{i}.jpg"), (), "photo", date=f"{t + dt.timedelta(minutes=minutes * i):%Y:%m:%d %H:%M:%S}") for i in range(n)]


DAY = ["DTSTART;VALUE=DATE:20240701", "DTEND;VALUE=DATE:20240706"]          # 1 to 5 July: the end is the day after


# --- reading a calendar

def test_events_are_read_with_their_days_and_hours():
    got = calendars.parse(ics([*DAY, "SUMMARY:Semaine au lac\\, avec\\nles v", " oisins"],
                              ["DTSTART:" + utc(2024, 7, 9, 20), "DTEND:" + utc(2024, 7, 9, 23), "SUMMARY:Concert"],
                              ["DTSTART;TZID=Europe/Paris:20240710T180000", "DURATION:PT2H", "SUMMARY:Fête"]))
    D = dt.datetime
    assert [(e.title, e.start, e.end, e.all_day) for e in got] == [
        ("Semaine au lac, avec les voisins", D(2024, 7, 1), D(2024, 7, 6), True),
        ("Concert", D(2024, 7, 9, 20), D(2024, 7, 9, 23), False), ("Fête", D(2024, 7, 10, 18), D(2024, 7, 10, 20), False)]


def test_repeated_cancelled_and_broken_events_are_left_out():
    assert calendars.parse(ics([*DAY, "SUMMARY:Piscine", "RRULE:FREQ=WEEKLY"], [*DAY, "SUMMARY:Annulé", "STATUS:CANCELLED"],
                               [*DAY, "SUMMARY:Déplacé", "RECURRENCE-ID:20240701"], [*DAY], ["DTSTART:soon", "SUMMARY:x"])) == []
    # an alarm inside an event has a text of its own
    [e] = calendars.parse(ics([*DAY, "SUMMARY:Lac", "BEGIN:VALARM", "SUMMARY:Rappel", "END:VALARM"]))
    assert e.title == "Lac"


# --- the event of an album

def test_the_event_that_fits_closest_names_the_album():
    ev = calendars.parse(ics([*DAY, "SUMMARY:Semaine au lac"], ["DTSTART;VALUE=DATE:20240601", "DTEND;VALUE=DATE:20240901", "SUMMARY:Travaux cuisine"],
                             ["DTSTART:" + utc(2024, 7, 3, 9), "DTEND:" + utc(2024, 7, 3, 10), "SUMMARY:Dentiste"]))
    week = [i for d in range(1, 6) for i in shots(f"2024-07-0{d} 14:00", 6)]
    assert calendars.name_for(ev, week) == "Semaine au lac"
    party = calendars.parse(ics(["DTSTART;VALUE=DATE:20240709", "SUMMARY:Rentrée"], ["DTSTART:" + utc(2024, 7, 9, 20), "DTEND:" + utc(2024, 7, 9, 23), "SUMMARY:Concert"]))
    assert calendars.name_for(party, shots("2024-07-09 20:10")) == "Concert"
    assert calendars.name_for(party, shots("2024-07-09 08:00")) == "Rentrée"
    assert calendars.name_for(ev, shots("2024-11-09 08:00")) == ""


def test_an_event_too_long_or_that_says_nothing_names_no_album():
    long = calendars.parse(ics(["DTSTART;VALUE=DATE:20240601", "DTEND;VALUE=DATE:20240901", "SUMMARY:Travaux cuisine"]))
    empty = calendars.parse(ics([*DAY, "SUMMARY:Congé"], [*DAY, "SUMMARY:Out of office"], [*DAY, "SUMMARY:Vacances !"]))
    assert calendars.name_for(long, shots("2024-07-03 14:00")) == calendars.name_for(empty, shots("2024-07-03 14:00")) == ""


# --- the address

class Answer(io.BytesIO):
    def __init__(self, data, url="https://example.test/x.ics"):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


def test_only_a_safe_address_is_opened_and_never_repeated():
    asked = []
    opened = lambda req, timeout: asked.append(req.full_url) or Answer(ics([*DAY, "SUMMARY:Lac"]).encode())
    assert [e.title for e in calendars.read("webcal://example.test/secret-1.ics", opened)] == ["Lac"] and asked == ["https://example.test/secret-1.ics"]
    for bad in ("http://example.test/secret-1.ics", "file:///C:/secret-1.ics", "secret-1"):
        with pytest.raises(calendars.Trouble) as e:
            calendars.read(bad, lambda *a, **k: pytest.fail("opened"))
        assert "secret-1" not in str(e.value)

    def fails(req, timeout):
        raise OSError("no route to " + req.full_url)
    for opener in (fails, lambda r, timeout: Answer(b"<html>sign in</html>"), lambda r, timeout: Answer(b"BEGIN:VCALENDAR", "http://example.test/")):
        with pytest.raises(calendars.Trouble) as e:
            calendars.read("https://example.test/secret-1.ics", opener)
        assert "secret-1" not in str(e.value)


# --- in a scan

@pytest.fixture
def party(tmp_path):
    for i in range(18):
        make_photo(tmp_path / "Dump" / f"p{i}.jpg", w=90, h=60, date=f"2024:07:03 20:{i:02}:00", seed=i)
    return tmp_path / "Dump", lambda **k: pipeline.Albums(tmp_path / "Pictures", library.default_layout(), **k)


def test_the_calendar_names_an_album_and_nothing_of_it_is_sent(party):
    cam, albums = party
    sent = []
    a = albums(calendar=lambda: calendars.parse(ics([*DAY, "SUMMARY:Fête du village"])))
    r = pipeline.run(job(cam, albums=a, names=3, call=lambda *x: sent.append(str(x)) or reply(), name_call=lambda *x: pytest.fail("asked")))
    assert [(e.name, e.named) for e in a.plan.events] == [("Fête du village", "calendar")]
    assert not r.trouble and not any("village" in s for s in sent)


def test_a_calendar_that_cannot_be_read_stops_nothing(party):
    cam, albums = party

    def broken():
        raise calendars.Trouble("The calendar did not answer.")
    a = albums(calendar=broken)
    r = pipeline.run(job(cam, cloud=False, albums=a))
    assert len(a.plan.events) == 1 and "calendar did not answer" in r.trouble


# --- in French

def test_the_ai_is_asked_for_a_french_name(party):
    cam, albums = party
    asked = []
    a = albums(language="fr")
    pipeline.run(job(cam, albums=a, names=3, name_call=lambda _k, _m, t: asked.append(t) or {"name": "Soirée au bord de l'eau"}))
    assert [e.name for e in a.plan.events] == ["Soirée au bord de l'eau"] and "in French" in asked[0] and "in English" not in asked[0]


def test_an_older_english_name_stays_until_a_french_one_is_asked(party):
    cam, albums = party
    pipeline.run(job(cam, albums=albums(language="en"), names=3, name_call=lambda *a: {"name": "Evening"}))
    a = albums(language="fr")
    pipeline.run(pipeline.Job(cam, albums=a))
    assert [e.name for e in a.plan.events] == ["Evening"]
    pipeline.run(job(cam, albums=a, names=3, name_call=lambda *x: {"name": "Soirée"}))
    assert [e.name for e in a.plan.events] == ["Soirée"]
    pipeline.run(job(cam, albums=a, names=3, name_call=lambda *x: pytest.fail("asked again")))
    assert [e.name for e in a.plan.events] == ["Soirée"]


def test_towns_are_named_in_french():
    from shottag import geocode
    gz = geocode.shared()
    lisbon, home = (38.72, -9.14), (50.85, 4.35)
    rows = [(None, None, lisbon)] * 20
    assert sorting.suggest_name(rows, home, gz, "fr") == "Lisbonne" and sorting.suggest_name(rows, home, gz, "en") == "Lisbon"


def test_french_is_the_first_choice_and_can_be_changed(page):     # noqa: F811
    assert settings.DEFAULTS["album_language"] == "fr" and page.language.value() == "fr"
    page.language.choose("en")
    assert settings.load()["album_language"] == "en"


# --- Settings

def qtwait(done):
    from PySide6.QtTest import QTest
    for _ in range(100):
        if done():
            return
        QTest.qWait(20)
    pytest.fail("nothing happened")


def test_a_calendar_is_tried_then_kept_with_the_keys(page, monkeypatch):     # noqa: F811
    monkeypatch.setattr(calendars, "read", lambda url, *a: calendars.parse(ics([*DAY, "SUMMARY:Lac"])) if "good" in url else (_ for _ in ()).throw(calendars.Trouble("The calendar did not answer.")))
    assert "stay on this PC" in shown(page) and page.calendar.echoMode() == page.calendar.EchoMode.Password
    page.calendar.setText("https://example.test/bad.ics")
    page.calendar_button.click()
    qtwait(lambda: "did not answer" in page.calendar_state.text())
    assert not page.store.get("calendar")
    page.calendar.setText("https://example.test/good.ics")
    page.calendar_button.click()
    qtwait(lambda: "1 event" in page.calendar_state.text())
    assert page.store["calendar"] == "https://example.test/good.ics"
    assert not settings.path().exists() or "good.ics" not in settings.path().read_text(encoding="utf-8")
    page.calendar.clear()
    page.calendar_button.click()
    assert not page.store["calendar"]


def test_two_calendars_can_be_kept(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(keys, "get", lambda p: "https://a.test/1.ics  https://b.test/2.ics" if p == "calendar" else "")
    seen = []
    monkeypatch.setattr(calendars, "read", lambda url, *a: seen.append(url) or [])
    assert calendars.source()() == [] and len(seen) == 2
    monkeypatch.setattr(keys, "get", lambda p: "")
    assert calendars.source() is None
