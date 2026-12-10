"""``tidepool start``: start a sandy session on a host (docs/DESIGN.md 3.8).

Pure apart from ``run_start`` and ``read_line``. sandy's own prompts and output
reach the terminal untouched.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from typing import Callable, Mapping, Optional, Sequence, TextIO, Tuple

from tidepool.attach import LAUNCH_FAILED, resolve_executable, run_attempt
from tidepool.config import Config
from tidepool.confedit import EARLIER, GLOB, placement_message, plan_placement
from tidepool.groups import match_group, normalise_path
from tidepool.hosts import START_SSH_OPTIONS, Host, sandy_argv, start_args
from tidepool.listing import printable

RULES = "rules"
NONE = "none"
GROUP = "group"

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class GroupChoice:
    mode: str
    path: Tuple[str, ...] = ()


class Cancelled(Exception):
    """End of input at a prompt."""


def workspace_problem(text: str) -> Optional[str]:
    if text == "":
        return "a workspace is needed"
    if _CONTROL.search(text):
        return "the path has a control character"
    if not text.startswith("/"):
        return "not an absolute path: it must start with /"
    if any(p in (".", "..") for p in text.split("/")):
        return "the path has a . or .. part; give it without them"
    return None


def read_line(fd: int = 0) -> Optional[str]:
    """One line from ``fd``, byte by byte, never reading past the newline."""
    data = b""
    while True:
        try:
            b = os.read(fd, 1)
        except InterruptedError:
            continue
        except OSError:
            b = b""
        if b == b"":
            if data == b"":
                return None
            break
        if b == b"\n":
            break
        data += b
    return data.decode("utf-8", errors="replace")


def _ask(out: TextIO, prompt: str, readline: Callable[[], Optional[str]]) -> str:
    out.write(prompt)
    out.flush()
    answer = readline()
    if answer is None:
        out.write("\n")
        out.flush()
        raise Cancelled()
    return answer.strip()


def ask_host(hosts: Sequence[Host], readline: Callable[[], Optional[str]],
             out: TextIO) -> Host:
    n = len(hosts)
    out.write("Hosts:\n")
    for i, h in enumerate(hosts, 1):
        out.write("  %d  %s%s\n" % (i, printable(h.alias),
                                    " (this machine)" if h.local else ""))
    while True:
        answer = _ask(out, "Host [1-%d]: " % n, readline)
        if answer.isascii() and answer.isdigit() and 1 <= int(answer) <= n:
            return hosts[int(answer) - 1]
        for h in hosts:
            if h.alias == answer:
                return h
        out.write("  type a number from 1 to %d, or a host's name\n" % n)


def ask_workspace(host: Host, readline: Callable[[], Optional[str]],
                  out: TextIO) -> str:
    while True:
        answer = _ask(
            out, "Workspace on %s (absolute path): " % printable(host.alias), readline)
        problem = workspace_problem(answer)
        if problem is None:
            return normalise_path(answer)
        out.write("  %s\n" % problem)


def _rules_result(config: Config, workspace: str) -> Tuple[str, ...]:
    return match_group(config.groups, workspace)


def ask_group(config: Config, workspace: str,
              readline: Callable[[], Optional[str]], out: TextIO) -> GroupChoice:
    if not config.groups:
        return GroupChoice(RULES)
    n = 2 + len(config.groups)
    got = _rules_result(config, workspace)
    out.write("Groups:\n")
    out.write("  1  by the match rules (default): %s\n"
              % (printable("/".join(got)) if got else "no group"))
    out.write("  2  none\n")
    paths = [r.path for r in config.groups]
    for i, p in enumerate(paths, 3):
        out.write("  %d  %s\n" % (i, printable("/".join(p))))
    while True:
        answer = _ask(out, "Group [1-%d, Enter for 1]: " % n, readline)
        choice = None
        if answer == "":
            return GroupChoice(RULES)
        if answer.isascii() and answer.isdigit() and 1 <= int(answer) <= n:
            k = int(answer)
            if k == 1:
                return GroupChoice(RULES)
            if k == 2:
                return GroupChoice(NONE)
            choice = paths[k - 3]
        else:
            for p in paths:
                if "/".join(p) == answer:
                    choice = p
        if choice is None:
            out.write("  type a number from 1 to %d\n" % n)
            continue
        plan = plan_placement(config.groups, choice, workspace)
        if plan.kind in (EARLIER, GLOB):
            out.write("  %s\n" % placement_message(plan, workspace, config.path))
            continue
        return GroupChoice(GROUP, choice)


def rules_line(config: Config, workspace: str, choice: GroupChoice) -> Optional[str]:
    if not config.groups or choice.mode == GROUP:
        return None
    w = printable(workspace)
    got = match_group(config.groups, workspace)
    lead = "tidepool: no group chosen; " if choice.mode == NONE else "tidepool: "
    if got:
        return "%sthe match rules put %s in group %s" % (
            lead, w, printable("/".join(got)))
    return "%s%s matches no group's rules, so it is ungrouped" % (lead, w)


def outcome_message(host: Host, workspace: str, returncode: int) -> str:
    a = printable(host.alias)
    w = printable(workspace)
    head = "tidepool: %s: " % a
    if returncode == 0:
        return head + "started %s; the session is ready to attach" % w
    if returncode == 1:
        return head + (
            "sandy could not start %s (exit 1); see its message above: check that "
            "the folder exists on %s and that Docker is running there" % (w, a))
    if returncode == 6:
        return head + (
            "sandy refused to start %s (exit 6) and left nothing running; its "
            "message above names the cause, such as an approval not given, a "
            "refused workspace (a home folder) or an agent login (run sandy "
            "--login AGENT on %s)" % (w, a))
    if returncode == 7:
        return head + ("the session for %s is crash-looping (exit 7); see sandy's "
                       "message above" % w)
    if returncode == 8:
        return head + (
            "sandy timed out starting %s (exit 8); the session may still be "
            "running: check with tidepool list before starting it again" % w)
    if returncode == 9:
        return head + (
            "the named Claude session for %s did not come up (exit 9); its "
            "container is left running: attach to it to see why" % w)
    if not host.local and returncode == 255:
        return head + ("ssh could not connect or authenticate (exit 255); check "
                       "that ssh %s works in a terminal" % a)
    if not host.local and returncode == 127:
        return head + ("ssh exited with status 127: is sandy at %s on %s? (set "
                       "sandy = PATH in [host %s])" % (host.sandy, a, a))
    if returncode < 0:
        tool = "sandy" if host.local else "ssh"
        return head + (
            "%s was killed by signal %d; anything already started on %s keeps "
            "running, and starting again is safe" % (tool, -returncode, a))
    return head + "the start exited with status %d; see the message above" % returncode


def exit_status(returncode: int) -> int:
    return 128 - returncode if returncode < 0 else returncode


def run_start(host: Host, workspace: str, *,
              env: Optional[Mapping[str, str]] = None,
              err: TextIO = sys.stderr) -> int:
    environ = os.environ if env is None else env
    argv = sandy_argv(host, start_args(workspace), ssh_options=START_SSH_OPTIONS,
                      env=environ)
    exe, problem = resolve_executable(host, argv, environ)
    if exe is None:
        err.write(str(problem) + "\n")
        err.flush()
        return LAUNCH_FAILED
    err.write("tidepool: %s: starting %s; sandy's output follows\n"
              % (printable(host.alias), printable(workspace)))
    err.flush()
    try:
        rc = run_attempt(argv, exe, environ)
    except OSError as e:
        err.write("tidepool: %s: could not run %s: %s\n"
                  % (printable(host.alias), printable(str(e.filename or argv[0])),
                     printable(e.strerror or str(e))))
        err.flush()
        return LAUNCH_FAILED
    err.write(outcome_message(host, workspace, rc) + "\n")
    err.flush()
    return exit_status(rc)
