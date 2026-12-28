"""The pages where you answer suggestions one by one: what is suggested in the middle, the photo and the buttons on the
right. Here Dates & places; the People pages (peopleui.py) stand on the same parts.

An answer is kept in the proposals until Apply changes. Nothing here writes to a photo."""
import datetime as dt
from pathlib import Path
from PySide6.QtCore import QLocale, QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QTextCharFormat
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCalendarWidget, QDateTimeEdit, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QScrollArea, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout,
                               QWidget)
from . import proposals as P, shortcuts, theme
from .photosui import FULL, Choice, Elided, Large, button, fill_with, load_pixmap
from .scan import parse_date
from .shell import count
from .theme import c
from .ui import result_text, why_text
from .widgets import ZoomPicture, draw_icon, font, rounded

SHOW = (("review", "To check"), ("accepted", "Accepted"), ("rejected", "Rejected"), ("all", "All"))
STATE = {"pending": "To check", "accepted": "Accepted", "rejected": "Rejected", "written": "Written", "failed": "Not written"}
OPEN = ("pending", "failed")
ROW = 84


class Loader(QObject):
    """Pictures for a list, read one at a time while the page keeps answering. The last ones asked for come first."""
    ready = Signal()

    def __init__(self, load, most):
        super().__init__()
        self.load, self.most, self.kept, self.wanted = load, most, {}, []
        self.timer = QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._one)

    def get(self, key):
        """The picture, or None while it loads."""
        if key not in self.kept:
            if key not in self.wanted:
                self.wanted.append(key)
                del self.wanted[:-200]                  # scrolled past: asked again when it is back on screen
            if not self.timer.isActive():
                self.timer.start()
            return None
        return self.kept[key]

    def _one(self):
        if not self.wanted:
            self.timer.stop()
            return
        key = self.wanted.pop()
        while len(self.kept) >= self.most:
            self.kept.pop(next(iter(self.kept)))
        try:
            self.kept[key] = self.load(key)
        except Exception:                               # a file that is gone or damaged: an empty place
            self.kept[key] = QPixmap()
        self.ready.emit()


class CellDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().grid.gridSize()            # the cells hold no text or icon of their own: without it nothing shows

    def paint(self, p, option, index):
        page = self.parent()
        n = index.data(Qt.UserRole)
        if n is None or n >= len(page.rows):
            return
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(4, 4, -4, -4)
        page.paint_cell(p, r, page.rows[n])
        if option.state & QStyle.State_Selected:
            rounded(p, r, 12, None, QPen(QColor(c("mark")), 3 if index == page.grid.currentIndex() else 2))
        p.restore()


