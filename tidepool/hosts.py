"""How to run sandy on a host: by full path, over ssh or directly (D27).

Shared by gathering (step 03) and attaching (step 04). Pure: no I/O.
"""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass
from typing import List, Mapping, Optional, Sequence

DEFAULT_SANDY = "~/.local/bin/sandy"
GATHER_SSH_OPTIONS = ("-n", "-T", "-o", "BatchMode=yes")
PRINT_STATE_ARGS = ("--print-state", "light")
PRINT_SCHEMA_ARGS = ("--print-schema",)
# For a command that asks nothing and may be silent for minutes (a build, a
# restart): no terminal, stdin /dev/null, no password prompt, and keepalives so
# a dropped network ends ssh (255).
COMMAND_SSH_OPTIONS = (
    "-n", "-T", "-o", "BatchMode=yes",
    "-o", "ConnectTimeout=15",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
)
ATTACH_SSH_OPTIONS = (
    "-t",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
    "-o", "ConnectTimeout=15",
)
START_SSH_OPTIONS = (
    "-t",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
    "-o", "ConnectTimeout=15",
)


def start_args(workspace: str) -> List[str]:
    return ["--start", "--workspace", workspace]


def attach_args(workspace: str) -> List[str]:
    return ["--attach", "--workspace", workspace]


def build_args() -> List[str]:
    return ["--update-sessions", "--dry-run", "--json"]


def restart_args(workspace: str) -> List[str]:
    # sandy dispatches --restart only when it is the first argument
    return ["--restart", "--workspace", workspace, "--json"]


def restore_plan_args() -> List[str]:
    # sandy dispatches --restore-sessions only when it is the first argument
    return ["--restore-sessions", "--dry-run", "--json"]


def restore_run_args() -> List[str]:
    return ["--restore-sessions", "--yes", "--json"]


@dataclass(frozen=True)
class Host:
    alias: str
    local: bool = False
    sandy: str = DEFAULT_SANDY  # absolute, or "~/" + non-empty remainder


def remote_command(sandy: str, args: Sequence[str]) -> str:
    """One command string for the remote login shell.

    A leading ``~/`` stays unquoted so the remote shell expands it.
    """
    if sandy.startswith("~/"):
        head = "~/" + shlex.quote(sandy[2:])
    else:
        head = shlex.quote(sandy)
    return " ".join([head] + [shlex.quote(a) for a in args])


def local_sandy_path(sandy: str, env: Mapping[str, str]) -> str:
    if sandy.startswith("~/"):
        home = env.get("HOME") or os.path.expanduser("~")
        return os.path.join(home, sandy[2:])
    return sandy


def sandy_argv(
    host: Host,
    args: Sequence[str],
    *,
    ssh_options: Sequence[str] = (),
    env: Optional[Mapping[str, str]] = None,
) -> List[str]:
    if host.local:
        return [local_sandy_path(host.sandy, os.environ if env is None else env)] + list(
            args
        )
    return ["ssh"] + list(ssh_options) + [host.alias, remote_command(host.sandy, args)]
