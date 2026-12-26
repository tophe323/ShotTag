"""ShotTag's look: the ORB design (cream pages, white cards, an orange accent, a menu that is dark in
both looks), in light and dark.

The colours are those of the ORB design's orb-tokens.css. Its see-through greys are written here as
the solid colour they give, because Qt draws them on several backgrounds. This is the only file with
colours in it: a widget that paints itself asks c("name") each time, so changing the look changes
everything at once. "auto" follows Windows (Settings > Personalisation > Colours > app mode).

One meaning per colour: orange is clickable or current, green is done, red is refused or deletes."""
import re
from pathlib import Path
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

MODES = ("auto", "light", "dark")

NAV = {      # the menu is the same in both looks
    "nav": "#1d1d1b", "nav_text": "#e8e6df", "nav_hint": "#a3a198", "nav_group": "#ea7a17", "nav_on": "#c2570a",
    "nav_hover": "#2f2f2d", "nav_line": "#3a3a35",
}
LIGHT = {
    "page": "#f6f5f1", "card": "#ffffff", "text": "#1d1d1b", "hint": "#63635e", "off": "#a3a097",
    "accent": "#a84a06", "solid": "#c2570a", "solid_hover": "#a94b08", "on_solid": "#ffffff", "mark": "#ea7a17",
    "button": "#ecebe5", "button_hover": "#e7e5de", "field": "#ecebe5", "segment": "#ffffff",
    "line": "#d9d7d0", "line_soft": "#e9e7e1", "track": "#eceae2", "scroll": "#c4c1b7",
    "hover": "#faf9f5", "selected": "#fbe3cf", "chip": "#fdebdb", "chip_text": "#8a4410", "menu": "#ffffff",
    "good": "#1a7045", "good_back": "#e1f3e7", "bad": "#b4231c", "bad_back": "#fdecea", "danger": "#c62f26",
    "info": "#1b4f8a", "info_back": "#e1edfb", "grey": "#44443f", "grey_back": "#eeede8", "badge": "#1d1d1b", **NAV,
}
DARK = {
    "page": "#121211", "card": "#222220", "text": "#f5f3ec", "hint": "#aaa79d", "off": "#77746b",
    "accent": "#ffa14d", "solid": "#b9520a", "solid_hover": "#a04607", "on_solid": "#ffffff", "mark": "#f08a2c",
    "button": "#373633", "button_hover": "#45443f", "field": "#373633", "segment": "#5b5a54",
    "line": "#45443f", "line_soft": "#343431", "track": "#3d3c37", "scroll": "#57554e",
    "hover": "#2a2a27", "selected": "#4a2c10", "chip": "#44290f", "chip_text": "#ffb97a", "menu": "#2c2c29",
    "good": "#62d08d", "good_back": "#1b3826", "bad": "#ff7a70", "bad_back": "#42201d", "danger": "#c8372d",
    "info": "#9cc8fa", "info_back": "#1a3350", "grey": "#d6d3c9", "grey_back": "#383733", "badge": "#1d1d1b", **NAV,
}
LOOKS = {"light": LIGHT, "dark": DARK}
_now = {"name": "light"}