class Cells(QListWidget):
    """The suggestions or the faces, one cell each. The page says how big a cell is and draws it."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("photos")
        self.setViewMode(QListWidget.IconMode)
        self.setMovement(QListWidget.Static)
        self.setResizeMode(QListWidget.Adjust)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setItemDelegate(CellDelegate(page))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def fit(self):
        self.setGridSize(self.page.cell_size(max(self.viewport().width() - 2, 60)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.ControlModifier and hasattr(self.page, "resize_faces"):
            self.page.resize_faces(1 if ev.angleDelta().y() > 0 else -1)
            ev.accept()
        else:
            super().wheelEvent(ev)

    def _menu(self, pos):
        if self.itemAt(pos):
            self.page.menu().exec(self.viewport().mapToGlobal(pos))


class Board(QWidget):
    """A list of rows with one on show beside it."""
    KEYS = ()

    def __init__(self, win):
        super().__init__()
        self.win, self.rows, self._on_show = win, [], None
        self.grid = Cells(self)
        self.picture = ZoomPicture(110, FULL + (self.large,))
        self.picture.setToolTip("Scroll to zoom, drag to move, double-click to see the whole photo. Space: full screen.")
        self.name = Elided("photoName")
        self.head, self.about = Elided("folderName"), QLabel()
        self.about.setObjectName("hint")
        self.about.setWordWrap(True)
        self.empty = QLabel()
        self.empty.setObjectName("empty_here")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.grid.currentItemChanged.connect(lambda *_: self.show_current())
        self.grid.itemSelectionChanged.connect(self.show_buttons)
        self.grid.itemDoubleClicked.connect(lambda _it: self.large())

    # --- the parts
    @staticmethod
    def beside(*parts):
        """Widgets side by side; None is the room left over."""
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for x in parts:
            lay.addStretch(1) if x is None else lay.addWidget(x, *((1,) if isinstance(x, Elided) else ()))
        return w

    def column(self, *parts):
        """The middle of the page. The list and what stands in for it take the room."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.rest = QWidget()                           # so that the button stands right under the sentence that explains it
        for x in parts:
            lay.addWidget(x, 1 if x is self.grid else 0)
        lay.addWidget(self.rest, 1)
        return w

    def panel(self, parts, buttons, picture=True):
        """The card on the right: the photo, what is said of it, the buttons at the bottom."""
        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setFixedWidth(280)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)
        if picture:
            lay.addWidget(self.picture)
        inner = QWidget()
        inner.setObjectName("clear")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 4, 0)
        il.setSpacing(6)
        for x in parts:
            if isinstance(x, QLabel) and not isinstance(x, Elided):
                x.setWordWrap(True)
            il.addWidget(x)
        il.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.setWidget(inner)
        scroll.viewport().setObjectName("clear")
        lay.addWidget(scroll, 1)
        for row in buttons:
            line = QHBoxLayout()
            line.setSpacing(6)
            for k, b in enumerate(row):
                line.addWidget(b, 1 if k == 0 else 0)
            lay.addLayout(line)
        return self.card

    def arrange(self, *columns):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        for w in columns:
            lay.addWidget(w, 0 if w.minimumWidth() == w.maximumWidth() else 1)
        shortcuts.install(self.KEYS, self, self.grid)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.picture.setFixedHeight(min(max(self.height() - 400, 150), 230))

    # --- the rows
    def fill(self, rows, keep=None, at=0):
        """keep: the row to stay on; else the one at that place."""
        self.rows = list(rows)
        had = QApplication.focusWidget() in (self, self.grid)
        self.grid.blockSignals(True)
        self.grid.clear()
        for n, row in enumerate(self.rows):
            it = QListWidgetItem()
            it.setData(Qt.UserRole, n)
            it.setData(Qt.AccessibleTextRole, self.said(row))
            self.grid.addItem(it)
        if self.rows:
            n = next((n for n, row in enumerate(self.rows) if keep is not None and row is keep), min(max(at, 0), len(self.rows) - 1))
            self.grid.setCurrentRow(n)
        self.grid.blockSignals(False)
        self.grid.fit()
        if self.rows:
            self.grid.scrollToItem(self.grid.currentItem())
        self.grid.setVisible(bool(self.rows))
        self.empty.setVisible(not self.rows)
        self.rest.setVisible(not self.rows)
        self.card.setVisible(bool(self.rows))
        if had:
            self.take_keys()
        self._on_show = None
        self.show_current()
        self.show_buttons()

    def take_keys(self):
        """The keys act here: on the list, or on the page when the list is empty and hidden."""
        (self.grid if self.rows else self).setFocus()

    def said(self, row):
        """The row in words, for a screen reader."""
        return ""

    def current(self):
        n = self.grid.currentRow()
        return self.rows[n] if 0 <= n < len(self.rows) else None

    def selected(self):
        return [self.rows[n] for n in sorted(i.row() for i in self.grid.selectedIndexes()) if n < len(self.rows)]

    def select(self, *rows):
        self.grid.clearSelection()
        at = [n for n, r in enumerate(self.rows) if any(r is x for x in rows)]
        if at:
            self.grid.setCurrentRow(at[0])
            for n in at:
                self.grid.item(n).setSelected(True)
            self.grid.scrollToItem(self.grid.item(at[0]))

    def step(self, n):
        if self.rows:
            self.select(self.rows[min(max(self.grid.currentRow() + n, 0), len(self.rows) - 1)])

    # --- the photo beside the list
    def path_of(self, row):
        return row.path

    def picture_at(self, side):
        """The photo on show, at most side pixels wide or high."""
        return load_pixmap(self.path_of(self.current()), side)

    def show_current(self):
        row = self.current()
        if row is None:
            return
        if row is not self._on_show:
            self._on_show, path = row, self.path_of(row)
            self.name.say(Path(path).name, path)
            if self.is_video(path):
                self.picture.show_picture(QPixmap(), "Video: no preview")
            else:
                self.picture.show_picture(self.picture_at(960), "This photo cannot be shown.", lambda: self.picture_at(6000))
        self.show_facts(row)

    def show_facts(self, row):
        pass

    def show_buttons(self):
        pass

    def is_video(self, path):
        it = self.win.item_at(path)
        return bool(it) and it.kind != "photo"

    def large(self):
        if self.current() is not None and not self.is_video(self.path_of(self.current())):
            Large(self).open()

    # --- questions, one method each so that they are asked in one way
    def say(self, text):
        self.win.status.setText(text)

    def ask(self, title, text):
        return QMessageBox.question(self.win, title, text) == QMessageBox.Yes

    def no_delete(self):
        """Delete marks photos for the Recycle Bin on Photos; here it does nothing, so no key means two things."""
        self.say("Delete does nothing on this page. Press R to reject the suggestion.")

    def menu(self):
        """The right-click menu: the same answers as the buttons."""
        m = QMenu(self)
        for b in self.answers():
            if b.isEnabled() and b.isVisibleTo(self):
                m.addAction(b.text().replace("&", "&&"), b.click)
        return m

    def answers(self):
        return []

    def buttons(self):
        """Every button of the page, for the checks of its layout."""
        from PySide6.QtWidgets import QPushButton
        return self.findChildren(QPushButton)


