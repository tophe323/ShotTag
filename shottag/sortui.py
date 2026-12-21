"""The "Sort my pictures" pages: source folder, albums (with the pictures to confirm), the
screenshots, memes and quality suggestions, and the last page that moves everything after a dry
run. Same look as the rest of the window (theme.py)."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressDialog, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)
from . import library, proposals as P, sortflow, sorting, theme
from .i18n import N_, ntr, tr

SORT_STEPS = (N_("Source folder"), N_("Albums"), N_("Screenshots"), N_("Memes"), N_("Received"), N_("Quality"),
              N_("No value"), N_("Move"))
SUGGESTION_TABS = ("screenshots", "memes", "received", "quality", "novalue")
REASONS = {
    "same_day_start": N_("Taken the same day the trip starts, before you got there."),
    "same_day_end": N_("Taken the same day the trip ends, after you left."),
    "on_the_way": N_("Taken on the way, far from where the trip happened."),
    "set_apart": N_("Taken hours apart from the rest of the trip."),
    "same_people": N_("Taken the same day, with people of this album: {people}."),
}
WITH_PEOPLE = N_("People of this album are on it too: {people}.")
# The key that marks a role in the album's grid of pictures
ROLE_KEYS = {"Cover": "C", "Favourite": "F", "Wallpaper": "W", "Print": "P", "Share": "S", "Private": "H"}
THUMB = QSize(128, 96)


def thumbnail(path, cache):
    if path not in cache:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        s = reader.size()
        if s.isValid():
            s.scale(THUMB, Qt.KeepAspectRatio)
            reader.setScaledSize(s)
        img = reader.read()
        cache[path] = QIcon(QPixmap.fromImage(img)) if not img.isNull() else QIcon()
    return cache[path]


def reason_text(e):
    if e.reason == "same_people":
        return tr(REASONS["same_people"]).format(people=", ".join(e.people))
    text = tr(REASONS.get(e.reason, e.reason))
    if getattr(e, "people", None):
        text += " " + tr(WITH_PEOPLE).format(people=", ".join(e.people))
    return text


def page_head(lay):
    title = QLabel()
    title.setObjectName("title")
    hint = QLabel()
    hint.setObjectName("hint")
    hint.setWordWrap(True)
    lay.addWidget(title)
    lay.addWidget(hint)
    return title, hint


def plain_page():
    p = QWidget()
    lay = QVBoxLayout(p)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    return p, lay


def preview_of(label, path, size=QSize(480, 300)):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    s = reader.size()
    if s.isValid():
        s.scale(size, Qt.KeepAspectRatio)
        reader.setScaledSize(s)
    img = reader.read()
    if img.isNull():
        label.setPixmap(QPixmap())
        label.setText(Path(path).name)
    else:
        label.setPixmap(QPixmap.fromImage(img))


class SourcePage(QWidget):
    """Step 1: the camera folder to sort, and what was found in it."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title, self.hint = page_head(lay)
        row = QHBoxLayout()
        self.choose = QPushButton()
        self.choose.setObjectName("primary")
        self.choose.clicked.connect(self.pick)
        self.folder = QLabel()
        self.folder.setObjectName("hint")
        row.addWidget(self.choose)
        row.addWidget(self.folder, 1)
        lay.addLayout(row)
        self.missing = QLabel()
        self.missing.setWordWrap(True)
        self.missing.setStyleSheet("color:#b42318;")
        lay.addWidget(self.missing)
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("sort_summary")
        theme.table_look(self.table)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)

    def retranslate(self):
        self.title.setText(tr("Sort my pictures"))
        self.hint.setText(tr("Choose the folder your phone or camera fills, for example Camera Uploads. ShotTag groups "
                             "its pictures into events and proposes an album folder for each, following your folder "
                             "pattern. Nothing is moved before the last step."))
        self.choose.setText(tr("Choose the folder to sort…"))
        flow = self.win.sort_flow
        self.folder.setText(str(flow.source) if flow else tr("No folder chosen"))
        root = self.win.settings.get("pictures_root")
        self.missing.setVisible(not root)
        self.missing.setText(tr("Set your pictures root in Settings first: albums are created there."))
        self.table.setHorizontalHeaderLabels([tr("Album"), tr("Pictures"), tr("To confirm"), tr("Where")])
        self.reload()

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choose the folder to sort"),
                                             self.win.settings.get("sort_source", ""))
        if d:
            self.win.settings["sort_source"] = d
            self.win.start_sorting(d)

    def reload(self):
        flow = self.win.sort_flow
        events = flow.plan.events if flow and flow.plan else []
        self.table.setRowCount(len(events))
        for r, ev in enumerate(events):
            where = tr("Existing album") if ev.existing else tr("New album")
            for c, v in enumerate([str(flow.folder_of(ev).relative_to(flow.root)), str(len(ev.items)), str(len(ev.edge)),
                                   where]):
                it = QTableWidgetItem(v)
                if c:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter) if c < 3 else None
                self.table.setItem(r, c, it)


