"""The "Sort my pictures" flow, without its screens: read a camera folder, propose albums, then
apply what you accepted, and undo it.

apply() does, in this order, each step journaled as its own batch:
1. move each accepted album's pictures (and the edge pictures you said yes to) into its folder;
2. write the album's name into each moved file (XMP-iptcExt:Event), like any other value;
3. move the screenshots and memes you kept into their folders;
4. send the pictures you chose to delete to the Recycle Bin, after one more yes.
undo() goes back through those batches, newest first."""
from dataclasses import dataclass, field
from pathlib import Path
from . import library, moves, proposals as P, scan, sorting, writer


@dataclass
class Suggestion:
    path: Path
    reason: str                 # English, translated when shown
    decision: str = None        # None until you decide: "keep" or "delete"


@dataclass
class Done:
    batches: list = field(default_factory=list)      # journal batch ids, in the order they were made
    folders: list = field(default_factory=list)      # album folders that received pictures


class Flow:
    def __init__(self, source, root, layout, et=None, gz=None):
        self.source, self.root, self.layout, self.et, self.gz = Path(source), Path(root), layout, et, gz
        self.items, self.plan = [], None
        self.suggestions = {"screenshots": [], "memes": [], "received": [], "quality": [], "novalue": []}
        self.screenshots_folder = self.memes_folder = None

    def read(self, progress=None, cancelled=lambda: False, model=None):
        """Reads the camera folder and proposes albums. Touches nothing."""
        self.items = scan.scan(self.source, progress, cancelled, et=self.et, tracks=False)
        self.add_known_faces()
        self.plan = sorting.plan(self.items, self.layout, self.root, self.gz)
        from . import suggest
        self.suggestions = suggest.suggest(self.items, progress, cancelled, model)
        for ev in self.plan.events:
            ev.accepted = True
            for e in ev.edge:
                e.include = None          # asked: None until you answer, then True or False
        return self.plan

    def add_known_faces(self):
        """People named in the local face index, as a reason to offer a picture to an album."""
        from . import tools
        path = tools.app_data() / "faces.sqlite"
        if not path.is_file():
            return
        import sqlite3
        db = sqlite3.connect(path)
        try:
            names = {}
            for p, n in db.execute("SELECT path, name FROM faces WHERE name IS NOT NULL"):
                names.setdefault(p, set()).add(n)
        except sqlite3.Error:
            names = {}
        finally:
            db.close()
        for it in self.items:
            got = names.get(str(it.path))
            if got:
                it.faces = sorted(got)

    def folder_of(self, ev):
        if ev.existing:
            return ev.folder
        return self.root / library.render(self.layout, ev.start, ev.end, ev.name or "Album")

    def set_aside(self):
        """Files you decided on in the screenshots, memes and quality tabs: they do not go into albums."""
        return {s.path for rows in self.suggestions.values() for s in rows if s.decision == "delete"} | \
               {s.path for k in ("screenshots", "memes") for s in self.suggestions[k] if s.decision == "keep"}

    def files_of(self, ev):
        aside = self.set_aside()
        return [p for p in [i.path for i in ev.items] + [e.item.path for e in ev.edge if getattr(e, "include", None)]
                if p not in aside]

    @property
    def keep_screenshots(self):
        return [s.path for s in self.suggestions["screenshots"] if s.decision == "keep"]

    @property
    def keep_memes(self):
        return [s.path for s in self.suggestions["memes"] if s.decision == "keep"]

    @property
    def delete(self):
        return [s.path for rows in self.suggestions.values() for s in rows if s.decision == "delete"]

    def moves_planned(self):
        """The dry run: every move, album by album. Touches nothing."""
        out = []
        for ev in self.plan.events if self.plan else []:
            if getattr(ev, "accepted", True):
                out.append((ev, moves.plan_moves(self.files_of(ev), self.folder_of(ev))))
        for files, folder in ((self.keep_screenshots, self.screenshots_folder), (self.keep_memes, self.memes_folder)):
            if files and folder:
                out.append((None, moves.plan_moves(files, folder)))
        return out

    def apply(self, journal, mode="infile", confirm_delete=lambda text: False, progress=None):
        done = Done()
        for ev, plan in self.moves_planned():
            batch = moves.apply(plan, journal, root=self.root)
            done.batches.append(batch)
            if ev is None:
                continue
            folder = self.folder_of(ev)
            done.folders.append(folder)
            moved = [Path(r["dst"]) for r in journal.moves(batch)
                     if r["status"] == "moved" and not r["dst"].lower().endswith(".xmp")]
            if moved:
                items = scan.read_items(moved, folder, self.et)
                props = [P.Proposal(str(i.path), P.EVENT, folder.name, status="accepted") for i in items
                         if i.event != folder.name]
                if ev.away:          # an album away from home: "Travel" as a keyword, in your language
                    props += [P.Proposal(str(i.path), P.TAGS, ["Travel"], status="accepted") for i in items]
                if props:
                    plans = writer.plan(props, {str(i.path): i for i in items}, mode)
                    done.batches.append(writer.apply(plans, journal, self.et, root=self.root))
        if self.delete:
            b = moves.delete(self.delete, journal, confirm_delete, root=self.root)
            if b:
                done.batches.append(b)
        return done


def undo(done, journal):
    """Undoes a sorting run, newest batch first. Deleted pictures are in the Recycle Bin."""
    out = []
    modes = {b["id"]: b["mode"] for b in journal.batches()}
    for b in reversed(done.batches):
        mode = modes.get(b)
        if mode == "move":
            out += moves.undo(b, journal)
        elif mode in ("infile", "sidecar"):
            out += writer.undo(b, journal)
    return out
