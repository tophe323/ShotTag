"""The frame around every page: the menu (always the same rows), the open folder with what was done to it,
the tabs of a page, what waits to be applied, and the question asked before closing."""
import threading
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QSizePolicy, QStackedWidget,
                               QVBoxLayout, QWidget)
from . import config, theme
from .widgets import NavGroup, NavItem, Segments


def count(n, one, many=None):
    """"1 photo", "1,204 photos"."""
    return f"{n:,} {one if n == 1 else many or one + 's'}"


class Rail(QFrame):
    """The ORB menu. Its rows never appear, disappear or scroll; the ones that need a folder wait for one."""
    chosen = Signal(str)
    ROWS = (("folders", "folder", "Folders"), ("photos", "photo", "Photos"), ("details", "date", "Dates & places"),
            ("people", "people", "People"), ("search", "search", "Search"), ("journal", "journal", "Journal"),
            ("coffee", "coffee", "Buy me a coffee"), ("settings", "settings", "Settings"))
    NEED_FOLDER = ("photos", "details")

    def __init__(self):
        super().__init__()
        self.setObjectName("rail")
        self.setFixedWidth(260)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 14, 12, 12)
        lay.setSpacing(1)
        self.brand = QPushButton(f"ORB > {config.APP}")
        self.brand.setObjectName("brand")
        self.brand.setCursor(Qt.PointingHandCursor)
        self.brand.setFocusPolicy(Qt.TabFocus)
        self.brand.clicked.connect(lambda: self.chosen.emit("folders"))
        lay.addWidget(self.brand)
        lay.addSpacing(6)
        self.row = {}
        for key, icon, text in self.ROWS:
            n = NavItem(icon)
            n.setText(text)
            n.clicked.connect(lambda _c=False, k=key: self.chosen.emit(k))
            self.row[key] = n
        self.rows = list(self.row.values())
        lay.addWidget(self.row["folders"])
        for title, keys in (("This folder", ("photos", "details", "people")), ("All folders", ("search", "journal"))):
            g = NavGroup([self.row[k] for k in keys])
            g.set_title(title)
            lay.addWidget(g)
        lay.addStretch(1)
        lay.addWidget(self.row["coffee"])
        lay.addWidget(self.row["settings"])

    def show_state(self, lit, notes, has_folder):
        for key, n in self.row.items():
            n.show_state(key == lit, notes.get(key, ""))
        for key in self.NEED_FOLDER:
            self.row[key].setEnabled(has_folder)
            self.row[key].setToolTip("" if has_folder else "Open a folder first.")


