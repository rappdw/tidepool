"""``tidepool restore``: show what each host would restore, ask, then run sandy's
restore on the hosts in parallel (docs/DESIGN.md 3.11, D38).

Everything sandy does here is behind its published commands
(docs/SANDY-CONTRACTS.md section 4). sandy's record of stopped sessions is
never read.
"""

from __future__ import annotations

import functools
import os
from dataclasses import dataclass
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
    restore_plan_args,
    restore_run_args,
)
from tidepool.listing import printable
from tidepool.sandycmd import (
    EnvelopeError,
    Reporter,
    Selection,
    ask_yes,
    probe_hosts,
    read_envelope,
    run_hosts,
    run_sandy,
    stderr_tail,
    support_problem,
    transport_problem,
)

RESTORE_SUPPORT = {"--restore-sessions": ("--dry-run", "--json", "--yes")}
# What a dry run may plan, and how the plan shows it. The outcomes of a run are
# other words, so that neither is ever read as the other.
PLANNED = {
    "restore": "restore",
    "take_over": "take over",
    "already_running": "already running",
    "skip": "skip",
    "failed": "failed",
}
ENDED_RUNNING = ("restored", "taken_over", "already_running")
OUTCOMES = ENDED_RUNNING + ("skipped", "failed")

UNREADABLE_ENTRY = "an entry tidepool cannot read"
WARNING = (
    "Restoring starts each recorded session again with the agents it was "
    "started with. A take-over stops a container that has no supervisor and "
    "starts it again: anything outside its workspace and agent home (/tmp, "
    "running processes, unsaved buffers) is lost, and tidepool does not check "
    "whether an agent is busy. Approvals are never answered: a session waiting "
    "for one is skipped."
)
FIRST_INTERRUPT = (
    "tidepool: restore: interrupted; waiting for the restore running on each "
    "host to finish (Ctrl-C again to stop waiting: a session being taken over "
    "may then be left stopped)"
)
SECOND_INTERRUPT = (
    "tidepool: restore: stopped waiting; a session that was being started or "
    "taken over may be left stopped: check tidepool list"
)


@dataclass(frozen=True)
class Entry:
    session: Optional[str]  # None: unknown (null, or not a string)
    workspace: Optional[str]  # None: unknown
    result: Optional[str]  # None: the entry could not be read
    reason: str  # sandy's reason, printable


def read_entries(results: Sequence[Any]) -> List[Entry]:
    def text(value: Any) -> Optional[str]:
        return printable(value) if isinstance(value, str) else None

    entries: List[Entry] = []
    for item in results:
        if not isinstance(item, dict) or not isinstance(item.get("result"), str):
            entries.append(Entry(None, None, None, UNREADABLE_ENTRY))
            continue
        reason = text(item.get("reason"))
        entries.append(
            Entry(
                text(item.get("session")),
                text(item.get("workspace")),
                printable(item["result"]),
                "no reason given" if reason is None else reason,
            )
        )
    return entries


@dataclass(frozen=True)
class HostPlan:
    host: Host
    problem: Optional[str]  # why the host is skipped, or None
    entries: Tuple[Entry, ...]  # the plan as sandy gave it

    def count(self, planned: str) -> int:
        return sum(1 for e in self.entries if e.result == planned)

    @property
    def to_run(self) -> int:
        """How many sessions a run on this host would start."""
        if self.problem is not None:
            return 0
        return self.count("restore") + self.count("take_over")

    @property
    def runnable(self) -> bool:
        return self.to_run > 0


def plan_from_outcome(
    host: Host, outcome: gather.Outcome, timeout: float
) -> HostPlan:
    """The plan in the answer to ``--restore-sessions --dry-run --json``."""

    def skip(why: str) -> HostPlan:
        return HostPlan(host, printable(why), ())

    if outcome.timed_out:
        error = gather.classify(host, outcome, timeout).error
        assert error is not None
        return skip("did not answer: " + error.message)
    problem = transport_problem(host, outcome)
    if problem is not None:
        return skip("did not answer: " + problem)
    try:
        results = read_envelope(outcome.stdout, "--restore-sessions")
    except EnvelopeError as e:
        return skip("sandy's plan could not be read: " + e.message)
    code = outcome.returncode
    if results is None:
        return skip(
            f"sandy refused the plan (exit {code}): {stderr_tail(outcome.stderr)}"
        )
    if code not in (0, 1):
        return skip(f"sandy's plan exited with status {code}")
    entries = tuple(read_entries(results))
    if any(e.result not in PLANNED for e in entries):
        # sandy would act on the whole host, so none of it can be left out
        return HostPlan(
            host,
            printable(
                "sandy's plan has a value tidepool does not know; nothing is "
                f"run on {host.alias}"
            ),
            entries,
        )
    return HostPlan(host, None, entries)


