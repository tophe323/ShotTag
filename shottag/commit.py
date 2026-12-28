"""One Apply: what is staged in the open folder, shown first, then done in this order: moves, details, Recycle Bin.

plan() is the preview and touches nothing. apply() goes through the same journal, the same checks and the same
undo as before: moves.py never overwrites, writer.py reads every value back and compares the picture.

Stop leaves the rest staged. A file that has already moved still gets its details, so none is left half done."""
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from . import moves, proposals as P, writer

FIELD_NAMES = {P.DATE: "Date taken", P.GPS: "Position", P.PEOPLE: "People", P.FAVOURITE: "Stars", P.REGIONS: "Faces", P.PLACE: "Place",
               P.EVENT: "Album", P.KEYWORDS: "Keywords", P.ABOUT: "Description", P.SCORE: "Score", P.ROLES: "Marks"}


@dataclass
class Plan:
    mode: str
    items: list
    proposals: list                             # every one of the folder: a moved file's follow it
    details: list = field(default_factory=list)     # accepted, of files that are not going to the bin
    album: list = field(default_factory=list)       # what joining an album adds: its name, Travel
    moves: list = field(default_factory=list)       # [moves.Move]
    bins: list = field(default_factory=list)
    no_bin: list = field(default_factory=list)      # to bin, on a drive that has none
    files: list = field(default_factory=list)       # [writer.FilePlan]
    count: int = 0

    def rows(self):
        """[(file, what changes, now, after)]"""
        from .ui import show_value
        out = []
        for m in self.moves:
            if m.src.suffix.lower() != ".xmp":
                out.append((m.src.name, "Folder", m.src.parent.name, m.dst.parent.name if m.action == "move" else
                            f"Already in {m.dst.parent.name}: stays here"))
        for f in self.files:
            out += [(f.path.name, FIELD_NAMES[k], show_value(k, old), show_value(k, new) if f.possible else
                     f.message.format(**f.message_args)) for k, old, new in f.changes]
        out += [(Path(p).name, "Recycle Bin", Path(p).parent.name, "Stays: its drive has no Recycle Bin" if p in self.no_bin
                 else "Windows Recycle Bin") for p in self.bins]
        return out


@dataclass
class Done:
    batches: list = field(default_factory=list)
    moved: dict = field(default_factory=dict)       # {old path: new path}
    not_moved: list = field(default_factory=list)
    there: list = field(default_factory=list)       # the same picture was in the album already: left alone
    files: list = field(default_factory=list)       # the writer's plans, with what happened
    binned: list = field(default_factory=list)
    not_binned: list = field(default_factory=list)
    stopped: bool = False


def plan(session, proposals, items, mode):
    """What Apply would do. Touches nothing."""
    out = Plan(mode, items, proposals)
    out.bins = session.bins()
    binned, going = set(out.bins), {}
    out.details = [p for p in proposals if p.status == "accepted" and p.path not in binned]
    staged = session.moves()
    for path, folder, album in staged:
        going.setdefault(folder, []).append(path)
    for folder, files in going.items():
        out.moves += moves.plan_moves(files, folder)
    will_move = {str(m.src) for m in out.moves if m.action == "move"}
    by = {str(i.path): i for i in items}
    for path, folder, album in staged:
        if album and path in will_move:
            if by[path].event != folder.name:
                out.album.append(P.Proposal(path, P.EVENT, folder.name, by[path].event, status="accepted"))
            if session.albums[album].away and "Travel" not in by[path].keywords:
                out.album.append(P.Proposal(path, P.WORDS, ["Travel"], status="accepted"))
    out.files = writer.plan(out.details + out.album, by, mode)
    out.no_bin = [p for p in out.bins if not moves.has_recycle_bin(p)]
    out.count = P.count_details(out.details) + len(staged) + len(out.bins)
    return out


def follow(items, proposals, places):
    """These files are elsewhere now, and so is everything known of them."""
    for i in items:
        i.path = Path(places.get(str(i.path), i.path))
    for p in proposals:
        p.path = places.get(p.path, p.path)


def apply(plan, journal, et=None, root="", say=lambda stage, done, total: None, cancelled=lambda: False, size_of=None):
    """Does it. root: the open folder; its copy of the journal is kept there."""
    d, run = Done(), uuid.uuid4().hex          # one line in the Journal, whatever it does
    if plan.moves:
        batch = moves.apply(plan.moves, journal, root, lambda n, t: say("moves", n, t), cancelled, run=run)
        d.batches.append(batch)
        for r in journal.moves(batch):
            if r["src"].lower().endswith(".xmp"):
                continue
            if r["status"] == "moved":
                d.moved[r["src"]] = r["dst"]
            else:
                (d.there if r["status"] == "already_there" else d.not_moved).append(r["src"])
        follow(plan.items, [*plan.proposals, *plan.album], d.moved)
    here = set(d.moved.values())
    by = {str(i.path): i for i in plan.items}
    todo = plan.details + [p for p in plan.album if p.path in here]
    files = writer.plan(todo, by, plan.mode)
    first, rest = [f for f in files if str(f.path) in here], [f for f in files if str(f.path) not in here]
    step = lambda n, _t, k=0: say("details", n + k, len(files))
    if files:
        batch = None
        for part, k, stop in ((first, 0, lambda: False), (rest, len(first), cancelled)):
            if part and not (part is rest and cancelled()):
                batch = writer.apply(part, journal, et, root, lambda n, t, k=k: step(n, t, k), size_of, stop, batch=batch, run=run)
        if batch:
            d.batches.append(batch)
        d.files = files
    if plan.bins and not cancelled():
        batch = moves.delete([p for p in plan.bins if Path(p).exists()], journal, lambda _text: True, root,
                             lambda n, t: say("bin", n, t), cancelled, sidecars=True, run=run)
        d.batches.append(batch)
        d.binned = [p for p in plan.bins if not Path(p).exists()]
        d.not_binned = [p for p in plan.bins if Path(p).exists()]
        for folder in {Path(p).parent for p in d.binned} - {Path(root)}:
            try:
                folder.rmdir()                      # only ever an empty one
            except OSError:
                pass
    d.stopped = bool(cancelled())
    return d


@dataclass
class Undone:
    places: dict = field(default_factory=dict)      # {where it was: where it is again}
    details: list = field(default_factory=list)     # files whose details were put back, where they are now
    kept: dict = field(default_factory=dict)        # {file: why it was left alone}
    stopped: bool = False

    @property
    def files(self):
        return {*self.places.values(), *self.details}


def undo(run, journal, say=lambda done, total: None, cancelled=lambda: False):
    """Takes one Apply back in the reverse order: the details first, while the files are where they were written, then
    the moves. A file that changed since is left alone. What went to the Recycle Bin comes back from there."""
    d, total, n = Undone(), run["can"], [0]

    def step():
        say(n[0], total)
        n[0] += 1

    def stop():
        d.stopped = d.stopped or bool(cancelled())
        return d.stopped
    for b in reversed(run["parts"]):
        if d.stopped or b["mode"] == "delete":
            continue
        if b["mode"] != "move":
            for path, said in writer.undo(b["id"], journal, step, stop):
                if said == "Restored.":
                    d.details.append(path)
                else:
                    d.kept.setdefault(path, said)
            continue
        there = {r["src"]: r["dst"] for r in journal.moves(b["id"])}
        for src, said in moves.undo(b["id"], journal, step, stop):
            if said == "Restored.":
                d.places[there[src]] = src
            else:
                d.kept.setdefault(there[src], said)
    d.details = [d.places.get(p, p) for p in d.details]
    return d
