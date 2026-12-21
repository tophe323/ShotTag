"""Sorting a camera folder into event albums, on an invented library (no real file or place).

The invented user lives near a made-up home position. Their camera folder holds:
- a weekend abroad (3 days, 60 photos and videos, overnight gaps), with 5 photos taken the
  morning it starts at the airport 25 km from home: edge items to confirm;
- one evening at a friend's 3 km away, 30 items in 3.5 hours: a one-day album;
- ordinary days at home: a few photos each, never an album;
- a trip that matches an album folder already under the pictures root: proposed into it."""
import datetime as dt
import random
import time
from pathlib import Path
import pytest
from shottag import library, sorting
from shottag.scan import Item

HOME = (50.70, 4.60)
AIRPORT = (50.90, 4.48)          # 24 km from home
ABROAD = (38.72, -9.14)          # far away
FRIEND = (50.72, 4.62)           # 3 km
LAYOUT = library.Layout(path="{YYYY}\\{range} - {name}", one_day="{YYYY}-{MM}-{DD}",
                        same_month="{YYYY}-{MM}-{DD} au {DD2}", other_month="{YYYY}-{MM}-{DD} au {MM2}-{DD2}",
                        other_year="{YYYY}-{MM}-{DD} au {YYYY2}-{MM2}-{DD2}")


def item(t, gps=None, ext=".jpg", jitter=0.002, rnd=random.Random(7)):
    name = t.strftime("%Y-%m-%d %H.%M.%S") + ext
    g = (gps[0] + rnd.uniform(-jitter, jitter), gps[1] + rnd.uniform(-jitter, jitter)) if gps else None
    return Item(Path("C:/Camera") / name, (), "video" if ext == ".mp4" else "photo",
                date=t.strftime("%Y:%m:%d %H:%M:%S"), gps=g)


AWAY_DAYS = {dt.date(2024, 11, d) for d in (5, 6, 7)} | {dt.date(2024, 12, 23)}


def everyday(start, days, rnd):
    """A few photos at home on ordinary days (not while away), never 16 in one go."""
    out = []
    for d in range(days):
        day = start + dt.timedelta(days=d)
        if day in AWAY_DAYS:
            continue
        for _ in range(rnd.randint(0, 4)):
            out.append(item(dt.datetime.combine(day, dt.time(rnd.randint(8, 21), rnd.randint(0, 59), rnd.randint(0, 59))),
                            HOME))
    return out


def library_items():
    rnd = random.Random(42)
    items = everyday(dt.date(2024, 10, 1), 70, rnd)
    # the weekend abroad, 2024-11-05 to 07, and its morning at the airport
    t0 = dt.datetime(2024, 11, 5, 9, 40)
    airport = [item(t0 + dt.timedelta(minutes=8 * i), AIRPORT) for i in range(5)]
    trip = []
    for day, (h0, n) in enumerate([(19, 6), (11, 30), (10, 24)]):
        for i in range(n):
            t = dt.datetime(2024, 11, 5 + day, h0) + dt.timedelta(minutes=17 * i)
            trip.append(item(t, ABROAD if i % 7 else None, ".mp4" if i % 11 == 3 else ".jpg"))   # some without GPS
    # an evening at a friend's: 30 items from 19:18 to 22:54
    evening = [item(dt.datetime(2024, 12, 23, 19, 18) + dt.timedelta(minutes=round(i * 7.4)), FRIEND,
                    ".mp4" if i in (27, 29) else ".jpg") for i in range(30)]
    # a trip in February matching an existing album
    feb = [item(dt.datetime(2025, 2, 14, 9) + dt.timedelta(hours=1.3 * i), (45.05, 6.03)) for i in range(40)]
    return items, airport, trip, evening, feb


@pytest.fixture
def root(tmp_path):
    (tmp_path / "Pictures" / "2025" / "2025-02-14 au 16 - Ski en famille").mkdir(parents=True)
    return tmp_path / "Pictures"


def by_path(events):
    return {e.folder: e for e in events}


