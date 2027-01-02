"""The small pictures the pages show: photos, HEIC ones read beside the window so that scrolling stays smooth, and
videos as five pictures taken across them, one after the other.

The five pictures of a video are kept on this PC (%LOCALAPPDATA%\\ShotTag\\previews) so that they are taken once. They
are made again when missing. Nothing here writes beside the photos."""
import contextlib
import hashlib
import logging
import os
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QRect, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap
from . import tools

log = logging.getLogger(__name__)
SLOW = (".heic", ".heif")               # a fifth of a second each, when Qt reads a JPEG in a twentieth
SHOTS = 5                               # pictures of a video
SIDE = 480                              # how wide or high they are kept, at most
SMALL = 240                             # and how wide or high in the grid
EVERY = 900                             # milliseconds between two of them
ROOM = 400 * 1024 * 1024                # the oldest previews go beyond this
_threads = ThreadPoolExecutor(2, thread_name_prefix="pictures")
_reading = set()                        # the files being read beside the window


def read_image(path, side):
    """A photo at most side pixels wide or high, upright; an empty one when it cannot be read. Works in any thread."""
    img = QImage()
    if Path(path).suffix.lower() not in SLOW:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > side:
            reader.setScaledSize(size.scaled(side, side, Qt.KeepAspectRatio))
        img = reader.read()
    if img.isNull():                            # HEIC and others Qt does not read
        try:
            from . import faces
            im = faces.load_image(path, side)
            img = QImage(im.tobytes(), im.width, im.height, 3 * im.width, QImage.Format_RGB888).copy()
        except Exception:
            return QImage()
    return img


def load_pixmap(path, side):
    return QPixmap.fromImage(read_image(path, side))


def as_pixmap(x):
    return x if isinstance(x, QPixmap) else QPixmap.fromImage(x)


class Loader(QObject):
    """Pictures for a list, read one at a time while the page keeps answering. The last ones asked for come first.
    load(key) gives an image; the key is a path, or starts with one. Slow formats are read beside the window."""
    ready = Signal()
    _read = Signal(object, object)

    def __init__(self, load, most):
        super().__init__()
        self.load, self.most, self.kept, self.wanted, self.away = load, most, {}, [], set()
        self.timer = QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._one)
        self._read.connect(self._came)

    def get(self, key):
        """The picture, or None while it loads."""
        if key not in self.kept:
            if key not in self.wanted and key not in self.away:
                self.wanted.append(key)
                del self.wanted[:-200]                  # scrolled past: asked again when it is back on screen
            if not self.timer.isActive():
                self.timer.start()
            return None
        return self.kept[key]

    def forget(self):
        """Another folder opens, or the files changed."""
        self.kept, self.wanted = {}, []

    @staticmethod
    def slow(key):
        return Path(key[0] if isinstance(key, tuple) else key).suffix.lower() in SLOW

    def _one(self):
        full = len(self.away) >= 2
        key = next((k for k in reversed(self.wanted) if not (full and self.slow(k))), None)
        if key is None or Films.resting:
            self.timer.stop()                           # the next one that comes back starts it again
            return
        self.wanted.remove(key)
        if self.slow(key):
            self.away.add(key)
            f = _threads.submit(self._beside, key)
            _reading.add(f)
            f.add_done_callback(_reading.discard)
        else:
            self._keep(key, self._safe(key))

    def _safe(self, key):
        try:
            return self.load(key)
        except Exception:                               # a file that is gone or damaged: an empty place
            return QImage()

    def _beside(self, key):
        img = self._safe(key)
        with contextlib.suppress(RuntimeError):         # the window closed meanwhile
            self._read.emit(key, img)

    def _came(self, key, img):
        self.away.discard(key)
        self._keep(key, img)
        if self.wanted:
            self.timer.start()

    def _keep(self, key, img):
        while len(self.kept) >= self.most:
            self.kept.pop(next(iter(self.kept)))
        self.kept[key] = as_pixmap(img)
        self.ready.emit()


