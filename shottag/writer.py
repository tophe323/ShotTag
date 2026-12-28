"""Turns accepted proposals into writes, and puts them back.

Two modes:
- sidecar: the original is never opened for writing. Values go into photo.jpg.xmp beside it.
- in-file: ExifTool writes a new file with the new metadata; once every value reads back from
  it, the journal keeps the bytes that differ (the old metadata, usually a few kilobytes) and the
  new file replaces the original. No copy of the original is kept. The picture data stays byte
  for byte the same, and undo rebuilds the original exactly from those bytes.

plan() is the dry run: it says what would change in each file and touches nothing.
apply() writes, reads every value back, and journals each file before moving on.
undo() restores each file of a batch and checks the result by hash."""
import hashlib, json, os, shutil, struct
from dataclasses import dataclass, field
from pathlib import Path
from . import config, exif, journal as journal_mod, proposals as P
from .proposals import DATE, GPS, PEOPLE, FAVOURITE, REGIONS, PLACE, KEYWORDS, EVENT, WORDS, ROLES, SCORE, ABOUT
from .scan import kind_of, sidecar_of

SIDECAR, INFILE = "sidecar", "infile"

# Results, stored in English and translated when shown
MESSAGES = [t for t in (
    "Written in the file.",
    "Written in the sidecar {name}.",
    "Not possible: a {ext} file cannot store this. Nothing was written.",
    "Already in the file. Nothing was written.",
    "Failed, file restored: {error}",
    "Failed and the file could NOT be restored: {error}",
    "Read back different from what was written: {problems}",
    "Restored.",
    "Not restored: the file changed after ShotTag wrote it.",
    "Not restored: its backup is missing or damaged.",
    "Not restored: the restored file does not match the original's hash.",
    # why an in-file write was stopped before it replaced the original (shown inside "Failed...")
    "the picture or video data would have changed, so the original was left as it was",
    "the picture could not be checked in this type of file, so the original was left as it was",
)]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def hash_or_none(path):
    return sha256(path) if Path(path).exists() else None


@dataclass
class FilePlan:
    path: Path
    mode: str
    kind: str
    changes: list = field(default_factory=list)       # [(field, old, new)]
    proposals: list = field(default_factory=list)
    possible: bool = True
    message: str = ""
    message_args: dict = field(default_factory=dict)
    hierarchical: bool = False     # the file uses Lightroom's hierarchicalSubject: names go there too
    iptc_utf8: bool = True         # the IPTC block may be marked UTF-8 (new, or already UTF-8)
    marks: list = field(default_factory=list)   # ShotTag's mark (XMP-shottag:Done), written with the changes
    gone: bool = False             # the file was deleted or moved before it could be written

    @property
    def target(self):
        return sidecar_of(self.path) if self.mode == SIDECAR else self.path


def can_hold(path, mode):
    ext = Path(path).suffix.lower()
    if mode == SIDECAR:
        return True
    return ext in config.PHOTO_WRITABLE or ext in config.VIDEO_WRITABLE


def _merge_regions(existing, new):
    out = [dict(r) for r in existing]
    for r in new:
        if not any(o.get("name") == r["name"] and abs(o["x"] - r["x"]) < 0.02 and abs(o["y"] - r["y"]) < 0.02 for o in out):
            out.append(dict(r))
    return out


