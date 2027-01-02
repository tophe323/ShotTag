"""The window: the menu, the open folder and its progress, the pages, and what they share. A folder is read (start_scan),
the pages collect your answers as proposals and session choices, and Apply does them after a preview (write_accepted)."""
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                               QFileDialog, QMessageBox, QDialog, QDialogButtonBox,
                               QTableWidget, QTableWidgetItem, QFrame, QCheckBox)
from . import calendars, commit, config, errors, exif, journal as journal_mod, pipeline, proposals as P, scan, settings, shell, shortcuts, theme
from .errors import log
from .pipeline import gather
from .session import Session
from .widgets import Busy, Segments, closes_busy

def show_value(field, v):
    if v in (None, "", []):
        return "—"
    if field == P.DATE:
        s = str(v)
        return s[:10].replace(":", "-") + s[10:16]
    if field == P.GPS:
        return f"{float(v[0]):.5f}, {float(v[1]):.5f}"
    if field == P.FAVOURITE:
        return "★" if v else "☆"
    if field == P.PEOPLE:
        return ", ".join(v) if isinstance(v, list) else str(v)
    if field == P.REGIONS:
        rs = v if isinstance(v, list) else [v]
        return ", ".join(r["name"] for r in rs)
    if field in (P.KEYWORDS, P.WORDS):
        return ", ".join(v)
    if field == P.ROLES:
        return ", ".join(P.ROLE_NAMES[r] for r in v)
    if field == P.SCORE:
        text = ", ".join(f"{k} {v[k]}" for k in ("technique", "composition", "people", "emotion") if v[k] is not None)
        return f"{v['score']}/100 ({text})" + (f" · top {v['top']}" if v["top"] else "")
    if field == P.PLACE:
        parts = [v.get("city"), v.get("state"), v.get("country")]
        text = ", ".join(x for x in parts if x)
        return f"{text} ({v['cc']})" if v.get("cc") else text
    return str(v)


def result_text(p):
    """What happened when a proposal was written."""
    return p.result.format(**getattr(p, "result_args", {}))


def why_text(p):
    t = P.WHY.get(p.why, p.why)
    args = dict(p.why_args)
    if "cc" in args and "town" in args:
        from . import geocode
        args["place"] = f"{args['town']} ({geocode.shared().country_name(args['cc'])})"
    try:
        return t.format(**args)
    except (KeyError, IndexError):
        return t