def free(path):
    """Whether no program keeps this file from being moved. Only asks Windows; the file is not touched."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype, k.CreateFileW.argtypes = wintypes.HANDLE, [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                                                      wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.CreateFileW(str(path), 0x00010000, 7, None, 3, 0, None)       # the right to move it, sharing everything
    if h == wintypes.HANDLE(-1).value:
        return ctypes.get_last_error() != 32                            # 32: in use
    k.CloseHandle(h)
    return True


def wait_free(path, seconds=5):
    """Qt closes a video it was still opening a moment after it is told to."""
    end = time.monotonic() + seconds
    while not free(path) and time.monotonic() < end:
        QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        time.sleep(.01)


# --- videos

def folder():
    return tools._local() / "previews"


def kept_at(path):
    """Where the pictures of this video are kept: the same file moved keeps them, a changed one does not."""
    st = os.stat(path)
    name = f"{Path(path).name}|{st.st_size}|{st.st_mtime_ns}|{SHOTS}|{SIDE}"
    return folder() / (hashlib.sha1(name.encode("utf-8", "surrogatepass")).hexdigest() + ".jpg")


def strip(shots):
    """The pictures side by side in one image."""
    w, h = shots[0].width(), shots[0].height()
    out = QImage(w * len(shots), h, QImage.Format_RGB32)
    out.fill(0)
    p = QPainter(out)
    for n, s in enumerate(shots):
        p.drawImage(QRect(n * w, 0, w, h), s)
    p.end()
    return out


def cut(img):
    w = img.width() // SHOTS
    return [img.copy(n * w, 0, w, img.height()) for n in range(SHOTS)] if w else []


def tidy(room=ROOM):
    """The previews not used for longest go when they take too much room."""
    with contextlib.suppress(OSError):
        files = sorted(((f.stat().st_mtime, f.stat().st_size, f) for f in folder().glob("*.jpg")), key=lambda x: x[:2], reverse=True)
        total = 0
        for _t, size, f in files:
            total += size
            if total > room:
                f.unlink(missing_ok=True)


class Taker(QObject):
    """Takes five pictures out of a video with Qt's own player, without sound and without a window."""
    done = Signal(str, object)          # path, [QImage]: empty when the video cannot be read
    WHOLE, ONE = 9000, 1500             # milliseconds it may take, for the video and for one picture

    def __init__(self):
        super().__init__()
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
        self.kinds = QMediaPlayer
        self.player, self.sink, self.path = QMediaPlayer(self), QVideoSink(self), None
        self.player.setVideoSink(self.sink)
        self.player.mediaStatusChanged.connect(self._status)
        self.player.errorOccurred.connect(lambda *_a: self._end())
        self.sink.videoFrameChanged.connect(self._frame)
        self.whole, self.one = QTimer(self, singleShot=True, interval=self.WHOLE), QTimer(self, singleShot=True, interval=self.ONE)
        self.whole.timeout.connect(self._end)
        self.one.timeout.connect(self._late)

    def take(self, path):
        self.path, self.shots, self.want, self.last = str(path), [], None, None
        self.whole.start()
        self.player.setSource(QUrl.fromLocalFile(self.path))

    def stop(self):
        """Lets go of the file, whatever it was doing."""
        self.path = None
        self.whole.stop()
        self.one.stop()
        self.player.stop()
        self.player.setSource(QUrl())

    def _status(self, status):
        if self.path is None:
            return
        if status == self.kinds.LoadedMedia and self.want is None:
            if not self.player.hasVideo():
                self._end()
                return
            self.player.pause()
            self._go()
        elif status == self.kinds.InvalidMedia:
            self._end()

    def _go(self):
        self.want, self.last = int(self.player.duration() * (len(self.shots) + .5) / SHOTS), None
        self.one.start()
        self.player.setPosition(self.want)

    def _frame(self, frame):
        if self.path is None or self.want is None or not frame.isValid():
            return
        self.last = frame
        if frame.startTime() < 0 or abs(frame.startTime() / 1000 - self.want) < 600:
            self._keep(frame)

    def _late(self):
        """No picture exactly there: the last one that came will do."""
        if self.path is not None:
            self._keep(self.last) if self.last is not None else self._end()

    def _keep(self, frame):
        self.one.stop()
        img = frame.toImage()
        if img.isNull():
            self._end()
            return
        size = self.shots[0].size() if self.shots else img.size().scaled(SIDE, SIDE, Qt.KeepAspectRatio).expandedTo(img.size().scaled(1, 1, Qt.KeepAspectRatio))
        self.shots.append(img.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32))
        self.want = None
        if len(self.shots) == SHOTS:
            self._end()
        else:
            QTimer.singleShot(40, lambda path=self.path: self._go() if path is not None and self.path == path else None)

    def _end(self):
        if self.path is None:
            return
        path, shots = self.path, self.shots
        self.stop()
        self.done.emit(path, [shots[n % len(shots)] for n in range(SHOTS)] if shots else [])


