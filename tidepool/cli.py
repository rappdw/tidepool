"""Command line entry point."""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from typing import Optional, Sequence

from tidepool import __version__
from tidepool.assist import confirm_and_write, walk
from tidepool.attach import run_attach
from tidepool.carry import carried_hosts, carry_forward
from tidepool.config import ConfigError, config_path, load_config, read_config
from tidepool.gather import gather
from tidepool.confedit import EARLIER, GLOB, place_in_group, placement_message, plan_placement
from tidepool.groups import normalise_path, parse_group_path
from tidepool.iterm import (
    activity_argv,
    dumps_json,
    refresh_argv,
    render_iterm,
    start_argv,
)
from tidepool.iterm_files import (
    DOCUMENT_FILE,
    LAYOUT_FILE,
    PROFILES_FILE,
    default_profiles_dir,
    default_state_dir,
    default_tidepool_command,
    lock_path,
    parse_tidepool_command,
    read_previous,
    refresh_lock,
    write_atomic,
    write_profiles,
)
from tidepool.listing import exit_status, format_started, render_list
from tidepool.listing import printable
from tidepool.merge import build_document, dumps_document
from tidepool.containerpath import container_path_problem
from tidepool.openfile import (
    code_argv, document_argv, find_code, is_document, map_target, notify_failure,
    parse_clicked, parse_url, resolve, url_argv,
)
from tidepool.remotedoc import (
    MB,
    CopyError,
    copies_root,
    copy_argv,
    copy_destination,
    copy_document,
    no_ssh_message,
)
from tidepool.survey import survey as take_survey
from tidepool.suggest import propose, render_suggest
from tidepool.iterm_refresh import refresh_window
from tidepool.restart import run_restart
from tidepool.restore import run_restore
from tidepool.sandycmd import SelectionError, parse_selection
from tidepool.start import (
    GROUP, NONE, RULES, Cancelled, GroupChoice, ask_group, ask_host,
    choose_workspace, read_line, rules_line, run_start, workspace_problem,
)
from tidepool.upgrade import run_check, run_upgrade, running_lib
from tidepool.utctime import parse_utc


# The installer's record of the commit it installed (install.sh, find_build).
_BUILD_FILE = "_build"
_BUILD_LABEL = re.compile(r"[0-9a-f]{7,40}(\.dirty)?")


def full_version(folder: Optional[str] = None) -> str:
    """``__version__``, plus ``+COMMIT`` when the installer recorded a commit
    other than the release's (docs/DESIGN.md 3.6)."""
    if folder is None:
        folder = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(folder, _BUILD_FILE), encoding="ascii") as f:
            label = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return __version__
    if _BUILD_LABEL.fullmatch(label):
        return __version__ + "+" + label
    return __version__


