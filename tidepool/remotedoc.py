"""Copy a document from a remote host so the Mac can open it (D33).

``tidepool open`` runs this for a Cmd-clicked document on a remote host: one
``ssh`` runs a fixed ``/bin/sh`` script on the host (the path is its ``$1``,
never part of the script's text), the file arrives after a strict header
line, and the copy is written read-only under ``$TMPDIR/tidepool-open``.
Edits are never synced back. Standard library only.
"""

from __future__ import annotations

import errno
import hashlib
import os
import posixpath
import re
import select
import shlex
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from typing import List, Mapping, Optional, Sequence

from tidepool.gather import describe_stderr
from tidepool.listing import printable
from tidepool.printstate import escape_head

COPY_DIR = "tidepool-open"
COPY_TIMEOUT = 300.0  # seconds for the whole copy; read at call time
MAX_AGE = 24 * 3600  # seconds; older copies are removed
MB = 1_000_000  # max_document_mb is in decimal megabytes (as Finder shows)
HEADER_MAX = 64  # bytes allowed for the header line, newline included
CHUNK = 64 * 1024
COPY_SSH_OPTIONS = (
    "-n", "-T",
    "-o", "BatchMode=yes",
    "-o", "ConnectTimeout=15",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
    "-o", "ClearAllForwardings=yes",
)
(EXIT_MISSING, EXIT_FOLDER, EXIT_NOT_REGULAR, EXIT_UNREADABLE,
 EXIT_TOO_LARGE, EXIT_NO_SIZE) = 3, 4, 5, 6, 7, 8

REMOTE_SCRIPT = (  # exactly this text (tested under dash and bash)
    'f=$1; '
    'if [ -d "$f" ]; then exit 4; fi; '
    'if [ ! -e "$f" ]; then exit 3; fi; '
    'if [ ! -f "$f" ]; then exit 5; fi; '
    'if [ ! -r "$f" ]; then exit 6; fi; '
    'n=$(wc -c < "$f" | tr -d " \\t") || exit 8; '
    'case $n in ""|*[!0-9]*) exit 8;; esac; '
    'if [ "$n" -gt "$2" ]; then exit 7; fi; '
    'printf "tidepool-copy %s\\n" "$n" && exec cat < "$f"'
)

_HEADER = re.compile(rb"tidepool-copy ([0-9]{1,19})\n")