def windows_is_dark():
    """Windows' "app mode" is dark."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except (ImportError, OSError):
        return False


def resolve(mode):
    return mode if mode in LOOKS else ("dark" if windows_is_dark() else "light")


def use(mode):
    _now["name"] = resolve(mode)


def name():
    return _now["name"]


def c(key):
    """The colour of that name in the look in use."""
    return LOOKS[_now["name"]][key]


STYLE = """
QWidget { font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 15px; color: @text; }
QMainWindow, QDialog, #page { background: @page; }
QToolTip { background: @menu; color: @text; border: 1px solid @line; padding: 5px; }
#rail, #railInner { background: @nav; border: none; }
#brand { color: @nav_text; font-size: 16px; font-weight: 600; background: transparent; border: none; text-align: left; padding: 4px 10px; }
#brand:hover { background: transparent; }
#navGroup { color: @nav_group; font-size: 11px; font-weight: 700; padding: 16px 10px 4px 10px; }
#rail QLineEdit { background: @nav_hover; color: @nav_text; border: 2px solid @nav_hover; border-radius: 10px; padding: 4px 10px; }
#rail QLineEdit:focus { border-color: @nav_group; }
#title { font-size: 22px; font-weight: 700; }
#hint, #fieldNote { color: @hint; font-size: 13px; }
#empty_step { color: @hint; padding: 24px; }
#welcome { font-size: 34px; font-weight: 700; }
#big { font-size: 17px; color: @hint; }
#warning { color: @bad; }
#card { background: @card; border: none; border-radius: 22px; }
#fieldName { background: transparent; border: none; font-weight: 600; }
#section { background: transparent; color: @hint; font-size: 13px; font-weight: 600; }
#rule { background: @line; border: none; max-height: 1px; min-height: 1px; }
#choice { background: @card; border: 2px solid @card; border-radius: 22px; }
#choice:hover { border-color: @mark; background: @hover; }
#choiceTitle { font-size: 20px; font-weight: 700; background: transparent; border: none; }
#choiceText { color: @hint; background: transparent; border: none; }
QPushButton { padding: 6px 14px; border: 2px solid transparent; border-radius: 10px; background: @button; color: @accent; font-weight: 500; }
QPushButton:hover { background: @button_hover; }
QPushButton:focus { border-color: @mark; }
QPushButton:disabled { color: @off; }
QPushButton#primary { background: @solid; color: @on_solid; font-weight: 600; }
QPushButton#primary:hover { background: @solid_hover; }
QPushButton#primary:disabled { background: @button; color: @off; }
QPushButton#danger { background: @danger; color: @on_solid; font-weight: 600; }
QPushButton#danger:disabled { background: @button; color: @off; }
QPushButton#chip { background: @chip; color: @chip_text; border-radius: 12px; padding: 4px 11px; font-size: 13px; }
QPushButton#chip:!checked { background: @button; color: @hint; }
QLineEdit#newWord { border-radius: 13px; padding: 2px 10px; font-size: 13px; }
#segments { background: @button; border: none; border-radius: 10px; }
QPushButton#segment { background: transparent; color: @text; border-radius: 8px; padding: 3px 12px; font-weight: 400; }
QPushButton#segment:checked { background: @segment; font-weight: 600; }
QTableView, QListWidget { background: @card; border: none; border-radius: 14px; padding: 8px; outline: none; font-size: 14px;
             selection-background-color: @selected; selection-color: @text; }
QTableView::item { border-bottom: 1px solid @line_soft; }
QTableView::item:selected { background: @selected; color: @text; }
QHeaderView { background: @card; border: none; }
QHeaderView::section { background: @card; color: @hint; border: none; border-bottom: 1px solid @line; padding: 7px 6px;
             font-size: 13px; font-weight: 600; }
QTableCornerButton::section { background: @card; border: none; }
QListWidget::item { padding: 7px 8px; border-radius: 10px; }
QListWidget::item:hover { background: @hover; }
QListWidget::item:selected { background: @selected; color: @text; }
#photos { background: transparent; padding: 0; }
#photos::item, #photos::item:hover, #photos::item:selected { background: transparent; padding: 0; }
QLineEdit { background: @field; padding: 4px 10px; border: 2px solid @field; border-radius: 10px; selection-background-color: @solid;
             selection-color: @on_solid; }
QLineEdit:focus { border-color: @mark; }
QComboBox { background: @button; padding: 5px 10px; border: 2px solid transparent; border-radius: 10px; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url({data}/arrow.png); width: 16px; height: 16px; }
QComboBox:hover { background: @button_hover; }
QComboBox:focus { border-color: @mark; }
QComboBox QAbstractItemView { background: @menu; border: 1px solid @line; border-radius: 0; padding: 4px;
             selection-background-color: @selected; selection-color: @text; }
