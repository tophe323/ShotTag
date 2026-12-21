"""Downloads what ShotTag bundles but does not store in this repository: ExifTool, FFmpeg,
GeoNames place names, the face model, and (for the check only) the LFW face pairs.
Run by setup_dev.bat.

Exact files and checksums are in tools/vendor.lock.json. A file whose checksum differs is
never accepted. Upstream sites delete or change files, so each item also has a mirror."""
import hashlib, json, shutil, subprocess, sys, tempfile, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor"
LOCK = Path(__file__).with_name("vendor.lock.json")
TAR = r"C:\Windows\System32\tar.exe"   # Windows' own tar also reads .zip and .7z
MARKER = ".pinned-sha256"


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download_verified(item, dest):
    problems = []
    for url in item["urls"]:
        try:
            print(f"Downloading {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "ShotTag-setup"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f)
        except (urllib.error.URLError, OSError) as e:
            problems.append(f"{url}: {e}")
            continue
        actual = sha256_of(dest)
        if actual == item["sha256"]:
            return
        problems.append(f"{url}: checksum {actual}, expected {item['sha256']}")
    sys.exit(f"Could not get {item['file']}:\n  " + "\n  ".join(problems))


def is_current(item, folder):
    marker = folder / (MARKER + "-" + item["file"])
    return (folder / item["check"]).exists() and marker.exists() and marker.read_text().strip() == item["sha256"]


def install(item, folder):
    if is_current(item, folder):
        return
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / item["file"]
        download_verified(item, file)
        if item.get("extract"):
            cmd = [TAR, "-xf", str(file), "-C", str(folder)]
            if item.get("strip"):
                cmd.append("--strip-components=1")
            subprocess.run(cmd, check=True)
        else:
            shutil.copyfile(file, folder / item["file"])
    for old, new in item.get("rename", {}).items():
        if (folder / old).exists():
            (folder / old).replace(folder / new)
    (folder / (MARKER + "-" + item["file"])).write_text(item["sha256"])


def coco_test_images():
    """The labelled COCO images the tag test measures precision on (tests/data/coco_tags.json):
    each one fetched from cocodataset.org and checked by its SHA-256. Test data only."""
    import urllib.request
    listing = json.loads((ROOT / "tests" / "data" / "coco_tags.json").read_text(encoding="utf-8"))
    out = VENDOR / "coco"
    out.mkdir(parents=True, exist_ok=True)
    for r in listing["images"]:
        f = out / r["file"]
        if f.exists() and sha256_of(f) == r["sha256"]:
            continue
        f.write_bytes(urllib.request.urlopen(r["url"], timeout=60).read())
        if sha256_of(f) != r["sha256"]:
            f.unlink()
            raise SystemExit(f"{r['file']}: checksum differs from tests/data/coco_tags.json")
    print(f"coco test images: {len(listing['images'])} ready")


def main():
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    for name, item in lock["items"].items():
        install(item, VENDOR / item["folder"])
        print(f"{name}: ready")
    coco_test_images()


if __name__ == "__main__":
    main()
