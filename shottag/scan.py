"""Walks a folder and its subfolders, lists every photo and video, photos first, and reads
their date, position, favourite star and people with ExifTool. An XMP sidecar beside a file
(photo.jpg.xmp) counts as part of that file: its values win."""
import datetime as dt, os
from dataclasses import dataclass, field
from pathlib import Path
from . import config, exif


@dataclass
class Item:
    path: Path
    rel_dirs: tuple            # folder names from the library root to the file's folder
    kind: str                  # photo or video
    date: str = None           # "YYYY:MM:DD HH:MM:SS"
    gps: tuple = None          # (lat, lon)
    rating: int = 0
    people: list = field(default_factory=list)
    regions: list = field(default_factory=list)   # [{name, x, y, w, h}] normalised, centre x/y
    width: int = 0
    height: int = 0
    orientation: int = 1
    track_gps: tuple = None    # first fix of a camera's own GPS track (GoPro, DJI), not yet in the container tags
    keywords: list = field(default_factory=list)       # IPTC Keywords and XMP dc:subject, merged
    hierarchical: list = field(default_factory=list)   # XMP lr:hierarchicalSubject (Lightroom)
    place: dict = field(default_factory=dict)          # {city, state, country, cc, location} as written in the file
    iptc: bool = False         # the file already has an IPTC block
    iptc_utf8: bool = False    # ... marked as UTF-8
    error: str = ""

    @property
    def folder(self):
        return str(self.path.parent)

    @property
    def sidecar(self):
        return sidecar_of(self.path)


def sidecar_of(path):
    path = Path(path)
    return path.with_name(path.name + config.SIDECAR_SUFFIX)


def kind_of(path):
    ext = Path(path).suffix.lower()
    if ext in config.PHOTO_EXT:
        return "photo"
    if ext in config.VIDEO_EXT:
        return "video"
    return None


def list_media(root):
    """Every photo and video under root: photos first, then videos, each sorted by path."""
    root = Path(root)
    photos, videos = [], []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d != "$RECYCLE.BIN")
        for name in sorted(filenames):
            k = kind_of(name)
            if k:
                (photos if k == "photo" else videos).append(Path(dirpath) / name)
    return photos + videos


def clean_date(v):
    """ExifTool's date text, or None for empty and zero dates."""
    if not v or not isinstance(v, str):
        return None
    v = v.strip()
    if v.startswith("0000") or len(v) < 4:
        return None
    v = v.replace("-", ":", 2) if v[4:5] == "-" else v
    if "T" in v[:11]:
        v = v.replace("T", " ", 1)
    return v[:19]


def parse_date(v):
    v = clean_date(v)
    if not v:
        return None
    for fmt, n in (("%Y:%m:%d %H:%M:%S", 19), ("%Y:%m:%d %H:%M", 16), ("%Y:%m:%d", 10), ("%Y:%m", 7), ("%Y", 4)):
        try:
            return dt.datetime.strptime(v[:n], fmt)
        except ValueError:
            continue
    return None


def _coords(text):
    try:
        parts = [float(x) for x in str(text).replace(",", " ").split()]
        return (parts[0], parts[1]) if len(parts) >= 2 else None
    except ValueError:
        return None


def _list(v):
    if v is None or v == "":
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def regions_from(info):
    out = []
    if not isinstance(info, dict):
        return out
    for r in info.get("RegionList") or []:
        a = r.get("Area") or {}
        try:
            out.append(dict(name=str(r.get("Name", "")), x=float(a.get("X", 0)), y=float(a.get("Y", 0)),
                            w=float(a.get("W", 0)), h=float(a.get("H", 0)), type=r.get("Type", "")))
        except (TypeError, ValueError):
            continue
    return out


