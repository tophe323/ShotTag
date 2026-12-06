"""Test videos made with FFmpeg, and an MP4 box reader written here (the second reader for
videos). A GoPro-like clip gets a real-format GPMF telemetry track with GPS; a DJI-like clip
gets DJI's make and a telemetry subtitle track. Nothing here imports the app."""
import hashlib, struct
from pathlib import Path
from .media import FFMPEG, run

CONTAINERS = {
    ".mp4": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"],
    ".mov": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"],
    ".m4v": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-f", "mp4"],
    ".3gp": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-f", "3gp"],
    ".avi": ["-c:v", "mpeg4", "-c:a", "mp3"],
    ".mts": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-f", "mpegts"],
    ".mpg": ["-c:v", "mpeg2video", "-c:a", "mp2", "-f", "mpeg"],
    ".wmv": ["-c:v", "wmv2", "-c:a", "wmav2"],
    ".mkv": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"],
}


def ffmpeg(*args):
    r = run([FFMPEG, "-hide_banner", "-nostdin", "-y", *map(str, args)])
    assert r.returncode == 0, r.stderr[-1500:]


def make_video(path, seconds=1, extra=()):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=160x120:r=25:d={seconds}", "-f", "lavfi", "-i",
           f"sine=f=440:r=44100:d={seconds}", "-pix_fmt", "yuv420p", *CONTAINERS[path.suffix.lower()], *extra, path)
    return path


# --- MP4 boxes

def boxes(data, start=0, end=None):
    pos, end = start, len(data) if end is None else end
    while pos + 8 <= end:
        size, kind = struct.unpack_from(">I4s", data, pos)
        head = 8
        if size == 1:
            size = struct.unpack_from(">Q", data, pos + 8)[0]
            head = 16
        elif size == 0:
            size = end - pos
        if size < head:
            break
        yield kind.decode("latin1"), pos + head, pos + size
        pos += size


def find(data, path, start=0, end=None):
    """Payload (start, end) of the first box at this path, e.g. ["moov", "udta", "\xa9xyz"]."""
    for kind, s, e in boxes(data, start, end):
        if kind == path[0]:
            if len(path) == 1:
                return s, e
            inner = s + 4 if kind == "meta" and data[s + 4:s + 8] != b"hdlr" and data[s:s + 4] == b"\0\0\0\0" else s
            return find(data, path[1:], inner, e)
    return None


def media_data_hash(path):
    """sha256 of every mdat payload: the picture, sound and telemetry samples."""
    d = Path(path).read_bytes()
    h = hashlib.sha256()
    for kind, s, e in boxes(d):
        if kind == "mdat":
            h.update(d[s:e])
    return h.hexdigest()


