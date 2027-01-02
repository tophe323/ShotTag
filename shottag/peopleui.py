"""People, in three views: name the new faces of the open folder, confirm the matches ShotTag suggests, and the faces of
everyone known, from every folder. Faces are found, compared and kept on this PC only (people.py).

A name you give is staged for the photos it stands on; nothing is written before Apply changes."""
from pathlib import Path
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QDialogButtonBox, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QStyledItemDelegate, QVBoxLayout, QWidget)
from . import faces as F, people, proposals as P, settings, shortcuts, theme
from .photosui import Choice, Tree, button, fill_with
from .previews import load_pixmap
from .review import OPEN, STATE, Board, Suggestions, when
from .session import Folder
from .shell import count
from .theme import c
from .ui import result_text, why_text
from .widgets import font, rounded

SIZES = dict(zip(settings.CHOICES["faces_zoom"], (112, 170, 300)))      # how wide a face is, at least
FACE = 76                                                               # a face in a line of Name new faces
ORDERS = (("best", "Best match first"), ("weakest", "Weakest match first"), ("folder", "In folder order"))


CHECK = "\0check"                                                       # a row of Known faces that is no person


def key_of(face):
    return face["path"], face["x"], face["y"], face["w"], face["h"]


def load_face(key):
    """The face cut out of its photo."""
    path, x, y, w, h = key
    im = people.crop(path, dict(x=x, y=y, w=w, h=h), 300, 1600).convert("RGB")
    return QImage(im.tobytes(), im.width, im.height, 3 * im.width, QImage.Format_RGB888).copy()