def plan(proposals, items, mode):
    """Dry run. proposals: accepted Proposal objects. items: {path: Item}. Returns FilePlans."""
    by_file = {}
    for p in proposals:
        by_file.setdefault(p.path, []).append(p)
    plans = []
    for path, props in by_file.items():
        it = items.get(path)
        fp = FilePlan(Path(path), mode, kind_of(path), proposals=props)
        if not can_hold(path, mode):
            fp.possible = False
            fp.message = "Not possible: a {ext} file cannot store this. Nothing was written."
            fp.message_args = dict(ext=Path(path).suffix.upper().lstrip("."))
        merged = {}
        gone = set()                         # names you replaced in this photo
        seen = []                            # keywords for what is seen
        for p in props:
            if p.field == PEOPLE:
                merged.setdefault(PEOPLE, list(it.people if it else []))
                for n in (p.new if isinstance(p.new, list) else [p.new]):
                    if n not in merged[PEOPLE]:
                        merged[PEOPLE].append(n)
            elif p.field == REGIONS:
                there, was = merged.get(REGIONS, it.regions if it else []), p.why_args.get("was")
                if was:                       # this very face had another name: it is replaced, not joined
                    there = [r for r in there if not (r.get("name") == was and abs(r["x"] - p.new["x"]) < p.new["w"] / 2
                                                      and abs(r["y"] - p.new["y"]) < p.new["h"] / 2)]
                    if not any(r.get("name") == was for r in there):
                        gone.add(was)
                        merged[PEOPLE] = [n for n in merged.get(PEOPLE, it.people if it else []) if n != was]
                merged[REGIONS] = _merge_regions(there, p.new if isinstance(p.new, list) else [p.new])
                names = merged.setdefault(PEOPLE, list(it.people if it else []))
                for r in (p.new if isinstance(p.new, list) else [p.new]):
                    if r["name"] not in names:
                        names.append(r["name"])
            elif p.field == WORDS:
                seen += p.new
            elif p.field == ROLES:
                roles = P.check_roles(p.new if isinstance(p.new, list) else [p.new])
                if roles != P.check_roles(it.roles if it else []):
                    merged[ROLES] = roles
            elif p.field == SCORE:
                if p.new != (it.score if it else None):
                    merged[SCORE] = p.new
            elif p.field == ABOUT:
                if not (it and it.about):         # nor is a description
                    merged[ABOUT] = p.new
            elif p.field == PLACE:
                if not (it and it.place):         # place text already in the file is never overwritten
                    merged[PLACE] = p.new
            else:
                merged[p.field] = p.new
        # Every name also becomes a keyword, as Lightroom does, and so does what is seen.
        # Keywords already there stay, none twice.
        kw = [k for k in (it.keywords if it else []) if k not in gone]
        added = []
        for n in merged.get(PEOPLE, []) + seen:
            if n not in kw and n not in added:
                added.append(n)
        if added or gone:
            merged[KEYWORDS] = kw + added
        if it:
            # "score" is marked only with a score: a rejected one can be asked for again
            fp.marks = P.merged_marks(it.done, set(it.ran) | ({"score"} if any(p.field == SCORE for p in props) else set()))
            fp.hierarchical = bool(it.hierarchical)
            fp.iptc_utf8 = not it.iptc or it.iptc_utf8
        old = {DATE: it.date if it else None, GPS: list(it.gps) if it and it.gps else None,
               PEOPLE: it.people if it else [], FAVOURITE: bool(it and it.rating >= config.FAVOURITE_RATING),
               REGIONS: it.regions if it else [], KEYWORDS: it.keywords if it else [], PLACE: None,
               EVENT: it.event if it else None, ROLES: it.roles if it else [],
               SCORE: it.score if it else None, ABOUT: it.about if it else None}
        for f, v in merged.items():
            fp.changes.append((f, old.get(f), v))
        if fp.possible and not fp.changes:
            fp.possible = False
            fp.message = "Already in the file. Nothing was written."
        plans.append(fp)
    return plans


def _esc(s):
    """ExifTool structure value escaping."""
    s = str(s)
    for c in "|,]}[{":
        s = s.replace(c, "|" + c)
    return s


def _regions_value(regions, width, height):
    rl = ",".join("{Area={X=%.6f,Y=%.6f,W=%.6f,H=%.6f,Unit=normalized},Name=%s,Type=Face}"
                  % (r["x"], r["y"], r["w"], r["h"], _esc(r["name"])) for r in regions)
    dims = "AppliedToDimensions={W=%d,H=%d,Unit=pixel}," % (width, height) if width and height else ""
    return "{%sRegionList=[%s]}" % (dims, rl)


SCORE_TAGS = (("Score", "score"), ("ScoreTechnique", "technique"), ("ScoreComposition", "composition"),
              ("ScorePeople", "people"), ("ScoreEmotion", "emotion"), ("ScoreBy", "by"), ("Top", "top"), ("TopBy", "top_by"),
              ("Kind", "kind"))