def _iso6709(text):
    import re
    m = re.match(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", text)
    return (float(m[1]), float(m[2])) if m else None


def mp4_gps(path):
    """(lat, lon) from the QuickTime user data (©xyz) and from the Keys location, read here."""
    d = Path(path).read_bytes()
    out = {}
    xyz = find(d, ["moov", "udta", "\xa9xyz"])
    if xyz:
        s, e = xyz
        n = struct.unpack_from(">H", d, s)[0]
        out["udta"] = _iso6709(d[s + 4:s + 4 + n].decode("latin1"))
    meta = find(d, ["moov", "meta"])
    if meta:
        ms, me = meta
        keys, ilst = find(d, ["keys"], ms, me), find(d, ["ilst"], ms, me)
        if keys and ilst:
            ks, ke = keys
            count = struct.unpack_from(">I", d, ks + 4)[0]
            names, p = [], ks + 8
            for _ in range(count):
                size = struct.unpack_from(">I", d, p)[0]
                names.append(d[p + 8:p + size].decode("latin1"))
                p += size
            for kind, s, e in boxes(d, *ilst):
                idx = struct.unpack(">I", kind.encode("latin1"))[0]
                if 1 <= idx <= len(names) and names[idx - 1] == "com.apple.quicktime.location.ISO6709":
                    v = find(d, ["data"], s, e)
                    out["keys"] = _iso6709(d[v[0] + 8:v[1]].decode("latin1"))
    return out


# --- GoPro telemetry

def _box(kind, payload):
    return struct.pack(">I4s", len(payload) + 8, kind.encode("latin1")) + payload


def _full(kind, payload, version=0, flags=0):
    return _box(kind, struct.pack(">I", version << 24 | flags) + payload)


def _klv(key, typ, size, values):
    payload = b"".join(values)
    count = len(payload) // size
    pad = (-len(payload)) % 4
    return key.encode() + typ.encode() + struct.pack(">BH", size, count) + payload + b"\0" * pad


def gpmf_gps(lat, lon):
    """One second of GPMF: DEVC > STRM > SCAL, GPSF, GPS5 (18 samples)."""
    gps = [struct.pack(">5i", int(lat * 1e7), int(lon * 1e7), 120000, 1200, 300) for _ in range(18)]
    strm = (_klv("STNM", "c", 1, [b"GPS (Lat., Long., Alt., 2D speed, 3D speed)"]) +
            _klv("GPSF", "L", 4, [struct.pack(">I", 3)]) +
            _klv("GPSU", "U", 16, [b"170319100312.000"]) +
            _klv("SCAL", "l", 4, [struct.pack(">i", v) for v in (10000000, 10000000, 1000, 1000, 100)]) +
            _klv("GPS5", "l", 20, gps))
    strm = b"STRM\0\x04" + struct.pack(">H", len(strm) // 4) + strm
    dev = _klv("DVID", "L", 4, [struct.pack(">I", 1)]) + _klv("DVNM", "c", 1, [b"Camera"]) + strm
    return b"DEVC\0\x04" + struct.pack(">H", len(dev) // 4) + dev


def add_gopro_gps_track(path, lat, lon, seconds=1):
    """Appends a GoPro MET (gpmd) track with GPS, as a GoPro camera writes it. moov must be last."""
    data = Path(path).read_bytes()
    top = list(boxes(data))
    k, ms, me = top[-1]
    assert k == "moov"
    moov_start = ms - 8
    head = data[:moov_start]
    moov = data[moov_start:me]
    mvhd = find(moov, ["moov", "mvhd"])
    ver = moov[mvhd[0]]
    dur = struct.unpack_from(">I", moov, mvhd[0] + 16)[0] if ver == 0 else 0
    next_id = struct.unpack_from(">I", moov, mvhd[1] - 4)[0]
    samples = [gpmf_gps(lat, lon) for _ in range(max(1, seconds))]
    o = len(head) + 8
    offs = []
    for s in samples:
        offs.append(o)
        o += len(s)
    n = len(samples)
    tkhd = _full("tkhd", struct.pack(">IIIII", 0, 0, next_id, 0, dur) + b"\0" * 8 + struct.pack(">HHHH", 0, 0, 0, 0) +
                 struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000) + struct.pack(">II", 0, 0), flags=3)
    mdhd = _full("mdhd", struct.pack(">IIIIHH", 0, 0, 1000, 1000 * n, 0x55C4, 0))
    hdlr = _full("hdlr", b"\0" * 4 + b"meta" + b"\0" * 12 + b"GoPro MET\0")
    stsd = _full("stsd", struct.pack(">I", 1) + _box("gpmd", b"\0" * 6 + struct.pack(">H", 1)))
    stbl = _box("stbl", stsd + _full("stts", struct.pack(">III", 1, n, 1000)) +
                _full("stsc", struct.pack(">IIII", 1, 1, 1, 1)) +
                _full("stsz", struct.pack(">II", 0, n) + b"".join(struct.pack(">I", len(s)) for s in samples)) +
                _full("stco", struct.pack(">I", n) + b"".join(struct.pack(">I", x) for x in offs)))
    dinf = _box("dinf", _full("dref", struct.pack(">I", 1) + _full("url ", b"", flags=1)))
    minf = _box("minf", _box("gmhd", _box("gmin", struct.pack(">IHHHHHH", 0, 0x40, 0x8000, 0x8000, 0x8000, 0, 0))) + dinf + stbl)
    trak = _box("trak", tkhd + _box("mdia", mdhd + hdlr + minf))
    new_moov_payload = moov[8:] + trak
    # bump next_track_ID in mvhd
    mv = bytearray(new_moov_payload)
    mvp = find(bytes(moov), ["moov", "mvhd"])
    struct.pack_into(">I", mv, mvp[1] - 4 - 8, next_id + 1)
    udta = _box("udta", _box("FIRM", b"HD7.01.01.90.00") + _box("CAME", b"\x11" * 16))
    mdat = _box("mdat", b"".join(samples))
    Path(path).write_bytes(head + mdat + _box("moov", bytes(mv) + udta))
    return path


def make_gopro_like(path, lat, lon):
    make_video(path, 1)
    return add_gopro_gps_track(path, lat, lon)


def make_dji_like(path):
    """H.264 MP4 with DJI's make and model and a telemetry subtitle track like DJI drones write."""
    path = Path(path)
    srt = path.with_suffix(".srt")
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nF/2.8, SS 500, ISO 100, EV 0, "
                   "[latitude: 22.54321] [longitude: 113.95432] [rel_alt: 50.0]\n\n", encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x120:r=25:d=1", "-i", srt, "-map", "0", "-map", "1",
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:s", "mov_text",
           "-metadata", "make=DJI", "-metadata", "model=FC3582", path)
    srt.unlink()
    return path
