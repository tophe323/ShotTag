"""The desktop interface. Choose a folder, read it, review proposals page by page (dates,
places, people, favourites), write what you accepted after a dry run, undo from the journal.

Built for many proposals: the left list groups them by folder (or by person), and one key
accepts or rejects a whole group."""
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSize
from PySide6.QtGui import QKeySequence, QShortcut, QImageReader, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                               QFileDialog, QTabWidget, QListWidget, QListWidgetItem, QTableView, QAbstractItemView,
                               QHeaderView, QComboBox, QMessageBox, QDialog, QDialogButtonBox, QSplitter,
                               QProgressDialog, QTableWidget, QTableWidgetItem)
from . import config, exif, i18n, journal as journal_mod, proposals as P, scan, settings, writer
from .i18n import tr, ntr, N_

STATUS = {"pending": N_("To review"), "accepted": N_("Accepted"), "rejected": N_("Rejected"),
          "written": N_("Written"), "failed": N_("Failed")}
PAGES = [  # title, fields, grouping
    (N_("Dates"), {P.DATE}, "folder"),
    (N_("Places"), {P.GPS}, "folder"),
    (N_("People"), {P.PEOPLE, P.REGIONS}, "person"),
    (N_("Favourites"), {P.FAVOURITE}, "folder"),
]
COLUMNS = [N_("File"), N_("Now"), N_("Proposed"), N_("Why"), N_("State")]
MODES = [("sidecar", N_("Beside each file, in a .xmp sidecar (the original is not touched)")),
         ("infile", N_("In the file itself, after a backup copy"))]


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
    return str(v)


def country_name(cc):
    """A country's name in the interface language (CLDR, via Babel)."""
    try:
        from babel import Locale
        return Locale(i18n.language()).territories.get(cc, cc)
    except Exception:
        return cc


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
            return [Path(p.path).name, show_value(p.field, p.old), show_value(p.field, p.new), why_text(p),
                    tr(STATUS[p.status])][c]
        if role == Qt.ToolTipRole:
            return p.path if c == 0 else (tr(p.result).format(**getattr(p, "result_args", {})) if p.result and c == 4 else None)
        if role == Qt.ForegroundRole and c == 4:
            from PySide6.QtGui import QColor
            return QColor({"accepted": "#1a7f37", "rejected": "#999999", "written": "#0b5cad", "failed": "#c62828"}.get(p.status, "#000000"))

    def refresh(self):
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(COLUMNS) - 1))


