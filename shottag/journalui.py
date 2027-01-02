"""The Journal: one line for each Apply, the last one first, and one button that takes it back. Everything is read from
journal.py; a line only the copy beside the photos knows (the journal on this PC was lost) works the same."""
import datetime as dt
from pathlib import Path
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout
from . import commit, theme
from .errors import log
from .photosui import Elided, button
from .review import Board
from .shell import count
from .theme import c
from .widgets import Busy, font, rounded

UNDONE = {"all": ("Undone", "rejected"), "part": ("Partly undone", "pending")}


def when(text):
    """2026-12-28T10:05:00 as 28 Dec 2026, 10:05."""
    try:
        t = dt.datetime.fromisoformat(text)
        return f"{t.day} {t:%b} {t.year}, {t:%H:%M}"
    except (TypeError, ValueError):
        return text or ""


def what(run):
    """4 files moved, 4 written, 1 to the Recycle Bin"""
    parts = [(run["moved"], "moved"), (run["written"], "written"), (run["binned"], "to the Recycle Bin")]
    said = [f"{n:,} {t}" for n, t in parts if n]
    if said:
        n, rest = said[0].split(" ", 1)
        said[0] = f"{n} {'file' if n == '1' else 'files'} {rest}"
    return ", ".join(said)


class FilesDialog(QDialog):
    """Every file of one Apply, with what it was before and after."""

    def __init__(self, parent, title, rows):
        super().__init__(parent)
        self.setWindowTitle("What was changed")
        self.setObjectName("page")
        self.setStyleSheet(theme.stylesheet())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        head = QLabel(title)
        head.setObjectName("title")
        lay.addWidget(head)
        self.table = t = QTableWidget(len(rows), 5)
        theme.table_look(t)
        t.setHorizontalHeaderLabels(["File", "What changed", "Before", "After", "State"])
        for r, row in enumerate(rows):
            for col, v in enumerate(row[:5]):
                cell = QTableWidgetItem(v)
                cell.setToolTip(row[5] if col == 0 else v)
                t.setItem(r, col, cell)
        for col, wide in enumerate((230, 120, 190, 240)):
            t.setColumnWidth(col, wide)
        t.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(t, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        row.addWidget(self.close_button)
        lay.addLayout(row)
        self.resize(960, 580)


class JournalPage(Board):
    def __init__(self, win):
        super().__init__(win)
        self.head.setObjectName("title")
        self.head.say("Journal")
        self.about.setText("Every time you apply changes, one line is added here. Undo puts the details and the places of the files back "
                           "exactly as they were.")
        self.empty.setText("Nothing has been applied yet. When you press Apply changes, what was done is listed here and can be undone.")
        self.folder, self.facts, self.can, self.later, self.source = Elided("hint"), QLabel(), QLabel(), QLabel(), QLabel()
        for w in (self.can, self.source):
            w.setObjectName("hint")
        self.later.setObjectName("warning")
        self.undo_button = button("Undo these changes…", self.undo, "primary")
        self.files_button = button("See every file…", self.see_files)
        card = self.panel((self.name, self.folder, self.facts, self.can, self.later, self.source), ((self.undo_button,), (self.files_button,)), picture=False)
        self.arrange(self.column(self.head, self.about, self.grid, self.empty), card)
        self.reload()

    # --- the lines
    def reload(self):
        runs = [dict(r, copy=False) for r in self.win.journal().runs()]
        copy = self.win.folder_journal()
        if copy:                                # known only to the copy beside the photos: the journal on this PC was lost
            mine = {r["key"] for r in runs}
            runs += [dict(r, copy=True) for r in copy.runs() if r["key"] not in mine]
        runs.sort(key=lambda r: r["started"], reverse=True)
        cur = self.current()
        self.fill(runs, keep=next((r for r in runs if cur and r["key"] == cur["key"]), None))

    def line(self, run):
        """(when, what, where)"""
        root = Path(run["root"]) if run["root"] else None
        return when(run["started"]), what(run), str(root) if root else ""

    def said(self, run):
        return ", ".join(x for x in self.line(run) if x) + ("" if not run["undone"] else ", " + UNDONE[run["undone"]][0].lower())

    def cell_size(self, room):
        return QSize(room, 76)

    def paint_cell(self, p, r, run):
        rounded(p, r, 12, c("card"))
        text, right = r.adjusted(16, 9, -16, -9), r.right() - 14
        if run["undone"]:
            said, look = UNDONE[run["undone"]]
            back, fore = theme.PILLS[look]
            p.setFont(font(self, 12, QFont.DemiBold))
            w = p.fontMetrics().horizontalAdvance(said) + 18
            pill = QRectF(right - w, r.center().y() - 11, w, 22)
            rounded(p, pill, 11, c(back))
            p.setPen(QColor(c(fore)))
            p.drawText(pill, Qt.AlignCenter, said)
            right = pill.left() - 10
        day, done, root = self.line(run)
        wide, high = right - text.x(), text.height() / 2
        for n, (t, px, weight, colour) in enumerate(((done, 14, QFont.DemiBold, "text"), (f"{day}   {root}", 13, QFont.Normal, "hint"))):
            p.setFont(font(self, px, weight))
            p.setPen(QColor(c(colour)))
            p.drawText(QRectF(text.x(), text.y() + n * high, wide, high), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(t, Qt.ElideMiddle, int(wide)))

    # --- the one on show
    def journal_of(self, run):
        return self.win.folder_journal() if run["copy"] else self.win.journal()

    def show_current(self):
        run = self.current()
        if run is None:
            return
        day, done, root = self.line(run)
        self.name.say(day)
        self.folder.say(Path(root).name if root else "", root)
        self.facts.setText(done)
        bits = []
        if run["can"]:
            bits.append(f"{count(run['can'], 'change')} can be undone." if run["undone"] != "part" else f"{count(run['can'], 'change')} not undone yet.")
        elif run["undone"]:
            bits.append("Everything that can be undone is back as it was.")
        if run["binned"]:
            bits.append(f"{'The deleted file is' if run['binned'] == 1 else 'Deleted files are'} in the Windows Recycle Bin: restore "
                        f"{'it' if run['binned'] == 1 else 'them'} from there.")
        self.can.setText(" ".join(bits))
        n = len(self.journal_of(run).later(run)) if run["can"] else 0
        self.later.setText(f"{count(n, 'file')} of this list {'was' if n == 1 else 'were'} changed again later. Undo the later line first, "
                           f"or {'it stays' if n == 1 else 'they stay'} as {'it is' if n == 1 else 'they are'}." if n else "")
        self.later.setVisible(bool(n))
        self.source.setText("This line comes from the copy of the journal kept beside the photos." if run["copy"] else "")
        self.source.setVisible(run["copy"])

    def show_buttons(self):
        run = self.current()
        self.undo_button.setEnabled(bool(run and run["can"]))
        self.files_button.setEnabled(bool(run))

    def answers(self):
        return [self.undo_button, self.files_button]

    def large(self):
        self.see_files()

    def see_files(self):
        run = self.current()
        if run:
            FilesDialog(self.win, self.line(run)[0], self.journal_of(run).files(run)).open()

    # --- taking one back
    def tell(self, title, text, details=""):
        box = QMessageBox(QMessageBox.Information, title, text, QMessageBox.Ok, self.win)
        box.setDetailedText(details)
        box.exec()

    def undo(self):
        run = self.current()
        if not run or not run["can"] or Busy.now:
            return
        day, done, _root = self.line(run)
        text = f"Put back what was done on {day}?\n\nDetails and places of files go back to what they were before."
        if run["binned"]:
            text += f"\n\n{count(run['binned'], 'deleted file')} {'is' if run['binned'] == 1 else 'are'} not part of this: restore " \
                    f"{'it' if run['binned'] == 1 else 'them'} from the Windows Recycle Bin."
        if not self.ask("Undo", text):
            return
        j = self.journal_of(run)
        written = [e["path"] for b in run["parts"] if b["mode"] in ("infile", "sidecar") for e in j.entries(b["id"], light=True)]
        fresh = self.win.face_index().up_to_date(written)
        log.info("Undoing %s: %s", day, done)
        box = Busy("Putting your files back…", "Stop", 0, 0, self.win)
        box.show()

        def say(n, total):
            box.setMaximum(total)
            box.setValue(n)
            QApplication.processEvents()
        try:
            with self.win.films.rest():
                back = commit.undo(run, j, say, box.wasCanceled)
        except Exception as e:                  # a full disk, a lost drive: what is back is back, the rest can still be undone
            log.exception("Undo stopped")
            box.close()
            self.win.after_undo(commit.Undone(), [])
            self.reload()
            self.tell("Undo", f"Stopped: {type(e).__name__}: {e}. The rest can still be undone.")
            return
        finally:
            box.close()
        self.win.after_undo(back, fresh)
        self.reload()
        said = f"{count(len(back.files), 'file')} back as {'it was' if len(back.files) == 1 else 'they were'}."
        if back.stopped:
            said += " Stopped: the rest can still be undone."
        self.say(said)
        if back.kept:
            n = len(back.kept)
            self.tell("Undo", f"{said}\n\n{count(n, 'file')} {'was' if n == 1 else 'were'} left alone.",
                      "\n".join(f"{Path(p).name}: {m}" for p, m in back.kept.items()))
