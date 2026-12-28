"""What the commands that change sessions on a host share (docs/DESIGN.md 3.10).

Selectors, running a sandy command on a host, reading its ``--json`` envelope,
the support check, the question and the per-host parallel runs. ``restart`` and
``restore`` use it.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import (
    Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Sequence, TextIO,
    Tuple, TypeVar,
)

from tidepool import gather
from tidepool.config import Config
from tidepool.hosts import Host, sandy_argv
from tidepool.listing import printable
from tidepool.printstate import NotJSONError, _load

SUPPORTED_SCHEMA_VERSION = 4
TAIL_LINES = 3
T = TypeVar("T")

# The messages of a command that works on whole hosts only (no HOST:NAME).
_HOSTS_ONLY = {
    "restore": (
        "restore: say which hosts to restore: --all (every configured host) or "
        "--host H (it may repeat); nothing was restored",
        "restore: {name}: restore works on whole hosts, not single sessions; "
        "use --host {alias} (or --all); nothing was restored",
    ),
}


@dataclass(frozen=True)
class Selection:
    hosts: Tuple[Host, ...]  # hosts to contact, in config order, each once
    whole: FrozenSet[str]  # aliases all of whose sessions are named
    names: Tuple[Tuple[str, str], ...]  # (alias, NAME), argument order, deduped


class SelectionError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message  # the stderr line, without "tidepool: "


def parse_selection(
    config: Config,
    all_hosts: bool,
    host_opts: Sequence[str],
    names: Sequence[str],
    *,
    command: str,
    allow_names: bool = True,
) -> Selection:
    """``allow_names`` False: the command takes hosts only, and any HOST:NAME
    is refused before anything else is checked."""
    if not allow_names:
        if command not in _HOSTS_ONLY:
            raise ValueError(f"no hosts-only messages for {command!r}")
        no_selector, named = _HOSTS_ONLY[command]
        if names:
            alias = names[0].partition(":")[0]
            raise SelectionError(
                named.format(name=printable(names[0]), alias=printable(alias))
            )
        if not all_hosts and not host_opts:
            raise SelectionError(no_selector)
    if not all_hosts and not host_opts and not names:
        raise SelectionError(
            f"{command}: say which sessions to {command}: --all (every session "
            "on every host), --host H (every session on H; it may repeat) or "
            f"HOST:NAME (one session; it may repeat); nothing was {command}ed"
        )
    if all_hosts and (host_opts or names):
        raise SelectionError(
            f"{command}: --all cannot be combined with --host or HOST:NAME"
        )
    pairs: List[Tuple[str, str]] = []
    for text in names:
        alias, colon, name = text.partition(":")
        if not (colon and alias and name):
            raise SelectionError(
                f"{command}: {printable(repr(text))} is not HOST:NAME"
            )
        pairs.append((alias, name))
    for alias in list(host_opts) + [a for a, _ in pairs]:
        if config.host(alias) is None:
            known = ", ".join(printable(h.alias) for h in config.hosts) or "none"
            raise SelectionError(
                f"{printable(config.path)}: no host {printable(alias)}; "
                f"configured hosts: {known}"
            )
    whole = frozenset(h.alias for h in config.hosts) if all_hosts else frozenset(host_opts)
    wanted = whole | {a for a, _ in pairs}
    return Selection(
        hosts=tuple(h for h in config.hosts if h.alias in wanted),
        whole=whole,
        names=tuple(dict.fromkeys(pairs)),
    )


def run_sandy(
    host: Host,
    args: Sequence[str],
    ssh_options: Sequence[str],
    env: Mapping[str, str],
    tracker: "gather._Tracker",
    timeout: Optional[float] = None,
) -> gather.Outcome:
    """Run one sandy command on ``host`` and keep what it wrote. The child has
    its own session, so a terminal's Ctrl-C does not reach it; ``tracker`` can
    kill it. ``timeout`` None waits."""
    argv = sandy_argv(host, args, ssh_options=ssh_options, env=env)
    if host.local:
        exe: Optional[str] = argv[0]
    else:
        exe = shutil.which("ssh", path=env.get("PATH", os.defpath))
        if exe is None:
            return gather.Outcome(None, b"", b"", launch_error=FileNotFoundError("ssh"))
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
        return gather.Outcome(None, b"", b"", launch_error=e, executable=exe)
    tracker.add(proc)
    timed_out = False
    try:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            gather._killpg(proc.pid)
            out, err = proc.communicate()
            timed_out = True
    finally:
        tracker.remove(proc)
    return gather.Outcome(
        None if timed_out else proc.returncode,
        out,
        err,
        timed_out=timed_out,
        executable=exe,
    )


def transport_problem(host: Host, outcome: gather.Outcome) -> Optional[str]:
    """Why the command did not get as far as sandy's own exit, or None."""
    code = outcome.returncode
    if not (
        outcome.launch_error is not None
        or outcome.timed_out
        or (code is not None and code < 0)
        or (not host.local and code in (255, 127))
    ):
        return None
    error = gather.classify(host, outcome, 0).error
    assert error is not None
    return error.message


