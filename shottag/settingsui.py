"""Settings, in four tabs: General, Faces, Cloud AI, Advanced. A choice is kept as soon as it is made; only a key asks for a
button, because it is tried first. Keys are kept in Windows Credential Manager, never in settings.json."""
import re
import threading
from pathlib import Path
from PySide6.QtCore import QSignalBlocker, Qt, QStandardPaths, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)
from . import ai, calendars, config, errors, keys, library, look, settings, theme, writer
from .folders import KEY_PAGES, NAMES, album_names, label, money
from .shell import PathLabel, count
from .widgets import Busy, Segments

TABS = (("general", "General"), ("faces", "Faces"), ("cloud", "Cloud AI"), ("advanced", "Advanced"))
PATTERNS = (("path", "Album folder"), ("one_day", "One day"), ("same_month", "Same month"), ("other_month", "Into the next month"),
            ("other_year", "Into the next year"))
WORTH = 10_000_000          # a journal is made smaller when that frees at least so many bytes


def size_text(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{max(n / 1e6, .1):,.1f} MB"


def model_name(m):
    """claude-haiku-5-5 as Claude Haiku 5.5"""
    return re.sub(r"(\d)-(\d)", r"\1.\2", m).replace("-", " ").title()


class FolderRow(QWidget):
    """A folder: where it is, Choose, and Clear when it can stay empty."""

    def __init__(self, page, key, nothing, clear=True):
        super().__init__()
        self.page, self.key, self.nothing = page, key, nothing
        self.setObjectName("clear")
        self.path = PathLabel()
        self.none = label(nothing, "hint", wrap=False)
        self.choose_button, self.clear_button = QPushButton("Choose…"), QPushButton("Clear")
        self.choose_button.clicked.connect(self.choose)
        self.clear_button.clicked.connect(lambda: self.keep(""))
        self.clear = clear
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.path, 1)
        lay.addWidget(self.none, 1)
        lay.addWidget(self.clear_button)
        lay.addWidget(self.choose_button)
        self.show_it()

    def show_it(self):
        v = self.page.win.settings[self.key]
        self.path.setVisible(bool(v))
        self.none.setVisible(not v)
        self.clear_button.setVisible(bool(v) and self.clear)
        if v:
            self.path.set_path(Path(v))

    def choose(self):
        d = self.page.ask_folder("Choose a folder", self.page.win.settings[self.key])
        if d:
            self.keep(str(Path(d)))

    def keep(self, folder):
        self.page.keep(self.key, folder)
        self.show_it()
        self.page.fill_names()


