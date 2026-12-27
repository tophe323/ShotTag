"""The desktop interface. Choose a folder, read it, review proposals page by page (photos, dates,
places, people), write what you accepted after a dry run, undo from the journal.

Built for many proposals: the left list groups them by folder (or by person), and one key
accepts or rejects a whole group."""
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSize, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPainter, QShortcut, QImageReader, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                               QFileDialog, QListWidget, QListWidgetItem, QTableView, QAbstractItemView,
                               QHeaderView, QComboBox, QMenu, QMessageBox, QDialog, QDialogButtonBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QFrame, QStackedWidget, QCheckBox,
                               QGridLayout, QScrollArea, QListView, QStyle, QStyledItemDelegate)
from . import config, errors, exif, i18n, journal as journal_mod, proposals as P, scan, settings, theme, writer
from .i18n import tr, ntr, N_
from .errors import log
from .widgets import Busy, Flow, NavGroup, NavItem, Segments, ZoomPicture, closes_busy

STATUS = {"pending": N_("To review"), "accepted": N_("Accepted"), "rejected": N_("Rejected"),
          "written": N_("Written"), "failed": N_("Failed")}
PAGES = [  # title, fields, grouping
    (N_("Dates"), {P.DATE}, "folder"),
    (N_("Places"), {P.GPS, P.PLACE}, "folder"),
    (N_("People"), {P.PEOPLE, P.REGIONS}, "person"),
    (N_("Photos"), {P.WORDS, P.SCORE, P.ROLES, P.FAVOURITE}, "photo"),      # photosui.PhotosPage
]
COLUMNS = [N_("File"), N_("Now"), N_("Proposed"), N_("Why"), N_("State")]
# What an empty step says, so a blank page is never left unexplained
EMPTY = {
    "Dates": N_("No date to propose. Every file has a date that fits its folder's name, or no folder name gives a "
                "date (\"2024-11-05 au 07 - Porto\", \"Été 2015\"...)."),
    "Places": N_("No place to propose. Every file has a position and a place name, or nothing nearby in time, in a "
                 "camera's GPS track or in a folder name gives one. Photos still without a position can be sent "
                 "to the AI with the button above."),
    "People": N_("No one to propose yet. Find the faces with the button above, then name a few: ShotTag proposes those people in "
                 "your other photos."),
}
BATCH_KINDS = [("move", N_("Moved into albums")), ("delete", N_("Sent to the Recycle Bin"))]
MODES = [("infile", N_("In the file itself")),
         ("sidecar", N_("Beside each file, in a .xmp sidecar (the original is not touched)"))]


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
        return ", ".join(tr(P.ROLE_NAMES[r]) for r in v)
    if field == P.TAGS:
        return ", ".join(tr(t) for t in v)
    if field == P.SCORE:
        parts = [(N_("technique"), "technique"), (N_("composition"), "composition"), (N_("people"), "people"),
                 (N_("emotion"), "emotion")]
        text = ", ".join(f"{tr(name)} {v[k]}" for name, k in parts if v[k] is not None)
        return f"{v['score']}/100 ({text})" + (" · " + tr("top {n}").format(n=v["top"]) if v["top"] else "")
    if field == P.PLACE:
        parts = [v.get("city"), v.get("state"), v.get("country")]
        text = ", ".join(x for x in parts if x)
        return f"{text} ({v['cc']})" if v.get("cc") else text
    return str(v)


def country_name(cc):
    """A country's name in the interface language (CLDR, via Babel)."""
    try:
        from babel import Locale
        return Locale(i18n.language()).territories.get(cc, cc)
    except Exception:
        return cc


def result_text(p):
    """What happened when a proposal was written, in the interface language. The reason inside a
    "Failed..." message is translated too when ShotTag wrote it (ExifTool's own words are not)."""
    args = {k: tr(v) if isinstance(v, str) else v for k, v in getattr(p, "result_args", {}).items()}
    return tr(p.result).format(**args)


def why_text(p):
    t = P.WHY.get(p.why, p.why)
    args = dict(p.why_args)
    if "cc" in args and "town" in args:
        args["place"] = f"{args['town']} ({country_name(args['cc'])})"
    try:
        return tr(t).format(**args)
    except (KeyError, IndexError):
        return tr(t)


def gather(items):
    """Every offline proposal for a library. Google Takeout's values come first: a date or a
    position Google kept wins over one guessed from a folder name."""
    from . import places, takeout
    out = takeout.propose(items)
    have = {(p.path, p.field) for p in out}
    out += [p for p in P.propose_dates(items) if (p.path, p.field) not in have]
    out += [p for p in places.propose_gps(items) if (p.path, p.field) not in have]
    out += [p for p in places.propose_address(items) if (p.path, p.field) not in have]
    for it in items:                    # recorded in ShotTag's mark when the file is next written
        it.ran |= {"dates", "places"}
    return out


class ProposalTable(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return tr(COLUMNS[section])

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        p = self.rows[index.row()]
        c = index.column()
        if role == Qt.DisplayRole:
            now = show_value(p.field, p.old)
            if p.field == P.PLACE and not p.old and p.why_args.get("gps"):
                now = show_value(P.GPS, p.why_args["gps"])      # the position is there, only its name is missing
            return [Path(p.path).name, now, show_value(p.field, p.new), why_text(p), tr(STATUS[p.status])][c]
        if role == Qt.ToolTipRole:
            if c in (2, 3):
                return why_text(p)
            return p.path if c == 0 else (result_text(p) if p.result and c == 4 else None)
        if role == theme.PILL_ROLE and c == 4:
            return p.status

    def refresh(self):
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(COLUMNS) - 1))


