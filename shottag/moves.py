"""Moving pictures into album folders, and deleting the ones you chose, safely.

- plan_moves() is the dry run: it names every destination and touches nothing.
- A file is never overwritten: a name already taken by another picture gets " (2)"; the very
  same picture already there is left where it is.
- On the same drive a move is a rename. Across drives the file is copied, the copy checked by
  hash, and only then the original removed.
- Every move is in the journal before it happens; undo moves each file back, never over another.
- Deleting asks first, and only uses the Windows Recycle Bin. Where a drive has none (network
  shares, some USB sticks), ShotTag does not delete at all and says so.
- A sidecar (photo.jpg.xmp) moves with its photo."""
import ctypes
import os
import shutil
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from . import tools

MESSAGES = [t for t in (
    "Restored.",
    "Not restored: the file is no longer where ShotTag put it.",
    "Not restored: another file is now in its old place.",
)]


@dataclass
class Move:
    src: Path
    dst: Path
    action: str = "move"        # move, already_there


def same_drive(a, b):
    return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()


def _free_name(folder, name, taken):
    p = Path(folder) / name
    stem, suf = Path(name).stem, Path(name).suffix
    n = 2
    while p.exists() or str(p).lower() in taken:
        p = Path(folder) / f"{stem} ({n}){suf}"
        n += 1
    return p


def plan_moves(files, folder):
    """Where each file would go in folder, and its sidecar with it. Touches nothing."""
    folder = Path(folder)
    out, taken = [], set()
    for f in files:
        f = Path(f)
        dst = folder / f.name
        if dst.exists() and dst.stat().st_size == f.stat().st_size and tools.sha256(dst) == tools.sha256(f):
            out.append(Move(f, dst, "already_there"))
            continue
        dst = _free_name(folder, f.name, taken)
        taken.add(str(dst).lower())
        out.append(Move(f, dst))
        car = f.with_name(f.name + ".xmp")
        if car.is_file():
            out.append(Move(car, dst.with_name(dst.name + ".xmp")))
    return out


def _copy(a, b):
    shutil.copy2(a, b)


