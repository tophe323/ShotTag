"""Cloud AI as the tests play it: a scan of the open folder where invented answers come back, photo by photo.
Nothing is sent: a function stands in for the provider."""
from pathlib import Path
from shottag import ai, look, score


def reply(**k):
    """What the model answers for one photo."""
    return {**dict(description="A red canoe on a lake at dusk.", keywords=["canoe", "lake"], text="", technique=18, composition=17,
                   people_visible=False, people=0, emotion=16, kind="photo", place="", country="", latitude=0, longitude=0,
                   confidence="low", date_clue="", marks=[]), **k}


def scan(w, answer, paths=None, again=False):
    """Scans the window's folder with Cloud AI for these photos (all by default); answer(path) is what comes back
    for each. Returns how many were answered."""
    paths = [Path(p) for p in paths or [i.path for i in w.items if i.kind == "photo"]]
    real, prepare = look.TRANSPORTS["claude"], look.prepare
    look.prepare = lambda p: str(p).encode()              # the provider only sees a picture; the test wants to know which
    look.TRANSPORTS["claude"] = lambda _key, _model, sent: answer(Path(sent.decode()))
    try:
        return w.start_scan(w.root, approval=ai.approve(look.estimate(paths, "claude", score.HAIKU)), key="test-key-not-real",
                            again=again, faces=False).looked
    finally:
        look.TRANSPORTS["claude"], look.prepare = real, prepare
