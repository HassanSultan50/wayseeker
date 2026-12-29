"""Safe JSON state files (Rule 133), on Windows, macOS and Linux.

A crash, a stopped run or a full disk never leaves a half-written state file: atomic_save writes a
new file beside the old one, flushes it to disk and swaps it in with one step. load never hides a
broken file behind an empty one: it stops, and nothing is overwritten. locked() lets one writer at
a time through a read-change-write, so two agents that write in the same second lose nothing. The
lock is a small file made with O_CREAT|O_EXCL, which works the same on every system; a lock left
behind by a stopped program is noticed and taken over.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PipelineError, decode  # noqa: E402

_MISSING = object()
WAIT_SECONDS = 30.0     # how long a writer waits for its turn
STALE_SECONDS = 120.0   # a lock this old belongs to nobody: a write takes far less than a second
_held = threading.local()


class StateFileError(PipelineError):
    """A state file is missing (and no default was given), or it is not valid JSON."""


class LockTimeout(StateFileError):
    """Another program kept the file for too long; nothing was written."""


def _patient(action, tries: int = 40):
    """Windows refuses to read, replace or delete a file while another program has it open: try again for a moment."""
    for n in range(tries):
        try:
            return action()
        except PermissionError:
            if n + 1 == tries:
                raise
            time.sleep(0.05)


def load(path, default=_MISSING):
    """The parsed file; a copy of `default` when the file does not exist."""
    p = Path(path)
    if not p.exists():
        if default is _MISSING:
            raise StateFileError(f"{p} does not exist")
        return copy.deepcopy(default)
    text = decode(_patient(p.read_bytes))
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        copy_hint = f"The version before the last change is {p.name}.bak in the same folder" if p.with_name(p.name + ".bak").exists() else "Ask Claude to repair it"
        raise StateFileError(f"{p} is not valid JSON ({e}). Nothing was overwritten. {copy_hint}") from e


def load_or_raise(path):
    return load(path)


def load_or_default(path, default):
    """`default` only when the file does not exist yet; a broken file still stops the script."""
    return load(path, default)


def atomic_write_text(path, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".part", dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        try:
            _patient(lambda: os.replace(tmp, p))
        except PermissionError as e:
            raise StateFileError(f"{p} is open in another program; close it there, then run the command again. "
                                 "Nothing was written") from e
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    _fsync_dir(p.parent)


def atomic_save(path, data, backup: bool = False) -> None:
    """Write the data as JSON; with backup=True the version before this one stays beside it as <name>.bak."""
    p = Path(path)
    if backup and p.exists():
        atomic_write_text(p.with_name(p.name + ".bak"), decode(_patient(p.read_bytes)))
    atomic_write_text(p, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _fsync_dir(folder: Path) -> None:
    """Make the swap itself durable where the system allows it (not on Windows)."""
    try:
        fd = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _alive(pid: int):
    """True or False when the system can tell whether that program still runs, None when it cannot."""
    if pid <= 0:
        return None
    if os.name == "nt":  # os.kill would end the program on Windows, so ask the system for its state instead
        try:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.restype = ctypes.c_void_p
            handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
            if not handle:
                return False if ctypes.get_last_error() == 87 else None  # 87: no such program
            try:
                return kernel32.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0x102  # still running
            finally:
                kernel32.CloseHandle(ctypes.c_void_p(handle))
        except (OSError, AttributeError, ValueError):
            return None
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return None


def _owner(lock: Path):
    """(content, age in seconds) of a lock file; (None, 0) when it is gone or cannot be read now."""
    try:
        return lock.read_text(encoding="utf-8", errors="replace"), max(0.0, time.time() - lock.stat().st_mtime)
    except OSError:
        return None, 0.0


def _is_stale(content, age: float) -> bool:
    if content is None:
        return False
    if age > STALE_SECONDS:
        return True
    pid = content.split(" ", 1)[0]
    if not pid.isdigit():
        return age > 10  # the owner stopped between making the file and writing its number
    return _alive(int(pid)) is False


def _remove_stale(lock: Path) -> None:
    """Delete a lock nobody owns any more. One helper at a time, and it looks again first, so a fresh lock is never taken."""
    helper = lock.with_name(lock.name + ".break")
    try:
        os.close(os.open(helper, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except OSError:
        _, age = _owner(helper)
        if age > 10:
            _quiet_unlink(helper)
        return
    try:
        if _is_stale(*_owner(lock)):
            _quiet_unlink(lock)
    finally:
        _quiet_unlink(helper)


def _quiet_unlink(path: Path) -> None:
    try:
        _patient(lambda: os.unlink(path))
    except OSError:
        pass


@contextmanager
def locked(path, timeout: float | None = None):
    """Hold the only right to write `path` during a read-change-write; a second call inside the first is free."""
    p = Path(path)
    lock = p.with_name(f".{p.name}.lock")
    mine = _held.__dict__.setdefault("locks", {})
    if mine.get(str(lock)):
        yield
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    limit = WAIT_SECONDS if timeout is None else timeout
    token = f"{os.getpid()} {uuid.uuid4().hex}"
    start = time.monotonic()
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileExistsError, PermissionError) as e:  # PermissionError: Windows is just deleting the old lock
            waited = time.monotonic() - start
            if isinstance(e, PermissionError) and waited > 2 and not lock.exists():
                raise StateFileError(f"the system does not let Python write in {p.parent}. Check that the folder is not "
                                     "read-only and not protected by the virus scanner (on Windows: 'Controlled folder "
                                     "access'). Nothing was written") from e
            if _is_stale(*_owner(lock)):
                _remove_stale(lock)
                continue
            if waited > limit:
                raise LockTimeout(f"another program has been writing {p.name} for {limit:g} seconds; nothing was "
                                  f"written. Run the command again; when it keeps happening, delete {lock}") from None
            time.sleep(0.02)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(token)
        break
    mine[str(lock)] = True
    try:
        yield
    finally:
        mine.pop(str(lock), None)
        try:
            still_mine = _patient(lambda: lock.read_text(encoding="utf-8")) == token
        except OSError:
            still_mine = False
        if still_mine:
            _quiet_unlink(lock)


def exclusive(path_of):
    """Decorator: the whole function is one read-change-write of the file that path_of() names."""
    def wrap(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            with locked(path_of()):
                return fn(*args, **kwargs)
        return run
    return wrap


def append_jsonl(path, row: dict) -> None:
    """Add one JSON object as one line, one writer at a time."""
    p = Path(path)
    with locked(p):
        with open(p, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())


def read_jsonl(path) -> list:
    p = Path(path)
    if not p.exists():
        return []
    rows = []
    for n, line in enumerate(decode(_patient(p.read_bytes)).split("\n"), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise StateFileError(f"{p}, line {n}, is not valid JSON ({e})") from e
    return rows
