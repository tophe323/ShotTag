"""One scan of a folder, from start to end: read the files, find the faces, ask Cloud AI, propose albums. It
runs beside the window, with its own ExifTool and its own connections to the data folder, and one Stop ends it.
Every answer is saved the moment it arrives, so a stopped scan loses nothing and the next one does the rest.

Nothing here writes to a photo, and nothing is sent without job.approval (see look.py)."""
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from PySide6.QtCore import QObject, Signal
from . import calendars, config, copies, exif, look, proposals as P, scan, sorting

log = logging.getLogger("shottag")


@dataclass
class Albums:
    """Where albums go and how their folders are named; plan: the albums a scan found."""
    root: Path                      # the photo library
    layout: object                  # library.Layout
    plan: object = None             # sorting.Plan
    language: str = "en"            # of the names suggested
    calendar: object = None         # () -> [calendars.Event]; None: no calendar was given


@dataclass
class Job:
    root: Path
    face_model: object = None       # () -> faces.FaceModel; None: faces are not searched
    approval: object = None         # ai.Approval of a look.Estimate; None: nothing is sent
    key: str = ""
    again: bool = False             # also the photos an older version scored without describing them
    albums: object = None           # Albums, when they are wanted
    call: object = None             # stand-ins for the AI, in tests
    name_call: object = None


@dataclass
class Result:
    items: list = field(default_factory=list)
    unread: dict = field(default_factory=dict)
    found: list = field(default_factory=list)       # suggestions, from this computer and from the AI
    stopped: str = ""                               # the stage Stop was pressed in
    looked: int = 0                                 # photos the AI answered now
    qualities: dict = field(default_factory=dict)   # {path: suggest.Quality}: how sharp, how bright
    pictures: dict = field(default_factory=dict)    # {path: hash of the picture data}, where a copy is possible
    trouble: str = ""                               # what did not work, in words


def gather(items):
    """Every offline proposal for a library. Google Takeout's values come first: a date or a
    position Google kept wins over one guessed from a folder name."""
    from . import people, places, takeout
    out = takeout.propose(items)
    have = {(p.path, p.field) for p in out}
    out += [p for p in P.propose_dates(items) if (p.path, p.field) not in have]
    index = people.FaceIndex()
    try:
        names = index.names()
    finally:
        index.close()
    out += [p for p in places.propose_gps(items, dates=out, people=names) if (p.path, p.field) not in have]
    out += [p for p in places.propose_address(items) if (p.path, p.field) not in have]
    for it in items:                    # recorded in ShotTag's mark when the file is next written
        it.ran |= {"dates", "places"}
    return out


def run(job, say=lambda stage, done, total: None, cancelled=lambda: False):
    """The whole scan. say(stage, done, total) follows it: read, faces, junk, copies, cloud, albums."""
    from . import answers, workspace
    r, trouble = Result(), []
    ws, store = workspace.Workspace(), answers.Answers()
    try:
        _read(job, ws, r, say, cancelled)
        r.found = gather(r.items)
        if not r.stopped and job.face_model:
            _faces(job, r, say, cancelled, trouble)
        if not r.stopped:
            _measure(ws, r, say, cancelled)
        if not r.stopped:
            _copies(ws, r, say, cancelled)
        if not r.stopped and job.approval:
            _cloud(job, store, r, say, cancelled, trouble)
        if r.stopped != "read" and job.albums:
            _albums(job, ws, store, r, say, cancelled, trouble)
        _seen_by_ai(store, r)
    finally:
        ws.close()
        store.close()
    r.trouble = " ".join(trouble)
    return r


def _read(job, ws, r, say, cancelled):
    """The files, in their usual order. One read before and unchanged since is not read again."""
    from .workspace import read_stamp
    paths = scan.list_media(job.root)
    known = ws.items(job.root, paths)
    todo = [p for p in paths if str(p) not in known]
    log.info("Scanning %s: %d files, %d to read", job.root, len(paths), len(todo))
    say("read", len(known), len(paths))
    et = exif.ExifTool()
    try:
        for i in range(0, len(todo), config.SCAN_CHUNK):
            if cancelled():
                r.stopped = "read"
                break
            stamps = {str(p): read_stamp(p) for p in todo[i:i + config.SCAN_CHUNK]}       # taken before reading
            fresh = scan.read_items(todo[i:i + config.SCAN_CHUNK], job.root, et, True, r.unread, cancelled,
                                    lambda n, i=i: say("read", len(known) + n, len(paths)))
            if cancelled():             # a video's own track may have been skipped: not kept as fully read
                kept = [it for it in fresh if it.kind == "photo"]
            else:
                kept = fresh
            ws.keep_items(job.root, kept, stamps)
            known.update({str(it.path): it for it in fresh})
            say("read", len(known) + len(r.unread), len(paths))
    finally:
        et.close()
    r.items = [known[str(p)] for p in paths if str(p) in known]


def _faces(job, r, say, cancelled, trouble):
    from . import people
    index = people.FaceIndex()
    try:
        todo = [i for i in r.items if i.kind == "photo" and index.needs(i.path)]
        if not todo:
            return
        done = [0]

        def step(n, total):
            done[0] = n
            say("faces", n, total)
        say("faces", 0, len(todo))
        index.index(todo, job.face_model(), step, cancelled)
        if cancelled() and done[0] < len(todo):
            r.stopped = "faces"
    except Exception as e:
        log.exception("Faces not searched")
        trouble.append(f"Faces were not searched ({type(e).__name__}: {e}).")
    finally:
        index.close()


