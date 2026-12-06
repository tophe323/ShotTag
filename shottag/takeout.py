"""Google Takeout: the JSON file Google writes beside each photo or video holds the people,
the favourite star, the date and the position Google Photos knew. ShotTag turns them into
proposals, like any other source; nothing is written before you confirm.

Takeout's file names are not simple:
- photo.jpg -> photo.jpg.json, or (since 2024) photo.jpg.supplemental-metadata.json
- the JSON name is cut at 46 characters before ".json": photo.jpg.supplemental-me.json
- duplicates: photo(1).jpg -> photo.jpg(1).json, or photo.jpg.supplemental-metadata(1).json
- edited copies have no JSON of their own: photo-edited.jpg (or -modifié, -bewerkt...) uses photo.jpg's
- very long photo names are themselves cut in the JSON name"""
import datetime as dt, json, re
from pathlib import Path
from . import proposals as P
from .scan import parse_date

LIMIT = 46
EDITED = ("-edited", "-modifié", "-modifie", "-bewerkt", "-bearbeitet", "-editado", "-modificato", "-edytowane")
SUPPLEMENTAL = ".supplemental-metadata"
DUP = re.compile(r"^(?P<base>.*?)(?P<dup>\(\d+\))$")


def _split_dup(stem):
    m = DUP.match(stem)
    return (m["base"], m["dup"]) if m else (stem, "")


def json_index(folder):
    """[(json base without its (n), (n), path)] of the Takeout JSON files in one folder."""
    out = []
    for p in Path(folder).glob("*.json"):
        base, dup = _split_dup(p.name[:-5])
        out.append((base, dup, p))
    return out


def json_for(media, index=None):
    """The Takeout JSON of a photo or video, or None."""
    media = Path(media)
    index = json_index(media.parent) if index is None else index
    stem, ext = media.stem, media.suffix
    for e in EDITED:
        if stem.lower().endswith(e):
            stem = stem[: -len(e)]
            break
    base, dup = _split_dup(stem)
    key = base + ext
    best = None
    for jbase, jdup, path in index:
        if jdup != dup:
            continue
        for full in (key + SUPPLEMENTAL, key):
            if full.startswith(jbase) and (len(jbase) >= len(key) or len(jbase) >= LIMIT):
                if best is None or len(jbase) > len(best[0]):
                    best = (jbase, path)
        # very old exports cut the photo's own name, extension included
        if len(jbase) >= LIMIT and key.startswith(jbase) and (best is None or len(jbase) > len(best[0])):
            best = (jbase, path)
    return best[1] if best else None


def read(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and ("photoTakenTime" in data or "title" in data) else None


def _position(data):
    for k in ("geoData", "geoDataExif"):
        g = data.get(k) or {}
        lat, lon = g.get("latitude"), g.get("longitude")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and (lat, lon) != (0, 0):
            return [float(lat), float(lon)]
    return None


def _date(data):
    ts = (data.get("photoTakenTime") or {}).get("timestamp")
    try:
        # Takeout gives UTC; photos keep the local time of the computer, as cameras do
        return dt.datetime.fromtimestamp(int(ts)).strftime("%Y:%m:%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return None


def propose(items):
    """Proposals from the Takeout JSON beside each item. Values the file already has are skipped."""
    out, indexes = [], {}
    for it in items:
        folder = it.path.parent
        if folder not in indexes:
            indexes[folder] = json_index(folder)
        if not indexes[folder]:
            continue
        jp = json_for(it.path, indexes[folder])
        data = read(jp) if jp else None
        if not data:
            continue
        args = dict(file=jp.name)
        mk = lambda f, new, old: P.Proposal(str(it.path), f, new, old, "takeout", args, group=it.folder)
        people = [p.get("name") for p in data.get("people") or [] if isinstance(p, dict) and p.get("name")]
        new_people = [n for n in people if n not in it.people]
        if new_people:
            out.append(mk(P.PEOPLE, new_people, it.people))
        if data.get("favorited") and it.rating < 5:
            out.append(mk(P.FAVOURITE, True, False))
        d = _date(data)
        if d and not parse_date(it.date):
            out.append(mk(P.DATE, d, it.date))
        pos = _position(data)
        if pos and not it.gps:
            out.append(mk(P.GPS, pos, None))
    return out
