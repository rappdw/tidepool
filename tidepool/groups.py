"""Group rules and display names (docs/DESIGN.md 3.4).

Pure: no clock, no I/O.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Dict, List, Optional, Sequence, Tuple

DISPLAY_WORKSPACE = "workspace"
DISPLAY_SLUG = "slug"
DISPLAY_MODES = (DISPLAY_WORKSPACE, DISPLAY_SLUG)
DEFAULT_DISPLAY = DISPLAY_WORKSPACE
SEGMENT_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*")
MAX_SEGMENT = 64
UNGROUPED: Tuple[str, ...] = ()
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

PROBLEM_CONTROL = "control"
PROBLEM_SLASH = "slash"


@dataclass(frozen=True)
class GroupRule:
    path: Tuple[str, ...]
    patterns: Tuple[str, ...] = ()


def parse_group_path(text: str) -> Optional[Tuple[str, ...]]:
    parts = text.split("/")
    for p in parts:
        if p == "" or len(p) > MAX_SEGMENT or SEGMENT_RE.fullmatch(p) is None:
            return None
    return tuple(parts)


def pattern_problem(pattern: str) -> Optional[str]:
    """None if fine, else PROBLEM_CONTROL or PROBLEM_SLASH."""
    if _CONTROL.search(pattern):
        return PROBLEM_CONTROL
    if "/" in pattern and not pattern.startswith(("/", "*")):
        return PROBLEM_SLASH
    return None


def _parts(path: str) -> List[str]:
    return [c for c in path.split("/") if c]


def normalise_path(path: str) -> str:
    return "/" + "/".join(_parts(path))


def basename(path: str) -> str:
    parts = _parts(path)
    return parts[-1] if parts else "/"


def match_group(rules: Sequence[GroupRule], workspace_path: str) -> Tuple[str, ...]:
    norm = normalise_path(workspace_path)
    base = basename(workspace_path)
    for rule in rules:
        for pattern in rule.patterns:
            subject = norm if "/" in pattern else base
            if fnmatchcase(subject, pattern):
                return rule.path
    return UNGROUPED


def group_order(rules: Sequence[GroupRule]) -> List[Tuple[str, ...]]:
    tree: Dict[str, dict] = {}
    for rule in rules:
        node = tree
        for seg in rule.path:
            node = node.setdefault(seg, {})
    out: List[Tuple[str, ...]] = []

    def walk(node: Dict[str, dict], prefix: Tuple[str, ...]) -> None:
        for seg, child in node.items():
            path = prefix + (seg,)
            out.append(path)
            walk(child, path)

    walk(tree, ())
    return out


def _tail(path: str, k: int) -> str:
    parts = _parts(path)
    if k >= len(parts):
        return normalise_path(path)
    return "/".join(parts[-k:])


def _workspace_bases(sessions: Sequence[Tuple[str, str, str]]) -> List[str]:
    by_host: Dict[str, List[str]] = {}
    for host, _sandbox, path in sessions:
        by_host.setdefault(host, []).append(normalise_path(path))
    out = []
    for host, _sandbox, path in sessions:
        mine = normalise_path(path)
        others = [t for t in by_host[host] if t != mine]
        k = 1
        while any(_tail(t, k) == _tail(mine, k) for t in others):
            k += 1
        out.append(_tail(mine, k) if mine != "/" else "/")
    return out


def display_names(sessions: Sequence[Tuple[str, str, str]], mode: str) -> List[str]:
    if mode not in DISPLAY_MODES:
        raise ValueError(f"display name mode {mode!r} is not one of {DISPLAY_MODES}")
    if mode == DISPLAY_SLUG:
        base = [sandbox for _h, sandbox, _p in sessions]
    else:
        base = _workspace_bases(sessions)
    levels = [0] * len(sessions)

    def name(i: int) -> str:
        host, sandbox, _p = sessions[i]
        if levels[i] == 0:
            return base[i]
        if levels[i] == 1:
            return f"{base[i]} @ {host}"
        return f"{base[i]} @ {host} [{sandbox}]"

    while True:
        names = [name(i) for i in range(len(sessions))]
        counts = Counter(names)
        raised = False
        for i, n in enumerate(names):
            if counts[n] > 1 and levels[i] < 2:
                levels[i] += 1
                raised = True
        if not raised:
            return names