def _measure(ws, r, say, cancelled):
    """Blurred, dark and repeated photos, on this computer. A photo is measured once."""
    from . import suggest
    paths = [str(i.path) for i in r.items if i.kind == "photo"]
    r.qualities = ws.qualities(paths)
    todo = [p for p in paths if p not in r.qualities]
    if not todo:
        return

    def found(part):
        r.qualities.update(part)
        ws.keep_qualities(part)
    say("junk", 0, len(todo))
    if not suggest.measure(todo, lambda n: say("junk", n, len(todo)), cancelled, found):
        r.stopped = "junk"


def _copies(ws, r, say, cancelled):
    """The same picture data twice. A file is read once."""
    items = copies.candidates(r.items, r.qualities)
    r.pictures = ws.pictures([i.path for i in items])

    def found(part):
        r.pictures.update(part)
        ws.keep_pictures(part)
    if not copies.compare(items, r.pictures, lambda n, t: say("copies", n, t), cancelled, found):
        r.stopped = "copies"


def _calendar(job, trouble):
    try:
        return job.albums.calendar() if job.albums.calendar else []
    except Exception as e:                      # never its address, not even in the log
        log.warning("No calendar: %s", type(e).__name__)
        trouble.append(str(e) if isinstance(e, calendars.Trouble) else f"The calendar was not read ({type(e).__name__}).")
        return []


def _cloud(job, store, r, say, cancelled, trouble):
    from . import index
    by = {str(i.path): i for i in r.items if i.kind == "photo"}
    new, scored = look.todo([i.path for i in by.values()], store, by)
    allowed = set(job.approval.estimate.paths) - job.approval.used
    send = [str(p) for p in new + (scored if job.again else []) if str(p) in allowed]
    if not send:
        return
    search = index.Index()

    def answered(path, value):
        store.put(path, value)
        search.look(by[path], value)
        r.looked += 1
    try:
        say("cloud", 0, len(send))
        errors = look.ask(send, job.approval, job.key, job.call, answered, lambda n, t: say("cloud", n, t), cancelled)
    finally:
        search.close()
    left = len(send) - r.looked - len(errors)
    if cancelled() and left:
        r.stopped = "cloud"
    if errors:
        last = list(errors.values())[-1]
        trouble.append(f"Cloud AI gave up after {len(errors)} failures; {left} photos were not sent. Last error: {last[:200]}" if left and not r.stopped
                       else f"Cloud AI gave no answer for {len(errors)} photos. Last error: {last[:200]}")


def _known_faces(items):
    """People named in the local face index are a reason to offer a photo to an album."""
    from . import people
    index = people.FaceIndex()
    try:
        names = index.people_on()
    finally:
        index.close()
    for it in items:
        if str(it.path) in names:
            it.faces = sorted(names[str(it.path)])


def _albums(job, ws, store, r, say, cancelled, trouble):
    said = {}
    for it in r.items:
        a = store.get(it.path) if it.kind == "photo" else None
        if a and a.get("look"):
            said[it.path] = a["description"]
    _known_faces(r.items)
    say("albums", 0, 0)
    job.albums.plan = sorting.plan(r.items, job.albums.layout, Path(job.albums.root), language=job.albums.language)      # also after a stop, from what is known
    from .session import album_key
    names, events = ws.album_names(job.root), _calendar(job, trouble)
    asking = job.approval and job.approval.estimate.names
    said_in = "" if job.albums.language == "en" else "|" + job.albums.language      # names kept before 0.7.2 are English
    ask = []
    for ev in sorted(job.albums.plan.events, key=lambda e: -len(e.items)):
        key = album_key(ev)
        if ev.existing:
            continue
        event = calendars.name_for(events, ev.items)
        if event:
            ev.name, ev.named = event, "calendar"
        elif key + said_in in names:
            ev.name = names[key + said_in]
        elif key in names and not asking:       # better than a town, until one is asked in the language chosen
            ev.name = names[key]
        elif any(i.path in said for i in ev.items):
            ask.append((key, ev))
    if ask and asking and not cancelled():
        got = look.name_albums([dict(id=k, dates=f"{ev.start} to {ev.end}", towns=[ev.name] if ev.name else [],
                                     descriptions=[said[i.path] for i in ev.items if said.get(i.path)]) for k, ev in ask],
                               job.approval, job.key, job.name_call, lambda n, t: say("albums", n, t), cancelled, job.albums.language)
        ws.keep_album_names(job.root, {k + said_in: n for k, n in got.items()})
        for k, ev in ask:
            ev.name = got.get(k, ev.name)
    if cancelled() and not r.stopped:
        r.stopped = "albums"


def _seen_by_ai(store, r):
    """The places the AI recognised and the dates it read, for photos nothing else could place or date."""
    have = {(p.path, p.field) for p in r.found}
    for it in r.items:
        todo = [f for f, known in ((look.place_proposal, it.gps or (str(it.path), P.GPS) in have),
                                   (look.date_proposal, it.date or (str(it.path), P.DATE) in have)) if not known]
        a = store.get(it.path) if it.kind == "photo" and todo else None
        if a and a.get("look"):
            r.found += [p for p in (f(it, a) for f in todo) if p]


class Scan(QObject):
    """A job running beside the window. progress and over arrive in the window's own thread."""
    progress = Signal(str, int, int)
    over = Signal()

    def __init__(self, job, stopped=lambda: False):
        super().__init__()
        self.job, self.result, self.error = job, None, None
        self._stop, self._stopped = threading.Event(), stopped
        self._thread = threading.Thread(target=self._run, name="scan", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        try:
            self.result = run(self.job, self.progress.emit, lambda: self._stop.is_set() or self._stopped())
        except BaseException as e:              # shown by the window; a thread's own error would go unseen
            log.exception("The scan stopped on an error")
            self.error = e
        self.over.emit()
