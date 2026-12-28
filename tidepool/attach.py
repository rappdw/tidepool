"""The attach wrapper: run ``sandy --attach`` on a host and reattach as needed.

The decision per exit status is the contract in ``docs/SANDY-CONTRACTS.md``
section 2; the layout of the command is ``docs/DESIGN.md`` 3.3.
"""

from __future__ import annotations

import os
import select
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from typing import Callable, Mapping, Optional, Sequence, TextIO, Tuple

from tidepool.hosts import ATTACH_SSH_OPTIONS, Host, attach_args, sandy_argv
from tidepool.listing import LEGEND, format_clients, format_started, printable
from tidepool.restartmark import consume_marker

try:  # POSIX only; the attach wrapper is not used elsewhere
    import termios
except ImportError:  # pragma: no cover
    termios = None  # type: ignore

STOP = "stop"
GONE = "gone"
RETRY = "retry"
FIRST_DELAY = 1.0
MAX_DELAY = 15.0
RESET_AFTER = 60.0
LAUNCH_FAILED = 127
RESTART_WAIT = 180.0  # seconds a tab waits for a restarted session
RESTART_POLL = 2.0  # seconds between attaches that found no session, while waiting

FOCUS_ON = "\x1b[?1004h"
FOCUS_OFF = "\x1b[?1004l"
DA_QUERY = "\x1b[c"  # primary device attributes: the fence
SYNC_TIMEOUT = 1.0  # seconds to wait for the DA reply
SEQ_MAX = 32  # longest escape sequence kept before it is dropped

ENTER_PROMPT = "Press Enter to attach, or Ctrl-D to leave.\n"
SELECT_PROMPT = (
    "Attaches when you switch to this tab; press Enter to attach now, "
    "or Ctrl-D to leave.\n"
)
ENDED_PROMPT = "Session ended. Press Enter to reattach, or Ctrl-D to close.\n"
ENDED_SELECT_PROMPT = (
    "Session ended. Reattaches when you switch to this tab; press Enter to "
    "reattach now, or Ctrl-D to close.\n"
)
NO_SESSION_PROMPT = (
    "No session yet. Start it again, then press Enter to reattach, "
    "or Ctrl-D to close.\n"
)
NO_SESSION_SELECT_PROMPT = (
    "No session yet. Start it again; it reattaches when you switch to this tab, "
    "or press Enter to try now, or Ctrl-D to close.\n"
)

# Events of the input parser
ENTER, FOCUS_IN, LEAVE, DA_REPLY = "enter", "focus-in", "leave", "da-reply"


@dataclass(frozen=True)
class Decision:
    action: str
    exit_status: Optional[int]


def decide(returncode: int) -> Decision:
    if returncode == 0:
        return Decision(STOP, 0)
    if returncode == 3:
        return Decision(STOP, 3)
    if returncode == 4:
        return Decision(GONE, 4)
    return Decision(RETRY, None)


def retry_delay(streak: int) -> float:
    if streak < 1:
        raise ValueError("streak must be at least 1")
    return min(MAX_DELAY, FIRST_DELAY * 2 ** (streak - 1))


def next_streak(streak: int, attempt_seconds: float) -> int:
    return 1 if attempt_seconds >= RESET_AFTER else streak + 1


def _tool(host: Host) -> str:
    return "sandy" if host.local else "ssh"


def describe_failure(host: Host, returncode: int) -> str:
    tool = _tool(host)
    if returncode < 0:
        return f"{tool} was killed by signal {-returncode}"
    if not host.local and returncode == 127:
        return (
            f"ssh exited with status 127 (is sandy at {host.sandy} "
            f"on {printable(host.alias)}?)"
        )
    return f"{tool} exited with status {returncode}"


def stop_message(host: Host, workspace: str, decision: Decision) -> str:
    a = printable(host.alias)
    if decision.action == GONE:
        return (
            f"tidepool: {a}: no session for {printable(workspace)}: "
            "it has ended or was never started"
        )
    if decision.exit_status == 3:
        return f"tidepool: {a}: detached; the session is still running"
    return f"tidepool: {a}: the session has ended"


def retry_message(host: Host, returncode: int, delay: float) -> str:
    return (
        f"tidepool: {printable(host.alias)}: {describe_failure(host, returncode)}; "
        f"reconnecting in {delay:g} s (Ctrl-C to stop)"
    )


