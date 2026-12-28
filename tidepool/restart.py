"""``tidepool restart``: build each host's images once, then restart the named
sessions one at a time, hosts in parallel (docs/DESIGN.md 3.10, D36).

Everything sandy does here is behind its published commands
(docs/SANDY-CONTRACTS.md section 4).
"""

from __future__ import annotations

import os
import shlex
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from typing import (
    Any, Callable, Dict, List, Mapping, Optional, Sequence, TextIO, Tuple,
)

from tidepool import gather
from tidepool.config import Config
from tidepool.hosts import (
    COMMAND_SSH_OPTIONS,
    GATHER_SSH_OPTIONS,
    PRINT_SCHEMA_ARGS,
    Host,
    build_args,
    restart_args,
)
from tidepool.iterm import tab_title
from tidepool.listing import format_activity, printable
from tidepool.merge import HostResult, build_document
from tidepool.restartmark import remove_marker, write_marker
from tidepool.sandycmd import (
    EnvelopeError,
    Selection,
    ask_yes,
    read_envelope,
    run_sandy,
    stderr_tail,
    support_problem,
    transport_problem,
)

RESTART_SUPPORT = {
    "--update-sessions": ("--dry-run", "--json"),
    "--restart": ("--json", "--workspace"),
}
BUILD_OK = ("built", "current", "held_back", "skipped")

WARNING = (
    "Each restart stops the session and starts it again with the agents it was "
    "started with, and the conversation resumes. Its workspace and agent home "
    "are kept; anything else in the container (/tmp, running processes, unsaved "
    "buffers) is lost. tidepool does not check whether an agent is busy."
)
FIRST_INTERRUPT = (
    "tidepool: restart: interrupted; waiting for the build or restart running on "
    "each host to finish (Ctrl-C again to stop waiting: a session being "
    "restarted may then be left stopped)"
)
SECOND_INTERRUPT = (
    "tidepool: restart: stopped waiting; a session that was being restarted may "
    "be stopped: check tidepool list"
)

Session = Mapping[str, Any]
Probe = Tuple[Optional[str], Optional[HostResult]]


@dataclass(frozen=True)
class HostPlan:
    host: Host
    problem: Optional[str]  # why the host is skipped, or None
    sessions: Tuple[Session, ...]  # to restart, in document order
    notes: Tuple[str, ...]  # running sessions that cannot be restarted


def probe(
    host: Host, timeout: float, env: Mapping[str, str], tracker: "gather._Tracker"
) -> Probe:
    """(why the host is skipped, None), or (None, its print-state result)."""
    outcome = run_sandy(
        host, PRINT_SCHEMA_ARGS, GATHER_SSH_OPTIONS, env, tracker, timeout
    )
    if outcome.returncode != 0:
        error = gather.classify(host, outcome, timeout).error
        assert error is not None
        return f"did not answer: {error.kind}: {error.message}", None
    problem = support_problem(outcome.stdout, RESTART_SUPPORT, "restart")
    if problem is not None:
        return "does not support restart: " + problem, None
    return None, gather.run_host(host, timeout, env, tracker)


def _title_name(session: Session) -> str:
    """What ``tidepool iterm`` puts after ``HOST:`` in the tab title."""
    return tab_title(session)[len(printable(session["host"])) + 1:]


def _label_and_slug(session: Session) -> str:
    name = _title_name(session)
    listed = name
    if name != session["sandbox"]:
        listed += f" ({session['sandbox']})"
    return listed


def resolve_names(
    document: Mapping[str, Any], selection: Selection
) -> Tuple[Dict[str, List[Session]], List[str]]:
    """The sessions each HOST:NAME names, by alias, and a stderr line for each
    NAME that is not a running session of a host that answered."""
    answered = {
        h["alias"]
        for h in document["hosts"]
        if h["status"] == "ok" and h["docker_reachable"] is not False
    }
    named: Dict[str, List[Session]] = {}
    errors: List[str] = []
    for alias, name in selection.names:
        if alias not in answered:
            continue
        here = [s for s in document["sessions"] if s["host"] == alias]
        found = [s for s in here if s["sandbox"] == name] or [
            s for s in here if _title_name(s) == name
        ]
        if found:
            named.setdefault(alias, []).extend(found)
            continue
        listed = ", ".join(_label_and_slug(s) for s in here)
        rest = f"its sessions: {listed}" if here else "it has no running sessions"
        errors.append(
            printable(
                f"tidepool: restart: {alias} has no running session named "
                f"{name}; {rest}; nothing was restarted"
            )
        )
    return named, errors


