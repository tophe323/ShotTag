"""The "Sort my pictures" flow, without its screens: read a camera folder, propose albums, then
apply what you accepted, and undo it.

apply() does, in this order, each step journaled as its own batch:
1. move each accepted album's pictures (and the edge pictures you said yes to) into its folder;
2. write the album's name into each moved file (XMP-iptcExt:Event), like any other value, with
   the roles you marked (shottag:Role: Cover, Favourite...);
3. move the screenshots and memes you kept into their folders;
4. send the pictures you chose to delete to the Recycle Bin, after one more yes.
undo() goes back through those batches, newest first."""
from dataclasses import dataclass, field
from pathlib import Path
from . import library, moves, proposals as P, scan, sorting, suggest, writer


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
        self.items, self.plan, self.unread = [], None, {}
        self.suggestions = {"screenshots": [], "memes": [], "received": [], "quality": [], "novalue": []}
        self.screenshots_folder = self.memes_folder = None

    def read(self, progress=None, cancelled=lambda: False, model=None):
        """Reads the camera folder and proposes albums. Touches nothing."""
        self.items = scan.scan(self.source, progress, cancelled, et=self.et, tracks=False, unread=self.unread)
        self.add_known_faces()
        self.plan = sorting.plan(self.items, self.layout, self.root, self.gz)
        from . import suggest
        self.suggestions = suggest.suggest(self.items, progress, cancelled, model)
        for ev in self.plan.events:
            ev.accepted = True
            for e in ev.edge:
                e.include = None          # asked: None until you answer, then True or False
            # Roles already in the files; a cover proposed by the image model when none has one
            ev.roles = {i.path: set(i.roles) for i in list(ev.items) + [e.item for e in ev.edge] if i.roles}
            if model is not None and cover_of(ev) is None:
                c = suggest.cover(ev.items, model)
                if c is not None:
                    ev.roles.setdefault(c, set()).add("Cover")
                    ev.proposed_cover = c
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
            # the roles you marked, by where each file now is (moved, or already in the album)
            roles = {Path(r["dst"]): roles_in(ev, Path(r["src"])) for r in journal.moves(batch)
                     if r["status"] in ("moved", "already_there") and not r["dst"].lower().endswith(".xmp")}
            there = [d for d in roles if d not in moved]
            if moved or there:
                items = scan.read_items(moved + there, folder, self.et)
                props = [P.Proposal(str(i.path), P.ROLES, roles[i.path], status="accepted") for i in items
                         if i.path in roles and roles[i.path] != P.check_roles(i.roles)]
                items_moved = [i for i in items if i.path in set(moved)]
                props += [P.Proposal(str(i.path), P.EVENT, folder.name, status="accepted") for i in items_moved
                          if i.event != folder.name]
                if ev.away:          # an album away from home: "Travel" as a keyword, in your language
                    props += [P.Proposal(str(i.path), P.TAGS, ["Travel"], status="accepted") for i in items_moved]
                if props:
                    plans = writer.plan(props, {str(i.path): i for i in items}, mode)
                    done.batches.append(writer.apply(plans, journal, self.et, root=self.root))
        if self.delete:
            b = moves.delete(self.delete, journal, confirm_delete, root=self.root)
            if b:
                done.batches.append(b)
        return done


def roles_in(ev, path):
    """The roles marked on one picture of an album, in their fixed order."""
    return P.check_roles(getattr(ev, "roles", {}).get(Path(path), ()))


def cover_of(ev):
    return next((p for p, r in getattr(ev, "roles", {}).items() if "Cover" in r), None)


def toggle_role(ev, paths, role):
    """Marks the selected pictures with a role, or takes it away when every one of them has it.
    An album has one cover: the first selected picture, taken from any other."""
    P.check_roles([role])
    roles = ev.__dict__.setdefault("roles", {})
    paths = [Path(p) for p in paths]
    if not paths:
        return
    if role == "Cover":
        had = "Cover" in roles.get(paths[0], ())
        for r in roles.values():
            r.discard("Cover")
        if not had:
            roles.setdefault(paths[0], set()).add("Cover")
    elif all(role in roles.get(p, ()) for p in paths):
        for p in paths:
            roles[p].discard(role)
    else:
        for p in paths:
            roles.setdefault(p, set()).add(role)
    for p in [p for p, r in roles.items() if not r]:
        del roles[p]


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
