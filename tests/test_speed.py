"""Reading a generated library of 10,000 files (100 folders, photos and a few videos) and making
its date and place proposals takes under 5 minutes."""
import time
import pytest
from helpers.media import make_photo
from helpers import videos as V
from shottag import scan, proposals as P, places
from shottag.exif import ExifTool

FOLDERS = ["2022-05 - Malaga & Barcelona", "Été 2015 - Grèce", "Noël 2010", "1987 - Vacances Espagne",
           "Paris 2011", "Divers", "2019_07_14 Feu d'artifice", "Kerstmis 2011 Gent", "Londres 2003", "IMG"]


@pytest.fixture(scope="module")
def big_library(tmp_path_factory):
    lib = tmp_path_factory.mktemp("speed") / "lib"
    clip = V.make_video(lib.parent / "clip.mp4")
    n = 0
    for f in range(100):
        folder = lib / f"{f // 10:02d}" / f"{FOLDERS[f % len(FOLDERS)]} {f}"
        for i in range(100):
            if i == 99:
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"VID_{i}.mp4").write_bytes(clip.read_bytes())
            else:
                make_photo(folder / f"IMG_{i:04d}.jpg", w=16, h=12, seed=n,
                           date=None if i % 3 else f"20{10 + f % 10}:0{1 + i % 9}:1{i % 9} 12:00:00",
                           gps=(48.85, 2.35) if i % 7 == 0 else None)
            n += 1
    return lib


def test_10000_files_read_in_under_5_minutes(big_library):
    t = time.perf_counter()
    with ExifTool() as et:
        items = scan.scan(big_library, et=et)
    dates = P.propose_dates(items)
    gps = places.propose_gps(items)
    took = time.perf_counter() - t
    print(f"10,000 files: {took:.1f} s, {len(dates)} dates, {len(gps)} places proposed")
    assert len(items) == 10000
    assert sum(i.kind == "video" for i in items) == 100
    assert items[0].kind == "photo" and items[-1].kind == "video"      # photos first
    assert dates and gps
    assert took < 300