def make_plans(
    selection: Selection,
    probes: Mapping[str, Probe],
    document: Mapping[str, Any],
) -> List[HostPlan]:
    named, _ = resolve_names(document, selection)
    entries = {h["alias"]: h for h in document["hosts"]}
    plans: List[HostPlan] = []
    for host in selection.hosts:
        alias = host.alias
        problem = probes[alias][0]
        if problem is None:
            entry = entries[alias]
            if entry["status"] != "ok":
                error = entry["error"]
                problem = f"did not answer: {error['kind']}: {error['message']}"
            elif entry["docker_reachable"] is False:
                problem = (
                    "Docker is not reachable on this host; its sessions are unknown"
                )
        if problem is not None:
            plans.append(HostPlan(host, problem, (), ()))
            continue
        sessions: List[Session] = []
        notes: List[str] = []
        wanted = {s["sandbox"] for s in named.get(alias, [])}
        for s in document["sessions"]:
            if s["host"] != alias:
                continue
            if alias not in selection.whole and s["sandbox"] not in wanted:
                continue
            path = s["workspace_path"]
            if not path.startswith("/") or printable(path) != path:
                notes.append(
                    f"{alias}: {s['sandbox']} cannot be restarted: its workspace "
                    "path is not an absolute path"
                )
                continue
            sessions.append(s)
        if alias in selection.whole:
            for u in entries[alias]["unattachable"]:
                notes.append(
                    f"{alias}: {u['sandbox']} cannot be restarted: {u['message']}"
                )
        plans.append(HostPlan(host, None, tuple(sessions), tuple(notes)))
    return plans


def render_plan(
    plans: Sequence[HostPlan], generated_at: str, tz: Optional[tzinfo] = None
) -> str:
    lines = ["Restart plan:"]
    for plan in plans:
        alias = plan.host.alias
        if plan.problem is not None:
            lines.append(f"{alias}: skipped: {plan.problem}")
            continue
        if plan.sessions:
            lines.append(
                f"{alias}: build the images once (sandy --update-sessions "
                "--dry-run --json), then restart one at a time:"
            )
        else:
            lines.append(f"{alias}: no sessions to restart")
        for s in plan.sessions:
            label = tab_title(s)
            if _title_name(s) != s["sandbox"]:
                label += f" ({s['sandbox']})"
            activity = format_activity(s, generated_at, tz) or "activity unknown"
            line = f"  {label}  {s['workspace_path']}  {activity}"
            clients = s["attached_clients"]
            if clients is not None and clients > 0:
                line += f"  {clients} client{'' if clients == 1 else 's'} attached"
            lines.append(line)
        lines.extend("  " + note for note in plan.notes)
    return "".join(printable(line) + "\n" for line in lines)


def _entry_text(entry: Mapping[str, Any]) -> Tuple[str, Optional[str]]:
    image = entry.get("image")
    if not isinstance(image, str):
        image = "unknown image"
    reason = entry.get("reason")
    return image, reason if isinstance(reason, str) else None


def build_verdict(host: Host, outcome: gather.Outcome) -> Tuple[bool, str]:
    """(may the host's sessions be restarted?, the line after ``HOST: ``)."""

    def stop(detail: str) -> Tuple[bool, str]:
        return False, printable(
            f"build failed, so no session on {host.alias} is restarted: {detail}"
        )

    problem = transport_problem(host, outcome)
    if problem is not None:
        return stop(problem)
    unreadable = "sandy's build result could not be read: "
    try:
        results = read_envelope(outcome.stdout, "--update-sessions")
    except EnvelopeError as e:
        return stop(unreadable + e.message)
    code = outcome.returncode
    if results is None:
        return stop(
            f"the build printed no result (exit {code}): "
            f"{stderr_tail(outcome.stderr)}"
        )
    built: List[str] = []
    failed: List[str] = []
    for entry in results:
        if not isinstance(entry, dict) or not isinstance(entry.get("result"), str):
            return stop(unreadable + "an entry has no result")
        image, reason = _entry_text(entry)
        result = entry["result"]
        why = "no reason given" if reason is None else reason
        if result == "failed":
            failed.append(f"{image}: {why}")
        elif result not in BUILD_OK:
            failed.append(f'{image}: unknown result "{result}": {why}')
        else:
            built.append(
                f"{image} {result}" + ("" if reason is None else f" ({reason})")
            )
    if failed:
        return stop("; ".join(failed))
    if code != 0:
        return stop(
            f"the build exited with status {code} but reported no failed image: "
            f"{stderr_tail(outcome.stderr)}"
        )
    return True, printable("build: " + ("; ".join(built) or "nothing to build"))


