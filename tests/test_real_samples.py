"""Your own files in tests/real_samples, copied to a temporary folder first: written in both
modes, read back through two readers, picture data unchanged, undo exact. The samples themselves
are only read. Without any sample this check fails on purpose."""
import shutil
from pathlib import Path
import pytest
from helpers import videos as V
from helpers.media import sha256, tree_hashes, exiftool_json, exiv2_values, image_data_hash
from shottag import scan, writer, journal, proposals as P, config
from shottag.exif import ExifTool

HERE = Path(__file__).parent / "real_samples"
SAMPLES = sorted(p for p in HERE.iterdir() if p.is_file() and p.name != "README.md" and scan.kind_of(p))
ISO_BMFF = {".mp4", ".mov", ".m4v", ".3gp", ".heic", ".heif"}
PIXELS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
DATE, POS = "2003:06:21 14:15:16", (50.8467, 4.3525)


def test_real_samples_supplied():
    assert SAMPLES, "Copy at least one of your own photos or videos into tests/real_samples (see its README)."


def data_hash(path):
    ext = path.suffix.lower()
    if ext in PIXELS:
        return image_data_hash(path)
    if ext in ISO_BMFF:
        return V.media_data_hash(path)
    return None


def props_for(item):
    ps = [P.Proposal(str(item.path), P.DATE, DATE, status="accepted"),
          P.Proposal(str(item.path), P.GPS, list(POS), status="accepted"),
          P.Proposal(str(item.path), P.FAVOURITE, True, status="accepted")]
    if item.kind == "photo":
        ps.append(P.Proposal(str(item.path), P.PEOPLE, ["Échantillon Réel"], status="accepted"))
    return ps


@pytest.mark.parametrize("sample", SAMPLES, ids=[p.name for p in SAMPLES])
@pytest.mark.parametrize("mode", [writer.SIDECAR, writer.INFILE])
def test_real_sample(sample, mode, tmp_path):
    original = sha256(sample)
    lib = tmp_path / "lib"
    dst = lib / "2003-06 Bruxelles" / sample.name
    dst.parent.mkdir(parents=True)
    shutil.copy2(sample, dst)
    if mode == writer.INFILE and data_hash(dst) is None:
        mode = writer.SIDECAR       # a format whose picture data this check cannot isolate: tested beside it
    before, data = tree_hashes(lib), data_hash(dst)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
        assert len(items) == 1
        plans = writer.plan(props_for(items[0]), {str(items[0].path): items[0]}, mode)
        j = journal.Journal()
        batch = writer.apply(plans, j, et, size_of=lambda p: (items[0].width, items[0].height))
    fp = plans[0]
    if not fp.possible:
        assert fp.message.startswith("Not possible") and tree_hashes(lib) == before
        return
    assert fp.message.startswith("Written"), fp.message_args
    target = Path(str(dst) + ".xmp") if mode == writer.SIDECAR else dst
    extra = ("-api", "QuickTimeUTC") if items[0].kind == "video" else ()
    m = exiftool_json(target, "GPSLatitude", "GPSLongitude", "Rating", extra=extra)
    assert abs(m["GPSLatitude"] - POS[0]) < 1e-5 and abs(m["GPSLongitude"] - POS[1]) < 1e-5
    assert m["Rating"] == 5
    if target.suffix.lower() == ".xmp" or items[0].kind == "photo":
        x = exiv2_values(target)
        assert x["date"] == DATE and x["rating"] == 5 and abs(x["gps"][0] - POS[0]) < 1e-4
    else:
        assert abs(V.mp4_gps(target)["udta"][0] - POS[0]) < 1e-3
    if mode == writer.SIDECAR:
        assert sha256(dst) == before[f"2003-06 Bruxelles\\{sample.name}"]
    else:
        assert data_hash(dst) == data, "picture data changed"
    assert all(r == "Restored." for _, r in writer.undo(batch, j))
    assert tree_hashes(lib) == before
    assert sha256(sample) == original, "the sample itself was touched"
