"""Positions for photos and videos that have none, without any network:
1. a photo taken within the hour in the same folder that has a position;
2. the town named in the folder ("2022-05 - Malaga & Barcelona"), offline.
The scenery (AI) is a third source, in ai.py, used only on request and after your yes."""
import datetime as dt
from pathlib import Path
from . import folderdate, geocode, proposals as P
from .scan import parse_date

NEIGHBOUR_MINUTES = 60


def library_countries(items, gz, sample=400):
    """Countries where the library's photos with a position were taken."""
    with_gps = [i for i in items if i.gps][:: max(1, len([i for i in items if i.gps]) // sample or 1)]
    return {gz.nearest(*i.gps).country for i in with_gps[:sample]}


def propose_gps(items, gz=None):
    gz = gz or geocode.shared()
    out, done = [], set()
    by_folder = {}
    for it in items:
        by_folder.setdefault(it.folder, []).append(it)
    # 0. the camera's own GPS track, copied where every program reads it
    for it in items:
        if not it.gps and it.track_gps:
            out.append(P.Proposal(str(it.path), P.GPS, [it.track_gps[0], it.track_gps[1]], None, "telemetry", {},
                                  group=it.folder))
            done.add(str(it.path))
    # 1. neighbours in time
    for folder, its in by_folder.items():
        located = [(parse_date(i.date), i) for i in its if i.gps and parse_date(i.date)]
        if not located:
            continue
        for it in its:
            if it.gps or str(it.path) in done:
                continue
            d = parse_date(it.date)
            if not d:
                continue
            gap, near = min(((abs((d - t).total_seconds()), n) for t, n in located), key=lambda x: x[0])
            if gap <= NEIGHBOUR_MINUTES * 60:
                out.append(P.Proposal(str(it.path), P.GPS, [near.gps[0], near.gps[1]], None, "neighbour",
                                      dict(minutes=int(round(gap / 60)), file=near.path.name), group=folder))
                done.add(str(it.path))
    # 2. the folder name
    lib = library_countries(items, gz)
    cache = {}
    for it in items:
        if it.gps or str(it.path) in done:
            continue
        key = it.rel_dirs
        if key not in cache:
            _fd, place, where = folderdate.for_path(it.above + it.rel_dirs)
            towns = gz.find(place, " ".join(it.above + it.rel_dirs), lib) if place else []
            cache[key] = (towns, place)
        towns, place = cache[key]
        if not towns:
            continue
        t = towns[0]
        args = dict(text=place, place=t.label(gz.country_names), town=t.name, cc=t.country)
        if len(towns) > 1:
            why, args = "folder_places", dict(args, others=", ".join(x.name for x in towns[1:]))
        else:
            why = "folder_place"
        out.append(P.Proposal(str(it.path), P.GPS, [t.lat, t.lon], None, why, args, group=it.folder))
    return out


def propose_address(items, gz=None):
    """City, province or state, country and its code, as text, for files that have a position
    but no place text. Looked up offline; place text already in a file is never replaced."""
    gz = gz or geocode.shared()
    out = []
    for it in items:
        if not it.gps or it.place:
            continue
        a = gz.address(*it.gps)
        if a:
            out.append(P.Proposal(str(it.path), P.PLACE, a, None, "address", {"gps": list(it.gps)}, group=it.folder))
    return out