class ReviewPage(QWidget):
    """Groups on the left, proposals of the chosen group on the right, a preview under them."""

    def __init__(self, win, fields, grouping, title=""):
        super().__init__()
        self.win, self.fields, self.grouping, self._title = win, fields, grouping, title
        self.groups = QListWidget()
        self.groups.setObjectName("groups")
        self.table = QTableView()
        self.table.setObjectName("proposals")
        self.model = ProposalTable()
        self.table.setModel(self.model)
        theme.table_look(self.table)
        self.table.setItemDelegateForColumn(4, theme.PillDelegate(self.table))
        head = self.table.horizontalHeader()
        for c in range(len(COLUMNS)):
            head.setSectionResizeMode(c, QHeaderView.Stretch if c == 3 else QHeaderView.ResizeToContents)
        self.preview = ZoomPicture(150)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        self.buttons = {}
        self.button_row = Flow()               # on two lines when the window is narrow
        for key, text, fn in (("accept", N_("Accept (A)"), self.accept_selected),
                              ("reject", N_("Reject (R)"), self.reject_selected),
                              ("accept_group", N_("Accept the whole group (Shift+A)"), self.accept_group),
                              ("reject_group", N_("Reject the whole group (Shift+R)"), self.reject_group),
                              ("next", N_("Next group (N)"), self.next_group)):
            b = QPushButton()
            b.setObjectName(f"{key}_button")
            b.clicked.connect(fn)
            b._text = text
            self.buttons[key] = b
        self.button_row.set_parts(list(self.buttons.values()))
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        rl.addWidget(self.table, 3)
        rl.addWidget(self.button_row)
        rl.addWidget(self.preview, 2)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(self.groups)
        split.addWidget(right)
        self.groups.setMinimumWidth(220)        # folder names stay readable however wide the table gets
        self.groups.setWordWrap(True)           # a long folder name wraps inside the list instead of running off it
        self.groups.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.groups.setResizeMode(QListWidget.Adjust)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([280, 900])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self.title, 0)
        lay.addWidget(self.hint, 0)
        self.empty = QLabel()
        self.empty.setObjectName("empty_step")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        lay.addWidget(self.empty, 1)            # alone on the page it takes the room, so the title stays at the top
        lay.addWidget(split, 1)
        self._split = split
        self.groups.currentRowChanged.connect(self.show_group)
        self.table.selectionModel().currentRowChanged.connect(self.show_preview)
        for keys, fn in (("A", self.accept_selected), ("Return", self.enter), ("R", self.reject_selected),
                         ("Delete", self.reject_selected), ("Shift+A", self.accept_group),
                         ("Shift+R", self.reject_group), ("N", self.next_group)):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        self.retranslate()

    def retranslate(self):
        for b in self.buttons.values():
            b.setText(tr(b._text))
        self.button_row.arrange()
        self.preview.setToolTip(tr("Scroll to zoom, drag to move, double-click to see the whole photo."))
        self.title.setText(tr(self._title))
        self.hint.setText(tr("Choose a group on the left. A accepts, R rejects, Shift+A accepts the whole group, "
                             "N goes to the next group. Nothing is written until you press Write."))
        self.model.headerDataChanged.emit(Qt.Horizontal, 0, len(COLUMNS) - 1)
        self.reload()

    def mine(self):
        return [p for p in self.win.proposals if p.field in self.fields]

    def key(self, p):
        return p.person if self.grouping == "person" else p.group

    def reload(self):
        keep = self.current_key()
        groups = {}
        for p in self.mine():
            groups.setdefault(self.key(p), []).append(p)
        self.group_rows = groups
        self.groups.blockSignals(True)
        self.groups.clear()
        # a group with nothing left to review leaves the list (accepted changes still count for Write)
        groups = {k: v for k, v in groups.items() if any(p.status == "pending" for p in v)}
        self.group_rows = groups
        none = not groups
        self.empty.setVisible(none)
        self._split.setVisible(not none)
        self.empty.setText(tr(EMPTY[self._title]) if none and self._title in EMPTY else "")
        for k in sorted(groups):
            n = sum(p.status == "pending" for p in groups[k])
            label = Path(k).name if self.grouping == "folder" else k
            it = QListWidgetItem(f"{label or '—'}   ({ntr('{n} to review', '{n} to review', n).format(n=n)})")
            it.setData(Qt.UserRole, k)
            it.setToolTip(k)
            self.groups.addItem(it)
        self.groups.blockSignals(False)
        keys = sorted(groups)
        if keep in groups:
            self.groups.setCurrentRow(keys.index(keep))
        elif keys:
            self.groups.setCurrentRow(0)    # open the first group, so the table is never empty by accident
        self.show_group()

    def current_key(self):
        it = self.groups.currentItem()
        return it.data(Qt.UserRole) if it else None

    def show_group(self, *_):
        k = self.current_key()
        self.model.set_rows(self.in_order(self.group_rows.get(k, [])) if k is not None else [])
        if self.model.rows:
            self.table.selectRow(0)

    def in_order(self, rows):
        return rows

    def update_counts(self):
        for i in range(self.groups.count()):
            it = self.groups.item(i)
            k = it.data(Qt.UserRole)
            n = sum(p.status == "pending" for p in self.group_rows.get(k, []))
            label = Path(k).name if self.grouping == "folder" else k
            it.setText(f"{label or '—'}   ({ntr('{n} to review', '{n} to review', n).format(n=n)})")
        self.model.refresh()
        self.win.update_write_button()

    def selected(self):
        rows = sorted({i.row() for i in self.table.selectionModel().selectedIndexes()})
        return [self.model.rows[r] for r in rows]

    def _set(self, props, status):
        for p in props:
            if p.status in ("pending", "accepted", "rejected"):
                p.status = status
        self.update_counts()

    def enter(self):
        self.accept_selected()

    def accept_selected(self):
        sel = self.selected()
        self._set(sel, "accepted")
        self._advance(sel)

    def reject_selected(self):
        sel = self.selected()
        self._set(sel, "rejected")
        self._advance(sel)

    def _advance(self, sel):
        if sel:
            last = self.model.rows.index(sel[-1])
            if last + 1 < len(self.model.rows):
                self.table.selectRow(last + 1)

    def accept_group(self):
        self._set(self.model.rows, "accepted")

    def reject_group(self):
        self._set(self.model.rows, "rejected")

    def next_group(self):
        n = self.groups.count()
        start = self.groups.currentRow()
        for step in range(1, n + 1):
            i = (start + step) % n
            k = self.groups.item(i).data(Qt.UserRole)
            if any(p.status == "pending" for p in self.group_rows.get(k, [])):
                self.groups.setCurrentRow(i)
                return

    def photo(self, p, side):
        """The photo of a proposal at most side pixels wide or high; a red box around a face proposed."""
        from .photosui import load_pixmap
        pix = load_pixmap(p.path, side)
        if p.field == P.REGIONS and not pix.isNull():
            from PySide6.QtGui import QColor, QPainter, QPen
            from . import faces as F
            it = next((i for i in self.win.items if str(i.path) == p.path), None)
            painter = QPainter(pix)
            w, h = pix.width(), pix.height()
            painter.setPen(QPen(QColor(theme.c("danger")), max(3, w // 200)))
            for r in (p.new if isinstance(p.new, list) else [p.new]):
                u = F.to_upright(r, it.orientation if it else 1)
                pad = 0.25                  # a little room around the face, so it is seen whole
                bw, bh = u["w"] * w * (1 + pad), u["h"] * h * (1 + pad)
                painter.drawRect(int(u["x"] * w - bw / 2), int(u["y"] * h - bh / 2), int(bw), int(bh))
            painter.end()
        return pix

    def show_preview(self, current, _previous=None):
        if not current.isValid() or current.row() >= len(self.model.rows):
            self.preview.show_picture(QPixmap())
            return
        p = self.model.rows[current.row()]
        pix = self.photo(p, 960)
        self.preview.show_picture(pix, Path(p.path).name if pix.isNull() else "", lambda: self.photo(p, 6000))


class FaceLists:
    """What the People page and the Known faces page share: pictures of faces, and who to link them to."""

    def picture(self, face):
        """The face cut out of its photo, kept: the lists are drawn again after every answer."""
        from PySide6.QtGui import QIcon, QImage
        from . import people
        kept = self.win.face_pictures
        key = (face["path"], face["x"], face["y"])
        if key not in kept:
            try:
                im = people.crop(face["path"], face)
                q = QImage(im.tobytes(), im.width, im.height, 3 * im.width, QImage.Format_RGB888).copy()
                kept[key] = QIcon(QPixmap.fromImage(q))
            except Exception:
                return QIcon()
        return kept[key]

    def face_list(self, side):
        lst = QListWidget()
        lst.setViewMode(QListWidget.IconMode)
        lst.setIconSize(QSize(side, side))
        lst.setMovement(QListWidget.Static)
        lst.setSelectionMode(QAbstractItemView.ExtendedSelection)
        lst.setContextMenuPolicy(Qt.CustomContextMenu)
        lst.customContextMenuRequested.connect(
            lambda pos: lst.itemAt(pos) and self.face_menu().exec(lst.viewport().mapToGlobal(pos)))
        return lst

    def add_face(self, lst, face, text, ids):
        it = QListWidgetItem(text)
        it.setIcon(self.picture(face))
        it.setToolTip(face["path"])
        it.setData(Qt.UserRole, ids)
        lst.addItem(it)

    def chosen(self):
        return [i for it in self.faces.selectedItems() for i in it.data(Qt.UserRole)]

    def index(self):
        """The faces found so far, or None before a folder is read."""
        return self.win.face_index() if self.win._face_index or self.win.items else None

    def people_menu(self, leave_out=None):
        """Everyone already named; the faces selected become the one picked."""
        m = QMenu(tr("Link to someone"), self)
        for name in self.win.face_index().names():
            if name != leave_out:
                m.addAction(name.replace("&", "&&"), lambda n=name: self.link(n))
        if m.isEmpty():
            m.addAction(tr("Nobody is named yet")).setEnabled(False)
        return m

    def open_menu(self, menu, button):
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))


class FaceThumbs(QListView):
    """The proposals of a person as photos, at 100, 200 or 400 %. Ctrl and the wheel change the size."""
    SIDE = 150                              # the longest side of a photo at 100 %
    resized = Signal(int)

    def __init__(self, page):
        super().__init__()
        self.page, self.percent = page, 100
        self.setViewMode(QListView.IconMode)
        self.setMovement(QListView.Static)
        self.setResizeMode(QListView.Adjust)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setItemDelegate(ThumbDelegate(self))
        self._kept, self._wanted = {}, []
        self._timer = QTimer(self)          # one photo at a time, so the page answers meanwhile
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._load_one)

    def side(self):
        return self.SIDE * self.percent // 100

    def set_percent(self, n):
        self.percent = n
        self.forget()
        at = self.currentIndex()
        self.scheduleDelayedItemsLayout()
        if at.isValid():
            QTimer.singleShot(0, lambda: self.scrollTo(self.currentIndex()))

    def forget(self):
        self._kept.clear()
        self._wanted.clear()

    def photo(self, p):
        """The photo, or None while it loads."""
        key = (p.path, p.person)
        if key not in self._kept:
            if not any(k == key for k, _p in self._wanted):
                self._wanted.append((key, p))
            self._timer.start()
            return None
        return self._kept[key]

    def _load_one(self):
        if not self._wanted:
            self._timer.stop()
            return
        key, p = self._wanted.pop()         # the last ones asked for are the ones on screen
        while len(self._kept) >= 60_000 // self.percent:        # a few hundred photos, fewer when big
            self._kept.pop(next(iter(self._kept)))
        self._kept[key] = self.page.photo(p, self.side())
        self.viewport().update()

    def wheelEvent(self, ev):
        if not ev.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(ev)
        sizes = settings.CHOICES["faces_zoom"]
        i = sizes.index(self.percent) + (1 if ev.angleDelta().y() > 0 else -1)
        if 0 <= i < len(sizes):
            self.resized.emit(sizes[i])
        ev.accept()


class ThumbDelegate(QStyledItemDelegate):
    """A photo, with its match and its state under it."""

    def sizeHint(self, _option, _index):
        side = self.parent().side()
        return QSize(side + 16, side * 3 // 4 + 46)

    def paint(self, painter, option, index):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QColor
        from .widgets import rounded
        view = self.parent()
        p = view.model().rows[index.row()]
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = option.rect.adjusted(2, 2, -2, -2)
        if option.state & QStyle.State_Selected:
            rounded(painter, box, 10, theme.c("selected"))
        room = box.adjusted(6, 6, -6, -36)
        pix = view.photo(p)
        if pix is None or pix.isNull():
            rounded(painter, room, 8, theme.c("track"))
        else:
            s = pix.size().scaled(room.size(), Qt.KeepAspectRatio)
            painter.drawPixmap(QRect(room.x() + (room.width() - s.width()) // 2, room.y() + (room.height() - s.height()) // 2,
                                     s.width(), s.height()), pix)
        match, state = match_text(p), tr(STATUS[p.status])
        line = QRect(box.x() + 6, room.bottom() + 5, box.width() - 12, 26)
        back, fore = theme.PILLS.get(p.status, theme.PILLS["pending"])
        wide = min(option.fontMetrics.horizontalAdvance(state) + 16, line.width() - option.fontMetrics.horizontalAdvance(match) - 6)
        pill = QRect(line.right() - wide + 1, line.y(), wide, line.height())
        rounded(painter, pill, 13, theme.c(back))
        painter.setPen(QColor(theme.c(fore)))
        painter.drawText(pill, Qt.AlignCenter, option.fontMetrics.elidedText(state, Qt.ElideRight, wide - 10))
        painter.setPen(QColor(theme.c("text")))
        painter.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, match)
        painter.restore()


def match_of(p):
    """How sure a proposed face is, in percent. One you named, or already named in the file, is certain."""
    return p.why_args.get("score", 100) if p.why == "face" else 100


def match_text(p):
    return f"{match_of(p)} %" if p.why == "face" else tr("named")


ORDERS = {"folder": N_("In folder order"), "best": N_("Best match first"), "weakest": N_("Weakest match first")}


def order_box():
    box = QComboBox()
    for key in ORDERS:
        box.addItem("", key)
    box.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    return box


