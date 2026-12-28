"""Positions: towns from folder names (offline), neighbours in time, and the AI question,
which opens no connection before the cost was shown and accepted."""
import math, socket
import pytest
from PySide6.QtWidgets import QLabel
from helpers.media import make_photo, exiftool_json, exiv2_values
from shottag import folderdate, geocode, places, scan, writer, journal, ai, keys, look
from shottag.exif import ExifTool


def wait_for(true, ms=5000):
    from PySide6.QtTest import QTest
    for _ in range(ms // 10):
        if true():
            return
        QTest.qWait(10)
    pytest.fail("waited too long")


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


@pytest.fixture(scope="module")
def gz():
    return geocode.Gazetteer()


# folder name -> (country, (lat, lon)) of the first town; None: no town to propose
TOWNS = {
    "2022-05 - Malaga & Barcelona": ("ES", (36.72, -4.42)),
    "Paris 2011": ("FR", (48.85, 2.35)),
    "2009 Septembre Lisbonne": ("PT", (38.72, -9.14)),
    "3.8.2011 Brugge": ("BE", (51.21, 3.22)),
    "Bruges 2014": ("BE", (51.21, 3.22)),
    "Londres 2003": ("GB", (51.51, -0.13)),
    "New York (2016)": ("US", (40.71, -74.01)),
    "2003-2005 Erasmus Madrid": ("ES", (40.42, -3.70)),
    "Kerstmis 2011 Gent": ("BE", (51.05, 3.72)),
    "Gand 2013": ("BE", (51.05, 3.72)),
    "Anvers 2001": ("BE", (51.22, 4.40)),
    "Séville 2018": ("ES", (37.38, -5.97)),
    "Mai 2022 Rome": ("IT", (41.89, 12.48)),
    "2019 Napoli": ("IT", (40.85, 14.27)),
    "Bruxelles": ("BE", (50.85, 4.35)),
    "Été 2015 - Grèce": None,
    "Vacances 1992 Italie": None,
    "2022-05-13 Mariage Julie": None,
    "Famille": None,
    "Divers 2004": None,
    "2018 Corse": None,
}


@pytest.mark.parametrize("name", list(TOWNS))
def test_town_from_folder_name(gz, name):
    _fd, place = folderdate.parse(name)
    found = gz.find(place)
    want = TOWNS[name]
    if want is None:
        assert not found, f"{name}: {found}"
        return
    assert found, name
    assert found[0].country == want[0], (name, found[0])
    assert km((found[0].lat, found[0].lon), want[1]) < 30, (name, found[0])


def test_villages_need_a_country_from_the_path_or_the_library(gz):
    assert gz.find("ski Tignes") == []
    assert gz.find("ski Tignes", library={"FR"})[0].name == "Tignes"
    assert gz.find("Tignes France")[0].name == "Tignes"
    assert gz.find("Corse", library={"FR", "BE"}) == []


def test_library_countries_break_ties(gz):
    assert gz.find("Valencia", library={"ES", "BE"})[0].country == "ES"
    assert gz.find("Valencia Espagne")[0].country == "ES"


def test_gps_proposals_neighbour_then_folder(tmp_path, gz):
    lib = tmp_path / "lib"
    a = make_photo(lib / "2022-05 - Malaga & Barcelona" / "a.jpg", date="2022:05:14 10:00:00", gps=(36.7213, -4.4214))
    b = make_photo(lib / "2022-05 - Malaga & Barcelona" / "b.jpg", date="2022:05:14 10:40:00")
    c = make_photo(lib / "2022-05 - Malaga & Barcelona" / "c.jpg", date="2022:05:20 18:00:00")
    d = make_photo(lib / "Été 2015 - Grèce" / "d.jpg", date="2015:07:01 12:00:00")
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    props = {p.path: p for p in places.propose_gps(items, gz)}
    assert str(a) not in props and str(d) not in props
    assert props[str(b)].why == "neighbour" and props[str(b)].why_args["minutes"] == 40
    assert km(props[str(b)].new, (36.7213, -4.4214)) < 0.01
    assert props[str(c)].why == "folder_places" and props[str(c)].why_args["others"] == "Barcelona"
    assert km(props[str(c)].new, (36.72, -4.42)) < 5
    # accepted and written in the file: reads back through both readers
    for p in props.values():
        p.status = "accepted"
    with ExifTool() as et:
        plans = writer.plan(list(props.values()), {str(i.path): i for i in items}, writer.INFILE)
        writer.apply(plans, journal.Journal(), et)
    for path, p in props.items():
        m = exiftool_json(path, "GPSLatitude", "GPSLongitude")
        assert km((m["GPSLatitude"], m["GPSLongitude"]), p.new) < 0.001
        assert km(exiv2_values(path)["gps"], p.new) < 0.01


# --- AI

@pytest.mark.parametrize("provider", ["gemini", "claude"])
def test_no_network_call_before_the_cost_is_accepted(tmp_path, qapp_instance, monkeypatch, provider):
    """With the network blocked: reading, proposing, estimating and showing the cost make no connection attempt.
    Scanning makes the attempts, which fail cleanly because the network is blocked."""
    attempts = []

    def refuse(self, *a, **k):
        attempts.append(a)
        raise OSError("network blocked by the test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    real_getaddrinfo = socket.getaddrinfo

    def no_dns(host, *a, **k):
        if host not in ("localhost", "127.0.0.1", "::1", None):
            attempts.append(("dns", host))
            raise OSError("network blocked by the test")
        return real_getaddrinfo(host, *a, **k)
    monkeypatch.setattr(socket, "getaddrinfo", no_dns)
    monkeypatch.setattr(keys, "get", lambda p: "test-key-not-real")
    lib = tmp_path / "lib"
    for i in range(3):
        make_photo(lib / "Divers" / f"p{i}.jpg", seed=i)
    from shottag.ui import MainWindow
    w = MainWindow()
    w.settings["score_ai"] = provider
    w.start_scan(lib, faces=False)
    page = w.setup_page
    w.set_up(lib, add_cloud=True)
    page.organize.choose("no")
    wait_for(lambda: page.scan_button.isEnabled())
    said = " ".join(x.text() for x in page.findChildren(QLabel) if x.isVisibleTo(page))
    assert attempts == [] and "3 photos" in said and "$" in said and "faces" in said
    r = w.start_scan(lib, approval=ai.approve(look.estimate(scan.list_media(lib), provider, w.scan_model(provider))), key="k", faces=False)
    assert attempts, "after the yes, the question was attempted"
    assert r.looked == 0 and r.trouble and len(w.items) == 3
    w.close()


def test_keys_live_in_windows_credential_manager(monkeypatch):
    monkeypatch.setattr(keys, "SERVICE", "ShotTag-check-only")
    assert keys.backend_name() == "WinVaultKeyring"
    keys.set("gemini", "  abc-123  ")
    try:
        assert keys.get("gemini") == "abc-123"
    finally:
        keys.set("gemini", "")
    assert keys.get("gemini") == ""
