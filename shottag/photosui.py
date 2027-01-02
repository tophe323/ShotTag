"""The Photos page: the virtual folders on the left (session.py), the photos of the one chosen in the middle, and
one photo with what is known of it on the right. Review junk and the Recycle Bin are two of those folders.

Nothing here writes, moves or deletes. What you accept is kept as proposals (WORDS, ABOUT, SCORE, ROLES, FAVOURITE) and as
choices in the session, until Apply changes."""
import re
from pathlib import Path
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QSizePolicy, QStyledItemDelegate, QStyle, QVBoxLayout, QWidget)
from . import config, proposals as P, score, shortcuts, theme
from .previews import Loader, load_pixmap, read_image
from .shell import count
from .theme import c
from .ui import result_text, why_text
from .widgets import Flow, Grip, MarkTile, Picture, ScoreView, Segments, ZoomPicture, draw_icon, font, rounded

FIELDS = {P.WORDS, P.ABOUT, P.SCORE, P.ROLES, P.FAVOURITE}
MARKS = {"Favourite": "F", "Wallpaper": "W", "Cover": "C"}      # the marks shown; older ones stay in the files
LIVE = ("pending", "accepted", "failed")
SIZES = (112, 150, 228)                         # how wide a photo is in the grid, at least
ROW = 84                                        # a line of Review junk
FILTERS = (("all", "All"), ("review", "To check"), ("Favourite", "Favourites"), ("Wallpaper", "Wallpapers"), ("Cover", "Covers"),
           ("top5", "Best 5"), ("top10", "Best 10"))
SORTS = (("score", "Best score first"), ("name", "By file name"), ("oldest", "Oldest first"), ("newest", "Newest first"))
JUNK = (("all", "All"), ("copy", "Copies"), ("blurry", "Blurry"), ("same", "Alike"), ("receipt", "Receipts"))
EMPTY = {
    "small": "Nothing here: every file is in an album.",
    "shots": "No screenshot found in this folder.",
    "memes": "No meme found. Only Cloud AI recognises memes.",
    "junk": "Nothing to check here. Identical files, blurry shots, near copies and receipts would show up for you to keep or bin.",
    "bin": "Nothing here. Press Delete on a photo to put it here. It leaves your folder only when you apply the changes.",
}


def fill_with(p, area, pix):
    """The middle of the photo, over the whole area."""
    if pix is not None and not pix.isNull():
        s = area.size().scaled(pix.width(), pix.height(), Qt.KeepAspectRatio)
        p.drawPixmap(area, pix, QRectF((pix.width() - s.width()) / 2, (pix.height() - s.height()) / 2, s.width(), s.height()))


def draw_file(p, area, video, films, path, thumb):
    """The middle of a photo, or of a video's picture of the moment with a play sign. thumb() gives the photo."""
    if not video:
        fill_with(p, area, thumb(path))
        return
    pix = films.get(path)
    fill_with(p, area, pix)
    if pix is None or pix.isNull():
        draw_icon(p, "video", QRectF(area.center().x() - 14, area.center().y() - 14, 28, 28), c("hint"))
        return
    back = QColor(Qt.black)
    back.setAlphaF(.55)
    spot = QRectF(area.x() + 7, area.y() + 7, 22, 22)
    rounded(p, spot, 11, back)
    draw_icon(p, "video", spot.adjusted(5, 5, -5, -5), QColor(Qt.white).name())


def film_on(page, picture, path):
    """Shows the video's picture of the moment in the card, as long as it is the one on show."""
    picture.show_film(page.win.films.get(path, big=True))


def side_height(room, wide, least, rest):
    """How high the photo of the card on the right is: it grows with the card, and gives way on a low window. rest: what
    the card needs below it at its usual width; wider, its texts take fewer lines."""
    return int(min(max(room - max(rest - (wide - Grip.LEAST), 300), least), (wide - 24) * .78))


