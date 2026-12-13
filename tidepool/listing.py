"""Render the tidepool document as the text of ``tidepool list``.

Pure: no clock, no I/O. Untrusted text is made printable before it is shown.
"""

from __future__ import annotations

import re
from datetime import tzinfo
from typing import Any, List, Mapping, Optional, Tuple

from tidepool.utctime import parse_utc

ATTACHED_MARK = "!"
LEGEND = (
    "! a client is attached: opening that session from tidepool will displace "
    "it (the last attach wins)"
)

_HOME = re.compile(r"/(?:Users|home)/[^/]+(/.*)?")
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_HEADER = ("NAME", "HOST", "WORKSPACE", "AGENTS", "CLIENTS", "STARTED")
# The same as printstate.ACTIVITY_STATES (a test holds them together); not
# imported, so this module stays free of anything but the clock-less basics.
ACTIVITY_STATES = ("waiting", "working", "idle", "ended")
_ACTIVITY_HEADER = "ACTIVITY"


def printable(text: str) -> str:
    return _CTRL.sub(lambda m: "\\x%02x" % ord(m.group(0)), text)


def short_workspace(path: str) -> str:
    m = _HOME.fullmatch(path)
    if m is None:
        return path
    return "~" + (m.group(1) or "")


def _agents(v: Any) -> str:
    if v is None:
        return "unknown"
    if not v:
        return "none"
    return ",".join(v)


def format_clients(v: Any) -> str:
    if v is None:
        return "unknown"
    return f"{v} {ATTACHED_MARK}" if v > 0 else str(v)


def format_started(v: Any, tz: Optional[tzinfo]) -> str:
    if v is None:
        return "unknown"
    moment = parse_utc(v)
    if moment is None:
        return "unknown"
    return moment.astimezone(tz).strftime("%Y-%m-%d %H:%M")


def activity_summary(session: Mapping[str, Any]) -> Optional[str]:
    """The session's activity summary if it is a known state, else None."""
    a = session.get("activity")
    if not isinstance(a, dict):
        return None
    v = a.get("summary")
    return v if isinstance(v, str) and v in ACTIVITY_STATES else None


def format_activity(
    session: Mapping[str, Any],
    generated_at: Optional[str],
    tz: Optional[tzinfo] = None,
) -> str:
    """``waiting since 13:02``: the state and when it began, in local time (D15).
    The local date is added when that is not the day of ``generated_at``; with
    no readable ``generated_at`` the date is always shown. Blank when unknown;
    the state alone when ``since`` is missing or unreadable."""
    summary = activity_summary(session)
    if summary is None:
        return ""
    raw = session["activity"].get("since")
    since = parse_utc(raw) if isinstance(raw, str) else None
    if since is None:
        return summary
    local = since.astimezone(tz)
    day = parse_utc(generated_at) if isinstance(generated_at, str) else None
    if day is not None and day.astimezone(tz).date() == local.date():
        return f"{summary} since {local.strftime('%H:%M')}"
    return f"{summary} since {local.strftime('%Y-%m-%d %H:%M')}"


def _group(s: Mapping[str, Any]) -> Tuple[str, ...]:
    g = s.get("group")
    if not isinstance(g, list):
        return ()
    return tuple(str(x) for x in g)


def _row(s: Mapping[str, Any], tz: Optional[tzinfo]) -> Tuple[str, ...]:
    name = s.get("display_name")
    if not isinstance(name, str):
        name = s["sandbox"]
    return (
        name,
        s["host"],
        short_workspace(s["workspace_path"]),
        _agents(s["agents"]),
        format_clients(s["attached_clients"]),
        format_started(s["started_at"], tz),
    )


def _block_order(
    document: Mapping[str, Any], groups: List[Tuple[str, ...]]
) -> List[Tuple[str, ...]]:
    present = set(groups)
    order: List[Tuple[str, ...]] = []
    for entry in document.get("groups") or []:
        try:
            path = tuple(str(x) for x in entry["path"])
        except (KeyError, TypeError):
            continue
        if path and path in present and path not in order:
            order.append(path)
    extra = [g for g in present if g and g not in order]
    extra.sort(key=lambda g: "/".join(g))
    order.extend(extra)
    if () in present:
        order.append(())
    return order


def render_list(
    document: Mapping[str, Any], tz: Optional[tzinfo] = None
) -> Tuple[str, str]:
    version = document.get("schema_version")
    if version != 1 or isinstance(version, bool):
        raise ValueError(
            f"tidepool document schema_version {version!r}; this tidepool reads 1"
        )
    sessions = document["sessions"]
    if not sessions:
        out = "no running sessions\n"
    else:
        header = _HEADER
        rows_body = [_row(s, tz) for s in sessions]
        if any(activity_summary(s) is not None for s in sessions):
            header = _HEADER + (_ACTIVITY_HEADER,)
            rows_body = [
                r + (format_activity(s, document.get("generated_at"), tz),)
                for r, s in zip(rows_body, sessions)
            ]
        rows = [header] + rows_body
        rows = [tuple(printable(c) for c in r) for r in rows]
        widths = [max(len(r[i]) for r in rows) for i in range(len(header))]

        def line(r: Tuple[str, ...]) -> str:
            return "  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() + "\n"

        groups = [_group(s) for s in sessions]
        if not any(groups):
            out = "".join(line(r) for r in rows)
        else:
            out = line(rows[0])
            for path in _block_order(document, groups):
                out += printable(
                    "[" + "/".join(path) + "]" if path else "[no group]"
                ) + "\n"
                for g, r in zip(groups, rows[1:]):
                    if g == path:
                        out += line(r)
        if any((s["attached_clients"] or 0) > 0 for s in sessions):
            out += "\n" + LEGEND + "\n"
    err: List[str] = []
    for h in document["hosts"]:
        a = h["alias"]
        if h["status"] == "error":
            e = h["error"]
            err.append(f"tidepool: {a}: {e['kind']}: {e['message']}")
            continue
        if h["docker_reachable"] is False:
            err.append(
                f"tidepool: {a}: Docker is not reachable on this host; "
                "its sessions are unknown"
            )
        for u in h["unattachable"]:
            err.append(f"tidepool: {a}: {u['message']}")
        for w in h["warnings"]:
            err.append(f"tidepool: {a}: warning: {w}")
    return out, "".join(printable(line) + "\n" for line in err)


def exit_status(document: Mapping[str, Any]) -> int:
    return 1 if any(h["status"] == "error" for h in document["hosts"]) else 0
