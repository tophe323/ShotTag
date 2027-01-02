"""The parts of the ORB look that Qt does not have: the menu's rows and groups, the Auto / Light / Dark
switch, keyword chips, the marks, the score. Each paints with theme.c(), so it follows the look."""
import functools
from PySide6.QtCore import QTimer, QByteArray, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)
from .theme import c

# One outline set: 24 x 24, stroke 1.8
ICONS = {
    "done": "M5 12.5l4.5 4.5L19 7.5",
    "video": "M8 5.5l11 6.5-11 6.5z",
    "folder": "M3 6h6l2 2h10v11H3z",
    "photo": "M3 6h18v13H3zM3 16l5-5 4 4 3-3 6 5M15.5 9.5h.01",
    "date": "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5",
    "place": "M12 21s7-6 7-11a7 7 0 0 0-14 0c0 5 7 11 7 11zM12 10h.01",
    "people": "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3 20c0-4 3-6 6-6s6 2 6 6M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14c2 .8 3 3 3 6",
    "album": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "journal": "M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4M12 8v4l3 2",
    "search": "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M15.5 15.5 20 20",
    "coffee": "M4 9h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 10h2a2.5 2.5 0 0 1 0 5h-2M8 3v3M13 3v3",
    "settings": "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4",
    "expand": "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
    "close": "M6 6l12 12M18 6L6 18",
    "Favourite": "M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9L3.5 9.7l5.9-.8z",
    "Wallpaper": "M3 5h18v11H3zM9 20h6M12 16v4",
    "Cover": "M5 4h14v16H5zM8 8h8M8 11h5",
    "Print": "M7 9V4h10v5M7 17H4V9h16v8h-3M7 14h10v6H7z",
    "Share": "M12 15V4M8 7.5 12 4l4 3.5M5 12v8h14v-8",
    "Private": "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
}


def draw_icon(painter, name, rect, colour):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="none" '
           f'stroke="{colour}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(rect))


def font(widget, px, weight=QFont.Normal):
    f = QFont(widget.font())
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def rounded(painter, rect, radius, fill=None, pen=None):
    painter.setPen(pen or Qt.NoPen)
    painter.setBrush(QColor(fill) if fill else Qt.NoBrush)
    painter.drawRoundedRect(QRectF(rect), radius, radius)


class NavItem(QPushButton):
    """A row of the menu: icon, name, and how many things wait there (or a tick when all is done)."""

    def __init__(self, icon=None, index=0, sub=False):
        super().__init__()
        self.icon_name, self.index, self.sub = icon, index, sub
        self.section = None                 # a section of the Photos page, for its rows
        self.on, self.note = False, ""
        self.setFixedHeight(32)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def show_state(self, on, note=""):
        self.on, self.note = on, note
        self.setAccessibleName(f"{self.text()} {note}".strip())
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        if self.on:
            rounded(p, r, 10, c("nav_on"))
        elif self.underMouse() and self.isEnabled():
            rounded(p, r, 10, c("nav_hover"))
        if self.hasFocus():
            rounded(p, QRectF(r).adjusted(1, 1, -1, -1), 9, None, QPen(QColor(c("nav_group")), 2))
        fore = c("on_solid") if self.on else c("nav_text" if self.isEnabled() else "nav_hint")
        x = 10
        if self.icon_name:
            draw_icon(p, self.icon_name, QRect(x, 6, 20, 20), fore)
        x += 30
        p.setFont(font(self, 12))
        side = p.fontMetrics().horizontalAdvance(self.note) + 8 if self.note else 0
        p.setPen(QColor(fore if self.on else c("nav_hint")))
        p.drawText(r.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter, self.note)
        p.setFont(font(self, 13 if self.sub else 14, QFont.DemiBold if self.on else QFont.Normal))
        p.setPen(QColor(fore))
        room = r.adjusted(x, 0, -10 - side, 0)
        p.drawText(room, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(self.text(), Qt.ElideRight, room.width()))