def probe(
    host: Host, timeout: float, env: Mapping[str, str], tracker: "gather._Tracker"
) -> HostPlan:
    """Does the host support restore, and what would it do?"""
    outcome = run_sandy(
        host, PRINT_SCHEMA_ARGS, GATHER_SSH_OPTIONS, env, tracker, timeout
    )
    if outcome.returncode != 0:
        error = gather.classify(host, outcome, timeout).error
        assert error is not None
        why = f"did not answer: {error.kind}: {error.message}"
        return HostPlan(host, printable(why), ())
    problem = support_problem(outcome.stdout, RESTORE_SUPPORT, "restore")
    if problem is not None:
        return HostPlan(host, printable("does not support restore: " + problem), ())
    outcome = run_sandy(
        host, restore_plan_args(), GATHER_SSH_OPTIONS, env, tracker, timeout
    )
    return plan_from_outcome(host, outcome, timeout)


def _count(n: int) -> str:
    return f"{n} session{'' if n == 1 else 's'}"


def _who(entry: Entry) -> str:
    known = [x for x in (entry.session, entry.workspace) if x is not None]
    return " ".join(known) or "the record"


def _label(entry: Entry) -> str:
    if entry.session is not None:
        return entry.session
    return "the record" if entry.workspace is None else entry.workspace


def _action(entry: Entry) -> str:
    if entry.result is None:
        return "failed"
    return PLANNED.get(entry.result, f'failed (unknown plan "{entry.result}")')


def render_plan(plans: Sequence[HostPlan]) -> str:
    lines = [
        "Restore plan (sandy --restore-sessions --dry-run --json on each host):"
    ]
    for plan in plans:
        alias = plan.host.alias
        if plan.problem is not None:
            colon = ":" if plan.entries else ""
            lines.append(f"{alias}: skipped: {plan.problem}{colon}")
        elif plan.runnable:
            lines.append(
                f"{alias}: {plan.to_run} to restore (start {plan.count('restore')}, "
                f"take over {plan.count('take_over')}):"
            )
        elif plan.entries:
            lines.append(f"{alias}: nothing to restore:")
        else:
            lines.append(f"{alias}: nothing to restore")
        lines.extend(
            f"  {_action(e)}: {_who(e)} ({e.reason})" for e in plan.entries
        )
    return "".join(printable(line) + "\n" for line in lines)


@dataclass(frozen=True)
class HostReport:
    lines: Tuple[str, ...]  # without newlines, printable
    failed_host: bool  # no per-session results could be read
    counts: Mapping[str, int]  # by the run's outcomes


def _no_counts() -> Dict[str, int]:
    return {name: 0 for name in OUTCOMES}


def _host_failed(host: Host, text: str) -> HostReport:
    return HostReport((printable(f"{host.alias}: {text}"),), True, _no_counts())


def _outcome_text(entry: Entry) -> Tuple[str, str]:
    """(which count it goes in, the line after ``LABEL: ``)."""
    result = entry.result
    if result is None:
        return "failed", f"failed: {UNREADABLE_ENTRY}; check tidepool list"
    if result == "failed":
        return "failed", f"failed ({entry.reason}); check tidepool list"
    if result in OUTCOMES:
        return result, f"{result.replace('_', ' ')} ({entry.reason})"
    return "failed", (
        f'failed: sandy reported the unknown result "{result}" '
        f"({entry.reason}); check tidepool list"
    )


def run_report(host: Host, outcome: gather.Outcome) -> HostReport:
    """What a host's ``--restore-sessions --yes --json`` did. sandy's document
    decides; the exit status counts only when there is none."""
    code = outcome.returncode
    results: Optional[List[Any]] = None
    bad: Optional[str] = None
    try:
        results = read_envelope(outcome.stdout, "--restore-sessions")
    except EnvelopeError as e:
        bad = e.message
    if results is None:
        problem = transport_problem(host, outcome)
        if problem is not None:
            return _host_failed(
                host,
                f"{problem}; sessions may have been restored or taken over: "
                "check tidepool list",
            )
        if bad is not None:
            return _host_failed(
                host,
                f"sandy's result could not be read ({bad}; exit {code}); check "
                "tidepool list",
            )
        tail = stderr_tail(outcome.stderr)
        if code == 1:
            return _host_failed(
                host,
                "sandy refused the restore (exit 1), nothing was started or "
                f"stopped: {tail}",
            )
        return _host_failed(
            host,
            f"the restore printed no result (exit {code}): {tail}; check "
            "tidepool list",
        )
    counts = _no_counts()
    lines: List[str] = []
    for entry in read_entries(results):
        kind, text = _outcome_text(entry)
        counts[kind] += 1
        lines.append(printable(f"{host.alias}: {_label(entry)}: {text}"))
    if not lines:
        lines.append(printable(f"{host.alias}: sandy found nothing to restore"))
    return HostReport(tuple(lines), False, counts)