def restart_line(
    host: Host, workspace: str, outcome: gather.Outcome
) -> Tuple[bool, str]:
    """(restarted?, the text after ``LABEL: ``). sandy's document decides; the
    exit status is only shown."""
    code = outcome.returncode
    results: Optional[List[Any]] = None
    bad: Optional[str] = None
    try:
        results = read_envelope(outcome.stdout, "--restart")
    except EnvelopeError as e:
        bad = e.message
    if results is not None and not (
        len(results) == 1
        and isinstance(results[0], dict)
        and isinstance(results[0].get("result"), str)
    ):
        bad = "results is not one object with a result"
        results = None
    if results is None:
        problem = transport_problem(host, outcome)
        if problem is not None:
            return False, printable(f"{problem}; check tidepool list")
        if bad is not None:
            return False, printable(
                f"failed: sandy's result could not be read ({bad}; exit {code}); "
                "check tidepool list"
            )
        tail = stderr_tail(outcome.stderr)
        if code == 1:
            return False, f"refused before starting (exit 1), nothing was stopped: {tail}"
        return False, f"failed with no result (exit {code}): {tail}; check tidepool list"
    result = results[0]["result"]
    reason = results[0].get("reason")
    if not isinstance(reason, str):
        reason = "no reason given"
    if result == "restarted":
        return True, "restarted"
    if result == "no_session":
        text = (
            "not restarted: sandy found no session for its workspace (it may "
            f"have ended): {reason}"
        )
    elif result == "refused":
        text = f"refused, still running: {reason}"
    elif result != "failed":
        text = (
            f'failed: sandy reported the unknown result "{result}" (exit {code}): '
            f"{reason}; check tidepool list"
        )
    elif code == 5:
        text = (
            f"failed (exit 5): {reason}; the stop failed, so it may still be "
            "running: check tidepool list"
        )
    elif code == 9:
        text = (
            f"failed (exit 9): {reason}; its container is left running: attach "
            "to see why"
        )
    else:
        text = (
            f"failed (exit {code}): {reason}; it is stopped: start it with "
            f"tidepool start -- {host.alias} {shlex.quote(workspace)}"
        )
    return False, printable(text)


def never_stopped(host: Host, outcome: gather.Outcome) -> bool:
    """Does sandy's answer show that the session was not stopped? Its document
    says ``refused`` or ``no_session``, or there is none and it exited 1 (refused
    before the command started). Never raises."""
    try:
        results = read_envelope(outcome.stdout, "--restart")
    except EnvelopeError:
        return False
    if results is None:
        return transport_problem(host, outcome) is None and outcome.returncode == 1
    return (
        len(results) == 1
        and isinstance(results[0], dict)
        and results[0].get("result") in ("refused", "no_session")
    )


def exit_status(plans: Sequence[HostPlan], outcomes: Sequence[bool]) -> int:
    """0 when every planned session was restarted and every host could take
    part; else 1."""
    if any(p.problem is not None for p in plans) or not all(outcomes):
        return 1
    return 0


def _count(n: int) -> str:
    return f"{n} session{'' if n == 1 else 's'}"


def _probe_all(
    selection: Selection, timeout: float, env: Mapping[str, str]
) -> Dict[str, Probe]:
    tracker = gather._Tracker()

    def one(host: Host) -> Probe:
        try:
            return probe(host, timeout, env, tracker)
        except Exception as e:  # one host's bug must not hide the others
            return f"did not answer: launch-failed: {str(e) or type(e).__name__}", None

    executor = ThreadPoolExecutor(max_workers=len(selection.hosts))
    try:
        futures = [executor.submit(one, h) for h in selection.hosts]
        return {h.alias: f.result() for h, f in zip(selection.hosts, futures)}
    except KeyboardInterrupt:
        tracker.kill_all()
        raise
    finally:
        executor.shutdown(wait=True)