class NavGroup(QWidget):
    """A group of the menu: an orange title, its pages, and the thin line that ties them together."""

    def __init__(self, items):
        super().__init__()
        self.title = QLabel()
        self.title.setObjectName("navGroup")
        f = self.title.font()
        f.setLetterSpacing(QFont.PercentageSpacing, 109)
        self.title.setFont(f)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.title)
        self.body = QWidget()
        rows = QVBoxLayout(self.body)
        rows.setContentsMargins(28, 0, 0, 0)
        rows.setSpacing(1)
        for i in items:
            rows.addWidget(i)
        lay.addWidget(self.body)

    def set_title(self, text):
        self.title.setText(text.upper())

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setPen(QPen(QColor(c("nav_group")), 1))
        g = self.body.geometry()
        p.drawLine(QPointF(19.5, g.top()), QPointF(19.5, g.bottom()))


class Segments(QFrame):
    """A few choices side by side, one of them chosen."""
    changed = Signal(object)

    def __init__(self, keys, value):
        super().__init__()
        self.setObjectName("segments")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for k in keys:
            b = QPushButton()
            b.setObjectName("segment")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda _c=False, k=k: self.changed.emit(k))
            self.group.addButton(b)
            self.buttons[k] = b
            lay.addWidget(b)
        self.select(value)

    def value(self):
        """The one chosen, or None when a question is not answered yet."""
        return next((k for k, b in self.buttons.items() if b.isChecked()), None)

    def select(self, key):
        """Shows this choice, or none of them, without telling anyone."""
        self.group.setExclusive(False)
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        self.group.setExclusive(True)

    def choose(self, key):
        self.buttons[key].setChecked(True)
        self.changed.emit(key)

    def set_texts(self, texts):
        for b, t in zip(self.buttons.values(), texts):
            b.setText(t)
            b.ensurePolished()
            bold = QFont(b.font())                  # the chosen one is bold: its room is kept, so nothing moves or is cut
            bold.setWeight(QFont.DemiBold)
            b.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(t) + 30)

    def showEvent(self, ev):
        """The font of the app is known only now: made before, the room for the bold text was too small."""
        super().showEvent(ev)
        if self.texts()[0]:
            self.set_texts(self.texts())

    def texts(self):
        return [b.text() for b in self.buttons.values()]


class Flow(QWidget):
    """Widgets one after the other, on as many lines as they need."""
    GAP = 6

    def __init__(self):
        super().__init__()
        self.parts = []
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_parts(self, parts):
        for w in self.parts:
            if w not in parts:
                w.hide()
                w.deleteLater()
        self.parts = parts
        for w in parts:
            w.setParent(self)
            w.show()
        self.arrange()

    def arrange(self):
        self.setFixedHeight(self._place())

    def _place(self):
        x = y = high = 0
        for w in self.parts:
            s = w.sizeHint()
            s = QSize(min(max(s.width(), w.minimumWidth()), self.width()), s.height())
            if x and x + s.width() > self.width():
                x, y, high = 0, y + high + self.GAP, 0
            w.setGeometry(x, y, s.width(), s.height())
            x, high = x + s.width() + self.GAP, max(high, s.height())
        return max(y + high, 1)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            self._place()
            # the height waits for the final width: a page being laid out is narrow for a moment, and the
            # window would grow for rows that are not needed and never shrink back
            QTimer.singleShot(0, self, self.arrange)