def exit_status(
    plans: Sequence[HostPlan], reports: Mapping[str, HostReport]
) -> int:
    """0 when every host took part and every session ended running; else 1."""
    for plan in plans:
        if plan.problem is not None:
            return 1
        report = reports.get(plan.host.alias)
        if report is None:  # not run: the plan is all there is
            if plan.count("skip") or plan.count("failed"):
                return 1
        elif report.failed_host or report.counts["skipped"] or report.counts["failed"]:
            return 1
    return 0


def _summary(reports: Sequence[HostReport]) -> str:
    total = _no_counts()
    for report in reports:
        for name in OUTCOMES:
            total[name] += report.counts[name]
    text = (
        f"Restore finished: {total['restored']} restored, "
        f"{total['taken_over']} taken over, "
        f"{total['already_running']} already running, "
        f"{total['skipped']} skipped, {total['failed']} failed.\n"
    )
    silent = sum(1 for r in reports if r.failed_host)
    if silent:
        text += f"{silent} host{'' if silent == 1 else 's'} did not report; see above.\n"
    return text


def run_restore(
    config: Config,
    selection: Selection,
    *,
    yes: bool,
    readline: Callable[[], Optional[str]],
    out: TextIO,
    err: TextIO,
    refresh: Callable[[], None],
    env: Optional[Mapping[str, str]] = None,
) -> int:
    run_env: Mapping[str, str] = dict(os.environ) if env is None else env

    def ask_host(host: Host, tracker: "gather._Tracker") -> HostPlan:
        return probe(host, config.timeout, run_env, tracker)

    def no_answer(host: Host, e: Exception) -> HostPlan:
        why = f"did not answer: launch-failed: {str(e) or type(e).__name__}"
        return HostPlan(host, printable(why), ())

    by_alias = probe_hosts(selection.hosts, ask_host, no_answer)
    plans = [by_alias[h.alias] for h in selection.hosts]
    out.write(render_plan(plans))
    total = sum(p.to_run for p in plans)
    if total == 0:
        out.write("Nothing to restore.\n")
        return exit_status(plans, {})
    out.write(WARNING + "\n")
    if yes:
        out.write(f"Restoring {_count(total)} (--yes).\n")
    else:
        answer = ask_yes(f"Restore {_count(total)}? [y/N] ", readline, out)
        if answer is None:
            err.write("tidepool: restore: cancelled; nothing was restored\n")
            return 130
        if not answer:
            out.write("Nothing was restored.\n")
            return 0
    out.flush()

    reports: Dict[str, HostReport] = {}

    def restore_host(
        plan: HostPlan, reporter: Reporter, tracker: "gather._Tracker"
    ) -> None:
        host = plan.host
        alias = printable(host.alias)
        try:
            if reporter.stopped():
                report = _host_failed(host, "not restored: interrupted")
            else:
                reporter.say(f"{alias}: restoring {_count(plan.to_run)}...")
                outcome = run_sandy(
                    host, restore_run_args(), COMMAND_SSH_OPTIONS, run_env, tracker
                )
                report = run_report(host, outcome)
        except Exception as e:  # the other hosts still report
            report = _host_failed(
                host, f"failed: {str(e) or type(e).__name__}; check tidepool list"
            )
        reports[host.alias] = report
        reporter.say("\n".join(report.lines))  # a host's lines stay together

    interrupted = run_hosts(
        [functools.partial(restore_host, p) for p in plans if p.runnable],
        out=out, err=err, first=FIRST_INTERRUPT, second=SECOND_INTERRUPT,
    )
    out.write(_summary(list(reports.values())))
    out.flush()
    if interrupted:
        err.write(
            "tidepool: restore: interrupted; the tidepool window was not "
            "refreshed (press the refresh key)\n"
        )
        return 130
    try:
        refresh()
    except Exception as e:
        err.write(
            printable(
                "tidepool: restore: could not refresh the tidepool window: "
                f"{str(e) or type(e).__name__}"
            )
            + "\n"
        )
    return exit_status(plans, reports)