def _restart_all(
    plans: Sequence[HostPlan],
    env: Mapping[str, str],
    out: TextIO,
    err: TextIO,
) -> Tuple[List[bool], bool]:
    """Phase 2. Returns whether each planned session was restarted, and whether
    Ctrl-C was pressed."""
    tracker = gather._Tracker()
    lock = threading.Lock()
    interrupts = [0]
    active = [p for p in plans if p.sessions]
    outcomes = {p.host.alias: [False] * len(p.sessions) for p in active}

    def say(text: str, stream: TextIO = out) -> None:
        with lock:
            try:
                stream.write(text + "\n")
                stream.flush()
            except (OSError, ValueError):
                pass  # output gone: a restart under way must still finish

    def stopped() -> bool:
        return interrupts[0] > 0

    def one(plan: HostPlan) -> None:
        host = plan.host
        alias = printable(host.alias)
        go = False
        if not stopped():
            say(f"{alias}: building images...")
            outcome = run_sandy(
                host, build_args(), COMMAND_SSH_OPTIONS, env, tracker
            )
            go, line = build_verdict(host, outcome)
            say(f"{alias}: {line}")
        for i, session in enumerate(plan.sessions):
            label = tab_title(session)
            if stopped():
                say(f"{label}: not restarted: interrupted")
            elif not go:
                say(f"{label}: not restarted: the build on {alias} failed")
            else:
                say(f"{label}: restarting...")
                workspace = session["workspace_path"]
                try:
                    # Before the restart: the tab sees its attach end during it.
                    write_marker(env, host.alias, workspace, session["sandbox"])
                except OSError as e:
                    why = printable(e.strerror or str(e))
                    say(
                        f"tidepool: restart: {label}: could not leave a note for "
                        f"its tab ({why}); an open tab shows \"Session ended\" "
                        "instead of reattaching by itself",
                        err,
                    )
                try:
                    outcome = run_sandy(
                        host, restart_args(workspace), COMMAND_SSH_OPTIONS,
                        env, tracker,
                    )
                    if never_stopped(host, outcome):
                        remove_marker(env, host.alias, workspace)
                    done, text = restart_line(host, workspace, outcome)
                except Exception as e:  # the next session still gets its turn
                    done = False
                    text = printable(
                        f"failed: {str(e) or type(e).__name__}; check tidepool list"
                    )
                outcomes[host.alias][i] = done
                say(f"{label}: {text}")

    def on_interrupt(signum: int, frame: Any) -> None:
        interrupts[0] += 1  # acted on below, outside the handler

    previous = signal.signal(signal.SIGINT, on_interrupt)
    try:
        threads = [threading.Thread(target=one, args=(p,)) for p in active]
        for t in threads:
            t.start()
        told = 0
        while True:
            alive = any(t.is_alive() for t in threads)
            if interrupts[0] >= 1 and told == 0:
                told = 1
                say(FIRST_INTERRUPT, err)
            if interrupts[0] >= 2 and told == 1:
                told = 2
                say(SECOND_INTERRUPT, err)
                tracker.kill_all()
            if not alive:
                break
            time.sleep(0.05)
        for t in threads:
            t.join()
    finally:
        signal.signal(signal.SIGINT, previous)
    return [ok for p in active for ok in outcomes[p.host.alias]], stopped()


def run_restart(
    config: Config,
    selection: Selection,
    *,
    yes: bool,
    readline: Callable[[], Optional[str]],
    out: TextIO,
    err: TextIO,
    env: Optional[Mapping[str, str]] = None,
    tz: Optional[tzinfo] = None,
) -> int:
    run_env: Mapping[str, str] = dict(os.environ) if env is None else env
    probes = _probe_all(selection, config.timeout, run_env)
    results = [r for _, r in probes.values() if r is not None]
    document = build_document(
        results,
        datetime.now(timezone.utc),
        groups=config.groups,
        display_name=config.display_name,
    )
    _, unknown = resolve_names(document, selection)
    if unknown:
        for line in unknown:
            err.write(line + "\n")
        return 2
    plans = make_plans(selection, probes, document)
    out.write(render_plan(plans, document["generated_at"], tz))
    total = sum(len(p.sessions) for p in plans)
    if total == 0:
        out.write("Nothing to restart.\n")
        return exit_status(plans, [])
    out.write(WARNING + "\n")
    if yes:
        out.write(f"Restarting {_count(total)} (--yes).\n")
    else:
        answer = ask_yes(f"Restart {_count(total)}? [y/N] ", readline, out)
        if answer is None:
            err.write("tidepool: restart: cancelled; nothing was restarted\n")
            return 130
        if not answer:
            out.write("Nothing was restarted.\n")
            return 0
    out.flush()
    outcomes, interrupted = _restart_all(plans, run_env, out, err)
    out.write(f"Restarted {sum(outcomes)} of {total} sessions.\n")
    out.flush()
    return 130 if interrupted else exit_status(plans, outcomes)