def assignments(fp, width=0, height=0):
    """ExifTool arguments for one file plan."""
    ext = fp.path.suffix.lower()
    side = fp.mode == SIDECAR
    video = fp.kind == "video"
    xmp_only = side or ext == ".gif"
    iptc = not side and ext in config.IPTC_EXT
    a = []
    wrote_iptc = False
    for f, old, new in fp.changes:
        if f == DATE:
            if xmp_only:
                a += [f"-XMP-exif:DateTimeOriginal={new}", f"-XMP-photoshop:DateCreated={new}", f"-XMP-xmp:CreateDate={new}"]
            elif video:
                a += [f"-QuickTime:CreateDate={new}", f"-Keys:CreationDate={new}"]
            else:
                a += [f"-EXIF:DateTimeOriginal={new}", f"-EXIF:CreateDate={new}"]
        elif f == GPS:
            lat, lon = float(new[0]), float(new[1])
            if xmp_only:
                a += [f"-XMP-exif:GPSLatitude={lat:.7f}", f"-XMP-exif:GPSLongitude={lon:.7f}"]
            elif video:
                a += [f"-Keys:GPSCoordinates#={lat:.7f} {lon:.7f} 0", f"-UserData:GPSCoordinates#={lat:.7f} {lon:.7f}"]
            else:
                a += [f"-EXIF:GPSLatitude={abs(lat):.7f}", f"-EXIF:GPSLatitudeRef={'N' if lat >= 0 else 'S'}",
                      f"-EXIF:GPSLongitude={abs(lon):.7f}", f"-EXIF:GPSLongitudeRef={'E' if lon >= 0 else 'W'}"]
        elif f == FAVOURITE:
            a.append(f"-XMP-xmp:Rating={config.FAVOURITE_RATING if new else 0}")
        elif f == PEOPLE:
            a += [f"-XMP-iptcExt:PersonInImage={n}" for n in new] or ["-XMP-iptcExt:PersonInImage="]
        elif f == REGIONS:
            a.append("-XMP-mwg-rs:RegionInfo=" + _regions_value(new, width, height))
        elif f == KEYWORDS:
            # "-=" then "+=": adds the name once, and leaves every other keyword where it is.
            # A sidecar gets the whole list: the photo's own keywords, then the new names.
            tags = ["XMP-dc:Subject"] + (["IPTC:Keywords"] if iptc else []) + (["XMP-lr:HierarchicalSubject"] if fp.hierarchical else [])
            for n in [k for k in old or [] if k not in new]:        # a name you replaced
                a += [f"-{t}-={n}" for t in tags]
                wrote_iptc = wrote_iptc or iptc
            for n in (new if side else [k for k in new if k not in (old or [])]):
                for t in tags:
                    a += [f"-{t}-={n}", f"-{t}+={n}"]
                wrote_iptc = wrote_iptc or iptc
        elif f == EVENT:
            a.append(f"-XMP-iptcExt:Event={new}")
        elif f == ROLES:
            a += [f"-XMP-shottag:Role={r}" for r in new] or ["-XMP-shottag:Role="]
        elif f == SCORE:         # an empty value removes the tag: nobody in the photo, or no longer in the top
            a += [f"-XMP-shottag:{t}={'' if new.get(k) is None else new[k]}" for t, k in SCORE_TAGS]
        elif f == ABOUT:
            tags = ["XMP-dc:Description"] + (["IPTC:Caption-Abstract"] if iptc else []) + ([] if xmp_only or video else ["EXIF:ImageDescription"])
            a += [f"-{t}={new}" for t in tags]
            wrote_iptc = wrote_iptc or iptc
        elif f == PLACE:
            pairs = [("XMP-photoshop:City", "city"), ("XMP-photoshop:State", "state"),
                     ("XMP-photoshop:Country", "country"), ("XMP-iptcCore:CountryCode", "cc")]
            if iptc:
                pairs += [("IPTC:City", "city"), ("IPTC:Province-State", "state"),
                          ("IPTC:Country-PrimaryLocationName", "country"), ("IPTC:Country-PrimaryLocationCode", "cc")]
                wrote_iptc = True
            a += [f"-{t}={new[k]}" for t, k in pairs if new.get(k)]
    if wrote_iptc and fp.iptc_utf8:
        a.append("-IPTC:CodedCharacterSet=UTF8")
    if a:   # ShotTag's mark goes with every change, never alone
        a.append(f"-XMP-shottag:Version={config.VERSION}")
        a += [f"-XMP-shottag:Done={d}" for d in fp.marks] or ["-XMP-shottag:Done="]
    return a