class Suggestions(Board):
    """Rows that are proposals: accept or reject the ones chosen, or all shown after a question with the count."""
    KEYS = shortcuts.REVIEW
    ONE = "suggestion"

    def __init__(self, win, fields):
        super().__init__(win)
        self.fields = fields
        self.show_box = Choice(SHOW)
        self.show_box.setAccessibleName("Show")
        self.show_box.changed.connect(lambda _v: self.refill())
        self.accept_button = button("Accept", self.accept, "primary", "A")
        self.reject_button = button("Reject", self.reject, "", "R")
        self.all_button = button("", self.accept_shown, "", "Shift+A")
        self.none_button = button("Reject all shown", self.reject_shown, "", "Shift+R")
        self.trouble = QLabel()
        self.trouble.setObjectName("warning")

    def mine(self):
        return [p for p in self.win.proposals if p.field in self.fields]

    def wanted(self, p):
        v = self.show_box.value()
        return v == "all" or (p.status in OPEN if v == "review" else p.status == v or v == "accepted" and p.status == "written")

    def refill(self):
        """The rows as the choices above the list say."""

    def reload(self):
        self.refill()

    def answers(self):
        return [self.accept_button, self.reject_button]

    # --- the answers
    def _set(self, props, status):
        props = [p for p in props if p.status != "written"]
        if props:
            self.win.remember(f"{status} {count(len(props), self.ONE)}", faces=self.about_faces())
        for p in props:
            self.answer(p, status)
            p.status, p.result = status, ""
        self.update_counts()
        return len(props)

    def about_faces(self):
        return False

    def answer(self, p, status):
        """What more an answer means."""

    def accept(self):
        self._decide("accepted")

    def reject(self):
        self._decide("rejected")

    def _decide(self, status):
        sel = self.selected()
        if sel:
            self._set(sel, status)
            self._go_on(sel[-1])

    def _go_on(self, last):
        """To the next one that waits, round the list; when none does, the page says what comes next."""
        k = next(n for n, r in enumerate(self.rows) if r is last) + 1
        nxt = next((r for r in self.rows[k:] + self.rows[:k] if r.status in OPEN), None)
        if nxt is not None:
            self.select(nxt)
        elif self.show_box.value() == "review":
            self.all_done()
        self.show_current()

    def all_done(self):
        self.refill()

    def accept_shown(self):
        self._all("accepted", "Accept")

    def reject_shown(self):
        self._all("rejected", "Reject")

    def _all(self, status, verb):
        todo = [p for p in self.rows if p.status in OPEN]
        if not todo:
            self.say("Nothing left to check here.")
        elif self.ask(verb, f"{verb} the {count(len(todo), self.ONE)} shown{self.whose()}? Your files change only when you apply the changes."):
            self._set(todo, status)
            self.all_done()

    def whose(self):
        return ""

    def next_to_check(self):
        k = self.grid.currentRow() + 1
        nxt = next((r for r in self.rows[k:] + self.rows[:k] if r.status in OPEN), None)
        self.select(nxt) if nxt is not None else self.say("Nothing left to check here.")

    def update_counts(self):
        self.grid.viewport().update()
        self.show_current()
        self.show_buttons()
        self.win.update_write_button()

    def show_buttons(self):
        n = sum(p.status in OPEN for p in self.rows)
        some = bool(self.rows)
        for b in (self.all_button, self.none_button):
            b.setVisible(some)
            b.setEnabled(n > 0)
        self.all_button.setText(f"Accept all {n:,} shown…" if n else "Accept all shown…")
        cur = self.current()
        self.accept_button.setEnabled(bool(cur) and cur.status not in ("accepted", "written"))
        self.reject_button.setEnabled(bool(cur) and cur.status not in ("rejected", "written"))

    def pill(self, p, status, right, y):
        """The answer already given, at the right of a cell. Returns its left side."""
        back, fore = theme.PILLS.get(status, theme.PILLS["pending"])
        text = STATE[status]
        p.setFont(font(self, 12, QFont.DemiBold))
        w = p.fontMetrics().horizontalAdvance(text) + 18
        r = QRectF(right - w, y, w, 22)
        rounded(p, r, 11, c(back))
        p.setPen(QColor(c(fore)))
        p.drawText(r, Qt.AlignCenter, text)
        return r.left()


