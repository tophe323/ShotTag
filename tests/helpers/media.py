"""Independent test helpers. Nothing here imports the app: the check must not trust the code
it is checking. The second reader is Exiv2 (pyexiv2) for photos and sidecars, and a small MP4
box parser written here for videos."""
import hashlib, io, re, struct, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXIFTOOL = ROOT / "vendor" / "exiftool" / "exiftool.exe"
FFMPEG = ROOT / "vendor" / "ffmpeg" / "bin" / "ffmpeg.exe"
NOWIN = 0x08000000


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=NOWIN, **kw)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def tree_hashes(root):
    """{relative path: sha256} of every file under root."""
    root = Path(root)
    return {str(p.relative_to(root)): sha256(p) for p in sorted(root.rglob("*")) if p.is_file()}


# --- Picture data, without metadata

def jpeg_image_data(path):
    """Every JPEG segment except APPn and COM (metadata), and the compressed scan data."""
    d = Path(path).read_bytes()
    assert d[:2] == b"\xff\xd8", "not a JPEG"
    out, i = [], 2
    while i < len(d):
        assert d[i] == 0xFF, f"bad marker at {i}"
        m = d[i + 1]
        if m == 0xD9:
            break
        if m == 0xDA:              # start of scan: the rest is picture data up to EOI
            out.append(d[i:])
            break
        n = struct.unpack(">H", d[i + 2:i + 4])[0]
        if not (0xE0 <= m <= 0xEF or m == 0xFE):
            out.append(d[i:i + 2 + n])
        i += 2 + n
    return b"".join(out)


def png_image_data(path):
    d = Path(path).read_bytes()
    assert d[:8] == b"\x89PNG\r\n\x1a\n"
    out, i = [], 8
    while i < len(d):
        n, kind = struct.unpack(">I4s", d[i:i + 8])
        if kind in (b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS"):
            out.append(d[i:i + 12 + n])
        i += 12 + n
    return b"".join(out)


def pixels(path):
    """Decoded pixels (Pillow), as a second proof for any format Pillow reads."""
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        return im.mode, im.size, im.tobytes()


def image_data_hash(path):
    ext = Path(path).suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return hashlib.sha256(jpeg_image_data(path)).hexdigest()
    if ext == ".png":
        return hashlib.sha256(png_image_data(path)).hexdigest()
    mode, size, px = pixels(path)
    return hashlib.sha256(f"{mode}{size}".encode() + px).hexdigest()


# --- Making photos

def make_photo(path, w=64, h=48, date=None, gps=None, color=(200, 80, 40), fmt=None, seed=0):
    """A small photo with optional EXIF date ("YYYY:MM:DD HH:MM:SS") and GPS (lat, lon)."""
    from PIL import Image
    import random
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    im = Image.new("RGB", (w, h), color)
    px = im.load()
    for _ in range(min(200, w * h // 4)):
        px[rng.randrange(w), rng.randrange(h)] = (rng.randrange(256), rng.randrange(256), rng.randrange(256))
    ex = Image.Exif()
    ex[0x010F] = "TestCam"
    if date:
        ex.get_ifd(0x8769)[36867] = date
        ex.get_ifd(0x8769)[36868] = date
    if gps:
        from PIL.TiffImagePlugin import IFDRational

        def dms(v):
            v = abs(v)
            d = int(v)
            m = int((v - d) * 60)
            s = round(((v - d) * 60 - m) * 60 * 1000)
            return (IFDRational(d, 1), IFDRational(m, 1), IFDRational(s, 1000))
        g = ex.get_ifd(0x8825)
        g[1] = "N" if gps[0] >= 0 else "S"
        g[2] = dms(gps[0])
        g[3] = "E" if gps[1] >= 0 else "W"
        g[4] = dms(gps[1])
    fmt = fmt or {".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF", ".webp": "WEBP"}.get(path.suffix.lower(), "JPEG")
    kw = {"exif": ex.tobytes()} if fmt in ("JPEG", "PNG", "WEBP", "TIFF") else {}
    if fmt == "JPEG":
        kw["quality"] = 90
    im.save(path, fmt, **kw)
    return path


# --- Second reader: Exiv2

def exiv2(path):
    """{key: value} from Exiv2: Exif.*, Xmp.*, Iptc.*. Works for photos and .xmp sidecars."""
    import pyexiv2
    data = Path(path).read_bytes()
    with pyexiv2.ImageData(data) as img:
        out = {}
        for reader in (img.read_exif, img.read_xmp, img.read_iptc):
            try:
                out.update(reader())
            except Exception:
                pass
        return out


def _rational(s):
    vals = []
    for part in str(s).split():
        a, b = part.split("/")
        vals.append(int(a) / int(b) if int(b) else 0)
    return vals[0] + vals[1] / 60 + vals[2] / 3600


def _xmp_coord(s):
    """XMP GPS "41,22.800000N" -> 41.38."""
    m = re.fullmatch(r"(\d+),(\d+(?:\.\d+)?)(?:,(\d+(?:\.\d+)?))?([NSEW])", str(s).strip())
    if not m:
        return float(s)
    v = int(m[1]) + float(m[2]) / 60 + (float(m[3]) / 3600 if m[3] else 0)
    return -v if m[4] in "SW" else v


def exiv2_values(path):
    """The values ShotTag writes, as Exiv2 reads them: date, gps, rating, people, region names."""
    k = exiv2(path)
    date = k.get("Exif.Photo.DateTimeOriginal") or k.get("Xmp.exif.DateTimeOriginal") or k.get("Xmp.photoshop.DateCreated")
    if date and "T" in date:
        date = date.replace("-", ":", 2).replace("T", " ")[:19]
    gps = None
    if "Exif.GPSInfo.GPSLatitude" in k:
        lat = _rational(k["Exif.GPSInfo.GPSLatitude"]) * (-1 if k.get("Exif.GPSInfo.GPSLatitudeRef") == "S" else 1)
        lon = _rational(k["Exif.GPSInfo.GPSLongitude"]) * (-1 if k.get("Exif.GPSInfo.GPSLongitudeRef") == "W" else 1)
        gps = (lat, lon)
    elif "Xmp.exif.GPSLatitude" in k:
        gps = (_xmp_coord(k["Xmp.exif.GPSLatitude"]), _xmp_coord(k["Xmp.exif.GPSLongitude"]))
    people = k.get("Xmp.iptcExt.PersonInImage") or []
    people = people if isinstance(people, list) else [people]
    regions = sorted(v for key, v in k.items() if re.fullmatch(r"Xmp\.mwg-rs\.Regions/mwg-rs:RegionList\[\d+\]/mwg-rs:Name", key))
    rating = int(k.get("Xmp.xmp.Rating", 0) or 0)
    return dict(date=date[:19] if date else None, gps=gps, people=people, regions=regions, rating=rating)


# --- First reader in tests: ExifTool itself, called directly (not through the app)

def exiftool_json(path, *tags, extra=()):
    import json
    r = run([EXIFTOOL, "-json", "-n", "-struct", *extra, *(f"-{t}" for t in tags), str(path)])
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)[0]