class PeoplePage(FaceLists, ReviewPage):
    """The review page for people, with the faces still to name on top."""

    def __init__(self, win, fields, grouping, title=""):
        super().__init__(win, fields, grouping, title)
        from PySide6.QtWidgets import QCompleter, QLineEdit
        self.find_button = QPushButton()
        self.find_button.setObjectName("primary")
        self.find_button.clicked.connect(self.find_faces)
        self.known_button = QPushButton()
        self.known_button.clicked.connect(lambda: win.go(win.KNOWN))
        self.faces = self.face_list(88)
        self.faces.setFixedHeight(146)
        self.faces.setFlow(QListWidget.LeftToRight)
        self.faces.setWrapping(False)
        self.name_edit = QLineEdit()
        completer = QCompleter([], self.name_edit)          # the names you already gave
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.name_edit.setCompleter(completer)
        self.name_edit.setObjectName("person_name")
        self.name_edit.returnPressed.connect(self.name_selected)
        self.name_button = QPushButton()
        self.name_button.clicked.connect(self.name_selected)
        self.faces_label = QLabel()
        self.faces_label.setObjectName("hint")
        self.faces_label.setWordWrap(True)
        self.fold_button = QPushButton()                    # more room for the photos below
        self.fold_button.setCheckable(True)
        self.fold_button.toggled.connect(self.fold)
        self.link_button = QPushButton()
        self.link_button.clicked.connect(lambda: self.open_menu(self.people_menu(), self.link_button))
        self.ignore_button = QPushButton()
        self.ignore_button.clicked.connect(self.ignore)
        self.ignored_button = QPushButton()
        self.ignored_button.setCheckable(True)
        self.ignored_button.toggled.connect(lambda _on: self.refresh_faces())
        bar = QHBoxLayout()
        bar.addWidget(self.find_button)
        bar.addWidget(self.faces_label, 1)
        bar.addWidget(self.fold_button)
        bar.addWidget(self.known_button)
        self.naming = QWidget()
        naming = QHBoxLayout(self.naming)
        naming.setContentsMargins(0, 0, 0, 0)
        naming.addWidget(self.name_edit, 1)
        for b in (self.name_button, self.link_button, self.ignore_button, self.ignored_button):
            naming.addWidget(b)
        lay = self.layout()
        lay.insertLayout(2, bar)          # under the page's title and hint
        lay.insertWidget(3, self.faces)
        lay.insertWidget(4, self.naming)
        # the photos of the person chosen on the left: a list or thumbnails, in the order you want
        self.view = Segments(settings.CHOICES["faces_view"], win.settings["faces_view"])
        self.size = Segments(settings.CHOICES["faces_zoom"], win.settings["faces_zoom"])
        self.size.set_texts([f"{n} %" for n in settings.CHOICES["faces_zoom"]])
        self.order = order_box()
        self.order.setCurrentIndex(self.order.findData(win.settings["faces_order"]))
        self.view.changed.connect(lambda _v: self.show_view())
        self.size.changed.connect(self.set_size)
        self.order.currentIndexChanged.connect(self.reorder)
        self.thumbs = FaceThumbs(self)
        self.thumbs.setModel(self.model)
        self.thumbs.setSelectionModel(self.table.selectionModel())
        self.thumbs.resized.connect(self.set_size)
        tools_row = QHBoxLayout()
        tools_row.addWidget(self.view)
        tools_row.addWidget(self.size)
        tools_row.addStretch(1)
        tools_row.addWidget(self.order)
        right = self.table.parentWidget().layout()
        right.insertLayout(0, tools_row)
        right.insertWidget(2, self.thumbs, 5)
        self.set_size(win.settings["faces_zoom"])
        self.show_view()
        self.retranslate()

    def retranslate(self):
        super().retranslate()
        if not hasattr(self, "view"):
            return
        self.find_button.setText(tr("Find faces"))
        self.name_edit.setPlaceholderText(tr("Name of the person chosen above, then Enter"))
        self.name_button.setText(tr("Name"))
        self.link_button.setText(tr("Link to someone"))
        self.link_button.setToolTip(tr("Choose someone you already named"))
        self.view.set_texts([tr("List"), tr("Thumbnails")])
        self.size.setToolTip(tr("Size of the thumbnails (Ctrl and the mouse wheel)"))
        for i, text in enumerate(ORDERS.values()):
            self.order.setItemText(i, tr(text))
        self.show_texts()
        self.show_device()

    def show_device(self):
        m = self.win._face_model
        self.find_button.setToolTip(
            "" if m is None else
            tr("Faces are read on the graphics card (CUDA), on this computer only.") if m.gpu else
            tr("No usable NVIDIA graphics card was found, so faces are read on the processor, much more slowly."))

    @closes_busy
    def find_faces(self):
        if not self.win.items:
            return
        dlg = Busy(tr("Loading the face model…"), tr("Stop"), 0, 0, self)
        dlg.show()                       # at once: the model takes a while to load
        QApplication.processEvents()
        model = self.win.face_model()
        self.show_device()
        dlg.setLabelText(tr("Looking for faces…"))

        def progress(done, total):
            dlg.setMaximum(total)
            dlg.setValue(done)
            QApplication.processEvents()
        self.win.face_index().index(self.win.items, model, progress, dlg.wasCanceled)
        dlg.close()
        self.answered()

    # --- the faces to name
    def show_texts(self):
        """The list shows the faces to name, or the ones ignored."""
        seen = self.ignored_button.isChecked()
        index = self.index()
        n = len(index.unknown_groups(ignored=True)) if index else 0
        self.ignored_button.setText(tr("Ignored ({n})").format(n=n))
        self.ignored_button.setEnabled(bool(n) or seen)
        self.ignore_button.setText(tr("Stop ignoring") if seen else tr("Ignore"))
        self.ignore_button.setToolTip("" if seen else tr("For a face you do not want to name: it is proposed no more."))
        self.faces_label.setText(tr("Faces you ignored. Name one, or take it back into the list.") if seen else
                                 tr("Faces not named yet, most frequent first. They never leave this computer."))
        self.fold_button.setText(tr("Show these faces") if self.fold_button.isChecked() else tr("Hide these faces"))
        self.known_button.setText(tr("Manage known faces ({n})").format(n=len(index.names()) if index else 0))

    def fold(self, hidden):
        self.faces.setVisible(not hidden)
        self.naming.setVisible(not hidden)
        self.show_texts()

    def refresh_faces(self):
        """Reads the faces again: after an answer, and when the page opens."""
        self.faces.clear()
        self.show_texts()
        index = self.index()
        for g in index.unknown_groups(limit=80, ignored=self.ignored_button.isChecked()) if index else []:
            n = len({m["path"] for m in g})
            self.add_face(self.faces, g[0], ntr("{n} photo", "{n} photos", n).format(n=n), [m["id"] for m in g])
        if self.faces.count():
            self.faces.setCurrentRow(0)
        self.name_edit.completer().model().setStringList(index.names() if index else [])

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_faces()

    def face_menu(self):
        """The right-click menu: the same answers as the buttons."""
        m = QMenu(self)
        self._who = self.people_menu()      # kept: a menu does not own the one inside it
        m.addMenu(self._who)
        m.addAction(self.ignore_button.text(), self.ignore)
        return m

    def answered(self):
        self.win.update_people()
        self.refresh_faces()

    def link(self, name):
        """The faces selected are this person."""
        ids = self.chosen()
        if ids:
            self.win.face_index().name(ids, name)
            self.answered()

    def ignore(self):
        ids = self.chosen()
        if ids:
            index = self.win.face_index()
            (index.stop_ignoring if self.ignored_button.isChecked() else index.ignore)(ids)
            self.answered()

    def name_selected(self):
        name = self.name_edit.text().strip()
        if not self.chosen() or not name:
            return
        known = {n.casefold(): n for n in self.win.face_index().names()}
        self.name_edit.clear()
        self.link(known.get(name.casefold(), name))         # one spelling per person

    def enter(self):
        """Enter in the name box gives the name: it must not also accept a proposal."""
        self.name_selected() if self.name_edit.hasFocus() else self.accept_selected()

    # --- the photos
    def remember(self, key, value):
        self.win.settings[key] = value
        settings.save(self.win.settings)

    def show_view(self):
        thumbs = self.view.value() == "thumbs"
        if thumbs != (self.win.settings["faces_view"] == "thumbs"):
            self.remember("faces_view", self.view.value())
        for w, on in ((self.thumbs, thumbs), (self.size, thumbs), (self.table, not thumbs), (self.preview, not thumbs)):
            w.setVisible(on)

    def set_size(self, percent):
        self.size.buttons[percent].setChecked(True)
        self.thumbs.set_percent(percent)
        if percent != self.win.settings["faces_zoom"]:
            self.remember("faces_zoom", percent)

    def reorder(self, _i):
        self.remember("faces_order", self.order.currentData())
        self.show_group()

    def in_order(self, rows):
        order = self.order.currentData() if hasattr(self, "order") else "folder"
        if order == "folder":
            return rows
        return sorted(rows, key=match_of, reverse=order == "best")

    def reload(self):
        if hasattr(self, "thumbs"):
            self.thumbs.forget()            # a photo written since may look different
        super().reload()


class KnownFacesPage(FaceLists, QWidget):
    """The faces ShotTag takes for each person you named: take away or move the wrong ones."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.title = QLabel()
        self.title.setObjectName("title")
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        self.back_button = QPushButton()
        self.back_button.clicked.connect(lambda: win.go(3))
        self.person_label = QLabel()
        self.person = QComboBox()
        self.person.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.person.currentIndexChanged.connect(lambda _i: self.fill())
        self.order = order_box()
        self.order.removeItem(0)            # no folders here
        self.order.currentIndexChanged.connect(lambda _i: self.fill())
        self.faces = self.face_list(110)
        self.faces.setResizeMode(QListWidget.Adjust)
        self.faces.itemSelectionChanged.connect(self.show_buttons)
        self.empty = QLabel()
        self.empty.setObjectName("empty_step")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.not_this = QPushButton()
        self.not_this.clicked.connect(self.reject_selected_faces)
        self.link_button = QPushButton()
        self.link_button.clicked.connect(
            lambda: self.open_menu(self.people_menu(self.person.currentText()), self.link_button))
        self.ignore_button = QPushButton()
        self.ignore_button.clicked.connect(self.ignore)
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(self.back_button)
        who = QHBoxLayout()
        who.addWidget(self.person_label)
        who.addWidget(self.person)
        who.addStretch(1)
        who.addWidget(self.order)
        answers = QHBoxLayout()
        for b in (self.not_this, self.link_button, self.ignore_button):
            answers.addWidget(b)
        answers.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addLayout(head)
        lay.addWidget(self.hint)
        lay.addLayout(who)
        lay.addWidget(self.empty, 1)
        lay.addWidget(self.faces, 1)
        lay.addLayout(answers)
        sc = QShortcut(QKeySequence("X"), self.faces)
        sc.setContext(Qt.WidgetShortcut)
        sc.activated.connect(self.reject_selected_faces)

    def retranslate(self):
        self.title.setText(tr("Known faces"))
        self.hint.setText(tr("The faces ShotTag takes for this person. Choose the wrong ones, then a button below."))
        self.back_button.setText("←  " + tr("People"))
        self.person_label.setText(tr("Person:"))
        self.empty.setText(tr("Nobody is named yet. Name a face on the People page first."))
        self.link_button.setText(tr("Link to someone"))
        self.link_button.setToolTip(tr("Choose someone you already named"))
        self.ignore_button.setText(tr("Ignore"))
        self.ignore_button.setToolTip(tr("For a face you do not want to name: it is proposed no more."))
        for i in range(self.order.count()):
            self.order.setItemText(i, tr(ORDERS[self.order.itemData(i)]))
        self.show_parts()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self):
        keep, index = self.person.currentText(), self.index()
        self.person.blockSignals(True)
        self.person.clear()
        self.person.addItems(index.names() if index else [])
        self.person.setCurrentIndex(max(0, self.person.findText(keep)) if self.person.count() else -1)
        self.person.blockSignals(False)
        self.fill()

    def fill(self):
        self.faces.clear()
        name = self.person.currentText()
        found = self.win.face_index().faces_of(name) if name else []       # the ones you named, then the closest
        for f in reversed(found) if self.order.currentData() == "weakest" else found:
            self.add_face(self.faces, f, tr("named") if f["named"] else f"{int(round(f['score'] * 100))} %", [f["id"]])
        self.show_parts()

    def show_parts(self):
        some = bool(self.person.count())
        for w in (self.hint, self.person_label, self.person, self.order, self.faces, self.not_this, self.link_button,
                  self.ignore_button):
            w.setVisible(some)
        self.empty.setVisible(not some)
        self.not_this.setText(tr("Not {name} (X)").format(name=self.person.currentText()).replace("&", "&&"))
        self.show_buttons()

    def show_buttons(self):
        for b in (self.not_this, self.link_button, self.ignore_button):
            b.setEnabled(bool(self.faces.selectedItems()))

    def face_menu(self):
        m = QMenu(self)
        m.addAction(self.not_this.text(), self.reject_selected_faces)
        self._who = self.people_menu(self.person.currentText())
        m.addMenu(self._who)
        m.addAction(self.ignore_button.text(), self.ignore)
        return m

    def answered(self):
        self.win.update_people()
        self.refresh()

    def reject_selected_faces(self):
        ids = self.chosen()
        if ids:
            self.win.face_index().not_this_person(ids, self.person.currentText())
            self.answered()

    def link(self, name):
        """The faces selected are not the person shown but this one."""
        ids, index = self.chosen(), self.win.face_index()
        if ids:
            index.not_this_person(ids, self.person.currentText())
            index.name(ids, name)
            self.answered()

    def ignore(self):
        ids = self.chosen()
        if ids:
            self.win.face_index().ignore(ids)
            self.answered()


class PlacesPage(ReviewPage):
    """The review page for positions, with the AI question for photos still without one."""

    def __init__(self, win, fields, grouping, title=""):
        super().__init__(win, fields, grouping, title)
        self.ai_button = QPushButton()
        self.ai_button.setObjectName("ask_ai")
        self.ai_button.clicked.connect(lambda: self.win.ask_ai())
        self.layout().insertWidget(2, self.ai_button, 0, Qt.AlignLeft)
        self.retranslate()

    def retranslate(self):
        super().retranslate()
        if hasattr(self, "ai_button"):
            from . import ai
            self.ai_button.setText(tr("Ask {ai} where the photos without a place were taken…").format(
                ai=ai.PROVIDERS[self.win.settings["place_ai"]]["label"]))


class SearchPage(QWidget):
    """Search results: pictures whose text, keywords, people, place or album match, then the ones
    that look like the words you typed."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        lay.addWidget(self.title)
        lay.addWidget(self.hint)
        self.read_button = QPushButton()
        self.read_button.setObjectName("read_for_search")
        self.read_button.clicked.connect(lambda: self.win.read_for_search())
        lay.addWidget(self.read_button, 0, Qt.AlignLeft)
        self.results = QListWidget()
        self.results.setObjectName("search_results")
        self.results.setViewMode(QListWidget.IconMode)
        self.results.setIconSize(QSize(160, 120))
        self.results.setResizeMode(QListWidget.Adjust)
        self.results.setSpacing(6)
        self.results.itemDoubleClicked.connect(self.show_in_folder)
        lay.addWidget(self.results, 1)
        self.query = ""

    def retranslate(self):
        self.title.setText(tr("Search"))
        self.read_button.setText(tr("Read the pictures of this folder for the search"))
        self.read_button.setToolTip(tr("What is on each picture and the text inside it, read on this computer only."))
        self.read_button.setEnabled(any(i.kind == "photo" for i in self.win.items))
        if self.query:
            n = self.results.count()
            self.hint.setText(ntr("{n} picture for “{q}”. Double-click one to see it in its folder.",
                                  "{n} pictures for “{q}”. Double-click one to see it in its folder.", n).format(n=n, q=self.query))
        else:
            self.hint.setText(tr("Type in the box on the left: text seen in a picture (a number plate, a sign), "
                                 "a keyword, a person, a place, or words like “cat on a sofa”."))

    def show_results(self, query, paths):
        from PySide6.QtGui import QIcon
        self.query = query
        self.results.clear()
        for p in paths:
            it = QListWidgetItem(Path(p).name)
            reader = QImageReader(str(p))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                size.scale(QSize(160, 120), Qt.KeepAspectRatio)
                reader.setScaledSize(size)
            img = reader.read()
            if not img.isNull():
                it.setIcon(QIcon(QPixmap.fromImage(img)))
            it.setToolTip(str(p))
            it.setData(Qt.UserRole, str(p))
            self.results.addItem(it)
        self.retranslate()

    def show_in_folder(self, item):
        import subprocess
        subprocess.Popen(["explorer", "/select,", item.data(Qt.UserRole)])


