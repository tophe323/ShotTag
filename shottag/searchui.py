"""Search: every photo and video ShotTag has read, in whichever folder. The marks and the bin act on the files of the
open folder only, because only that folder has changes waiting for Apply; for the others there is one button that opens
their folder."""
import datetime as dt
import os
from dataclasses import dataclass, field
from pathlib import Path
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget
from . import shortcuts
from .photosui import Elided, button, fill_with, load_pixmap
from .review import Board, Loader
from .scan import kind_of, parse_date
from .shell import count, exist
from .theme import c
from .widgets import MarkTile, Segments, draw_icon, font

MARKS = {"Favourite": "F", "Wallpaper": "W", "Cover": "C"}
HELP = ("Type a file name, a date (2024, May 2024, 2024-05-12), a place, a person, an album or a keyword.\n\n"
        "In folders scanned with Cloud AI you also find what is on the photo and the text written on it.")


@dataclass
class Hit:
    path: str
    date: str = None
    place: str = ""
    people: list = field(default_factory=list)
    event: str = ""
    keywords: list = field(default_factory=list)


class SearchPage(Board):
    KEYS = shortcuts.SEARCH

    def __init__(self, win):
        super().__init__(win)
        self.query, self.pictures = "", Loader(lambda path: load_pixmap(path, 320), 400)
        self.pictures.ready.connect(self.grid.viewport().update)
        self.head.setObjectName("title")
        self.head.say("Search")
        self.box = QLineEdit()
        self.box.setObjectName("search_box")
        self.box.setPlaceholderText("Search every photo ShotTag has read")
        self.box.setClearButtonEnabled(True)
        self.box.returnPressed.connect(self.search)
        self.where = Segments(("all", "here"), "all")
        self.where.set_texts(["All folders", "This folder"])
        self.where.changed.connect(lambda _k: self.search())
        self.go_button = button("Search", self.search, "primary", "Enter")
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.box, 1)
        row.addWidget(self.go_button)
        row.addWidget(self.where)
        self.place, self.facts, self.words, self.said_of = Elided("stripFolder"), QLabel(), QLabel(), QLabel()
        self.facts.setObjectName("hint")
        self.words.setObjectName("hint")
        self.tiles, self.marks_row = {}, QWidget()
        row = QHBoxLayout(self.marks_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for role, key in MARKS.items():
            t = MarkTile(role, key)
            t.setObjectName("mark_" + role.lower())
            t.setText(role)
            t.clicked.connect(lambda _c=False, r=role: self.mark(r))
            self.tiles[role] = t
            row.addWidget(t)
        self.fav = self.tiles["Favourite"]
        self.other = QLabel("This photo is in another folder. Open that folder to mark or delete it.")
        self.other.setObjectName("hint")
        self.open_button = button("Open its folder", self.open_folder, "primary")
        self.show_button = button("Show in Photos", self.open_folder)
        self.bin_button = button("Move to bin", self.bin, "", "Delete")
        card = self.panel((self.name, self.place, self.facts, self.said_of, self.words, self.marks_row, self.other),
                          ((self.open_button,), (self.show_button, self.bin_button)))
        self.arrange(self.column(self.head, bar, self.about, self.grid, self.empty), card)
        self.fill([])
        self.explain()

    # --- searching
    def search(self):
        self.query = self.box.text().strip()
        if self.where.value() == "here" and not self.win.root:
            self.where.select("all")
        inside = self.win.root if self.where.value() == "here" else None
        found, n = self.win.search_index().find(self.query, self.win.face_index().people_on(), inside)
        drives = exist({Path(r["path"]).anchor for r in found})
        away = [r for r in found if not drives[Path(r["path"]).anchor]]
        rows = [r for r in found if drives[Path(r["path"]).anchor] and os.path.exists(r["path"])]
        gone = len(found) - len(rows) - len(away)
        said = []
        if rows:
            said.append(f"{count(len(rows), 'file')}, newest first." if n <= len(found) else f"The newest {len(rows):,} of {n:,} files. Add a word to see fewer.")
        if gone:
            said.append(f"{count(gone, 'photo')} {'is' if gone == 1 else 'are'} no longer where {'it was' if gone == 1 else 'they were'}.")
        if away:
            said.append(f"{count(len(away), 'photo')} {'is' if len(away) == 1 else 'are'} on a drive that is not connected.")
        self.about.setText(" ".join(said))
        self.about.setVisible(bool(said))
        self.fill([Hit(**r) for r in rows])
        self.explain()
        if rows:
            self.take_keys()
        return [r["path"] for r in rows]

    def explain(self):
        """What the empty page says."""
        if not self.query:
            self.about.hide()
            self.empty.setText(HELP)
        elif self.where.value() == "here":
            self.empty.setText(f"Nothing in this folder matches “{self.query}”. Choose All folders to look everywhere.")
        else:
            self.empty.setText(f"Nothing matches “{self.query}”.\n\nEvery word has to be found: try fewer words, or the start of a word.\n\n{HELP}")

    def reload(self):
        """The page opens: the choice of folder and the photo on show may have changed."""
        self.where.buttons["here"].setEnabled(self.win.root is not None)
        self.show_current()
        self.show_buttons()
        self.grid.viewport().update()

    # --- the photos
    def is_video(self, path):
        return kind_of(path) != "photo"

    def said(self, row):
        return Path(row.path).name

    def cell_size(self, room):
        n = max(int(room // 172), 1)
        return QSize(int(room // n), 156)

    def paint_cell(self, p, r, row):
        shape = QPainterPath()
        shape.addRoundedRect(r, 12, 12)
        p.fillPath(shape, QColor(c("card")))
        top = QRectF(r.x(), r.y(), r.width(), r.height() - 28)
        p.save()
        p.setClipPath(shape)
        p.fillRect(top, QColor(c("track")))
        if self.is_video(row.path):
            draw_icon(p, "video", QRectF(top.center().x() - 14, top.center().y() - 14, 28, 28), c("hint"))
        else:
            fill_with(p, top, self.pictures.get(row.path))
        p.restore()
        line, x = QRectF(r.x() + 9, top.bottom(), r.width() - 18, 28), r.x() + 9
        mine = self.mine(row)
        for role in self.photos.marks(row.path) if mine else ():
            if role in MARKS:
                draw_icon(p, role, QRectF(x, line.center().y() - 8, 16, 16), c("accent"))
                x += 20
        text = "To the bin" if mine and row.path in self.win.session.binned else Path(row.path).stem
        p.setFont(font(self, 12, QFont.DemiBold if text == "To the bin" else QFont.Normal))
        p.setPen(QColor(c("bad" if text == "To the bin" else "hint")))
        p.drawText(line.adjusted(x - line.x(), 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(text, Qt.ElideMiddle, int(line.right() - x)))

    @property
    def photos(self):
        return self.win.pages[self.win.PHOTOS - 1]

    def mine(self, row):
        """This file is in the open folder."""
        return self.win.item_at(row.path) is not None

    def show_facts(self, row):
        path = Path(row.path)
        self.place.say(path.parent.name, str(path.parent))
        day = parse_date(row.date) if row.date else None
        day = day.date() if isinstance(day, dt.datetime) else day
        self.facts.setText("\n".join(x for x in (f"{day.day} {day:%B} {day.year}" if day else "No date", row.place, ", ".join(row.people), row.event and f"Album: {row.event}") if x))
        said = (self.win.answers.get(row.path) or {}).get("description") or ""
        self.said_of.setText(said)
        self.said_of.setVisible(bool(said))
        words = [w for w in row.keywords if w not in row.people]
        self.words.setText(", ".join(words))
        self.words.setVisible(bool(words))
        mine = self.mine(row)
        self.marks_row.setVisible(mine)
        self.other.setVisible(not mine)
        if mine:
            marks = self.photos.marks(row.path)
            for role, t in self.tiles.items():
                t.setChecked(role in marks)
                t.update()

    def show_buttons(self):
        row = self.current()
        mine = bool(row) and self.mine(row)
        self.open_button.setVisible(bool(row) and not mine)
        self.show_button.setVisible(mine)
        self.bin_button.setVisible(mine)
        self.bin_button.setText("Put back" if mine and row.path in self.win.session.binned else "Move to bin")

    def answers(self):
        return [self.open_button, self.show_button, self.bin_button]

    # --- acting on them
    def _here(self):
        """The files chosen that are in the open folder, the one on show first."""
        rows, cur = self.selected(), self.current()
        out = [r.path for r in ([cur] if cur in rows else []) + [r for r in rows if r is not cur] if self.mine(r)]
        if rows and not out:
            self.say("This photo is in another folder. Open its folder to mark or delete it.")
        return out

    def _after(self):
        self.show_current()
        self.show_buttons()
        self.grid.viewport().update()

    def mark(self, role):
        paths = self._here()
        if paths:
            self.photos.mark(role, paths)
        self._after()

    def favourite(self):
        self.mark("Favourite")

    def wallpaper(self):
        self.mark("Wallpaper")

    def cover(self):
        self.mark("Cover")

    def bin(self):
        """Delete: staged for the Recycle Bin, or put back. The file does not move before Apply."""
        paths, s = self._here(), self.win.session
        if paths:
            back = paths[0] in s.binned
            self.win.remember(f"{'putting back' if back else 'binning'} {count(len(paths), 'file')}")
            (s.put_back if back else s.bin)(paths)
            self.photos._changed()
        self._after()

    def open_folder(self):
        if self.current():
            self.win.open_photo(self.current().path)
