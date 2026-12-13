"""Carry a failed host's last known sessions into the next document.

Pure: no clock, no I/O. Behaviour is ``docs/DESIGN.md`` 3.5 ("Carrying forward").
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from tidepool.groups import GroupRule, display_names, match_group
from tidepool.utctime import parse_utc

_SESSION_KEYS = (
    "host", "sandbox", "workspace_path", "workspace_exists", "agents",
    "attached_clients", "started_at", "updated_at", "last_used_at", "container",
    "activity", "container_workspace_path", "group", "display_name",
)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_time(v: Any) -> bool:
    return isinstance(v, str) and parse_utc(v) is not None


def _host_problem(h: Any) -> Optional[str]:
    if not isinstance(h, dict):
        return "a host entry is not an object"
    if not isinstance(h.get("alias"), str):
        return "a host has no alias"
    a = h["alias"]
    if h.get("status") not in ("ok", "error"):
        return f"host {a}: bad status"
    if "docker_reachable" not in h or not (
        h["docker_reachable"] is None or isinstance(h["docker_reachable"], bool)
    ):
        return f"host {a}: bad docker_reachable"
    if "carried_at" in h and not _is_time(h["carried_at"]):
        return f"host {a}: bad carried_at"
    return None


def _session_problem(s: Any, aliases: set) -> Optional[str]:
    if not isinstance(s, dict):
        return "a session entry is not an object"
    if not isinstance(s.get("host"), str) or s["host"] not in aliases:
        return "a session names a host that is not in hosts"
    if not isinstance(s.get("sandbox"), str):
        return "a session has no sandbox"
    w = s.get("workspace_path")
    if not isinstance(w, str) or not w.startswith("/"):
        return f"session {s['sandbox']}: workspace_path is not absolute"
    if s.get("workspace_exists", "missing") not in (True, False, None):
        return f"session {s['sandbox']}: bad workspace_exists"
    ag = s.get("agents", "missing")
    if ag != "missing" and ag is not None and not (
        isinstance(ag, list) and all(isinstance(x, str) for x in ag)
    ):
        return f"session {s['sandbox']}: bad agents"
    if "agents" not in s:
        return f"session {s['sandbox']}: no agents"
    c = s.get("attached_clients", "missing")
    if c == "missing" or not (c is None or (_is_int(c) and c >= 0)):
        return f"session {s['sandbox']}: bad attached_clients"
    for k in ("started_at", "updated_at", "last_used_at"):
        if k not in s or not (s[k] is None or _is_time(s[k])):
            return f"session {s['sandbox']}: bad {k}"
    if "container" not in s or not (s["container"] is None or isinstance(s["container"], str)):
        return f"session {s['sandbox']}: bad container"
    return None


def check_previous(obj: Any) -> Optional[str]:
    """None if the earlier document is usable, else a short reason."""
    if not isinstance(obj, dict):
        return "not a JSON object"
    v = obj.get("schema_version")
    if v != 1 or isinstance(v, bool):
        return f"schema_version {v!r}; this tidepool reads 1"
    if not _is_time(obj.get("generated_at")):
        return "generated_at is not a time"
    hosts = obj.get("hosts")
    if not isinstance(hosts, list):
        return "hosts is not a list"
    for h in hosts:
        problem = _host_problem(h)
        if problem:
            return problem
    sessions = obj.get("sessions")
    if not isinstance(sessions, list):
        return "sessions is not a list"
    aliases = {h["alias"] for h in hosts}
    for s in sessions:
        problem = _session_problem(s, aliases)
        if problem:
            return problem
    return None


def _rebuild(s: Mapping[str, Any], groups: Sequence[GroupRule]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k in _SESSION_KEYS:
        if k == "group":
            out[k] = list(match_group(groups, s["workspace_path"]))
        elif k in ("display_name", "activity", "container_workspace_path"):
            out[k] = None
        else:
            out[k] = copy.deepcopy(s[k])
    return out


def carry_forward(
    document: Mapping[str, Any],
    previous: Optional[Mapping[str, Any]],
    *,
    groups: Sequence[GroupRule],
    display_name: str,
) -> Dict[str, Any]:
    out = copy.deepcopy(dict(document))
    if previous is None:
        return out
    prev = {h["alias"]: h for h in previous["hosts"]}
    carried: List[Dict[str, Any]] = []
    for h in out["hosts"]:
        if not (h["status"] == "error" or h["docker_reachable"] is False):
            continue
        p = prev.get(h["alias"])
        if p is None:
            continue
        if "carried_at" in p:
            as_of = p["carried_at"]
        elif p["status"] == "ok" and p["docker_reachable"] is not False:
            as_of = previous["generated_at"]
        else:
            continue
        ss = [s for s in previous["sessions"] if s["host"] == h["alias"]]
        if not ss:
            continue
        h["carried_at"] = as_of
        carried += [_rebuild(s, groups) for s in ss]
    if not carried:
        return out
    position = {h["alias"]: i for i, h in enumerate(out["hosts"])}
    everything = list(out["sessions"]) + carried
    everything.sort(key=lambda s: (position[s["host"]], s["sandbox"]))
    names = display_names(
        [(s["host"], s["sandbox"], s["workspace_path"]) for s in everything],
        display_name,
    )
    for s, n in zip(everything, names):
        s["display_name"] = n
    out["sessions"] = everything
    return out


def carried_hosts(document: Mapping[str, Any]) -> List[Tuple[str, int, str]]:
    out = []
    for h in document["hosts"]:
        if "carried_at" in h:
            n = sum(1 for s in document["sessions"] if s["host"] == h["alias"])
            out.append((h["alias"], n, h["carried_at"]))
    return out
