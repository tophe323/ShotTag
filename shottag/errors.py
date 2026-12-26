"""The error log: what ShotTag did and what went wrong, in %LOCALAPPDATA%\\ShotTag\\logs on this
computer. It names files and folders, never an API key. An error after a click is logged and shown;
a window that stops answering leaves in the log where the program was; so does a native crash."""
import faulthandler, logging, logging.handlers, platform, re, sys, threading, time, traceback
from . import config, tools

log = logging.getLogger("shottag")
log.addHandler(logging.NullHandler())
KEYS = re.compile(r"(AIza|sk-)[\w-]{10,}")
_open = []              # the handler and the crash file, while the log is open
_last = {}              # when each error was last shown


class _Format(logging.Formatter):
    def format(self, record):
        return KEYS.sub(r"\1…", super().format(record))


def path():
    return tools.logs() / "shottag.log"


def start():
    """Opens the log: 1 MB, with the three before it kept. A folder that cannot be written is no reason not to start."""
    stop()
    log.setLevel(logging.INFO)
    try:
        path().parent.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(path(), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        h.setFormatter(_Format("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        _open.append(h)
        crash = open(path().with_name("crash.log"), "a", encoding="utf-8")
        _open.append(crash)
        faulthandler.enable(crash)
    except OSError:
        pass
    log.info("%s %s starts, %s", config.APP, config.VERSION, platform.platform())


def stop():
    if faulthandler.is_enabled() and len(_open) > 1:
        faulthandler.disable()
    while _open:
        x = _open.pop()
        if isinstance(x, logging.Handler):
            log.removeHandler(x)
        x.close()


def hook():
    """Errors nobody caught, in a click or in a thread, go to the log; one in a click is shown too."""
    def caught(kind, e, tb):
        if issubclass(kind, KeyboardInterrupt):
            return sys.__excepthook__(kind, e, tb)
        log.error("Not expected:\n%s", "".join(traceback.format_exception(kind, e, tb)))
        text = f"{kind.__name__}: {e}"[:300]
        now = time.monotonic()
        if now - _last.get(text, -60) > 5:              # the same one over and over is shown once
            show(text)
        _last[text] = time.monotonic()
    sys.excepthook = caught
    threading.excepthook = lambda a: log.error(
        "In a thread:\n%s", "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))


def show(text):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from .i18n import tr
    if not QApplication.instance():
        return
    box = QMessageBox(QMessageBox.Warning, config.APP, tr("Something went wrong, and this step stopped.") + "\n\n" + text,
                      parent=QApplication.activeWindow())
    box.setInformativeText(tr("The error log has the details."))
    see = box.addButton(tr("Open the log folder"), QMessageBox.ActionRole)
    box.addButton(QMessageBox.Close)
    box.exec()
    if box.clickedButton() is see:
        open_folder()


def open_folder():
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    path().parent.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path().parent)))


class Watch:
    """The window beats while it answers. Without a beat for `after` seconds, the log gets the place
    where the main thread is, once per silence."""

    def __init__(self, after=60, every=5):
        self.after, self.every = after, every
        self.main = threading.get_ident()
        self._end = threading.Event()
        self.beat()
        threading.Thread(target=self._run, daemon=True).start()

    def beat(self):
        self._at, self._told = time.monotonic(), False

    def stop(self):
        self._end.set()

    def _run(self):
        while not self._end.wait(self.every):
            quiet = time.monotonic() - self._at
            if quiet > self.after and not self._told:
                self._told = True
                frame = sys._current_frames().get(self.main)
                log.warning("No answer for %.0f s. The program is here:\n%s", quiet, "".join(traceback.format_stack(frame)))
