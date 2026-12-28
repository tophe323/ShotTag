"""Every key of the app's pages, in one place. Delete, on Photos and Search, is the only key that can send a photo to
the Recycle Bin, and it only stages it.

where: "page" works anywhere on the page, "grid" only with the photos focused."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut

PHOTOS = (  # keys, action, where, what it says
    (("A",), "use", "page", "Use the suggested album"),
    (("Shift+A",), "approve_shown", "page", "Accept the details of every photo shown"),
    (("R",), "refuse", "page", "Keep, put back, or do not use"),
    (("Shift+R",), "keep_shown", "page", "Keep everything shown in Review junk"),
    (("Return", "Enter"), "approve", "grid", "Accept the details of the photo"),
    (("F",), "favourite", "page", "Favourite"),
    (("W",), "wallpaper", "page", "Wallpaper"),
    (("C",), "cover", "page", "Cover"),
    (("M",), "move_menu", "page", "Move to another folder"),
    (("N",), "next_to_check", "page", "Next one to check"),
    (("F2",), "rename_album", "page", "Rename the album"),
    (("Space",), "large", "grid", "Large preview"),
    (("Delete",), "bin", "grid", "Put in the Recycle Bin"),
)

REVIEW = (  # Dates & places, Confirm matches
    (("A",), "accept", "page", "Accept the suggestion"),
    (("R",), "reject", "page", "Reject the suggestion"),
    (("Shift+A",), "accept_shown", "page", "Accept everything shown, after a question"),
    (("Shift+R",), "reject_shown", "page", "Reject everything shown, after a question"),
    (("N",), "next_to_check", "page", "Next one to check"),
    (("Space",), "large", "grid", "Large preview"),
    (("Delete",), "no_delete", "page", "Nothing: a message says to use R"),
)
NAMES = (  # Name new faces
    (("Return", "Enter"), "type_name", "grid", "Type the name"),
    (("I",), "ignore", "page", "Ignore this person"),
    (("N",), "next_face", "page", "Next person"),
    (("Space",), "large", "grid", "Large preview"),
    (("Delete",), "no_delete", "page", "Nothing: a message says to use R"),
)
KNOWN = (  # Known faces
    (("R",), "reject", "page", "Not this person"),
    (("I",), "ignore", "page", "Ignore this face"),
    (("F2",), "rename", "page", "Rename the person"),
    (("Space",), "large", "grid", "Large preview"),
    (("Delete",), "no_delete", "page", "Nothing: a message says to use R"),
)
SEARCH = (  # Search: on the photos of the open folder only
    (("F",), "favourite", "page", "Favourite"),
    (("W",), "wallpaper", "page", "Wallpaper"),
    (("C",), "cover", "page", "Cover"),
    (("Space",), "large", "grid", "Large preview"),
    (("Delete",), "bin", "grid", "Put in the Recycle Bin"),
)
WINDOW = (
    (("Ctrl+Z",), "undo", "page", "Take back the last decision"),
    (("Ctrl+F",), "find", "page", "Search"),
    (("Ctrl+O",), "choose_folder", "page", "Open a folder"),
    (("Ctrl+S",), "write_accepted", "page", "Check and apply the changes"),
)


def install(table, page, grid):
    """Connects the keys to the page's methods."""
    for keys, action, where, _say in table:
        for key in keys:
            sc = QShortcut(QKeySequence(key), grid if where == "grid" else page)
            sc.setContext(Qt.WidgetShortcut if where == "grid" else Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(lambda fn=getattr(page, action): fn())
