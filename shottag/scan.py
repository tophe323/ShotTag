"""Walks a folder and its subfolders, lists every photo and video, photos first, and reads
their date, position, favourite star and people with ExifTool. An XMP sidecar beside a file
(photo.jpg.xmp) counts as part of that file: its values win."""
import datetime as dt, logging, os, re, time
from dataclasses import dataclass, field
from pathlib import Path
from . import config, exif

log = logging.getLogger("shottag")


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
    duration: float = 0.0      # a video's length, in seconds
    track_gps: tuple = None    # first fix of a camera's own GPS track (GoPro, DJI), not yet in the container tags
    keywords: list = field(default_factory=list)       # IPTC Keywords and XMP dc:subject, merged
    hierarchical: list = field(default_factory=list)   # XMP lr:hierarchicalSubject (Lightroom)
    place: dict = field(default_factory=dict)          # {city, state, country, cc, location} as written in the file
    iptc: bool = False         # the file already has an IPTC block
    iptc_utf8: bool = False    # ... marked as UTF-8
    camera: str = ""           # make, handler and encoder names: "GoPro", "DJI"...
    event: str = None          # the album's name, XMP-iptcExt:Event
    offset: str = None         # the photo's own UTC offset, "+01:00"
    faces: list = field(default_factory=list)   # people named in ShotTag's local face index (never written here)
    shottag_version: str = None                 # XMP-shottag:Version: the ShotTag that last wrote the file
    done: list = field(default_factory=list)    # XMP-shottag:Done: analyses the file went through, "seen-1"
    above: tuple = ()          # the chosen folder's own name: an event folder picked itself still dates its pictures
    roles: list = field(default_factory=list)   # XMP-shottag:Role: Cover, Favourite, Wallpaper...
    score: dict = None         # XMP-shottag:Score and its parts, as score.py makes them; None when not scored
    ran: set = field(default_factory=set)       # analyses run on it in this session (not read from the file)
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
    if isinstance(m.get("Duration"), (int, float)):
        item.duration = float(m["Duration"])
    w, h = m.get("ImageWidth"), m.get("ImageHeight")
    if isinstance(w, (int, float)) and isinstance(h, (int, float)):
        item.width, item.height = int(w), int(h)
    elif m.get("ImageSize"):
        # PNG and others have no File:ImageWidth: ExifTool's ImageSize ("1080 2400" or "1080x2400") has it
        wh = re.findall(r"\d+", str(m["ImageSize"]))
        if len(wh) >= 2:
            item.width, item.height = int(wh[0]), int(wh[1])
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
    off = m.get("OffsetTimeOriginal")
    if isinstance(off, str) and re.fullmatch(r"[+-]\d{2}:\d{2}", off.strip()):
        item.offset = off.strip()
    ev = m.get("Event")
    if isinstance(ev, dict):            # a language alternative: the default language, else any
        ev = ev.get("x-default") or next(iter(ev.values()), None)
    if ev not in (None, ""):
        item.event = str(ev)
    if m.get("Version") not in (None, ""):
        item.shottag_version = str(m["Version"])
    if "Role" in m:                     # the sidecar's list, when there is one, wins
        item.roles = [r for r in _list(m.get("Role")) if r]
    if m.get("Score") not in (None, ""):          # all of it from the same place: the sidecar's wins whole
        whole = lambda k: int(m[k]) if str(m.get(k, "")).isdigit() else None
        item.score = dict(score=whole("Score"), technique=whole("ScoreTechnique"), composition=whole("ScoreComposition"),
                          people=whole("ScorePeople"), emotion=whole("ScoreEmotion"), by=str(m.get("ScoreBy") or ""),
                          top=whole("Top"), top_by=str(m["TopBy"]) if m.get("TopBy") else None,
                          **({"kind": str(m["Kind"])} if m.get("Kind") else {}))
    for d in _list(m.get("Done")):
        if str(d) not in item.done:
            item.done = item.done + [str(d)]
    cam = " ".join(str(m.get(k) or "") for k in ("Make", "HandlerDescription", "CompressorName")).strip()
    if cam:
        item.camera = cam
    if m.get("ApplicationRecordVersion") is not None or m.get("CodedCharacterSet") is not None:
        item.iptc = True
        cs = str(m.get("CodedCharacterSet") or "")
        item.iptc_utf8 = "UTF8" in cs.upper().replace("-", "") or cs.endswith("%G")


TRACK_NAMES = re.compile(r"^(GOPR|GP\d|GH\d|GX\d|GS\d|DJI_)", re.I)


def has_track(item):
    """GoPro and DJI videos keep their GPS in a track of their own; phone videos do not."""
    return bool(TRACK_NAMES.match(item.path.name)) or any(w in item.camera.lower() for w in ("gopro", "dji"))


