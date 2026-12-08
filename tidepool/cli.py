"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from typing import Optional, Sequence

from tidepool.attach import run_attach
from tidepool.config import ConfigError, config_path, load_config
from tidepool.gather import gather
from tidepool.listing import exit_status, render_list
from tidepool.listing import printable
from tidepool.merge import build_document, dumps_document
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
        "--started-at", type=_started_at, metavar="TIME",
        help="ISO-8601 start time to show (needs --placeholder)",
    )
    a.add_argument(
        "--attached-clients", type=_clients_count, metavar="N",
        help="attached client count to show (needs --placeholder)",
    )
    a.add_argument("host", metavar="HOST", help="host alias from the config file")
    a.add_argument("workspace", metavar="WORKSPACE", help="absolute workspace path")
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
        args.started_at is not None or args.attached_clients is not None
    ):
        parser.error("--started-at and --attached-clients need --placeholder")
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
        return _list(args)
    except KeyboardInterrupt:
        print("tidepool: interrupted", file=sys.stderr)
        return 130
