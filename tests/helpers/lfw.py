"""Labeled Faces in the Wild: the standard 6000 verification pairs (10 folds of 300 same-person
and 300 different-person pairs). Downloaded by setup_dev.bat into vendor/lfw. Not imported by
the app."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LFW = ROOT / "vendor" / "lfw"


def image(name, n):
    return LFW / "lfw" / name / f"{name}_{n:04d}.jpg"


def pairs():
    """[(path a, path b, same)]."""
    out = []
    for line in (LFW / "pairs.txt").read_text().splitlines()[1:]:
        p = line.split()
        if len(p) == 3:
            out.append((image(p[0], int(p[1])), image(p[0], int(p[2])), True))
        elif len(p) == 4:
            out.append((image(p[0], int(p[1])), image(p[2], int(p[3])), False))
    return out


def people_with(at_least):
    d = LFW / "lfw"
    return sorted(p.name for p in d.iterdir() if p.is_dir() and len(list(p.glob("*.jpg"))) >= at_least)