def card_grid():
    """A white card with a two-column grid inside."""
    card = QFrame()
    card.setObjectName("card")
    grid = QGridLayout(card)
    grid.setContentsMargins(16, 14, 16, 14)
    grid.setHorizontalSpacing(16)
    grid.setVerticalSpacing(10)
    grid.setColumnStretch(1, 1)
    return card, grid


def unread_text(n):
    return ntr("{n} file could not be read and is left out: nothing is proposed for it.",
               "{n} files could not be read and are left out: nothing is proposed for them.", n).format(n=n)


def field_name():
    lab = QLabel()
    lab.setObjectName("fieldName")
    return lab


class DataFolderDialog(QDialog):
    """Where ShotTag keeps face fingerprints, names, the journal and its indexes. Asked at first
    run; a cloud-synced folder needs your explicit yes, since face data should stay on this PC."""

    def __init__(self, parent=None, current=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QLineEdit
        from . import tools
        self.setObjectName("page")
        self.setStyleSheet(theme.stylesheet())
        self.setWindowTitle(tr("Data folder"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        head = QLabel(tr("Data folder"))
        head.setObjectName("title")
        lay.addWidget(head)
        hint = QLabel(tr("ShotTag keeps face fingerprints, people's names, the journal of every change and its "
                         "indexes in this folder. It holds no photos."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        row = QHBoxLayout()
        self.path = QLineEdit(str(current or tools.default_data_folder()))
        self.path.setObjectName("data_folder")
        self.path.textChanged.connect(self.check)
        pick = QPushButton(tr("Choose…"))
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
        self.ok = box.addButton(tr("Use this folder"), QDialogButtonBox.AcceptRole)
        self.ok.setObjectName("primary")
        box.accepted.connect(self.accept)
        lay.addWidget(box)
        self.check()
        self.resize(640, 0)

    def choose(self):
        d = QFileDialog.getExistingDirectory(self, tr("Data folder"), self.path.text())
        if d:
            self.path.setText(str(Path(d)))

    def check(self):
        from . import tools
        service = tools.cloud_service(self.path.text())
        self.warning.setVisible(bool(service))
        self.accept_cloud.setVisible(bool(service))
        if service:
            self.warning.setText(tr("This folder is synced by {service}: your face fingerprints and people's names "
                                    "would be copied to its servers.").format(service=service))
            self.accept_cloud.setText(tr("I accept that {service} keeps a copy of this data").format(service=service))
        self.ok.setEnabled(bool(self.path.text().strip()) and (not service or self.accept_cloud.isChecked()))

    def folder(self):
        return Path(self.path.text().strip())


class LibraryCard(QFrame):
    """Settings for sorting pictures: the pictures root, the album folder pattern with a live
    preview, the screenshots and memes folders, and the data folder."""

    PATTERN_FIELDS = (("path", N_("Album folder")), ("one_day", N_("One day")), ("same_month", N_("Same month")),
                      ("other_month", N_("Into the next month")), ("other_year", N_("Into the next year")))

    def __init__(self, win):
        super().__init__()
        from PySide6.QtWidgets import QLineEdit
        from . import library
        self.win = win
        self.setObjectName("card")
        grid = QGridLayout(self)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.names = {}
        self.edits = {}
        r = 0

        def row(key, widget, *buttons):
            nonlocal r
            self.names[key] = field_name()
            grid.addWidget(self.names[key], r, 0)
            line = QHBoxLayout()
            line.addWidget(widget, 1)
            for b in buttons:
                line.addWidget(b)
            grid.addLayout(line, r, 1)
            r += 1

        def folder_edit(key):
            e = QLineEdit(win.settings.get(key, ""))
            e.setObjectName(key)
            b = QPushButton()
            b.clicked.connect(lambda: self._pick(e))
            self.edits[key] = e
            return e, b

        e, self.root_pick = folder_edit("pictures_root")
        self.detect_button = QPushButton()
        self.detect_button.setObjectName("detect_layout")
        self.detect_button.clicked.connect(self.detect)
        row("pictures_root", e, self.root_pick, self.detect_button)
        layout = library.Layout.from_dict(win.settings.get("layout") or {}) or library.default_layout(i18n.language())
        for key, _label in self.PATTERN_FIELDS:
            e = QLineEdit(getattr(layout, key))
            e.setObjectName(f"pattern_{key}")
            e.textChanged.connect(self.update_preview)
            self.edits[key] = e
            row(key, e)
        self.preview = QLabel()
        self.preview.setObjectName("hint")
        self.preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        grid.addWidget(self.preview, r, 1)
        r += 1
        self.variables = QLabel()
        self.variables.setObjectName("hint")
        self.variables.setWordWrap(True)
        grid.addWidget(self.variables, r, 1)
        r += 1
        e, self.shots_pick = folder_edit("screenshots_folder")
        row("screenshots_folder", e, self.shots_pick)
        e, self.memes_pick = folder_edit("memes_folder")
        row("memes_folder", e, self.memes_pick)
        self.data_label = QLabel()
        self.data_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.data_move = QPushButton()
        self.data_move.setObjectName("move_data")
        self.data_move.clicked.connect(self.move_data)
        row("data_folder", self.data_label, self.data_move)
        self.found = ""

    def _pick(self, edit):
        d = QFileDialog.getExistingDirectory(self, tr("Choose a folder"), edit.text())
        if d:
            edit.setText(str(Path(d)))

    def layout_now(self):
        from . import library
        return library.Layout(**{k: self.edits[k].text() for k, _ in self.PATTERN_FIELDS})

    def update_preview(self):
        from . import library
        try:
            lines = library.preview(self.layout_now(), tr("Event name"))
        except Exception:
            lines = []
        self.preview.setText("\n".join(lines) + (("\n" + self.found) if self.found else ""))

    def detect(self):
        """Fills the pattern from the folders already under the pictures root."""
        from . import library
        root = self.edits["pictures_root"].text().strip()
        if not root or not Path(root).is_dir():
            return None
        d = library.detect(root, i18n.language())
        for key, _ in self.PATTERN_FIELDS:
            self.edits[key].setText(getattr(d.layout, key))
        self.found = ntr("{n} album folder found, {m} read with this pattern.",
                         "{n} album folders found, {m} read with this pattern.", d.albums).format(n=d.albums, m=d.matched)
        self.update_preview()
        return d

    def move_data(self):
        from . import tools
        dlg = DataFolderDialog(self, tools.app_data())
        if dlg.exec() != QDialog.Accepted:
            return
        self.win.close_databases()
        try:
            tools.move_data_folder(dlg.folder())
        except OSError as e:
            QMessageBox.warning(self, tr("Data folder"), str(e))
        self.retranslate()

    def retranslate(self):
        from . import tools
        for key, label in (("pictures_root", N_("Pictures root")), ("screenshots_folder", N_("Screenshots folder")),
                           ("memes_folder", N_("Memes folder")), ("data_folder", N_("Data folder"))):
            self.names[key].setText(tr(label))
        for key, label in self.PATTERN_FIELDS:
            self.names[key].setText(tr(label))
        for b in (self.root_pick, self.shots_pick, self.memes_pick):
            b.setText(tr("Choose…"))
        self.detect_button.setText(tr("Detect from my folders"))
        self.data_move.setText(tr("Move…"))
        here = tools.app_data()
        service = tools.cloud_service(here)
        self.data_label.setText(str(here) + ("  " + tr("(synced by {service})").format(service=service) if service else ""))
        self.variables.setText(tr("Variables: {YYYY} {MM} {DD} for the first day, {YYYY2} {MM2} {DD2} for the last day, "
                                  "{range} for the dates and {name} for the event. Everything else is your own text."))
        self.update_preview()

    def save(self, s):
        s["pictures_root"] = self.edits["pictures_root"].text().strip()
        s["layout"] = self.layout_now().as_dict()
        s["screenshots_folder"] = self.edits["screenshots_folder"].text().strip()
        s["memes_folder"] = self.edits["memes_folder"].text().strip()


class SettingsPage(QWidget):
    """Language, the library (pictures root, album folder pattern, screenshots and memes folders,
    data folder), then the AI for places: which one, which model, the keys (kept in Windows
    Credential Manager). The look and the language change at once; the rest when Save is pressed."""

    def __init__(self, win):
        super().__init__()
        from PySide6.QtWidgets import QLineEdit
        from . import ai, keys
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("page")
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("title")
        lay.addWidget(self.title)
        look_card, look_grid = card_grid()
        self.look_name = field_name()
        self.look = Segments(theme.MODES, win.settings["theme"])
        self.look.setObjectName("segments")
        self.look.changed.connect(win.set_theme)
        look_grid.addWidget(self.look_name, 0, 0)
        look_grid.addWidget(self.look, 0, 1)
        lay.addWidget(look_card)
        self.library = LibraryCard(win)
        lay.addWidget(self.library)
        card, grid = card_grid()
        self.names = {}
        self.lang_box = QComboBox()
        self.lang_box.setObjectName("language")
        for code, name in i18n.LANGUAGES.items():
            self.lang_box.addItem(name, code)
        self.lang_box.setCurrentIndex(list(i18n.LANGUAGES).index(i18n.language()))
        rows = [("language", self.lang_box)]
        self.provider = QComboBox()
        self.provider.setObjectName("provider")
        for code, p in ai.PROVIDERS.items():
            self.provider.addItem(p["label"], code)
        self.provider.setCurrentIndex(list(ai.PROVIDERS).index(win.settings["place_ai"]))
        rows.append(("provider", self.provider))
        from . import photosui
        self.scorer = QComboBox()
        self.scorer.setObjectName("scorer")
        for code in photosui.ENGINE_NAMES:
            self.scorer.addItem("", code)
        self.scorer.setCurrentIndex(list(photosui.ENGINE_NAMES).index(win.settings["score_ai"]))
        rows.append(("scorer", self.scorer))
        self.models, self.keys = {}, {}
        for code, p in ai.PROVIDERS.items():
            box = QComboBox()
            box.setObjectName(f"model_{code}")
            for m in p["models"]:
                box.addItem(m, m)
            box.setCurrentIndex(list(p["models"]).index(win.settings[f"{code}_model"])
                                if win.settings[f"{code}_model"] in p["models"] else 0)
            self.models[code] = box
            rows.append((f"model_{code}", box))
            k = QLineEdit(keys.get(code))
            k.setObjectName(f"key_{code}")
            k.setEchoMode(QLineEdit.Password)
            self.keys[code] = k
            rows.append((f"key_{code}", k))
        for r, (name, widget) in enumerate(rows):
            self.names[name] = field_name()
            grid.addWidget(self.names[name], r, 0)
            grid.addWidget(widget, r, 1)
        lay.addWidget(card)
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch(1)
        self.coffee = QPushButton()
        self.coffee.setObjectName("coffee")
        self.coffee.clicked.connect(self.open_kofi)
        self.save_button = QPushButton()
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save)
        row.addWidget(self.save_button)
        lay.addLayout(row)
        card, grid = card_grid()
        self.coffee_text = QLabel()
        self.coffee_text.setWordWrap(True)
        self.coffee_text.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.coffee_text.linkActivated.connect(lambda _url: self.open_kofi())
        grid.addWidget(self.coffee_text, 0, 0)
        grid.addWidget(self.coffee, 0, 1)
        self.known_text = QLabel()
        self.known_text.setWordWrap(True)
        self.known_button = QPushButton()
        self.known_button.clicked.connect(lambda: win.go(win.KNOWN))
        grid.addWidget(self.known_text, 2, 0)
        grid.addWidget(self.known_button, 2, 1)
        self.log_text = QLabel()
        self.log_text.setWordWrap(True)
        self.log_button = QPushButton()
        self.log_button.setObjectName("open_log")
        self.log_button.clicked.connect(lambda: errors.open_folder())
        grid.addWidget(self.log_text, 1, 0)
        grid.addWidget(self.log_button, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 0)
        lay.addWidget(card)
        lay.addStretch(1)

    def open_kofi(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(config.KOFI_URL))

    def retranslate(self):
        from . import ai
        self.title.setText(tr("Settings"))
        self.names["language"].setText(tr("Language"))
        self.names["provider"].setText(tr("AI for places"))
        from . import photosui
        self.look_name.setText(tr("Appearance"))
        self.look.set_texts([tr("Auto"), tr("Light"), tr("Dark")])
        self.look.setToolTip(tr("Auto follows Windows."))
        self.names["scorer"].setText(tr("AI for keywords and scores"))
        for i, name in enumerate(photosui.ENGINE_NAMES.values()):
            self.scorer.setItemText(i, tr(name))
        for code, p in ai.PROVIDERS.items():
            self.names[f"model_{code}"].setText(tr("{ai} model").format(ai=p["label"]))
            self.names[f"key_{code}"].setText(tr("{ai} key").format(ai=p["label"]))
            box = self.models[code]
            for i in range(box.count()):
                m = box.itemData(i)
                pr = ai.price(code, m)
                box.setItemText(i, tr("{model}: ${inp} in, ${out} out per million tokens").format(
                    model=m, inp=f"{pr['input']:.2f}", out=f"{pr['output']:.2f}"))
        self.note.setText(tr("Prices checked on {date}. Keys are kept in Windows Credential Manager. "
                             "Before a photo leaves this computer to find a place, every face on it is covered. Photos sent "
                             "for keywords and a score keep their faces visible.")
                          .format(date=ai.PRICES_CHECKED))
        self.save_button.setText(tr("Save"))
        self.coffee.setText("☕  " + tr("Buy me a coffee"))
        self.coffee.setToolTip(tr("Open in your browser"))
        self.log_text.setText(tr("Something went wrong? The error log says what ShotTag was doing. It stays on this "
                                 "computer and names your files, so look before you share it."))
        self.log_button.setText(tr("Open the log folder"))
        self.known_text.setText(tr("The people you named, and the faces ShotTag takes for them."))
        self.known_button.setText(tr("Manage known faces"))
        self.coffee_text.setText(tr("Sponsor this project: {link}").format(
            link=f'<a href="{config.KOFI_URL}">{config.KOFI_URL.split("//")[1]}</a>'))
        self.library.retranslate()

    def save(self):
        from . import keys
        s = self.win.settings
        self.library.save(s)
        s["place_ai"] = self.provider.currentData()
        s["score_ai"] = self.scorer.currentData()
        for code, box in self.models.items():
            s[f"{code}_model"] = box.currentData()
            keys.set(code, self.keys[code].text())
        settings.save(s)
        self.win.retranslate()


class JournalPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.table = QTableWidget()
        self.table.setObjectName("batches")
        theme.table_look(self.table)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.undo_button = QPushButton()
        self.undo_button.setObjectName("undo")
        self.undo_button.clicked.connect(self.undo)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        lay.addWidget(self.title)
        lay.addWidget(self.hint)
        card, grid = card_grid()
        self.mode_name = field_name()
        self.mode_box = QComboBox()
        self.mode_box.setObjectName("mode")
        self.mode_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mode_box.setMinimumContentsLength(20)         # a long text must not widen the window
        self.mode_box.currentIndexChanged.connect(win.mode_changed)
        grid.addWidget(self.mode_name, 0, 0)
        grid.addWidget(self.mode_box, 0, 1)
        lay.addWidget(card)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.undo_button, 0, Qt.AlignLeft)
        self.retranslate()

    def retranslate(self):
        self.title.setText(tr("Journal and undo"))
        self.hint.setText(tr("Every write is listed here with the old values. Undo puts the files of a batch back "
                             "exactly as they were, checked by hash."))
        self.mode_name.setText(tr("Where to write"))
        self.mode_box.blockSignals(True)
        self.mode_box.clear()
        for code, text in MODES:
            self.mode_box.addItem(tr(text), code)
        self.mode_box.setCurrentIndex([m for m, _ in MODES].index(self.win.settings["mode"]))
        self.mode_box.blockSignals(False)
        self.undo_button.setText(tr("Undo this batch"))
        self.reload()

    def reload(self):
        j = self.win.journal()
        rows = [(b, "main") for b in j.batches()]
        # Batches known only to the journal copy beside the photos (the journal on C: was lost or reset)
        copy = self.win.folder_journal()
        if copy:
            mine = {b["uid"] for b, _ in rows}
            rows += [(b, "copy") for b in copy.batches() if b["uid"] not in mine]
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([tr("Batch"), tr("When"), tr("Where"), tr("Files written"), tr("Undone")])
        self.table.setRowCount(len(rows))
        for r, (b, source) in enumerate(rows):
            mode = tr(dict(MODES + BATCH_KINDS).get(b["mode"], b["mode"]))
            if source == "copy":
                mode += "  " + tr("(from the journal copy beside the photos)")
            for c, v in enumerate([str(b["id"]), b["started"].replace("T", " "), mode, str(b["written"]),
                                   (b["undone"] or "").replace("T", " ")]):
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, (source, b["id"]))
                self.table.setItem(r, c, it)
        self.table.resizeColumnsToContents()

    def undo(self):
        it = self.table.currentItem()
        if not it:
            return
        source, batch = it.data(Qt.UserRole)
        if QMessageBox.question(self, tr("Undo"), tr("Put back every file of batch {n} as it was before?").format(n=batch)) \
                != QMessageBox.Yes:
            return
        j = self.win.journal() if source == "main" else self.win.folder_journal()
        mode = next((b["mode"] for b in j.batches() if b["id"] == batch), "")
        if mode == "delete":
            QMessageBox.information(self, tr("Undo"), tr("These files are in the Recycle Bin: put them back from there."))
            return
        from . import moves
        results = moves.undo(batch, j) if mode == "move" else writer.undo(batch, j)
        ok = sum(m == "Restored." for _, m in results)
        bad = [f"{Path(p).name}: {tr(m)}" for p, m in results if m != "Restored."]
        msg = ntr("{n} file restored.", "{n} files restored.", ok).format(n=ok)
        if bad:
            msg += "\n\n" + "\n".join(bad[:20])
        QMessageBox.information(self, tr("Undo"), msg)
        self.reload()


class DryRunDialog(QDialog):
    """What would be written, file by file. Nothing is written before Write is pressed."""

    def __init__(self, parent, plans, mode):
        super().__init__(parent)
        self.setWindowTitle(tr("Check before writing"))
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        head = QLabel(tr("Check before writing"))
        head.setObjectName("title")
        lay.addWidget(head)
        possible = [p for p in plans if p.possible]
        text = ntr("{n} file will be changed.", "{n} files will be changed.", len(possible)).format(n=len(possible))
        impossible = len(plans) - len(possible)
        if impossible:
            text += " " + ntr("{n} file cannot hold these values and will be left alone.",
                              "{n} files cannot hold these values and will be left alone.", impossible).format(n=impossible)
        text += "\n" + tr(dict(MODES)[mode])
        lab = QLabel(text)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        t = QTableWidget(sum(len(p.changes) for p in plans) or 0, 4)
        t.setObjectName("dryrun")
        theme.table_look(t)
        t.horizontalHeader().setStretchLastSection(True)
        t.setHorizontalHeaderLabels([tr("File"), tr("Now"), tr("Proposed"), tr("State")])
        r = 0
        for p in plans:
            for f, old, new in p.changes:
                vals = [p.path.name, show_value(f, old), show_value(f, new),
                        tr("Ready") if p.possible else tr(p.message).format(**p.message_args)]
                for c, v in enumerate(vals):
                    t.setItem(r, c, QTableWidgetItem(v))
                r += 1
        t.resizeColumnsToContents()
        lay.addWidget(t)
        box = QDialogButtonBox()
        self.write_button = box.addButton(ntr("Write {n} file", "Write {n} files", len(possible)).format(n=len(possible)),
                                          QDialogButtonBox.AcceptRole)
        self.write_button.setObjectName("primary")
        self.write_button.setEnabled(bool(possible))
        box.addButton(QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.resize(900, 560)


STEPS = (N_("Find photos"), N_("Dates"), N_("Places"), N_("People"), N_("Photos"), N_("Journal and undo"))
CHOICES = (
    ("sort", N_("Sort my pictures"),
     N_("From your phone's or camera's folder to albums: ShotTag groups the pictures into events, proposes a folder "
        "for each following your pattern, and sets screenshots, memes and poor pictures aside.")),
    ("metadata", N_("Improve metadata"),
     N_("Keywords, scores, favourites, dates, places and people, written into the files of a folder you choose after "
        "you check them.")),
)


class ChoiceCard(QFrame):
    """A big choice on the start page: a card with a title and a line of text, clickable."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("choice")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(4)
        self.head = QLabel()
        self.head.setObjectName("choiceTitle")
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setObjectName("choiceText")
        lay.addWidget(self.head)
        lay.addWidget(self.text)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(ev)


class ReadPage(QWidget):
    """Stage 1: choose the folder, see what was read, folder by folder."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        lay.addWidget(self.title)
        lay.addWidget(self.hint)
        row = QHBoxLayout()
        self.choose_button = QPushButton()
        self.choose_button.setObjectName("primary")
        self.choose_button.clicked.connect(win.choose_folder)
        self.folder_label = QLabel()
        self.folder_label.setObjectName("hint")
        row.addWidget(self.choose_button)
        row.addWidget(self.folder_label, 1)
        lay.addLayout(row)
        self.unread = QWidget()
        line = QHBoxLayout(self.unread)
        line.setContentsMargins(0, 0, 0, 0)
        self.unread_text = QLabel()
        self.unread_text.setObjectName("warning")
        self.unread_text.setWordWrap(True)
        self.unread_button = QPushButton()
        self.unread_button.clicked.connect(self.show_unread)
        line.addWidget(self.unread_text, 1)
        line.addWidget(self.unread_button)
        lay.addWidget(self.unread)
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("folders")
        theme.table_look(self.table)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)

    def retranslate(self):
        self.title.setText(tr("Find your photos and videos"))
        self.hint.setText(tr("Pick a folder. ShotTag reads it and every folder inside it, photos first, and proposes "
                             "dates, places and people. The Photos page adds keywords, scores and marks. Nothing is "
                             "changed yet."))
        self.choose_button.setText(tr("Choose folder…"))
        self.folder_label.setText(str(self.win.root) if self.win.root else tr("No folder chosen"))
        self.unread_button.setText(tr("Which ones?"))
        self.table.setHorizontalHeaderLabels([tr("Folder"), tr("Photos"), tr("Videos"), tr("To review")])
        for c in range(1, 4):
            self.table.horizontalHeaderItem(c).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.reload()

    def unread_list(self):
        return "\n".join(sorted(self.win.unread))

    def show_unread(self):
        box = QMessageBox(QMessageBox.Information, config.APP, self.unread_text.text(), QMessageBox.Close, self)
        box.setInformativeText(tr("Reading the folder again is often enough. The error log has the details."))
        box.setDetailedText(self.unread_list())
        box.exec()

    def reload(self):
        win = self.win
        self.unread.setVisible(bool(win.unread))
        self.unread_text.setText(unread_text(len(win.unread)))
        rows = {}
        for i in win.items:
            r = rows.setdefault(str(Path(i.path).parent), [0, 0, 0])
            r[0 if i.kind == "photo" else 1] += 1
        for p in win.proposals:
            folder = str(Path(p.path).parent)
            if p.status == "pending" and folder in rows:
                rows[folder][2] += 1
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for r, (folder, counts) in enumerate(sorted(rows.items())):
            name = folder
            if win.root:
                try:
                    name = str(Path(folder).relative_to(win.root)) or Path(folder).name
                except ValueError:
                    pass
            it = QTableWidgetItem("." if name == "." else name)
            it.setToolTip(folder)
            self.table.setItem(r, 0, it)
            for c, n in enumerate(counts, 1):
                it = QTableWidgetItem(str(n))
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, it)


class MainWindow(QMainWindow):
    READ, PHOTOS, JOURNAL, SETTINGS, WELCOME, SORT, SEARCH, KNOWN = 0, 4, 5, 6, 7, 8, 16, 17     # SORT: the first of the eight sorting pages
    ORDER = (READ, PHOTOS, 1, 2, 3, JOURNAL)                                          # the pages as the menu lists them

    def __init__(self):
        super().__init__()
        self.settings = settings.load()
        i18n.set_language(self.settings["language"])
        self.items, self.proposals = [], []
        self.root = None
        self.unread = {}                    # files ExifTool could not read, with its error
        self._journal = None
        self.et = exif.ExifTool()
        self.et.idle = lambda: Busy.now and QApplication.processEvents()     # behind the mask only Stop answers
        self.stage = 0
        self.workflow = "metadata"
        self.sort_flow = None
        app = QApplication.instance()
        theme.apply_theme(app, self.settings["theme"])
        app.styleHints().colorSchemeChanged.connect(self.follow_windows)
        self.setStyleSheet(theme.stylesheet())

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(260)
        outer = QVBoxLayout(rail)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()                 # a low window can still reach every page
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("railInner")
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        rv = QVBoxLayout(inner)
        rv.setContentsMargins(12, 14, 12, 12)
        rv.setSpacing(1)
        self.brand = QPushButton(f"ORB > {config.APP}")
        self.brand.setObjectName("brand")
        self.brand.setCursor(Qt.PointingHandCursor)
        self.brand.setFocusPolicy(Qt.TabFocus)
        self.brand.clicked.connect(lambda: self.go(self.WELCOME))
        rv.addWidget(self.brand)
        from PySide6.QtWidgets import QLineEdit
        self.search_box = QLineEdit()
        self.search_box.setObjectName("search_box")
        self.search_box.returnPressed.connect(lambda: self.run_search(self.search_box.text()))
        rv.addSpacing(6)
        rv.addWidget(self.search_box)
        from .sortui import SORT_STEPS
        from .photosui import SECTIONS
        self.nav = []

        def item(icon, index, sub=False, section=None):
            n = NavItem(icon, index, sub)
            n.section = section
            n.clicked.connect(lambda: self.open_section(section) if index == self.PHOTOS else self.go(index))
            self.nav.append(n)
            return n
        self.nav_groups = [
            NavGroup([item("folder", self.READ), item("photo", self.PHOTOS)] +
                     [item(None, self.PHOTOS, True, key) for key in SECTIONS]),
            NavGroup([item("date", 1), item("place", 2), item("people", 3)]),
            NavGroup([item("album", self.SORT)] + [item(None, self.SORT + n, True) for n in range(1, len(SORT_STEPS))] +
                     [item("journal", self.JOURNAL)])]
        for g in self.nav_groups:
            rv.addWidget(g)
        rv.addStretch(1)
        self.coffee_row = NavItem("coffee")         # a link, not a page: it stays out of self.nav
        self.coffee_row.clicked.connect(lambda: self.settings_page.open_kofi())
        rv.addWidget(self.coffee_row)
        self.settings_button = item("settings", self.SETTINGS)
        rv.addWidget(self.settings_button)
        lay.addWidget(rail)

        right = QWidget()
        right.setObjectName("page")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(24, 20, 24, 20)
        rl.setSpacing(10)
        self.stack = QStackedWidget()
        rl.addWidget(self.stack, 1)
        self.footer = QFrame()
        self.footer.setObjectName("footer")
        bottom = QHBoxLayout(self.footer)
        bottom.setContentsMargins(0, 10, 0, 0)
        self.status = QLabel()
        self.status.setObjectName("hint")
        self.write_button = QPushButton()
        self.write_button.setObjectName("primary")
        self.write_button.clicked.connect(self.write_accepted)
        QShortcut(QKeySequence("Ctrl+S"), self, self.write_accepted)
        self.next_button = QPushButton()
        self.next_button.setObjectName("next")
        self.next_button.clicked.connect(lambda: self.go(self.after()))
        self.approve_all_button = QPushButton()
        self.approve_all_button.setObjectName("approve_all")
        self.approve_all_button.clicked.connect(lambda: self.pages[self.PHOTOS - 1].approve_all())
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.next_button)
        bottom.addWidget(self.approve_all_button)
        bottom.addWidget(self.write_button)
        rl.addWidget(self.footer)
        lay.addWidget(right, 1)
        self.setCentralWidget(root)

        self.read_page = ReadPage(self)
        self.choose_button, self.folder_label = self.read_page.choose_button, self.read_page.folder_label
        self.stack.addWidget(self.read_page)
        self.pages = []
        self._face_model = self._face_index = None
        self.face_pictures = {}
        self._tagger = self._search_index = None
        from .photosui import PhotosPage
        for title, fields, grouping in PAGES:
            cls = PhotosPage if P.SCORE in fields else PeoplePage if grouping == "person" else \
                PlacesPage if P.GPS in fields else ReviewPage
            pg = cls(self, fields, grouping, title)
            self.pages.append(pg)
            self.stack.addWidget(pg)
        self.journal_page = JournalPage(self)
        self.mode_box = self.journal_page.mode_box
        self.stack.addWidget(self.journal_page)
        self.settings_page = SettingsPage(self)
        self.lang_box = self.settings_page.lang_box
        self.lang_box.currentIndexChanged.connect(self.language_changed)
        self.stack.addWidget(self.settings_page)
        self.welcome_page = self._page_welcome()
        self.stack.addWidget(self.welcome_page)
        from . import sortui
        self.sort_pages = [sortui.SourcePage(self), sortui.AlbumsPage(self)] + \
                          [sortui.SuggestionsPage(self, k) for k in sortui.SUGGESTION_TABS] + [
                           sortui.MovePage(self)]
        for pg in self.sort_pages:
            self.stack.addWidget(pg)
        self.search_page = SearchPage(self)
        self.stack.addWidget(self.search_page)
        self.known_page = KnownFacesPage(self)
        self.stack.addWidget(self.known_page)
        self.retranslate()
        self.resize(1320, 800)
        self.go(self.WELCOME)

    def base(self):
        """The stack index of the current workflow's first step."""
        return self.SORT if self.workflow == "sort" else self.READ

    def step_names(self):
        from .sortui import SORT_STEPS
        return SORT_STEPS if self.workflow == "sort" else STEPS

    def after(self):
        """The page that follows the one you are on, or None on the last."""
        if self.workflow == "sort":
            return self.SORT + self.stage + 1 if self.stage + 1 < len(self.sort_pages) else None
        k = self.ORDER.index(self.stage) + 1
        return self.ORDER[k] if k < len(self.ORDER) else None

    def _page_welcome(self):
        """The start page: what do you want to do?"""
        p = QWidget()
        v = QVBoxLayout(p)
        v.setContentsMargins(36, 10, 36, 10)
        v.addStretch(1)
        self.welcome_title = QLabel()
        self.welcome_title.setObjectName("welcome")
        self.welcome_title.setAlignment(Qt.AlignCenter)
        v.addWidget(self.welcome_title)
        self.welcome_head = QLabel()
        self.welcome_head.setObjectName("big")
        self.welcome_head.setAlignment(Qt.AlignCenter)
        v.addWidget(self.welcome_head)
        v.addSpacing(18)
        self.choice_buttons = {}
        for n, (key, _name, _text) in enumerate(CHOICES):
            b = ChoiceCard()
            b.clicked.connect(lambda k=key: self.choose_workflow(k))
            self.choice_buttons[key] = b
            v.addWidget(b)
        v.addStretch(1)
        return p

    def choose_workflow(self, key):
        self.go(self.SORT if key == "sort" else self.READ)

    # --- stages
    def go(self, i):
        """Shows page i: the metadata steps, Settings, the start page, the sorting steps, search
        (the numbers above). The left pane shows the steps of the workflow you are in."""
        self.stack.setCurrentIndex(i)
        if i != self.PHOTOS:
            self.pages[self.PHOTOS - 1].set_section(None)
        if 0 <= i < len(STEPS) or self.SORT <= i < self.SORT + len(self.sort_pages):
            self.workflow = "sort" if i >= self.SORT else "metadata"
            self.stage = i - self.base()
        self.footer.setVisible(i not in (self.SETTINGS, self.WELCOME, self.SEARCH, self.KNOWN))
        self.write_button.setVisible(self.workflow == "metadata")
        self.approve_all_button.setVisible(i == self.PHOTOS)
        following = self.after()
        self.next_button.setVisible(following is not None and i != self.PHOTOS)
        if following is not None:
            nxt = tr(self.step_names()[following - self.base()])
            self.next_button.setText(tr("Next: {page}  →").format(page=nxt.lower() if following != self.JOURNAL else nxt))
        if i == self.JOURNAL:
            self.journal_page.reload()
        if 1 <= i <= len(self.pages):      # a review step: groups with nothing left to review leave its list
            self.pages[i - 1].reload()
        if self.SORT <= i < self.SORT + len(self.sort_pages):
            self.sort_pages[i - self.SORT].reload()
            self.update_sort_status()
        self.mark_steps()

    def open_section(self, key):
        """The Photos page, on all photos (None) or on one of its sections."""
        self.go(self.PHOTOS)
        self.pages[self.PHOTOS - 1].set_section(key)
        self.mark_steps()

    @property
    def busy(self):
        """The mask on screen while something long runs, or None."""
        return Busy.now

    def mark_steps(self):
        """The menu: the open page is lit; each says how much waits there, or has its tick when done.
        The sorting steps show while you sort."""
        current = self.stack.currentIndex()
        flow = self.sort_flow
        photos = self.pages[self.PHOTOS - 1]
        counts = photos.counts()
        for n in self.nav:
            i, waiting, done = n.index, 0, False
            if n.section:
                n.setVisible(bool(photos._items))
                n.show_state(i == current and photos.section == n.section, str(counts[n.section] or ""))
                continue
            if n.sub:
                n.setVisible(self.workflow == "sort")
            if i == self.PHOTOS:
                page = self.pages[i - 1]
                waiting = sum(page.state(p) in ("pending", "failed") for p in page._props)
                done = not waiting and any(page.state(p) in ("accepted", "written") for p in page._props)
            elif 1 <= i <= len(self.pages):
                mine = self.pages[i - 1].mine()
                waiting = sum(p.status == "pending" for p in mine)
                done = bool(mine) and not waiting
            elif i == self.SORT:
                done = bool(flow and flow.plan)
            elif self.SORT < i < self.SORT + len(self.sort_pages) - 1:
                done = bool(flow and flow.plan) and self.sort_pages[i - self.SORT].done()
            elif i == self.SORT + len(self.sort_pages) - 1:
                done = self.sort_pages[-1].done_run is not None
            n.show_state(i == (3 if current == self.KNOWN else current) and not (i == self.PHOTOS and photos.section),
                         str(waiting) if waiting else "✓" if done else "")

    def page_titles(self):
        """The steps of the current workflow, as shown."""
        return [tr(n) for n in self.step_names()]

    # --- the look
    def set_theme(self, mode):
        """Light, dark, or the same as Windows. Everything on screen changes at once."""
        self.settings["theme"] = mode
        settings.save(self.settings)
        self.apply_look()

    def apply_look(self):
        theme.apply_theme(QApplication.instance(), self.settings["theme"])
        self.setStyleSheet(theme.stylesheet())

    def follow_windows(self, *_):
        if self.settings["theme"] == "auto" and theme.resolve("auto") != theme.name():
            self.apply_look()

    # --- language and labels
    def retranslate(self):
        self.setWindowTitle(f"ORB > {config.APP} {config.VERSION}")
        from .photosui import SECTIONS
        from .sortui import SORT_STEPS
        self.coffee_row.setText(tr("Buy me a coffee"))
        for g, name in zip(self.nav_groups, (tr("My photos"), tr("Complete"), tr("Organise"))):
            g.set_title(name)
        names = {self.READ: tr("Folder"), self.SORT: tr("Sort into albums"), self.JOURNAL: tr("Journal"),
                 self.SETTINGS: tr("Settings"), **{n: tr(PAGES[n - 1][0]) for n in range(1, len(PAGES) + 1)},
                 **{self.SORT + n: tr(SORT_STEPS[n]) for n in range(1, len(SORT_STEPS))}}
        for n in self.nav:
            n.setText(tr(SECTIONS[n.section]) if n.section else names[n.index])
        self.brand.setToolTip(tr("Start page"))
        self.approve_all_button.setText(tr("Approve all"))
        self.search_box.setPlaceholderText(tr("Search…"))
        if hasattr(self, "search_page"):
            self.search_page.retranslate()
            self.known_page.retranslate()
        self.read_page.retranslate()
        for pg in self.pages:
            pg.retranslate()
        self.journal_page.retranslate()
        self.settings_page.retranslate()
        self.welcome_title.setText(tr("Welcome to {app}").format(app=config.APP))
        self.welcome_head.setText(tr("What do you want to do?"))
        for n, (key, name, text) in enumerate(CHOICES):
            self.choice_buttons[key].head.setText(f"{n + 1}   {tr(name)}")
            self.choice_buttons[key].text.setText(tr(text))
        for pg in getattr(self, "sort_pages", []):
            pg.retranslate()
        self.update_write_button()
        if hasattr(self, "sort_pages"):
            self.go(self.stack.currentIndex())

    def language_changed(self):
        self.settings["language"] = i18n.set_language(self.lang_box.currentData())
        settings.save(self.settings)
        self.retranslate()

    def mode_changed(self):
        self.settings["mode"] = self.mode_box.currentData()
        settings.save(self.settings)

    def journal(self):
        if self._journal is None:
            self._journal = journal_mod.Journal()
        return self._journal

    # --- Sort my pictures
    @closes_busy
    def start_sorting(self, folder, show_progress=True):
        """Reads the folder to sort and proposes albums. Nothing is moved."""
        from . import library, sortflow
        root = self.settings.get("pictures_root") or ""
        if not root:
            QMessageBox.warning(self, tr("Sort my pictures"),
                                tr("Set your pictures root in Settings first: albums are created there."))
            return None
        layout = library.Layout.from_dict(self.settings.get("layout") or {}) or library.detect(root, i18n.language()).layout
        flow = sortflow.Flow(folder, root, layout, et=self.et)
        flow.screenshots_folder = self.settings.get("screenshots_folder") or None
        flow.memes_folder = self.settings.get("memes_folder") or None
        dlg = None
        if show_progress:
            dlg = Busy(tr("Reading your photos and videos…"), tr("Stop"), 0, 0, self)
            dlg.show()

        def progress(done, total):
            if dlg:
                dlg.setMaximum(total)
                dlg.setValue(done)
            QApplication.processEvents()
        try:
            model = self.tagger()             # memes and pictures with no value need the local image model
        except Exception:
            model = None
        flow.read(progress, (lambda: dlg.wasCanceled()) if dlg else (lambda: False), model)
        if dlg:
            dlg.close()
        self.sort_flow = flow
        self.sort_pages[-1].done_run = None
        for pg in self.sort_pages:
            pg.retranslate()
        self.go(self.SORT)
        return flow

    def sorting_pending(self):
        """Decisions still open: pictures to confirm in the albums you keep. Screenshots, memes and
        quality are suggestions: one you leave undecided stays where it is."""
        flow = self.sort_flow
        if not flow or not flow.plan:
            return 0
        return sum(e.include is None for ev in flow.plan.events if getattr(ev, "accepted", True) for e in ev.edge)

    def update_sort_status(self):
        flow = self.sort_flow
        if not flow or not flow.plan:
            self.status.setText("")
            return
        n = len(flow.plan.events)
        self.status.setText(ntr("{n} file read.", "{n} files read.", len(flow.items)).format(n=len(flow.items)) + "  " +
                            ntr("{n} album proposed.", "{n} albums proposed.", n).format(n=n) +
                            ("  " + unread_text(len(flow.unread)) if flow.unread else ""))

    def apply_sorting(self, confirm=None, confirm_delete=None):
        """The dry run of every move, then the moves, the album names, and the deletions."""
        from . import sortui, sortflow
        flow = self.sort_flow
        if not flow or not flow.plan or self.sorting_pending():
            return None
        planned = flow.moves_planned()
        dlg = sortui.MoveDryRun(self, planned, flow.delete)
        ok = confirm(dlg) if confirm else dlg.exec() == QDialog.Accepted
        if not ok:
            return None
        ask = confirm_delete or (lambda text: QMessageBox.question(self, tr("Delete"), text) == QMessageBox.Yes)
        done = flow.apply(self.journal(), self.settings["mode"], ask)
        page = self.sort_pages[-1]
        page.done_run = done
        moved = sum(r["status"] == "moved" for b in done.batches for r in self.journal().moves(b))
        failed = sum(r["status"] == "failed" for b in done.batches for r in self.journal().moves(b))
        text = ntr("{n} file moved.", "{n} files moved.", moved).format(n=moved)
        if failed:
            text += "  " + ntr("{n} file could not be moved and stayed where it was.",
                               "{n} files could not be moved and stayed where they were.", failed).format(n=failed)
        page.result.setText(text + "  " + tr("Every move can be undone from Journal and undo."))
        page.reload()
        self.mark_steps()
        self.journal_page.reload()
        return done

    def improve_sorted(self):
        """On to Improve metadata, with the album folders just filled."""
        page = self.sort_pages[-1]
        if page.done_run and page.done_run.folders:
            self.load_folder(page.done_run.folders)

    # --- Keywords and search
    def tagger(self):
        if self._tagger is None:
            from . import tagger
            self._tagger = tagger.Tagger()
        return self._tagger

    def search_index(self):
        if self._search_index is None:
            from . import index
            self._search_index = index.Index()
        return self._search_index

    @closes_busy
    def read_for_search(self, show_progress=True):
        """What is on each photo and the text inside it, for the search box, on this computer.
        Returns how many photos were read now."""
        if not self.items:
            return 0
        dlg = None
        if show_progress:      # shown at once: loading the image model alone takes a while
            dlg = Busy(tr("Loading the image model…"), tr("Stop"), 0, 0, self)
            dlg.show()
            QApplication.processEvents()
        model = self.tagger()
        if dlg:
            dlg.setLabelText(tr("Looking at your pictures…") if model.gpu else
                             tr("No usable NVIDIA graphics card was found, so pictures are read on the processor, much more slowly."))
            QApplication.processEvents()

        def progress(done, total):
            if dlg:
                dlg.setMaximum(total)
                dlg.setValue(done)
            QApplication.processEvents()
        found = self.search_index().update(self.items, model, progress, (lambda: dlg.wasCanceled()) if dlg else (lambda: False))
        if dlg:
            dlg.close()
        if self.search_page.query:
            self.run_search(self.search_page.query)
        return len(found)

    def run_search(self, query):
        query = (query or "").strip()
        if not query:
            return []
        try:
            model = self.tagger()
        except Exception:
            model = None                     # words still match without the model
        paths = self.search_index().search(query, model)
        self.search_page.show_results(query, paths)
        self.go(self.SEARCH)
        return paths

    def close_databases(self):
        """Before the data folder moves: nothing may hold its files open."""
        if getattr(self, "_answers", None):
            self._answers.close()
            self._answers = None
        for attr in ("_journal", "_face_index", "_folder_journal", "_search_index"):
            db = getattr(self, attr, None)
            if db is not None:
                db.close()
                setattr(self, attr, None)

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
        return self._face_index

    def update_people(self):
        """Face proposals again, after naming: earlier answers are kept."""
        from . import people
        before = {(p.path, p.person): p for p in self.proposals if p.field == P.REGIONS}
        new = []
        for p in people.propose(self.face_index(), self.items):
            old = before.get((p.path, p.person))
            new.append(old if old and old.status != "pending" else p)
        self.set_proposals([p for p in self.proposals if p.field != P.REGIONS] + new)

    def update_write_button(self):
        n = len({p.path for p in self.proposals if p.status == "accepted"})
        self.write_button.setText(ntr("Write {n} file…", "Write {n} files…", n).format(n=n) if n else tr("Write…"))
        self.write_button.setEnabled(n > 0)
        pending = sum(p.status == "pending" for p in self.proposals)
        self.status.setText(ntr("{n} file read.", "{n} files read.", len(self.items)).format(n=len(self.items)) + "  " +
                            ntr("{n} proposal to review.", "{n} proposals to review.", pending).format(n=pending))
        if hasattr(self, "welcome_page"):       # not while the window is still being built
            self.read_page.reload()
            self.mark_steps()

    # --- reading
    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choose the folder with your photos and videos"),
                                             self.settings.get("last_folder", ""))
        if d:
            self.settings["last_folder"] = d
            settings.save(self.settings)
            self.load_folder(d)

    @closes_busy
    def load_folder(self, folder, show_progress=True):
        """Reads a folder, or several album folders (after sorting), and proposes values."""
        folders = [Path(f) for f in folder] if isinstance(folder, (list, tuple)) else [Path(folder)]
        import os
        self.root = folders[0] if len(folders) == 1 else Path(os.path.commonpath([str(f) for f in folders]))
        self.folder_label.setText(str(self.root))
        self.items, self.unread = [], {}
        self.set_proposals([])              # nothing of the folder before, should this one fail
        dlg = None
        if show_progress:
            dlg = Busy(tr("Reading your photos and videos…"), tr("Stop"), 0, 0, self)
            dlg.show()                      # at once: listing a big folder takes a while before the count is known
            QApplication.processEvents()

        def progress(done, total):
            if dlg:
                dlg.setMaximum(total)
                dlg.setValue(done)
            QApplication.processEvents()

        stop = (lambda: dlg.wasCanceled()) if dlg else (lambda: False)
        if len(folders) == 1:
            self.items = scan.scan(self.root, progress, stop, et=self.et, unread=self.unread)
        else:
            # each album is read from its parent, so its own folder name still gives its date
            self.items = scan.scan_folders(folders, progress, stop, et=self.et, unread=self.unread)
        if dlg:
            dlg.setLabelText(tr("Looking for dates and places…"))
            dlg.setMaximum(0)
            QApplication.processEvents()
        photos = self.pages[self.PHOTOS - 1]
        photos.forget()
        answered = photos.remember(self.items)      # answers of the AI not written yet
        found = gather(self.items)
        for p in found:
            if p.field == P.FAVOURITE:         # Google Photos' favourites: a suggestion on the Photos page, no more
                photos.suggest(p.path, "Favourite")
        self.set_proposals([p for p in found if p.field != P.FAVOURITE] + answered)
        photos.offer_remembered()
        if dlg:
            dlg.close()
        self.go(0)      # the summary stays in front; Next goes to the dates

    def set_proposals(self, proposals):
        self.proposals = P.number(proposals)
        for pg in self.pages:
            pg.reload()
        self.update_write_button()

    # --- writing
    def write_accepted(self, confirm=None):
        acc = [p for p in self.proposals if p.status == "accepted"]
        if not acc:
            return None
        mode = self.settings["mode"]
        items = {str(i.path): i for i in self.items}
        plans = writer.plan(acc, items, mode)
        dlg = DryRunDialog(self, plans, mode)
        ok = confirm(dlg) if confirm else dlg.exec() == QDialog.Accepted
        if not ok:
            return None
        log.info("Writing %d files (%s)", len(plans), mode)
        prog = Busy(tr("Writing…"), tr("Stop"), 0, len(plans), self)
        prog.show()

        def progress(i, n):
            prog.setValue(i)
            QApplication.processEvents()

        size_of = lambda path: (items[str(path)].width, items[str(path)].height) if str(path) in items else (0, 0)
        try:
            batch = writer.apply(plans, self.journal(), self.et, self.root or "", progress, size_of, prog.wasCanceled)
        except Exception as e:              # a full disk, a lost drive: say so, never stay behind the mask
            log.exception("Writing stopped")
            self.status.setText(tr("Writing stopped: {error}").format(error=f"{type(e).__name__}: {e}"))
            return None
        finally:
            prog.close()
        left = [pl for pl in plans if pl.possible and not pl.message]           # stopped before their turn
        plans = [pl for pl in plans if pl.possible is False or pl.message]
        for pl in plans:
            for p in pl.proposals:
                p.result_args = pl.message_args
                if not pl.possible:
                    p.status, p.result = "failed", pl.message
            if not pl.message.startswith("Written"):
                log.warning("Not written: %s: %s %s", pl.path, pl.message, pl.message_args or "")
        for pg in self.pages:
            pg.update_counts()
        self.journal_page.reload()
        self._address_after_write(plans)
        done = sum(pl.message.startswith("Written") for pl in plans)
        log.info("Written: %d of %d", done, len(plans))
        text = ntr("{n} file written.", "{n} files written.", done).format(n=done)
        gone = [str(pl.path) for pl in plans if pl.gone]
        self.answers.drop(str(pl.path) for pl in plans if pl.message.startswith("Written"))
        failed = sum(not pl.message.startswith("Written") for pl in plans) - len(gone)
        if failed:
            text += "  " + ntr("{n} file not written: see the red State.", "{n} files not written: see the red State.",
                               failed).format(n=failed)
        if gone:
            text += "  " + ntr("{n} file was deleted or moved meanwhile: skipped.",
                               "{n} files were deleted or moved meanwhile: skipped.", len(gone)).format(n=len(gone))
            self.forget_files(gone)
        if left:
            text += "  " + ntr("Stopped: {n} file is still to write.", "Stopped: {n} files are still to write.",
                               len(left)).format(n=len(left))
        if getattr(self.journal(), "copy_error", None):
            text += "  " + tr("The journal copy beside the photos could not be saved: {error}").format(
                error=self.journal().copy_error)
        self.status.setText(text)
        return batch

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
            self.go(self.stage)

    # --- Photos
    @property
    def answers(self):
        from .answers import Answers
        if not getattr(self, "_answers", None):
            self._answers = Answers()
        return self._answers

    def forget_files(self, paths):
        """Files that are no longer there leave every page."""
        paths = set(paths)
        self.items = [i for i in self.items if str(i.path) not in paths]
        self.set_proposals([p for p in self.proposals if p.path not in paths])
        self.answers.drop(paths)
        self.mark_steps()

    def delete_files(self, paths, confirm):
        """Sends files to the Recycle Bin after confirm(text) says yes. Folders left empty go too, never
        the one you chose. Returns how many are gone, or None after a no."""
        from . import moves
        there = [p for p in paths if Path(p).exists()]
        if there:
            box = []

            def ask(text):
                if not confirm(text):
                    return False
                box.append(Busy(tr("Moving to the Recycle Bin…"), tr("Stop"), 0, len(there), self))
                box[0].show()
                return True

            def progress(n, _total):
                box[0].setValue(n)
                QApplication.processEvents()
            try:
                if moves.delete(there, self.journal(), ask, self.root or "", progress,
                                lambda: box[0].wasCanceled(), sidecars=True) is None:
                    return None
            finally:
                if box:
                    box[0].close()
        gone = [p for p in paths if not Path(p).exists()]
        for folder in {Path(p).parent for p in gone}:
            if self.root and folder != Path(self.root):
                try:
                    folder.rmdir()              # only ever an empty one
                except OSError:
                    pass
        self.forget_files(gone)
        self.journal_page.reload()
        text = ntr("{n} file in the Recycle Bin.", "{n} files in the Recycle Bin.", len(gone)).format(n=len(gone))
        if len(gone) < len(paths):
            text += "  " + ntr("{n} file could not be deleted.", "{n} files could not be deleted.",
                               len(paths) - len(gone)).format(n=len(paths) - len(gone))
        self.status.setText(text)
        return len(gone)

    def analyse_photos(self, confirm=None, transport=None, compare=None, choose=None, again=False):
        """Keywords, scores and suggested marks for the album chosen on the Photos page (photosui.run)."""
        from . import photosui
        return photosui.run(self, self.pages[self.PHOTOS - 1], confirm, transport, compare, choose, again)

    # --- AI for places
    @closes_busy
    def ask_ai(self, confirm=None, transport=None):
        """Photos with no position and no proposal for one: count, cost, the user's yes, then the
        question. Returns the number of new proposals, or None when nothing was sent."""
        from . import ai, keys
        proposed = {p.path for p in self.proposals if p.field == P.GPS and p.status != "rejected"}
        todo = [i for i in self.items if i.kind == "photo" and not i.gps and str(i.path) not in proposed]
        if not todo:
            QMessageBox.information(self, tr("Places"), tr("Every photo has a place or a proposal."))
            return None
        provider = self.settings["place_ai"]
        model = self.settings[f"{provider}_model"]
        key = keys.get(provider)
        label = ai.PROVIDERS[provider]["label"]
        if not key:
            QMessageBox.warning(self, tr("Places"), tr("Add your {ai} key in Settings first.").format(ai=label))
            return None
        est = ai.estimate(todo, provider, model)
        text = (ntr("Send {n} photo to {ai} ({model})?", "Send {n} photos to {ai} ({model})?", len(todo))
                .format(n=len(todo), ai=label, model=model) + "\n\n" +
                tr("Estimated cost: at most {usd} US dollars.").format(usd=f"{est.usd:.2f}") + "\n" +
                tr("Each photo is sent small, without its metadata, with every face covered by a grey box."))
        yes = confirm(text) if confirm else QMessageBox.question(self, tr("Places"), text) == QMessageBox.Yes
        if not yes:
            return None
        approval = ai.approve(est)
        dlg = Busy(tr("Asking {ai}…").format(ai=label), tr("Stop"), 0, len(todo), self)

        def progress(done, total):
            dlg.setValue(done)
            QApplication.processEvents()
        props, errors = ai.ask(todo, approval, key, self.face_model(), transport, progress, dlg.wasCanceled)
        dlg.close()
        self.last_ai_errors = errors
        self.set_proposals(self.proposals + props)
        return len(props)

    def closeEvent(self, e):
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