def boxed(path, side, boxes):
    """The photo with a red box around each of these faces."""
    pix = load_pixmap(path, side)
    if not pix.isNull():
        p = QPainter(pix)
        w, h = pix.width(), pix.height()
        p.setPen(QPen(QColor(theme.c("danger")), max(3, w // 200)))
        for u in boxes:
            bw, bh = u["w"] * w * 1.25, u["h"] * h * 1.25           # a little room around the face, so it is seen whole
            p.drawRect(int(u["x"] * w - bw / 2), int(u["y"] * h - bh / 2), int(bw), int(bh))
        p.end()
    return pix


class WhoDialog(QDialog):
    """One of the people known, or a new name."""

    def __init__(self, parent, title, names):
        super().__init__(parent)
        self.setStyleSheet(theme.stylesheet())
        self.setWindowTitle(title)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        lay.addWidget(QLabel(title))
        self.box = QComboBox()
        self.box.setEditable(True)
        self.box.setInsertPolicy(QComboBox.NoInsert)
        self.box.addItems(names)
        self.box.setCurrentIndex(-1)
        self.box.lineEdit().setPlaceholderText("Choose someone or type a name")
        self.box.completer().setFilterMode(Qt.MatchContains)
        self.box.setMinimumWidth(320)
        lay.addWidget(self.box)
        ok = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok.accepted.connect(self.accept)
        ok.rejected.connect(self.reject)
        lay.addWidget(ok)


class FaceBoard(Board):
    """What the three views share: faces instead of rows, and who they are."""

    def __init__(self, win, *a):
        super().__init__(win, *a)
        win.face_pictures.ready.connect(self.grid.viewport().update)

    # --- how big the faces are, the same on every view
    def resize_faces(self, step):
        sizes = list(SIZES)
        n = min(max(sizes.index(self.win.settings["faces_zoom"]) + step, 0), len(sizes) - 1)
        self.win.settings["faces_zoom"] = sizes[n]
        self.win.save_settings()
        self.grid.fit()
        self.show_sizes()

    def size_buttons(self):
        self.smaller = button("−", lambda: self.resize_faces(-1), "", "Smaller faces (Ctrl and the mouse wheel)")
        self.bigger = button("+", lambda: self.resize_faces(1), "", "Bigger faces (Ctrl and the mouse wheel)")
        self.show_sizes()
        return self.smaller, self.bigger

    def show_sizes(self):
        n = list(SIZES).index(self.win.settings["faces_zoom"])
        self.smaller.setEnabled(n > 0)
        self.bigger.setEnabled(n < len(SIZES) - 1)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.grid.fit()
        if hasattr(self, "smaller"):
            self.show_sizes()

    def cell_size(self, wide):
        least = SIZES[self.win.settings["faces_zoom"]]
        cell = wide // max(1, wide // least)
        return QSize(cell, cell)

    def draw_face(self, p, r, face, path=None):
        """face: where it is, or None for a name without a place on the photo."""
        shape = QPainterPath()
        shape.addRoundedRect(r, 12, 12)
        p.save()
        p.setClipPath(shape)
        p.fillRect(r, QColor(c("track")))
        fill_with(p, r, self.win.face_pictures.get(key_of(face) if face else (path, .5, .5, .7, .7)))
        p.restore()

    def badge(self, p, r, text):
        p.setFont(font(self, 12, QFont.Bold))
        w = p.fontMetrics().horizontalAdvance(text) + 14
        b = QRectF(r.right() - 7 - w, r.y() + 7, w, 20)
        rounded(p, b, 10, c("badge"), QPen(QColor(c("on_solid")), 1))
        p.setPen(QColor(c("on_solid")))
        p.drawText(b, Qt.AlignCenter, text)

    # --- who
    def known_names(self, without=None):
        return [n for n in self.win.face_index().names() if n != without]

    def ask_who(self, title, without):
        d = WhoDialog(self.win, title, self.known_names(without))
        return d.box.currentText().strip() if d.exec() == QDialog.Accepted else ""

    def facts_of(self, path):
        it = self.win.item_at(path)
        if not it:
            return str(Path(path).parent)                       # a photo of another folder: where it is
        where = ", ".join(x for x in (it.place.get("city"), it.place.get("country")) if x)
        return " · ".join(x for x in (when(it.date), where) if x)


class RowDelegate(QStyledItemDelegate):
    """A face of the person on show, crossed out when it is someone else."""

    def sizeHint(self, option, index):
        return self.parent().all.gridSize()

    def paint(self, p, option, index):
        page, face = self.parent(), index.data(Qt.UserRole)
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(3, 3, -3, -3)
        out = face["id"] in page.left_out
        p.setOpacity(.35 if out else 1)
        page.draw_face(p, r, face)
        p.setOpacity(1)
        if out:
            p.setPen(QPen(QColor(c("bad")), 3))
            p.drawLine(r.topLeft() + (r.center() - r.topLeft()) * .35, r.bottomRight() + (r.center() - r.bottomRight()) * .35)
        p.restore()


class NamePage(FaceBoard):
    """Faces nobody named yet, one line per person, the ones seen most first."""
    KEYS = shortcuts.NAMES

    def __init__(self, win):
        super().__init__(win)
        self.left_out = set()
        self.who = QLineEdit()
        self.who.setObjectName("person_name")
        self.who.setPlaceholderText("Type a name, then Enter")
        done = QCompleter([], self.who)
        done.setCaseSensitivity(Qt.CaseInsensitive)
        done.setFilterMode(Qt.MatchContains)
        self.who.setCompleter(done)
        self.who.returnPressed.connect(self.save_name)
        self.title = QLabel("Who is this?")
        self.title.setObjectName("folderName")
        self.save_button = button("Save name", self.save_name, "primary", "Enter")
        self.known_button = button("Someone I know…", self.choose_known, "", "Choose someone you already named")
        self.ignore_button = button("Ignore this person", self.ignore, "", "I: for a face you do not want to name")
        self.ignored_button = button("", lambda: self.reload(first=True))
        self.ignored_button.setCheckable(True)
        self.find_button = button("Find faces", win.find_faces, "primary")
        self.which = QLabel()
        self.which.setObjectName("hint")
        self.all = QListWidget()                                # every face of the person on show
        self.all.setObjectName("photos")
        self.all.setViewMode(QListWidget.IconMode)
        self.all.setMovement(QListWidget.Static)
        self.all.setResizeMode(QListWidget.Adjust)
        self.all.setGridSize(QSize(78, 78))
        self.all.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.all.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.all.setSelectionMode(QListWidget.NoSelection)
        self.all.setFocusPolicy(Qt.NoFocus)
        self.all.setItemDelegate(RowDelegate(self))
        self.all.itemClicked.connect(lambda it: self.toggle_face(it.data(Qt.UserRole)["id"]))
        win.face_pictures.ready.connect(self.all.viewport().update)
        note = QLabel("Names stay on this PC until you apply them to your photos.")
        note.setObjectName("hint")
        middle = self.column(self.beside(self.ignored_button, None), self.about, self.grid, self.empty, self.beside(self.find_button, None))
        card = self.panel((note,), ((self.save_button,), (self.known_button,), (self.ignore_button,)), picture=False)
        lay = card.layout()
        for k, x in enumerate((self.title, self.who, self.which, self.all)):
            if x is self.which:
                x.setWordWrap(True)
            lay.insertWidget(k, x, 1 if x is self.all else 0)
        lay.setStretch(4, 0)                                    # the note takes only its lines
        lay.itemAt(4).widget().setFixedHeight(44)
        self.arrange(middle, card)

    def cell_size(self, wide):
        return QSize(wide, FACE + 20)

    def path_of(self, group):
        return group[0]["path"]

    def photos(self, group):
        return len({f["path"] for f in group})

    def said(self, group):
        return count(self.photos(group), "photo")

    def picture_at(self, side):
        f = self.current()[0]
        return boxed(f["path"], side, [f])

    def paint_cell(self, p, r, group):
        rounded(p, r, 12, c("card"))
        room = r.width() - 110
        for n, face in enumerate(group[:max(1, int(room // (FACE + 6)))]):
            self.draw_face(p, QRectF(r.x() + 6 + n * (FACE + 6), r.y() + 6, FACE, FACE), face)
        p.setFont(font(self, 14, QFont.DemiBold))
        p.setPen(QColor(c("text")))
        p.drawText(r.adjusted(0, 0, -14, 0), Qt.AlignRight | Qt.AlignVCenter, self.said(group))

    # --- the list
    def reload(self, first=False):
        seen = self.ignored_button.isChecked()
        ignored = self.win.new_faces(ignored=True)
        if seen and not ignored:
            self.ignored_button.setChecked(False)
            seen = False
        rows = ignored if seen else self.win.new_faces()
        self.ignored_button.setText("Back to the new faces" if seen else f"Show ignored faces ({len(ignored)})")
        self.ignored_button.setVisible(bool(ignored))
        self.ignore_button.setText("Stop ignoring" if seen else "Ignore this person")
        self.title.setText("Someone you ignored" if seen else "Who is this?")
        self.about.setText("Faces you ignored in this folder. Choose one and click Stop ignoring to get it back." if seen else "The people seen most often in this folder come first.")
        self.about.setVisible(bool(rows))
        self.who.completer().model().setStringList(self.known_names())
        self.known_button.setEnabled(bool(self.known_names()))
        self.fill(rows, None, 0 if first else self.grid.currentRow())
        self._say_empty(rows)

    def _say_empty(self, rows):
        photos = sum(i.kind == "photo" for i in self.win.items)
        read = self.win.faces_read
        self.find_button.setVisible(bool(photos) and read < photos)
        self.find_button.setText("Find faces" if not read else f"Find faces in the other {photos - read:,}")
        if not photos:
            text = "Open a folder first: its new faces are listed here."
        elif not read:
            text = "Faces have not been looked for in this folder. They are found and compared on this PC only."
        elif self.win.waiting_matches():
            text = "Every face found has a name or a match. Next: Confirm matches."
        else:
            text = "No new face to name in this folder."
        self.empty.setText(text)

    def show_current(self):
        pass                                                    # the faces beside the list follow the selection

    def show_buttons(self):
        chosen = self.faces()
        if {f["id"] for f in chosen} != {self.all.item(n).data(Qt.UserRole)["id"] for n in range(self.all.count())}:
            self.left_out = set()
            self.all.clear()
            for f in chosen:
                it = QListWidgetItem()
                it.setData(Qt.UserRole, f)
                it.setToolTip(f["path"])
                self.all.addItem(it)
        many = len({f["path"] for f in chosen} - {None})
        self.which.setText(f"{count(many, 'photo')}. Click a face that is someone else to leave it out." if len(chosen) > 1 else count(many, "photo"))

    def faces(self):
        """The faces of the lines chosen."""
        return [f for g in self.selected() for f in g]

    def toggle_face(self, face):
        self.left_out ^= {face}
        self.all.viewport().update()

    # --- the answers
    def type_name(self):
        self.who.setFocus()

    def next_face(self):
        if self.rows:
            self.select(self.rows[(self.grid.currentRow() + 1) % len(self.rows)])

    def save_name(self, name=None):
        name = (name or self.who.text()).strip()
        ids = [f["id"] for f in self.faces() if f["id"] not in self.left_out]
        if not name or not ids:
            self.say("Type a name first." if ids else "Every face is left out. Click one to take it back.")
            return
        self.who.clear()
        self.win.name_faces(ids, name, left_out=self.left_out)

    def people_menu(self):
        m = QMenu(self)
        for n in self.known_names():
            m.addAction(n.replace("&", "&&"), lambda n=n: self.save_name(n))
        return m

    def choose_known(self):
        self.people_menu().exec(self.known_button.mapToGlobal(self.known_button.rect().bottomLeft()))

    def ignore(self):
        ids, index = [f["id"] for f in self.faces()], self.win.face_index()
        if not ids:
            return
        seen = self.ignored_button.isChecked()
        self.win.remember("the ignored person", faces=True)
        (index.stop_ignoring if seen else index.ignore)(ids)
        self.win.faces_changed()
        self.say("Back among the new faces." if seen else "Ignored. To get this person back: Ctrl+Z, or Show ignored faces above the list.")

    def answers(self):
        return [self.known_button, self.ignore_button]

    def no_delete(self):
        self.say("Delete does nothing on this page. Press I to ignore a person. R rejects a match on the next tab.")


class ConfirmPage(FaceBoard, Suggestions):
    """One person at a time: is this them?"""
    ONE = "match"

    def __init__(self, win, fields):
        super().__init__(win, fields)
        self.person = None
        self.people = Tree()
        self.people.setAccessibleName("People")
        self.people.currentItemChanged.connect(lambda it, _old: it and self.open(it.data(Qt.UserRole)))
        self.order = Choice(ORDERS)
        self.order.setAccessibleName("Order by")
        self.order.choose(win.settings["faces_order"])
        self.order.changed.connect(self._reorder)
        self.why, self.facts = QLabel(), QLabel()
        self.why.setObjectName("plain")
        self.facts.setObjectName("hint")
        self.else_button = button("Someone else…", self.someone_else, "", "Gives this face its right name")
        self.next_button = button("", lambda: win.go(win.NAME), "primary")
        middle = self.column(self.beside(self.head, self.order), self.grid, self.empty, self.beside(self.next_button, None),
                             self.beside(self.show_box, *self.size_buttons(), None, self.all_button))
        self.none_button.setParent(self)                        # Shift+R has no button here: rejecting everyone is rare
        self.none_button.hide()
        self.arrange(self.people, middle, self.panel((self.name, self.facts, self.why, self.trouble),
                                                     ((self.accept_button, self.reject_button), (self.else_button,))))
        self.reload()

    def _reorder(self, key):
        self.win.settings["faces_order"] = key
        self.win.save_settings()
        self.refill()

    # --- the people, and the faces of the one chosen
    def open(self, name):
        self.person = name
        self.refill()

    def refill(self):
        people_ = {}
        for p in self.mine():
            if self.wanted(p):
                people_.setdefault(p.person or "Unknown", []).append(p)
        names = sorted(people_, key=lambda n: (-len(people_[n]), n))
        if self.person not in people_:
            self.person = names[0] if names else None
        self.people.fill([Folder(n, n, len(people_[n])) for n in names], self.person)
        self.people.setVisible(bool(names))
        rows, cur, at = people_.get(self.person, []), self.current(), self.grid.currentRow()
        order = self.order.value()
        if order != "folder":
            rows = sorted(rows, key=self.score, reverse=order == "best")
        self.head.say(f"Is this {self.person}?" if names else "")
        self.order.setVisible(bool(names))
        for b in (self.smaller, self.bigger):
            b.setVisible(bool(names))
        self.fill(rows, cur, at)
        self._say_empty()

    def _say_empty(self):
        mine, v = self.mine(), self.show_box.value()
        left = sum(p.status in OPEN for p in mine)
        new = len(self.win.new_faces()) if not mine or not left else 0
        if v != "review":
            text = "No match here yet. Choose To check below."
        elif mine:
            text = f"Every match is checked: {sum(p.status == 'accepted' for p in mine):,} accepted. Apply changes writes them."
        else:
            text = "No match to confirm. Name a few faces first: ShotTag then looks for the same people in your other photos."
        self.empty.setText(text)
        self.next_button.setVisible(not self.rows and v == "review" and bool(new))
        self.next_button.setText("Name new faces")

    @staticmethod
    def score(p):
        """How sure, in percent. One you named, or already named in the file, is certain."""
        return p.why_args.get("score", 100) if p.why == "face" else 100

    def face_of(self, p):
        """Where the face is on the photo seen upright, or None: a name can come without one."""
        if p.field != P.REGIONS or not isinstance(p.new, dict):
            return None
        it = self.win.item_at(p.path)
        u = F.to_upright(p.new, it.orientation if it else 1)
        return dict(path=p.path, x=u["x"], y=u["y"], w=u["w"], h=u["h"])

    def picture_at(self, side):
        p = self.current()
        f = self.face_of(p)
        return boxed(p.path, side, [f] if f else [])

    def text_of(self, p):
        return f"{self.score(p)} %" if p.why == "face" else "Named"

    def said(self, p):
        return f"{self.person}, {self.text_of(p)}, {Path(p.path).name}, {STATE[p.status]}"

    def paint_cell(self, p, r, prop):
        p.setOpacity(.45 if prop.status == "rejected" else 1)
        self.draw_face(p, r, self.face_of(prop), prop.path)
        p.setOpacity(1)
        self.badge(p, r, self.text_of(prop))
        if prop.status != "pending":
            self.pill(p, prop.status, r.right() - 7, r.bottom() - 29)

    def show_facts(self, p):
        self.facts.setText(self.facts_of(p.path))
        self.why.setText(f"Matches {p.person}, {self.score(p)} %" if p.why == "face" else why_text(p))
        self.trouble.setText(result_text(p) if p.status == "failed" else "")
        self.trouble.setVisible(p.status == "failed")

    # --- the answers
    def about_faces(self):
        return True

    def answer(self, p, status):
        """A rejected face is not this person from now on; accepting it after all takes that back."""
        if not p.face:
            return
        if status == "rejected":
            self.win.face_index().not_this_person([p.face], p.person)
            self.win.people_stale = True                        # read again when a People page opens, so the row stays in sight
        elif p.status == "rejected":
            self.win.face_index().name([p.face], p.person)
            self.win.people_stale = True

    def whose(self):
        return f" as {self.person}"

    def show_buttons(self):
        super().show_buttons()
        self.none_button.hide()
        n = sum(p.status in OPEN for p in self.rows)
        self.all_button.setText(f"Accept all {n:,}…" if n else "Accept all…")
        self.else_button.setEnabled(any(p.face and p.status != "written" for p in self.selected()))

    def next_to_check(self):
        """The next face of this person, then the next person."""
        if any(p.status in OPEN for p in self.rows):
            return super().next_to_check()
        nxt = next((p.person for p in self.mine() if p.status in OPEN), None)
        self.open(nxt) if nxt else self.say("Nothing left to check here.")

    def someone_else(self):
        ids = [p.face for p in self.selected() if p.face and p.status != "written"]
        name = self.ask_who("Who is this?", self.person) if ids else ""
        if name:
            self.win.name_faces(ids, name, not_them=self.person)

    def answers(self):
        return [self.accept_button, self.reject_button, self.else_button]


class KnownPage(FaceBoard):
    """Everyone you named, with every face taken for them, from every folder ever read."""
    KEYS = shortcuts.KNOWN

    def __init__(self, win):
        super().__init__(win)
        self.person = None
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a name")
        self.find.setFixedWidth(Tree.WIDE)
        self.find.textChanged.connect(lambda _t: self.show_people())
        self.people = Tree()
        self.people.setAccessibleName("People")
        self.people.currentItemChanged.connect(lambda it, _old: it and self.open(it.data(Qt.UserRole)))
        self._counts = {}
        self.order = Choice(ORDERS[:2])
        self.order.setAccessibleName("Order by")
        self.order.changed.connect(lambda _v: self.show_faces())
        self.rename_button = button("Rename…", self.rename, "", "F2")
        self.merge_button = button("Merge with…", self.merge, "", "When the same person has two names")
        self.reject_button = button("", self.reject, "", "R: this face is not them, and is not suggested as them again")
        self.else_button = button("Someone else…", self.someone_else, "", "Gives this face its right name")
        self.ignore_button = button("Ignore this face", self.ignore, "", "I: for a face you do not want to name")
        self.right_button = button("The name is right", self.right, "primary", "Takes it out of this list and keeps the name")
        self.how, self.facts = QLabel(), QLabel()
        self.how.setObjectName("plain")
        self.facts.setObjectName("hint")
        left = QWidget()
        left.setFixedWidth(Tree.WIDE)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(8)
        ll.addWidget(self.find)
        ll.addWidget(self.people, 1)
        self.left = left
        middle = self.column(self.beside(self.head, self.order), self.about, self.grid, self.empty,
                             self.beside(*self.size_buttons(), None, self.rename_button, self.merge_button))
        self.arrange(left, middle, self.panel((self.name, self.facts, self.how),
                                              ((self.right_button,), (self.reject_button,), (self.else_button,), (self.ignore_button,))))

    # --- the people, and the faces of the one chosen
    def reload(self):
        self._counts, self._odd = self.win.face_index().counts(), self.win.face_index().odd()
        self.show_people()

    def show_people(self):
        like = self.find.text().strip().casefold()
        names = [n for n in self._counts if like in n.casefold()]
        check = [Folder(CHECK, "Names to check", len(self._odd), tip="Faces that look nothing like the others with their name")] if self._odd and not like else []
        if self.person not in names and not (check and self.person == CHECK):
            self.person = names[0] if names else None
        self.people.fill(check + [Folder(n, n, sum(self._counts[n])) for n in sorted(names, key=str.casefold)], self.person)
        self.left.setVisible(bool(self._counts))
        self.show_faces()

    def open(self, name):
        if name in self._counts or name == CHECK and self._odd:
            self.person = name
            self.people.fill(self.people.folders, name)
            self.show_faces()

    def show_faces(self):
        check = self.person == CHECK
        found = self._odd if check else self.win.face_index().faces_of(self.person) if self.person else []      # the ones you named, then the closest
        if self.order.value() == "weakest" and not check:
            found = found[::-1]
        cur, at = self.current(), self.grid.currentRow()
        self.fill(found, next((f for f in found if cur and f["id"] == cur["id"]), None), at)
        sure, more = self._counts.get(self.person, (0, 0))
        self.head.say(f"{self.person} · {count(sure + more, 'photo')}" if self.person else "")
        self.about.setText("From every folder read so far." + (f" {count(more, 'photo')} not confirmed yet, shown with a percentage." if more else ""))
        if check:
            self.head.say(f"Names to check · {count(len(found), 'face')}")
            self.about.setText("These look nothing like the other faces with the same name: often an animal, a drawing or a wrong click. They are "
                               "not used to find others. R takes the name off; the ones that are right stay named.")
        for w in (self.about, self.smaller, self.bigger):
            w.setVisible(bool(self.person))
        for w in (self.order, self.rename_button, self.merge_button):
            w.setVisible(bool(self.person) and not check)
        self.right_button.setVisible(check)
        self.empty.setText("No one has that name." if self._counts else
                           "Nobody is named yet. Open a folder and name a few faces: the people you know are listed here.")
        self.show_buttons()

    def whose(self, face):
        """In Names to check every face has its own."""
        return face["name"] if self.person == CHECK else self.person

    def said(self, face):
        return f"{self.whose(face)}, {self.text_of(face)}, {Path(face['path']).name}"

    def text_of(self, face):
        return face["name"] if self.person == CHECK else "Named" if face["named"] else f"{people.percent(face['score'])} %"

    def path_of(self, face):
        return face["path"]

    def picture_at(self, side):
        f = self.current()
        return boxed(f["path"], side, [f])

    def paint_cell(self, p, r, face):
        self.draw_face(p, r, face)
        self.badge(p, r, self.text_of(face))

    def show_facts(self, face):
        self.facts.setText(self.facts_of(face["path"]))
        self.how.setText(f"Named {face['name']}, and looks nothing like the other faces of {face['name']}." if self.person == CHECK else
                         f"Named {self.person}." if face["named"] else f"Matches {self.person}, {self.text_of(face)}. Not confirmed yet.")

    def show_buttons(self):
        names = {self.whose(f) for f in self.selected()}
        self.reject_button.setText((f"Not {next(iter(names))}" if len(names) == 1 else "Not them").replace("&", "&&"))
        for b in (self.reject_button, self.else_button, self.ignore_button, self.right_button):
            b.setEnabled(bool(names))

    # --- the answers
    def reject(self):
        chosen = {}
        for f in self.selected():
            chosen.setdefault(self.whose(f), []).append(f["id"])
        if chosen:
            self.win.remember("not " + ", ".join(sorted(chosen)), faces=True)
            for name, ids in chosen.items():
                self.win.face_index().not_this_person(ids, name)
            self.win.faces_changed()

    def right(self):
        """Names to check: these are right after all."""
        ids = [f["id"] for f in self.selected()]
        if ids and self.person == CHECK:
            self.win.remember("the checked name", faces=True)
            self.win.face_index().check(ids)
            self.reload()
            self.win.mark_steps()

    def someone_else(self):
        chosen = self.selected()
        names = {self.whose(f) for f in chosen}
        name = self.ask_who("Who is this?", next(iter(names)) if len(names) == 1 else None) if chosen else ""
        if name:
            for was in names - {name}:
                self.win.face_index().not_this_person([f["id"] for f in chosen if self.whose(f) == was], was)
            self.win.name_faces([f["id"] for f in chosen], name)

    def ignore(self):
        ids = [f["id"] for f in self.selected()]
        if ids:
            self.win.remember("the ignored face", faces=True)
            self.win.face_index().ignore(ids)
            self.win.faces_changed()

    def ask_name(self, now):
        name, yes = QInputDialog.getText(self.win, "Rename", "Name:", text=now)
        return name.strip() if yes else ""

    def rename(self):
        name = self.ask_name(self.person) if self.person and self.person != CHECK else ""
        if name and name != self.person:
            known = self.win.spelling(name)
            self._join(known if known in self._counts and known != self.person else name)

    def merge(self):
        name = self.win.spelling(self.ask_who(f"Who is {self.person} really?", self.person)) if self.person and self.person != CHECK else ""
        if name and name != self.person:
            self._join(name)

    def _join(self, name):
        old = self.person
        if name in self._counts and not self.ask("Merge", f"Join {old} and {name}? Every face of {old} becomes {name}. "
                                                          "No photo changes until you apply. Ctrl+Z takes it back."):
            return
        self.win.remember(f"{old} is now {name}", faces=True)
        self.win.face_index().rename(old, name)
        self.find.clear()
        self.person = name
        self.win.faces_changed(renamed=(old, name))
        n = sum(p.why_args.get("was") == old and p.status in OPEN for p in self.win.proposals)
        self.say(f"{old} is now {name} on this PC." +
                 (f" {count(n, 'photo')} in this folder still {'says' if n == 1 else 'say'} {old}: see Confirm matches." if n else ""))

    def answers(self):
        return [self.right_button, self.reject_button, self.else_button, self.ignore_button]