class CopyError(Exception):
    """A copy that failed; .message is the full line for the user (starts "open: ")."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def copies_root(environ: Mapping[str, str]) -> str:
    tmp = environ.get("TMPDIR") or ""
    if not tmp.startswith("/"):
        tmp = "/tmp"
    return os.path.join(tmp, COPY_DIR)


def copy_destination(root: str, alias: str, path: str) -> str:
    digest = hashlib.sha256(path.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return os.path.join(root, alias, digest, posixpath.basename(path))


def remote_copy_command(path: str, limit_bytes: int) -> str:
    return ("/bin/sh -c " + shlex.quote(REMOTE_SCRIPT) + " tidepool-copy "
            + shlex.quote(path) + " " + str(limit_bytes))


def copy_argv(ssh: str, alias: str, path: str, limit_bytes: int) -> List[str]:
    return [ssh, *COPY_SSH_OPTIONS, alias, remote_copy_command(path, limit_bytes)]


def no_ssh_message(alias: str) -> str:
    return ("open: ssh was not found on PATH; it is needed to copy a document "
            f"from {printable(alias)}")


def _write_error(label: str, where: str, e: OSError) -> CopyError:
    return CopyError(f"open: cannot write the copy of {label} to "
                     f"{printable(where)}: {e.strerror or e}")


def remove_old_copies(root: str, now: float, max_age: float = MAX_AGE) -> int:
    removed = 0
    try:
        hosts = os.listdir(root)
    except OSError:
        return 0
    for h in hosts:
        hp = os.path.join(root, h)
        try:
            if not stat.S_ISDIR(os.lstat(hp).st_mode):
                continue
            entries = os.listdir(hp)
        except OSError:
            continue
        for e in entries:
            ep = os.path.join(hp, e)
            try:
                st = os.lstat(ep)
                if not st.st_mtime < now - max_age:
                    continue
                if stat.S_ISDIR(st.st_mode):
                    shutil.rmtree(ep, ignore_errors=True)
                else:
                    os.unlink(ep)
                removed += 1
            except OSError:
                continue
        try:
            os.rmdir(hp)
        except OSError:
            pass
    return removed


def _make_root(root: str, label: str) -> None:
    try:
        os.mkdir(root, 0o700)
    except FileExistsError:
        pass
    except OSError as e:
        raise _write_error(label, root, e)
    try:
        st = os.lstat(root)
    except OSError as e:
        raise _write_error(label, root, e)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise CopyError(f"open: {printable(root)} is not a folder of yours; "
                        "remove it and try again")


def prepare_folder(root: str, dest: str, label: Optional[str] = None) -> None:
    label = label or dest
    _make_root(root, label)
    hash_dir = os.path.dirname(dest)
    for p in (os.path.dirname(hash_dir), hash_dir):
        try:
            os.mkdir(p, 0o700)
        except FileExistsError:
            if not os.path.isdir(p):
                raise _write_error(label, p, OSError(errno.ENOTDIR,
                                                     os.strerror(errno.ENOTDIR)))
        except OSError as e:
            raise _write_error(label, p, e)


def _kill_group(proc: "subprocess.Popen[bytes]") -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _limit_message(label: str, limit_bytes: int) -> str:
    return (f"open: {label} is larger than {limit_bytes // MB} MB, the limit "
            "([open] max_document_mb in tidepool.conf)")


def fetch(argv: Sequence[str], executable: str, dest: str, limit_bytes: int,
          label: str, alias: str, env: Mapping[str, str],
          timeout: Optional[float] = None) -> None:
    if timeout is None:
        timeout = COPY_TIMEOUT
    label = printable(label)
    alias_p = printable(alias)
    try:
        fd, tmp = tempfile.mkstemp(prefix=".tidepool-copy-", dir=os.path.dirname(dest))
    except OSError as e:
        raise _write_error(label, dest, e)
    proc = None  # type: Optional[subprocess.Popen[bytes]]
    errfile = None
    fd_open = True
    ok = False
    try:
        errfile = tempfile.TemporaryFile()
        try:
            proc = subprocess.Popen(
                list(argv), executable=executable, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=errfile, env=dict(env),
                start_new_session=True)
        except OSError as e:
            raise CopyError(f"open: cannot run SSH: {e.strerror or e}")
        deadline = time.monotonic() + timeout
        out_fd = proc.stdout.fileno()  # type: ignore[union-attr]
        buf = b""
        header_done = False
        announced = 0
        total = 0
        timed_out = too_large = changed = False
        bad_first = None  # type: Optional[bytes]
        saw_any = False
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                _kill_group(proc)
                break
            ready, _, _ = select.select([out_fd], [], [], remaining)
            if not ready:
                continue
            chunk = os.read(out_fd, CHUNK)
            if not chunk:
                break
            saw_any = True
            if not header_done:
                buf += chunk
                nl = buf.find(b"\n")
                if nl < 0:
                    if len(buf) >= HEADER_MAX:
                        bad_first = buf[:HEADER_MAX]
                        _kill_group(proc)
                        break
                    continue
                m = _HEADER.fullmatch(buf[:nl + 1]) if nl + 1 <= HEADER_MAX else None
                if m is None:
                    bad_first = buf[:HEADER_MAX]
                    _kill_group(proc)
                    break
                announced = int(m.group(1))
                if announced > limit_bytes:
                    too_large = True
                    _kill_group(proc)
                    break
                header_done = True
                chunk = buf[nl + 1:]
                buf = b""
            if chunk:
                total += len(chunk)
                if total > limit_bytes:
                    too_large = True
                    _kill_group(proc)
                    break
                if total > announced:
                    changed = True
                    _kill_group(proc)
                    break
                try:
                    view = memoryview(chunk)
                    while view:
                        view = view[os.write(fd, view):]
                except OSError as e:
                    _kill_group(proc)
                    raise _write_error(label, tmp, e)
        status = None  # type: Optional[int]
        if not timed_out:
            try:
                status = proc.wait(timeout=max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_group(proc)
        if status is None:
            status = proc.wait()
        errfile.seek(0)
        stderr = describe_stderr(errfile.read(65536))
        if timed_out:
            raise CopyError(f"open: copying {label} did not finish within "
                            f"{timeout:g} seconds")
        if too_large:
            raise CopyError(_limit_message(label, limit_bytes))
        if bad_first is not None:
            raise CopyError(_bad_header(alias_p, bad_first))
        if changed:
            raise CopyError(_changed(label, total, announced))
        if status < 0:
            raise CopyError(f"open: ssh was killed by signal {-status} while "
                            f"copying {label}")
        if status == 255:
            raise CopyError(f"open: ssh could not reach {alias_p} (exit 255): {stderr}")
        simple = {
            EXIT_MISSING: f"open: {label}: no such file",
            EXIT_FOLDER: f"open: {label} is a folder, not a file",
            EXIT_NOT_REGULAR: f"open: {label} is not a regular file",
            EXIT_UNREADABLE: f"open: {label} cannot be read",
            EXIT_NO_SIZE: f"open: {label}: its size could not be read",
            EXIT_TOO_LARGE: _limit_message(label, limit_bytes),
        }
        if status in simple:
            raise CopyError(simple[status])
        if status != 0:
            raise CopyError(f"open: copying {label} failed (exit {status}): {stderr}")
        if not header_done:
            if not saw_any:
                path = label[len(alias_p) + 1:] if label.startswith(alias_p + ":") else label
                raise CopyError(f"open: {alias_p} sent nothing for {path}")
            raise CopyError(_bad_header(alias_p, buf[:HEADER_MAX]))
        if total != announced:
            raise CopyError(_changed(label, total, announced))
        try:
            os.close(fd)
            fd_open = False
            os.chmod(tmp, 0o444)
            os.replace(tmp, dest)
        except OSError as e:
            raise _write_error(label, dest, e)
        ok = True
    finally:
        if not ok:
            if proc is not None and proc.poll() is None:
                _kill_group(proc)
        if proc is not None:
            if proc.stdout is not None:
                proc.stdout.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if errfile is not None:
            errfile.close()
        if fd_open:
            try:
                os.close(fd)
            except OSError:
                pass
        if not ok:
            for p in (tmp, dest):
                try:
                    os.unlink(p)
                except OSError:
                    pass


def _bad_header(alias: str, first: bytes) -> str:
    return (f"open: {alias} printed something before the file (first bytes: "
            f"{escape_head(first, 64)}); check the shell start-up files on {alias}")


def _changed(label: str, got: int, expected: int) -> str:
    return (f"open: {label} changed while it was copied, or the copy was cut "
            f"short (got {got} bytes, expected {expected})")


def copy_document(alias: str, path: str, max_document_mb: int,
                  environ: Mapping[str, str], now: Optional[float] = None) -> str:
    ssh = shutil.which("ssh", path=environ.get("PATH") or os.defpath)
    if ssh is None:
        raise CopyError(no_ssh_message(alias))
    root = copies_root(environ)
    dest = copy_destination(root, alias, path)
    label = f"{alias}:{path}"
    _make_root(root, printable(label))
    remove_old_copies(root, time.time() if now is None else now)
    prepare_folder(root, dest, printable(label))
    limit = max_document_mb * MB
    fetch(copy_argv(ssh, alias, path, limit), ssh, dest, limit, label, alias,
          dict(environ))
    return dest