class ReadDialog(QDialog):
    """What was read of the open folder, and the files that could not be."""
    again, rest = Signal(), Signal()

    def __init__(self, parent, photos, videos, unread, stopped):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(theme.stylesheet())
        self.setWindowTitle("What was read")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        self.head = QLabel(f"{count(photos, 'photo')} and {count(videos, 'video')} read")
        self.head.setObjectName("title")
        self.text = QLabel("Reading was stopped before the end." if stopped else "Every file of this folder was read." if not unread else
                           f"{count(len(unread), 'file')} could not be read. Nothing is suggested for {'it' if len(unread) == 1 else 'them'}, "
                           f"and {'it stays as it is' if len(unread) == 1 else 'they stay as they are'}. Reading again is often enough. "
                           "The error log, in Settings, Advanced, has the details.")
        self.text.setWordWrap(True)
        self.text.setMinimumWidth(520)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.ensurePolished()                  # its own font, to measure with
        for path in unread:                         # the end of a long path is what names the file
            self.list.addItem(self.list.fontMetrics().elidedText(path, Qt.ElideLeft, 415))
            self.list.item(self.list.count() - 1).setToolTip(path)
        self.list.setFixedHeight(min(max(self.list.sizeHintForRow(0), 28) * len(unread) + 26, 220))
        self.list.setVisible(bool(unread))
        note = QLabel("Opening a folder reads only new and changed files. Your answers are kept, whichever you choose.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        for w in (self.head, self.text, self.list, note):
            lay.addWidget(w)
        self.rest_button, self.again_button, self.close_button = QPushButton("Read the rest"), QPushButton("Read every file again"), QPushButton("Close")
        self.rest_button.setObjectName("primary")
        self.rest_button.setVisible(stopped)
        row = QHBoxLayout()
        row.addStretch(1)
        for b, signal in ((self.rest_button, self.rest), (self.again_button, self.again), (self.close_button, None)):
            b.setAutoDefault(False)
            b.clicked.connect(self.close)
            if signal is not None:
                b.clicked.connect(signal)
            row.addWidget(b)
        lay.addLayout(row)


class PathLabel(QLabel):
    """A folder's path, shortened in the middle when there is no room. The whole path shows on hover."""

    def __init__(self):
        super().__init__()
        self.setObjectName("stripFolder")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(120)
        self._path = ""

    def set_path(self, path):
        self._path = str(path)
        self.setToolTip(self._path)
        self.setAccessibleName(self._path)
        self._fit()

    def shown(self):
        return self.text()

    def _fit(self):
        self.setText(self.fontMetrics().elidedText(self._path, Qt.ElideMiddle, max(self.width() - 2, 60)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()


class Strip(QFrame):
    """Which folder is open, and what was done to it: read, faces, Cloud AI, staged."""
    change = Signal()
    setup = Signal()
    chosen = Signal(str)
    KEYS = ("read", "faces", "ai", "staged")

    def __init__(self):
        super().__init__()
        self.setObjectName("strip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.folder = PathLabel()
        self.change_button = QPushButton("Change…")
        self.change_button.setToolTip("Open another folder. What you accepted here is kept.")
        self.change_button.clicked.connect(self.change)
        lay.addWidget(self.folder, 1)
        self.setup_button = QPushButton("Setup…")
        self.setup_button.setToolTip("Change your answers for this folder, or scan it with Cloud AI.")
        self.setup_button.clicked.connect(self.setup)
        lay.addWidget(self.change_button)
        lay.addWidget(self.setup_button)
        lay.addSpacing(12)
        self.items = {}
        for k in self.KEYS:
            b = QPushButton()
            b.setObjectName("stripItem")
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda _c=False, k=k: self.chosen.emit(k))
            self.items[k] = b
            lay.addWidget(b)

    def show_state(self, folder, texts):
        self.folder.set_path(folder)
        for k, b in self.items.items():
            b.setVisible(k in texts)
            b.setText(texts.get(k, ""))

    def texts(self):
        return [b.text() for b in self.items.values() if b.isVisibleTo(self)]


class Pages(QStackedWidget):
    """The pages. Only the one on show decides how small the window may get."""

    def minimumSizeHint(self):
        page = self.currentWidget()
        return page.minimumSizeHint() if page else super().minimumSizeHint()

    def addWidget(self, page):
        i = super().addWidget(page)
        self._only_shown(self.currentIndex())
        return i

    def setCurrentIndex(self, i):
        self._only_shown(i)
        super().setCurrentIndex(i)

    def _only_shown(self, i):
        for n in range(self.count()):
            how = QSizePolicy.Preferred if n == i else QSizePolicy.Ignored
            self.widget(n).setSizePolicy(how, how)


class PageTabs(QWidget):
    """The parts of a page, side by side: what used to come and go in the menu."""
    chosen = Signal(str, object)

    def __init__(self, groups):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.rows, self.open = {}, None
        for name, keys in groups.items():
            s = Segments(keys, keys[0])
            s.changed.connect(lambda k, name=name: self.chosen.emit(name, k))
            s.hide()
            self.rows[name] = s
            lay.addWidget(s)
        lay.addStretch(1)

    def show_state(self, name, value=None, texts=()):
        self.open = name
        for k, s in self.rows.items():
            s.setVisible(k == name)
        self.setVisible(name is not None)
        if name:
            self.rows[name].buttons[value].setChecked(True)
            self.rows[name].set_texts(texts)

    def choose(self, key):
        self.rows[self.open].choose(key)

    def texts(self):
        return self.rows[self.open].texts() if self.open else []


def exist(paths, wait=1.0):
    """{path: it is there}. A drive that does not answer within a second counts as not there: a sleeping
    network drive must not hold the window."""
    out = dict.fromkeys(paths, False)

    def look(p):
        try:
            out[p] = Path(p).is_dir()
        except OSError:
            pass
    jobs = [threading.Thread(target=look, args=(p,), daemon=True) for p in paths]
    for j in jobs:
        j.start()
    for j in jobs:
        j.join(wait)
    return dict(out)


class Recent(QFrame):
    """The folders opened last: what was read, what waits, and one button to go on."""
    chosen = Signal(object)
    add_cloud = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(20, 14, 16, 14)
        self.grid.setHorizontalSpacing(16)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnStretch(0, 1)
        self.buttons, self.add_buttons, self._lines, self._parts = [], [], [], []
        self.hide()

    def fill(self, folders):
        for w in self._parts:
            w.hide()
            w.deleteLater()
        self.buttons, self.add_buttons, self._lines, self._parts = [], [], [], []
        there = exist([f["root"] for f in folders])
        if folders:
            head = QLabel("Recent folders")
            head.setObjectName("section")
            self.grid.addWidget(head, 0, 0, 1, 3)
            self._parts.append(head)
        r = 0
        for f in folders:
            r += 1
            media = count(f["photos"], "photo") + (f", {count(f['videos'], 'video')}" if f["videos"] else "")
            stopped = {"faces": f"faces stopped at {f['faces']:,}", "cloud": f"Cloud AI stopped at {f['looked']:,}"}.get(f["stopped"])
            state = " · ".join(("Scanned" if f["whole"] else "Partly read", media, *([stopped] if stopped else []),
                                f"{f['staged']:,} staged" if f["staged"] else "nothing staged"))
            if not there[f["root"]]:
                state = "Not found: is its drive connected?"
            name, say, go = PathLabel(), QLabel(state), QPushButton("Continue" if f["staged"] else "Open")
            name.set_path(f["root"])
            say.setObjectName("hint")
            go.setAccessibleName(f"{go.text()} {f['root']}")
            go.setEnabled(there[f["root"]])
            go.clicked.connect(lambda _c=False, p=f["root"]: self.chosen.emit(p))
            for c, w in enumerate((name, say, go)):
                self.grid.addWidget(w, r, c)
                self._parts.append(w)
            self.buttons.append(go)
            self._lines.append((str(f["root"]), state))
            if there[f["root"]] and f["looked"] < f["photos"]:
                r += 1
                self._offer_cloud(r, f)
        self.setVisible(bool(folders))

    def _offer_cloud(self, r, f):
        n = f["looked"]
        say = QLabel(f"Cloud AI looked at {n:,} of {count(f['photos'], 'photo')}." if n else "Cloud AI has not been run on this folder.")
        say.setObjectName("hint")
        b = QPushButton("Continue Cloud AI…" if n else "Add Cloud AI…")
        b.setAccessibleName(f"{b.text()} {f['root']}")
        b.setToolTip("Shows how many photos would be sent and the cost first.")
        b.clicked.connect(lambda _c=False, p=f["root"]: self.add_cloud.emit(p))
        self.grid.addWidget(say, r, 0, 1, 2)
        self.grid.addWidget(b, r, 2)
        self._parts += [say, b]
        self.add_buttons.append(b)

    def lines(self):
        return self._lines


class CloseQuestion(QDialog):
    """Before the window closes on work not applied yet. Escape stays in the app."""

    def __init__(self, parent, staged):
        super().__init__(parent)
        self.setObjectName("page")
        self.setStyleSheet(theme.stylesheet())
        self.setWindowTitle(config.APP)
        self.answer = "cancel"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        self.head = QLabel(f"{count(staged, 'change')} {'is' if staged == 1 else 'are'} not applied yet")
        self.head.setObjectName("title")
        self.text = QLabel("They are saved, and your files have not changed. They will be here when you open the folder again.")
        self.text.setWordWrap(True)
        self.text.setMinimumWidth(460)
        lay.addWidget(self.head)
        lay.addWidget(self.text)
        row = QHBoxLayout()
        row.addStretch(1)
        self.buttons = []
        for key, label in (("keep", "Close and keep them"), ("apply", "Apply changes…"), ("cancel", "Cancel")):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c=False, k=key: self._say(k))
            row.addWidget(b)
            self.buttons.append(b)
        self.buttons[0].setObjectName("primary")
        lay.addLayout(row)

    def _say(self, key):
        self.answer = key
        self.accept() if key != "cancel" else self.reject()
