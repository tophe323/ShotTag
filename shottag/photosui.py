"""The Photos page: one look at each photo gives keywords, a score and suggested marks (score.py); you
check them, mark the photo Favourite, Wallpaper, Cover... and approve it. Nothing is written before
Write. Everything also works by hand, without any AI.

What you approve is kept as proposals, like on the other pages: WORDS, SCORE, ROLES and FAVOURITE."""
from pathlib import Path
from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QStyledItemDelegate, QVBoxLayout, QWidget)
from . import ai, config, keys, proposals as P, score, suggest
from .i18n import N_, ntr, tr
from .sortui import ROLE_KEYS
from .theme import c
from .ui import result_text, why_text
from .errors import log
from .widgets import Busy, Flow, MarkTile, Picture, ScoreView, Segments, draw_icon, font, rounded, closes_busy

ENGINE_NAMES = {"claude": N_("Anthropic Claude: Haiku looks, Sonnet picks the top"),
                "gemini": N_("Google Gemini"), "local": N_("This computer: free, nothing is sent")}
FIELDS = {P.WORDS, P.SCORE, P.ROLES, P.FAVOURITE}
# The sections of the menu, by the kind the AI gave (score.KINDS); "twins" is found on this computer
SECTIONS = {"poor": N_("Worth deleting"), "meme": N_("Memes"), "screenshot": N_("Screenshots"),
            "twins": N_("Near-duplicates"), "document": N_("Documents")}
ABOUT = {
    "poor": N_("Blurred, dark, accidental or very low-scored photos. A photo you marked, as Favourite for instance, never shows here."),
    "meme": N_("Memes, forwarded pictures and greeting cards."),
    "screenshot": N_("Pictures of a phone or computer screen."),
    "twins": N_("Shots of the same scene taken moments apart. The best of each group comes first."),
    "document": N_("Receipts, tickets, labels, menus, signs: photographed to remember what they say."),
}
POOR = 30                                      # a score below this, when the AI did not say what kind of photo it is
FOLDER_SHARE, FOLDER_LEAST = 0.8, 3            # a folder is named when this share of its photos is worth deleting
LIVE = ("pending", "accepted", "failed")
CELL, PICTURE = QSize(186, 170), 118           # a photo's place in the grid, and the height of its picture


def load_pixmap(path, side):
    """A photo at most side pixels wide or high, upright; an empty one when it cannot be read."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > side:
        reader.setScaledSize(size.scaled(side, side, Qt.KeepAspectRatio))
    img = reader.read()
    if img.isNull():                            # HEIC and others Qt does not read
        try:
            from . import faces
            im = faces.load_image(path, side)
            img = QImage(im.tobytes(), im.width, im.height, 3 * im.width, QImage.Format_RGB888).copy()
        except Exception:
            return QPixmap()
    return QPixmap.fromImage(img)


class PhotoDelegate(QStyledItemDelegate):
    """A photo in the grid: its place in the top, its score, its marks, and a tick once approved."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, _option, _index):
        return QSize(self.page.grid.gridSize().width(), CELL.height())

    def paint(self, p, option, index):
        page, path = self.page, index.data(Qt.UserRole)
        r = QRectF(option.rect).adjusted(5, 5, -5, -5)
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(r, 14, 14)
        p.fillPath(shape, QColor(c("card")))
        p.save()
        p.setClipPath(shape)
        top = QRectF(r.x(), r.y(), r.width(), PICTURE)
        p.fillRect(top, QColor(c("track")))
        pix = page.thumbnail(path)
        if pix is not None and not pix.isNull():
            s = top.size().scaled(pix.width(), pix.height(), Qt.KeepAspectRatio)        # the middle of the photo
            p.drawPixmap(top, pix, QRectF((pix.width() - s.width()) / 2, (pix.height() - s.height()) / 2, s.width(), s.height()))
        p.restore()
        v, place = page.score_of(path), page.place(path)
        p.setFont(font(page, 13, QFont.Bold))
        if page.section == "twins":
            if page.best_of(path) == path:
                self.badge(p, tr("Best"), r.x() + 8, r.y() + 8, c("nav_on"), False)
        elif place:
            self.badge(p, str(place), r.x() + 8, r.y() + 8, c("nav_on"), False)
        if v:
            self.badge(p, str(v["score"]), r.right() - 8, r.y() + 8, c("badge"), True)
        line = QRectF(r.x() + 10, r.y() + PICTURE, r.width() - 20, r.height() - PICTURE)
        state, x = page.state(path), line.x()
        for role in page.marks(path):
            draw_icon(p, role, QRectF(x, line.center().y() - 8, 16, 16), c("accent"))
            x += 20
        p.setFont(font(page, 13))
        if x == line.x():
            p.setPen(QColor(c("hint")))
            name = p.fontMetrics().elidedText(Path(path).stem, Qt.ElideMiddle, int(line.width() - 22))
            p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, name)
        sign, colour = {"accepted": ("✓", "good"), "written": ("✓", "good"), "failed": ("!", "bad")}.get(state, ("", "hint"))
        p.setFont(font(page, 15, QFont.Bold))
        p.setPen(QColor(c(colour)))
        p.drawText(line, Qt.AlignRight | Qt.AlignVCenter, sign)
        if index.data(Qt.UserRole) in page.selected():
            strong = path == page.current()
            rounded(p, r, 14, None, QPen(QColor(c("mark")), 3 if strong else 2))
        p.restore()

    @staticmethod
    def badge(p, text, x, y, back, from_right):
        w = max(24, p.fontMetrics().horizontalAdvance(text) + 16)
        r = QRectF(x - w if from_right else x, y, w, 22)
        rounded(p, r, 11, back, QPen(QColor(c("on_solid")), 1))
        p.setPen(QColor(c("on_solid")))
        p.drawText(r, Qt.AlignCenter, text)