def test_events_albums_and_edge_items(root):
    items, airport, trip, evening, feb = library_items()
    all_items = sorted(items + airport + trip + evening + feb, key=lambda i: i.date)
    plan = sorting.plan(all_items, LAYOUT, root)
    assert plan.home and abs(plan.home[0] - HOME[0]) < 0.05 and abs(plan.home[1] - HOME[1]) < 0.05
    assert len(plan.events) == 3, [(e.folder, len(e.items)) for e in plan.events]
    weekend, party, ski = sorted(plan.events, key=lambda e: e.start)
    # the weekend: every item of the three days, videos and photos without GPS included
    assert [i.path for i in weekend.items] == [i.path for i in trip]
    assert (weekend.start, weekend.end) == (dt.date(2024, 11, 5), dt.date(2024, 11, 7))
    assert weekend.folder.relative_to(root).parent == Path("2024")
    assert weekend.folder.name.startswith("2024-11-05 au 07 - ")
    assert not weekend.existing
    # the airport morning is asked about, with its reason
    assert [e.item.path for e in weekend.edge] == [i.path for i in airport]
    assert all(e.reason == "same_day_start" for e in weekend.edge)
    # the evening: one day, all 30, the two videos included
    assert [i.path for i in party.items] == [i.path for i in evening]
    assert party.folder.name.startswith("2024-12-23 - ") and party.edge == []
    # the February trip goes into the album folder that already exists
    assert ski.existing and ski.folder == root / "2025" / "2025-02-14 au 16 - Ski en famille"
    assert [i.path for i in ski.items] == [i.path for i in feb]
    # a stray picture received at home during the trip (a forwarded image) does not split it
    stray = item(dt.datetime(2024, 11, 6, 16, 5), HOME)
    again = sorting.plan(sorted(all_items + [stray], key=lambda i: i.date), LAYOUT, root)
    assert [len(e.items) for e in sorted(again.events, key=lambda e: e.start)] == [len(trip), 30, 40]
    # ordinary days stay where they are
    placed = {i.path for e in plan.events for i in e.items} | {e.item.path for ev in plan.events for e in ev.edge}
    assert not placed & {i.path for i in items}


def test_lone_pictures_and_the_way_there_are_asked_about(root):
    """A flight: a morning stop 16 km from home (not asked), the airport (asked), photos from the
    plane half-way (asked: on the way), then the stay. And at the end, one lone picture taken
    hours after the rest (asked: set apart)."""
    errand = [item(dt.datetime(2025, 2, 10, 11, 19) + dt.timedelta(minutes=6 * i), (50.62, 4.70)) for i in range(2)]
    airport = [item(dt.datetime(2025, 2, 10, 13, 9) + dt.timedelta(minutes=19 * i), AIRPORT) for i in range(5)]
    plane = [item(dt.datetime(2025, 2, 10, 17, 7), None)] + \
            [item(dt.datetime(2025, 2, 10, 17, 10) + dt.timedelta(minutes=3 * i), (45.0, 20.0)) for i in range(2)]
    stay = [item(dt.datetime(2025, 2, 10, 20, 28) + dt.timedelta(minutes=50 * i), (44.43, 26.10)) for i in range(36)]
    late = [item(dt.datetime(2025, 2, 12, 19, 47) + dt.timedelta(hours=2, minutes=20), (44.43, 26.10))]
    home_days = everyday(dt.date(2025, 1, 1), 35, random.Random(5))
    all_items = sorted(home_days + errand + airport + plane + stay + late, key=lambda i: i.date)
    [trip] = [e for e in sorting.plan(all_items, LAYOUT, root).events if e.away]
    assert [i.path for i in trip.items] == [i.path for i in stay]
    assert trip.start == dt.date(2025, 2, 10)
    asked = {e.item.path: e.reason for e in trip.edge}
    assert asked == {**{i.path: "same_day_start" for i in airport}, **{i.path: "on_the_way" for i in plane},
                     **{i.path: "set_apart" for i in late}}


def test_fifteen_items_or_fewer_is_not_an_album(root):
    small = [item(dt.datetime(2024, 3, 2, 20) + dt.timedelta(minutes=5 * i), FRIEND) for i in range(15)]
    assert sorting.plan(small, LAYOUT, root).events == []
    one_more = small + [item(dt.datetime(2024, 3, 2, 21, 20), FRIEND)]
    assert len(sorting.plan(one_more, LAYOUT, root).events) == 1


def test_files_without_a_date_in_their_metadata_use_their_name():
    i = Item(Path("C:/Camera/2021-12-23 19.18.34-2.jpg"), (), "photo")
    assert sorting.when(i) == dt.datetime(2021, 12, 23, 19, 18, 34)


def test_fifteen_thousand_files_are_sorted_in_a_measured_time(root):
    rnd = random.Random(3)
    items = []
    day = dt.date(2015, 1, 1)
    while len(items) < 15000:
        items += everyday(day, 1, rnd)
        if rnd.random() < 0.03:       # an outing now and then
            t = dt.datetime.combine(day, dt.time(14))
            items += [item(t + dt.timedelta(minutes=6 * k), (rnd.uniform(36, 60), rnd.uniform(-9, 25))) for k in range(25)]
        day += dt.timedelta(days=1)
    t = time.perf_counter()
    plan = sorting.plan(items, LAYOUT, root)
    took = time.perf_counter() - t
    log = Path(__file__).resolve().parents[1] / "docs" / "speed_history.md"      # git-ignored, like the check history
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"| {dt.datetime.now():%Y-%m-%d %H:%M} | sorting proposals | {len(items)} files | {took:.2f} s | "
                f"{len(plan.events)} albums |\n")
    assert len(items) >= 15000 and plan.events
    assert took < 30


