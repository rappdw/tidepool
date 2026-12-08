"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from typing import Optional, Sequence

from tidepool.config import ConfigError, config_path, load_config
from tidepool.gather import gather
from tidepool.listing import exit_status, render_list
from tidepool.merge import build_document, dumps_document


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
    add_config_option(p)
    return parser


def _list(args: argparse.Namespace) -> int:
    path = config_path(args.config, os.environ)
    try:
        config = load_config(path)
    except ConfigError as e:
        print(f"tidepool: {e}", file=sys.stderr)
        return 2
    results = gather(config.hosts, config.timeout)
    doc = build_document(results, datetime.now(timezone.utc))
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
        return _list(args)
    except KeyboardInterrupt:
        print("tidepool: interrupted", file=sys.stderr)
        return 130
