"""Positions for photos and videos that have none, without any network:
1. the camera's own GPS track;
2. the other photos of the same album, whoever took them (album.py): the one closest in time, or where that day's were;
3. the town the album is named after ("2022-05 - Malaga & Barcelona").
The scenery (AI) is a last source, in look.py, used only on request and after your yes."""
from . import album, folderdate, geocode, proposals as P
from .scan import parse_date
from .sorting import km

REGION_KM = 150             # a folder inside an album is a place only for a big town, or this near the album's own
FIRST_NAMES = set("""adelaide alexandria augusta aurora austin beatrice carolina caroline charlotte chelsea clara constance diego elizabeth florence
francisco georgia helena israel jackson jordan kingston laurent leon lincoln lourdes madison marcel martin mercedes milan nancy odessa orlando
paris regina roman roma salvador santiago sofia tyler valence valentine valencia vera victoria vienna""".split())     # also towns; as a folder in an album, someone


def library_countries(items, gz, sample=400):
    """Countries where the library's photos with a position were taken."""
    with_gps = [i for i in items if i.gps][:: max(1, len([i for i in items if i.gps]) // sample or 1)]
    return {gz.nearest(*i.gps).country for i in with_gps[:sample]}


def _named(gz, item, lib, people):
    """(towns, the text that names them) from the folders: the album's own name, or a folder inside it when that is
    clearly a place. A folder inside an album is mostly a friend or a camera: "Bruno" and "Luna" are also villages."""
    parts = album.parts_of(item)
    path, home = " ".join(parts), (album.scopes(parts) or [()])[0]
    _fd, text, _where = folderdate.for_path(home)
    towns = gz.find(text, path, lib) if text else []
    hint = gz.country_in(path)
    dated = folderdate.for_path(home)[0]
    if not dated:                       # "Luna" alone is no more a village than inside an album
        towns = [t for t in towns if t.population >= geocode.SMALL_TOWN or t.country in hint]
        if geocode.fold(text) in people:
            towns = []
    for part in parts[len(home):][::-1]:
        inner = folderdate.parse(part)[1]
        if not inner or album.CAMERA.match(part) or geocode.fold(inner) in people:
            continue
        found = [t for t in gz.find(inner, path, lib) if t.population >= geocode.BIG_TOWN or t.country in hint
                 or any(km((t.lat, t.lon), (o.lat, o.lon)) <= REGION_KM for o in towns)]
        if found:
            return found, inner
    return towns, text


def propose_gps(items, gz=None, dates=(), people=()):
    """dates: the date proposals of the same files: a camera whose clock is wrong is compared by its right time.
    people: the names you gave to faces: a folder with such a name is that person's."""
    gz = gz or geocode.shared()
    right, guessed = {}, {}
    for p in dates:
        if p.field == P.DATE:
            (guessed if p.why == "spread" else right)[p.path] = parse_date(p.new)
    when = lambda it: None if str(it.path) in guessed else right.get(str(it.path)) or parse_date(it.date)
    people = {geocode.fold(x) for n in people for x in (n, n.split(" ")[0])} | FIRST_NAMES
    out, cache = [], {}
    groups, around = album.groups(items)
    located = {s: album.Located([(i, tuple(i.gps or i.track_gps)) for i in files if i.gps or i.track_gps], when)
               for s, files in groups.items() if any(not i.gps for i in files)}
    lib = library_countries(items, gz)
    for it in items:
        if it.gps:
            continue
        if it.track_gps:                # the camera's own GPS track, copied where every program reads it
            out.append(P.Proposal(str(it.path), P.GPS, [it.track_gps[0], it.track_gps[1]], None, "telemetry", {}, group=it.folder))
            continue
        parts, day = album.parts_of(it), guessed.get(str(it.path))
        found = next((g for g in (located[s].guess(it, when(it), day and day.date()) for s in around[parts]) if g), None)
        if found:
            out.append(P.Proposal(str(it.path), P.GPS, list(found[0]), None, found[1], found[2], group=it.folder))
            continue
        if parts not in cache:
            cache[parts] = _named(gz, it, lib, people)
        towns, text = cache[parts]
        if towns:
            t, args = towns[0], dict(text=text, place=towns[0].label(gz.country_names), town=towns[0].name, cc=towns[0].country)
            if len(towns) > 1:
                args["others"] = ", ".join(x.name for x in towns[1:])
            out.append(P.Proposal(str(it.path), P.GPS, [t.lat, t.lon], None, "folder_places" if len(towns) > 1 else "folder_place", args,
                                  group=it.folder))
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