def test_sessions_follow_real_time_across_time_zones():
    """A photo taken at 11:25 in Brussels (+01:00) and one at 13:09 in Bucharest (+02:00) are
    44 minutes apart, not 1 h 44: the same outing."""
    a = Item(Path("C:/Camera/a.jpg"), (), "photo", date="2025:02:10 11:25:49", offset="+01:00")
    b = Item(Path("C:/Camera/b.jpg"), (), "photo", date="2025:02:10 13:09:43", offset="+02:00")
    assert sorting.instant(a) == dt.datetime(2025, 2, 10, 10, 25, 49)
    assert sorting.instant(b) == dt.datetime(2025, 2, 10, 11, 9, 43)
    assert sorting.instant(b) - sorting.instant(a) < sorting.SESSION_GAP
    # the album's dates stay those of the photos' own clock
    assert sorting.when(b).date() == dt.date(2025, 2, 10)


def test_a_lone_last_picture_without_its_own_position_is_asked_about(root):
    stay = [item(dt.datetime(2024, 11, 5, 19) + dt.timedelta(hours=1.1 * i), ABROAD) for i in range(30)]
    late = item(sorting.when(stay[-1]) + dt.timedelta(hours=2, minutes=17), None)     # 2 h 17 after the last
    home_days = everyday(dt.date(2024, 9, 1), 40, random.Random(9))
    plan = sorting.plan(sorted(home_days + stay + [late], key=lambda i: i.date), LAYOUT, root)
    [trip] = plan.events
    assert [(e.item.path, e.reason) for e in trip.edge] == [(late.path, "set_apart")]


def test_the_suggested_name_is_the_city_not_its_district(root):
    """GeoNames lists districts as towns: a trip in a capital is named after the capital."""
    home_days = everyday(dt.date(2024, 9, 1), 40, random.Random(11))
    lisbon = [item(dt.datetime(2024, 11, 5, 10) + dt.timedelta(hours=1.2 * i), (38.712 + 0.004 * (i % 5), -9.13 - 0.01 * (i % 3)))
              for i in range(20)]
    [trip] = sorting.plan(sorted(home_days + lisbon, key=lambda i: i.date), LAYOUT, root).events
    assert trip.name == "Lisbon"


@pytest.mark.parametrize("code, expected", [("en", "Lisbon"), ("fr", "Lisbonne"), ("nl", "Lissabon")])
def test_the_suggested_name_is_in_the_interface_language(root, code, expected):
    from shottag import i18n
    home_days = everyday(dt.date(2024, 9, 1), 40, random.Random(11))
    lisbon = [item(dt.datetime(2024, 11, 5, 10) + dt.timedelta(hours=1.2 * i), (38.712 + 0.004 * (i % 5), -9.13 - 0.01 * (i % 3)))
              for i in range(20)]
    i18n.set_language(code)
    try:
        [trip] = sorting.plan(sorted(home_days + lisbon, key=lambda i: i.date), LAYOUT, root).events
    finally:
        i18n.set_language("en")
    assert trip.name == expected
    assert trip.folder.name.endswith(" - " + expected)


def test_the_same_people_are_a_reason_to_ask(root):
    """Pictures taken at home the morning a trip starts are asked about when the people of the
    album are on them; a picture of the same morning without them is not."""
    home_days = everyday(dt.date(2024, 9, 1), 40, random.Random(12))
    morning_with = [item(dt.datetime(2024, 11, 5, 7, 10) + dt.timedelta(minutes=5 * i), HOME) for i in range(2)]
    for i in morning_with:
        i.people = ["Ana Lopes"]
    morning_without = item(dt.datetime(2024, 11, 5, 7, 40), HOME)
    morning_without.people = ["Someone Else"]
    trip = [item(dt.datetime(2024, 11, 5, 14) + dt.timedelta(hours=1.1 * i), ABROAD) for i in range(24)]
    for i in trip[::3]:
        i.people = ["Ana Lopes", "Ben Peeters"]
    all_items = sorted(home_days + morning_with + [morning_without] + trip, key=lambda i: i.date)
    [ev] = [e for e in sorting.plan(all_items, LAYOUT, root).events if e.away]
    asked = {e.item.path: e for e in ev.edge}
    assert set(asked) == {i.path for i in morning_with}
    assert all(e.reason == "same_people" and e.people == ["Ana Lopes"] for e in asked.values())
    assert morning_without.path not in asked


def test_a_party_past_midnight_stays_on_the_day_it_started(tmp_path):
    """New Year's Eve from 20:00 to 03:00: one album, dated the 31st, in that year's folder, not
    "2026-12-31 au 2027-01-01". Anything shorter than 24 hours is dated by its first day."""
    rnd = random.Random(3)
    party = [item(dt.datetime(2026, 12, 31, 20) + dt.timedelta(minutes=25 * k), FRIEND) for k in range(18)]
    home = everyday(dt.date(2026, 11, 1), 40, rnd)
    plan = sorting.plan(sorted(home + party, key=lambda i: i.date), LAYOUT, tmp_path)
    ev = next(e for e in plan.events if e.items[0].path == party[0].path)
    assert party[-1].date.startswith("2027:01:01")
    assert ev.start == ev.end == dt.date(2026, 12, 31)
    assert ev.folder.relative_to(tmp_path).parent == Path("2026")
    assert ev.folder.name.startswith("2026-12-31 - ")