def reason(p):
    """Why, and where the new date comes from when the reason alone does not say it."""
    text, folder = why_text(p), p.why_args.get("folder")
    if p.why in ("missing", "camera_default") and folder:
        text += " The new date comes from the file name." if p.why_args.get("by_name") else f" The new date comes from the folder “{folder}”."
    return text


def when(text):
    """12 May 2024, 14:05"""
    d = parse_date(text)
    return f"{d.day} {d:%B %Y, %H:%M}" if d else "No date"


class DateDialog(QDialog):
    def __init__(self, parent, now):
        super().__init__(parent)
        self.setStyleSheet(theme.stylesheet())
        self.setWindowTitle("Change the date")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        lay.addWidget(QLabel("When was it taken?"))
        self.box = QDateTimeEdit(now)
        self.box.setLocale(QLocale(QLocale.English, QLocale.UnitedKingdom))        # as the rest of the app, weeks from Monday
        self.box.setDisplayFormat("d MMMM yyyy  HH:mm")
        self.box.setCalendarPopup(True)
        self.box.setCalendarWidget(QCalendarWidget())
        month = self.box.calendarWidget()
        month.setLocale(self.box.locale())
        month.setMinimumWidth(340)                      # else Sunday is cut
        month.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)     # no week numbers
        for name, sign in (("prev", "‹"), ("next", "›")):                  # Qt's own arrows are black, also on dark
            arrow = month.findChild(QToolButton, f"qt_calendar_{name}month")
            arrow.setIcon(QIcon())
            arrow.setText(sign)
        plain = QTextCharFormat()
        plain.setForeground(QColor(c("text")))
        for day in (Qt.Saturday, Qt.Sunday):
            month.setWeekdayTextFormat(day, plain)      # red means danger here
        self.box.setMinimumWidth(260)
        lay.addWidget(self.box)
        ok = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok.button(QDialogButtonBox.Ok).setText("Use this date")
        ok.accepted.connect(self.accept)
        ok.rejected.connect(self.reject)
        lay.addWidget(ok)