class MarkTile(QPushButton):
    """A mark to give or take away. A dashed outline: the AI suggests it."""

    def __init__(self, role, key):
        super().__init__()
        self.role, self.key, self.idea = role, key, False
        self.setCheckable(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(80)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked()
        back = c("solid") if on else c("button_hover") if self.underMouse() and self.isEnabled() else c("button")
        pen = QPen(QColor(c("mark")), 2) if self.hasFocus() else \
            QPen(QColor(c("mark")), 1.5, Qt.DashLine) if self.idea and not on else None
        rounded(p, r, 14, back, pen)
        fore = c("off") if not self.isEnabled() else c("on_solid") if on else c("text")
        draw_icon(p, self.role, QRectF(r.center().x() - 10, 9, 20, 20), fore)
        p.setPen(QColor(fore))
        p.setFont(font(self, 13))
        p.drawText(r.adjusted(4, 30, -4, -4), Qt.AlignHCenter | Qt.AlignVCenter, self.text())
        p.setFont(font(self, 11, QFont.DemiBold))
        p.setPen(QColor(fore if on or not self.isEnabled() else c("hint")))
        p.drawText(r.adjusted(0, 5, -9, 0), Qt.AlignRight | Qt.AlignTop, self.key)


class ScoreView(QWidget):
    """The score out of 100 and its four parts out of 25."""

    def __init__(self):
        super().__init__()
        self.total, self.rows = None, []
        self.setFixedHeight(88)

    def show_score(self, total, rows):
        """rows: (name, value, or a text when it does not count)."""
        self.total, self.rows = total, rows
        self.setAccessibleName(f"{total}/100: " + ", ".join(f"{n} {v}" for n, v in rows))
        self.update()

    def paintEvent(self, _ev):
        if self.total is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        big, small = font(self, 34, QFont.Bold), font(self, 13)
        p.setFont(big)
        p.setPen(QColor(c("text")))
        wide = p.fontMetrics().horizontalAdvance(str(self.total))
        base = self.height() // 2 + p.fontMetrics().capHeight() // 2
        p.drawText(0, base, str(self.total))
        p.setFont(small)
        p.setPen(QColor(c("hint")))
        p.drawText(wide + 4, base, "/100")
        x, step = 104, self.height() / max(len(self.rows), 1)
        names = max([p.fontMetrics().horizontalAdvance(n) for n, _v in self.rows] + [0]) + 10
        for k, (name, v) in enumerate(self.rows):
            line = QRectF(x, k * step, self.width() - x, step)
            p.setPen(QColor(c("text")))
            p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, name)
            if isinstance(v, str):
                p.setPen(QColor(c("hint")))
                p.drawText(line.adjusted(names, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, v)
                continue
            p.drawText(line, Qt.AlignRight | Qt.AlignVCenter, str(v))
            bar = QRectF(x + names, line.center().y() - 3, line.width() - names - 28, 6)
            rounded(p, bar, 3, c("track"))
            if v:
                rounded(p, QRectF(bar.x(), bar.y(), max(6, bar.width() * v / 25), 6), 3, c("mark"))


class CornerButton(QPushButton):
    """A round button in the corner of a photo."""
    SIDE = 32

    def __init__(self, parent, icon, name, fn):
        super().__init__(parent)
        self.picture = icon
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setFixedSize(self.SIDE, self.SIDE)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.clicked.connect(lambda _c=False: fn())

    def sizeHint(self):
        return QSize(self.SIDE, self.SIDE)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        back = QColor(Qt.black)
        back.setAlphaF(.8 if self.underMouse() else .55)        # readable on a light and on a dark photo
        p.setBrush(back)
        p.setPen(QPen(QColor(c("mark")), 2) if self.hasFocus() else Qt.NoPen)
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        draw_icon(p, self.picture, QRectF(8, 8, 16, 16), QColor(Qt.white).name())


class Grip(QWidget):
    """The left edge of a card on the right: dragging it makes the card wider or narrower, and its photo with it. The
    width is the same on every page and is kept."""
    LEAST, WIDE = 280, 11

    def __init__(self, card, page, settings, save):
        super().__init__(card)
        self.card, self.page, self.settings, self.save, self._from = card, page, settings, save, None
        page.grip = self
        self.setCursor(Qt.SplitHCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Width of the photo")
        self.setToolTip("Drag to make the photo bigger. Double-click: as it was.")
        self.fit()

    def most(self):
        """The list beside it keeps room for a few photos."""
        return max(self.LEAST, min(int(self.page.width() * .62), self.page.width() - 470))

    def fit(self):
        """The width chosen, or what the window has room for."""
        self.card.setFixedWidth(max(self.LEAST, min(self.settings["side_width"], self.most())))
        self.place()
        self.page._side()

    def place(self):
        self.setGeometry(0, 0, self.WIDE, self.card.height())
        self.raise_()

    def set_width(self, wide, done=True):
        self.settings["side_width"] = max(self.LEAST, min(int(wide), self.most()))
        self.fit()
        if done:
            self.save()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._from = ev.globalPosition().x(), self.card.width()

    def mouseMoveEvent(self, ev):
        if self._from:
            self.set_width(self._from[1] + self._from[0] - ev.globalPosition().x(), done=False)

    def mouseReleaseEvent(self, _ev):
        if self._from:
            self._from = None
            self.save()

    def mouseDoubleClickEvent(self, _ev):
        self._from = None
        self.set_width(self.LEAST)

    def keyPressEvent(self, ev):
        step = {Qt.Key_Left: 40, Qt.Key_Right: -40}.get(ev.key())
        self.set_width(self.card.width() + step) if step else super().keyPressEvent(ev)

    def enterEvent(self, _ev):
        self.update()

    def leaveEvent(self, _ev):
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.underMouse() or self.hasFocus() or self._from
        rounded(p, QRectF(4, self.height() / 2 - 22, 4, 44), 2, c("mark" if on else "track"))


class Picture(QWidget):
    """A whole photo on a quiet background, with round corners. On a video there is a button to play it."""

    def __init__(self, height, corner=None):
        """corner: (icon, name, what a click does), for a button on the photo."""
        super().__init__()
        self.pixmap, self.text = QPixmap(), ""
        self.setFixedHeight(height)
        self.corner = CornerButton(self, *corner) if corner else None
        self.play = CornerButton(self, "video", "Play (Space)", corner[2]) if corner else None
        if corner:
            self.corner.hide()
            self.play.hide()

    def show_picture(self, pixmap, text=""):
        self.pixmap, self.text = pixmap, text
        if self.corner:
            self.corner.setVisible(not pixmap.isNull())
            self.play.hide()
        self.update()

    def show_film(self, pixmap):
        """A video: its picture of the moment, None while the first one is made."""
        self.pixmap = pixmap if pixmap is not None else QPixmap()
        self.text = "Reading the video…" if pixmap is None else "No preview of this video."
        if self.corner:
            self.corner.hide()
            self.play.show()
        self.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.corner:
            self.corner.move(self.width() - CornerButton.SIDE - 8, 8)
            self.play.move((self.width() - CornerButton.SIDE) // 2, (self.height() - CornerButton.SIDE) // 2)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 14, 14)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor(c("track")))
        if self.pixmap.isNull():
            p.setPen(QColor(c("hint")))
            p.drawText(self.rect(), Qt.AlignCenter, self.text)
            return
        p.drawPixmap(self.place(), self.pixmap)

    def place(self):
        """Where the photo is drawn: whole, in the middle."""
        s = self.pixmap.size().scaled(self.size(), Qt.KeepAspectRatio)
        return QRect((self.width() - s.width()) // 2, (self.height() - s.height()) // 2, s.width(), s.height())


class ZoomPicture(Picture):
    """A photo to look into: the wheel zooms where the mouse is, dragging moves, a double-click shows it
    whole again. The sharp picture is loaded at the first zoom only."""
    MOST = 12.0

    def __init__(self, height, corner=None):
        super().__init__(height, corner)
        self.setMaximumHeight(16777215)         # height is the least it gets, not the most
        self.zoom, self.middle, self.sharp, self._drag = 1.0, (.5, .5), None, None

    def show_picture(self, pixmap, text="", sharp=None):
        """sharp() gives the same photo with more pixels."""
        self.zoom, self.middle, self.sharp, self._drag = 1.0, (.5, .5), sharp, None
        self.unsetCursor()
        super().show_picture(pixmap, text)

    def show_film(self, pixmap):
        self.zoom, self.sharp, self._drag = 1.0, None, None
        self.unsetCursor()
        super().show_film(pixmap)

    def place(self):
        whole = super().place()
        out = []
        for size, room, at in ((whole.width() * self.zoom, self.width(), self.middle[0]),
                               (whole.height() * self.zoom, self.height(), self.middle[1])):
            at = .5 if self.zoom == 1 else min(1, max(0, at))       # some of the photo stays in the middle
            out += [room / 2 - at * size, size, at]
        x, w, left, y, h, top = out
        self.middle = left, top
        return QRect(round(x), round(y), round(w), round(h))

    def zoom_at(self, x, y, zoom):
        """The point of the photo under (x, y) stays there."""
        if self.pixmap.isNull():
            return
        zoom = min(self.MOST, max(1.0, zoom))
        if zoom > 1 and self.sharp:
            pix, self.sharp = self.sharp(), None
            if not pix.isNull():
                self.pixmap = pix
        r = self.place()
        fx, fy = (x - r.x()) / r.width(), (y - r.y()) / r.height()
        w, h = r.width() * zoom / self.zoom, r.height() * zoom / self.zoom
        self.zoom = zoom
        self.middle = (fx + (self.width() / 2 - x) / w, fy + (self.height() / 2 - y) / h)
        self.setCursor(Qt.OpenHandCursor) if zoom > 1 else self.unsetCursor()
        self.update()

    def wheelEvent(self, ev):
        self.zoom_at(ev.position().x(), ev.position().y(), self.zoom * 1.25 ** (ev.angleDelta().y() / 120))
        ev.accept()

    def mousePressEvent(self, ev):
        self._drag = ev.position()

    def mouseMoveEvent(self, ev):
        if self._drag is not None and self.zoom > 1:
            r, d = self.place(), ev.position() - self._drag
            self._drag = ev.position()
            self.middle = (self.middle[0] - d.x() / r.width(), self.middle[1] - d.y() / r.height())
            self.update()

    def mouseReleaseEvent(self, _ev):
        self._drag = None

    def mouseDoubleClickEvent(self, ev):
        self.zoom_at(ev.position().x(), ev.position().y(), 1.0)


def closes_busy(job):
    """A long job that fails never leaves its mask on the window: closed first, then the error goes on."""
    @functools.wraps(job)
    def run(*a, **k):
        before = Busy.now
        try:
            return job(*a, **k)
        except BaseException:
            if Busy.now is not None and Busy.now is not before:
                Busy.now.close()
            raise
    return run


class Busy(QDialog):
    """What the app is doing now: a mask over the whole window and a big box in the middle. Nothing else
    can be clicked meanwhile. Same calls as Qt's QProgressDialog."""
    now = None                              # the one on screen

    def __init__(self, text, stop, low, high, win):
        super().__init__(win, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowModality(Qt.WindowModal)
        self._stopped = self._over = False
        Busy.now = self
        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setFixedSize(600, 250)
        self.label, self.count = QLabel(text), QLabel()
        self.label.setObjectName("title")
        self.label.setWordWrap(True)
        self.count.setObjectName("hint")
        for x in (self.label, self.count):
            x.setAlignment(Qt.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(26)
        self.bar.setRange(low, high)
        self.stop_button = QPushButton(stop or "")
        self.stop_button.setVisible(bool(stop))
        self.stop_button.clicked.connect(self.cancel)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(32, 24, 32, 22)
        lay.setSpacing(12)
        lay.addWidget(self.label, 1)
        lay.addWidget(self.bar)
        lay.addWidget(self.count)
        lay.addWidget(self.stop_button, 0, Qt.AlignCenter)
        outer = QVBoxLayout(self)
        outer.addWidget(self.card, 0, Qt.AlignCenter)
        top = win.window()
        self.setGeometry(QRect(top.mapToGlobal(QPoint(0, 0)), top.size()))

    def paintEvent(self, _ev):
        shade = QColor(Qt.black)
        shade.setAlphaF(0.5)
        QPainter(self).fillRect(self.rect(), shade)

    def setLabelText(self, text):
        self.label.setText(text)

    def setMaximum(self, n):
        self.bar.setMaximum(n)

    def setValue(self, n):
        self.bar.setValue(n)
        top = self.bar.maximum()
        self.count.setText(f"{n} / {top}" if top else "")

    def cancel(self):
        if not self.stop_button.isHidden():
            self._stopped = True
            self.stop_button.setEnabled(False)

    def wasCanceled(self):
        return self._stopped

    def reject(self):                       # Escape is no way to stop a long job by accident
        pass

    def close(self):
        self._over = True
        if Busy.now is self:
            Busy.now = None
        done = super().close()
        self.deleteLater()
        QApplication.processEvents()
        return done

    def closeEvent(self, ev):
        if self._over:
            ev.accept()                     # not QDialog's own: it asks reject(), which does nothing here
        else:                               # Alt+F4
            ev.ignore()
            self.cancel()