def add_config_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        metavar="PATH",
        help="config file (default: $TIDEPOOL_CONFIG, else "
        "${SANDY_HOME:-$HOME/.sandy}/tidepool.conf)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tidepool",
        description="Show every running sandy session across hosts in one place.",
    )
    parser.add_argument(
        "--version", action="version", version="tidepool " + full_version()
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    p = sub.add_parser("list", help="list every running sandy session on every host")
    p.add_argument(
        "--json", action="store_true", help="print the merged JSON document instead"
    )
    p.add_argument(
        "--display-name",
        choices=("workspace", "slug"),
        default=None,
        help="name sessions by workspace or by sandbox slug "
        "(default: the config's display_name, else workspace)",
    )
    add_config_option(p)
    i = sub.add_parser(
        "iterm", help="write or refresh the iTerm2 profiles and tab layout"
    )
    i.add_argument(
        "--display-name",
        choices=("workspace", "slug"),
        default=None,
        help="name sessions by workspace or by sandbox slug "
        "(default: the config's display_name, else workspace)",
    )
    i.add_argument(
        "--profiles-dir", metavar="DIR",
        help="iTerm2 Dynamic Profiles folder (default: "
        "$HOME/Library/Application Support/iTerm2/DynamicProfiles)",
    )
    i.add_argument(
        "--state-dir", metavar="DIR",
        help="folder for the tab layout and last document (default: "
        "$HOME/Library/Application Support/tidepool)",
    )
    i.add_argument(
        "--tidepool-command", metavar="CMD",
        help="how a profile runs tidepool (default: the tidepool on PATH, else "
        "this checkout run with the current Python)",
    )
    add_config_option(i)
    a = sub.add_parser(
        "attach", help="attach to a session, reattaching after network drops"
    )
    a.set_defaults(attach_parser=a)
    add_config_option(a)
    a.add_argument(
        "--placeholder",
        action="store_true",
        help="show the session's details and wait for Enter before connecting, "
        "and again after the session ends",
    )
    a.add_argument(
        "--on-select",
        action="store_true",
        help="with --placeholder: also attach when the terminal reports focus "
        "(the tab is selected)",
    )
    a.add_argument(
        "--name", metavar="NAME",
        help="session name to show (needs --placeholder)",
    )
    a.add_argument(
        "--started-at", type=_started_at, metavar="TIME",
        help="ISO-8601 start time to show (needs --placeholder)",
    )
    a.add_argument(
        "--attached-clients", type=_clients_count, metavar="N",
        help="attached client count to show (needs --placeholder)",
    )
    a.add_argument("host", metavar="HOST", help="host alias from the config file")
    a.add_argument("workspace", metavar="WORKSPACE", help="absolute workspace path")
    o = sub.add_parser(
        "open",
        help="open a path clicked in a session's tab in VS Code, or a URL in "
        "the browser (run by iTerm2's Semantic History)",
    )
    add_config_option(o)
    o.add_argument(
        "--container-path", metavar="PATH", dest="container_path", default=None,
        help="where the session's container sees WORKSPACE (from sandy); an "
        "absolute path under it is opened at the same place under WORKSPACE",
    )
    o.add_argument(
        "--print", action="store_true", dest="print_only",
        help="print the command instead of running it",
    )
    o.add_argument("host", metavar="HOST", help="host alias from the config file")
    o.add_argument("workspace", metavar="WORKSPACE", help="absolute workspace path")
    o.add_argument("text", metavar="TEXT", help="the clicked text: an http(s) "
                   "URL, or a path relative to WORKSPACE or absolute, optionally "
                   ":LINE[:COLUMN]")
    st = sub.add_parser("start", help="start a sandy session on a host")
    add_config_option(st)
    g = st.add_mutually_exclusive_group()
    g.add_argument(
        "--group", metavar="GROUP",
        help="add the workspace to this configured group (default: ask on a "
        "terminal, else leave it to the match rules)",
    )
    g.add_argument(
        "--no-group", action="store_true", help="add the workspace to no group"
    )
    st.add_argument("host", nargs="?", metavar="HOST",
                    help="host alias from the config file")
    st.add_argument("workspace", nargs="?", metavar="WORKSPACE",
                    help="absolute workspace path (default: ask, with a list of "
                    "the host's workspaces)")
    rs = sub.add_parser(
        "restart",
        help="restart sessions on your hosts (sandy --restart), after building "
        "their images once per host",
        usage="tidepool restart [--config PATH] [--yes] [--all] [--host H]... "
        "[--] [HOST:NAME ...]",
    )
    add_config_option(rs)
    rs.add_argument("--yes", action="store_true", help="do not ask before restarting")
    rs.add_argument(
        "--all", action="store_true", dest="all_hosts",
        help="every running daemon session on every host")
    rs.add_argument(
        "--host", action="append", metavar="H", dest="hosts", default=[],
        help="every running daemon session on host H (may repeat)")
    rs.add_argument(
        "sessions", nargs="*", metavar="HOST:NAME",
        help="one session: its sandbox name, or the name its tab title shows "
        "after HOST: (may repeat)")
    rt = sub.add_parser(
        "restore",
        help="put sessions back on your hosts after a reboot "
        "(sandy --restore-sessions)",
        usage="tidepool restore [--config PATH] [--yes] [--all] [--host H]...",
    )
    add_config_option(rt)
    rt.add_argument("--yes", action="store_true", help="do not ask before restoring")
    rt.add_argument(
        "--all", action="store_true", dest="all_hosts",
        help="every configured host")
    rt.add_argument(
        "--host", action="append", metavar="H", dest="hosts", default=[],
        help="host H (may repeat)")
    # Only so HOST:NAME gets tidepool's own message.
    rt.add_argument("names", nargs="*", help=argparse.SUPPRESS)
    gp = sub.add_parser(
        "groups",
        help="propose groups for your workspaces (--suggest) or set them up "
        "interactively (--assist)")
    add_config_option(gp)
    mode = gp.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--suggest", action="store_true",
        help="print proposed [group] sections; writes nothing")
    mode.add_argument(
        "--assist", action="store_true",
        help="walk through the proposal and write the accepted groups to the "
        "config file")
    up = sub.add_parser(
        "upgrade", help="update this installation of tidepool in place")
    up.add_argument(
        "--ref", metavar="REF", default="main",
        help="branch, tag or commit to install (default: main)")
    up.add_argument(
        "--check", action="store_true",
        help="say whether an upgrade would change anything; install nothing")
    return parser