class DetailsPage(Suggestions):
    """Dates, or places: what is missing or wrong, what is suggested instead, and why."""

    def __init__(self, win, fields):
        super().__init__(win, fields)
        self.dates = P.DATE in fields
        self.ONE = "date" if self.dates else "place"
        self.thumbs = Loader(lambda path: load_pixmap(path, 220), 600)
        self.thumbs.ready.connect(self.grid.viewport().update)
        self._towns = {}
        self.folder_box = Choice((("", "All folders"),))
        self.folder_box.setAccessibleName("Folder")
        self.folder_box.setSizeAdjustPolicy(Choice.AdjustToMinimumContentsLengthWithIcon)
        self.folder_box.setMinimumContentsLength(22)
        self.folder_box.changed.connect(lambda _v: self.refill())
        self.cloud_button = button("Scan with Cloud AI…", win.scan_photos, "",
                                   "Cloud AI can recognise where a photo was taken. You see the count and the cost first.")
        self.next_button = button("", lambda: win.go(self._next()[1]), "primary")
        self.now, self.new, self.why = QLabel(), QLabel(), QLabel()
        self.new.setObjectName("photoName")
        for x in (self.now, self.why):
            x.setObjectName("plain")
        titles = [QLabel(t) for t in ("Now", "New", "Why")]
        for t in titles:
            t.setObjectName("section")
        self.change_button = button("Change the date…", self.change_date)
        self.change_button.setVisible(self.dates)
        middle = self.column(self.beside(self.show_box, self.folder_box, None, self.cloud_button), self.grid, self.empty,
                             self.beside(self.next_button, None), self.beside(None, self.none_button, self.all_button))
        rows = [(self.accept_button, self.reject_button)] + ([(self.change_button,)] if self.dates else [])
        self.arrange(middle, self.panel((self.name, titles[0], self.now, titles[1], self.new, titles[2], self.why, self.trouble), rows))
        self.reload()

    # --- what a line says
    def line(self, p):
        old = when(p.old) if self.dates else "No place" if p.field == P.GPS else "No place name"
        return Path(p.path).name, f"{old}  →  {self.new_text(p)}", reason(p)

    def new_text(self, p):
        if p.field == P.DATE:
            return when(p.new)
        if p.field == P.PLACE:
            return ", ".join(x for x in (p.new.get("city"), p.new.get("state"), p.new.get("country")) if x)
        return p.why_args.get("place") or p.why_args.get("town") or f"Near {self.town(p.new)}"

    def town(self, gps):
        """The nearest town, looked up on this PC."""
        from . import geocode
        key = round(float(gps[0]), 2), round(float(gps[1]), 2)
        if key not in self._towns:
            gz = geocode.shared()
            t = gz.nearest(*key)
            self._towns[key] = f"{t.name}, {gz.country_name(t.country)}"
        return self._towns[key]

    def said(self, p):
        return ", ".join((*self.line(p), STATE[p.status]))

    def cell_size(self, wide):
        return QSize(wide, ROW)

    def paint_cell(self, p, r, prop):
        rounded(p, r, 12, c("card"))
        area = QRectF(r.x() + 7, r.y() + 7, 88, r.height() - 14)
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(area, 8, 8)
        p.setClipPath(shape)
        p.fillRect(area, QColor(c("track")))
        if self.is_video(prop.path):
            draw_icon(p, "video", QRectF(area.center().x() - 14, area.center().y() - 14, 28, 28), c("hint"))
        else:
            fill_with(p, area, self.thumbs.get(prop.path))
        p.restore()
        text = QRectF(area.right() + 12, r.y() + 7, r.right() - area.right() - 22, r.height() - 14)
        end = text.right() if prop.status == "pending" else self.pill(p, prop.status, text.right(), text.y()) - 8
        high = text.height() / 3
        for n, (t, px, weight, colour) in enumerate(zip(self.line(prop), (13, 14, 12), (QFont.Normal, QFont.DemiBold, QFont.Normal),
                                                        ("hint", "text", "hint"))):
            wide = (end if n == 0 else text.right()) - text.x()
            p.setFont(font(self, px, weight))
            p.setPen(QColor(c(colour)))
            p.drawText(QRectF(text.x(), text.y() + n * high, wide, high), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(t, Qt.ElideRight, int(wide)))

    # --- the list
    def refill(self):
        mine, cur, at = self.mine(), self.current(), self.grid.currentRow()
        self._folders(mine)
        folder = self.folder_box.value()
        rows = [p for p in mine if self.wanted(p) and folder in ("", p.group)]
        self.fill(rows, cur, at)
        self._say_empty(mine)
        photos = [i for i in self.win.items if i.kind == "photo"]
        self.cloud_button.setVisible(not self.dates and self.win.settings["score_ai"] != "local" and any(not i.gps for i in photos) and
                                     self.win.cloud_seen() < len(photos))

    def _folders(self, mine):
        """The folders with something to answer, each with how much is left."""
        left = {}
        for p in mine:
            left[p.group] = left.get(p.group, 0) + (p.status in OPEN)
        keep = self.folder_box.value()
        self.folder_box.blockSignals(True)
        self.folder_box.clear()
        total = sum(left.values())
        self.folder_box.addItem(f"All folders ({total:,})" if total else "All folders", "")
        for g in sorted(left):
            self.folder_box.addItem(f"{Path(g).name or g} ({left[g]:,})", g)
            self.folder_box.setItemData(self.folder_box.count() - 1, g, Qt.ToolTipRole)
        self.folder_box.choose(keep if keep in left else "")
        self.folder_box.blockSignals(False)
        self.folder_box.setVisible(len(left) > 1)

    def _say_empty(self, mine):
        some, v = "date" if self.dates else "place", self.show_box.value()
        done = {s: sum(p.status == s for p in mine) for s in ("accepted", "rejected")}
        left = sum(p.status in OPEN for p in mine)
        if not mine:
            text = ("No date to fix. Every file has a date that fits its folder, or neither its name nor its folder gives one." if self.dates else
                    "No place to suggest. Every file has one, or neither its album's other photos, the camera's GPS track nor the album's name gives one.")
        elif v == "review" and left:
            text = f"Nothing left to check in this folder. {count(left, some)} left in the others."
        elif v == "review":
            text = f"Every {some} is checked: {done['accepted']:,} accepted, {done['rejected']:,} rejected."
        else:
            text = f"No {some} here yet. Choose To check above."
        self.empty.setText(text)
        self.next_button.setVisible(not self.rows and not left)
        self.next_button.setText(f"Go to {self._next()[0]}")

    def _next(self):
        """What comes after this list: its name and its page."""
        if self.dates and any(p.status in OPEN and p.field in (P.GPS, P.PLACE) for p in self.win.proposals):
            return "Places", 2
        return "People", self.win.people_start()

    # --- the one on show
    def show_facts(self, p):
        self.now.setText(when(p.old) if self.dates else "No position" if p.field == P.GPS else "A position without a name")
        extra = f"\n{float(p.new[0]):.5f}, {float(p.new[1]):.5f}" if p.field == P.GPS else ""
        self.new.setText(self.new_text(p) + extra)
        self.why.setText(reason(p))
        self.trouble.setText(result_text(p) if p.status == "failed" else "")
        self.trouble.setVisible(p.status == "failed")

    def ask_date(self, now):
        d = DateDialog(self.win, now)
        return d.box.dateTime().toPython() if d.exec() == QDialog.Accepted else None

    def change_date(self):
        p = self.current()
        if p is None or p.status == "written":
            return
        t = self.ask_date(parse_date(p.new) or dt.datetime.now())
        if t:
            self.win.remember("the date you typed")
            p.new, p.why, p.why_args, p.status, p.result = f"{t:%Y:%m:%d %H:%M:%S}", "typed", {}, "accepted", ""
            self._on_show = None
            self.update_counts()