def stderr_tail(raw: bytes, limit: int = 300) -> str:
    text = raw.decode("utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines()]
    joined = printable(" / ".join([ln for ln in lines if ln][-TAIL_LINES:]))
    if len(joined) > limit:
        joined = "..." + joined[-limit:]
    return joined or "(no error output)"


class EnvelopeError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _is_supported(version: object) -> bool:
    return (
        isinstance(version, int)
        and not isinstance(version, bool)
        and version == SUPPORTED_SCHEMA_VERSION
    )


def _schema_problem(doc: Mapping[str, Any], what: str) -> Optional[str]:
    if "schema_version" not in doc:
        got = "no schema_version"
    elif _is_supported(doc["schema_version"]):
        return None
    else:
        got = "schema_version " + printable(repr(doc["schema_version"]))[:40]
    return (
        f"sandy {what} reported {got}; "
        f"tidepool supports schema_version {SUPPORTED_SCHEMA_VERSION}"
    )


def read_envelope(raw: bytes, what: str) -> Optional[List[Any]]:
    """The ``results`` of sandy's ``--json`` document, read strictly. None when
    stdout is empty: sandy printed no document (it refused)."""
    if not raw.strip():
        return None
    try:
        doc = _load(raw)
    except NotJSONError as e:
        raise EnvelopeError(e.message) from None
    if not isinstance(doc, dict):
        raise EnvelopeError(f"sandy {what}'s output is not a JSON object")
    problem = _schema_problem(doc, what)
    if problem is not None:
        raise EnvelopeError(problem)
    results = doc.get("results")
    if not isinstance(results, list):
        raise EnvelopeError(f"sandy {what}'s results is not a list")
    return results


def support_problem(
    schema_raw: bytes, required: Mapping[str, Sequence[str]], command: str
) -> Optional[str]:
    """None when ``sandy --print-schema`` lists every required command with
    every required option. Membership only: sandy's version is never read."""
    unreadable = "sandy's --print-schema could not be read: "
    try:
        doc = _load(schema_raw)
    except NotJSONError as e:
        return unreadable + e.message
    if not isinstance(doc, dict):
        return unreadable + "not a JSON object"
    problem = _schema_problem(doc, "--print-schema")
    if problem is not None:
        return problem
    flags = doc.get("cli_flags")
    if not isinstance(flags, list):
        return unreadable + "cli_flags is not a list"
    for flag, options in required.items():
        entry = next(
            (f for f in flags if isinstance(f, dict) and f.get("name") == flag), None
        )
        if entry is None:
            return (
                f"sandy's --print-schema has no {flag} command "
                "(it is new in sandy 2.16.0)"
            )
        subs = entry.get("sub_options")
        if subs is None:
            return (
                f"sandy's --print-schema lists no sub-options for {flag} "
                "(a sandy before 2.16.0)"
            )
        if not isinstance(subs, list) or not all(isinstance(s, str) for s in subs):
            return unreadable + f"{flag}'s sub_options is not a list of names"
        for option in options:
            if option not in subs:
                return f"sandy's {flag} does not accept {option}"
    return None


def ask_yes(
    question: str, readline: Callable[[], Optional[str]], out: TextIO
) -> Optional[bool]:
    """True only for y or yes; None at end of input."""
    out.write(question)
    out.flush()
    answer = readline()
    if answer is None:
        out.write("\n")
        out.flush()
        return None
    return answer.strip().lower() in ("y", "yes")


def probe_hosts(
    hosts: Sequence[Host],
    one: Callable[[Host, "gather._Tracker"], T],
    on_error: Callable[[Host, Exception], T],
) -> Dict[str, T]:
    """``one`` for every host, in parallel, by alias. An exception in it becomes
    ``on_error``'s value; Ctrl-C kills the children and is re-raised."""
    tracker = gather._Tracker()

    def safe(host: Host) -> T:
        try:
            return one(host, tracker)
        except Exception as e:  # one host's bug must not hide the others
            return on_error(host, e)

    executor = ThreadPoolExecutor(max_workers=max(1, len(hosts)))
    try:
        futures = [executor.submit(safe, h) for h in hosts]
        return {h.alias: f.result() for h, f in zip(hosts, futures)}
    except KeyboardInterrupt:
        tracker.kill_all()
        raise
    finally:
        executor.shutdown(wait=True)


class Reporter:
    """What the jobs of ``run_hosts`` write through, one whole text at a time."""

    def __init__(self, out: TextIO, err: TextIO) -> None:
        self._out = out
        self._err = err
        self._lock = threading.Lock()
        self.interrupts = 0

    def say(self, text: str, to_err: bool = False) -> None:
        stream = self._err if to_err else self._out
        with self._lock:
            try:
                stream.write(text + "\n")
                stream.flush()
            except (OSError, ValueError):
                pass  # output gone: a command under way must still finish

    def stopped(self) -> bool:
        """Has Ctrl-C been pressed?"""
        return self.interrupts > 0


def run_hosts(
    jobs: Sequence[Callable[[Reporter, "gather._Tracker"], None]],
    *,
    out: TextIO,
    err: TextIO,
    first: str,
    second: str,
) -> bool:
    """One thread per job. The first Ctrl-C writes ``first`` and is otherwise
    left to the jobs (``reporter.stopped()``); the second writes ``second`` and
    kills their children. Returns whether Ctrl-C was pressed."""
    tracker = gather._Tracker()
    reporter = Reporter(out, err)

    def on_interrupt(signum: int, frame: Any) -> None:
        reporter.interrupts += 1  # acted on below, outside the handler

    previous = signal.signal(signal.SIGINT, on_interrupt)
    try:
        threads = [
            threading.Thread(target=job, args=(reporter, tracker)) for job in jobs
        ]
        for t in threads:
            t.start()
        told = 0
        while True:
            alive = any(t.is_alive() for t in threads)
            if reporter.interrupts >= 1 and told == 0:
                told = 1
                reporter.say(first, True)
            if reporter.interrupts >= 2 and told == 1:
                told = 2
                reporter.say(second, True)
                tracker.kill_all()
            if not alive:
                break
            time.sleep(0.05)
        for t in threads:
            t.join()
    finally:
        signal.signal(signal.SIGINT, previous)
    return reporter.stopped()
