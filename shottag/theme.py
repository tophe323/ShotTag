"""ShotTag's look, which is ClipShrink's look, so the two apps read as one family.

STYLE and the palette in apply_theme are copied unchanged from ClipShrink
(C:\\Claude\\VideoConverter\\clipshrink\\ui.py, STYLE and apply_theme). When ClipShrink's look
changes, copy them here again. EXTRA styles the widgets ClipShrink does not use (lists, text
fields, splitters, the photo preview) with the same colours and corners."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

# --- ClipShrink's own stylesheet, unchanged ----------------------------------------------
CLIPSHRINK_STYLE = """
QWidget { font-family: 'Segoe UI'; font-size: 10.5pt; color: #1f2933; }
QMainWindow, #page { background: #f7f8fa; }
#rail { background: #16202b; }
#stepOn  { color: white; font-weight: 600; background: #2c3a48; border-radius: 8px; border-left: 3px solid #2fa37c; padding: 10px; }
#stepOff { color: #9fb0c0; padding: 10px; }
#stepDone { color: #d5dee6; padding: 10px; }
#stepCheck { color: #5fd3a5; font-weight: 700; background: transparent; border: none; padding: 0; }
#title { font-size: 18pt; font-weight: 600; }
#hint  { color: #52606d; }
#big   { font-size: 22pt; font-weight: 600; color: #0b6e4f; }
#card  { background: white; border: 1px solid #e3e7ec; border-radius: 10px; }
#statTitle { color: #3e4c59; font-size: 10pt; background: transparent; border: none; }
#statValue { font-size: 17pt; font-weight: 600; background: transparent; border: none; }
#statGood { font-size: 17pt; font-weight: 600; color: #0b7a55; background: transparent; border: none; }
#barLabel { font-size: 10pt; background: transparent; border: none; }
QPushButton { padding: 7px 14px; border: 1px solid #cdd4db; border-radius: 8px; background: white; }
QPushButton:hover { background: #eef1f4; }
QPushButton:disabled { color: #a0a8b0; background: #f0f1f3; }
QPushButton#primary { background: #0b6e4f; color: white; border: none; font-weight: 600; padding: 9px 20px; }
QPushButton#primary:hover { background: #095c42; }
QPushButton#primary:disabled { background: #b6c9c2; color: white; }
QPushButton#next { background: #16202b; color: white; border: none; font-weight: 600; padding: 9px 20px; }
QPushButton#next:hover { background: #2c3a48; }
QPushButton#next:disabled { background: #b8c0c8; color: white; }
QPushButton#danger { background: #b42318; color: white; border: none; font-weight: 600; padding: 9px 20px; }
QPushButton#danger:disabled { background: #e0bdb9; color: white; }
QPushButton#tab { border: 1px solid transparent; background: transparent; padding: 5px 12px; }
QPushButton#tab:hover { background: #eef1f4; }
QPushButton#tab:checked { background: white; border: 1px solid #cdd4db; font-weight: 600; }
QPushButton#view { padding: 7px 10px; }
QPushButton#view:checked { background: #dcefe7; border: 1px solid #0b6e4f; font-weight: 600; }
QTableWidget { background: white; border: 1px solid #e3e7ec; border-radius: 10px; }
QHeaderView::section { background: white; border: none; border-bottom: 1px solid #e3e7ec; padding: 7px 6px; font-weight: 600; }
QTableWidget { selection-background-color: #bfe3d4; selection-color: #1f2933; }
QTableWidget::item { border-bottom: 1px solid #f0f2f5; }
QTableWidget::item:selected { background: #bfe3d4; color: #1f2933; }
QTextBrowser { background: white; border: 1px solid #e3e7ec; border-radius: 8px; }
QComboBox { background: white; padding: 5px; border: 1px solid #cdd4db; border-radius: 8px; }
QCheckBox { background: transparent; }
QCheckBox:disabled { color: #a0a8b0; }
QDoubleSpinBox { background: white; padding: 4px; border: 1px solid #cdd4db; border-radius: 6px; }
QDoubleSpinBox:disabled { background: #f0f1f3; color: #a0a8b0; }
QScrollArea { background: transparent; border: none; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #52606d; border-radius: 4px; background: white; }
QCheckBox::indicator:checked { background: #0b6e4f; border-color: #0b6e4f; }
QProgressBar { border: 1px solid #cdd4db; border-radius: 8px; text-align: center; background: white; height: 22px; }
QProgressBar::chunk { background: #2fa37c; border-radius: 7px; }
QProgressBar#barGreen { border: none; background: #dcefe7; border-radius: 5px; height: 10px; max-height: 10px; min-height: 10px; }
QProgressBar#barGreen::chunk { background: #0f9d6f; border-radius: 5px; }
QProgressBar#barBlue { border: none; background: #e1ebfa; border-radius: 5px; height: 10px; max-height: 10px; min-height: 10px; }
QProgressBar#barBlue::chunk { background: #4a90e2; border-radius: 5px; }
"""

# --- The same colours on the widgets only ShotTag has ------------------------------------
EXTRA = """
QTableView { background: white; border: 1px solid #e3e7ec; border-radius: 10px;
             selection-background-color: #bfe3d4; selection-color: #1f2933; }
QTableView::item { border-bottom: 1px solid #f0f2f5; }
QTableView::item:selected { background: #bfe3d4; color: #1f2933; }
QListWidget { background: white; border: 1px solid #e3e7ec; border-radius: 10px; padding: 4px; outline: none; }
QListWidget::item { padding: 7px 8px; border-radius: 6px; }
QListWidget::item:hover { background: #eef1f4; }
QListWidget::item:selected { background: #bfe3d4; color: #1f2933; }
QLineEdit { background: white; padding: 6px; border: 1px solid #cdd4db; border-radius: 8px; }
QLineEdit:focus { border-color: #0b6e4f; }
QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 12px; }
#preview { background: white; border: 1px solid #e3e7ec; border-radius: 10px; color: #52606d; }
#fieldName { background: transparent; border: none; }
#choice { background: white; border: 1px solid #e3e7ec; border-radius: 10px; }
#choice:hover { border-color: #0b6e4f; background: #f3faf7; }
#rail QComboBox { color: #1f2933; }
"""

STYLE = CLIPSHRINK_STYLE + EXTRA

RAIL_NAME = "color:white; font-size:15pt; font-weight:600; padding:6px 10px 14px 10px;"
RAIL_BUTTON = ("QPushButton { color:#cfd8e0; background:transparent; border:1px solid #52606d; text-align:left; }"
               "QPushButton:hover { background:#3a4a5a; }")
WELCOME_TITLE = "font-size:30pt; font-weight:700;"
WELCOME_ICON = "font-family:'Segoe UI Emoji'; font-size:24pt; background:transparent; border:none;"
WELCOME_TEXT = "font-size:12pt; background:transparent; border:none;"
WELCOME_BUTTON = "font-size:13pt; padding:12px 40px;"


def apply_theme(app):
    """One light look on every PC, as ClipShrink does. Without it, Windows' dark theme draws
    dark tick boxes and selections on the light tables, which hides them."""
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, colour in ((QPalette.Window, "#f6f7f9"), (QPalette.WindowText, "#1f2933"), (QPalette.Base, "#ffffff"),
                         (QPalette.AlternateBase, "#f6f7f9"), (QPalette.Text, "#1f2933"), (QPalette.Button, "#ffffff"),
                         (QPalette.ButtonText, "#1f2933"), (QPalette.ToolTipBase, "#ffffff"),
                         (QPalette.ToolTipText, "#1f2933"), (QPalette.Highlight, "#bfe3d4"),
                         (QPalette.HighlightedText, "#1f2933"), (QPalette.PlaceholderText, "#7b8794")):
        pal.setColor(role, QColor(colour))
    app.setPalette(pal)


# ClipShrink's status pill colours: green done, blue under way, red refused, amber warning, grey waiting.
PILLS = {
    "written": ("#d7f0e4", "#0b6e4f"),
    "accepted": ("#dbeafe", "#1d4ed8"),
    "rejected": ("#e8ebef", "#4b5563"),      # your own choice: grey, like ClipShrink's neutral states
    "failed": ("#fde2df", "#b42318"),        # red, like ClipShrink's "Failed"
    "pending": ("#e8ebef", "#4b5563"),
}
PILL_ROLE = Qt.UserRole + 1      # the status code that decides a pill's colour


class PillDelegate(QStyledItemDelegate):
    """Draws a status as a rounded coloured label, as ClipShrink's tables do."""

    def paint(self, painter, option, index):
        text = index.data(Qt.DisplayRole) or ""
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        if not text:
            return
        back, fore = PILLS.get(index.data(PILL_ROLE), PILLS["pending"])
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
    """ClipShrink's table setup: no grid, no row numbers, rows 32 px, headings on the left."""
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
