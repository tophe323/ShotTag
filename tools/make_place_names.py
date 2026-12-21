"""Builds shottag/data/place_names.tsv: how towns of 15,000 people or more are called in the
interface languages (and a few neighbours), so a suggested album name says "Lisbonne" in French.

Source: GeoNames alternateNamesV2.txt and cities1000.txt (CC BY 4.0, geonames.org).
Run:  python tools/make_place_names.py path/to/alternateNamesV2.txt
Each line: geonameid, then en fr nl de es it (empty when the GeoNames name is already right)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("en", "fr", "nl", "de", "es", "it")
MIN_POP = 15000


def main(alt):
    names = {}
    for line in open(ROOT / "vendor" / "geonames" / "cities1000.txt", encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if len(c) > 14 and c[6] == "P" and int(c[14] or 0) >= MIN_POP:
            names[c[0]] = c[1]
    best = {}
    for line in open(alt, encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if len(c) < 8 or c[1] not in names or c[2] not in LANGS:
            continue
        colloquial, historic = c[6] == "1", c[7] == "1"
        if colloquial or historic:
            continue
        score = 2 if c[4] == "1" else 1 if c[5] == "1" else 0      # preferred, then short, then any
        key = (c[1], c[2])
        if key not in best or score > best[key][0]:
            best[key] = (score, c[3])
    out = ROOT / "shottag" / "data" / "place_names.tsv"
    rows = 0
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Town names by language, from GeoNames (geonames.org, CC BY 4.0). Built by tools/make_place_names.py.\n")
        for gid in sorted(names, key=int):
            vals = [best.get((gid, l), (0, ""))[1] for l in LANGS]
            vals = ["" if v == names[gid] else v for v in vals]
            if any(vals):
                f.write(gid + "\t" + "\t".join(vals) + "\n")
                rows += 1
    print(rows, "towns written to", out, round(out.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main(sys.argv[1])
