"""ExifTool, kept running between commands (-stay_open), so reading tens of thousands of
files does not start tens of thousands of processes."""
import json, subprocess, threading
from . import config, tools

READY = "{ready}"
ERR_READY = "{shottag-stderr-done}"


class ExifToolError(RuntimeError):
    pass


def refused(err):
    """ExifTool's complaints about tags it did not write, from its error output."""
    return [l for l in err.splitlines() if l.startswith(("Error", "Warning: Error", "Warning: Can't", "Warning: Not"))]


class ExifTool:
    def __init__(self, exe=None):
        self.exe = str(exe or tools.exiftool_exe())
        self.proc = None
        self.lock = threading.Lock()
        self._err = []
        self._done = threading.Event()

    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        self.proc = subprocess.Popen(
            [self.exe, "-config", str(config.EXIFTOOL_CONFIG), "-stay_open", "True", "-@", "-", "-common_args", "-charset", "filename=utf8",
             "-charset", "utf8"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=tools.NOWIN)
        self._err = []
        threading.Thread(target=self._drain, args=(self.proc.stderr,), daemon=True).start()

    def _drain(self, pipe):
        for line in iter(pipe.readline, b""):
            text = line.decode("utf-8", "replace")
            if text.strip() == ERR_READY:
                self._done.set()
            else:
                self._err.append(text)

    def close(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write(b"-stay_open\nFalse\n")
                self.proc.stdin.flush()
                self.proc.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
        self.proc = None

    def kill(self):
        if self.proc:
            try:
                self.proc.kill()
            except OSError:
                pass
        self.proc = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *a):
        self.close()

    def execute(self, *args):
        """Runs one ExifTool command and returns (stdout, stderr)."""
        with self.lock:
            self.start()
            self._err.clear()
            self._done.clear()
            payload = "\n".join(str(a) for a in args) + f"\n-echo4\n{ERR_READY}\n-execute\n"
            self.proc.stdin.write(payload.encode("utf-8"))
            self.proc.stdin.flush()
            out = bytearray()
            while not out.rstrip().endswith(READY.encode()):
                chunk = self.proc.stdout.read1(1 << 16)
                if not chunk:
                    raise ExifToolError("ExifTool stopped: " + "".join(self._err))
                out += chunk
            self._done.wait(30)
            text = out.decode("utf-8", "replace").rstrip()
            text = text[: -len(READY)]
            return text, "".join(self._err)

    def read(self, paths, tags=(), extra=()):
        """Metadata of several files as a list of dicts (numbers as numbers: -n)."""
        if not paths:
            return []
        args = ["-json", "-n", "-struct", *extra, *(f"-{t}" for t in tags), *map(str, paths)]
        try:
            out, err = self.execute(*args)
        except (OSError, ExifToolError):
            # The ExifTool process ended under us. Reading changes nothing: start it again once.
            self.kill()
            out, err = self.execute(*args)
        if not out.strip():
            return []
        try:
            return json.loads(out)
        except json.JSONDecodeError as e:
            raise ExifToolError(f"Unreadable ExifTool answer: {e}: {err}")

    def write(self, path, assignments, extra=()):
        """Writes tags in place. assignments: list of "-Group:Tag=value" strings. Returns stderr."""
        out, err = self.execute("-overwrite_original", "-P", *extra, *assignments, str(path))
        if "1 image files updated" not in out and "1 image files created" not in out:
            raise ExifToolError((err or out).strip() or "ExifTool did not update the file")
        problems = refused(err)
        if problems:
            # A tag ExifTool refused while it wrote the others: the file must go back as it was.
            raise ExifToolError("; ".join(problems))
        return err

    def version(self):
        out, _ = self.execute("-ver")
        return out.strip()


_shared = None


def shared():
    global _shared
    if _shared is None:
        _shared = ExifTool()
    return _shared