class Films(QObject):
    """Every video on screen as five pictures in turn. Pages ask for the picture of the moment while they draw, and draw
    again at each beat; with no video on screen nothing runs."""
    beat = Signal()                     # time for the next picture, or a video just got its pictures
    resting = False                     # files are being written or moved: nothing may hold one open

    def __init__(self):
        super().__init__()
        self.n, self.kept, self.used, self.wanted, self.taker, self._tidied = 0, {}, {}, [], None, False
        self.clock, self.work = QTimer(self, interval=EVERY), QTimer(self, singleShot=True, interval=0)
        self.clock.timeout.connect(self._beat)
        self.work.timeout.connect(self._next)

    def get(self, path, big=False):
        """The picture of this video for now; None while they are made, an empty one when it cannot be read."""
        path = str(path)
        self.used[path, big] = self.n
        if not self.clock.isActive() and not self.resting:
            self.clock.start()
        if (path, big) not in self.kept:
            if (path, big) not in self.wanted:
                self.wanted.append((path, big))
                del self.wanted[:-300]
                if not self.work.isActive() and not self._taking():
                    self.work.start()
            return None
        shots = self.kept[path, big]
        return shots[(self.n + zlib.crc32(path.encode("utf-8", "surrogatepass"))) % len(shots)] if shots else QPixmap()

    def _taking(self):
        return self.taker is not None and self.taker.path is not None

    def _beat(self):
        self.n += 1
        if len(self.kept) > 150:                        # the ones no longer on screen
            for k in [k for k in self.kept if self.used.get(k, 0) < self.n - 3]:
                del self.kept[k]
        self.beat.emit()
        if all(at < self.n - 3 for at in self.used.values()):
            self.clock.stop()
            self.used.clear()

    def _next(self):
        if self.resting or self._taking() or not self.wanted:
            return
        path, big = self.wanted.pop()                   # the last ones asked for are the ones on screen
        try:
            at = kept_at(path)
        except OSError:
            self._keep(path, big, [])
            return
        img = QImage(str(at)) if at.is_file() else QImage()
        if not img.isNull():
            with contextlib.suppress(OSError):
                os.utime(at)                            # used today
            self._keep(path, big, cut(img))
            return
        if self.taker is None:
            try:
                self.taker = Taker()
            except ImportError:
                log.exception("Videos cannot be read")
                self._keep(path, big, [])
                return
            self.taker.done.connect(self._taken)
        self._for = big
        self.taker.take(path)

    def _taken(self, path, shots):
        if shots:
            try:
                folder().mkdir(parents=True, exist_ok=True)
                strip(shots).save(str(kept_at(path)), "JPG", 82)
                if not self._tidied:
                    self._tidied = True
                    tidy()
            except OSError:
                log.warning("A video preview was not kept")
        self._keep(path, self._for, shots)

    def _keep(self, path, big, shots):
        self.kept[path, big] = [QPixmap.fromImage(s if big else s.scaled(SMALL, SMALL, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
                                for s in shots]
        self.beat.emit()
        if self.wanted:
            self.work.start()

    @contextlib.contextmanager
    def rest(self):
        """While files are written or moved: no video stays open, no photo is being read."""
        before, Films.resting = Films.resting, True
        try:
            self.clock.stop()
            if self._taking():
                path = self.taker.path
                self.wanted.append((path, self._for))
                self.taker.stop()
                wait_free(path)
            wait(list(_reading), timeout=10)
            yield
        finally:
            Films.resting = before
            if not before:
                self.work.start()
                self.clock.start()