class AlbumsPage(QWidget):
    """Step 2: one album at a time: its name, whether to make it, and the pictures to confirm."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title, self.hint = page_head(lay)
        self.albums = QListWidget()
        self.albums.setObjectName("albums")
        self.albums.setMinimumWidth(240)
        self.albums.setWordWrap(True)
        self.albums.currentRowChanged.connect(self.show_album)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        row = QHBoxLayout()
        self.make = QCheckBox()
        self.make.setObjectName("make_album")
        self.make.toggled.connect(self.toggle_make)
        self.name = QLineEdit()
        self.name.setObjectName("album_name")
        self.name.textEdited.connect(self.rename)
        row.addWidget(self.make)
        row.addWidget(self.name, 1)
        rl.addLayout(row)
        self.where = QLabel()
        self.where.setObjectName("hint")
        self.where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rl.addWidget(self.where)
        self.edge_title = QLabel()
        self.edge_title.setStyleSheet("font-weight:600;")
        rl.addWidget(self.edge_title)
        self.edge = QTableWidget(0, 3)
        self.edge.setObjectName("edge_items")
        theme.table_look(self.edge)
        self.edge.setItemDelegateForColumn(2, theme.PillDelegate(self.edge))
        self.edge.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.edge.currentCellChanged.connect(lambda r, *_: self.show_picture(self._edge_path(r)))
        confirm = QWidget()
        cl = QVBoxLayout(confirm)
        cl.setContentsMargins(0, 6, 0, 0)
        cl.addWidget(self.edge, 1)
        buttons = QHBoxLayout()
        self.include = QPushButton()
        self.include.setObjectName("primary")
        self.include.clicked.connect(lambda: self.decide(True))
        self.leave = QPushButton()
        self.leave.clicked.connect(lambda: self.decide(False))
        buttons.addWidget(self.include)
        buttons.addWidget(self.leave)
        buttons.addStretch(1)
        cl.addLayout(buttons)
        # Every picture of the album: select some, then mark them Cover, Favourite, Wallpaper...
        pics = QWidget()
        gl = QVBoxLayout(pics)
        gl.setContentsMargins(0, 6, 0, 0)
        self.grid = QListWidget()
        self.grid.setObjectName("album_grid")
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setIconSize(THUMB)
        self.grid.setGridSize(QSize(THUMB.width() + 24, THUMB.height() + 48))
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setWordWrap(True)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.currentItemChanged.connect(lambda it, _old: it and self.show_picture(it.data(Qt.UserRole)))
        gl.addWidget(self.grid, 1)
        roles_row = QHBoxLayout()
        self.role_buttons = {}
        for role, key in ROLE_KEYS.items():
            b = QPushButton()
            b.setObjectName("role_" + role.lower())
            b.clicked.connect(lambda _c=False, r=role: self.mark(r))
            roles_row.addWidget(b)
            self.role_buttons[role] = b
            sc = QShortcut(QKeySequence(key), self.grid)
            sc.setContext(Qt.WidgetShortcut)
            sc.activated.connect(lambda r=role: self.mark(r))
        roles_row.addStretch(1)
        gl.addLayout(roles_row)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("album_tabs")
        self.tabs.addTab(confirm, "")
        self.tabs.addTab(pics, "")
        rl.addWidget(self.tabs, 3)
        self._thumbs = {}
        self.picture = QLabel()
        self.picture.setObjectName("preview")
        self.picture.setAlignment(Qt.AlignCenter)
        self.picture.setMinimumHeight(200)
        rl.addWidget(self.picture, 2)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(self.albums)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)
        for keys, fn in (("I", lambda: self.decide(True)), ("L", lambda: self.decide(False))):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)

    def retranslate(self):
        self.title.setText(tr("Albums"))
        self.hint.setText(tr("Rename each album as you like. Pictures that probably belong to it but do not fit "
                             "cleanly are listed below with the reason: I includes one, L leaves it where it is."))
        self.make.setText(tr("Make this album"))
        self.edge.setHorizontalHeaderLabels([tr("File"), tr("Why"), tr("Decision")])
        self.include.setText(tr("Include (I)"))
        self.leave.setText(tr("Leave out (L)"))
        for role, b in self.role_buttons.items():
            b.setText(f"{tr(P.ROLE_NAMES[role])} ({ROLE_KEYS[role]})")
        self.grid.setToolTip(tr("Select pictures (Ctrl or Shift for several), then mark them: Cover (one per "
                                "album), Favourite, Wallpaper, Print, Share or Private. The same key again takes "
                                "the mark away. Marks are written into the files when the album is made."))
        self.reload()

    def events(self):
        flow = self.win.sort_flow
        return flow.plan.events if flow and flow.plan else []

    def reload(self):
        keep = self.albums.currentRow()
        self.albums.blockSignals(True)
        self.albums.clear()
        for ev in self.events():
            text = f"{ev.name or tr('Album')}\n{ev.start:%Y-%m-%d}  ·  " + \
                   ntr("{n} picture", "{n} pictures", len(ev.items)).format(n=len(ev.items))
            open_ = sum(e.include is None for e in ev.edge)
            if open_:
                text += "  ·  " + ntr("{n} to confirm", "{n} to confirm", open_).format(n=open_)
            it = QListWidgetItem(text)
            if not getattr(ev, "accepted", True):
                it.setForeground(Qt.gray)
            self.albums.addItem(it)
        self.albums.blockSignals(False)
        if self.albums.count():
            self.albums.setCurrentRow(min(max(keep, 0), self.albums.count() - 1))
        self.show_album()

    def current(self):
        evs = self.events()
        r = self.albums.currentRow()
        return evs[r] if 0 <= r < len(evs) else None

    def show_album(self, *_):
        ev = self.current()
        flow = self.win.sort_flow
        for w in (self.make, self.name, self.include, self.leave):
            w.setEnabled(ev is not None)
        if not ev:
            self.name.setText("")
            self.where.setText(tr("No album proposed yet: choose the folder to sort first."))
            self.edge.setRowCount(0)
            self.edge_title.setText("")
            self.grid.clear()
            self.tabs.setTabText(0, tr("To confirm"))
            self.tabs.setTabText(1, tr("Pictures"))
            return
        self.make.blockSignals(True)
        self.make.setChecked(getattr(ev, "accepted", True))
        self.make.blockSignals(False)
        if self.name.text() != ev.name:
            self.name.setText(ev.name)
        self.name.setEnabled(not ev.existing)
        self.update_where()
        self.edge_title.setText(ntr("{n} picture to confirm", "{n} pictures to confirm", len(ev.edge)).format(n=len(ev.edge)))
        self.fill_grid(ev)
        self.edge.setRowCount(len(ev.edge))
        for r, e in enumerate(ev.edge):
            decision = {None: tr("To review"), True: tr("Included"), False: tr("Left out")}[e.include]
            code = {None: "pending", True: "accepted", False: "rejected"}[e.include]
            for c, v in enumerate([e.item.path.name, reason_text(e), decision]):
                it = QTableWidgetItem(v)
                if c == 2:
                    it.setData(theme.PILL_ROLE, code)
                self.edge.setItem(r, c, it)
        self.edge.resizeColumnToContents(0)
        if ev.edge:
            self.edge.selectRow(0)
            self.show_picture(ev.edge[0].item.path)
        elif ev.items:
            self.show_picture(ev.items[len(ev.items) // 2].path)

    def fill_grid(self, ev):
        files = self.win.sort_flow.files_of(ev)
        self.tabs.setTabText(0, tr("To confirm ({n})").format(n=len(ev.edge)))
        self.tabs.setTabText(1, tr("Pictures ({n})").format(n=len(files)))
        self.grid.blockSignals(True)
        self.grid.clear()
        for k, p in enumerate(files):
            it = QListWidgetItem(thumbnail(p, self._thumbs), "")
            it.setData(Qt.UserRole, p)
            self.grid.addItem(it)
            self.label_cell(ev, it)
            if k % 25 == 24:
                QApplication.processEvents()
        self.grid.blockSignals(False)

    def label_cell(self, ev, it):
        p = it.data(Qt.UserRole)
        roles = sortflow.roles_in(ev, p)
        it.setText("\n".join([Path(p).name] + ([" · ".join(tr(P.ROLE_NAMES[r]) for r in roles)] if roles else [])))
        if "Cover" in roles and getattr(ev, "proposed_cover", None) == p:
            it.setToolTip(tr("Proposed as the cover by the image model on this computer. C on another picture changes it."))
        else:
            it.setToolTip("")

    def mark(self, role):
        ev = self.current()
        items = self.grid.selectedItems()
        if not ev or not items:
            return
        cur = self.grid.currentItem()
        if cur in items:              # the picture you are on counts first (the cover)
            items.remove(cur)
            items.insert(0, cur)
        sortflow.toggle_role(ev, [i.data(Qt.UserRole) for i in items], role)
        for k in range(self.grid.count()):
            self.label_cell(ev, self.grid.item(k))

    def update_where(self):
        ev, flow = self.current(), self.win.sort_flow
        if not ev:
            return
        folder = flow.folder_of(ev)
        self.where.setText((tr("Goes into the existing album {folder}") if ev.existing else
                            tr("New album folder: {folder}")).format(folder=folder))

    def _edge_path(self, r):
        ev = self.current()
        return ev.edge[r].item.path if ev and 0 <= r < len(ev.edge) else None

    def show_picture(self, path):
        if path:
            preview_of(self.picture, path)

    def rename(self, text):
        ev = self.current()
        if ev and not ev.existing:
            ev.name = library.clean_name(text) if text.strip() else ""
            self.update_where()
            it = self.albums.currentItem()
            if it:
                it.setText(f"{ev.name or tr('Album')}\n" + it.text().split("\n", 1)[1])

    def toggle_make(self, on):
        ev = self.current()
        if ev:
            ev.accepted = bool(on)
            self.reload()
            self.win.mark_steps()

    def decide(self, include):
        ev = self.current()
        r = self.edge.currentRow()
        if not ev or not (0 <= r < len(ev.edge)):
            return
        ev.edge[r].include = include
        self.show_album()
        nxt = min(r + 1, len(ev.edge) - 1)
        self.edge.selectRow(nxt)
        self.show_picture(self._edge_path(nxt))
        it = self.albums.currentItem()
        if it:
            self.reload()
        self.win.mark_steps()

    def done(self):
        return bool(self.events()) and all(e.include is not None for ev in self.events() if getattr(ev, "accepted", True)
                                           for e in ev.edge)


class SuggestionsPage(QWidget):
    """Screenshots, memes or pictures of poor quality: suggestions only. You keep or delete each."""

    TEXT = {
        "screenshots": (N_("Screenshots"), N_("Screenshots found in the folder. Kept ones go to your screenshots folder; "
                                              "deleted ones go to the Recycle Bin.")),
        "memes": (N_("Memes"), N_("Memes: text over a picture, or pictures made to be shared. Kept ones go to your memes "
                               "folder; deleted ones go to the Recycle Bin.")),
        "received": (N_("Received"), N_("Pictures received or saved from apps that are not memes. Kept ones stay where "
                                      "they are; deleted ones go to the Recycle Bin.")),
        "novalue": (N_("No value"), N_("Pictures that do not seem worth keeping: receipts, documents, labels, parking "
                                     "spaces, and shots taken by accident. Suggestions only: nothing is deleted unless you "
                                     "say so.")),
        "quality": (N_("Quality"), N_("Blurred or badly exposed pictures, and near-duplicates of a better shot. Suggestions "
                                    "only: nothing is deleted unless you say so.")),
    }

    def __init__(self, win, kind):
        super().__init__()
        self.win, self.kind = win, kind
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title, self.hint = page_head(lay)
        self.table = QTableWidget(0, 3)
        self.table.setObjectName(f"suggest_{kind}")
        theme.table_look(self.table)
        self.table.setItemDelegateForColumn(2, theme.PillDelegate(self.table))
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.currentCellChanged.connect(lambda r, *_: self.show_picture(r))
        lay.addWidget(self.table, 2)
        row = QHBoxLayout()
        self.keep = QPushButton()
        self.keep.setObjectName("primary")
        self.keep.clicked.connect(lambda: self.decide("keep"))
        self.delete = QPushButton()
        self.delete.setObjectName("danger")
        self.delete.clicked.connect(lambda: self.decide("delete"))
        self.empty = QLabel()
        self.empty.setObjectName("hint")
        row.addWidget(self.keep)
        row.addWidget(self.delete)
        row.addWidget(self.empty, 1)
        lay.addLayout(row)
        self.picture = QLabel()
        self.picture.setObjectName("preview")
        self.picture.setAlignment(Qt.AlignCenter)
        self.picture.setMinimumHeight(200)
        lay.addWidget(self.picture, 3)
        for keys, fn in (("K", lambda: self.decide("keep")), ("D", lambda: self.decide("delete"))):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)

    def rows(self):
        flow = self.win.sort_flow
        return flow.suggestions.get(self.kind, []) if flow else []

    def retranslate(self):
        title, hint = self.TEXT[self.kind]
        self.title.setText(tr(title))
        self.hint.setText(tr(hint))
        self.table.setHorizontalHeaderLabels([tr("File"), tr("Why"), tr("Decision")])
        self.keep.setText(tr("Keep (K)"))
        self.delete.setText(tr("Delete (D)"))
        self.reload()

    def reload(self):
        rows = self.rows()
        self.empty.setText("" if rows else tr("Nothing to suggest here."))
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            decision = {None: tr("To review"), "keep": tr("Keep"), "delete": tr("Delete")}[s.decision]
            code = {None: "pending", "keep": "accepted", "delete": "failed"}[s.decision]
            for c, v in enumerate([s.path.name, tr(s.reason), decision]):
                it = QTableWidgetItem(v)
                if c == 2:
                    it.setData(theme.PILL_ROLE, code)
                self.table.setItem(r, c, it)
        self.table.resizeColumnToContents(0)

    def show_picture(self, r):
        rows = self.rows()
        if 0 <= r < len(rows):
            preview_of(self.picture, rows[r].path)

    def decide(self, what):
        rows = self.rows()
        picked = sorted({i.row() for i in self.table.selectionModel().selectedRows()}) or [self.table.currentRow()]
        for r in picked:
            if 0 <= r < len(rows):
                rows[r].decision = what
        self.reload()
        if picked and picked[-1] + 1 < len(rows):
            self.table.selectRow(picked[-1] + 1)
        self.win.mark_steps()

    def done(self):
        return all(s.decision for s in self.rows())


class MoveDryRun(QDialog):
    """Every move and every deletion, before anything happens."""

    def __init__(self, parent, planned, deletes):
        super().__init__(parent)
        self.setWindowTitle(tr("Check before moving"))
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        head = QLabel(tr("Check before moving"))
        head.setObjectName("title")
        lay.addWidget(head)
        moves = [m for _ev, plan in planned for m in plan if m.action == "move"]
        twins = [m for _ev, plan in planned for m in plan if m.action == "already_there"]
        text = ntr("{n} file will be moved.", "{n} files will be moved.", len(moves)).format(n=len(moves))
        if twins:
            text += " " + ntr("{n} file is already in its album and stays where it is.",
                              "{n} files are already in their album and stay where they are.", len(twins)).format(n=len(twins))
        if deletes:
            text += " " + ntr("{n} file will go to the Recycle Bin.", "{n} files will go to the Recycle Bin.",
                              len(deletes)).format(n=len(deletes))
        lab = QLabel(text)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        t = QTableWidget(len(moves) + len(deletes), 2)
        t.setObjectName("move_dryrun")
        theme.table_look(t)
        t.setHorizontalHeaderLabels([tr("File"), tr("Goes to")])
        t.horizontalHeader().setStretchLastSection(True)
        for r, m in enumerate(moves):
            t.setItem(r, 0, QTableWidgetItem(m.src.name))
            t.setItem(r, 1, QTableWidgetItem(str(m.dst.parent)))
        for k, d in enumerate(deletes):
            t.setItem(len(moves) + k, 0, QTableWidgetItem(Path(d).name))
            t.setItem(len(moves) + k, 1, QTableWidgetItem(tr("Recycle Bin")))
        lay.addWidget(t)
        box = QDialogButtonBox()
        self.go = box.addButton(tr("Move"), QDialogButtonBox.AcceptRole)
        self.go.setObjectName("primary")
        self.go.setEnabled(bool(moves or deletes))
        box.addButton(QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.resize(900, 560)


class MovePage(QWidget):
    """The last step: the dry run, then the moves; then on to Improve metadata."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.done_run = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title, self.hint = page_head(lay)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        row = QHBoxLayout()
        self.apply_button = QPushButton()
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(lambda: self.win.apply_sorting())
        self.improve = QPushButton()
        self.improve.setObjectName("next")
        self.improve.clicked.connect(lambda: self.win.improve_sorted())
        row.addWidget(self.apply_button)
        row.addWidget(self.improve)
        row.addStretch(1)
        lay.addLayout(row)
        self.result = QLabel()
        self.result.setObjectName("hint")
        self.result.setWordWrap(True)
        lay.addWidget(self.result)
        lay.addStretch(1)

    def retranslate(self):
        self.title.setText(tr("Move"))
        self.hint.setText(tr("ShotTag shows every move first. Files are never overwritten, a move to another drive is "
                             "checked by hash, deleted files go to the Recycle Bin, and every move can be undone from "
                             "the journal."))
        self.apply_button.setText(tr("Check before moving…"))
        self.improve.setText(tr("Next: improve the metadata of these albums  →"))
        self.reload()

    def reload(self):
        flow = self.win.sort_flow
        pending = self.win.sorting_pending()
        if not flow or not flow.plan:
            self.summary.setText(tr("Choose the folder to sort first."))
        else:
            n_albums = sum(getattr(ev, "accepted", True) for ev in flow.plan.events)
            n_files = sum(len(flow.files_of(ev)) for ev in flow.plan.events if getattr(ev, "accepted", True))
            text = ntr("{n} album", "{n} albums", n_albums).format(n=n_albums) + ", " + \
                ntr("{n} picture to move.", "{n} pictures to move.", n_files).format(n=n_files)
            if pending:
                text += " " + ntr("{n} decision still open.", "{n} decisions still open.", pending).format(n=pending)
            self.summary.setText(text)
        self.apply_button.setEnabled(bool(flow and flow.plan) and not pending and self.done_run is None)
        self.improve.setVisible(self.done_run is not None and not pending)