def _started_at(text: str) -> str:
    if parse_utc(text) is None:
        raise argparse.ArgumentTypeError(
            f"{text!r} is not an ISO-8601 time such as 2026-12-01T08:00:00Z"
        )
    return text


def _clients_count(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        n = -1
    if n < 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not an integer of at least 0")
    return n


def _attach(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if not args.placeholder and (
        args.name is not None
        or args.started_at is not None
        or args.attached_clients is not None
        or args.on_select
    ):
        parser.error(
            "--name, --started-at, --attached-clients and --on-select "
            "need --placeholder"
        )
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    host = config.host(args.host)
    if host is None:
        names = ", ".join(printable(h.alias) for h in config.hosts) or "none"
        print(
            f"tidepool: {path}: no host {printable(args.host)}; "
            f"configured hosts: {names}",
            file=sys.stderr,
        )
        return 2
    if not args.workspace.startswith("/"):
        print(
            f"tidepool: attach: WORKSPACE must be an absolute path, "
            f"not {printable(repr(args.workspace))}",
            file=sys.stderr,
        )
        return 2
    return run_attach(
        host,
        args.workspace,
        placeholder=args.placeholder,
        on_select=args.on_select,
        started_at=args.started_at,
        attached_clients=args.attached_clients,
        name=args.name,
    )


def _start(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    group = None
    if args.group is not None:
        group = parse_group_path(args.group)
        if group is None or group not in [r.path for r in config.groups]:
            names = ", ".join("/".join(r.path) for r in config.groups) or "none"
            print(
                f"tidepool: {printable(path)}: no group {printable(args.group)}; "
                f"configured groups: {printable(names)}",
                file=sys.stderr,
            )
            return 2
    host = None
    if args.host is not None:
        host = config.host(args.host)
        if host is None:
            names = ", ".join(printable(h.alias) for h in config.hosts) or "none"
            print(
                f"tidepool: {path}: no host {printable(args.host)}; "
                f"configured hosts: {names}",
                file=sys.stderr,
            )
            return 2
    workspace = None
    if args.workspace is not None:
        problem = workspace_problem(args.workspace)
        if problem is not None:
            print(
                f"tidepool: start: WORKSPACE {printable(repr(args.workspace))}: "
                f"{problem}",
                file=sys.stderr,
            )
            return 2
        workspace = normalise_path(args.workspace)
    tty = os.isatty(0)
    if not tty and (host is None or workspace is None):
        print(
            "tidepool: start: HOST and WORKSPACE are needed when there is no "
            "terminal to ask on",
            file=sys.stderr,
        )
        return 2
    if group is not None:
        choice = GroupChoice(GROUP, group)
    elif args.no_group:
        choice = GroupChoice(NONE)
    else:
        choice = GroupChoice(RULES)
    try:
        if host is None:
            host = ask_host(config.hosts, read_line, sys.stdout)
        if workspace is None:
            workspace = choose_workspace(
                host, lambda h: gather([h], config.timeout)[0], read_line, sys.stdout)
        if tty and group is None and not args.no_group and config.groups:
            choice = ask_group(config, workspace, read_line, sys.stdout)
    except Cancelled:
        print("tidepool: start: cancelled; nothing was started", file=sys.stderr)
        return 130
    if group is not None:
        plan = plan_placement(config.groups, group, workspace)
        if plan.kind in (EARLIER, GLOB):
            print(placement_message(plan, workspace, path), file=sys.stderr)
            print("tidepool: start: nothing was started", file=sys.stderr)
            return 2
    rc = run_start(host, workspace)
    if rc != 0:
        return rc
    if choice.mode == GROUP:
        _, message = place_in_group(path, choice.path, workspace)
    else:
        message = rules_line(config, workspace, choice)
    if message:
        print(message, file=sys.stderr)
    return 0


def _restart(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    try:
        selection = parse_selection(
            config, args.all_hosts, args.hosts, args.sessions, command="restart")
    except SelectionError as e:
        print(f"tidepool: {e.message}", file=sys.stderr)
        return 2
    if not args.yes and not os.isatty(0):
        print(
            "tidepool: restart: there is no terminal to ask on; pass --yes to "
            "restart without asking (nothing was run)",
            file=sys.stderr,
        )
        return 2
    return run_restart(
        config, selection, yes=args.yes, readline=read_line,
        out=sys.stdout, err=sys.stderr)


def _restore(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    try:
        selection = parse_selection(
            config, args.all_hosts, args.hosts, args.names, command="restore",
            allow_names=False)
    except SelectionError as e:
        print(f"tidepool: {e.message}", file=sys.stderr)
        return 2
    if not args.yes and not os.isatty(0):
        print(
            "tidepool: restore: there is no terminal to ask on; pass --yes to "
            "restore without asking (nothing was run)",
            file=sys.stderr,
        )
        return 2
    return run_restore(
        config, selection, yes=args.yes, readline=read_line,
        out=sys.stdout, err=sys.stderr,
        refresh=lambda: refresh_window(
            os.environ, sys.stdout, sys.stderr, lambda: run_iterm(args.config)))


def _groups(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config, original = read_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    if args.assist and not os.isatty(0):
        print(
            "tidepool: groups: --assist asks questions on a terminal; without "
            "one, use tidepool groups --suggest",
            file=sys.stderr,
        )
        return 2
    results = gather(config.hosts, config.timeout)
    sv = take_survey(results)
    paths = [w.path for w in sv.workspaces]
    proposal = propose(paths, config.groups, config.ungrouped_group)
    if args.suggest:
        sys.stdout.write(render_suggest(proposal, sv, config.ungrouped_group))
    for alias, kind, message in sv.failed:
        sys.stderr.write(printable(f"tidepool: {alias}: {kind}: {message}") + "\n")
    for alias, text in sv.warnings:
        sys.stderr.write(printable(f"tidepool: {alias}: warning: {text}") + "\n")
    if args.suggest:
        return 1 if sv.failed else 0
    c = printable(path)
    if not proposal.clusters:
        print(f"tidepool: no groups to propose; {c} not changed", file=sys.stderr)
        return 0
    try:
        change = walk(proposal, sv, config, read_line, sys.stdout)
        return confirm_and_write(
            path, original, change, paths, read_line, sys.stdout, sys.stderr)
    except Cancelled:
        print(f"tidepool: groups: cancelled; {c} not changed", file=sys.stderr)
        return 130


def _list(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    results = gather(config.hosts, config.timeout)
    doc = build_document(
        results,
        datetime.now(timezone.utc),
        groups=config.groups,
        display_name=args.display_name or config.display_name,
    )
    if args.json:
        sys.stdout.write(dumps_document(doc))
    else:
        out, err = render_list(doc)
        sys.stdout.write(out)
        sys.stderr.write(err)
    return exit_status(doc)


def _upgrade(args: argparse.Namespace) -> int:
    lib = running_lib()
    if args.check:
        return run_check(args.ref, full_version(), os.environ, lib, sys.stdout, sys.stderr)
    return run_upgrade(args.ref, os.environ, lib, sys.stdout, sys.stderr)


def _on_wait() -> None:
    sys.stderr.write(
        "tidepool: iterm: another refresh is running; waiting for it to finish\n"
    )
    sys.stderr.flush()


def _iterm(args: argparse.Namespace) -> int:
    return run_iterm(
        args.config,
        display_name=args.display_name,
        profiles_dir=args.profiles_dir,
        state_dir=args.state_dir,
        tidepool_command_text=args.tidepool_command,
    )


def run_iterm(
    config_arg: Optional[str],
    *,
    display_name: Optional[str] = None,
    profiles_dir: Optional[str] = None,
    state_dir: Optional[str] = None,
    tidepool_command_text: Optional[str] = None,
) -> int:
    """``tidepool iterm``; the keyword arguments are its options."""
    path = config_path(config_arg, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    out_profiles_dir = profiles_dir or default_profiles_dir(os.environ)
    out_state_dir = state_dir or default_state_dir(os.environ)
    if tidepool_command_text is not None:
        try:
            command = parse_tidepool_command(tidepool_command_text)
        except ValueError as e:
            print(f"tidepool: iterm: --tidepool-command: {e}", file=sys.stderr)
            return 2
    else:
        command = default_tidepool_command()
    explicit = config_arg or os.environ.get("TIDEPOOL_CONFIG")
    cmd_config = os.path.abspath(path) if explicit else None
    mode = display_name or config.display_name
    lp = lock_path(out_state_dir)
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(refresh_lock(lp, _on_wait))
        except OSError as e:
            print(
                f"tidepool: cannot write {printable(lp)}: {e.strerror or e}",
                file=sys.stderr,
            )
            return 2
        results = gather(config.hosts, config.timeout)
        doc = build_document(
            results,
            datetime.now(timezone.utc),
            groups=config.groups,
            display_name=mode,
        )
        document_path = os.path.join(out_state_dir, DOCUMENT_FILE)
        previous, warning = read_previous(document_path)
        if warning:
            print(f"tidepool: warning: {printable(warning)}", file=sys.stderr)
        doc = carry_forward(doc, previous, groups=config.groups, display_name=mode)
        rendered = render_iterm(
            doc,
            tidepool_command=command,
            config_path=cmd_config,
            refresh_argv=refresh_argv(
                command,
                config_path=cmd_config,
                display_name=display_name,
                profiles_dir=os.path.abspath(profiles_dir) if profiles_dir else None,
                state_dir=os.path.abspath(state_dir) if state_dir else None,
                tidepool_command_text=tidepool_command_text,
            ),
            # TIDEPOOL_PATH: set by the iTerm2 script to the recorded PATH, so a
            # refresh keeps it even if a launcher (pyenv) prepends to PATH.
            path_env=os.environ.get("TIDEPOOL_PATH") or os.environ.get("PATH"),
            parent_profile=config.parent_profile,
            start_argv=start_argv(command, cmd_config),
            ungrouped_group=config.ungrouped_group,
            activity_poll=config.activity_poll,
            activity_argv=activity_argv(command, cmd_config),
            attach_mode=config.attach,
        )
        layout_path = os.path.join(out_state_dir, LAYOUT_FILE)
        profiles_path = os.path.join(out_profiles_dir, PROFILES_FILE)
        target = profiles_path
        try:
            profiles_path = write_profiles(out_profiles_dir, dumps_json(rendered.profiles))
            target = layout_path
            write_atomic(layout_path, dumps_json(rendered.layout))
            target = document_path
            write_atomic(document_path, dumps_document(doc))
        except OSError as e:
            print(
                f"tidepool: cannot write {printable(target)}: {e.strerror or e}",
                file=sys.stderr,
            )
            return 2
    n = len(rendered.profiles["Profiles"])
    sys.stdout.write(
        f"wrote {n} profile{'' if n == 1 else 's'} to {profiles_path}\n"
        f"wrote the tab layout to {layout_path}\n"
    )
    sys.stderr.write(render_list(doc)[1])
    for alias, count, at in carried_hosts(doc):
        sys.stderr.write(
            printable(
                f"tidepool: {alias}: did not answer; kept {count} "
                f"session{'' if count == 1 else 's'} last seen "
                f"{format_started(at, None)}"
            )
            + "\n"
        )
    for message in rendered.skipped:
        sys.stderr.write(f"tidepool: {message}\n")
    return exit_status(doc)


class _OpenFailed(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def _open(args: argparse.Namespace) -> int:
    """Run ``tidepool open``. iTerm2 runs it on a click and shows only that
    it failed, not stderr, so a failure is also shown as a macOS
    notification with the reason (3.7)."""
    try:
        return _open_clicked(args)
    except _OpenFailed as e:
        print(f"tidepool: {e.message}", file=sys.stderr)
        if not args.print_only and not _stderr_is_tty():
            notify_failure(e.message, os.environ)
        return e.status


def _stderr_is_tty() -> bool:
    try:
        return sys.stderr.isatty()
    except (AttributeError, ValueError):
        return False


def _open_clicked(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        raise _OpenFailed(str(e), 2)
    host = config.host(args.host)
    if host is None:
        raise _OpenFailed(f"{path}: no host {printable(args.host)}", 2)
    if not args.workspace.startswith("/"):
        raise _OpenFailed(
            "open: WORKSPACE must be an absolute path, "
            f"not {printable(repr(args.workspace))}", 2)
    container_path = args.container_path
    if container_path is not None:
        reason = container_path_problem(container_path)
        if reason is not None:
            raise _OpenFailed(
                "open: --container-path must be an absolute path as sandy "
                f"reports it ({reason}), not {printable(repr(container_path))}", 2)
    url = parse_url(args.text)
    if url is not None:
        return _run_or_print(url_argv(url), args.print_only)
    target = parse_clicked(args.text)
    if target is not None and container_path is not None:
        target = map_target(target, container_path, args.workspace)
    if target is not None:
        target = resolve(target, args.workspace, local=host.local,
                         home=os.path.expanduser("~"))
    if target is None:
        raise _OpenFailed(f"open: {printable(repr(args.text))} is not a path "
                          "tidepool can open", 1)
    if not host.local and is_document(target.path):
        return _open_remote_document(host.alias, target.path,
                                     config.max_document_mb, args.print_only)
    if host.local and not os.path.exists(target.path):
        raise _OpenFailed(f"open: {printable(target.path)}: no such file", 1)
    if host.local and is_document(target.path):
        return _run_or_print(document_argv(target.path), args.print_only)
    code = find_code(os.environ)
    if code is None:
        raise _OpenFailed(
            "open: VS Code's `code` command was not found; install it "
            "from VS Code's command palette (Shell Command: Install 'code' "
            "command in PATH), then run `tidepool iterm` in a terminal", 1)
    return _run_or_print(code_argv(code, target, host.alias, local=host.local),
                         args.print_only)


def _open_remote_document(alias: str, path: str, mb: int, print_only: bool) -> int:
    """Copy a document from a remote host and open the copy (3.7, D33)."""
    if print_only:
        ssh = shutil.which("ssh", path=os.environ.get("PATH") or os.defpath)
        if ssh is None:
            raise _OpenFailed(no_ssh_message(alias), 1)
        dest = copy_destination(copies_root(os.environ), alias, path)
        quote = lambda argv: " ".join(shlex.quote(w) for w in argv)  # noqa: E731
        print(quote(copy_argv(ssh, alias, path, mb * MB)))
        print("copy to " + shlex.quote(dest))
        print(quote(document_argv(dest)))
        return 0
    try:
        dest = copy_document(alias, path, mb, os.environ)
    except CopyError as e:
        raise _OpenFailed(e.message, 1)
    return _run_or_print(document_argv(dest), False)


def _run_or_print(argv: Sequence[str], print_only: bool) -> int:
    if print_only:
        print(" ".join(shlex.quote(a) for a in argv))
        return 0
    try:
        status = subprocess.run(list(argv), stdin=subprocess.DEVNULL).returncode
    except OSError as e:
        raise _OpenFailed(
            f"open: cannot run {printable(argv[0])}: {e.strerror or e}", 1)
    if status != 0:
        raise _OpenFailed(
            f"open: {printable(os.path.basename(argv[0]))} exited with status "
            f"{status}", status if 0 < status < 256 else 1)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_usage(sys.stderr)
        print("tidepool: error: a command is required", file=sys.stderr)
        return 2
    try:
        if args.command == "attach":
            return _attach(args, args.attach_parser)
        if args.command == "iterm":
            return _iterm(args)
        if args.command == "open":
            return _open(args)
        if args.command == "start":
            return _start(args)
        if args.command == "restart":
            return _restart(args)
        if args.command == "restore":
            return _restore(args)
        if args.command == "groups":
            return _groups(args)
        if args.command == "upgrade":
            return _upgrade(args)
        return _list(args)
    except KeyboardInterrupt:
        print("tidepool: interrupted", file=sys.stderr)
        return 130
