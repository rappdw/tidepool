"""Merge per-host results into the tidepool document (docs/DESIGN.md 3.1).

Pure: no clock, no I/O.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence

from tidepool.groups import (
    DEFAULT_DISPLAY,
    DISPLAY_MODES,
    GroupRule,
    display_names,
    group_order,
    match_group,
)
from tidepool.printstate import HostState, PrintStateError, parse_print_state
from tidepool.utctime import format_utc, normalize_sandy_time

DOCUMENT_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class HostError:
    kind: str
    message: str

    def __post_init__(self) -> None:
        for name in ("kind", "message"):
            v = getattr(self, name)
            if not isinstance(v, str) or v == "":
                raise ValueError(f"HostError.{name} must be a non-empty string")


@dataclass(frozen=True)
class HostResult:
    alias: str
    state: Optional[HostState] = None
    error: Optional[HostError] = None

    def __post_init__(self) -> None:
        if not isinstance(self.alias, str) or self.alias == "":
            raise ValueError("HostResult.alias must be a non-empty string")
        if (self.state is None) == (self.error is None):
            raise ValueError(
                f"host {self.alias}: exactly one of state and error must be set"
            )
        if self.state is not None and not isinstance(self.state, HostState):
            raise TypeError("HostResult.state must be a HostState")
        if self.error is not None and not isinstance(self.error, HostError):
            raise TypeError("HostResult.error must be a HostError")

    @classmethod
    def from_output(cls, alias: str, raw: bytes) -> "HostResult":
        try:
            return cls(alias, state=parse_print_state(raw))
        except PrintStateError as e:
            return cls(alias, error=HostError(e.kind, e.message))


def _shown(value: str) -> str:
    return json.dumps(value if len(value) <= 64 else value[:64] + "...")


def _time(
    value: Optional[str], sandbox: str, field: str, warnings: List[str]
) -> Optional[str]:
    out = normalize_sandy_time(value)
    if value is not None and out is None:
        warnings.append(
            f"{sandbox}: {field} {_shown(value)} is not a time tidepool can read; "
            "shown as unknown"
        )
    return out


def _activity(s: Any, warnings: List[str]) -> Optional[Dict[str, Any]]:
    """The document's ``activity`` object for a parsed session (DESIGN 3.1)."""
    if s.activity_problem is not None:
        warnings.append(
            f"{s.sandbox}: activity is not understood ({s.activity_problem}); "
            "shown as unknown"
        )
    a = s.activity
    if a is None:
        return None
    since = _time(a.since, s.sandbox, "activity.since", warnings)
    items = None
    if a.sessions is not None:
        items = []
        for k, it in enumerate(a.sessions):
            p = f"activity.sessions[{k}]"
            items.append(
                {
                    "agent": it.agent,
                    "session_id": it.session_id,
                    "session_name": it.session_name,
                    "state": it.state,
                    "since": _time(it.since, s.sandbox, p + ".since", warnings),
                    "last_event_ts": _time(
                        it.last_event_ts, s.sandbox, p + ".last_event_ts", warnings
                    ),
                    "subagents_active": it.subagents_active,
                    "detail": it.detail,
                }
            )
    return {"summary": a.summary, "since": since, "sessions": items}


def _host_entry(result: HostResult, sessions: List[Dict[str, Any]]) -> Dict[str, Any]:
    state = result.state
    if state is None:
        err = result.error
        assert err is not None
        return {
            "alias": result.alias,
            "status": "error",
            "error": {"kind": err.kind, "message": err.message},
            "host_id": None,
            "host_id_source": None,
            "docker_reachable": None,
            "unattachable": [],
            "warnings": [],
        }
    warnings: List[str] = []
    seen = set()
    for s in sorted(state.sessions, key=lambda s: s.sandbox):
        if s.sandbox in seen:
            raise ValueError(
                f"host {result.alias}: duplicate session for sandbox {s.sandbox}"
            )
        seen.add(s.sandbox)
        entry = {
            "host": result.alias,
            "sandbox": s.sandbox,
            "workspace_path": s.workspace_path,
            "workspace_exists": s.workspace_exists,
            "agents": None if s.agents is None else list(s.agents),
            "attached_clients": s.attached_clients,
            "started_at": _time(s.started_at, s.sandbox, "started_at", warnings),
            "updated_at": _time(s.updated_at, s.sandbox, "updated_at", warnings),
            "last_used_at": _time(
                s.last_used_at, s.sandbox, "last_used_at", warnings
            ),
            "container": s.container,
        }
        entry["activity"] = _activity(s, warnings)
        if s.container_workspace_problem is not None:
            warnings.append(
                f"{s.sandbox}: container_workspace_path is not understood "
                f"({s.container_workspace_problem}); shown as unknown"
            )
        entry["container_workspace_path"] = s.container_workspace_path
        sessions.append(entry)
    unattachable = []
    for u in sorted(state.unattachable, key=lambda u: u.sandbox):
        unattachable.append(
            {
                "sandbox": u.sandbox,
                "container": u.container,
                "reason": u.reason,
                "message": u.message,
                "attached_clients": u.attached_clients,
                "started_at": _time(u.started_at, u.sandbox, "started_at", warnings),
                "updated_at": _time(u.updated_at, u.sandbox, "updated_at", warnings),
            }
        )
    return {
        "alias": result.alias,
        "status": "ok",
        "error": None,
        "host_id": state.host_id,
        "host_id_source": state.host_id_source,
        "docker_reachable": state.docker_reachable,
        "unattachable": unattachable,
        "warnings": warnings,
    }


def build_document(
    results: Sequence[HostResult],
    generated_at: datetime,
    *,
    groups: Sequence[GroupRule] = (),
    display_name: str = DEFAULT_DISPLAY,
) -> Dict[str, Any]:
    if display_name not in DISPLAY_MODES:
        raise ValueError(
            f"display_name {display_name!r} is not one of {', '.join(DISPLAY_MODES)}"
        )
    stamp = format_utc(generated_at)
    hosts: List[Dict[str, Any]] = []
    sessions: List[Dict[str, Any]] = []
    aliases = set()
    for r in results:
        if not isinstance(r, HostResult):
            raise TypeError("results must contain only HostResult")
        if r.alias in aliases:
            raise ValueError(f"duplicate host alias {r.alias}")
        aliases.add(r.alias)
        hosts.append(_host_entry(r, sessions))
    names = display_names(
        [(s["host"], s["sandbox"], s["workspace_path"]) for s in sessions],
        display_name,
    )
    for s, n in zip(sessions, names):
        s["group"] = list(match_group(groups, s["workspace_path"]))
        s["display_name"] = n
    return {
        "schema_version": DOCUMENT_SCHEMA_VERSION,
        "generated_at": stamp,
        "hosts": hosts,
        "sessions": sessions,
        "groups": [{"path": list(p)} for p in group_order(groups)],
    }


def dumps_document(document: Mapping[str, Any]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