class DataFolderDialog(QDialog):
    """Where ShotTag keeps face fingerprints, names, the journal and its indexes. Asked at first
    run; a cloud-synced folder needs your explicit yes, since face data should stay on this PC."""

    def __init__(self, parent=None, current=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QLineEdit
        from . import tools
        self.setObjectName("page")
        self.setStyleSheet(theme.stylesheet())
        self.setWindowTitle("Data folder")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        head = QLabel("Data folder")
        head.setObjectName("title")
        lay.addWidget(head)
        hint = QLabel("ShotTag keeps face fingerprints, people's names, the journal of every change and its "
                         "indexes in this folder. It holds no photos.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        row = QHBoxLayout()
        self.path = QLineEdit(str(current or tools.default_data_folder()))
        self.path.setObjectName("data_folder")
        self.path.textChanged.connect(self.check)
        pick = QPushButton("Choose…")
        pick.clicked.connect(self.choose)
        row.addWidget(self.path, 1)
        row.addWidget(pick)
        lay.addLayout(row)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setObjectName("warning")
        lay.addWidget(self.warning)
        self.accept_cloud = QCheckBox()
        self.accept_cloud.toggled.connect(self.check)
        lay.addWidget(self.accept_cloud)
        box = QDialogButtonBox()
        self.ok = box.addButton("Use this folder", QDialogButtonBox.AcceptRole)
        self.ok.setObjectName("primary")
        box.accepted.connect(self.accept)
        lay.addWidget(box)
        self.check()
        self.resize(640, 0)

    def choose(self):
        d = QFileDialog.getExistingDirectory(self, "Data folder", self.path.text())
        if d:
            self.path.setText(str(Path(d)))

    def check(self):
        from . import tools
        service = tools.cloud_service(self.path.text())
        self.warning.setVisible(bool(service))
        self.accept_cloud.setVisible(bool(service))
        if service:
            self.warning.setText(("This folder is synced by {service}: your face fingerprints and people's names "
                                    "would be copied to its servers.").format(service=service))
            self.accept_cloud.setText("I accept that {service} keeps a copy of this data".format(service=service))
        self.ok.setEnabled(bool(self.path.text().strip()) and (not service or self.accept_cloud.isChecked()))

    def folder(self):
        return Path(self.path.text().strip())


class ApplyPreview(QDialog):
    """Everything Apply would do, line by line. Enter closes it without doing anything; applying takes a click or
    Ctrl+Enter."""

    def __init__(self, parent, plan):
        super().__init__(parent)
        self.setWindowTitle("Apply changes")
        self.setObjectName("page")
        self.setStyleSheet(theme.stylesheet())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        root = getattr(parent, "root", None)
        self.head = QLabel("Apply changes" + (f" to {Path(root).name}" if root else ""))
        self.head.setObjectName("title")
        lay.addWidget(self.head)
        moving = [m for m in plan.moves if m.src.suffix.lower() != ".xmp"]
        going = [m for m in moving if m.action == "move"]
        writing, cannot = [f for f in plan.files if f.possible], [f for f in plan.files if not f.possible]
        n = lambda x: shell.count(len(x), "file")
        one = lambda x, a, b: a if len(x) == 1 else b
        binned = [p for p in plan.bins if p not in plan.no_bin]
        said = []
        if going:
            said.append(f"{n(going)} {one(going, 'moves', 'move')} to {shell.count(len({m.dst.parent for m in going}), 'folder')}.")
        if len(going) < len(moving):
            rest = [m for m in moving if m.action != "move"]
            said.append(f"{n(rest)} {one(rest, 'is', 'are')} already in the album and {one(rest, 'stays', 'stay')}.")
        if writing:
            said.append(f"{n(writing)} {one(writing, 'gets', 'get')} new details, written {'in the file itself' if plan.mode == 'infile' else 'in an .xmp file beside it'}.")
        if cannot:
            said.append(f"{n(cannot)} cannot hold these details and {one(cannot, 'is', 'are')} left alone.")
        if binned:
            said.append(f"{n(binned)} {one(binned, 'goes', 'go')} to the Windows Recycle Bin.")
        if going or writing:
            said.append("Moves and details can be undone from the Journal." + (" Deleted files come back from the Recycle Bin." if binned else ""))
        self.said = QLabel(" ".join(said))
        self.said.setWordWrap(True)
        lay.addWidget(self.said)
        open_ones = {p.path for p in plan.proposals if p.status == "pending"} & {str(m.src) for m in going}
        self.warning = QLabel(
            f"{n(plan.no_bin)} {one(plan.no_bin, 'is', 'are')} on a drive without a Recycle Bin, so {one(plan.no_bin, 'it stays', 'they stay')}."
            if plan.no_bin else "")
        self.later = QLabel(
            f"{n(open_ones)} that {one(open_ones, 'moves', 'move')} still {one(open_ones, 'has', 'have')} suggestions to check. "
            "Open the album later to find them again." if open_ones else "")
        self.later.setObjectName("hint")
        self.later.setWordWrap(True)
        self.later.setVisible(bool(open_ones))
        self.warning.setObjectName("warning")
        self.warning.setWordWrap(True)
        self.warning.setVisible(bool(self.warning.text()))
        lay.addWidget(self.warning)
        lay.addWidget(self.later)
        rows = plan.rows()
        self.table = t = QTableWidget(len(rows), 4)
        t.setObjectName("dryrun")
        theme.table_look(t)
        t.setHorizontalHeaderLabels(["File", "What changes", "Now", "After"])
        for r, row in enumerate(rows):
            for col, v in enumerate(row):
                cell = QTableWidgetItem(v)
                cell.setToolTip(v)
                t.setItem(r, col, cell)
        for col, wide in enumerate((230, 130, 200)):
            t.setColumnWidth(col, wide)
        t.horizontalHeader().setStretchLastSection(True)
        kind = [{"Folder": "moves", "Recycle Bin": "bin"}.get(row[1], "details") for row in rows]
        self.kinds = Segments(("all", "details", "moves", "bin"), "all")
        self.kinds.set_texts(["Everything"] + [f"{name} {kind.count(k):,}" for k, name in (("details", "Details"), ("moves", "Moves"), ("bin", "Recycle Bin"))])
        for k, b in self.kinds.buttons.items():
            b.setEnabled(k == "all" or k in kind)
        self.kinds.changed.connect(lambda k: [t.setRowHidden(r, k not in ("all", x)) for r, x in enumerate(kind)])
        lay.addWidget(self.kinds)
        lay.addWidget(t, 1)
        box = QHBoxLayout()
        box.addStretch(1)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setDefault(True)
        self.cancel_button.clicked.connect(self.reject)
        self.write_button = QPushButton(f"Apply {shell.count(plan.count, 'change')}")
        self.write_button.setObjectName("primary")
        self.write_button.setAutoDefault(False)
        self.write_button.setToolTip("Ctrl+Enter")
        self.write_button.setEnabled(bool(going or writing or binned))
        self.write_button.clicked.connect(self.accept)
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self, lambda: self.write_button.isEnabled() and self.accept())
        box.addWidget(self.cancel_button)
        box.addWidget(self.write_button)
        lay.addLayout(box)
        self.resize(960, 580)
        self.cancel_button.setFocus()


def ai_name(approval):
    from .folders import NAMES
    return NAMES[approval.estimate.provider] if approval else "Cloud AI"


class MainWindow(QMainWindow):
    # The pages of the stack. self.pages holds the four with suggestions: DATES, PLACES, CONFIRM, PHOTOS
    FOLDERS, DATES, PLACES, CONFIRM, PHOTOS, JOURNAL, SETTINGS, SEARCH, KNOWN, SETUP, NAME = range(11)

    def __init__(self):
        super().__init__()
        self.settings = settings.load()
        self._workspace, self._saved_root = None, None      # answers kept between sessions, and for which folder
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self.save_answers)
        self.faces_read, self.scan_stopped = 0, ""      # the stage Stop was pressed in: read, faces, cloud, albums
        self.items, self.proposals, self._by_path = [], [], {}
        self.session, self.qualities = Session(), {}        # the virtual folders; {path: how sharp, how bright}
        self.pictures = {}                      # {path: hash of the picture data}, where a copy is possible
        self._undo = []                         # what Ctrl+Z takes back, the last one at the end
        self.root = None
        self.unread = {}                    # files ExifTool could not read, with its error
        self._journal = None
        self.et = exif.ExifTool()
        self.et.idle = lambda: Busy.now and QApplication.processEvents()     # behind the mask only Stop answers
        app = QApplication.instance()
        theme.apply_theme(app, self.settings["theme"])
        app.styleHints().colorSchemeChanged.connect(self.follow_windows)
        self.setStyleSheet(theme.stylesheet())

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.rail = shell.Rail()
        self.rail.chosen.connect(self.open_row)
        self.brand, self.coffee_row, self.settings_button = (self.rail.brand, self.rail.row["coffee"], self.rail.row["settings"])
        lay.addWidget(self.rail)

        right = QWidget()
        right.setObjectName("page")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(24, 14, 20, 14)
        rl.setSpacing(10)
        self.strip = shell.Strip()
        self.strip.change.connect(self.change_folder)
        self.strip.chosen.connect(self.open_state)
        self.strip.setup.connect(lambda: self.set_up(self.root))
        rl.addWidget(self.strip)
        self.tabs = shell.PageTabs({"details": ("dates", "places"), "people": ("name", "confirm", "known")})
        self.tabs.chosen.connect(self.open_tab)
        rl.addWidget(self.tabs)
        self.stack = shell.Pages()
        rl.addWidget(self.stack, 1)
        self.footer = QFrame()
        self.footer.setObjectName("footer")
        bottom = QHBoxLayout(self.footer)
        bottom.setContentsMargins(0, 10, 0, 0)
        left = QVBoxLayout()
        left.setSpacing(0)
        self.staged = QLabel()                  # what waits for Apply; under it, what just happened
        self.staged.setObjectName("staged")
        self.staged.setWordWrap(True)
        self.status = QLabel()
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        left.addWidget(self.staged)
        left.addWidget(self.status)
        self.write_button = QPushButton("Apply changes…")
        self.write_button.setObjectName("primary")
        self.write_button.clicked.connect(lambda: self.write_accepted())
        shortcuts.install(shortcuts.WINDOW, self, self)
        self.discard_button = QPushButton("Discard…")
        self.discard_button.setToolTip("Takes back everything staged in this folder. Your files stay as they are.")
        self.discard_button.clicked.connect(lambda: self.discard())
        bottom.addLayout(left, 1)
        for b in (self.discard_button, self.write_button):
            bottom.addWidget(b)
        rl.addWidget(self.footer)
        lay.addWidget(right, 1)
        self.setCentralWidget(root)

        self._face_model = self._face_index = None
        self.people_stale, self._new_faces = False, {}      # faces answered since the suggestions were made; the faces to name
        self._search_index = None
        from .photosui import PhotosPage
        from .previews import Films, Loader
        from .review import DetailsPage
        from .peopleui import ConfirmPage, KnownPage, NamePage, load_face
        from .folders import FoldersPage, SetupPage
        from .journalui import JournalPage
        from .searchui import SearchPage
        from .settingsui import SettingsPage
        self.face_pictures, self.films = Loader(load_face, 300), Films()
        self.pages = [DetailsPage(self, {P.DATE}), DetailsPage(self, {P.GPS, P.PLACE}), ConfirmPage(self, {P.PEOPLE, P.REGIONS}), PhotosPage(self)]
        self.folders_page, self.journal_page, self.settings_page = FoldersPage(self), JournalPage(self), SettingsPage(self)
        self.search_page, self.known_page, self.setup_page, self.name_page = SearchPage(self), KnownPage(self), SetupPage(self), NamePage(self)
        for pg in (self.folders_page, *self.pages, self.journal_page, self.settings_page, self.search_page, self.known_page,
                   self.setup_page, self.name_page):        # in the order of the numbers above
            self.stack.addWidget(pg)
        self.recent, self.search_box = self.folders_page.recent, self.search_page.box
        self.setWindowTitle(f"ORB > {config.APP} {config.VERSION}")
        self.update_write_button()
        self.resize(1320, 800)
        self.setMinimumSize(1040, 720)          # said here, or a page being laid out makes the window grow for good
        self.go(self.FOLDERS)

    # --- pages
    def go(self, i):
        """Shows page i (the numbers above), up to date, with the keys on its list."""
        self.stack.setCurrentIndex(i)
        page = self.stack.widget(i)
        if i in (self.CONFIRM, self.NAME, self.KNOWN) and self.people_stale:
            self.update_people(keep_undo=True)
        if i != self.SETUP:
            page.reload()
        if i == self.PHOTOS:
            page.grid.setFocus()                    # the keys act on the photos at once
        elif i in (self.DATES, self.PLACES, self.CONFIRM, self.NAME, self.KNOWN, self.JOURNAL):
            page.take_keys()
        self.mark_steps()

    @property
    def busy(self):
        """The mask on screen while something long runs, or None."""
        return Busy.now

    # --- the frame: menu, tabs, open folder
    def open_row(self, key):
        """A row of the menu."""
        if key == "coffee":
            self.settings_page.open_kofi()
        else:
            self.go({"folders": self.FOLDERS, "photos": self.PHOTOS, "details": self.DATES, "people": self.people_start(),
                     "search": self.SEARCH, "journal": self.JOURNAL, "settings": self.SETTINGS}[key])

    def open_tab(self, group, key):
        self.go({"dates": self.DATES, "places": self.PLACES, "name": self.NAME, "confirm": self.CONFIRM, "known": self.KNOWN}[key])

    def open_state(self, key):
        """A click on the progress of the open folder: the page where that is done."""
        if key == "staged":
            self.write_accepted()
        elif key == "read":
            self.show_read()
        elif key == "ai" and self.cloud_seen() < sum(i.kind == "photo" for i in self.items):
            self.scan_photos()                                  # the rest, with its count and cost first
        else:
            self.go({"faces": self.people_start(), "ai": self.PHOTOS}[key])

    def show_read(self):
        """What was read of the open folder, what could not be, and how to read it all again."""
        photos = sum(i.kind == "photo" for i in self.items)
        dlg = shell.ReadDialog(self, photos, len(self.items) - photos, sorted(self.unread), self.scan_stopped == "read")
        dlg.again.connect(self.read_all)
        dlg.rest.connect(lambda: self.reopen(self.root))
        dlg.open()
        return dlg

    def read_all(self):
        """Opening a folder reads only new and changed files. This reads them all."""
        self.workspace.read_again([i.path for i in self.items])
        self.reopen(self.root)

    def tab_texts(self):
        return self.tabs.texts()

    def mark_steps(self):
        """The menu, the tabs, and the open folder with its progress, as they are now."""
        i = self.stack.currentIndex()
        photos = self.pages[self.PHOTOS - 1]
        waiting = {n: sum(p.status == "pending" for p in self.pages[n - 1].mine()) for n in (1, 2, 3)}
        looks = sum(photos.state(p) in ("pending", "failed") for p in photos._props)
        lit = {self.PHOTOS: "photos", self.DATES: "details", self.PLACES: "details", self.CONFIRM: "people", self.NAME: "people", self.KNOWN: "people", self.SEARCH: "search",
               self.JOURNAL: "journal", self.SETTINGS: "settings"}.get(i, "folders")
        note = lambda n: f"{n:,}" if n else ""
        self.rail.show_state(lit, {"photos": note(looks), "details": note(waiting[1] + waiting[2]), "people": note(waiting[3] + len(self.new_faces()))},
                             self.root is not None)
        with_n = lambda name, n: f"{name} {n:,}" if n else name
        if i in (1, 2):
            self.tabs.show_state("details", "dates" if i == 1 else "places",
                                 [with_n("Dates", waiting[1]), with_n("Places", waiting[2])])
        elif i in (3, self.NAME, self.KNOWN):
            self.tabs.show_state("people", {3: "confirm", self.NAME: "name"}.get(i, "known"),
                                 [with_n("Name new faces", len(self.new_faces())), with_n("Confirm matches", waiting[3]),
                                  with_n("Known faces", len(self.face_index().names()))])
        else:
            self.tabs.show_state(None)
        self.show_folder()

    def show_folder(self):
        """The strip above every page and the bar under it."""
        setting_up = self.stack.currentIndex() == self.SETUP and self.setup_page.folder not in (None, self.root)
        self.strip.setVisible(bool(self.root) and not setting_up)       # one folder on screen: the one being set up
        self.footer.setVisible(bool(self.root) and not setting_up)
        n = self.staged_count()
        self.staged.setVisible(self.root is not None)
        details, moving, binned = self.staged_parts()
        self.staged.setText(f"{n:,} staged: " + ", ".join(x for x in (
            shell.count(details, "detail") if details else "", shell.count(moving, "move") if moving else "",
            f"{binned:,} to bin" if binned else "") if x) + ". Your files have not changed." if n else "Nothing staged yet.")
        for b in (self.write_button, self.discard_button):
            b.setVisible(self.root is not None)
            b.setEnabled(n > 0)
        if self.root:
            photos = [i for i in self.items if i.kind == "photo"]
            stopped = {"faces": self.scan_stopped == "faces", "ai": self.scan_stopped == "cloud"}

            def part(key, name, k):
                if stopped[key] and k < len(photos):
                    return f"{name} stopped at {k:,}"
                return f"{name} not run" if not k else f"{name} {k:,}" + (f" of {len(photos):,}" if k < len(photos) else "")
            self.strip.show_state(self.root, {
                "read": f"Read {len(self.items):,}" + (", stopped" if self.scan_stopped == "read" else "") +
                (f", {len(self.unread):,} unreadable" if self.unread else ""),
                "faces": part("faces", "Faces", self.faces_read), "ai": part("ai", "Cloud AI", self.cloud_seen()),
                "staged": f"{n:,} staged" if n else "Nothing staged"})

    def cloud_seen(self):
        """How many of the open photos have a Cloud AI score, whichever version asked for it."""
        page = self.pages[self.PHOTOS - 1]
        return sum(1 for i in self.items if i.kind == "photo" and str(i.path) in page._items and
                   (page.score_of(str(i.path)) or {"by": "local"})["by"].split("-")[0] != "local")

    def change_folder(self):
        self.choose_folder()

    def save_settings(self):
        settings.save(self.settings)

    def open_folder(self, folder):
        """A folder picked or dropped: straight on when it was set up before, else its two questions."""
        known = self.workspace.folder(folder)
        self.reopen(folder) if known and known["organize"] else self.set_up(folder)

    def scan_photos(self):
        """Cloud AI goes through the setup screen, with its count and cost."""
        self.set_up(self.root, add_cloud=True)

    def set_up(self, folder, add_cloud=False):
        self.setup_page.open(folder, add_cloud)
        self.go(self.SETUP)

    def reopen(self, folder):
        """A recent folder, as you left it: only what is new or changed is read, and nothing is sent."""
        known = self.workspace.folder(folder) or {}
        organize = known.get("organize") == "yes"
        self.start_scan(folder, organize, faces=bool(known.get("faces") or known.get("organize")))

    @closes_busy
    def start_scan(self, folder, organize=False, approval=None, key="", again=False, answers=None, faces=True, stay=False):
        """Reads the folder, finds the faces, asks Cloud AI when approval says so, and proposes albums when
        organize does, beside the window. answers: the two given on the setup screen. stay: the page on show stays.
        Returns what was found."""
        from PySide6.QtCore import QEventLoop
        from . import library
        folder = Path(folder)
        self.save_answers()
        albums = None
        if organize:
            root = Path(self.settings["pictures_root"])
            albums = pipeline.Albums(root, library.Layout.from_dict(self.settings["layout"]) or library.detect(root).layout,
                                     language=self.settings["album_language"], calendar=calendars.source())
        labels = {"read": "Reading your photos and videos…", "faces": "Finding faces, on this PC only…",
                  "junk": "Looking for blurry and repeated photos, on this PC only…",
                  "copies": "Comparing files that look identical, on this PC only…",
                  "cloud": f"Asking {ai_name(approval)} about each photo…", "albums": "Proposing albums…"}
        box = Busy(labels["read"], "Stop", 0, 0, self)
        box.stop_button.setToolTip("Everything done so far is kept.")
        box.stop_button.clicked.connect(lambda: box.setLabelText("Stopping. What is done is kept…"))
        box.show()

        def show(stage, done, total):
            if not box.wasCanceled():
                box.setLabelText(labels[stage])
                box.setMaximum(total)
                box.setValue(done)
        scan_now = pipeline.Scan(pipeline.Job(folder, self.face_model if faces else None, approval, key, again, albums), box.wasCanceled)
        wait = QEventLoop()
        scan_now.progress.connect(show)
        scan_now.over.connect(wait.quit)
        scan_now.start()
        wait.exec()
        if scan_now.error:
            raise scan_now.error
        r = scan_now.result
        self.settings["last_folder"] = str(folder)
        self.save_settings()
        self.root, self._saved_root = folder, None
        self.items, self.unread, self.qualities = r.items, r.unread, dict(r.qualities)
        self.pictures = dict(r.pictures)
        places = dict(shots=self.settings["screenshots_folder"] or None, memes=self.settings["memes_folder"] or None) if albums else {}
        self.session = Session(folder, organize, albums and albums.plan, albums and albums.root, albums and albums.layout, places,
                               self.workspace.choices(folder))
        self.set_proposals([])
        before = (self.workspace.folder(folder) or {}).get("stopped")
        self.scan_stopped = r.stopped
        self._take(r.found)
        if faces:
            self.update_people()
        if before == "cloud" and not r.stopped and not approval and self.cloud_seen() < sum(i.kind == "photo" for i in self.items):
            self.scan_stopped = "cloud"         # still waiting for the rest
        if answers:
            self.workspace.note(folder, organize=answers[0], cloud=answers[1])
        self.note_state()
        box.close()
        self.go(self.stack.currentIndex() if stay else self.PHOTOS)
        self.pages[self.PHOTOS - 1].open_first()
        if r.trouble:
            self.status.setText(r.trouble)
        return r

    def note_state(self):
        """How far this folder went, for Folders."""
        self.workspace.note(self.root, faces=self.faces_read, looked=self.cloud_seen(), stopped=self.scan_stopped,
                            moving=self.session.staged())

    # --- answers kept between sessions
    @property
    def workspace(self):
        if self._workspace is None:
            from .workspace import Workspace
            self._workspace = Workspace()
        return self._workspace

    def staged_count(self):
        return sum(self.staged_parts())

    def staged_parts(self):
        """(details, moves, files to the bin) that wait for Apply. A file on its way to the bin gets no details."""
        binned = self.session.binned
        return (P.count_details([p for p in self.proposals if p.status == "accepted" and p.path not in binned]), len(self.session.moves()), len(self.session.bins()))

    def save_answers(self, again=()):
        self._save_timer.stop()
        if self._saved_root is not None:
            try:
                self.workspace.save(self._saved_root, self.proposals, again)
                self.workspace.keep_choices(self._saved_root, self.session.to_save())
                self.workspace.note(self._saved_root, moving=self.staged_count() - sum(p.status == "accepted" for p in self.proposals))
            except Exception as e:              # a full disk: say so, keep the answers on screen
                log.exception("Answers not saved")
                self.status.setText(f"Your answers could not be saved: {type(e).__name__}: {e}")

    def count_faces(self):
        """How many of the open photos went through the face search."""
        photos = [str(i.path) for i in self.items if i.kind == "photo"]
        self.faces_read = self.face_index().read_count(photos) if photos else 0

    def discard(self, confirm=None):
        """Everything staged in this folder goes back to its question. No file is touched."""
        n = self.staged_count()
        if not n:
            return None
        text = f"Take back {shell.count(n, 'staged change')}? Details and albums become suggestions again, and nothing is left in the " \
               "Recycle Bin of this page. Your files stay as they are."
        yes = confirm(text) if confirm else QMessageBox.question(self, "Discard", text) == QMessageBox.Yes
        if not yes:
            return None
        self.remember("discarding")
        before = self._undo[-1]
        for p in self.proposals:
            if p.status == "accepted":
                p.status = "pending"
        self.session.discard()
        self.set_proposals(self.proposals, keep_undo=True)
        self._undo = [before]                       # even this can be taken back
        self.save_answers()
        self.status.setText(f"{shell.count(n, 'change')} taken back. Ctrl+Z stages them again.")
        return n

    # --- taking back the last decision
    def remember(self, what, faces=False):
        """Called just before a decision. what: said when it is taken back. faces: it is about who someone is."""
        self._undo.append((what, self.session.snapshot(), [(p, dict(p.__dict__)) for p in self.proposals],
                           (self.face_index().answers(), self.people_stale) if faces else None))
        del self._undo[:-50]

    def undo(self):
        """Ctrl+Z: the last decision on this folder is open again. Files already changed are undone from the Journal."""
        if not self._undo:
            self.status.setText("Nothing to take back. Changes already applied are undone from the Journal.")
            return
        what, choices, props, faces = self._undo.pop()
        if faces:
            self.face_index().put_back(faces[0])
            self.people_stale, self._new_faces = faces[1], {}
        for p, was in props:
            p.__dict__.clear()
            p.__dict__.update(was)
        self.proposals = [p for p, _was in props]
        self.session.go_back(choices)
        self.reload_pages()
        self.update_write_button()
        self.status.setText(f"Taken back: {what}.")

    def find(self):
        self.go(self.SEARCH)
        self.search_box.setFocus()

    @staticmethod
    def closed_by_user(event):
        """The window's X, Alt+F4, or Windows shutting down."""
        return event.spontaneous()

    def ask_close(self, n):
        box = shell.CloseQuestion(self, n)
        box.exec()
        box.deleteLater()
        return box.answer

    # --- the look
    def set_theme(self, mode):
        """Light, dark, or the same as Windows. Everything on screen changes at once."""
        self.settings["theme"] = mode
        settings.save(self.settings)
        self.apply_look()

    def apply_look(self):
        theme.apply_theme(QApplication.instance(), self.settings["theme"])
        self.setStyleSheet(theme.stylesheet())
        if hasattr(self, "settings_page"):
            self.settings_page.colour_link()

    def follow_windows(self, *_):
        if self.settings["theme"] == "auto" and theme.resolve("auto") != theme.name():
            self.apply_look()

    def scan_model(self, provider):
        """The model a scan with this AI uses."""
        from . import ai
        m = self.settings["scan_claude" if provider == "claude" else "gemini_model"]
        return m if m in ai.PROVIDERS[provider]["models"] else ai.PROVIDERS[provider]["default"]

    def journal(self):
        if self._journal is None:
            self._journal = journal_mod.Journal()
        return self._journal

    def carry(self, places):
        """What the AI said, the faces and the search data go with files that moved."""
        if places:
            self.answers.moved(places)
            self.face_index().moved(places)
            self.search_index().moved(places)
            self.workspace.read_again([*places, *places.values()])

    def after_undo(self, back, fresh):
        """Files are where they were, with the details they had. fresh: those whose faces were known just before. The open
        folder is read again when one of them is in it; nothing gets staged by that."""
        from . import commit
        commit.follow(self.items, self.proposals, back.places)
        self.carry(back.places)
        self.session.moved(back.places)
        self.answers.undone(back.details)
        self.face_index().same_picture([p for p in (back.places.get(x, x) for x in fresh) if p in set(back.details)])
        self.workspace.read_again(back.details)
        inside = self.root and Path(self.root)
        if inside and (not back.files or any(inside in Path(p).parents for p in [*back.places, *back.files])):
            known, page = self.workspace.folder(self.root) or {}, self.stack.currentIndex()
            if known.get("organize"):
                self.start_scan(self.root, known["organize"] == "yes", faces=bool(known.get("faces")), stay=True)
            else:
                self.load_folder(self.root, show_progress=False)
                self.go(page)
        elif back.details:                      # another folder: its own words are read again when it opens
            log.info("%d files put back outside the open folder", len(back.details))

    # --- what every folder shares
    def search_index(self):
        if self._search_index is None:
            from . import index
            self._search_index = index.Index()
        return self._search_index

    def run_search(self, query):
        """Every photo ShotTag has read that matches, on the Search page."""
        self.go(self.SEARCH)
        self.search_box.setText(query or "")
        return self.search_page.search()

    def open_photo(self, path):
        """A photo found by Search, on the Photos page of its folder."""
        path = Path(path)
        if not self.item_at(path):
            known = [f["root"] for f in self.workspace.folders(-1) if Path(f["root"]) in path.parents]
            self.open_folder(known[0] if known else path.parent)
        if self.item_at(path):                  # not when the folder is only being set up
            page = self.pages[self.PHOTOS - 1]
            self.go(self.PHOTOS)
            page.open(self.session._folder(str(path)))
            page.select(str(path))

    def close_databases(self):
        """Before the data folder moves: nothing may hold its files open."""
        if getattr(self, "_answers", None):
            self._answers.close()
            self._answers = None
        self.save_answers()
        for attr in ("_journal", "_face_index", "_folder_journal", "_search_index", "_workspace"):
            db = getattr(self, attr, None)
            if db is not None:
                db.close()
                setattr(self, attr, None)

    def close_folder_journal(self):
        """The copy beside the photos, before it is written anew."""
        if getattr(self, "_folder_journal", None) is not None:
            self._folder_journal.close()
            self._folder_journal = None

    def folder_journal(self):
        """The journal copy beside the photos of the open folder, if there is one."""
        if not self.root:
            return None
        path = journal_mod.copy_path(self.root)
        if not path.is_file():
            return None
        if getattr(self, "_folder_journal", None) is None or self._folder_journal.path != path:
            self._folder_journal = journal_mod.Journal(path)
        return self._folder_journal

    def face_model(self):
        if self._face_model is None:
            from . import faces
            self._face_model = faces.FaceModel()
        return self._face_model

    def face_index(self):
        if self._face_index is None:
            from . import people
            self._face_index = people.FaceIndex()
            self._face_index.limit = self.settings["face_chance"] / 100
        return self._face_index

    def update_people(self, keep_undo=False, renamed=None):
        """Face suggestions again, after an answer about faces: what you accepted or rejected is kept."""
        from . import people
        was = renamed or (None, None)
        before = {(p.path, was[1] if p.person == was[0] else p.person): p for p in self.proposals if p.field == P.REGIONS}
        new = []
        for p in people.propose(self.face_index(), self.items):
            old = before.get((p.path, p.person))
            if old and old.status != "pending" and (old.person == p.person or old.status == "accepted"):
                same = abs(old.new["x"] - p.new["x"]) < .02 and abs(old.new["y"] - p.new["y"]) < .02
                if same and old.person != p.person:
                    p.status = old.status
                elif same or old.status != "rejected":          # a no is about that face only, not about another one on the photo
                    old.face = p.face if same else old.face
                    p = old
            new.append(p)
        self.people_stale = False
        self.set_proposals([p for p in self.proposals if p.field != P.REGIONS] + new, keep_undo)

    def set_face_chance(self, percent):
        """From which chance on a face is suggested as someone."""
        self.settings["face_chance"] = percent
        self.save_settings()
        self.face_index().limit = percent / 100
        self.people_stale = True                        # suggested again when a People page opens

    def faces_changed(self, renamed=None):
        """You said who someone is, or is not: the suggestions and the People pages follow."""
        self.update_people(keep_undo=True, renamed=renamed)

    def name_faces(self, ids, name, not_them=None, left_out=()):
        """These faces are name (and not not_them); the ones left out are someone else. Staged for the photos of the open folder."""
        index, name = self.face_index(), self.spelling(name)
        self.remember(f"the name {name}", faces=True)
        if not_them and not_them != name:
            index.not_this_person(ids, not_them)
        index.name(ids, name)
        if left_out:
            index.not_this_person(list(left_out), name)
        self.update_people(keep_undo=True)
        mine = [p for p in self.proposals if p.field == P.REGIONS and p.person == name]
        staged = [p for p in mine if p.face in set(ids) and p.status in ("pending", "rejected")]
        for p in staged:
            p.status = "accepted"
        self.reload_pages()
        self.update_write_button()
        more = sum(p.status == "pending" for p in mine)
        self.status.setText(f"{name}: " + (f"{shell.count(len(staged), 'photo')} staged." if staged else "nothing to write in this folder.") +
                            (f" {shell.count(more, 'more match', 'more matches')} to confirm." if more else ""))

    def spelling(self, name):
        """The name as it is already written for someone known, whatever the capitals."""
        name = " ".join((name or "").split())
        return next((n for n in self.face_index().names() if n.casefold() == name.casefold()), name)

    def new_faces(self, ignored=False):
        """The faces of the open folder nobody named yet, grouped by person, or the ones you ignored."""
        if ignored not in self._new_faces:
            photos = {str(i.path) for i in self.items if i.kind == "photo"}
            self._new_faces[ignored] = self.face_index().unknown_groups(ignored=ignored, paths=photos) if photos else []
        return self._new_faces[ignored]

    def waiting_matches(self):
        return sum(p.status == "pending" for p in self.pages[2].mine())

    def people_start(self):
        """The view of People where something waits: names, then matches. Without a folder, the people you know."""
        if not self.root:
            return self.KNOWN
        return 3 if self.waiting_matches() and not self.new_faces() else self.NAME

    @closes_busy
    def find_faces(self):
        """The faces of the open folder, on this PC only."""
        if not self.items:
            return
        dlg = Busy("Loading the face model…", "Stop", 0, 0, self)
        dlg.show()                       # at once: the model takes a while to load
        QApplication.processEvents()
        model = self.face_model()
        dlg.setLabelText("Finding faces, on this PC only…" if model.gpu else
                         "Finding faces, on this PC only. Slow: no NVIDIA graphics card was found.")

        def progress(done, total):
            dlg.setMaximum(total)
            dlg.setValue(done)
            QApplication.processEvents()
        self.face_index().index(self.items, model, progress, dlg.wasCanceled)
        dlg.close()
        self.count_faces()
        self.update_people()

    def update_write_button(self):
        self._save_timer.start()
        pending = sum(p.status == "pending" for p in self.proposals)
        self.status.setText(f"{shell.count(len(self.items), 'file')} read.  {shell.count(pending, 'suggestion')} to check.")
        if hasattr(self, "name_page"):          # not while the window is still being built
            self.mark_steps()

    # --- reading
    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Choose the folder with your photos and videos",
                                             self.settings.get("last_folder", ""))
        if d:
            self.open_folder(d)

    @closes_busy
    def load_folder(self, folder, show_progress=True):
        """Reads a folder nobody answered the two questions for, dates and places only."""
        self.save_answers()                 # the folder before, with everything decided there
        self._saved_root = None
        self.root = Path(folder)
        self.items, self.unread, self.qualities, self.pictures = [], {}, {}, {}
        self.session = Session(self.root, False, saved=self.workspace.choices(self.root))
        self.set_proposals([])              # nothing of the folder before, should this one fail
        dlg = None
        if show_progress:
            dlg = Busy("Reading your photos and videos…", "Stop", 0, 0, self)
            dlg.show()                      # at once: listing a big folder takes a while before the count is known
            QApplication.processEvents()

        def progress(done, total):
            if dlg:
                dlg.setMaximum(total)
                dlg.setValue(done)
            QApplication.processEvents()

        stop = (lambda: dlg.wasCanceled()) if dlg else (lambda: False)
        self.items = scan.scan(self.root, progress, stop, et=self.et, unread=self.unread)
        if dlg:
            dlg.setLabelText("Looking for dates and places…")
            dlg.setMaximum(0)
            QApplication.processEvents()
        self.scan_stopped = "read" if dlg and dlg.wasCanceled() else ""
        self.qualities = self.workspace.qualities([i.path for i in self.items])
        self.pictures = self.workspace.pictures([i.path for i in self.items])
        self._take(gather(self.items))
        self.note_state()
        if dlg:
            dlg.close()
        self.go(self.PHOTOS)

    def _take(self, found):
        """The suggestions just found for self.items, with the answers given before."""
        photos = self.pages[self.PHOTOS - 1]
        photos.forget()
        answered = photos.remember(self.items)      # answers of the AI not written yet
        self.search_index().read(self.items, {p.path: f"{p.new.get('city') or ''}, {p.new.get('country') or ''}".strip(", ")
                                              for p in found if p.field == P.PLACE and p.new}, None if self.scan_stopped == "read" else self.root)
        for p in found:
            if p.field == P.FAVOURITE:         # Google Photos' favourites: a suggestion on the Photos page, no more
                photos.suggest(p.path, "Favourite")
        found = [p for p in found if p.field != P.FAVOURITE] + answered
        try:
            found = self.workspace.restore(self.root, found, [str(i.path) for i in self.items])
            self.workspace.opened(self.root, sum(i.kind == "photo" for i in self.items),
                                  sum(i.kind != "photo" for i in self.items), self.scan_stopped != "read")
            self._saved_root = self.root
        except Exception:                   # the photos still open; new answers are then not kept, and the log says why
            log.exception("Saved answers not read")
        self.count_faces()
        self.people_stale = True            # who is on these photos: asked when a People page opens, or by the scan
        self.set_proposals(found)
        photos.offer_remembered()
        photos.offer_saved()

    def set_proposals(self, proposals, keep_undo=False):
        if not keep_undo:
            self._undo.clear()              # what was decided before was about other suggestions
        self.proposals = P.number(proposals)
        self._by_path = {str(i.path): i for i in self.items}
        self._new_faces = {}
        self.reload_pages()
        self.update_write_button()

    def reload_pages(self):
        """Every page with suggestions, and the two about faces when one of them is on show."""
        for pg in self.pages:
            pg.reload()
        for pg in (getattr(self, "name_page", None), getattr(self, "known_page", None)):
            if pg is not None and pg is self.stack.currentWidget():
                pg.reload()

    def item_at(self, path):
        """The file of the open folder at that path, or None."""
        return self._by_path.get(str(path))

    # --- writing
    def write_accepted(self, confirm=None):
        """Apply: what is staged, shown first; after a yes the moves, then the details, then the Recycle Bin."""
        if Busy.now or not self.staged_count():
            return None
        items = {str(i.path): i for i in self.items}
        for p in self.proposals:
            if p.status == "accepted" and p.field == P.SCORE and (self.answers.get(p.path) or {}).get("look"):
                items[p.path].ran.add("look")       # said in the file's mark: this one was described
        plan = commit.plan(self.session, self.proposals, self.items, self.settings["mode"])
        dlg = ApplyPreview(self, plan)
        ok = confirm(dlg) if confirm else dlg.exec() == QDialog.Accepted
        dlg.deleteLater()
        if not ok:
            return None
        log.info("Applying: %d moves, %d files to write, %d to the bin (%s)", len(plan.moves), len(plan.files), len(plan.bins), plan.mode)
        labels = {"moves": "Moving your files…", "details": "Writing the details…", "bin": "Moving to the Recycle Bin…"}
        prog = Busy(labels["moves" if plan.moves else "details" if plan.files else "bin"], "Stop", 0, 0, self)
        prog.show()

        def say(stage, done, total):
            if not prog.wasCanceled():
                prog.setLabelText(labels[stage])
            prog.setMaximum(total)
            prog.setValue(done)
            QApplication.processEvents()
        fresh = set(self.face_index().up_to_date([f.path for f in plan.files]))
        size_of = lambda path: next(((i.width, i.height) for i in self.items if str(i.path) == str(path)), (0, 0))
        try:
            with self.films.rest():
                done = commit.apply(plan, self.journal(), self.et, self.root or "", say, prog.wasCanceled, size_of)
        except Exception as e:              # a full disk, a lost drive: say so, never stay behind the mask
            log.exception("Apply stopped")
            prog.close()
            self._after_trouble()
            self.status.setText(f"Stopped: {type(e).__name__}: {e}. What was done is in the Journal.")
            return None
        finally:
            prog.close()
        self._after_apply(plan, done, fresh)
        return done

    def _after_trouble(self):
        """Apply broke off: files may have moved without a word. The ones that are no longer there leave the page."""
        self.forget_files([str(i.path) for i in self.items if not i.path.exists()], drop=False)

    def _after_apply(self, plan, done, fresh=()):
        """The pages, the saved answers, the faces and the search follow what was just done. fresh: photos whose faces were
        known just before: the picture is the same, so they are not looked for again."""
        self.carry(done.moved)
        self.session.moved(done.moved)
        self.session.leave(done.there)
        if not done.stopped:
            self.session.applied()
        plans = [pl for pl in done.files if pl.possible is False or pl.message]      # the others: stopped before their turn
        left = len(done.files) - len(plans)
        for pl in plans:
            for p in pl.proposals:
                p.result_args = pl.message_args
                if not pl.possible:
                    p.status, p.result = "failed", pl.message
            if not pl.message.startswith("Written"):
                log.warning("Not written: %s: %s %s", pl.path, pl.message, pl.message_args or "")
        self._undo.clear()
        gone = [str(pl.path) for pl in plans if pl.gone]
        written = [str(pl.path) for pl in plans if pl.message.startswith("Written")]
        scored = {str(pl.path) for pl in plans if any(p.field == P.SCORE for p in pl.proposals)}
        self.answers.written([p for p in written if p in scored])
        self.answers.written([p for p in written if p not in scored], done=False)
        self.workspace.read_again(written)
        self.session.written(written)
        for pl in plans:                        # a match you confirmed is that person's face from now on
            if pl.message.startswith("Written"):
                for p in pl.proposals:
                    if p.field == P.REGIONS and p.face:
                        self.face_index().name([p.face], p.person)
        self.face_index().same_picture({done.moved.get(p, p) for p in fresh} & set(written))
        self._address_after_write(plans)
        self.search_index().read([i for i in self.items if str(i.path) in set(written)])
        inside = Path(self.root)
        self.forget_files([p for p in done.moved.values() if inside not in Path(p).parents], drop=False)
        self.forget_files([*gone, *done.binned])
        self.count_faces()
        for pg in self.pages:
            pg.update_counts()
        self.journal_page.reload()
        self.save_answers(again=written)
        self.note_state()
        self.mark_steps()
        log.info("Applied: %d moved, %d written, %d to the bin", len(done.moved), len(written), len(done.binned))
        failed = len(plans) - len(written) - len(gone)
        still = {p.path for p in self.proposals if p.status == "accepted"} | {p for p, _f, _a in self.session.moves()} | self.session.binned
        many = lambda n, what, end: f"{shell.count(n, 'file')} {what[0] if n == 1 else what[1]}{end}" if n else ""
        was, had = ("was", "were"), ("", "")
        self.status.setText("  ".join(x for x in (
            many(len(done.moved), had, "moved."), many(len(written), had, "written."),
            many(len(done.binned), had, "in the Recycle Bin."),
            many(len(done.there), was, " already in the album and stayed."),
            many(len(done.not_moved), had, "could not be moved and stayed."),
            many(failed, had, "not written: see the red State."),
            many(len(gone), was, " deleted or moved meanwhile: skipped."),
            many(len(done.not_binned) if not done.stopped else 0, had, "could not go to the Recycle Bin and stayed."),
            f"Stopped: {shell.count(len(still), 'file')} still staged." if left or done.stopped else "",
            f"The journal copy beside the photos could not be saved: {self.journal().copy_error}" if getattr(self.journal(), "copy_error", None) else "",
        ) if x))

    def _address_after_write(self, plans):
        """Keeps what was just written in the items. A position just written: the file now has one, so
        its address can be proposed."""
        from . import places
        by_path = {str(i.path): i for i in self.items}
        fresh = []
        for pl in plans:
            it = by_path.get(str(pl.path))
            if not it or not pl.message.startswith("Written"):
                continue
            for f, _old, new in pl.changes:
                if f == P.GPS:
                    it.gps = (float(new[0]), float(new[1]))
                    fresh.append(it)
                elif f == P.PLACE:
                    it.place = dict(new)
                elif f == P.KEYWORDS:
                    it.keywords = list(new)
                elif f == P.ABOUT:
                    it.about = new
                elif f == P.PEOPLE:
                    it.people = list(new)
                elif f == P.REGIONS:
                    it.regions = [dict(x) for x in new]
                elif f == P.SCORE:
                    it.score, it.done = dict(new), list(pl.marks)
                elif f == P.ROLES:
                    it.roles = list(new)
                elif f == P.FAVOURITE:
                    it.rating = config.FAVOURITE_RATING if new else 0
        self.pages[self.PHOTOS - 1].reload()
        self.mark_steps()
        have = {(p.path, p.field) for p in self.proposals}
        new = [p for p in places.propose_address(fresh) if (p.path, p.field) not in have]
        if new:
            self.set_proposals(self.proposals + new)

    # --- Photos
    @property
    def answers(self):
        from .answers import Answers
        if not getattr(self, "_answers", None):
            self._answers = Answers()
        return self._answers

    def forget_files(self, paths, drop=True):
        """Files that are no longer there leave every page. drop=False: they only moved, so what the AI said is kept."""
        if not paths:
            return
        paths = set(paths)
        self.items = [i for i in self.items if str(i.path) not in paths]
        self.set_proposals([p for p in self.proposals if p.path not in paths])
        self.session.forget(paths)
        for pg in self.pages:
            pg.reload()
        if drop:
            self.answers.drop(paths)
            self.search_index().drop(paths)
        self.mark_steps()

    # --- closing
    def closeEvent(self, e):
        if self.closed_by_user(e):          # the program closing itself asks nothing
            if Busy.now:                    # in the middle of a read or a write: Stop first
                e.ignore()
                return
            n = self.staged_count()
            answer = self.ask_close(n) if n else "keep"
            if answer == "apply":
                self.write_accepted()
                answer = "cancel" if self.staged_count() else "keep"
            if answer == "cancel":
                e.ignore()
                return
        self.save_answers()
        QApplication.instance().styleHints().colorSchemeChanged.disconnect(self.follow_windows)
        self.et.close()
        super().closeEvent(e)


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    errors.start()
    errors.hook()
    theme.apply_theme(app)
    from . import tools
    if not tools.data_folder_chosen():
        # First run: where face fingerprints, names and the journal live (moved from %LOCALAPPDATA% if there)
        dlg = DataFolderDialog(None, tools.default_data_folder())
        target = dlg.folder() if dlg.exec() == QDialog.Accepted else tools.app_data()
        try:
            tools.move_data_folder(target)
        except OSError as e:
            QMessageBox.warning(None, "ShotTag", str(e))
            tools.move_data_folder(tools.app_data())      # keep the old place, and stop asking
    from PySide6.QtGui import QIcon
    from . import tools
    app.setWindowIcon(QIcon(str(tools.base_dir() / "assets" / "shottag.ico")))
    w = MainWindow()
    w.show()
    log.info("Data folder: %s", tools.app_data())
    from PySide6.QtCore import QTimer
    watch, pulse = errors.Watch(), QTimer()
    pulse.timeout.connect(watch.beat)
    pulse.start(5000)
    code = app.exec()
    watch.stop()
    log.info("ShotTag closes")
    return code