def read_items(paths, root, et, tracks=True, unread=None, cancelled=lambda: False, step=None):
    """Items for these paths, with their metadata read in one ExifTool call (and one for sidecars). A
    file ExifTool cannot read is left out, since what it holds is not known, and added to unread
    ({path: error}). step(n) is called when n of them are done, cancelled() asked, between two videos
    read whole."""
    root = Path(root)
    items = []
    for p in paths:
        try:
            rel = Path(p).parent.relative_to(root).parts
        except ValueError:
            rel = ()
        items.append(Item(Path(p), tuple(rel), kind_of(p), above=(root.name,) if root.name else ()))
    by = {os.path.normcase(str(i.path)): i for i in items}
    tags = config.READ_TAGS
    # -fast, not -fast2: phones and action cameras put the date and position after the video data
    found, lost = et.read_what_it_can([i.path for i in items], tags,
                                      ("-fast", "-api", "QuickTimeUTC", "-api", "LargeFileSupport=1"))
    for m in found:
        it = by.get(os.path.normcase(str(Path(m.get("SourceFile", "")))))
        if it:
            apply_meta(it, m)
    # Videos with no position in their tags may carry the camera's own GPS track (GoPro GPMF, DJI)
    # Reading a track means reading the whole video: only for action cameras and drones, not every phone clip
    vids = [i for i in items if tracks and i.kind == "video" and not i.gps
            and i.path.suffix.lower() in config.VIDEO_WRITABLE and has_track(i)]
    if vids:
        # ExifTool can fail on one video's track (seen on a DJI Avata 2 clip): that one goes without
        # One at a time: each can take a minute
        found = []
        for n, v in enumerate(vids, 1):
            if cancelled():
                break
            got, bad = et.read_what_it_can([v.path], ["GPSLatitude", "GPSLongitude"],
                                           ("-ee3", "-G3", "-a", "-api", "LargeFileSupport=1"))
            found += got
            for e in bad.values():
                v.error = f"track not readable: {e}"[:300]
            if step:
                step(len(items) - len(vids) + n)
        for m in found:
            it = by.get(os.path.normcase(str(Path(m.get("SourceFile", "")))))
            lat = next((v for k, v in m.items() if k.endswith("GPSLatitude") and isinstance(v, (int, float))), None)
            lon = next((v for k, v in m.items() if k.endswith("GPSLongitude") and isinstance(v, (int, float))), None)
            if it and lat is not None and lon is not None and (lat, lon) != (0, 0):
                it.track_gps = (float(lat), float(lon))
    cars = [i.sidecar for i in items if i.sidecar.exists()]
    found, bad = et.read_what_it_can(cars, tags)
    lost.update({p[: -len(config.SIDECAR_SUFFIX)]: e for p, e in bad.items()})
    for m in found:
        src = str(Path(m.get("SourceFile", "")))
        it = by.get(os.path.normcase(src[: -len(config.SIDECAR_SUFFIX)]))
        if it:
            apply_meta(it, m)
    if unread is not None:
        unread.update(lost)
    return [i for i in items if str(i.path) not in lost]


def scan(root, progress=None, cancelled=lambda: False, et=None, tracks=True, unread=None):
    """Every media file under root as Items, photos first. tracks=False skips reading GoPro and
    drone videos in full for their GPS track (sorting does not need it, and it is slow)."""
    paths = list_media(root)
    log.info("Reading %d files in %s", len(paths), root)
    own = et is None
    et = et or exif.ExifTool()
    out = []
    try:
        for i in range(0, len(paths), config.SCAN_CHUNK):
            if cancelled():
                break
            t = time.monotonic()
            out += read_items(paths[i:i + config.SCAN_CHUNK], root, et, tracks, unread, cancelled,
                              progress and (lambda n, i=i: progress(i + n, len(paths))))
            done = min(i + config.SCAN_CHUNK, len(paths))
            log.info("Read %d of %d (%.1f s)", done, len(paths), time.monotonic() - t)
            if progress:
                progress(done, len(paths))
    finally:
        if own:
            et.close()
    return out


def scan_folders(folders, progress=None, cancelled=lambda: False, et=None, unread=None):
    """Several folders (albums just made), each read with its parent as the root, so the album's
    own name counts as a folder name for its date."""
    jobs = [(p, Path(f).parent) for f in folders for p in list_media(f)]
    own = et is None
    et = et or exif.ExifTool()
    out = []
    try:
        for i in range(0, len(jobs), config.SCAN_CHUNK):
            if cancelled():
                break
            chunk = jobs[i:i + config.SCAN_CHUNK]
            by_root = {}
            for p, r in chunk:
                by_root.setdefault(r, []).append(p)
            for r, paths in by_root.items():
                out += read_items(paths, r, et, unread=unread, cancelled=cancelled)
            if progress:
                progress(min(i + config.SCAN_CHUNK, len(jobs)), len(jobs))
    finally:
        if own:
            et.close()
    return out