class ReviewPage(QWidget):
    """Groups on the left, proposals of the chosen group on the right, a preview under them."""

    def __init__(self, win, fields, grouping):
        super().__init__()
        self.win, self.fields, self.grouping = win, fields, grouping
        self.groups = QListWidget()
        self.groups.setObjectName("groups")
        self.table = QTableView()
        self.table.setObjectName("proposals")
        self.model = ProposalTable()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        head = self.table.horizontalHeader()
        for c in range(len(COLUMNS)):
            head.setSectionResizeMode(c, QHeaderView.Stretch if c == 3 else QHeaderView.ResizeToContents)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.preview = QLabel()
        self.preview.setMinimumHeight(220)
        self.preview.setAlignment(Qt.AlignCenter)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.buttons = {}
        row = QHBoxLayout()
        for key, text, fn in (("accept", N_("Accept (A)"), self.accept_selected),
                              ("reject", N_("Reject (R)"), self.reject_selected),
                              ("accept_group", N_("Accept the whole group (Shift+A)"), self.accept_group),
                              ("reject_group", N_("Reject the whole group (Shift+R)"), self.reject_group),
                              ("next", N_("Next group (N)"), self.next_group)):
            b = QPushButton()
            b.setObjectName(key)
            b.clicked.connect(fn)
            b._text = text
            self.buttons[key] = b
            row.addWidget(b)
        row.addStretch()
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.table, 3)
        rl.addLayout(row)
        rl.addWidget(self.preview, 2)
        split = QSplitter()
        split.addWidget(self.groups)
        split.addWidget(right)
        split.setSizes([280, 900])
        lay = QVBoxLayout(self)
        lay.addWidget(self.hint, 0)
        lay.addWidget(split, 1)
        self.groups.currentRowChanged.connect(self.show_group)
        self.table.selectionModel().currentRowChanged.connect(self.show_preview)
        for keys, fn in (("A", self.accept_selected), ("Return", self.accept_selected), ("R", self.reject_selected),
                         ("Delete", self.reject_selected), ("Shift+A", self.accept_group),
                         ("Shift+R", self.reject_group), ("N", self.next_group)):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        self.retranslate()

    def retranslate(self):
        for b in self.buttons.values():
            b.setText(tr(b._text))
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
        self.show_group()

    def current_key(self):
        it = self.groups.currentItem()
        return it.data(Qt.UserRole) if it else None

    def show_group(self, *_):
        k = self.current_key()
        self.model.set_rows(self.group_rows.get(k, []) if k is not None else [])
        if self.model.rows:
            self.table.selectRow(0)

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
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.rows[r] for r in rows]

    def _set(self, props, status):
        for p in props:
            if p.status in ("pending", "accepted", "rejected"):
                p.status = status
        self.update_counts()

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

    def show_preview(self, current, _previous=None):
        if not current.isValid() or current.row() >= len(self.model.rows):
            self.preview.clear()
            return
        p = self.model.rows[current.row()]
        reader = QImageReader(p.path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            size.scale(QSize(480, 300), Qt.KeepAspectRatio)
            reader.setScaledSize(size)
        img = reader.read()
        if img.isNull():
            self.preview.setText(Path(p.path).name)
        else:
            self.preview.setPixmap(QPixmap.fromImage(img))


class PeoplePage(ReviewPage):
    """The review page for people, with the faces still to name on top."""

    def __init__(self, win, fields, grouping):
        super().__init__(win, fields, grouping)
        from PySide6.QtWidgets import QLineEdit
        self.find_button = QPushButton()
        self.find_button.setObjectName("find_faces")
        self.find_button.clicked.connect(self.find_faces)
        self.device = QLabel()
        self.unknown = QListWidget()
        self.unknown.setObjectName("unknown")
        self.unknown.setViewMode(QListWidget.IconMode)
        self.unknown.setIconSize(QSize(88, 88))
        self.unknown.setFixedHeight(150)
        self.unknown.setFlow(QListWidget.LeftToRight)
        self.unknown.setWrapping(False)
        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("person_name")
        self.name_edit.returnPressed.connect(self.name_selected)
        self.name_button = QPushButton()
        self.name_button.setObjectName("name_person")
        self.name_button.clicked.connect(self.name_selected)
        self.unknown_label = QLabel()
        bar = QHBoxLayout()
        bar.addWidget(self.find_button)
        bar.addWidget(self.device, 1)
        naming = QHBoxLayout()
        naming.addWidget(self.name_edit, 1)
        naming.addWidget(self.name_button)
        lay = self.layout()
        lay.insertLayout(0, bar)
        lay.insertWidget(1, self.unknown_label)
        lay.insertWidget(2, self.unknown)
        lay.insertLayout(3, naming)
        self.retranslate()

    def retranslate(self):
        super().retranslate()
        if not hasattr(self, "find_button"):
            return
        self.find_button.setText(tr("Find faces"))
        self.name_edit.setPlaceholderText(tr("Name of the person chosen above, then Enter"))
        self.name_button.setText(tr("Name"))
        self.unknown_label.setText(tr("Faces not named yet, most frequent first. They never leave this computer."))
        self.show_device()

    def show_device(self):
        m = self.win._face_model
        if m is None:
            self.device.setText("")
        elif m.gpu:
            self.device.setText(tr("Faces are read on the graphics card (CUDA), on this computer only."))
        else:
            self.device.setText(tr("No usable NVIDIA graphics card was found, so faces are read on the processor, much more slowly."))

    def find_faces(self):
        if not self.win.items:
            return
        model = self.win.face_model()
        self.show_device()
        dlg = QProgressDialog(tr("Looking for faces…"), tr("Stop"), 0, 0, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def progress(done, total):
            dlg.setMaximum(total)
            dlg.setValue(done)
            QApplication.processEvents()
        self.win.face_index().index(self.win.items, model, progress, dlg.wasCanceled)
        dlg.close()
        self.refresh_unknown()
        self.win.update_people()

    def refresh_unknown(self):
        from PySide6.QtGui import QIcon, QImage
        from . import people
        self.unknown.clear()
        for g in self.win.face_index().unknown_groups(limit=80):
            photos = len({m["path"] for m in g})
            it = QListWidgetItem(ntr("{n} photo", "{n} photos", photos).format(n=photos))
            try:
                im = people.crop(g[0]["path"], g[0])
                q = QImage(im.tobytes(), im.width, im.height, 3 * im.width, QImage.Format_RGB888).copy()
                it.setIcon(QIcon(QPixmap.fromImage(q)))
            except Exception:
                pass
            it.setData(Qt.UserRole, [m["id"] for m in g])
            self.unknown.addItem(it)
        if self.unknown.count():
            self.unknown.setCurrentRow(0)

    def name_selected(self):
        it = self.unknown.currentItem()
        name = self.name_edit.text().strip()
        if not it or not name:
            return
        self.win.face_index().name(it.data(Qt.UserRole), name)
        self.name_edit.clear()
        self.refresh_unknown()
        self.win.update_people()


class PlacesPage(ReviewPage):
    """The review page for positions, with the AI question for photos still without one."""

    def __init__(self, win, fields, grouping):
        super().__init__(win, fields, grouping)
        self.ai_button = QPushButton()
        self.ai_button.setObjectName("ask_ai")
        self.ai_button.clicked.connect(lambda: self.win.ask_ai())
        self.layout().insertWidget(0, self.ai_button, 0, Qt.AlignLeft)
        self.retranslate()

    def retranslate(self):
        super().retranslate()
        if hasattr(self, "ai_button"):
            from . import ai
            self.ai_button.setText(tr("Ask {ai} where the photos without a place were taken…").format(
                ai=ai.PROVIDERS[self.win.settings["place_ai"]]["label"]))


class SettingsDialog(QDialog):
    """AI for places: which one, which model, the keys (kept in Windows Credential Manager)."""

    def __init__(self, win):
        super().__init__(win)
        from PySide6.QtWidgets import QFormLayout, QLineEdit
        from . import ai, keys
        self.win = win
        self.setWindowTitle(tr("Settings"))
        form = QFormLayout(self)
        self.provider = QComboBox()
        self.provider.setObjectName("provider")
        for code, p in ai.PROVIDERS.items():
            self.provider.addItem(p["label"], code)
        self.provider.setCurrentIndex(list(ai.PROVIDERS).index(win.settings["place_ai"]))
        form.addRow(tr("AI for places"), self.provider)
        self.models, self.keys = {}, {}
        for code, p in ai.PROVIDERS.items():
            box = QComboBox()
            box.setObjectName(f"model_{code}")
            for m in p["models"]:
                pr = ai.price(code, m)
                box.addItem(tr("{model}: ${inp} in, ${out} out per million tokens").format(
                    model=m, inp=f"{pr['input']:.2f}", out=f"{pr['output']:.2f}"), m)
            box.setCurrentIndex(max(0, list(p["models"]).index(win.settings[f"{code}_model"]))
                                if win.settings[f"{code}_model"] in p["models"] else 0)
            self.models[code] = box
            form.addRow(tr("{ai} model").format(ai=p["label"]), box)
            k = QLineEdit(keys.get(code))
            k.setObjectName(f"key_{code}")
            k.setEchoMode(QLineEdit.Password)
            self.keys[code] = k
            form.addRow(tr("{ai} key").format(ai=p["label"]), k)
        note = QLabel(tr("Prices checked on {date}. Keys are kept in Windows Credential Manager. "
                         "Before a photo leaves this computer, every face on it is covered.")
                      .format(date=ai.PRICES_CHECKED))
        note.setWordWrap(True)
        form.addRow(note)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.accepted.connect(self.save)
        box.rejected.connect(self.reject)
        form.addRow(box)

    def save(self):
        from . import keys
        s = self.win.settings
        s["place_ai"] = self.provider.currentData()
        for code, box in self.models.items():
            s[f"{code}_model"] = box.currentData()
            keys.set(code, self.keys[code].text())
        settings.save(s)
        self.accept()
        self.win.retranslate()


class JournalPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.table = QTableWidget()
        self.table.setObjectName("batches")
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.undo_button = QPushButton()
        self.undo_button.setObjectName("undo")
        self.undo_button.clicked.connect(self.undo)
        lay = QVBoxLayout(self)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        lay.addWidget(self.table)
        lay.addWidget(self.undo_button, 0, Qt.AlignLeft)
        self.retranslate()

    def retranslate(self):
        self.hint.setText(tr("Every write is listed here with the old values. Undo puts the files of a batch back "
                             "exactly as they were, checked by hash."))
        self.undo_button.setText(tr("Undo this batch"))
        self.reload()

    def reload(self):
        j = self.win.journal()
        rows = j.batches()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([tr("Batch"), tr("When"), tr("Where"), tr("Files written"), tr("Undone")])
        self.table.setRowCount(len(rows))
        for r, b in enumerate(rows):
            mode = dict(MODES).get(b["mode"], b["mode"])
            for c, v in enumerate([str(b["id"]), b["started"].replace("T", " "), tr(mode), str(b["written"]),
                                   (b["undone"] or "").replace("T", " ")]):
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, b["id"])
                self.table.setItem(r, c, it)
        self.table.resizeColumnsToContents()

    def undo(self):
        it = self.table.currentItem()
        if not it:
            return
        batch = it.data(Qt.UserRole)
        if QMessageBox.question(self, tr("Undo"), tr("Put back every file of batch {n} as it was before?").format(n=batch)) \
                != QMessageBox.Yes:
            return
        results = writer.undo(batch, self.win.journal())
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
        lay = QVBoxLayout(self)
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
        self.write_button.setEnabled(bool(possible))
        box.addButton(QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.resize(900, 560)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = settings.load()
        i18n.set_language(self.settings["language"])
        self.items, self.proposals = [], []
        self.root = None
        self._journal = None
        self.et = exif.ExifTool()
        central = QWidget()
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)
        top = QHBoxLayout()
        self.choose_button = QPushButton()
        self.choose_button.setObjectName("choose")
        self.choose_button.clicked.connect(self.choose_folder)
        self.folder_label = QLabel()
        self.mode_box = QComboBox()
        self.mode_box.setObjectName("mode")
        self.mode_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mode_box.setMinimumContentsLength(34)
        self.mode_box.currentIndexChanged.connect(self.mode_changed)
        self.lang_box = QComboBox()
        self.lang_box.setObjectName("language")
        for code, name in i18n.LANGUAGES.items():
            self.lang_box.addItem(name, code)
        self.lang_box.setCurrentIndex(list(i18n.LANGUAGES).index(i18n.language()))
        self.lang_box.currentIndexChanged.connect(self.language_changed)
        top.addWidget(self.choose_button)
        top.addWidget(self.folder_label, 1)
        top.addWidget(self.mode_box)
        self.settings_button = QPushButton()
        self.settings_button.setObjectName("settings")
        self.settings_button.clicked.connect(lambda: SettingsDialog(self).exec())
        top.addWidget(self.settings_button)
        top.addWidget(self.lang_box)
        lay.addLayout(top)
        self.tabs = QTabWidget()
        self.pages = []
        self._face_model = self._face_index = None
        for title, fields, grouping in PAGES:
            cls = PeoplePage if grouping == "person" else PlacesPage if P.GPS in fields else ReviewPage
            pg = cls(self, fields, grouping)
            pg._title = title
            self.pages.append(pg)
            self.tabs.addTab(pg, "")
        self.journal_page = JournalPage(self)
        self.tabs.addTab(self.journal_page, "")
        lay.addWidget(self.tabs)
        bottom = QHBoxLayout()
        self.status = QLabel()
        self.write_button = QPushButton()
        self.write_button.setObjectName("write")
        self.write_button.clicked.connect(self.write_accepted)
        QShortcut(QKeySequence("Ctrl+S"), self, self.write_accepted)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.write_button)
        lay.addLayout(bottom)
        self.retranslate()
        self.resize(1280, 820)

    # --- language and labels
    def retranslate(self):
        self.setWindowTitle(f"{config.APP} {config.VERSION}")
        self.choose_button.setText(tr("Choose folder…"))
        self.settings_button.setText(tr("Settings"))
        self.folder_label.setText(str(self.root) if self.root else tr("No folder chosen"))
        self.mode_box.blockSignals(True)
        self.mode_box.clear()
        for code, text in MODES:
            self.mode_box.addItem(tr(text), code)
        self.mode_box.setCurrentIndex([m for m, _ in MODES].index(self.settings["mode"]))
        self.mode_box.blockSignals(False)
        for i, pg in enumerate(self.pages):
            self.tabs.setTabText(i, tr(pg._title))
            pg.retranslate()
        self.tabs.setTabText(len(self.pages), tr("Journal and undo"))
        self.journal_page.retranslate()
        self.update_write_button()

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
        n = sum(p.status == "accepted" for p in self.proposals)
        self.write_button.setText(ntr("Write {n} accepted change…", "Write {n} accepted changes…", n).format(n=n))
        self.write_button.setEnabled(n > 0)
        pending = sum(p.status == "pending" for p in self.proposals)
        self.status.setText(ntr("{n} file read.", "{n} files read.", len(self.items)).format(n=len(self.items)) + "  " +
                            ntr("{n} proposal to review.", "{n} proposals to review.", pending).format(n=pending))

    # --- reading
    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choose the folder with your photos and videos"),
                                             self.settings.get("last_folder", ""))
        if d:
            self.settings["last_folder"] = d
            settings.save(self.settings)
            self.load_folder(d)

    def load_folder(self, folder, show_progress=True):
        self.root = Path(folder)
        self.folder_label.setText(str(self.root))
        dlg = None
        if show_progress:
            dlg = QProgressDialog(tr("Reading your photos and videos…"), tr("Stop"), 0, 0, self)
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(300)

        def progress(done, total):
            if dlg:
                dlg.setMaximum(total)
                dlg.setValue(done)
            QApplication.processEvents()

        self.items = scan.scan(self.root, progress, (lambda: dlg.wasCanceled()) if dlg else (lambda: False), et=self.et)
        if dlg:
            dlg.close()
        self.set_proposals(gather(self.items))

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
        prog = QProgressDialog(tr("Writing…"), None, 0, len(plans), self)
        prog.setWindowModality(Qt.WindowModal)

        def progress(i, n):
            prog.setValue(i)
            QApplication.processEvents()

        size_of = lambda path: (items[str(path)].width, items[str(path)].height) if str(path) in items else (0, 0)
        batch = writer.apply(plans, self.journal(), self.et, self.root or "", progress, size_of)
        prog.close()
        for pl in plans:
            for p in pl.proposals:
                p.result_args = pl.message_args
                if not pl.possible:
                    p.status, p.result = "failed", pl.message
        for pg in self.pages:
            pg.update_counts()
        self.journal_page.reload()
        done = sum(pl.message.startswith("Written") for pl in plans)
        self.status.setText(ntr("{n} file written.", "{n} files written.", done).format(n=done))
        return batch

    # --- AI for places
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
        dlg = QProgressDialog(tr("Asking {ai}…").format(ai=label), tr("Stop"), 0, len(todo), self)
        dlg.setWindowModality(Qt.WindowModal)

        def progress(done, total):
            dlg.setValue(done)
            QApplication.processEvents()
        props, errors = ai.ask(todo, approval, key, self.face_model(), transport, progress, dlg.wasCanceled)
        dlg.close()
        self.last_ai_errors = errors
        self.set_proposals(self.proposals + props)
        return len(props)

    def closeEvent(self, e):
        self.et.close()
        super().closeEvent(e)


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtGui import QIcon
    from . import tools
    app.setWindowIcon(QIcon(str(tools.base_dir() / "assets" / "shottag.ico")))
    w = MainWindow()
    w.show()
    return app.exec()