class SettingsPage(QWidget):
    _checked = Signal(str, str, str)
    _calendar_read = Signal(str, str, bool)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self._checked.connect(self._check_done)
        self._calendar_read.connect(self._calendar_done)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.title = label("Settings", "title")
        lay.addWidget(self.title)
        self.tabs = Segments([k for k, _t in TABS], "general")
        self.tabs.set_texts([t for _k, t in TABS])
        lay.addWidget(self.tabs)
        self.stack = QStackedWidget()
        for make in (self._general, self._faces, self._cloud, self._advanced):
            self.stack.addWidget(self._scrolling(make()))
        self.tabs.changed.connect(self.open_tab)
        lay.addWidget(self.stack, 1)
        self.fill_names()
        self.show_engine()

    # --- the parts
    @staticmethod
    def _scrolling(inner):
        """Only a small window needs it."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(inner)
        return area

    @staticmethod
    def _tab(*cards):
        w = QWidget()
        w.setObjectName("page")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(12)
        for x in cards:
            lay.addWidget(x)
        lay.addStretch(1)
        return w

    @staticmethod
    def _card(rows, hint=""):
        """A white card: [(what it is, what sets it)]."""
        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(20, 14, 20, 14)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(0, 170)
        r = 0
        if hint:
            grid.addWidget(label(hint, "hint"), r, 0, 1, 2)
            r += 1
        for name, widget in rows:
            if name:
                grid.addWidget(label(name, wrap=False), r, 0)
                grid.addWidget(widget, r, 1, Qt.AlignLeft if isinstance(widget, Segments) else Qt.Alignment())
            else:
                grid.addWidget(widget, r, 0, 1, 2)
            r += 1
        return card

    @staticmethod
    def _row(*parts):
        w = QWidget()
        w.setObjectName("clear")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        for k, x in enumerate(parts):
            lay.addWidget(x, 1 if k == 0 else 0)
        return w

    def _general(self):
        s = self.win.settings
        self.look = Segments(theme.MODES, s["theme"])
        self.look.set_texts(["Auto", "Light", "Dark"])
        self.look.changed.connect(self.win.set_theme)
        self.root = FolderRow(self, "pictures_root", "Not chosen yet. New albums are created there.")
        self.names = QComboBox()
        self.names.setAccessibleName("Album folder names")
        self.names.currentIndexChanged.connect(self._name_chosen)
        self.language = Segments(("fr", "en"), s["album_language"])
        self.language.set_texts(["French", "English"])
        self.language.changed.connect(lambda k: self.keep("album_language", k))
        self.calendar = QLineEdit(keys.get(calendars.KEY))
        self.calendar.setEchoMode(QLineEdit.Password)
        self.calendar.setAccessibleName("Calendar address")
        self.calendar.setPlaceholderText("Secret address in iCal format")
        self.calendar_button, self.calendar_help = QPushButton("Check and keep"), QPushButton("Where is it?")
        self.calendar_button.clicked.connect(self.check_calendar)
        self.calendar_help.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(calendars.HELP)))
        self.calendar_state = label("Kept in Windows Credential Manager." if self.calendar.text() else "No calendar yet.", "hint")
        self.calendar.textChanged.connect(self._calendar_typed)
        self.shots = FolderRow(self, "screenshots_folder", "They stay where they are.")
        self.memes = FolderRow(self, "memes_folder", "They stay where they are.")
        return self._tab(self._card([("Appearance", self.look)], "Auto is light or dark like Windows."),
                         self._card([("My photo library", self.root), ("Album folders look like", self.names),
                                     ("Names suggested in", self.language)],
                                    "Where ShotTag puts new albums when you organize a folder."),
                         self._card([("Your calendar", self._row(self.calendar, self.calendar_button, self.calendar_help)), ("", self.calendar_state)],
                                    "Names an album after the event of that day. In Google Calendar, open the calendar's settings: the secret address is under "
                                    "Integrate calendar. Several calendars: put a space between them. It is only read, and your events stay on this PC."),
                         self._card([("Screenshots go to", self.shots), ("Memes go to", self.memes)],
                                    "Folders that are not in your library. You still approve every move."))

    def _faces(self):
        """From which chance on someone is suggested, and how faces are compared."""
        self.sure = Segments(settings.CHOICES["face_chance"], self.win.settings["face_chance"])
        self.sure.set_texts([f"{n} %" for n in settings.CHOICES["face_chance"]])
        self.sure.changed.connect(self.win.set_face_chance)
        return self._tab(self._card([("Suggest someone from", self.sure)],
                                    "The chance that a face is the person suggested. Lower finds more faces and makes more mistakes."),
                         self._card([("", label("The percentage comes from your own answers: how often a face this much alike was right, among the ones you "
                                                "named and refused. It gets better as you answer.")),
                                     ("", label("A named face that looks nothing like the others of that person, such as a cat, is not used to find more. People > Known "
                                                "faces > Names to check lists them, so that you can take the name off.")),
                                     ("", label("Faces are found, compared and kept on this PC. They are never sent to an AI.", "hint"))]))

    def _cloud(self):
        self.engine = Segments(("claude", "gemini", "local"), self.win.settings["score_ai"])
        self.engine.set_texts(["Claude", "Gemini", "None"])
        self.engine.changed.connect(self._engine_chosen)
        self.model = QComboBox()
        self.model.setAccessibleName("Model")
        self.model.currentIndexChanged.connect(self._model_chosen)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setAccessibleName("Key")
        self.key.textChanged.connect(self._key_typed)
        self.check_button, self.get_key = QPushButton("Check and keep"), QPushButton("Get a key")
        self.check_button.clicked.connect(self.check_key)
        self.get_key.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(KEY_PAGES[self.engine.value()])))
        self.key_state, self.cost = label(name="hint"), label(name="stripFolder")
        self.off = label("ShotTag works without Cloud AI: dates and places from the files, faces, blurry and repeated photos are found on "
                         "this PC. Photos get no description, no score and no keywords.")
        self.key_card = self._card([("Key", self._row(self.key, self.check_button, self.get_key)), ("", self.key_state), ("Model", self.model),
                                    ("", self.cost)])
        notice = self._card([("", label("Photos are sent as they are, with faces visible. They go out small, without file names or other data. Face data and "
                                        "names never leave this PC. Videos are not sent.")),
                             ("", label("ShotTag asks you first for every scan, with the number of photos and the cost. Nothing is sent on its own.", "hint"))])
        self.notice = notice
        return self._tab(self._card([("Cloud AI", self.engine)], "Who describes and scores your photos when you scan with Cloud AI."), self.key_card, notice, self.off)

    def _advanced(self):
        s = self.win.settings
        self.mode = Segments(("infile", "sidecar"), s["mode"])
        self.mode.set_texts(["In the photo or video", "In a separate .xmp file"])
        self.mode.changed.connect(lambda k: self.keep("mode", k))
        layout = library.Layout.from_dict(s["layout"] or {}) or library.default_layout()
        self.edits, patterns = {}, QWidget()
        patterns.setObjectName("clear")
        grid = QGridLayout(patterns)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        for n, (key, name) in enumerate(PATTERNS):
            e = self.edits[key] = QLineEdit(getattr(layout, key))
            e.setAccessibleName(name)
            e.setCursorPosition(0)
            e.editingFinished.connect(self._pattern_typed)
            r, col = divmod(n + 1, 2) if n else (0, 0)
            grid.addWidget(label(name, "hint", wrap=False), r, col * 2)
            grid.addWidget(e, r, col * 2 + 1, 1, 3 if not n else 1)
        for col in (1, 3):
            grid.setColumnStretch(col, 1)
        self.preview = label(name="hint")
        self.data_path, self.data_button = PathLabel(), QPushButton("Move…")
        self.data_button.clicked.connect(self.move_data)
        self.journal_text, self.shrink_button = label(), QPushButton("Make it smaller…")
        self.shrink_button.clicked.connect(self.shrink)
        self.log_button = QPushButton("Open the log folder")
        self.log_button.clicked.connect(lambda: errors.open_folder())
        self.coffee, self.coffee_text = QPushButton("☕  Buy me a coffee"), label()
        self.coffee.clicked.connect(self.open_kofi)
        self.colour_link()
        self.coffee_text.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.coffee_text.linkActivated.connect(lambda _url: self.open_kofi())
        return self._tab(
            self._card([("Details are written", self.mode)],
                       "In the photo or video itself, other programs see them too. A separate file leaves the photo untouched, but few programs read it."),
            self._card([("Your own album names", patterns), ("", self.preview)]),
            self._card([("Data folder", self._row(self.data_path, self.data_button)), ("Journal", self._row(self.journal_text, self.shrink_button)),
                        ("Error log", self._row(label("It names your files: look before you share it.", "hint"), self.log_button)),
                        ("ShotTag " + config.VERSION, self._row(self.coffee_text, self.coffee))]))

    # --- on screen
    def open_tab(self, key):
        self.stack.setCurrentIndex([k for k, _t in TABS].index(key))
        self.reload()

    def reload(self):
        from . import tools
        here = tools.app_data()
        service = tools.cloud_service(here)
        self.data_path.set_path(here)
        self.data_path.setToolTip(f"{here}\nSynced by {service}" if service else str(here))
        j = self.win.journal()
        can = writer.can_shrink(j)
        text = f"What undo needs takes {size_text(j.size())} on this PC."
        if can >= WORTH:
            text += f" {size_text(can)} of it is video that your files still hold."
        self.journal_text.setText(text)
        self.shrink_button.setVisible(can >= WORTH)
        for w in (self.root, self.shots, self.memes):
            w.show_it()
        self.fill_names()

    def colour_link(self):
        """A link keeps the colour it was written with, so it is written again for each look."""
        self.coffee_text.setText(f'Sponsor this project: <a style="color:{theme.c("accent")}" href="{config.KOFI_URL}">{config.KOFI_URL.split("//")[1]}</a>')

    def keep(self, key, value):
        self.win.settings[key] = value
        self.win.save_settings()

    def ask(self, title, text):
        return QMessageBox.question(self.win, title, text) == QMessageBox.Yes

    def ask_folder(self, title, start=""):
        return QFileDialog.getExistingDirectory(self.win, title, start or QStandardPaths.writableLocation(QStandardPaths.PicturesLocation))

    # --- albums
    def fill_names(self):
        block = QSignalBlocker(self.names)
        self.names.clear()
        for text, layout in album_names(self.win.settings):
            self.names.addItem(text, layout)
        del block
        self.show_preview()

    def _name_chosen(self, _n):
        layout = self.names.currentData()
        if layout:
            self.keep("layout", layout)
            for key, e in self.edits.items():
                e.setText(layout[key])
                e.setCursorPosition(0)
            self.show_preview()

    def _pattern_typed(self):
        layout = {k: e.text().strip() for k, e in self.edits.items()}
        self.show_preview()
        if self._good(layout) and layout != (self.win.settings["layout"] or library.default_layout().as_dict()):
            self.keep("layout", layout)
            self.fill_names()

    @staticmethod
    def _good(layout):
        return "{name}" in layout["path"] and "{range}" in layout["path"] and all("{DD}" in layout[k] for k in library.CASES)

    def show_preview(self):
        layout = {k: e.text().strip() for k, e in self.edits.items()}
        if not self._good(layout):
            self.preview.setText("Not kept: the album folder needs {range} and {name}, and every date needs {DD}.")
            return
        self.preview.setText("   ".join(library.preview(library.Layout(**layout), "Lake week")[:2]) +
                             "\n{YYYY} {MM} {DD}: the first day. {YYYY2} {MM2} {DD2}: the last day. {range}: the dates. {name}: the album.")

    # --- the calendar
    def _calendar_typed(self, text):
        self.calendar_state.clear()
        self.calendar_button.setText("Check and keep" if text.strip() else "Remove it")

    def check_calendar(self):
        typed = " ".join(self.calendar.text().split())
        if not typed:
            keys.set(calendars.KEY, "")
            self.calendar_state.setText("No calendar is kept.")
            return
        self.calendar_state.setText("Reading…")
        self.calendar_button.setEnabled(False)

        def ask():
            try:
                n = len(calendars.read_all(typed))
                said, good = f"It works: {count(n, 'event')} read. The next scan uses them.", True
            except Exception as e:
                said, good = str(e) if isinstance(e, calendars.Trouble) else f"The calendar was not read ({type(e).__name__}).", False
            try:
                self._calendar_read.emit(typed, said, good)
            except RuntimeError:                # the window closed meanwhile
                pass
        threading.Thread(target=ask, daemon=True).start()

    def _calendar_done(self, typed, said, good):
        self.calendar_button.setEnabled(True)
        if good:
            try:
                keys.set(calendars.KEY, typed)
            except Exception as e:              # Windows keeps at most about 1,200 characters
                said = f"Windows did not keep it ({type(e).__name__})."
        if typed == " ".join(self.calendar.text().split()):
            self.calendar_state.setText(said)

    # --- Cloud AI
    def _engine_chosen(self, k):
        self.keep("score_ai", k)
        self.show_engine()

    def show_engine(self):
        k = self.engine.value()
        on = k != "local"
        self.key_card.setVisible(on)
        self.notice.setVisible(on)
        self.off.setVisible(not on)
        if on:
            self.key.setText(keys.get(k))
            self.key_state.setText("Kept in Windows Credential Manager." if self.key.text() else f"{NAMES[k]} needs a key. You pay {NAMES[k]} directly for what you send.")
            block = QSignalBlocker(self.model)
            self.model.clear()
            for m in ai.PROVIDERS[k]["models"]:
                self.model.addItem(model_name(m) + (" (recommended)" if m == ai.PROVIDERS[k]["default"] else ""), m)
            self.model.setCurrentIndex(self.model.findData(self.win.scan_model(k)))
            del block
            self.show_cost()

    def _model_chosen(self, _n):
        k = self.engine.value()
        if k != "local" and self.model.currentData():
            self.keep("scan_claude" if k == "claude" else "gemini_model", self.model.currentData())
            self.show_cost()

    def show_cost(self):
        k = self.engine.value()
        est = look.estimate(range(1000), k, self.win.scan_model(k))
        self.cost.setText(f"1,000 photos cost {money(est.usd)}. Prices of {ai.PRICES_CHECKED}.")

    def _key_typed(self, text):
        self.key_state.clear()
        self.check_button.setText("Check and keep" if text.strip() else "Remove the key")

    def check_key(self):
        provider, key = self.engine.value(), self.key.text().strip()
        if not key:
            keys.set(provider, "")
            self.key_state.setText("No key is kept.")
            return
        self.key_state.setText("Checking…")
        self.check_button.setEnabled(False)

        def ask():
            said = look.check_key(provider, key)
            try:
                self._checked.emit(provider, key, said)
            except RuntimeError:                # the window closed meanwhile
                pass
        threading.Thread(target=ask, daemon=True).start()

    def _check_done(self, provider, key, said):
        self.check_button.setEnabled(True)
        if not said:
            keys.set(provider, key)
        if provider == self.engine.value() and key == self.key.text().strip():
            self.key_state.setText(said or "This key works. It is kept in Windows Credential Manager.")

    # --- advanced
    def move_data(self):
        from . import tools
        from .ui import DataFolderDialog
        dlg = DataFolderDialog(self.win, tools.app_data())
        if dlg.exec() != DataFolderDialog.Accepted:
            return
        self.win.close_databases()
        try:
            tools.move_data_folder(dlg.folder())
        except OSError as e:
            QMessageBox.warning(self.win, "Data folder", str(e))
        self.reload()

    def shrink(self):
        j = self.win.journal()
        if not self.ask("Journal", f"Make the journal smaller by about {size_text(writer.can_shrink(j))}?\n\nShotTag kept a copy of the picture data of some videos, "
                                   "to be able to undo what it wrote. The videos still hold that data, so the copy can go. Undo keeps working, and each "
                                   "video is checked before its copy is dropped. Your videos are only read.\n\nThis can take several minutes."):
            return
        self.win.close_folder_journal()
        box = Busy("Checking your videos…", "Stop", 0, 0, self.win)
        box.show()

        def say(done, total):
            box.setMaximum(total)
            box.setValue(done)
            QApplication.processEvents()
        try:
            freed, left = writer.shrink(j, progress=say, cancelled=box.wasCanceled)
        finally:
            box.close()
        self.reload()
        self.win.status.setText(f"The journal is {size_text(freed)} smaller." + (f" {count(left, 'video')} stayed as {'it was' if left == 1 else 'they were'}." if left else ""))

    def open_kofi(self):
        QDesktopServices.openUrl(QUrl(config.KOFI_URL))