def wait_text(seconds: float) -> str:
    if seconds >= 60 and seconds % 60 == 0:
        minutes = int(seconds // 60)
        return f"{minutes} minute{'' if minutes == 1 else 's'}"
    return f"{seconds:g} s"


def restart_wait_message(host: Host, seconds: float) -> str:
    return (
        f"tidepool: {printable(host.alias)}: tidepool restart is restarting this "
        f"session; waiting up to {wait_text(seconds)} for it to come back "
        "(Ctrl-C to stop)"
    )


def restart_timeout_message(host: Host, seconds: float) -> str:
    return (
        f"tidepool: {printable(host.alias)}: the session did not come back within "
        f"{wait_text(seconds)}"
    )


def launch_failure_message(host: Host, executable: str, error: OSError) -> str:
    a = printable(host.alias)
    if isinstance(error, FileNotFoundError):
        if host.local:
            return f"tidepool: {a}: sandy not found at {executable} on this machine"
        return f"tidepool: {a}: ssh was not found on PATH"
    if isinstance(error, PermissionError) and host.local:
        return f"tidepool: {a}: sandy at {executable} on this machine is not executable"
    why = error.strerror or str(error)
    return f"tidepool: {a}: could not run {executable}: {why}"


def _save_terminal(fd: Optional[int]):
    if fd is None or termios is None:
        return None
    try:
        if not os.isatty(fd):
            return None
        return termios.tcgetattr(fd)
    except (OSError, termios.error):
        return None


def _restore_terminal(fd: Optional[int], saved) -> None:
    if saved is None or fd is None:
        return
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    except (OSError, termios.error):
        pass


def run_attempt(
    argv: Sequence[str],
    executable: str,
    env: Mapping[str, str],
    terminal_fd: Optional[int] = 0,
) -> int:
    saved = _save_terminal(terminal_fd)
    try:
        proc = subprocess.Popen(list(argv), executable=executable, env=dict(env))
        while True:
            try:
                return proc.wait()
            except KeyboardInterrupt:
                # The child shares the foreground group and got the same SIGINT;
                # it decides for itself. Keep waiting for its real status.
                continue
    finally:
        _restore_terminal(terminal_fd, saved)


def attach_loop(
    host: Host,
    workspace: str,
    attempt: Callable[[], int],
    *,
    err: TextIO,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    wait_for_session: float = 0.0,
    poll: Optional[float] = None,
    before_attempt: Optional[Callable[[], None]] = None,
) -> int:
    """Attach until sandy says to stop, retrying other failures. With
    ``wait_for_session`` above 0, "no session" (exit 4) is retried silently every
    ``poll`` seconds (None: ``RESTART_POLL``) for that long."""
    streak = 0
    deadline = clock() + wait_for_session if wait_for_session > 0 else None
    while True:
        if before_attempt is not None:
            before_attempt()
        began = clock()
        try:
            rc = attempt()
        except OSError as e:
            err.write(launch_failure_message(host, str(e.filename or _tool(host)), e) + "\n")
            err.flush()
            return LAUNCH_FAILED
        elapsed = clock() - began
        d = decide(rc)
        if d.action == GONE and deadline is not None:
            if clock() < deadline:
                streak = 0
                sleep(RESTART_POLL if poll is None else poll)
                continue
            err.write(restart_timeout_message(host, wait_for_session) + "\n")
            err.flush()
            return d.exit_status  # type: ignore[return-value]
        if d.action != RETRY:
            err.write(stop_message(host, workspace, d) + "\n")
            err.flush()
            return d.exit_status  # type: ignore[return-value]
        streak = next_streak(streak, elapsed)
        delay = retry_delay(streak)
        err.write(retry_message(host, rc, delay) + "\n")
        err.flush()
        sleep(delay)


def render_placeholder(
    alias: str,
    workspace: str,
    started_at: Optional[str],
    attached_clients: Optional[int],
    tz: Optional[tzinfo] = None,
    name: Optional[str] = None,
    on_select: bool = False,
    returned: Optional[int] = None,
) -> str:
    if returned not in (None, 0, 4):
        raise ValueError(f"returned must be None, 0 or 4, not {returned!r}")
    rows = [] if name is None else [("session", printable(name))]
    rows += [
        ("host", printable(alias)),
        ("workspace", printable(workspace)),
        ("started", format_started(started_at, tz)),
        ("clients", format_clients(attached_clients)),
    ]
    out = "".join(f"{k.ljust(11)}{v}\n" for k, v in rows)
    out += "\n"
    if attached_clients is not None and attached_clients > 0:
        out += LEGEND + "\n\n"
    if returned is None:
        out += SELECT_PROMPT if on_select else ENTER_PROMPT
    elif returned == 0:
        out += ENDED_SELECT_PROMPT if on_select else ENDED_PROMPT
    else:
        out += NO_SESSION_SELECT_PROMPT if on_select else NO_SESSION_PROMPT
    return out


def discard_input(fd: int) -> None:
    """Throw away input queued on the terminal fd. Never raises."""
    if termios is None:
        return
    try:
        if os.isatty(fd):
            termios.tcflush(fd, termios.TCIFLUSH)
    except (OSError, ValueError, termios.error):
        pass


def wait_for_enter(fd: int = 0) -> bool:
    while True:
        try:
            b = os.read(fd, 1)
        except OSError:
            return False
        if b == b"":
            return False
        if b == b"\n":
            return True


class InputParser:
    """Turns the bytes typed at (or reported to) the placeholder into events.

    Pure: no I/O. ``feed`` takes one byte and returns an event or None.
    """

    def __init__(self) -> None:
        self._seq: Optional[bytearray] = None

    def feed(self, byte: int) -> Optional[str]:
        seq = self._seq
        if seq is None:
            if byte in (0x0A, 0x0D):
                return ENTER
            if byte == 0x04:
                return LEAVE
            if byte == 0x1B:
                self._seq = bytearray([byte])
            return None
        if byte < 0x20 or byte == 0x7F:
            # A control byte ends the sequence unfinished and counts afresh.
            self._seq = None
            return self.feed(byte)
        if byte >= 0x80:
            self._seq = None
            return None
        seq.append(byte)
        if len(seq) == 2:
            if byte not in (0x5B, 0x4F):  # not "[" or "O": a two-byte sequence
                self._seq = None
            return None
        if seq[1] == 0x4F:  # SS3: one more byte ends it
            self._seq = None
            return None
        if 0x40 <= byte <= 0x7E:  # CSI final byte
            self._seq = None
            if bytes(seq) == b"\x1b[I":
                return FOCUS_IN
            if byte == 0x63 and seq[2] == 0x3F:  # "?" ... "c"
                return DA_REPLY
            return None
        if len(seq) >= SEQ_MAX:
            self._seq = None
        return None


def _write_quietly(out: TextIO, text: str) -> None:
    try:
        out.write(text)
        out.flush()
    except Exception:
        pass


def _fence(fd: int, timeout: float) -> bool:
    """Read and discard until the terminal's DA reply. False if it did not come."""
    parser = InputParser()
    end = time.monotonic() + timeout
    while True:
        left = end - time.monotonic()
        if left <= 0:
            return False
        try:
            ready, _, _ = select.select([fd], [], [], left)
            if not ready:
                return False
            b = os.read(fd, 1)
        except (OSError, ValueError):
            return True  # nothing more can come; nothing to flush either
        if b == b"":
            return True
        if parser.feed(b[0]) == DA_REPLY:
            return True


def wait_for_select(
    fd: int = 0, out: TextIO = sys.stdout, sync_timeout: float = SYNC_TIMEOUT
) -> bool:
    """True to connect (focus-in or Enter), False to leave (Ctrl-D, end of input,
    a read error). Restores the terminal before returning or raising."""
    saved = _save_terminal(fd)
    off_written = False
    clean = False
    try:
        if saved is not None:
            raw = list(saved)
            raw[3] = raw[3] & ~(termios.ECHO | termios.ICANON)
            raw[6] = list(saved[6])
            raw[6][termios.VMIN] = 1
            raw[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, raw)
            out.write(FOCUS_ON)
            out.flush()
        parser = InputParser()
        connect: Optional[bool] = None
        while connect is None:
            try:
                b = os.read(fd, 1)
            except OSError:
                connect = False
                break
            if b == b"":
                connect = False
                break
            event = parser.feed(b[0])
            if event in (ENTER, FOCUS_IN):
                connect = True
            elif event == LEAVE:
                connect = False
        if saved is not None:
            off_written = True
            out.write(FOCUS_OFF + DA_QUERY)
            out.flush()
            if not _fence(fd, sync_timeout):
                try:
                    termios.tcflush(fd, termios.TCIFLUSH)
                except (OSError, termios.error):
                    pass
        clean = True
        return connect
    finally:
        if saved is not None:
            if not off_written:
                _write_quietly(out, FOCUS_OFF)
            if not clean:
                try:
                    termios.tcflush(fd, termios.TCIFLUSH)
                except (OSError, termios.error):
                    pass
            _restore_terminal(fd, saved)


class _Hangup(BaseException):
    pass


def _raise_hangup(signum, frame):
    raise _Hangup()


def resolve_executable(
    host: Host, argv: Sequence[str], env: Mapping[str, str]
) -> Tuple[Optional[str], Optional[str]]:
    a = printable(host.alias)
    if not host.local:
        exe = shutil.which("ssh", path=env.get("PATH", os.defpath))
        if exe is None:
            return None, f"tidepool: {a}: ssh was not found on PATH"
        return exe, None
    path = argv[0]
    if not os.path.isfile(path):
        return None, f"tidepool: {a}: sandy not found at {path} on this machine"
    if not os.access(path, os.X_OK):
        return None, f"tidepool: {a}: sandy at {path} on this machine is not executable"
    return path, None


def _wait_at_placeholder(on_select: bool, stdin_fd: int, out: TextIO) -> Optional[bool]:
    """True to connect, False to leave, None if hung up (the hang-up is not
    re-raised here; the terminal is restored)."""
    if not on_select:
        return wait_for_enter(stdin_fd)
    previous = signal.signal(signal.SIGHUP, _raise_hangup)
    try:
        return wait_for_select(stdin_fd, out)
    except _Hangup:
        return None
    finally:
        signal.signal(
            signal.SIGHUP, previous if previous is not None else signal.SIG_DFL
        )


def run_attach(
    host: Host,
    workspace: str,
    *,
    placeholder: bool = False,
    on_select: bool = False,
    started_at: Optional[str] = None,
    attached_clients: Optional[int] = None,
    name: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
    out: TextIO = sys.stdout,
    err: TextIO = sys.stderr,
    stdin_fd: int = 0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    now: Optional[Callable[[], datetime]] = None,
) -> int:
    environ = os.environ if env is None else env
    argv = sandy_argv(
        host, attach_args(workspace), ssh_options=ATTACH_SSH_OPTIONS, env=environ
    )
    exe, problem = resolve_executable(host, argv, environ)
    if exe is None:
        err.write(str(problem) + "\n")
        err.flush()
        return LAUNCH_FAILED
    if not placeholder:
        return attach_loop(
            host,
            workspace,
            lambda: run_attempt(argv, exe, environ),
            err=err,
            sleep=sleep,
            clock=clock,
        )
    wall = now if now is not None else lambda: datetime.now(timezone.utc)
    last_start = [wall()]  # when the latest attempt began

    def attempt() -> int:
        last_start[0] = wall()
        return run_attempt(argv, exe, environ)

    returned: Optional[int] = None  # None, or the status (0 or 4) that brought us back
    ended_once = False  # an attach in this command has ended with exit 0
    while True:
        if returned is not None:
            discard_input(stdin_fd)
        out.write(
            ("\n" if returned is not None else "")
            + render_placeholder(
                host.alias,
                workspace,
                started_at,
                attached_clients,
                name=name,
                on_select=on_select,
                returned=returned,
            )
        )
        out.flush()
        go = _wait_at_placeholder(on_select, stdin_fd, out)
        if go is None:
            # The terminal is already restored; die of SIGHUP as enter mode does.
            signal.signal(signal.SIGHUP, signal.SIG_DFL)
            os.kill(os.getpid(), signal.SIGHUP)
            return 129
        if not go:
            return 0
        rc = attach_loop(host, workspace, attempt, err=err, sleep=sleep, clock=clock)
        while rc == 0:
            ended_once = True
            # A marker written while this attach ran: tidepool restart ended it.
            if not consume_marker(
                environ, host.alias, workspace, wall(), since=last_start[0]
            ):
                break
            discard_input(stdin_fd)
            err.write(restart_wait_message(host, RESTART_WAIT) + "\n")
            err.flush()
            rc = attach_loop(
                host,
                workspace,
                attempt,
                err=err,
                sleep=sleep,
                clock=clock,
                wait_for_session=RESTART_WAIT,
                before_attempt=lambda: discard_input(stdin_fd),
            )
        if not (rc == 0 or (rc == 4 and ended_once)):
            return rc
        returned = rc
