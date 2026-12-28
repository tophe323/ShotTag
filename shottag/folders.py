"""The two screens before the photos: Folders (open one, or go on with one) and its setup, two questions with
the number of photos and the cost on screen. Nothing is read or sent before Scan folder is pressed."""
import datetime as dt
import threading
from pathlib import Path
from PySide6.QtCore import QStandardPaths, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)
from . import ai, library, look, scan
from .shell import PathLabel, Recent, count
from .widgets import Segments

NAMES = {"claude": "Claude", "gemini": "Gemini"}
KEY_PAGES = {"claude": "https://platform.claude.com/settings/keys", "gemini": "https://aistudio.google.com/apikey"}
SAMPLE = dt.date(2026, 5, 12), "Lake week"


def label(text="", name="", wrap=True):
    w = QLabel(text)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def album_names(settings):
    """[(example, pattern)]: the ways to name an album folder, yours first."""
    root, plain, out = settings["pictures_root"], library.default_layout(), {}
    kinds = [library.Layout.from_dict(settings["layout"] or {})]
    if root:
        kinds.append(library.detect(root).layout)
    kinds += [plain] + [library.Layout(**{**plain.as_dict(), "path": p}) for p in ("{YYYY}\\{range} {name}", "{range} - {name}", "{range} {name}")]
    for k in kinds:
        text = str(library.render(k, SAMPLE[0], SAMPLE[0], SAMPLE[1])) if k else ""
        if text:
            out.setdefault(text, k.as_dict())
    return list(out.items())


def money(usd):
    return f"about ${usd:,.2f}" if usd >= 0.01 else "under $0.01"