QCheckBox { background: transparent; }
QCheckBox:disabled { color: @off; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid @hint; border-radius: 5px; background: @card; }
QCheckBox::indicator:checked { background: @solid; border-color: @solid; image: url({data}/check.png); }
QCheckBox::indicator:focus { border-color: @mark; }
QScrollArea { background: transparent; border: none; }
#clear { background: transparent; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: @button; color: @text; padding: 6px 14px; margin-right: 6px; border-radius: 10px; }
QTabBar::tab:selected { background: @segment; font-weight: 600; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle { background: @scroll; border-radius: 4px; margin: 1px; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QProgressBar { border: none; border-radius: 8px; text-align: center; background: @track; height: 18px; }
QProgressBar::chunk { background: @mark; border-radius: 8px; }
QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 12px; }
#preview { background: @track; border: none; border-radius: 14px; color: @hint; }
#footer { border-top: 1px solid @line; }
"""


def stylesheet():
    """STYLE with the colours of the look in use."""
    here = Path(__file__).resolve().parent / "data"
    return re.sub(r"@([a-z_0-9]+)", lambda m: c(m.group(1)), STYLE).replace("{data}", here.as_posix())


def apply_theme(app, mode="auto"):
    """The look for the whole app: its palette, and Windows' title bars and own dialogs with it."""
    use(mode)
    if mode in LOOKS:
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark if mode == "dark" else Qt.ColorScheme.Light)
    else:
        app.styleHints().unsetColorScheme()          # Windows decides, and tells when it changes
    if app.style().name().lower() != "fusion":       # setting it again would redo every widget
        app.setStyle("Fusion")
    pal = QPalette()
    for role, key in ((QPalette.Window, "page"), (QPalette.WindowText, "text"), (QPalette.Base, "card"),
                      (QPalette.AlternateBase, "page"), (QPalette.Text, "text"), (QPalette.Button, "button"),
                      (QPalette.ButtonText, "text"), (QPalette.ToolTipBase, "menu"), (QPalette.ToolTipText, "text"),
                      (QPalette.Highlight, "selected"), (QPalette.HighlightedText, "text"),
                      (QPalette.PlaceholderText, "hint"), (QPalette.Link, "accent")):
        pal.setColor(role, QColor(c(key)))
    app.setPalette(pal)


# A status and its label's colours (background, text)
PILLS = {
    "written": ("good_back", "good"),
    "accepted": ("info_back", "info"),
    "rejected": ("grey_back", "grey"),       # your own choice, not a problem
    "failed": ("bad_back", "bad"),
    "pending": ("grey_back", "grey"),
}
PILL_ROLE = Qt.UserRole + 1      # the status code that decides a pill's colour


class PillDelegate(QStyledItemDelegate):
    """Draws a status as a rounded coloured label."""

    def paint(self, painter, option, index):
        text = index.data(Qt.DisplayRole) or ""
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        if not text:
            return
        back, fore = (c(k) for k in PILLS.get(index.data(PILL_ROLE), PILLS["pending"]))
        metrics = option.fontMetrics
        r = QRectF(option.rect).adjusted(5, 4, -5, -4)
        width = min(r.width(), metrics.horizontalAdvance(text) + 18)
        pill = QRectF(r.x(), r.y(), width, r.height())
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(back))
        painter.drawRoundedRect(pill, r.height() / 2, r.height() / 2)
        painter.setPen(QColor(fore))
        painter.drawText(pill.adjusted(9, 0, -9, 0), Qt.AlignLeft | Qt.AlignVCenter,
                         metrics.elidedText(text, Qt.ElideRight, int(width - 18)))
        painter.restore()

    def sizeHint(self, option, index):
        hint = super().sizeHint(option, index)
        hint.setWidth(hint.width() + 36)
        return hint


def table_look(t):
    """One table setup everywhere: no grid, no row numbers, rows 32 px, headings on the left."""
    from PySide6.QtWidgets import QAbstractItemView
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setTextElideMode(Qt.ElideMiddle)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.verticalHeader().setDefaultSectionSize(32)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setHighlightSections(False)
