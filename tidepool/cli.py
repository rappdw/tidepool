"""Command line entry point. No commands exist yet."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence


def build_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(
        prog="tidepool",
        description="Show every running sandy session across hosts in one place.",
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_usage(sys.stderr)
    print("tidepool: no commands exist yet", file=sys.stderr)
    return 2
