"""Files for the iTerm2 front end: paths, atomic writes, the earlier document.

See ``docs/DESIGN.md`` 3.5.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shlex
import shutil
import sys
import tempfile
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Tuple

from tidepool.carry import check_previous

PROFILES_FILE = "tidepool.json"
LAYOUT_FILE = "iterm-layout.json"
DOCUMENT_FILE = "iterm-document.json"
LOCK_SUFFIX = ".lock"


def _home(environ: Mapping[str, str]) -> str:
    return environ.get("HOME") or os.path.expanduser("~")


def default_profiles_dir(environ: Mapping[str, str]) -> str:
    return os.path.join(
        _home(environ), "Library", "Application Support", "iTerm2", "DynamicProfiles"
    )


def default_state_dir(environ: Mapping[str, str]) -> str:
    return os.path.join(_home(environ), "Library", "Application Support", "tidepool")


def default_tidepool_command(
    which: Callable[[str], Optional[str]] = shutil.which,
    executable: str = sys.executable,
    checkout: Optional[str] = None,
) -> List[str]:
    found = which("tidepool")
    if found:
        return [os.path.abspath(found)]
    if checkout is None:
        checkout = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return ["/usr/bin/env", "PYTHONPATH=" + checkout, executable, "-m", "tidepool"]


def parse_tidepool_command(text: str) -> List[str]:
    try:
        words = shlex.split(text)
    except ValueError as e:
        raise ValueError(f"unbalanced quotes ({e})")
    if not words:
        raise ValueError("it is empty")
    return words


def write_atomic(path: str, text: str, temp_dir: Optional[str] = None) -> None:
    folder = os.path.dirname(path)
    if temp_dir is None:
        temp_dir = folder
    os.makedirs(folder, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        dir=temp_dir, prefix="." + os.path.basename(path) + ".", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_profiles(profiles_dir: str, text: str) -> str:
    path = os.path.join(profiles_dir, PROFILES_FILE)
    write_atomic(path, text, temp_dir=os.path.dirname(os.path.abspath(profiles_dir)))
    return path


def read_previous(path: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return None, None
    except OSError as e:
        return None, _ignored(path, e.strerror or str(e))
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None, _ignored(path, "not UTF-8 JSON")
    reason = check_previous(obj)
    if reason is not None:
        return None, _ignored(path, reason)
    return obj, None


def _ignored(path: str, reason: str) -> str:
    return f"{path}: ignored ({reason}); nothing carried forward"


def lock_path(state_dir: str) -> str:
    return os.path.abspath(state_dir) + LOCK_SUFFIX


@contextlib.contextmanager
def refresh_lock(path: str, on_wait: Callable[[], None]) -> Iterator[None]:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            on_wait()
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)
