"""Run ``sandy --print-state light`` on every host, in parallel, with a timeout."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence

from tidepool.hosts import (
    GATHER_SSH_OPTIONS,
    PRINT_STATE_ARGS,
    Host,
    sandy_argv,
)
from tidepool.merge import HostError, HostResult

_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


@dataclass(frozen=True)
class Outcome:
    returncode: Optional[int]  # None if timed out or not started
    stdout: bytes
    stderr: bytes
    timed_out: bool = False
    launch_error: Optional[OSError] = None
    executable: Optional[str] = None  # what was (or would be) run, for messages


def describe_stderr(raw: bytes, limit: int = 400) -> str:
    text = raw.decode("utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines()]
    joined = " ".join(ln for ln in lines if ln)
    joined = _CTRL.sub(lambda m: "\\x%02x" % ord(m.group(0)), joined)
    if len(joined) > limit:
        joined = joined[:limit] + "..."
    return joined or "(no error output)"


def _err(host: Host, kind: str, message: str) -> HostResult:
    return HostResult(host.alias, error=HostError(kind, message))


def classify(host: Host, outcome: Outcome, timeout: float) -> HostResult:
    if outcome.timed_out:
        return _err(host, "timeout", f"no answer within {timeout:g} seconds")
    le = outcome.launch_error
    if le is not None:
        if not host.local and isinstance(le, FileNotFoundError) and outcome.executable is None:
            return _err(host, "ssh-not-found", "ssh was not found on PATH")
        if host.local and isinstance(le, FileNotFoundError):
            return _err(
                host,
                "sandy-not-found",
                f"sandy not found at {outcome.executable} on this machine",
            )
        if host.local and isinstance(le, PermissionError):
            return _err(
                host,
                "sandy-not-found",
                f"sandy at {outcome.executable} on this machine is not executable",
            )
        return _err(
            host,
            "launch-failed",
            f"could not run {outcome.executable}: {le.strerror or str(le)}",
        )
    code = outcome.returncode
    if code is None:
        return _err(host, "launch-failed", "the command did not run")
    stderr_text = describe_stderr(outcome.stderr)
    if code < 0:
        who = "sandy" if host.local else "ssh"
        return _err(host, "killed", f"{who} was killed by signal {-code}")
    if code != 0:
        if not host.local and code == 255:
            return _err(
                host,
                "unreachable",
                f"ssh could not reach the host (exit 255): {stderr_text}",
            )
        if not host.local and code == 127:
            return _err(
                host,
                "sandy-not-found",
                f"sandy not found at {host.sandy} (exit 127): {stderr_text}",
            )
        return _err(
            host, "sandy-failed", f"sandy exited with status {code}: {stderr_text}"
        )
    return HostResult.from_output(host.alias, outcome.stdout)


class _Tracker:
    """The process groups currently running, so Ctrl-C can kill them all."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._procs: Dict[int, "subprocess.Popen[bytes]"] = {}
        self._closed = False

    def add(self, proc: "subprocess.Popen[bytes]") -> None:
        with self._lock:
            self._procs[proc.pid] = proc
            closed = self._closed
        if closed:  # started after Ctrl-C: do not leave it running
            _killpg(proc.pid)

    def remove(self, proc: "subprocess.Popen[bytes]") -> None:
        with self._lock:
            self._procs.pop(proc.pid, None)

    def kill_all(self) -> None:
        with self._lock:
            self._closed = True
            pids = list(self._procs)
        for pid in pids:
            _killpg(pid)


def _killpg(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run_host(
    host: Host, timeout: float, env: Mapping[str, str], tracker: "_Tracker"
) -> HostResult:
    argv = sandy_argv(host, PRINT_STATE_ARGS, ssh_options=GATHER_SSH_OPTIONS, env=env)
    if host.local:
        exe: Optional[str] = argv[0]
    else:
        exe = shutil.which("ssh", path=env.get("PATH", os.defpath))
        if exe is None:
            return classify(
                host,
                Outcome(None, b"", b"", launch_error=FileNotFoundError("ssh")),
                timeout,
            )
    try:
        proc = subprocess.Popen(
            argv,
            executable=exe,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=dict(env),
            start_new_session=True,
        )
    except OSError as e:
        return classify(
            host, Outcome(None, b"", b"", launch_error=e, executable=exe), timeout
        )
    tracker.add(proc)
    try:
        timed_out = False
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _killpg(proc.pid)
            out, err = proc.communicate()
            timed_out = True
    finally:
        tracker.remove(proc)
    return classify(
        host,
        Outcome(
            None if timed_out else proc.returncode,
            out,
            err,
            timed_out=timed_out,
            executable=exe,
        ),
        timeout,
    )


def gather(
    hosts: Sequence[Host], timeout: float, env: Optional[Mapping[str, str]] = None
) -> List[HostResult]:
    if not hosts:
        return []
    run_env: Mapping[str, str] = dict(os.environ) if env is None else env
    tracker = _Tracker()

    def one(host: Host) -> HostResult:
        try:
            return run_host(host, timeout, run_env, tracker)
        except Exception as e:  # one host's bug must not hide the others
            return _err(host, "launch-failed", str(e) or type(e).__name__)

    executor = ThreadPoolExecutor(max_workers=len(hosts))
    try:
        futures = [executor.submit(one, h) for h in hosts]
        return [f.result() for f in futures]
    except KeyboardInterrupt:
        tracker.kill_all()
        executor.shutdown(wait=True)
        raise
    finally:
        executor.shutdown(wait=True)
