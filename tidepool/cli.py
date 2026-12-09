"""Command line entry point."""

from __future__ import annotations

import argparse
import contextlib
import os
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from typing import Optional, Sequence

from tidepool import __version__
from tidepool.attach import run_attach
from tidepool.carry import carried_hosts, carry_forward
from tidepool.config import ConfigError, config_path, load_config
from tidepool.gather import gather
from tidepool.iterm import dumps_json, refresh_argv, render_iterm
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
from tidepool.openfile import (
    code_argv, document_argv, find_code, is_document, parse_clicked, parse_url,
    resolve, url_argv,
)
from tidepool.utctime import parse_utc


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
        "--version", action="version", version="tidepool " + __version__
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
        help="show the session's details and wait for Enter before connecting",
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
        "--print", action="store_true", dest="print_only",
        help="print the command instead of running it",
    )
    o.add_argument("host", metavar="HOST", help="host alias from the config file")
    o.add_argument("workspace", metavar="WORKSPACE", help="absolute workspace path")
    o.add_argument("text", metavar="TEXT", help="the clicked text: an http(s) "
                   "URL, or a path relative to WORKSPACE or absolute, optionally "
                   ":LINE[:COLUMN]")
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
    ):
        parser.error("--name, --started-at and --attached-clients need --placeholder")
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
        started_at=args.started_at,
        attached_clients=args.attached_clients,
        name=args.name,
    )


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


def _on_wait() -> None:
    sys.stderr.write(
        "tidepool: iterm: another refresh is running; waiting for it to finish\n"
    )
    sys.stderr.flush()


def _iterm(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    profiles_dir = args.profiles_dir or default_profiles_dir(os.environ)
    state_dir = args.state_dir or default_state_dir(os.environ)
    if args.tidepool_command is not None:
        try:
            command = parse_tidepool_command(args.tidepool_command)
        except ValueError as e:
            print(f"tidepool: iterm: --tidepool-command: {e}", file=sys.stderr)
            return 2
    else:
        command = default_tidepool_command()
    explicit = args.config or os.environ.get("TIDEPOOL_CONFIG")
    cmd_config = os.path.abspath(path) if explicit else None
    mode = args.display_name or config.display_name
    lp = lock_path(state_dir)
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
        document_path = os.path.join(state_dir, DOCUMENT_FILE)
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
                display_name=args.display_name,
                profiles_dir=os.path.abspath(args.profiles_dir) if args.profiles_dir else None,
                state_dir=os.path.abspath(args.state_dir) if args.state_dir else None,
                tidepool_command_text=args.tidepool_command,
            ),
            # TIDEPOOL_PATH: set by the iTerm2 script to the recorded PATH, so a
            # refresh keeps it even if a launcher (pyenv) prepends to PATH.
            path_env=os.environ.get("TIDEPOOL_PATH") or os.environ.get("PATH"),
            parent_profile=config.parent_profile,
        )
        layout_path = os.path.join(state_dir, LAYOUT_FILE)
        profiles_path = os.path.join(profiles_dir, PROFILES_FILE)
        target = profiles_path
        try:
            profiles_path = write_profiles(profiles_dir, dumps_json(rendered.profiles))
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


def _open(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    host = config.host(args.host)
    if host is None:
        print(f"tidepool: {path}: no host {printable(args.host)}", file=sys.stderr)
        return 2
    if not args.workspace.startswith("/"):
        print(
            "tidepool: open: WORKSPACE must be an absolute path, "
            f"not {printable(repr(args.workspace))}",
            file=sys.stderr,
        )
        return 2
    url = parse_url(args.text)
    if url is not None:
        return _run_or_print(url_argv(url), args.print_only)
    target = parse_clicked(args.text)
    if target is not None:
        target = resolve(target, args.workspace, local=host.local,
                         home=os.path.expanduser("~"))
    if target is None:
        print(f"tidepool: open: {printable(repr(args.text))} is not a path "
              "tidepool can open", file=sys.stderr)
        return 1
    if host.local and not os.path.exists(target.path):
        print(f"tidepool: open: {printable(target.path)}: no such file",
              file=sys.stderr)
        return 1
    if host.local and is_document(target.path):
        return _run_or_print(document_argv(target.path), args.print_only)
    code = find_code(os.environ)
    if code is None:
        print(
            "tidepool: open: VS Code's `code` command was not found; install it "
            "from VS Code's command palette (Shell Command: Install 'code' "
            "command in PATH), then run `tidepool iterm` in a terminal",
            file=sys.stderr,
        )
        return 1
    return _run_or_print(code_argv(code, target, host.alias, local=host.local),
                         args.print_only)


def _run_or_print(argv: Sequence[str], print_only: bool) -> int:
    if print_only:
        print(" ".join(shlex.quote(a) for a in argv))
        return 0
    try:
        return subprocess.run(list(argv), stdin=subprocess.DEVNULL).returncode
    except OSError as e:
        print(f"tidepool: open: cannot run {printable(argv[0])}: {e.strerror or e}",
              file=sys.stderr)
        return 1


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
        return _list(args)
    except KeyboardInterrupt:
        print("tidepool: interrupted", file=sys.stderr)
        return 130
