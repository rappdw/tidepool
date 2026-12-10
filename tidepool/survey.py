"""The workspaces sandy knows on every host (docs/DESIGN.md 3.9).

Pure: no clock, no I/O. Reads every ``sandboxes[]`` entry of each host that
answered, running or not, and keeps one entry per distinct workspace path.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from tidepool.groups import normalise_path
from tidepool.merge import HostResult
from tidepool.utctime import normalize_sandy_time


@dataclass(frozen=True)
class SurveyedWorkspace:
    path: str
    hosts: Tuple[str, ...]
    last_used_at: Optional[str]


@dataclass(frozen=True)
class Survey:
    workspaces: Tuple[SurveyedWorkspace, ...]
    answered: Tuple[str, ...]
    failed: Tuple[Tuple[str, str, str], ...]
    warnings: Tuple[Tuple[str, str], ...]


def survey(results: Sequence[HostResult]) -> Survey:
    hosts: Dict[str, List[str]] = {}
    used: Dict[str, Optional[str]] = {}
    answered: List[str] = []
    failed: List[Tuple[str, str, str]] = []
    warnings: List[Tuple[str, str]] = []
    for r in results:
        if r.state is None:
            assert r.error is not None
            failed.append((r.alias, r.error.kind, r.error.message))
            continue
        answered.append(r.alias)
        for sb in r.state.sandboxes:
            if sb.problem is not None:
                warnings.append(
                    (r.alias, "%s; that sandbox is left out" % sb.problem))
                continue
            if sb.workspace_exists is not True or sb.workspace_path is None:
                continue
            path = normalise_path(sb.workspace_path)
            seen = hosts.setdefault(path, [])
            if r.alias not in seen:
                seen.append(r.alias)
            t = normalize_sandy_time(sb.last_used_at)
            cur = used.get(path)
            if t is not None and (cur is None or t > cur):
                used[path] = t
            else:
                used.setdefault(path, cur)
    ws = tuple(
        SurveyedWorkspace(p, tuple(hosts[p]), used.get(p)) for p in sorted(hosts))
    return Survey(ws, tuple(answered), tuple(failed), tuple(warnings))