class PhotoDelegate(QStyledItemDelegate):
    """A photo in the grid: its score, its marks, and whether its details wait for you. In Review junk, a line with
    the reason."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, _option, _index):
        return self.page.grid.gridSize()

    def paint(self, p, option, index):
        page, path = self.page, index.data(Qt.UserRole)
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        (self.line if page.folder == "junk" else self.cell)(p, QRectF(option.rect).adjusted(4, 4, -4, -4), page, path)
        p.restore()

    def picture(self, p, area, page, path):
        p.fillRect(area, QColor(c("track")))
        draw_file(p, area, page.is_video(path), page.win.films, path, page.thumbnail)

    def chosen(self, p, r, page, path):
        if path in page.selected():
            rounded(p, r, 12, None, QPen(QColor(c("mark")), 3 if path == page.current() else 2))

    def cell(self, p, r, page, path):
        shape = QPainterPath()
        shape.addRoundedRect(r, 12, 12)
        p.fillPath(shape, QColor(c("card")))
        p.save()
        p.setClipPath(shape)
        top = QRectF(r.x(), r.y(), r.width(), r.height() - 28)
        self.picture(p, top, page, path)
        p.restore()
        v = page.score_of(path)
        p.setFont(font(page, 12, QFont.Bold))
        if v:
            self.badge(p, str(v["score"]), r.right() - 7, r.y() + 7)
        line = QRectF(r.x() + 9, top.bottom(), r.width() - 18, 28)
        x = line.x()
        for role in page.marks(path):
            if role in MARKS:
                draw_icon(p, role, QRectF(x, line.center().y() - 8, 16, 16), c("accent"))
                x += 20
        p.setFont(font(page, 12))
        if x == line.x():
            p.setPen(QColor(c("hint")))
            name = p.fontMetrics().elidedText(Path(path).stem, Qt.ElideMiddle, int(line.width() - 18))
            p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, name)
        state = page.state(path)
        if state in ("accepted", "written"):
            draw_icon(p, "done", QRectF(line.right() - 16, line.center().y() - 8, 16, 16), c("good"))
        sign, colour = {"failed": ("!", "bad"), "pending": ("?", "accent")}.get(state, ("", "hint"))
        p.setFont(font(page, 14, QFont.Bold))
        p.setPen(QColor(c(colour)))
        p.drawText(line, Qt.AlignRight | Qt.AlignVCenter, sign)
        self.chosen(p, r, page, path)

    def line(self, p, r, page, path):
        f = page.session.finds[path]
        rounded(p, r, 12, c("card"))
        area = QRectF(r.x() + 7, r.y() + 7, 88, r.height() - 14)
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(area, 8, 8)
        p.setClipPath(shape)
        self.picture(p, area, page, path)
        p.restore()
        text = QRectF(area.right() + 12, r.y() + 7, r.right() - area.right() - 22, r.height() - 14)
        high = text.height() / 3
        for n, (t, px, weight, colour) in enumerate(((Path(path).name, 13, QFont.DemiBold, "text"), (f.reason, 13, QFont.Normal, "text"),
                                                     ("Suggested by Cloud AI" if f.ai else "Found on this PC", 12, QFont.Normal, "hint"))):
            p.setFont(font(page, px, weight))
            p.setPen(QColor(c(colour)))
            p.drawText(QRectF(text.x(), text.y() + n * high, text.width(), high), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(t, Qt.ElideRight, int(text.width())))
        self.chosen(p, r, page, path)

    @staticmethod
    def badge(p, text, x, y):
        w = max(24, p.fontMetrics().horizontalAdvance(text) + 14)
        r = QRectF(x - w, y, w, 20)
        rounded(p, r, 10, c("badge"), QPen(QColor(c("on_solid")), 1))
        p.setPen(QColor(c("on_solid")))
        p.drawText(r, Qt.AlignCenter, text)


class Grid(QListWidget):
    """The photos. As many columns as fit; the cells share the width. One column in Review junk."""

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
        self.setItemDelegate(PhotoDelegate(page))
        self.fit()

    def fit(self):
        least = SIZES[self.page.size]
        wide = max(self.viewport().width() - 2, least)
        cell = wide // max(1, wide // least)
        self.setGridSize(QSize(wide, ROW) if self.page.folder == "junk" else QSize(cell, int(cell * .7) + 28))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()


class TreeDelegate(QStyledItemDelegate):
    """A line of the folder list: ? or ✓, the name, how many files."""

    def paint(self, p, option, index):
        f = index.data(Qt.UserRole + 1)
        r = QRectF(option.rect)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        view = option.widget
        if isinstance(f, str):                          # a title
            p.setFont(font(view, 11, QFont.Bold))
            p.setPen(QColor(c("hint")))
            p.drawText(r.adjusted(8, 0, 0, -3), Qt.AlignLeft | Qt.AlignBottom, f)
            p.restore()
            return
        on = bool(option.state & QStyle.State_Selected)
        if on or option.state & QStyle.State_MouseOver:
            rounded(p, r.adjusted(0, 1, 0, -1), 9, c("selected" if on else "button"))
        if on and view.hasFocus():
            rounded(p, r.adjusted(1, 2, -1, -2), 9, None, QPen(QColor(c("mark")), 2))
        p.setFont(font(view, 13, QFont.DemiBold if on else QFont.Normal))
        n = f"{f.count:,}"
        wide = p.fontMetrics().horizontalAdvance(n)
        p.setPen(QColor(c("hint")))
        p.drawText(r.adjusted(0, 0, -8, 0), Qt.AlignRight | Qt.AlignVCenter, n)
        x = 8 + min(f.depth, 4) * 10
        if f.group in ("ALBUMS", "OTHER"):
            if f.sign == "✓":
                draw_icon(p, "done", QRectF(x - 3, r.center().y() - 7, 14, 14), c("good"))
            else:
                p.setPen(QColor(c("accent")))
                p.drawText(r.adjusted(x, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, f.sign)
            x += 14
        p.setPen(QColor(c("text")))
        room = int(r.width() - x - wide - 16)
        p.drawText(r.adjusted(x, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(f.short or f.name, Qt.ElideRight, room))
        p.restore()


class Tree(QListWidget):
    """The virtual folders."""
    WIDE = 196

    def __init__(self):
        super().__init__()
        self.setObjectName("tree")
        self.setFixedWidth(self.WIDE)
        self.setFocusPolicy(Qt.TabFocus)                # a click leaves the keys with the photos
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setItemDelegate(TreeDelegate(self))
        self.setAccessibleName("Folders")
        self.folders = []

    def fill(self, folders, chosen):
        """Returns the folder shown as chosen: the one asked for, else all photos."""
        chosen = chosen if chosen in [f.key for f in folders] else None
        if folders != self.folders:
            self.folders = folders
            self.blockSignals(True)
            self.clear()
            group = ""
            for f in folders:
                if f.group != group:
                    group = f.group
                    self._add(group, 28).setFlags(Qt.NoItemFlags)
                it = self._add(f, 30)
                it.setData(Qt.UserRole, f.key)
                it.setToolTip(f.tip or f.name)
                said = {"?": ", suggested", "✓": ", used"}.get(f.sign, "")
                it.setData(Qt.AccessibleTextRole, f"{f.name}, {count(f.count, 'file')}{said}")
            self.blockSignals(False)
        self.blockSignals(True)
        for r in range(self.count()):
            if isinstance(self.item(r).data(Qt.UserRole + 1), str):
                continue
            if self.item(r).data(Qt.UserRole) == chosen:
                self.setCurrentRow(r)
                break
        self.blockSignals(False)
        return chosen

    def _add(self, what, high):
        it = QListWidgetItem()
        it.setData(Qt.UserRole + 1, what)
        it.setSizeHint(QSize(10, high))
        self.addItem(it)
        return it

    def texts(self):
        return [" ".join(x for x in (f.sign, f.name, f"{f.count:,}") if x) for f in self.folders]


class Choice(QComboBox):
    """One of a few, by its key."""
    changed = Signal(object)

    def __init__(self, options):
        super().__init__()
        for key, text in options:
            self.addItem(text, key)
        self.setFocusPolicy(Qt.TabFocus)
        self.currentIndexChanged.connect(lambda _i: self.changed.emit(self.value()))

    def value(self):
        return self.currentData()

    def choose(self, key):
        self.setCurrentIndex(self.findData(key))


class Elided(QLabel):
    """One line, shortened when there is no room; the whole text shows on hover."""

    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.whole = ""

    def say(self, text, tip=""):
        self.whole = text
        self.setToolTip(tip or text)
        self.setAccessibleName(text)
        self._fit()

    def _fit(self):
        self.setText(self.fontMetrics().elidedText(self.whole, Qt.ElideRight, max(self.width() - 2, 40)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()


FULL = ("expand", "Full screen (Space)")


class Large(QDialog):
    """One photo over the whole screen, or a video that plays. Escape or the cross closes, the arrows go on to the next.
    Space closes a photo, and pauses a video."""

    def __init__(self, page):
        super().__init__(page.window())
        self.page = page
        self.setObjectName("page")
        self.setStyleSheet(theme.stylesheet())
        self.setAttribute(Qt.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        self.picture = ZoomPicture(200, ("close", "Close (Esc)", self.close))
        self.picture.corner.setFocusPolicy(Qt.NoFocus)          # else it takes the arrows
        self.picture.corner.setAutoDefault(False)
        self.hint, self.film, self._lay = QLabel(), None, lay       # the player is made for the first video
        self.hint.setObjectName("hint")
        self.picture.play.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(self.picture, 1)
        lay.addWidget(self.hint)
        self.setGeometry(page.window().geometry())      # the screen the app is on
        self.show_it()

    def open(self):
        self.setWindowModality(Qt.WindowModal)
        self.showFullScreen()

    def show_it(self):
        page, one = self.page, self.page.current()
        path = page.path_of(one) if hasattr(page, "path_of") else one       # the review pages draw the face's box too
        photo = getattr(page, "picture_at", None) or (lambda side: load_pixmap(path, side))
        self.setWindowTitle(Path(path).name)
        self.video = page.is_video(path)
        self.picture.setVisible(not self.video)
        if self.film:
            self.film.stop()
            self.film.setVisible(self.video)
        self.hint.setText("Space: pause or go on. Arrows: next one. Esc: close." if self.video else
                          "Scroll to zoom, drag to move. Arrows: next photo. Space or Esc: close.")
        if self.video:
            if self.film is None:
                from .playing import Film
                self.film = Film()
                self._lay.insertWidget(0, self.film, 1)
            self.film.play(path)
            return
        self.picture.show_picture(photo(1600), Path(path).name, lambda: photo(6000))

    def keyPressEvent(self, ev):
        step = {Qt.Key_Right: 1, Qt.Key_Down: 1, Qt.Key_Left: -1, Qt.Key_Up: -1}.get(ev.key())
        if step:
            self.page.step(step)
            self.show_it()
        elif ev.key() == Qt.Key_Space:
            self.film.toggle() if self.video else self.close()
        else:
            super().keyPressEvent(ev)


    def done(self, r):
        if self.film:
            self.film.stop()                            # the file is free again
        super().done(r)

    def closeEvent(self, ev):
        if self.film:
            self.film.stop()
        super().closeEvent(ev)


def button(text, fn, name="", tip=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setFocusPolicy(Qt.TabFocus)                   # a click leaves the keys with the photos
    b.setToolTip(tip)
    b.clicked.connect(lambda _c=False: fn())
    return b


class PhotosPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.fields = win, FIELDS
        self._items, self._props = {}, {}               # {path: item}, {path: its proposals of this page}
        self._offered, self._ideas = {}, {}             # {path: keywords proposed}, {path: marks suggested}
        self.thumbs = Loader(lambda path: read_image(path, 320), 4000)
        self._album, self._order, self._selected = {}, [], set()
        self._remembered, self._shown_path = {}, None
        self.folder, self.size = None, min(max(win.settings.get("photo_size", 1), 0), len(SIZES) - 1)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.tree = Tree()
        self.tree.currentItemChanged.connect(lambda it, _old: it and self.open(it.data(Qt.UserRole)))
        lay.addWidget(self.tree)
        lay.addWidget(self._middle(), 1)
        lay.addWidget(self._panel())
        self.grip = Grip(self.panel, self, win.settings, self._side_changed)
        self.thumbs.ready.connect(self.grid.viewport().update)
        win.films.beat.connect(self._beat)
        self.filter.changed.connect(self._new_view)
        self.sort.changed.connect(self._sorted)
        self.kinds.changed.connect(self._new_view)
        self.grid.itemSelectionChanged.connect(self._selection_changed)
        self.grid.currentItemChanged.connect(lambda *_: self.show_photo())
        self.grid.itemDoubleClicked.connect(lambda _it: self.large())
        shortcuts.install(shortcuts.PHOTOS, self, self.grid)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._right_click)
        self.kinds.set_texts([t for _k, t in JUNK])
        self.grid.setToolTip("Ctrl or Shift chooses several photos: a mark, a move or a yes then counts for all of them.")
        self.reload()

    @property
    def session(self):
        return self.win.session

    # --- the parts of the page
    def _middle(self):
        """What the folder is and what can be done with it, its photos, and how they are shown."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.head, self.about = Elided("folderName"), QLabel()
        self.about.setObjectName("hint")
        self.about.setWordWrap(True)
        self.use_button = button("Use album", self.use, "primary", "A")
        self.leave_button = button("Do not use", self.leave_folder, "", "R: nothing of it moves")
        self.rename_button = button("Rename…", self.rename_album, "", "F2")
        self.merge_button = button("Merge into…", self.merge_menu, "", "Puts every photo of this album in another one")
        self.actions = QWidget()
        row = QHBoxLayout(self.actions)
        row.setContentsMargins(0, 0, 0, 0)
        for b in (self.use_button, self.leave_button, self.rename_button, self.merge_button):
            row.addWidget(b)
        row.addStretch(1)
        self.kinds = Segments([k for k, _t in JUNK], "all")
        self.grid = Grid(self)
        self.empty = QLabel()
        self.empty.setObjectName("empty_step")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.filter = Choice(FILTERS)
        self.filter.setAccessibleName("Show")
        self.sort = Choice(SORTS)
        self.sort.setAccessibleName("Order")
        self.sort.choose(self.win.settings["photo_sort"])
        self.smaller = button("−", lambda: self.resize_photos(-1), "", "Smaller photos")
        self.bigger = button("+", lambda: self.resize_photos(1), "", "Bigger photos")
        self.accept_shown = button("", self.approve_shown, "", "Accepts the scores, descriptions and keywords of every photo shown")
        self.keep_all = button("Keep all shown", self.keep_shown, "", "Shift+R")
        self.bin_all = button("Move all shown to bin…", self.bin_shown)
        self.back_all = button("Put all back", self.put_back_shown)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        for x in (self.filter, self.smaller, self.bigger, self.keep_all, self.bin_all, self.back_all):
            bar.addWidget(x)
        bar.addStretch(1)
        bar.addWidget(self.accept_shown)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.head, 1)
        top.addWidget(self.sort)
        lay.addLayout(top)
        for x in (self.about, self.actions, self.kinds):
            lay.addWidget(x)
        lay.addWidget(self.grid, 1)
        lay.addWidget(self.empty, 1)
        lay.addLayout(bar)
        return w

    def _panel(self):
        """One photo: what is known of it, its marks, and where it goes."""
        self.panel = QFrame()
        self.panel.setObjectName("card")
        outer = QVBoxLayout(self.panel)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(8)
        self.picture = Picture(150, FULL + (self.large,))
        outer.addWidget(self.picture)
        self.name, self.facts = Elided("photoName"), QLabel()
        self.facts.setObjectName("hint")
        self.facts.setWordWrap(True)
        self.tiles = {}
        self.marks_row = QWidget()
        row = QHBoxLayout(self.marks_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for role, key in MARKS.items():
            t = MarkTile(role, key)
            t.setObjectName("mark_" + role.lower())
            t.clicked.connect(lambda _c=False, r=role: self.mark(r))
            t.setText(role)
            t.setMinimumWidth(72)                       # the three still fit beside a scroll bar
            self.tiles[role] = t
            row.addWidget(t)
        self.score_view = ScoreView()
        self.about_photo = QLabel()                     # what Cloud AI said is on it
        self.about_photo.setObjectName("plain")
        self.write_about = QCheckBox("Write this description")
        self.write_about.clicked.connect(self.toggle_about)
        self.words_title = QLabel("Suggested keywords")
        self.words_title.setObjectName("section")
        self.chips = Flow()
        self.new_word = QLineEdit()
        self.new_word.setObjectName("newWord")
        self.new_word.setPlaceholderText("Add a keyword")
        self.new_word.setMinimumWidth(150)
        self.new_word.returnPressed.connect(self._typed)
        self.in_file, self.trouble, self.why = QLabel(), QLabel(), QLabel()
        self.in_file.setObjectName("fieldNote")
        self.trouble.setObjectName("warning")
        self.why.setObjectName("plain")
        self.might_button = button("", self.join_album)
        self.best_title, self.best = QLabel("The one to keep"), Picture(110)
        self.best_title.setObjectName("section")
        self.note = QLabel("Nothing here is deleted until you bin it and apply the changes.")
        self.note.setObjectName("hint")
        for x in (self.about_photo, self.in_file, self.trouble, self.why, self.note):
            x.setWordWrap(True)
        inner = QWidget()
        inner.setObjectName("clear")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 4, 0)
        il.setSpacing(8)
        for x in (self.name, self.facts, self.trouble, self.why, self.might_button, self.best_title, self.best, self.marks_row,
                  self.score_view, self.about_photo, self.write_about, self.words_title, self.chips, self.in_file, self.note):
            il.addWidget(x)
        il.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.setWidget(inner)
        scroll.viewport().setObjectName("clear")
        outer.addWidget(scroll, 1)
        self.approve_button = button("", self.approve, "", "Enter: the score, description and keywords are staged")
        self.skip_button = button("", self.skip)
        self.move_button = button("Move to…", self.move_menu, "", "M")
        self.bin_button = button("", self.bin, "", "Delete: stays in your folder until you apply")
        self.keep_button = button("", self.refuse, "", "R")
        for pair in ((self.approve_button, self.skip_button), (self.keep_button,), (self.move_button, self.bin_button)):
            line = QHBoxLayout()
            line.setSpacing(6)
            for k, b in enumerate(pair):
                line.addWidget(b, 1 if k == 0 else 0)
            outer.addLayout(line)
        return self.panel

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.grip.fit()
        self._side()

    def _side(self):
        self.picture.setFixedHeight(side_height(self.height(), self.panel.width(), 110, 490))

    def _side_changed(self):
        self.win.save_settings()
        self._shown_path = None                         # read again, sharp enough for its new size
        self.show_photo()

    def _beat(self):
        """The videos on screen go on to their next picture."""
        if self.isVisible():
            self.grid.viewport().update()
            if self._shown_path in self._items and self.is_video(self._shown_path):
                film_on(self, self.picture, self._shown_path)

    # --- which folder, which photos
    def open(self, key):
        """Another virtual folder. None: all photos."""
        if key != self.folder:
            self.folder = key
            self.filter.blockSignals(True)
            self.filter.choose("all")
            self.filter.blockSignals(False)
            self.kinds.select("all")
        self._fill_tree()
        self.grid.fit()
        self._new_view()
        self.win.mark_steps()

    def open_first(self):
        """Where a scan ends: the first album to look at, else all photos."""
        self.open(next((k for k in self.session.shown_albums() if self.session.suggested(k)), None))

    def is_video(self, path):
        return self._items[path].kind != "photo"

    def _album_paths(self):
        """The files of the folder on show. A real album is scored whole, so it lists its subfolders too in Best."""
        return [p for p in self.session.paths(self.folder) if p in self._items]

    def _group(self, path):
        """The album a cover stands for: the virtual one, else the real folder."""
        k = self.session.where.get(path)
        return k if k in self.session.albums else self._album[path]

    # --- what is known of a photo
    def mine(self):
        return [p for p in self.win.proposals if p.field in self.fields]

    def prop(self, path, field, statuses=LIVE):
        """The last proposal of that kind still open for a photo."""
        return next((p for p in reversed(self._props.get(path, [])) if p.field == field and p.status in statuses), None)

    def state(self, path):
        """none (nothing to say), pending, accepted, failed or written"""
        found = {p.status for p in self._props.get(path, [])}
        return next((s for s in ("failed", "pending", "accepted", "written") if s in found), "none")

    def words(self, path):
        """The keywords proposed or typed, kept or not, that the file does not have yet."""
        there = {k.casefold() for k in self._items[path].keywords}
        return [w for w in self._offered.get(path, []) if w.casefold() not in there]

    def kept(self, path):
        p = self.prop(path, P.WORDS)
        return list(p.new) if p else []

    def file_marks(self, path):
        it = self._items[path]
        return P.check_roles(set(it.roles) | ({"Favourite"} if it.rating >= config.FAVOURITE_RATING else set()))

    def marks(self, path):
        """The marks as they will be: yours, else the file's."""
        roles, star = self.prop(path, P.ROLES), self.prop(path, P.FAVOURITE)
        out = set(roles.new if roles else self.file_marks(path))
        if star:
            out = out | {"Favourite"} if star.new else out - {"Favourite"}
        return P.check_roles(out)

    def ideas(self, path):
        """The marks suggested: by the AI, by a Google Photos export, and Cover for the album's best."""
        out = set(self._ideas.get(path, ()))
        if self.place(path) == 1 and not any("Cover" in self.file_marks(p) for p in self._items if self._group(p) == self._group(path)):
            out.add("Cover")
        return P.check_roles(out)

    def score_of(self, path):
        p = self.prop(path, P.SCORE, LIVE + ("written",))
        return p.new if p else self._items[path].score

    def place(self, path):
        v = self.score_of(path)
        return v["top"] if v else None

    def score_text(self, path):
        """Who gave the score, and the place."""
        v = self.score_of(path)
        return why_text(proposal(path, v, None, "")) if v else ""

    def top_paths(self, n=score.TOP):
        """The best of the folder on show: in the order an AI compared them, else by score."""
        mine = self._album_paths()
        placed = sorted((self._album[p], self.place(p), p) for p in mine if self.place(p))
        if placed:
            return [p for _a, k, p in placed if k <= n]
        return sorted((p for p in mine if self.score_of(p)), key=lambda p: (-self.score_of(p)["score"], p))[:n]

    def shown(self, which=None):
        """The files of the folder on show, in the order chosen. Best score first: videos last, they have no score."""
        if self.folder == "junk":
            kind, finds = self.kinds.value(), self.session.finds
            order = [k for k, _t in JUNK]
            return sorted((p for p in self._album_paths() if kind in ("all", finds[p].kind)),
                          key=lambda p: (order.index(finds[p].kind), finds[p].best or "", p))
        which = which or self.filter.value()
        if which in ("top5", "top10"):
            best = self.top_paths(int(which[3:]))
            return best if self.sort.value() == "score" else self.in_order(best)
        paths = self.in_order(self._album_paths())
        if which in MARKS:
            return [p for p in paths if which in self.marks(p)]
        return [p for p in paths if self.state(p) in ("pending", "failed")] if which == "review" else paths

    def in_order(self, paths):
        how = self.sort.value()
        if how == "score":
            return sorted(paths, key=lambda p: (self.is_video(p), -(self.score_of(p) or {"score": -1})["score"], p))
        names = sorted(paths, key=lambda p: ([(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"([0-9]+)", Path(p).name.casefold()) if x], p))
        if how == "name":
            return names
        date = lambda p: self._items[p].date or ""
        dated = sorted((p for p in names if date(p)), key=date, reverse=how == "newest")
        return dated + [p for p in names if not date(p)]                # no date: last, whichever way

    def _sorted(self, how):
        self.win.settings["photo_sort"] = how
        self.win.save_settings()
        self._new_view()

    # --- choosing
    def selected(self):
        return self._selected

    def current(self):
        it = self.grid.currentItem()
        return it.data(Qt.UserRole) if it else None

    def select(self, *paths):
        rows = [r for r in range(self.grid.count()) if self.grid.item(r).data(Qt.UserRole) in paths]
        self.grid.clearSelection()
        if rows:
            self.grid.setCurrentRow(rows[0])
            for r in rows:
                self.grid.item(r).setSelected(True)
            self.grid.scrollToItem(self.grid.item(rows[0]))

    def step(self, n):
        """The photo n places further."""
        if self.current() in self._order:
            self.select(self._order[min(max(self._order.index(self.current()) + n, 0), len(self._order) - 1)])

    def _selection_changed(self):
        self._selected = {i.data(Qt.UserRole) for i in self.grid.selectedItems()}
        self.grid.viewport().update()
        self._refresh_buttons()

    def _targets(self):
        """What a key or a button acts on: the photos selected, the current one first."""
        cur = self.current()
        chosen = [p for p in self._order if p in self._selected]
        return ([cur] if cur in chosen else []) + [p for p in chosen if p != cur]

    def next_to_check(self):
        """The next photo whose details wait for a yes, round the folder."""
        k = self._order.index(self.current()) + 1 if self.current() in self._order else 0
        nxt = next((p for p in self._order[k:] + self._order[:k] if self.state(p) in ("pending", "failed")), None)
        self.select(nxt) if nxt else self.say("Nothing left to check in this folder.")

    def say(self, text):
        self.win.status.setText(text)

    # --- the folder on show: use, rename, merge
    def ask_name(self, text):
        name, yes = QInputDialog.getText(self.win, "Rename the album", "Name, without the date:", text=text)
        return name if yes else ""

    def ask_folder(self, title):
        return QFileDialog.getExistingDirectory(self.win, title, self.win.settings["pictures_root"])

    def ask(self, title, text):
        return QMessageBox.question(self.win, title, text) == QMessageBox.Yes

    def use(self):
        """The suggested folder on show: its moves are staged."""
        s, key = self.session, self.folder
        if not s.suggested(key):
            self.say("Nothing to accept here. In Review junk, R keeps a photo." if key == "junk" else
                     "This folder is not a suggestion. Enter accepts the details of the photo.")
            return
        if key in ("shots", "memes") and not s.destinations.get(key):
            folder = self.ask_folder(f"Where do your {'screenshots' if key == 'shots' else 'memes'} go?")
            if not folder:
                return
            self.win.settings["screenshots_folder" if key == "shots" else "memes_folder"] = folder
            self.win.save_settings()
            s.destinations[key] = Path(folder)
        self.win.remember("using the folder")
        s.use(key)
        self._changed()

    def leave_folder(self):
        if self.folder in self.session.used:
            self.win.remember("leaving the folder out")
            self.session.use(self.folder, False)
            self._changed()

    def refuse(self):
        """R: keep the junk, put back what is in the bin, or do not use this folder."""
        if self.folder == "junk":
            self._decide(self.session.keep, "keeping")
        elif self.folder == "bin":
            self._decide(self.session.put_back, "putting back")
        elif self.folder in self.session.used:
            self.leave_folder()
        else:
            self.say("Nothing to reject here.")

    def rename_album(self):
        if not self.session.can_rename(self.folder):
            self.say("Only a new album can be renamed.")
            return
        name = self.ask_name(self.session.album_name(self.folder))
        if name.strip():
            self.win.remember("renaming the album")
            self.session.rename(self.folder, name)
            self._changed()

    def merge_into(self, key):
        self.win.remember("merging the albums")
        self.session.merge(self.folder, key)
        self.folder = self.session._album(key)
        self._changed()

    def others(self):
        """[(key, name)] the albums this one can be merged into."""
        return [(f.key, f.name) for f in self.session.folders() if f.group == "ALBUMS" and f.key not in ("small", self.folder)]

    # --- the photos chosen: move, bin, keep
    def places(self):
        """[(key, name)] the folders the photos chosen can go to."""
        return [(f.key, ("    " * f.depth) + (f.name if f.key != "small" else "Small groups (stay where they are)")) for f in self.session.folders()
                if f.group in ("ALBUMS", "FOLDERS", "OTHER") and f.key != self.folder]

    def _menu(self, title, rows, fn, at=None):
        m = QMenu(title, self)
        for key, name in rows:
            m.addAction(name.replace("&", "&&"), lambda k=key: fn(k))
        if at is not None and rows:
            m.exec(at.mapToGlobal(at.rect().bottomLeft()))
        return m

    def move_menu(self):
        if self._targets():
            self._menu("Move to", self.places(), self.move_to, self.move_button)

    def merge_menu(self):
        self._menu("Merge into", self.others(), self.merge_into, self.merge_button)

    def move_to(self, key):
        self._decide(lambda paths: self.session.move(paths, key), "moving")

    def join_album(self):
        """The photo that may belong to an album goes to it."""
        m = self.session.might(self.current()) if self.current() else None
        if m:
            self._decide(lambda paths: self.session.move([self.current()], m[0]), "adding to the album")

    def bin(self):
        """Delete: into the virtual Recycle Bin. The file does not move before Apply."""
        if self.folder != "bin":
            self._decide(self.session.bin, "binning")

    def _decide(self, do, label, paths=None):
        paths = paths or self._targets()
        if not paths:
            return
        self.win.remember(f"{label} {count(len(paths), 'file')}")
        order = list(self._order)
        do(paths)
        self._go_on(paths, order)

    def _shown_question(self, verb):
        n = len(self._order)
        return n and self.ask("ShotTag", f"{verb} {'this file' if n == 1 else f'all {n:,} files shown'}?"
                                         + ("" if verb == "Keep" else " They stay in your folder until you apply the changes."))

    def keep_shown(self):
        if self.folder == "junk" and self._shown_question("Keep"):
            self._decide(self.session.keep, "keeping", list(self._order))

    def bin_shown(self):
        if self.folder == "junk" and self._shown_question("Move to the Recycle Bin"):
            self._decide(self.session.bin, "binning", list(self._order))

    def put_back_shown(self):
        if self.folder == "bin" and self._order:
            self._decide(self.session.put_back, "putting back", list(self._order))

    def not_this(self):
        """A mistake of the AI: these are ordinary photos, and the file will say so."""
        paths = self._targets()
        self.win.remember("not a " + ("meme" if self.folder == "memes" else "screenshot"))
        order = list(self._order)
        for path in paths:
            old = self.score_of(path)
            if old and old.get("kind") in ("meme", "screenshot"):
                status = self.state(path)
                self._drop(path, P.SCORE)
                p = proposal(path, {**old, "kind": "photo"}, self._items[path].score, self._album[path])
                p.status = "pending" if status == "pending" else "accepted"
                self.win.proposals.append(p)
                self._props.setdefault(path, []).append(p)
                kept = self.win.answers.get(path) or dict(words=self.kept(path), ideas=self.ideas(path))
                self.win.answers.put(path, {**kept, "score": p.new})
            else:                                       # found by its name or size, on this computer
                self.session.move([path], self.session._home(path))
        self._go_on(paths, order)

    # --- the right-click menu
    def menu(self):
        m = QMenu(self)
        m.addAction("Open its folder", self.open_folder)
        m.addMenu(self._menu("Move to", self.places(), self.move_to))
        m.addSeparator()
        if self.folder in ("shots", "memes"):
            m.addAction("Not a " + ("meme" if self.folder == "memes" else "screenshot"), self.not_this)
        if self.folder in ("junk", "bin"):
            m.addAction(self.keep_button.text().replace("&", "&&"), self.refuse)
        if self.folder != "bin":
            m.addAction(f"Put {self._these()} in the Recycle Bin\tDel", self.bin)
        return m

    def _these(self):
        n = len(self._selected)
        return "it" if n < 2 else f"{n:,} files"

    def _right_click(self, pos):
        if self.grid.itemAt(pos) and self._targets():
            self.menu().exec(self.grid.viewport().mapToGlobal(pos))

    def open_folder(self):
        """The photo's folder in Windows Explorer, with the photo selected."""
        import subprocess
        if self._targets():
            subprocess.Popen(["explorer", "/select,", self._targets()[0]])

    def large(self):
        if self.current():
            self.viewer = Large(self)
            self.viewer.open()

    # --- answers of the AI kept from last time
    def remember(self, items):
        """Proposals from the answers not written yet; offer_remembered() then adds their keywords."""
        self._remembered = {}
        out = []
        for it in items:
            a = self.win.answers.get(it.path) if it.kind == "photo" else None
            if a and a.get("score") and not a.get("written") and a["score"] != it.score:
                self._remembered[str(it.path)] = (a.get("words") or [], a.get("ideas") or [])
                out.append(proposal(str(it.path), a["score"], it.score, score.album_of(it)))
                if a.get("description") and not it.about:       # a text already in the file is never replaced
                    out.append(P.Proposal(str(it.path), P.ABOUT, a["description"], None, "about", dict(by=a["score"]["by"]),
                                          group=score.album_of(it)))
        return out

    def offer_remembered(self):
        for path, (words, ideas) in self._remembered.items():
            self.offer(path, words, ideas)
        if self._remembered:
            self._remembered = {}
            self.win.set_proposals(self.win.proposals)

    # --- changing: every change is a proposal
    def _drop(self, path, field):
        gone = [p for p in self._props.get(path, []) if p.field == field and p.status in LIVE + ("rejected",)]
        if gone:
            ids = {id(p) for p in gone}
            self.win.proposals[:] = [p for p in self.win.proposals if id(p) not in ids]
            self._props[path] = [p for p in self._props[path] if id(p) not in ids]

    def _add(self, path, field, new, old, status, why=""):
        p = P.Proposal(path, field, new, old, why, group=self._album[path], status=status)
        self.win.proposals.append(p)
        self._props.setdefault(path, []).append(p)

    def _status(self, path):
        """What you type is your own yes, unless keywords you have not accepted are in the same list."""
        p = self.prop(path, P.WORDS)
        return p.status if p and p.status != "failed" else "pending" if self.state(path) in ("pending", "failed") else "accepted"

    def set_marks(self, path, roles, status="accepted"):
        """A mark is your own yes: staged at once."""
        it, roles = self._items[path], P.check_roles(roles)
        for f in (P.ROLES, P.FAVOURITE):
            self._drop(path, f)
        if roles == self.file_marks(path):
            return
        if roles != P.check_roles(it.roles):
            self._add(path, P.ROLES, roles, list(it.roles), status)
        star = it.rating >= config.FAVOURITE_RATING
        if ("Favourite" in roles) != star:              # the five stars other programs read
            self._add(path, P.FAVOURITE, not star, star, status)

    def mark(self, role, paths=None):
        """Marks the photos selected (or these), or takes the mark away when all of them have it. One cover at a time."""
        paths = paths or self._targets()
        paths = paths[:1] if role == "Cover" else paths
        if not paths:
            return
        self.win.remember(f"the mark {role}")
        take = all(role in self.marks(p) for p in paths)
        for p in paths:
            self.set_marks(p, set(self.marks(p)) - {role} if take else set(self.marks(p)) | {role})
            self._one_cover(p)
        self._changed()

    def favourite(self):
        self.mark("Favourite")

    def wallpaper(self):
        self.mark("Wallpaper")

    def cover(self):
        self.mark("Cover")

    def _one_cover(self, path):
        """An album has one cover: a new one takes the mark from the other."""
        if "Cover" in self.marks(path):
            for p in self._items:
                if p != path and self._group(p) == self._group(path) and "Cover" in self.marks(p):
                    self.set_marks(p, set(self.marks(p)) - {"Cover"}, "accepted")

    def set_words(self, path, kept, status=None):
        status = status or self._status(path)
        self._drop(path, P.WORDS)
        kept = [w for w in self.words(path) if w in kept]
        if kept:
            self._add(path, P.WORDS, kept, list(self._items[path].keywords), status)

    def toggle_word(self, path, word):
        self.win.remember("the keyword")
        kept = self.kept(path)
        self.set_words(path, [w for w in kept if w != word] if word in kept else kept + [word])
        self._changed()

    def toggle_about(self, on):
        """The description of the photo on show is written with its details, or left out."""
        path = self.current()
        p = path and self.prop(path, P.ABOUT, LIVE + ("rejected",))
        if p:
            self.win.remember("the description")
            p.status = self._status(path) if on else "rejected"
            self._changed()

    def add_word(self, path, text):
        self.win.remember("the keyword")
        for w in score.words_of({"keywords": text.split(",")}):
            same = next((x for x in self._offered.get(path, []) if x.casefold() == w.casefold()), None)
            if not same:
                self._offered.setdefault(path, []).append(w)
            self.set_words(path, self.kept(path) + [same or w])
        self._changed()

    def _typed(self):
        if self.current() and self.new_word.text().strip():
            self.add_word(self.current(), self.new_word.text())
        self.new_word.clear()

    def offer(self, path, words, ideas):
        """What an analysis found: keywords to review, marks to suggest."""
        there = {k.casefold() for k in self._items[path].keywords + self._offered.get(path, [])}
        new = [w for w in words if w.casefold() not in there]
        if new:
            kept = self.kept(path)
            self._offered.setdefault(path, []).extend(new)
            self.set_words(path, kept + new, "pending")       # you have not seen these yet
        self._ideas[path] = set(self._ideas.get(path, ())) | set(ideas)

    def offer_saved(self):
        """Keywords you typed or kept in an earlier session show again beside the others."""
        for path, props in self._props.items():
            for p in props:
                if p.field == P.WORDS and p.status in LIVE:
                    has = {w.casefold() for w in self._offered.get(path, [])}
                    self._offered.setdefault(path, []).extend(w for w in p.new if w.casefold() not in has)

    def forget(self):
        """Another folder is read: nothing known here applies any more."""
        self._offered, self._ideas = {}, {}
        self.thumbs.forget()

    def suggest(self, path, role):
        self._ideas.setdefault(path, set()).add(role)

    # --- the details: yes, no, or not yet
    def approve(self):
        """Enter: the score and keywords of the photos chosen are staged, and on to the next."""
        paths = self._targets()
        if paths and any(self.state(p) in ("pending", "failed") for p in paths):
            self.win.remember("accepting the details")
            self._approve(paths)
        self._go_on(paths, list(self._order))

    def _approve(self, paths):
        for path in paths:
            for p in self._props.get(path, []):
                if p.status in ("pending", "failed"):
                    p.status = "accepted"
            self._one_cover(path)

    def approve_all(self):
        """Every photo shown that waits for a yes."""
        self.win.remember("accepting the details")
        self._approve([p for p in self._order if self.state(p) in ("pending", "failed")])
        self._changed()

    def approve_shown(self):
        n = sum(self.state(p) in ("pending", "failed") for p in self._order)
        if n and self.folder not in ("junk", "bin") and self.ask("Accept the details", f"Accept the scores, descriptions and keywords of {count(n, 'photo')}? They are written when you apply the changes."):
            self.approve_all()

    def skip(self):
        """Takes an acceptance back: the photos wait for a yes again."""
        paths = self._targets()
        self.win.remember("taking the details back")
        for path in paths:
            for p in self._props.get(path, []):
                if p.status == "accepted" and p.field in (P.WORDS, P.ABOUT, P.SCORE):
                    p.status = "pending"
        self._go_on(paths, list(self._order))

    def reject_details(self):
        """The score and keywords suggested are not for these photos. Not asked again."""
        paths = self._targets()
        self.win.remember("rejecting the details")
        for path in paths:
            for p in self._props.get(path, []):
                if p.status in ("pending", "failed"):
                    p.status = "rejected"
        self._go_on(paths, list(self._order))

    def _go_on(self, paths, order):
        """After a decision: the next photo that is still here, else the one before."""
        spots = [order.index(p) for p in paths if p in order]
        self._changed()
        if spots:
            nxt = next((p for p in order[max(spots) + 1:] + order[:min(spots)][::-1] if p in self._order), None)
            if nxt:
                self.select(nxt)
        self.show_photo()
        self._refresh_buttons()

    def _changed(self):
        P.number(self.win.proposals)
        self._sync()
        self._fill_tree()
        self._fill()
        self.show_photo()
        self._refresh_buttons()
        self.win.update_write_button()

    # --- on screen
    def _sync(self):
        """The session knows the files, their scores and which are marked."""
        scores = {p: v for p in self._items if (v := self.score_of(p))}
        self.session.refresh(list(self._items.values()), scores, self.win.qualities, {p for p in self._items if self.marks(p)}, self.win.pictures)

    def reload(self):
        """The photos or the proposals changed."""
        self._items = {str(i.path): i for i in self.win.items}
        self._album = {p: score.album_of(i) for p, i in self._items.items()}
        self._props = {}
        for p in self.mine():
            if p.path in self._items:
                self._props.setdefault(p.path, []).append(p)
        self._sync()
        self._fill_tree()
        self._fill()
        self.show_photo()
        self._refresh_buttons()

    def update_counts(self):
        self.reload()

    def _fill_tree(self):
        key = self.tree.fill(self.session.folders(), self.folder)
        if key != self.folder and self._items:          # emptied, or merged into another
            self.folder = key
            self.grid.fit()

    def _new_view(self, *_):
        self._fill()
        if self._order:
            self.select(self._order[0])
        self.show_photo()
        self._refresh_buttons()

    def _fill(self):
        """The grid follows the folder and the filter; what was selected stays selected."""
        order, keep, cur = self.shown(), set(self._selected), self.current()
        if order != self._order:
            self.grid.blockSignals(True)
            self.grid.clear()
            for path in order:
                it = QListWidgetItem()
                it.setData(Qt.UserRole, path)
                it.setData(Qt.AccessibleTextRole, Path(path).name)
                self.grid.addItem(it)
            self._order, self._selected = order, set()
            self.grid.blockSignals(False)
            keep &= set(order)
            if order:
                self.select(*(keep or {cur if cur in order else order[0]}))
        self.grid.setVisible(bool(order))
        self.empty.setVisible(not order)
        self.panel.setVisible(bool(order))
        self.empty.setText("" if order else "No photo or video here yet." if not self._items else
                           "No photo matches this filter. Choose All to see the others." if self._album_paths() else
                           EMPTY.get(self.folder, "This folder is empty."))
        self.grid.viewport().update()

    def _show_folder(self):
        """The title over the photos, what the folder is, and its buttons."""
        s, key = self.session, self.folder
        folder = next((f for f in self.tree.folders if f.key == key), None)
        if not folder:
            return
        n, junk = folder.count, key == "junk"
        self.head.say(f"{folder.name}   {n:,}", folder.tip)
        used, waits, to = key in s.used, s.suggested(key), s.path_of(key)
        if used:
            going = sum(k == to for _p, k, _a in s.moves())
            say = f"Used: {count(going, 'file')} will move to {to.parent.name}\\{to.name}." if going else "Used. Every file is already there."
        elif key in s.albums:
            say = ("Suggested: goes into the album you have. " if s.albums[key].existing else "Suggested album. ") + "Nothing moves until you use it."
            if s.albums[key].named == "calendar" and key not in s.names:
                say = say.replace("Suggested album.", "Suggested album, named after your calendar.")
        else:
            say = {
                "small": "Too few photos for an album. They stay where they are, unless you move them to one.",
                "junk": "Look at each one: R keeps it, Delete puts it in the bin.",
                "bin": "These files are still in your folder. They go to the Windows Recycle Bin when you apply the changes.",
            }.get(key, "") if n or key == "small" else ""
            if key in ("shots", "memes") and n:
                say = "Suggested. Nothing moves until you use it." if s.organize else "A filter: these files stay in their folder."
        self.about.setText(say)
        self.about.setToolTip(str(to) if to else "")
        self.about.setVisible(bool(say))
        self.use_button.setVisible(waits)
        self.use_button.setText("Use album" if key in s.albums else "Move them to my folder…" if waits and not to else "Use folder")
        self.leave_button.setVisible(used)
        self.rename_button.setVisible(s.can_rename(key))
        self.merge_button.setVisible(key in s.albums and bool(self.others()))
        self.actions.setVisible(waits or used)
        self.kinds.setVisible(junk and n > 0)
        if junk:
            by = [self.session.finds[p].kind for p in self._album_paths()]
            self.kinds.set_texts([t if k == "all" else f"{t} {by.count(k):,}" for k, t in JUNK])       # how many in all: in the title
            for k, b in self.kinds.buttons.items():
                b.setVisible(k in ("all", self.kinds.value()) or k in by)
        plain = not junk and key != "bin"
        for b in (self.filter, self.smaller, self.bigger):
            b.setVisible(plain)
        for b in (self.keep_all, self.bin_all):
            b.setVisible(junk and n > 0)
        self.back_all.setVisible(key == "bin" and n > 0)

    def _refresh_buttons(self):
        self._show_folder()
        n, paths = len(self._selected), self._targets()
        many = f" {n:,}" if n > 1 else ""
        states = {self.state(p) for p in paths}
        plain = self.folder not in ("junk", "bin")
        to_check = plain and bool(states & {"pending", "failed"})
        taken = plain and not to_check and any(p.status == "accepted" and p.field in (P.WORDS, P.ABOUT, P.SCORE) for x in paths for p in self._props.get(x, []))
        self.approve_button.setVisible(to_check)
        self.approve_button.setText(f"Accept details{many}")
        self.skip_button.setVisible(to_check or taken)
        self.skip_button.setText("Reject" if to_check else f"Take details back{many}")
        self.skip_button.setToolTip("The score, description and keywords are not written, and not asked again." if to_check else "They wait for a yes again.")
        self.skip_button.clicked.disconnect()
        self.skip_button.clicked.connect(lambda _c=False: self.reject_details() if to_check else self.skip())
        self.keep_button.setVisible(not plain)
        self.keep_button.setText(("Keep" if self.folder == "junk" else "Put back") + many)
        self.keep_button.setObjectName("primary" if self.folder == "junk" else "")
        self.keep_button.setStyleSheet(self.keep_button.styleSheet())      # takes the new name's look
        self.keep_button.style().polish(self.keep_button)
        self.move_button.setVisible(plain)
        self.move_button.setText(f"Move{many} to…")
        self.move_button.setEnabled(bool(paths) and bool(self.places()))
        self.bin_button.setVisible(self.folder != "bin")
        self.bin_button.setText(f"Move{many} to bin" if self.folder == "junk" else f"Bin {'it' if n < 2 else format(n, ',')}")
        self.bin_button.setEnabled(bool(paths))
        waiting = sum(self.state(p) in ("pending", "failed") for p in self._order)
        self.accept_shown.setVisible(plain and waiting > 0)
        self.accept_shown.setText(f"Accept {waiting:,} details…")
        self.smaller.setEnabled(self.size > 0)
        self.bigger.setEnabled(self.size < len(SIZES) - 1)

    def resize_photos(self, step):
        self.size = min(max(self.size + step, 0), len(SIZES) - 1)
        self.win.settings["photo_size"] = self.size
        self.win.save_settings()
        self.grid.fit()
        self._refresh_buttons()

    def thumbnail(self, path):
        """The small picture, or None while it loads."""
        return self.thumbs.get(path)

    def _facts(self, it):
        """When and where, in a few words."""
        from .scan import parse_date
        d = parse_date(it.date)
        when = f"{d.day} {d:%B %Y, %H:%M}" if d else "No date"
        where = ", ".join(x for x in (it.place.get("city"), it.place.get("country")) if x) or ("" if it.gps else "No place")
        long = f"Video, {int(it.duration) // 60}:{int(it.duration) % 60:02}" if it.kind != "photo" else ""
        return " · ".join(x for x in (long, when, where) if x)

    def show_photo(self):
        path = self.current()
        if not path or path not in self._items:
            return
        it, junk = self._items[path], self.folder == "junk"
        if path != self._shown_path:
            self._shown_path = path
            if self.is_video(path):
                film_on(self, self.picture, path)
            else:
                self.picture.show_picture(load_pixmap(path, max(700, self.panel.width() * 2)), "This photo cannot be shown.")
            self.picture.setToolTip(path)
            self.name.say(it.path.name, path)
            self.facts.setText(self._facts(it))
        chips, kept, words = [], self.kept(path), self.words(path)
        for w in words:
            b = QPushButton(w)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(w in kept)
            if w not in kept:
                f = b.font()
                f.setStrikeOut(True)
                b.setFont(f)
            b.setFocusPolicy(Qt.TabFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("Click to leave this keyword out, click again to keep it.")
            b.clicked.connect(lambda _c=False, w=w: self.toggle_word(path, w))
            chips.append(b)
        typing = self.new_word.hasFocus()
        self.chips.set_parts(chips + [self.new_word])
        if typing:
            self.new_word.setFocus()
        self.words_title.setText("Keywords to add" if words else "Keywords")
        self.in_file.setText("Already in the file: {words}".format(words=", ".join(it.keywords)))
        v = self.score_of(path)
        self.score_view.setVisible(bool(v))
        if v:
            rows = [("Technique", v["technique"]), ("Composition", v["composition"]),
                    ("People", "nobody" if v["people"] is None else v["people"]), ("Emotion", v["emotion"])]
            self.score_view.show_score(v["score"], rows)
            self.score_view.setToolTip(self.score_text(path))
        marks, ideas = self.marks(path), self.ideas(path)
        for role, t in self.tiles.items():
            t.setChecked(role in marks)
            t.idea = role in ideas
            t.setToolTip(f"Suggested. Press {MARKS[role]} to accept." if t.idea and role not in marks else "")
            t.update()
        about = self.prop(path, P.ABOUT, LIVE + ("rejected",))
        said = it.about or (about.new if about else (self.win.answers.get(path) or {}).get("description") or "")
        self.about_photo.setText(said)
        self.about_photo.setVisible(bool(said))
        self.write_about.setVisible(about is not None and self.folder not in ("junk", "bin"))
        self.write_about.setChecked(about is not None and about.status != "rejected")
        failed = next((p for p in self._props.get(path, []) if p.status == "failed"), None)
        self.trouble.setText(result_text(failed) if failed else "")
        self.trouble.setVisible(bool(failed))
        might = self.session.might(path)
        find = self.session.finds.get(path) if junk else None
        self.why.setText(find.reason if find else f"May belong to {self.session.path_of(might[0]).name}. {might[1]}" if might else "")
        self.why.setVisible(bool(find or might))
        self.might_button.setVisible(bool(might))
        self.might_button.setText("Add it to that album")
        best = find.best if find else None
        self.best.setVisible(bool(best))
        self.best_title.setVisible(bool(best))
        if best:
            self.best_title.setText(f"The one to keep: {Path(best).name}")
            self.best.show_picture(load_pixmap(best, 500), Path(best).name)
        self.note.setVisible(junk)
        for w in (self.marks_row, self.words_title, self.chips):
            w.setVisible(not junk and self.folder != "bin")
        self.in_file.setVisible(bool(it.keywords) and not junk)


def proposal(path, value, old, album):
    why = "score" if not value["top"] else "score_place" if value["top_by"] == value["by"] else "score_compared"
    return P.Proposal(path, P.SCORE, value, old, why, dict(by=value["by"], top=value["top"], top_by=value["top_by"]),
                      group=album)