def _move_one(src, dst):
    """Moves one file without ever overwriting. Returns its SHA-256 when it crossed drives."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if same_drive(src, dst):
        os.rename(src, dst)              # raises if dst exists: never overwrites
        return None
    before = tools.sha256(src)
    tmp = dst.with_name(dst.name + ".shottag-copy")
    try:
        _copy(src, tmp)
        if tools.sha256(tmp) != before:
            raise OSError("the copy on the other drive differs from the original")
        os.rename(tmp, dst)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    os.remove(src)
    return before


def apply(plan, journal, root="", progress=None, cancelled=lambda: False, run=None):
    """Moves every planned file. Returns the batch id. cancelled() stops between two files, never between a
    photo and its sidecar."""
    batch = journal.new_batch("move", root, run)
    for k, m in enumerate(plan):
        if progress:
            progress(k, len(plan))
        if m.src.suffix.lower() != ".xmp" and cancelled():
            break
        if m.action == "already_there":
            journal.add_move(batch, src=str(m.src), dst=str(m.dst), status="already_there")
            continue
        try:
            st = m.src.stat()
        except OSError as e:                # gone, or its drive is: the others still move
            journal.add_move(batch, src=str(m.src), dst=str(m.dst), status="failed", message=str(e))
            continue
        mid = journal.add_move(batch, src=str(m.src), dst=str(m.dst), size=st.st_size, mtime=st.st_mtime_ns,
                               status="moving")
        try:
            sha = _move_one(m.src, m.dst)
            journal.update_move(mid, status="moved", sha256=sha)
        except Exception as e:
            journal.update_move(mid, status="failed", message=str(e))
    from . import writer
    writer.keep_copy(journal, batch)
    return batch


def undo(batch, journal, progress=lambda: None, cancelled=lambda: False):
    """Moves every file of a batch back, newest first. Never over another file. cancelled() stops between two
    photos; the rest can still be undone."""
    out, stopped = [], False
    for r in reversed(journal.moves(batch)):
        if r["status"] != "moved" or r["undone"]:
            continue
        if r["src"].lower().endswith(".xmp") is False and cancelled():
            stopped = True
            break
        progress()
        src, dst = Path(r["src"]), Path(r["dst"])
        if not dst.is_file() or dst.stat().st_size != r["size"] or (r["sha256"] and tools.sha256(dst) != r["sha256"]):
            out.append((r["src"], "Not restored: the file is no longer where ShotTag put it."))
            continue
        if src.exists():
            out.append((r["src"], "Not restored: another file is now in its old place."))
            continue
        try:
            _move_one(dst, src)
        except Exception as e:
            out.append((r["src"], str(e)))
            continue
        journal.update_move(r["id"], undone=journal_now())
        out.append((r["src"], "Restored."))
        try:
            dst.parent.rmdir()            # an album folder left empty goes too
        except OSError:
            pass
    if not stopped and all(m == "Restored." for _p, m in out):
        journal.mark_batch_undone(batch)
    from . import writer
    writer.keep_copy(journal, batch)
    return out


def journal_now():
    from .journal import now
    return now()


# --- Deleting, into the Recycle Bin only

class _SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]


def has_recycle_bin(path):
    """True when the drive of path has a Windows Recycle Bin (not network shares, often not USB sticks)."""
    if os.name != "nt":
        return False
    root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    if ctypes.windll.kernel32.GetDriveTypeW(root) != 3:          # DRIVE_FIXED
        return False
    info = _SHQUERYRBINFO(ctypes.sizeof(_SHQUERYRBINFO), 0, 0)
    return ctypes.windll.shell32.SHQueryRecycleBinW(root, ctypes.byref(info)) == 0


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def _recycle(paths):
    """Sends files to the Recycle Bin (FOF_ALLOWUNDO), without dialogs."""
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 4, 0x10, 0x40, 0x400
    frm = "\0".join(str(Path(p).resolve()) for p in paths) + "\0\0"
    op = _SHFILEOPSTRUCTW(None, FO_DELETE, frm, None, FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI,
                          False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted


def delete(files, journal, confirm, root="", progress=None, cancelled=lambda: False, sidecars=False, run=None):
    """Sends files to the Recycle Bin after confirm(text) says yes. Returns the batch id, or None
    when you said no. Files on a drive without a Recycle Bin are not deleted.
    With sidecars, the .xmp file beside a deleted photo goes with it."""
    files = [Path(f) for f in files]
    binless = [f for f in files if not has_recycle_bin(f)]
    text = tools_text_delete(len(files) - len(binless), len(binless))
    if not confirm(text):
        return None
    batch = journal.new_batch("delete", root, run)
    for n, f in enumerate(files):
        if progress:
            progress(n, len(files))
        if cancelled():
            break
        if f in binless:
            journal.add_move(batch, src=str(f), dst="", status="no_recycle_bin")
            continue
        size = f.stat().st_size if f.exists() else None
        ok = _recycle([f]) and not f.exists()
        journal.add_move(batch, src=str(f), dst="Recycle Bin", size=size, status="recycled" if ok else "failed")
        side = f.with_name(f.name + ".xmp")
        if sidecars and ok and side.exists():
            journal.add_move(batch, src=str(side), dst="Recycle Bin", status="recycled" if _recycle([side]) else "failed")
    return batch


def tools_text_delete(n_bin, n_binless):
    text = f"{n_bin} file{'s' * (n_bin != 1)} will go to the Recycle Bin. You can put {'it' if n_bin == 1 else 'them'} back from there."
    if n_binless:
        text += "\n" + ("1 file is on a drive with no Recycle Bin: ShotTag leaves it where it is." if n_binless == 1 else
                        f"{n_binless} files are on a drive with no Recycle Bin: ShotTag leaves them where they are.")
    return text