def read_back(et, target, kind):
    extra = ("-api", "QuickTimeUTC") if kind == "video" else ()
    from .config import READ_TAGS
    from .scan import Item, apply_meta
    it = Item(Path(target), (), kind)
    for m in et.read([target], READ_TAGS, extra=extra):
        apply_meta(it, m)
    return it


def compare(fp, it):
    """Problems between what the plan wrote and what reads back (English)."""
    probs = []
    for f, _old, new in fp.changes:
        if f == DATE and (it.date or "")[:19] != new[:19]:
            probs.append(f"date {it.date} != {new}")
        elif f == GPS and (not it.gps or abs(it.gps[0] - new[0]) > 1e-5 or abs(it.gps[1] - new[1]) > 1e-5):
            probs.append(f"gps {it.gps} != {new}")
        elif f == FAVOURITE and (it.rating >= config.FAVOURITE_RATING) != bool(new):
            probs.append(f"rating {it.rating}")
        elif f == PEOPLE and sorted(it.people) != sorted(new):
            probs.append(f"people {it.people} != {new}")
        elif f == REGIONS and sorted(r["name"] for r in it.regions) != sorted(r["name"] for r in new):
            probs.append("regions")
        elif f == ROLES and sorted(it.roles) != sorted(new):
            probs.append(f"roles {it.roles} != {new}")
        elif f == SCORE and it.score != new:
            probs.append(f"score {it.score} != {new}")
        elif f == EVENT and it.event != new:
            probs.append(f"event {it.event} != {new}")
        elif f == KEYWORDS and (any(k not in it.keywords for k in new) or any(k in it.keywords for k in _old or [] if k not in new)):
            probs.append(f"keywords {it.keywords} != {new}")
        elif f == ABOUT and it.about != new:
            probs.append(f"description {it.about} != {new}")
        elif f == PLACE and any(it.place.get(k) != v for k, v in new.items() if v):
            probs.append(f"place {it.place} != {new}")
    if fp.changes:
        if it.shottag_version != config.VERSION:
            probs.append(f"ShotTag version {it.shottag_version} != {config.VERSION}")
        if sorted(it.done) != sorted(fp.marks):
            probs.append(f"ShotTag marks {it.done} != {fp.marks}")
    return probs


CHUNK = 1 << 20


def _gif_picture(data):
    """A GIF's picture without its metadata: everything except comment blocks and the XMP
    application block, which are where ExifTool writes. None if the file is not a GIF."""
    if data[:6] not in (b"GIF87a", b"GIF89a"):
        return None
    # "GIF87a" and "GIF89a" are the same picture: ExifTool moves an 87a file to 89a when it adds XMP
    out = bytearray(b"GIF" + data[6:13])
    i = 13
    flags = data[10]
    if flags & 0x80:
        n = 3 * (2 << (flags & 7))
        out += data[i:i + n]
        i += n

    def sub_blocks(j):
        while True:
            size = data[j]
            j += 1 + size
            if size == 0:
                return j
    while i < len(data):
        kind = data[i]
        if kind == 0x3B:                        # trailer
            out += b";"
            return bytes(out)
        if kind == 0x21:                        # extension: label, then sub-blocks
            label = data[i + 1]
            end = sub_blocks(i + 2)
            metadata = label == 0xFE or (label == 0xFF and data[i + 3:i + 11] == b"XMP Data")
            if not metadata:
                out += data[i:end]
            i = end
        elif kind == 0x2C:                      # image: descriptor, local colours, LZW data
            f = data[i + 9]
            j = i + 10
            if f & 0x80:
                j += 3 * (2 << (f & 7))
            end = sub_blocks(j + 1)
            out += data[i:end]
            i = end
        else:
            return None                          # not a GIF block: cannot be checked
    return None