class FoldersPage(QWidget):
    """Open a folder, or go on with one of the last."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(label("Folders", "title"))
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(24, 22, 24, 22)
        row.setSpacing(18)
        self.open_button = QPushButton("Open a folder")
        self.open_button.setObjectName("primary")
        self.open_button.clicked.connect(win.choose_folder)
        row.addWidget(self.open_button)
        row.addWidget(label("or drop one here. Nothing in your files changes until you approve it.", "hint"), 1)
        lay.addWidget(card)
        self.recent = Recent()
        self.recent.chosen.connect(win.reopen)
        self.recent.add_cloud.connect(lambda folder: win.set_up(folder, add_cloud=True))
        lay.addWidget(self.recent)
        self.note = label("Continue reads only new and changed files.", "hint")
        lay.addWidget(self.note)
        lay.addStretch(1)

    def reload(self):
        self.recent.fill(self.win.workspace.folders())
        self.note.setVisible(bool(self.recent.buttons))

    @staticmethod
    def _dropped(ev):
        return next((Path(u.toLocalFile()) for u in ev.mimeData().urls() if u.isLocalFile() and Path(u.toLocalFile()).is_dir()), None)

    def dragEnterEvent(self, ev):
        if self._dropped(ev):
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        folder = self._dropped(ev)
        if folder:
            ev.acceptProposedAction()
            self.win.open_folder(folder)


class SetupPage(QWidget):
    """Set up this folder: into the library or not, with Cloud AI or not."""
    _counted = Signal(int, object)
    _checked = Signal(str, str)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.folder, self.listed, self.photos, self.videos = None, False, [], []
        self._new, self._scored, self._sizes, self._estimate, self._turn, self._error = [], [], {}, None, 0, ""
        self._counted.connect(self._count_done)
        self._checked.connect(self._check_done)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(label("Set up this folder", "title"))
        self.top = QWidget()
        self.top.setObjectName("clear")
        top = QHBoxLayout(self.top)
        top.setContentsMargins(0, 0, 0, 0)
        self.path, self.counts = PathLabel(), label(name="hint", wrap=False)
        change = QPushButton("Change folder…")
        change.clicked.connect(win.choose_folder)
        top.addWidget(self.path, 1)
        top.addWidget(self.counts)
        top.addWidget(change)
        lay.addWidget(self.top)
        lay.addWidget(self._organize_card())
        lay.addWidget(self._cloud_card())
        lay.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        said = QVBoxLayout()
        said.setSpacing(2)
        self.missing = label(name="staged")
        said.addWidget(self.missing)
        said.addWidget(label("Nothing in your files changes now. Faces are found on this PC only.", "hint"))
        self.scan_button = QPushButton("Scan folder")
        self.scan_button.setObjectName("primary")
        self.scan_button.clicked.connect(self.scan)
        bottom.addLayout(said, 1)
        bottom.addWidget(self.scan_button)
        lay.addLayout(bottom)
        self.refresh()

    def _question(self, text):
        """A card with a question, its Yes and No, and room for what follows from a Yes."""
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 16, 20, 16)
        lay.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(label(text, "choiceTitle"), 1)
        answer = Segments(("yes", "no"), None)
        answer.set_texts(["Yes", "No"])
        for k, b in answer.buttons.items():
            b.setAccessibleName(f"{text} {b.text()}")
        answer.changed.connect(lambda _k: self.refresh())
        row.addWidget(answer)
        lay.addLayout(row)
        more = QWidget()
        more.setObjectName("clear")
        inner = QVBoxLayout(more)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(8)
        return card, lay, answer, more, inner

    def _organize_card(self):
        card, lay, self.organize, self._org_more, inner = self._question("1   Organize into my photo library?")
        lay.addWidget(label("Yes groups the photos into album folders. You check and rename them before anything moves. "
                            "No leaves every file in the folder it is in now.", "hint"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        self.library_path, self.library_button = PathLabel(), QPushButton()
        self.library_button.clicked.connect(self.pick_library)
        self.names = QComboBox()
        self.names.setAccessibleName("Album folder names")
        grid.addWidget(label("My library", wrap=False), 0, 0)
        grid.addWidget(self.library_path, 0, 1)
        grid.addWidget(self.library_button, 0, 2)
        self.names_label = label("Album folders look like", wrap=False)
        grid.addWidget(self.names_label, 1, 0)
        grid.addWidget(self.names, 1, 1, 1, 2)
        inner.addLayout(grid)
        lay.addWidget(self._org_more)
        return card

    def _cloud_card(self):
        card, lay, self.cloud, self._cloud_more, inner = self._question("2   Scan with Cloud AI?")
        lay.addWidget(label("It describes and scores each photo, reads the text in it, spots junk and landmarks, and suggests album "
                            "names. Without it, dates, places from the files and faces are still found on this PC.", "hint"))
        self.cost = label(name="stripFolder")
        self.privacy = label("Photos are sent as they are, with faces visible. They go out small, without file names or other data. "
                             "Face data and names never leave this PC. Videos are not sent.")
        self.again = QCheckBox()
        self.again.toggled.connect(lambda _on: self.refresh())
        self._key_row = QWidget()
        self._key_row.setObjectName("clear")
        row = QHBoxLayout(self._key_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.key, self.check_button, self.get_key = QLineEdit(), QPushButton("Check key"), QPushButton("Get a key")
        self.key.setEchoMode(QLineEdit.Password)
        self.key.textChanged.connect(self._key_typed)
        self.check_button.clicked.connect(self.check_key)
        self.get_key.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(KEY_PAGES[self.provider()])))
        row.addWidget(self.key, 1)
        row.addWidget(self.check_button)
        row.addWidget(self.get_key)
        self.key_state = label(name="hint")
        for w in (self.cost, self.privacy, self.again, self._key_row, self.key_state):
            inner.addWidget(w)
        lay.addWidget(self._cloud_more)
        return card

    # --- which folder
    def open(self, folder, add_cloud=False):
        """Another folder, or the same one to change its answers. Neither answer is given for you."""
        self.folder = Path(folder)
        known = self.win.workspace.folder(self.folder) or {}
        self.organize.select(known.get("organize"))
        self.cloud.select("yes" if add_cloud else known.get("cloud"))
        self.key.clear()
        self.key_state.clear()
        self.again.setChecked(False)
        self.path.set_path(self.folder)
        self._fill_names()
        self.listed, self.photos, self.videos, self._new, self._scored, self._sizes = False, [], [], [], [], {}
        self._turn += 1
        threading.Thread(target=self._count, args=(self._turn, self.folder), daemon=True).start()   # a network drive takes a while
        self.refresh()

    def _count(self, turn, folder):
        from .answers import Answers
        from .workspace import Workspace
        out = dict(photos=[], videos=[], new=[], scored=[], sizes={}, error="")
        try:
            files = scan.list_media(folder)
            out["photos"] = [p for p in files if scan.kind_of(p) == "photo"]
            out["videos"] = [p for p in files if scan.kind_of(p) != "photo"]
            ws, store = Workspace(), Answers()
            try:
                items = ws.items(folder, files) if files else {}
                out["new"], out["scored"] = look.todo(out["photos"], store, items)
                out["sizes"] = {p: (i.width, i.height) for p, i in items.items() if i.width and i.height}
            finally:
                ws.close()
                store.close()
        except Exception as e:
            out["error"] = f"This folder could not be listed: {type(e).__name__}: {e}"
        try:
            self._counted.emit(turn, out)
        except RuntimeError:                    # the window closed meanwhile
            pass

    def _count_done(self, turn, out):
        if turn != self._turn:                  # another folder was chosen since
            return
        self.photos, self.videos, self._new, self._scored = out["photos"], out["videos"], out["new"], out["scored"]
        self._sizes, self._error, self.listed = out["sizes"], out["error"], True
        self.refresh()

    # --- the library
    def use_library(self, folder):
        self.win.settings["pictures_root"] = str(folder)
        self.win.save_settings()
        self._fill_names()
        self.refresh()

    def pick_library(self):
        start = self.win.settings["pictures_root"] or QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
        d = QFileDialog.getExistingDirectory(self, "Choose your photo library", start)
        if d:
            self.use_library(Path(d))

    def _fill_names(self):
        """The ways to name an album folder, shown as examples."""
        self.names.clear()
        for text, layout in album_names(self.win.settings):
            self.names.addItem(text, layout)

    # --- Cloud AI
    def provider(self):
        chosen = self.win.settings["score_ai"]
        return chosen if chosen in NAMES else "claude"

    def _saved_key(self):
        from . import keys
        return keys.get(self.provider())

    def _key_typed(self, _text):
        self.key_state.clear()
        self.refresh()

    def check_key(self):
        provider, key = self.provider(), self.key.text().strip()
        self.key_state.setText("Checking…")
        self.check_button.setEnabled(False)

        def ask():
            said = look.check_key(provider, key)
            try:
                self._checked.emit(key, said)
            except RuntimeError:                # the window closed meanwhile
                pass
        threading.Thread(target=ask, daemon=True).start()

    def _check_done(self, key, said):
        self.check_button.setEnabled(True)
        if key != self.key.text().strip():      # another key was typed since
            self.key_state.clear()
            return
        if not said:
            self._keep_key(key)
        self.key_state.setText(said or "This key works. It is kept in Windows Credential Manager.")

    def _keep_key(self, key):
        from . import keys
        keys.set(self.provider(), key)

    def _make_estimate(self, paths):
        provider = self.provider()
        names = look.names_for(len(self.photos)) if self.organize.value() == "yes" else 0
        return look.estimate(paths, provider, self.win.scan_model(provider), names, self._sizes)

    # --- what the screen says
    def refresh(self):
        """Everything on the screen, from the two answers."""
        organize, cloud = self.organize.value(), self.cloud.value()
        root, name = self.win.settings["pictures_root"], NAMES[self.provider()]
        self.top.setVisible(self.folder is None or self.folder != self.win.root)       # else the strip above says it
        self.counts.setText("" if not self.folder else "Counting…" if not self.listed else count(len(self.photos), "photo") +
                            (f", {count(len(self.videos), 'video')}" if self.videos else ""))
        self._org_more.setVisible(organize == "yes")
        self.library_path.set_path(root or "Not chosen yet")
        self.library_button.setText("Change…" if root else "Choose my library…")
        for w in (self.names, self.names_label):
            w.setVisible(bool(root))
        self._cloud_more.setVisible(cloud == "yes" and self.listed)
        self.again.setVisible(bool(self._scored))
        if self._scored:
            extra = self._make_estimate(self._scored).usd - self._make_estimate([]).usd
            self.again.setText(f"Also describe {count(len(self._scored), 'photo')} scored by an earlier version: {money(extra)} more")
        send = self._new + (self._scored if self.again.isChecked() else [])
        self._estimate = self._make_estimate(send) if send else None
        if self._estimate:
            e = self._estimate
            self.cost.setText(f"{count(len(send), 'photo')} will be sent to {name}. Estimated cost: {money(e.usd)}, "
                              f"{money(e.usd_max).removeprefix('about ')} at the very most.")
        else:
            self.cost.setText("Nothing to send: the photos here were already looked at." if self.photos else "There is no photo to send.")
        self.privacy.setVisible(bool(send))
        need_key = bool(send) and not self._saved_key() if cloud == "yes" else False
        self._key_row.setVisible(need_key or bool(self.key.text() and send))
        self.key_state.setVisible(bool(send))
        self.key.setPlaceholderText(f"Paste your {name} key")
        self.missing.setText(self._what_is_missing(organize, cloud, root, need_key, name))
        self.scan_button.setEnabled(not self.missing.text())
        self.missing.setVisible(bool(self.missing.text()))

    def _what_is_missing(self, organize, cloud, root, need_key, name):
        if not self.folder:
            return "Choose a folder first."
        if not self.listed:
            return "Counting the photos…"
        if not self.photos and not self.videos:
            return self._error or "No photo or video in this folder."
        blank = [f"question {n}" for n, a in ((1, organize), (2, cloud)) if a is None]
        if blank:
            return f"Answer {' and '.join(blank)} to go on."
        if organize == "yes" and not root:
            return "Choose your photo library folder to go on."
        if need_key and not self.key.text().strip():
            return f"Paste your {name} key to go on, or answer No to question 2."
        return ""

    def scan(self):
        """The yes to everything on the screen: the photos counted, at the cost shown."""
        if self.missing.text():
            return
        organize, cloud = self.organize.value(), self.cloud.value()
        if organize == "yes":
            self.win.settings["layout"] = self.names.currentData()
            self.win.save_settings()
        approval = key = None
        if cloud == "yes" and self._estimate:
            key = self.key.text().strip() or self._saved_key()
            if self.key.text().strip():
                self._keep_key(key)
            approval = ai.approve(self._estimate)
        self.win.start_scan(self.folder, organize == "yes", approval, key or "", self.again.isChecked(), answers=(organize, cloud))