def apply_meta(item, m):
    """Fills an Item from one ExifTool record (file or sidecar). Later calls win."""
    get = lambda *ks: next((m[k] for k in ks if m.get(k) not in (None, "")), None)
    d = clean_date(get("DateTimeOriginal", "CreateDate", "DateCreated", "CreationDate"))
    if d:
        item.date = d
    lat, lon = get("GPSLatitude"), get("GPSLongitude")
    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
        item.gps = (float(lat), float(lon))
    else:
        c = _coords(get("GPSCoordinates") or "")
        if c:
            item.gps = c
    r = get("Rating")
    if r is not None:
        try:
            item.rating = int(float(r))
        except ValueError:
            pass
    p = _list(m.get("PersonInImage"))
    if p:
        item.people = p
    regs = regions_from(m.get("RegionInfo"))
    if regs:
        item.regions = regs
    o = m.get("Orientation")
    if isinstance(o, int) and 1 <= o <= 8:
        item.orientation = o
    w, h = m.get("ImageWidth"), m.get("ImageHeight")
    if isinstance(w, (int, float)) and isinstance(h, (int, float)):
        item.width, item.height = int(w), int(h)
    # Keywords add up: a sidecar's keywords join the photo's own, they do not hide them
    for k in _list(m.get("Subject")) + _list(m.get("Keywords")):
        if k not in item.keywords:
            item.keywords = item.keywords + [k]
    for k in _list(m.get("HierarchicalSubject")):
        if k not in item.hierarchical:
            item.hierarchical = item.hierarchical + [k]
    place = {k: str(v).strip() for k, v in (
        ("city", get("City")), ("state", get("Province-State", "State")),
        ("country", get("Country-PrimaryLocationName", "Country")),
        ("cc", get("Country-PrimaryLocationCode", "CountryCode")), ("location", get("Sub-location", "Location")))
        if v not in (None, "") and str(v).strip()}
    if place:
        item.place = place
    if m.get("ApplicationRecordVersion") is not None or m.get("CodedCharacterSet") is not None:
        item.iptc = True
        cs = str(m.get("CodedCharacterSet") or "")
        item.iptc_utf8 = "UTF8" in cs.upper().replace("-", "") or cs.endswith("%G")


def read_items(paths, root, et):
    """Items for these paths, with their metadata read in one ExifTool call (and one for sidecars)."""
    root = Path(root)
    items = []
    for p in paths:
        try:
            rel = Path(p).parent.relative_to(root).parts
        except ValueError:
            rel = ()
        items.append(Item(Path(p), tuple(rel), kind_of(p)))
    by = {os.path.normcase(str(i.path)): i for i in items}
    tags = config.READ_TAGS
    for m in et.read([i.path for i in items], tags, extra=("-fast2", "-api", "QuickTimeUTC", "-api", "LargeFileSupport=1")):
        it = by.get(os.path.normcase(str(Path(m.get("SourceFile", "")))))
        if it:
            apply_meta(it, m)
    # Videos with no position in their tags may carry the camera's own GPS track (GoPro GPMF, DJI)
    vids = [i for i in items if i.kind == "video" and not i.gps and i.path.suffix.lower() in config.VIDEO_WRITABLE]
    if vids:
        for m in et.read([i.path for i in vids], ["GPSLatitude", "GPSLongitude"],
                         extra=("-ee3", "-G3", "-a", "-api", "LargeFileSupport=1")):
            it = by.get(os.path.normcase(str(Path(m.get("SourceFile", "")))))
            lat = next((v for k, v in m.items() if k.endswith("GPSLatitude") and isinstance(v, (int, float))), None)
            lon = next((v for k, v in m.items() if k.endswith("GPSLongitude") and isinstance(v, (int, float))), None)
            if it and lat is not None and lon is not None and (lat, lon) != (0, 0):
                it.track_gps = (float(lat), float(lon))
    cars = [i.sidecar for i in items if i.sidecar.exists()]
    for m in et.read(cars, tags):
        src = str(Path(m.get("SourceFile", "")))
        it = by.get(os.path.normcase(src[: -len(config.SIDECAR_SUFFIX)]))
        if it:
            apply_meta(it, m)
    return items


def scan(root, progress=None, cancelled=lambda: False, et=None):
    """Every media file under root as Items, photos first."""
    paths = list_media(root)
    own = et is None
    et = et or exif.ExifTool()
    out = []
    try:
        for i in range(0, len(paths), config.SCAN_CHUNK):
            if cancelled():
                break
            out += read_items(paths[i:i + config.SCAN_CHUNK], root, et)
            if progress:
                progress(len(out), len(paths))
    finally:
        if own:
            et.close()
    return out