def picture_hash(et, path):
    """SHA-256 of the picture or video data alone, without metadata, or None when it cannot be
    computed. ExifTool's ImageDataHash covers JPEG, TIFF and TIFF-based RAW, PNG, WebP, HEIC,
    CR3, RAF, MOV and MP4; GIF is read here."""
    path = Path(path)
    if path.suffix.lower() == ".gif":
        pic = _gif_picture(path.read_bytes())
        return hashlib.sha256(pic).hexdigest() if pic else None
    out, _err = et.execute("-api", "ImageHashType=SHA256", "-s3", "-ImageDataHash", str(path))
    h = out.strip()
    return h if len(h) == 64 else None


def _first_difference(x, y):
    """Index of the first byte where x and y differ, within their common length."""
    n = min(len(x), len(y))
    lo = 0
    step = 4096
    while lo < n and x[lo:lo + step] == y[lo:lo + step]:
        lo += step
    lo = min(lo, n)
    while lo < n and x[lo] == y[lo]:
        lo += 1
    return lo


def changed_span(old, new):
    """(prefix, suffix): how many bytes the two files share at their start and at their end.
    ExifTool changes metadata only, so what lies between is small: the old metadata."""
    so, sn = Path(old).stat().st_size, Path(new).stat().st_size
    limit = min(so, sn)
    pre = 0
    with open(old, "rb") as a, open(new, "rb") as b:
        while pre < limit:
            x, y = a.read(CHUNK), b.read(CHUNK)
            if x == y and x:
                pre += len(x)
                continue
            pre += _first_difference(x, y)
            break
        pre = min(pre, limit)
        suf = 0
        room = limit - pre
        while suf < room:
            n = min(CHUNK, room - suf)
            a.seek(so - suf - n)
            b.seek(sn - suf - n)
            x, y = a.read(n), b.read(n)
            if x == y:
                suf += n
                continue
            suf += _first_difference(x[::-1], y[::-1])
            break
    return pre, suf


def _read_range(path, start, end):
    with open(path, "rb") as f:
        f.seek(start)
        return f.read(end - start)


# --- Videos. An action camera writes its tags after the video data, or leaves room before it; ExifTool puts them
# elsewhere, and the data itself, untouched, sits at another place of the file. Between the first and the last byte
# that differ lies then the whole video: the journal says where the data went instead of keeping a copy of it.

class _File:
    """The bytes of a file, or of the file as it was before a write (from the present one and the old bytes)."""

    def __init__(self, path, keep_start=None, keep_end=0, patch=b""):
        self.path, self.now = path, Path(path).stat().st_size
        self.runs = [(None, 0, self.now)] if keep_start is None else \
            [(None, 0, keep_start), (patch, 0, len(patch)), (None, self.now - keep_end, keep_end)]
        self.size = sum(n for _b, _a, n in self.runs)
        self.f = open(path, "rb")

    def read(self, at, n):
        out = b""
        for data, start, length in self.runs:
            if at < length and n:
                k = min(n, length - at)
                if data is None:
                    self.f.seek(start + at)
                    out += self.f.read(k)
                else:
                    out += data[start + at:start + at + k]
                at, n = at + k, n - k
            at -= min(at, length)
        return out

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self.f.close()


