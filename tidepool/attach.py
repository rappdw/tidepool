"""The attach wrapper: run ``sandy --attach`` on a host and reattach as needed.

The decision per exit status is the contract in ``docs/SANDY-CONTRACTS.md``
section 2; the layout of the command is ``docs/DESIGN.md`` 3.3.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import tzinfo
from typing import Callable, Mapping, Optional, Sequence, TextIO, Tuple

from tidepool.hosts import ATTACH_SSH_OPTIONS, Host, attach_args, sandy_argv
from tidepool.listing import LEGEND, format_clients, format_started, printable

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
) -> int:
    streak = 0
    while True:
        began = clock()
        try:
            rc = attempt()
        except OSError as e:
            err.write(launch_failure_message(host, str(e.filename or _tool(host)), e) + "\n")
            err.flush()
            return LAUNCH_FAILED
        elapsed = clock() - began
        d = decide(rc)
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
) -> str:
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
    out += "Press Enter to attach, or Ctrl-D to leave.\n"
    return out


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


def run_attach(
    host: Host,
    workspace: str,
    *,
    placeholder: bool = False,
    started_at: Optional[str] = None,
    attached_clients: Optional[int] = None,
    name: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
    out: TextIO = sys.stdout,
    err: TextIO = sys.stderr,
    stdin_fd: int = 0,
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
    if placeholder:
        out.write(
            render_placeholder(
                host.alias, workspace, started_at, attached_clients, name=name
            )
        )
        out.flush()
        if not wait_for_enter(stdin_fd):
            return 0
    return attach_loop(
        host, workspace, lambda: run_attempt(argv, exe, environ), err=err
    )