class Grid(QListWidget):
    """The photos. As many columns as fit; the cells share the width."""

    def __init__(self, page):
        super().__init__()
        self.setObjectName("photos")
        self.setViewMode(QListWidget.IconMode)
        self.setMovement(QListWidget.Static)
        self.setResizeMode(QListWidget.Adjust)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setMouseTracking(False)
        self.setItemDelegate(PhotoDelegate(page))
        self.fit()

    def fit(self):
        wide = max(self.viewport().width() - 2, CELL.width())
        self.setGridSize(QSize(wide // max(1, wide // CELL.width()), CELL.height()))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()


class PhotosPage(QWidget):
    def __init__(self, win, fields, grouping, title=""):
        super().__init__()
        self.win, self.fields, self._title = win, fields, title
        self._items, self._props = {}, {}               # {path: item}, {path: its proposals of this page}
        self._offered, self._ideas = {}, {}             # {path: keywords proposed}, {path: marks suggested}
        self._thumbs, self._wanted = {}, []
        self._album, self._order, self._selected = {}, [], set()
        self.section, self._twins, self._qualities = None, None, {}      # twins: {weaker photo: the best one}
        self._remembered, self._screens, self._album_before = {}, {}, None
        self._shown_path = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.analyse_button = QPushButton()
        self.analyse_button.setObjectName("primary")
        self.analyse_button.clicked.connect(lambda: self.win.analyse_photos())
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(self.analyse_button)
        lay.addLayout(head)
        self.albums = QComboBox()
        self.albums.setObjectName("album_choice")
        self.albums.setMinimumWidth(230)
        self.filter = Segments(("all", "review", "top5", "top10"), "all")
        bar = QHBoxLayout()
        bar.setSpacing(10)
        bar.addWidget(self.albums)
        bar.addWidget(self.filter)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.result = QLabel()
        self.result.setObjectName("hint")
        self.result.setWordWrap(True)
        self.result.hide()
        lay.addWidget(self.result)
        lay.addWidget(self._section_bar())
        self.empty = QLabel()
        self.empty.setObjectName("empty_step")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.grid = Grid(self)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self.empty, 1)
        body.addWidget(self.grid, 1)
        body.addWidget(self._panel())
        lay.addLayout(body, 1)
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._load_one)
        self.albums.currentIndexChanged.connect(self._new_view)
        self.filter.changed.connect(self._new_view)
        self.grid.itemSelectionChanged.connect(self._selection_changed)
        self.grid.currentItemChanged.connect(lambda *_: self.show_photo())
        for key, fn in [(k, lambda r=r: self.mark(r)) for r, k in ROLE_KEYS.items()]:
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        for key in ("Return", "Enter"):                 # on the photos only: in the keyword box, Enter adds the word
            sc = QShortcut(QKeySequence(key), self.grid)
            sc.setContext(Qt.WidgetShortcut)
            sc.activated.connect(self.approve)
        sc = QShortcut(QKeySequence(Qt.Key_Delete), self.grid)
        sc.setContext(Qt.WidgetShortcut)
        sc.activated.connect(self.delete)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._right_click)
        self.retranslate()

    # --- sections
    def _section_bar(self):
        """Above the photos of a section: what it holds, folders to empty, and the buttons."""
        self.bar = QWidget()
        self.bar.setObjectName("clear")
        lay = QVBoxLayout(self.bar)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.about = QLabel()
        self.about.setObjectName("hint")
        self.about.setWordWrap(True)
        self.folders_title, self.folders = QLabel(), Flow()
        self.folders_title.setObjectName("section")
        self.sort_button, self.suggest_button, self.delete_button = QPushButton(), QPushButton(), QPushButton()
        self.delete_button.setObjectName("danger")
        self.sort_button.clicked.connect(lambda: self.win.analyse_photos(again=self.unsorted()))
        self.suggest_button.clicked.connect(self.select_suggested)
        self.delete_button.clicked.connect(lambda: self.delete())
        row = QHBoxLayout()
        for b in (self.suggest_button, self.delete_button, self.sort_button):
            b.setFocusPolicy(Qt.TabFocus)
            row.addWidget(b)
        row.addStretch(1)
        for w in (self.about, self.folders_title, self.folders):
            lay.addWidget(w)
        lay.addLayout(row)
        self.bar.hide()
        return self.bar

    def set_section(self, key):
        """All photos (None), or one of SECTIONS, over every album."""
        if key == self.section:
            return
        if self.section is None:
            self._album_before = self.current_album()
        self.section = key
        self.filter.setVisible(key is None)
        self.bar.setVisible(key is not None)
        self.title.setText(tr(SECTIONS[key]) if key else tr(self._title))
        if key:
            self.albums.blockSignals(True)
            self.albums.setCurrentIndex(self.albums.count() - 1)       # "All albums", when there are several
            self.albums.blockSignals(False)
            if key == "twins" and self._twins is None and self._items:
                self.find_twins()
        else:
            back = self.albums.findData(self._album_before) if self._album_before else -1
            if back >= 0:
                self.albums.blockSignals(True)
                self.albums.setCurrentIndex(back)
                self.albums.blockSignals(False)
        self._new_view()

    def section_of(self, path):
        """The section a photo belongs to by itself, or None for a photo like the others."""
        v = self.score_of(path)
        kind = v.get("kind") if v else None
        if kind is None:
            if path not in self._screens:
                self._screens[path] = bool(suggest.is_screenshot(self._items[path]))
            kind = "screenshot" if self._screens[path] else "poor" if v and v["score"] < POOR else None
        if kind == "poor" and self.marks(path):
            return None
        return kind if kind in SECTIONS else None

    def counts(self):
        out = dict.fromkeys(SECTIONS, 0)
        for p in self._items:
            k = self.section_of(p)
            if k:
                out[k] += 1
        out["twins"] = sum(p in self._items for p in self._twins or {})
        return out

    def unsorted(self):
        """Photos the AI scored before it was asked what kind of picture they are."""
        return {p for p in self._items if self.score_of(p) and self.score_of(p).get("kind") is None}

    @closes_busy
    def find_twins(self):
        """Groups of near-identical photos, by comparing only those taken moments apart. On this computer."""
        from concurrent.futures import ThreadPoolExecutor
        from .sorting import instant
        timed = sorted(((instant(i), p) for p, i in self._items.items() if instant(i)), key=lambda x: x[0])
        near = set()
        for (t, p), (u, q) in zip(timed, timed[1:]):
            if (u - t).total_seconds() <= suggest.DUPLICATE_SECONDS:
                near |= {p, q}
        todo = sorted(near - set(self._qualities))
        dlg = Busy(tr("Comparing photos taken moments apart…"), tr("Stop"), 0, len(todo), self.win)
        dlg.show()
        try:
            with ThreadPoolExecutor(4) as pool:
                for k in range(0, len(todo), 16):
                    if dlg.wasCanceled():
                        return
                    chunk = todo[k:k + 16]
                    self._qualities.update(zip(chunk, pool.map(suggest.quality, chunk)))
                    dlg.setValue(k + len(chunk))
                    QApplication.processEvents()
        finally:
            dlg.close()
        found = suggest.near_duplicates(list(self._items.values()), {p: self._qualities.get(p) for p in self._items})
        groups = {}
        for weak, best in found.items():
            groups.setdefault(best, {best}).add(weak)
        self._twins = {}
        for g in groups.values():               # the AI's score decides, else the sharpest
            best = max(sorted(g), key=lambda p: ((self.score_of(p) or {"score": -1})["score"], self._qualities[p].sharpness))
            self._twins.update({p: best for p in g if p != best})

    def best_of(self, path):
        """The best photo of a photo's group of near-duplicates (itself when it is the best), else None."""
        twins = self._twins or {}
        return twins.get(path) or (path if path in twins.values() else None)

    def _section_paths(self):
        mine = self._album_paths()
        if self.section == "twins":
            groups = {}
            for p in mine:
                if self.best_of(p):
                    groups.setdefault(self.best_of(p), []).append(p)
            return [p for best in sorted(groups) if len(groups[best]) > 1
                    for p in sorted(groups[best], key=lambda p: (p != best, p))]
        return sorted(p for p in mine if self.section_of(p) == self.section)

    def poor_folders(self):
        """[(folder, how many are worth deleting, of how many photos)], the fullest first."""
        every, poor = {}, {}
        for p in self._items:
            f = str(Path(p).parent)
            every[f] = every.get(f, 0) + 1
            poor[f] = poor.get(f, 0) + (self.section_of(p) == "poor")
        out = [(f, poor[f], n) for f, n in every.items() if poor[f] >= max(FOLDER_LEAST, FOLDER_SHARE * n)]
        return sorted(out, key=lambda x: (-x[1], x[0]))

    def select_folder(self, folder):
        self.select(*(p for p in self._order if str(Path(p).parent) == folder))

    def select_suggested(self):
        """Every photo of the section; of near-duplicates, all but the best."""
        self.select(*(p for p in self._order if self.section != "twins" or self.best_of(p) != p))

    def not_this(self):
        """The AI was wrong: the selected photos leave this section."""
        paths = self._targets()
        for path in paths:
            if self.section == "twins":
                best = self.best_of(path)
                self._twins = {w: b for w, b in self._twins.items() if w != path and not (path == best and b == best)}
                continue
            v = self.score_of(path)
            if v:
                status = self._status(path)
                self._drop(path, P.SCORE)
                self._add(path, P.SCORE, {**v, "kind": "photo"}, self._items[path].score, status, "score")
                self._props[path][-1].why_args = dict(by=v["by"], top=v["top"], top_by=v["top_by"])
                kept = self.win.answers.get(path) or dict(words=self.kept(path), ideas=self.ideas(path))
                self.win.answers.put(path, {**kept, "score": {**v, "kind": "photo"}})
            else:
                self._screens[path] = False
        self._changed(rebuild=True)
        self.win.mark_steps()

    def _show_section(self):
        """The bar's texts and buttons."""
        if not self.section:
            return
        self.about.setText(tr(ABOUT[self.section]))
        folders = self.poor_folders()[:8] if self.section == "poor" else []
        parts = []
        for folder, bad, n in folders:
            b = QPushButton(f"{Path(folder).name}  {bad}/{n}")
            b.setToolTip(tr("Selects the photos of {folder}").format(folder=folder))
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda _c=False, f=folder: self.select_folder(f))
            parts.append(b)
        self.folders_title.setText(tr("Folders where nearly everything is worth deleting"))
        self.folders_title.setVisible(bool(folders))
        self.folders.setVisible(bool(folders))
        self.folders.set_parts(parts)
        n = len(self.unsorted())
        self.sort_button.setVisible(bool(n) and self.section != "twins" and self.win.settings["score_ai"] != "local")
        self.sort_button.setText(ntr("Sort {n} photo done before…", "Sort {n} photos done before…", n).format(n=n))
        self.sort_button.setToolTip(tr("The AI scored them before these sections existed. You see the cost first."))
        self.suggest_button.setText(tr("Select all but the best") if self.section == "twins" else tr("Select all"))
        self.suggest_button.setEnabled(bool(self._order))

    # --- deleting, and the right-click menu
    def menu(self):
        n = len(self._targets())
        m = QMenu(self)
        m.addAction(tr("Open its folder"), self.open_folder)
        if self.section:
            m.addAction(tr("Not one of these: take it out"), self.not_this)
        m.addSeparator()
        m.addAction(self._delete_text(n) + "\t" + tr("Del"), self.delete)
        return m

    @staticmethod
    def _delete_text(n):
        return ntr("Delete {n} photo…", "Delete {n} photos…", n).format(n=n) if n else tr("Delete…")

    def _right_click(self, pos):
        if self.grid.itemAt(pos) and self._targets():
            self.menu().exec(self.grid.viewport().mapToGlobal(pos))

    def open_folder(self):
        """The photo's folder in Windows Explorer, with the photo selected."""
        import subprocess
        if self._targets():
            subprocess.Popen(["explorer", "/select,", self._targets()[0]])

    def ask_delete(self, text):
        return QMessageBox.question(self.win, tr("Delete"), text) == QMessageBox.Yes

    def delete(self, confirm=None):
        """The selected photos go to the Recycle Bin, after one question."""
        paths, order = self._targets(), list(self._order)
        if not paths:
            return None
        after = order[max(order.index(p) for p in paths) + 1:] + order[:order.index(paths[0])][::-1]
        done = self.win.delete_files(paths, confirm or self.ask_delete)
        nxt = next((p for p in after if p in self._order), None)
        if done and nxt and not self._selected & set(paths):
            self.select(nxt)
        self.grid.setFocus()
        return done

    # --- answers of the AI kept from last time
    def remember(self, items):
        """Proposals from the answers not written yet; offer_remembered() then adds their keywords."""
        self._remembered = {}
        out = []
        for it in items:
            a = self.win.answers.get(it.path) if it.kind == "photo" else None
            if a and a.get("score") and a["score"] != it.score:
                self._remembered[str(it.path)] = (a.get("words") or [], a.get("ideas") or [])
                out.append(proposal(str(it.path), a["score"], it.score, score.album_of(it)))
        return out

    def offer_remembered(self):
        for path, (words, ideas) in self._remembered.items():
            self.offer(path, words, ideas)
        if self._remembered:
            self._remembered = {}
            self.win.set_proposals(self.win.proposals)

    def _panel(self):
        """The photo chosen: keywords, score, marks, and the two buttons that go on."""
        self.panel = QFrame()
        self.panel.setObjectName("card")
        self.panel.setFixedWidth(390)
        outer = QVBoxLayout(self.panel)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)
        self.picture = Picture(208)
        outer.addWidget(self.picture)
        self.words_title, self.marks_title = QLabel(), QLabel()
        for t in (self.words_title, self.marks_title):
            t.setObjectName("section")
        self.chips = Flow()
        self.new_word = QLineEdit()
        self.new_word.setObjectName("newWord")
        self.new_word.setMinimumWidth(190)
        self.new_word.returnPressed.connect(self._typed)
        self.in_file = QLabel()
        self.in_file.setObjectName("fieldNote")
        self.in_file.setWordWrap(True)
        self.score_view = ScoreView()
        self.tiles = {}
        grid = QGridLayout()
        grid.setSpacing(8)
        for n, role in enumerate(("Favourite", "Wallpaper", "Cover", "Print", "Share", "Private")):
            t = MarkTile(role, ROLE_KEYS[role])
            t.setObjectName("mark_" + role.lower())
            t.clicked.connect(lambda _c=False, r=role: self.mark(r))
            self.tiles[role] = t
            grid.addWidget(t, n // 3, n % 3)
        self.score_rule = self._rule()
        inner = QWidget()
        inner.setObjectName("clear")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(8)
        for w in (self.words_title, self.chips, self.in_file, self.score_rule, self.score_view, self._rule(), self.marks_title):
            il.addWidget(w)
        il.addLayout(grid)
        il.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.setWidget(inner)
        scroll.viewport().setObjectName("clear")
        outer.addWidget(scroll, 1)
        self.skip_button, self.approve_button = QPushButton(), QPushButton()
        self.approve_button.setObjectName("primary")
        self.skip_button.clicked.connect(self.skip)
        self.approve_button.clicked.connect(self.approve)
        for b in (self.skip_button, self.approve_button):
            b.setFocusPolicy(Qt.TabFocus)               # a click leaves the keys with the photos
        row = QHBoxLayout()
        row.addWidget(self.skip_button)
        row.addWidget(self.approve_button, 1)
        outer.addLayout(row)
        return self.panel

    def resizeEvent(self, ev):
        """The photo gives way, so that the six marks stay in sight on a low window."""
        super().resizeEvent(ev)
        self.picture.setFixedHeight(min(max(self.height() - 590, 110), 280))

    @staticmethod
    def _rule():
        line = QFrame()
        line.setObjectName("rule")
        return line

    # --- albums
    def members(self):
        """{album folder: its photos}"""
        out = {}
        for i in self.win.items:
            if i.kind == "photo":
                out.setdefault(score.album_of(i), []).append(i)
        return out

    def current_album(self):
        """The album chosen, or None for all of them."""
        return self.albums.currentData()

    def _album_paths(self):
        """The photos of the album chosen (or of all)."""
        chosen = self.current_album()
        return [p for p in self._items if chosen is None or self._album[p] == chosen]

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
        if self.place(path) == 1 and not any("Cover" in self.file_marks(p) for p in self._items if self._album[p] == self._album[path]):
            out.add("Cover")
        return P.check_roles(out)

    def score_of(self, path):
        p = self.prop(path, P.SCORE, LIVE + ("written",))
        return p.new if p else self._items[path].score

    def place(self, path):
        v = self.score_of(path)
        return v["top"] if v else None

    def values(self, items):
        return {str(i.path): self.score_of(str(i.path)) for i in items if self.score_of(str(i.path))}

    def score_text(self, path):
        """Who gave the score, and the place."""
        v = self.score_of(path)
        return why_text(proposal(path, v, None, "")) if v else ""

    def top_paths(self, n=score.TOP):
        """The best of the album, first place first (of each album, when all are shown)."""
        placed = sorted((self._album[p], self.place(p), p) for p in self._album_paths() if self.place(p))
        return [p for _a, k, p in placed if k <= n]

    def shown(self, which=None):
        """The photos of the view chosen, in order."""
        if self.section and which is None:
            return self._section_paths()
        which = which or self.filter.value()
        if which in ("top5", "top10"):
            return self.top_paths(int(which[3:]))
        paths = sorted(self._album_paths(), key=lambda p: (-(self.score_of(p) or {"score": -1})["score"], p))
        return [p for p in paths if self.state(p) in ("pending", "failed")] if which == "review" else paths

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

    def _selection_changed(self):
        self._selected = {i.data(Qt.UserRole) for i in self.grid.selectedItems()}
        self.grid.viewport().update()
        self._refresh_buttons()

    def _targets(self):
        """What a key or a button acts on: the photos selected, the current one first."""
        cur = self.current()
        chosen = [p for p in self._order if p in self._selected]
        return ([cur] if cur in chosen else []) + [p for p in chosen if p != cur]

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
        """A change to a photo you already approved needs no second yes."""
        return "accepted" if self.state(path) == "accepted" else "pending"

    def set_marks(self, path, roles, status=None):
        status = status or self._status(path)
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

    def mark(self, role):
        """Marks the photos selected, or takes the mark away when all of them have it. One cover at a time."""
        paths = self._targets()[:1] if role == "Cover" else self._targets()
        if not paths:
            return
        take = all(role in self.marks(p) for p in paths)
        for p in paths:
            self.set_marks(p, set(self.marks(p)) - {role} if take else set(self.marks(p)) | {role})
            if self.state(p) == "accepted":
                self._one_cover(p)
        self._changed()

    def _one_cover(self, path):
        """An album has one cover: approving a new one takes the mark from the other."""
        if "Cover" in self.marks(path):
            for p in self._items:
                if p != path and self._album[p] == self._album[path] and "Cover" in self.marks(p):
                    self.set_marks(p, set(self.marks(p)) - {"Cover"}, "accepted")

    def set_words(self, path, kept, status=None):
        status = status or self._status(path)
        self._drop(path, P.WORDS)
        kept = [w for w in self.words(path) if w in kept]
        if kept:
            self._add(path, P.WORDS, kept, list(self._items[path].keywords), status)

    def toggle_word(self, path, word):
        kept = self.kept(path)
        self.set_words(path, [w for w in kept if w != word] if word in kept else kept + [word])
        self._changed()

    def add_word(self, path, text):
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

    def forget(self):
        """Another folder is read: nothing known here applies any more."""
        self._offered, self._ideas = {}, {}
        self._thumbs, self._wanted = {}, []
        self._twins, self._qualities, self._screens = None, {}, {}
        self.result.hide()

    def suggest(self, path, role):
        self._ideas.setdefault(path, set()).add(role)

    # --- yes, or later
    def approve(self):
        paths = self._targets()
        self._approve(paths)
        self._go_on(paths)

    def _approve(self, paths):
        for path in paths:
            for p in self._props.get(path, []):
                if p.status in ("pending", "failed"):
                    p.status = "accepted"
            self._one_cover(path)

    def approve_all(self):
        """Every photo of this view that waits for a yes."""
        self._approve([p for p in self._order if self.state(p) in ("pending", "failed")])
        self._go_on([])

    def skip(self):
        """Leaves the photos to review, and goes on. An approval is taken back."""
        paths = self._targets()
        for path in paths:
            for p in self._props.get(path, []):
                if p.status == "accepted":
                    p.status = "pending"
        self._go_on(paths)

    def _go_on(self, paths):
        order = list(self._order)
        after = order[max(order.index(p) for p in paths) + 1:] if paths else []
        self._changed(rebuild=self.filter.value() == "review")
        nxt = next((p for p in after if p in self._order), None) or (self._order[0] if paths and self._order and not after else None)
        if nxt and paths:
            self.select(nxt)
        self.show_photo()

    def _changed(self, rebuild=False):
        P.number(self.win.proposals)
        if rebuild:
            self._fill()
        self.show_photo()
        self.grid.viewport().update()
        self._refresh_buttons()
        self.win.update_write_button()

    # --- on screen
    def retranslate(self):
        self.title.setText(tr(SECTIONS[self.section]) if self.section else tr(self._title))
        self.analyse_button.setText(tr("Analyse the photos…"))
        self.filter.set_texts([tr("All"), tr("To review"), tr("Top {n}").format(n=5), tr("Top {n}").format(n=10)])
        last = self.albums.count() - 1
        if last > 0 and self.albums.itemData(last) is None:
            self.albums.setItemText(last, tr("All albums"))
        self.new_word.setPlaceholderText(tr("Add a keyword"))
        self.words_title.setText(tr("Suggested keywords"))
        for role, t in self.tiles.items():
            t.setText(tr(P.ROLE_NAMES[role]))
        self.skip_button.setText(tr("Skip"))
        self.approve_button.setText(tr("Approve and next (Enter)"))
        self.grid.setToolTip(tr("Ctrl or Shift chooses several photos: a mark or a yes then counts for all of them."))
        self.reload()

    def reload(self):
        """The photos or the proposals changed."""
        members = self.members()
        self._items = {str(i.path): i for v in members.values() for i in v}
        self._album = {str(i.path): a for a, v in members.items() for i in v}
        self._props = {}
        for p in self.mine():
            if p.path in self._items:
                self._props.setdefault(p.path, []).append(p)
        folders = sorted(members)
        if [self.albums.itemData(i) for i in range(self.albums.count())] != folders + [None] * (len(folders) > 1):
            keep = self.current_album()
            self.albums.blockSignals(True)
            self.albums.clear()
            for f in folders:
                self.albums.addItem(Path(f).name or f, f)
            if len(folders) > 1:
                self.albums.addItem(tr("All albums"), None)
            self.albums.setCurrentIndex(folders.index(keep) if keep in folders else 0 if folders else -1)
            self.albums.blockSignals(False)
        self._fill()
        self.show_photo()
        self._refresh_buttons()

    def update_counts(self):
        self.reload()

    def _new_view(self, *_):
        self._fill()
        if self._order:
            self.select(self._order[0])
        self.show_photo()
        self._refresh_buttons()

    def _fill(self):
        """The grid follows the album and the view; what was selected stays selected."""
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
        empty = not order
        self.empty.setVisible(empty)
        self.grid.setVisible(not empty)
        self.panel.setVisible(not empty)
        which = self.filter.value()
        self.empty.setText("" if not empty else
                           tr("No photo here yet. Choose a folder first.") if not self._items else
                           tr("Nothing here.") if self.section else
                           tr("Nothing left to review here.") if which == "review" else
                           tr("No score yet. Press Analyse the photos: the best ones then show here."))
        self.grid.viewport().update()
        self._show_section()

    def _refresh_buttons(self):
        n = len(self._selected)
        self.delete_button.setEnabled(bool(n))
        self.delete_button.setText(self._delete_text(n))
        waiting = any(self.state(p) in ("pending", "failed") for p in self._order)
        if hasattr(self.win, "approve_all_button"):
            self.win.approve_all_button.setEnabled(waiting)
        self.analyse_button.setEnabled(bool(self._items))
        n = len(self._selected)
        self.approve_button.setText(tr("Approve and next (Enter)") if n < 2 else tr("Approve the {n} photos (Enter)").format(n=n))

    def thumbnail(self, path):
        """The small picture, or None while it loads."""
        if path not in self._thumbs:
            if path not in self._wanted:
                self._wanted.append(path)
            if not self._timer.isActive():
                self._timer.start()
            return None
        return self._thumbs[path]

    def _load_one(self):
        if not self._wanted:
            self._timer.stop()
            return
        path = self._wanted.pop()                       # the last ones asked for are the ones on screen
        self._thumbs[path] = load_pixmap(path, 320)
        self.grid.viewport().update()

    def show_photo(self):
        path = self.current()
        if not path or path not in self._items:
            return
        if path != self._shown_path:
            self._shown_path = path
            self.picture.show_picture(load_pixmap(path, 900), Path(path).name)
            self.picture.setToolTip(path)
        chips, kept = [], self.kept(path)
        for w in self.words(path):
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
            b.setToolTip(tr("Click to leave this keyword out, click again to keep it."))
            b.clicked.connect(lambda _c=False, w=w: self.toggle_word(path, w))
            chips.append(b)
        self.chips.set_parts(chips + [self.new_word])
        there = self._items[path].keywords
        self.in_file.setVisible(bool(there))
        self.in_file.setText(tr("Already in the file: {words}").format(words=", ".join(there)))
        v = self.score_of(path)
        self.score_view.setVisible(bool(v))
        self.score_rule.setVisible(bool(v))
        if v:
            rows = [(tr("Technique"), v["technique"]), (tr("Composition"), v["composition"]),
                    (tr("People"), tr("nobody, not counted") if v["people"] is None else v["people"]), (tr("Emotion"), v["emotion"])]
            self.score_view.show_score(v["score"], rows)
            self.score_view.setToolTip(self.score_text(path))
        marks, ideas = self.marks(path), self.ideas(path)
        for role, t in self.tiles.items():
            t.setChecked(role in marks)
            t.idea = role in ideas
            t.setToolTip(tr("Suggested") if t.idea and role not in marks else "")
            t.update()
        waiting = [r for r in ideas if r not in marks]
        failed = next((p for p in self._props.get(path, []) if p.status == "failed"), None)
        self.marks_title.setText(result_text(failed) if failed else
                                 tr("Mark as (dashed: suggested)") if waiting else tr("Mark as"))


def question(win, est, already):
    """What the user says yes or no to: how many photos, to whom, what is visible on them, the cost."""
    label = ai.PROVIDERS[est.engine]["label"]
    lines = [ntr("Send {n} photo to {ai} ({model}) for keywords, a score and suggested marks?",
                 "Send {n} photos to {ai} ({model}) for keywords, a score and suggested marks?", len(est.paths)).format(n=len(est.paths), ai=label, model=est.model)]
    if est.compared:
        lines.append(tr("Then {model} compares each album's best photos ({n} in all) and sets its top.").format(
            model=score.SONNET, n=est.compared))
    if already:
        lines.append(ntr("{n} photo already done: not sent again.", "{n} photos already done: not sent again.",
                         already).format(n=already))
    lines += ["", tr("Estimated cost: about {usd} US dollars, {most} if every answer were as long as allowed.").format(
        usd=f"{est.usd:.2f}", most=f"{est.usd_max:.2f}"), "",
        tr("Photos of people go to {ai} with their faces visible: the score needs them. Each photo is sent at most {side} "
           "pixels wide, without its metadata, its file name or anyone's name. The face recognition data stays on this "
           "computer.").format(ai=label, side=score.SIDE)]
    return "\n".join(lines)


def ask_done(win, text):
    """Photos already done: "skip", "again", or None to do nothing."""
    box = QMessageBox(QMessageBox.Question, tr("Photos"), text, parent=win)
    skip = box.addButton(tr("Skip them"), QMessageBox.AcceptRole)
    again = box.addButton(tr("Do them again"), QMessageBox.DestructiveRole)
    box.addButton(QMessageBox.Cancel)
    box.setDefaultButton(skip)
    box.exec()
    return {skip: "skip", again: "again"}.get(box.clickedButton())


@closes_busy
def run(win, page, confirm=None, transport=None, compare=None, choose=None, again=False):
    """Looks at the photos of the chosen album (or of all of them), after a yes when something is sent.
    Keywords and scores become proposals. Returns how many photos were done, or None when nothing
    was started. Photos already done are skipped, unless choose(text) answers "again" or again names
    them (a set of paths)."""
    members = page.members()
    chosen = page.current_album()
    albums = {k: v for k, v in members.items() if chosen is None or k == chosen}
    if not albums:
        return None
    engine = win.settings["score_ai"]
    model = score.model_of(engine, win.settings["gemini_model"])
    fresh = {p.path for p in page.mine() if p.field == P.SCORE and p.status in LIVE and p.new["by"] == model}
    todo = {k: [i for i in v if score.needs(i, model) and str(i.path) not in fresh] for k, v in albums.items()}
    ready = {str(i.path) for v in todo.values() for i in v}
    done_before = [i for v in albums.values() for i in v if str(i.path) not in ready]
    if done_before and not again and (choose or not confirm):
        cost = score.estimate(done_before, [], engine, model).usd
        text = ntr("{n} photo here was already done by the AI.", "{n} photos here were already done by the AI.",
                   len(done_before)).format(n=len(done_before))
        if engine != "local":
            text += "\n" + tr("Skipping saves about {usd} US dollars.").format(usd=f"{cost:.2f}")
        if any(str(i.path) in page.unsorted() for i in done_before):
            text += "\n\n" + tr("Some were done before the sections existed (worth deleting, memes, screenshots, documents): "
                               "doing them again sorts them too.")
        answer = choose(text) if choose else ask_done(win, text)
        if not answer:
            return None
        again = {str(i.path) for i in done_before} if answer == "again" else False
    elif again:
        ready = set()                               # only the ones named
    if again:
        todo = {k: [i for i in v if str(i.path) in ready or str(i.path) in again] for k, v in albums.items()}
    albums = {k: v for k, v in albums.items() if todo[k]}
    n = sum(map(len, todo.values()))
    page.result.setVisible(not n)
    page.result.setText(tr("Every photo here is already done. Nothing was sent."))
    if not n:
        return 0
    key, yes = "", {}
    if engine != "local":
        key = keys.get(engine)
        if not key:
            QMessageBox.warning(win, tr("Photos"),
                                tr("Add your {ai} key in Settings first.").format(ai=ai.PROVIDERS[engine]["label"]))
            return None
        yes = {k: score.estimate(todo[k], albums[k], engine, model) for k in albums}
        whole = score.Estimate(engine, model, [p for e in yes.values() for p in e.paths], [],
                               sum(e.compared for e in yes.values()), sum(e.usd for e in yes.values()),
                               sum(e.usd_max for e in yes.values()))
        text = question(win, whole, sum(map(len, albums.values())) - n)
        if not (confirm(text) if confirm else QMessageBox.question(win, tr("Photos"), text) == QMessageBox.Yes):
            return None
        yes = {k: ai.approve(e) for k, e in yes.items()}
    log.info("Analysing %d photos with %s", n, model)
    dlg = Busy(tr("Looking at your photos…"), tr("Stop"), 0, n, win)
    dlg.show()
    QApplication.processEvents()
    done, scored, errors, new, found, trouble = 0, 0, {}, [], {}, None

    def progress(i, _total):
        dlg.setValue(done + i)
        QApplication.processEvents()
    def keep(path, value, words, ideas):         # at once: an answer paid for is never lost
        win.answers.put(path, dict(score=value, words=words, ideas=ideas))
    for album, items in albums.items():
        if engine == "local":
            model_here, index = win.tagger(), win.search_index()       # its keywords come from the search index
            index.update(todo[album], model_here, progress, dlg.wasCanceled)
            got, bad = score.score_local(todo[album], model_here, progress, dlg.wasCanceled)
            for i in todo[album]:
                if str(i.path) in got and P.needs(i, "seen"):
                    found[str(i.path)] = ([tr(k) for k in index.keywords(i.path)], [])
                    i.ran.add("seen")
        else:
            got, seen, bad = score.score(todo[album], yes[album], key, transport, progress, dlg.wasCanceled, keep)
            found.update(seen)
        done += len(todo[album])
        scored += len(got)
        errors.update(bad)
        values = {p: v for p, v in page.values(items).items() if v["by"] == model}
        values.update(got)
        stopped = dlg.wasCanceled() or len(bad) >= score.GIVE_UP and len(got) + len(bad) < len(todo[album])
        if got:
            order, by = score.by_score(values), model
            if engine == "claude" and len(values) > 1 and not stopped:
                dlg.setLabelText(tr("Comparing the best photos…"))
                QApplication.processEvents()
                try:
                    order, by = score.compare(items, values, yes[album], key, compare), score.SONNET
                except Exception as e:
                    trouble = f"{type(e).__name__}: {e}"
                dlg.setLabelText(tr("Looking at your photos…"))
            values = score.with_places(values, order, by)
            old = {str(i.path): i.score for i in items}
            new += [proposal(p, v, old[p], album) for p, v in values.items() if v != old[p]]
            for p, v in values.items():             # with its place in the top
                if v != old[p]:
                    words, ideas = found.get(p) or ((win.answers.get(p) or {}).get("words") or [], page._ideas.get(p, ()))
                    keep(p, v, words, list(ideas))
        if stopped:
            break
    dlg.close()
    log.info("Analysed %d, %d errors%s", scored, len(errors), ": " + str(next(iter(errors.values()))) if errors else "")
    replaced = {p.path for p in new}
    win.set_proposals([p for p in win.proposals if p.field != P.SCORE or p.path not in replaced] + new)
    for path, (words, ideas) in found.items():
        page.offer(path, words, ideas)
    win.set_proposals(win.proposals)
    if page._twins is not None:
        page.find_twins()                           # the best of each group may have changed
    page._new_view()
    win.mark_steps()
    said = [ntr("{n} photo done.", "{n} photos done.", scored).format(n=scored)]
    if errors:
        said.append(ntr("{n} photo could not be done: {error}", "{n} photos could not be done: {error}",
                        len(errors)).format(n=len(errors), error=next(iter(errors.values()))))
    if trouble:
        said.append(tr("The comparison failed, so the top follows the scores: {error}").format(error=trouble))
    page.result.setText("  ".join(said))
    page.result.show()
    return scored


def proposal(path, value, old, album):
    why = "score" if not value["top"] else "score_place" if value["top_by"] == value["by"] else "score_compared"
    return P.Proposal(path, P.SCORE, value, old, why, dict(by=value["by"], top=value["top"], top_by=value["top_by"]),
                      group=album)