def _video_data(f):
    """[(start, length)] of the video data (the mdat boxes) of an MP4 or MOV file."""
    out, at = [], 0
    while at + 8 <= f.size:
        size, kind = struct.unpack(">I4s", f.read(at, 8))
        head = 8
        if at == 0 and kind not in (b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot"):
            return []
        if size == 1:
            size, head = struct.unpack(">Q", f.read(at + 8, 8))[0], 16
        size = size or f.size - at
        if size < head:
            break
        if kind == b"mdat":
            out.append((at + head, min(size, f.size - at) - head))
        at += size
    return out


def moved_parts(old, new, pre, suf):
    """(parts, patch) for the bytes between pre and suf of the old file when most of them are in the new one at
    another place, else None. parts: [[place in the new file, or -1 for the next bytes of patch, how many]]."""
    end, spans = old.size - suf, []
    if end - pre < 1 << 16:
        return None
    new_data = _video_data(new)
    for k, (start, n) in enumerate(_video_data(old)):
        lo, hi = max(start, pre), min(start + n, end)
        if hi - lo < 1 << 16:
            continue
        same = [b for b in new_data[k:k + 1] + new_data if b[1] == n][:3]
        for at, _n in same:
            shift = at - start
            if all(old.read(x, min(CHUNK, hi - x)) == new.read(x + shift, min(CHUNK, hi - x)) for x in range(lo, hi, CHUNK)):
                spans.append((lo, hi, lo + shift))
                break
    if not spans:
        return None
    parts, patch, at = [], b"", pre
    for lo, hi, there in sorted(spans) + [(end, end, None)]:
        if lo > at:
            parts.append([-1, lo - at])
            patch += old.read(at, lo - at)
        if hi > lo:
            parts.append([there, hi - lo])
        at = hi
    return parts, patch


def _was(current, keep_start, keep_end, patch, parts=None):
    """The file as it was, piece by piece: the present file's unchanged start and end around the old bytes."""
    size = Path(current).stat().st_size
    with open(current, "rb") as src:
        def there(at, n):
            src.seek(at)
            while n:
                chunk = src.read(min(CHUNK, n))
                if not chunk:
                    return
                yield chunk
                n -= len(chunk)
        yield from there(0, keep_start)
        at = 0
        for place, n in json.loads(parts) if parts else [[-1, len(patch)]]:
            if place < 0:
                yield patch[at:at + n]
                at += n
            else:
                yield from there(place, n)
        yield from there(size - keep_end, keep_end)


def _rebuild(current, keep_start, keep_end, patch, parts=None):
    """The file as it was, written to a temporary file next to it, to be swapped in."""
    current = Path(current)
    tmp = current.with_name(current.stem + ".shottag-undo" + current.suffix)
    with open(tmp, "wb") as out:
        for piece in _was(current, keep_start, keep_end, patch, parts):
            out.write(piece)
    return tmp


BIG = 1_000_000                 # an entry worth making smaller
_BIG_ROWS = "FROM entries WHERE parts IS NULL AND status='written' AND length(patch)>=?"


def can_shrink(journal):
    """How many bytes the journal keeps for videos, that the videos themselves still hold."""
    return journal.db.execute("SELECT SUM(length(patch)) " + _BIG_ROWS, (BIG,)).fetchone()[0] or 0


def shrink(journal, least=BIG, progress=None, cancelled=lambda: False):
    """Large entries of older versions, kept again the small way. Each is checked first: the old file made from the
    small entry must be the old file to the last bit. No photo or video is written to. Returns (bytes freed, how many
    stay as they are: changed since, or not there)."""
    rows = journal.db.execute("SELECT id, batch, target, keep_start, keep_end, before_hash, after_hash, undone " + _BIG_ROWS, (least,)).fetchall()
    freed, left, roots = 0, 0, set()
    for k, (eid, batch, target, start, end, before, after, undone) in enumerate(rows):
        if progress:
            progress(k, len(rows))
        if cancelled():
            left += len(rows) - k
            break
        patch = journal.blobs(eid)[1]
        if undone:                              # put back already: its old bytes serve nothing any more
            parts, small = [], b""
        else:
            got = None
            try:
                if hash_or_none(target) == after:
                    with _File(target, start, end, patch) as old, _File(target) as new:
                        got = moved_parts(old, new, start, end)
            except OSError:                     # its drive is not there now
                pass
            if not got:
                left += 1
                continue
            parts, small = got
            h = hashlib.sha256()
            for piece in _was(target, start, end, small, json.dumps(parts)):
                h.update(piece)
            if h.hexdigest() != before:
                left += 1
                continue
        journal.update(eid, patch=small, parts=json.dumps(parts))
        freed += len(patch) - len(small)
        roots.add(journal.batch_root(batch))
    if freed:
        journal.db.execute("VACUUM")
    for root in roots - {""}:
        try:
            if journal_mod.copy_path(root).is_file():
                journal.export(root, tidy=True)
        except Exception as e:                  # a drive that is not there: its copy is made small next time
            journal.copy_error = str(e)
    return freed, left


def _copy_exact(src, dst):
    """Used only to undo entries written by ShotTag 0.1 betas, which kept a backup copy."""
    tmp = Path(str(dst) + ".shottag-tmp")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


GONE = "Skipped: the file was deleted or moved meanwhile."


def apply(plans, journal=None, et=None, root="", progress=None, size_of=None, cancelled=lambda: False, batch=None, run=None):
    """Writes every possible plan. Returns the batch id. Each FilePlan gets .message. One file's trouble
    never stops the others: a file that is no longer there is skipped, and its plan says so (.gone).
    Stopped by cancelled(), the plans that are left keep no message and their proposals stay accepted.
    batch: goes on with that one. run: the same for everything one Apply does."""
    journal = journal or journal_mod.Journal()
    own = et is None
    et = et or exif.ExifTool()
    mode = plans[0].mode if plans else SIDECAR
    batch = batch or journal.new_batch(mode, root, run)
    try:
        for i, fp in enumerate(plans):
            if progress:
                progress(i, len(plans))
            if cancelled():
                break
            if not fp.possible:
                journal.add(batch, path=str(fp.path), target="", mode=fp.mode, status="impossible",
                            message=fp.message, changes=fp.changes)
                continue
            try:
                if fp.path.exists():
                    _apply_one(fp, journal, et, batch, size_of)
            except Exception as e:          # unreadable, locked by another program...
                fp.message, fp.message_args = "Not written: {error}", dict(error=str(e))
                journal.add(batch, path=str(fp.path), target=str(fp.target), mode=fp.mode, status="failed",
                            message=str(e), changes=fp.changes)
            if not fp.message.startswith("Written") and not fp.path.exists():
                fp.gone, fp.message, fp.message_args = True, GONE, {}
                journal.add(batch, path=str(fp.path), target=str(fp.target), mode=fp.mode, status="gone",
                            message=GONE, changes=fp.changes)
            for p in fp.proposals:
                p.status = "written" if fp.message.startswith("Written") else "failed"
                p.result = fp.message
    finally:
        if own:
            et.close()
    keep_copy(journal, batch)
    return batch


def keep_copy(journal, batch):
    """After a batch (or its undo): the folder's batches are copied beside the photos, so undo
    still works if the journal on this computer is lost. A copy that cannot be written (a read-only
    drive) does not stop anything; journal.copy_error says why."""
    journal.copy_error = None
    root = journal.batch_root(batch)
    if not root:
        return None
    try:
        return journal.export(root)
    except Exception as e:      # read-only folder, full disk, locked file
        journal.copy_error = str(e)
        return None


def _apply_one(fp, journal, et, batch, size_of):
    target = fp.target
    w, h = size_of(fp.path) if size_of else (0, 0)
    args = assignments(fp, w, h)
    extra = ("-api", "QuickTimeUTC") if fp.kind == "video" else ()
    entry = dict(path=str(fp.path), target=str(target), mode=fp.mode, changes=fp.changes)
    if fp.mode == SIDECAR:
        existed = target.exists()
        blob = target.read_bytes() if existed else None
        entry.update(existed=int(existed), before_blob=blob, before_hash=hash_or_none(target),
                     media_hash=sha256(fp.path))
        try:
            if existed:
                et.write(target, args, extra)
            else:
                out, err = et.execute("-o", str(target), *extra, *args)
                if not target.exists():
                    raise exif.ExifToolError(err.strip() or out.strip() or "sidecar not created")
                if exif.refused(err):
                    raise exif.ExifToolError("; ".join(exif.refused(err)))
            probs = compare(fp, read_back(et, target, fp.kind))
            if probs:
                raise exif.ExifToolError("; ".join(probs))
        except Exception as e:      # put the sidecar back as it was
            if existed:
                target.write_bytes(blob)
            else:
                target.unlink(missing_ok=True)
            fp.message, fp.message_args = "Failed, file restored: {error}", dict(error=str(e))
            journal.add(batch, status="failed", message=str(e), **entry)
            return
        fp.message, fp.message_args = "Written in the sidecar {name}.", dict(name=target.name)
        journal.add(batch, status="written", after_hash=sha256(target), message=fp.message, **entry)
        return
    # In-file: ExifTool writes a new file next to the original; it is read back and checked, the
    # journal keeps the bytes that differ (the old metadata), then the new file replaces the original.
    # No copy of the original is kept.
    before = sha256(fp.path)
    new = fp.path.with_name(fp.path.stem + ".shottag-new" + fp.path.suffix)
    new.unlink(missing_ok=True)
    entry.update(existed=1, before_hash=before)
    eid = None
    try:
        out, err = et.execute("-o", str(new), "-P", *extra, *args, str(fp.path))
        if not new.exists():
            raise exif.ExifToolError((err or out).strip() or "ExifTool did not write the file")
        if exif.refused(err):
            raise exif.ExifToolError("; ".join(exif.refused(err)))
        probs = compare(fp, read_back(et, new, fp.kind))
        if probs:
            raise exif.ExifToolError("; ".join(probs))
        # The picture itself must be untouched: compared without metadata, before anything is replaced
        old_pic, new_pic = picture_hash(et, fp.path), picture_hash(et, new)
        if not old_pic or not new_pic:
            raise exif.ExifToolError("the picture could not be checked in this type of file, "
                                     "so the original was left as it was")
        if old_pic != new_pic:
            raise exif.ExifToolError("the picture or video data would have changed, so the original was left as it was")
        if sha256(fp.path) != before:
            raise exif.ExifToolError("the file changed while it was being written")
        pre, suf = changed_span(fp.path, new)
        parts = None
        if fp.kind == "video":
            with _File(fp.path) as old_file, _File(new) as new_file:
                parts = moved_parts(old_file, new_file, pre, suf)
        patch = parts[1] if parts else _read_range(fp.path, pre, fp.path.stat().st_size - suf)
        # On disk in the journal before the original is touched
        eid = journal.add(batch, status="writing", after_hash=sha256(new), patch=patch, keep_start=pre,
                          keep_end=suf, parts=json.dumps(parts[0]) if parts else None, message="", **entry)
        os.replace(new, fp.path)
    except Exception as e:
        new.unlink(missing_ok=True)
        ok = hash_or_none(fp.path) == before
        fp.message = "Failed, file restored: {error}" if ok else "Failed and the file could NOT be restored: {error}"
        fp.message_args = dict(error=str(e))
        if eid:
            journal.update(eid, status="failed", message=str(e))
        else:
            journal.add(batch, status="failed", message=str(e), **entry)
        return
    fp.message, fp.message_args = "Written in the file.", {}
    journal.update(eid, status="written", message=fp.message)


def undo(batch, journal=None, progress=lambda: None, cancelled=lambda: False):
    """Restores every written file of a batch, newest first. Returns [(path, message)]. cancelled() stops between
    two files; the rest can still be undone."""
    journal = journal or journal_mod.Journal()
    out, stopped = [], False
    for e in reversed(journal.entries(batch, light=True)):
        if e["status"] != "written" or e["undone"]:
            continue
        if cancelled():
            stopped = True
            break
        progress()
        e["before_blob"], e["patch"] = journal.blobs(e["id"])
        target = Path(e["target"])
        if hash_or_none(target) != e["after_hash"]:
            out.append((e["path"], "Not restored: the file changed after ShotTag wrote it."))
            continue
        if e["mode"] == SIDECAR:
            if e["existed"]:
                target.write_bytes(e["before_blob"])
            else:
                target.unlink()
        elif e.get("patch") is not None:
            tmp = _rebuild(target, e["keep_start"], e["keep_end"], e["patch"], e["parts"])
            if sha256(tmp) != e["before_hash"]:
                tmp.unlink(missing_ok=True)
                out.append((e["path"], "Not restored: the restored file does not match the original's hash."))
                continue
            os.replace(tmp, target)
        else:
            b = Path(e["backup"] or "")
            if not b.is_file() or sha256(b) != e["before_hash"]:
                out.append((e["path"], "Not restored: its backup is missing or damaged."))
                continue
            _copy_exact(b, target)
        if hash_or_none(target) != e["before_hash"]:
            out.append((e["path"], "Not restored: the restored file does not match the original's hash."))
            continue
        journal.mark_undone(e["id"])
        out.append((e["path"], "Restored."))
    if not stopped and all(m == "Restored." for _, m in out):
        journal.mark_batch_undone(batch)
    keep_copy(journal, batch)
    return out
