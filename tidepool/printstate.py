"""Parse one host's ``sandy --print-state light`` output (schema 4).

Pure: bytes in, a ``HostState`` out, or a ``PrintStateError``. No I/O.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from tidepool.containerpath import container_path_problem

SUPPORTED_SCHEMA_VERSION = 4
ACTIVITY_STATES = ("waiting", "working", "idle", "ended")
HEAD_LIMIT = 64  # bytes of raw output kept in a not-JSON error

NO_SANDBOX_ENTRY = "no-sandbox-entry"
WORKSPACE_UNKNOWN = "workspace-unknown"
DUPLICATE_SESSION = "duplicate-session"


@dataclass(frozen=True)
class AgentActivity:
    """One agent session's entry in ``activity.sessions`` (rappdw/sandy#685)."""

    agent: Optional[str]
    session_id: Optional[str]
    session_name: Optional[str]
    state: Optional[str]
    since: Optional[str]
    last_event_ts: Optional[str]
    subagents_active: Optional[int]
    detail: Optional[str]


@dataclass(frozen=True)
class Activity:
    """What a session's agents are doing, as sandy reports it."""

    summary: Optional[str]
    since: Optional[str]
    sessions: Optional[Tuple[AgentActivity, ...]]


@dataclass(frozen=True)
class Session:
    """A running daemon session that can be attached by workspace path."""

    sandbox: str
    container: Optional[str]
    workspace_path: str
    workspace_exists: Optional[bool]
    agents: Optional[Tuple[str, ...]]
    attached_clients: Optional[int]
    started_at: Optional[str]
    updated_at: Optional[str]
    last_used_at: Optional[str]
    activity: Optional[Activity] = None
    activity_problem: Optional[str] = None  # why a present activity was not understood
    container_workspace_path: Optional[str] = None
    container_workspace_problem: Optional[str] = None  # why a present value was refused


@dataclass(frozen=True)
class Unattachable:
    """A running daemon session tidepool cannot attach to, and why."""

    sandbox: str
    container: Optional[str]
    reason: str
    message: str
    attached_clients: Optional[int]
    started_at: Optional[str]
    updated_at: Optional[str]


@dataclass(frozen=True)
class Sandbox:
    """One ``sandboxes[]`` entry, running or not. A badly typed field becomes
    None and sets ``problem``; it is never an error (docs/DESIGN.md 3.9)."""

    name: str
    workspace_path: Optional[str]
    workspace_exists: Optional[bool]
    last_used_at: Optional[str]
    problem: Optional[str] = None


@dataclass(frozen=True)
class HostState:
    schema_version: int
    host_id: Optional[str]
    host_id_source: Optional[str]
    docker_reachable: bool
    sessions: Tuple[Session, ...]
    unattachable: Tuple[Unattachable, ...]
    sandboxes: Tuple[Sandbox, ...] = field(default=(), compare=False)


class PrintStateError(Exception):
    kind = ""
    message = ""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotJSONError(PrintStateError):
    kind = "not-json"

    def __init__(self, raw: bytes, detail: str) -> None:
        self.received_bytes = len(raw)
        self.head = escape_head(raw)
        self.detail = detail
        super().__init__(
            f"output is not a single JSON document ({detail}); "
            f"received {self.received_bytes} bytes, starting: {self.head}"
        )


class UnsupportedSchemaError(PrintStateError):
    kind = "unsupported-schema"

    def __init__(self, received: object, present: bool) -> None:
        self.received = received if present else None
        self.supported = SUPPORTED_SCHEMA_VERSION
        shown = json.dumps(received) if present else None
        what = f"schema_version {shown}" if present else "no schema_version"
        super().__init__(
            f"sandy --print-state reported {what}; "
            f"tidepool supports schema_version {SUPPORTED_SCHEMA_VERSION}"
        )


class ShapeError(PrintStateError):
    kind = "bad-shape"

    def __init__(self, path: str, problem: str) -> None:
        self.path = path
        super().__init__(f"{path}: {problem}")


def escape_head(raw: bytes, limit: int = HEAD_LIMIT) -> str:
    """Printable-ASCII rendering of the first ``limit`` bytes of ``raw``."""
    simple = {0x5C: "\\\\", 0x0A: "\\n", 0x0D: "\\r", 0x09: "\\t"}
    out = []
    for b in raw[:limit]:
        if b in simple:
            out.append(simple[b])
        elif 0x20 <= b <= 0x7E:
            out.append(chr(b))
        else:
            out.append("\\x%02x" % b)
    if len(raw) > limit:
        out.append("...")
    return "".join(out)


def _reject_constant(name: str) -> Any:
    raise ValueError(f"{name} is not JSON")


def _describe(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "a list"
    return "an object"


def _bad(path: str, expected: str, value: object) -> ShapeError:
    return ShapeError(path, f"expected {expected}, got {_describe(value)}")


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _opt_str(obj: Dict[str, Any], key: str, path: str) -> Optional[str]:
    v = obj.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise _bad(_join(path, key), "a string or null", v)
    return v


def _opt_bool(obj: Dict[str, Any], key: str, path: str) -> Optional[bool]:
    v = obj.get(key)
    if v is None:
        return None
    if not isinstance(v, bool):
        raise _bad(_join(path, key), "true, false or null", v)
    return v


def _opt_int(obj: Dict[str, Any], key: str, path: str) -> Optional[int]:
    v = obj.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        raise _bad(_join(path, key), "an integer or null", v)
    return v


def _opt_agents(obj: Dict[str, Any], path: str) -> Optional[Tuple[str, ...]]:
    v = obj.get("agents")
    if v is None:
        return None
    if not isinstance(v, list):
        raise _bad(f"{path}.agents", "a list of strings or null", v)
    for i, a in enumerate(v):
        if not isinstance(a, str):
            raise _bad(f"{path}.agents[{i}]", "a string", a)
    return tuple(v)


def _state(obj: Dict[str, Any], key: str, path: str) -> Optional[str]:
    """A known activity state, None for null or an unknown string."""
    v = obj.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise _bad(_join(path, key), "a string or null", v)
    return v if v in ACTIVITY_STATES else None


def _agent_activity(item: Dict[str, Any], path: str) -> AgentActivity:
    sub = item.get("subagents_active")
    if sub is not None and (
        isinstance(sub, bool) or not isinstance(sub, int) or sub < 0
    ):
        raise _bad(
            _join(path, "subagents_active"), "a non-negative integer or null", sub
        )
    return AgentActivity(
        agent=_opt_str(item, "agent", path),
        session_id=_opt_str(item, "session_id", path),
        session_name=_opt_str(item, "session_name", path),
        state=_state(item, "state", path),
        since=_opt_str(item, "since", path),
        last_event_ts=_opt_str(item, "last_event_ts", path),
        subagents_active=sub,
        detail=_opt_str(item, "detail", path),
    )


def parse_activity(
    container: Dict[str, Any], cpath: str
) -> Tuple[Optional[Activity], Optional[str]]:
    """(activity, None) or (None, problem). Never raises. Unknown values are
    unknown for that item only; a malformed object is a problem."""
    raw = container.get("activity")
    if raw is None:
        return None, None
    path = f"{cpath}.activity"
    try:
        if not isinstance(raw, dict):
            raise _bad(path, "an object or null", raw)
        summary = _state(raw, "summary", path)
        since = _opt_str(raw, "since", path)
        listed = raw.get("sessions")
        items: Optional[Tuple[AgentActivity, ...]] = None
        if listed is not None:
            if not isinstance(listed, list):
                raise _bad(f"{path}.sessions", "a list or null", listed)
            built = []
            for k, item in enumerate(listed):
                ipath = f"{path}.sessions[{k}]"
                if not isinstance(item, dict):
                    raise _bad(ipath, "an object", item)
                built.append(_agent_activity(item, ipath))
            items = tuple(built)
        return Activity(summary, since, items), None
    except ShapeError as e:
        return None, str(e)


def parse_container_path(
    container: Dict[str, Any], cpath: str
) -> Tuple[Optional[str], Optional[str]]:
    """(value, None), (None, None) for null or absent, or (None, problem).
    Never raises."""
    v = container.get("container_workspace_path")
    if v is None:
        return None, None
    path = f"{cpath}.container_workspace_path"
    if not isinstance(v, str):
        return None, f"{path}: expected a string or null, got {_describe(v)}"
    reason = container_path_problem(v)
    if reason is not None:
        return None, f"{path}: {reason}"
    return v, None


def _object_list(doc: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    v = doc.get(key)
    if not isinstance(v, list):
        raise _bad(key, "a list", v)
    for i, item in enumerate(v):
        if not isinstance(item, dict):
            raise _bad(f"{key}[{i}]", "an object", item)
    return v


def _all_sandboxes(sandboxes: List[Dict[str, Any]]) -> Tuple[Sandbox, ...]:
    out: List[Sandbox] = []
    for i, sb in enumerate(sandboxes):
        spath = f"sandboxes[{i}]"
        problem: Optional[str] = None
        wp: Optional[str] = None
        exists: Optional[bool] = None
        used: Optional[str] = None
        try:
            wp = _opt_str(sb, "workspace_path", spath)
            if wp == "":
                wp = None
                raise _bad(f"{spath}.workspace_path", "a non-empty string or null", "")
        except ShapeError as e:
            problem = problem or str(e)
        try:
            exists = _opt_bool(sb, "workspace_exists", spath)
        except ShapeError as e:
            problem = problem or str(e)
        try:
            used = _opt_str(sb, "last_used_at", spath)
        except ShapeError as e:
            problem = problem or str(e)
        out.append(Sandbox(sb["name"], wp, exists, used, problem))
    return tuple(out)


def _load(raw: bytes) -> Any:
    if raw == b"":
        raise NotJSONError(raw, "empty output")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise NotJSONError(raw, "not valid UTF-8") from None
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except RecursionError:
        raise NotJSONError(raw, "nested too deeply") from None
    except ValueError as exc:
        raise NotJSONError(raw, str(exc)) from None


def parse_print_state(raw: bytes) -> HostState:
    doc = _load(raw)
    if not isinstance(doc, dict):
        raise _bad("$", "a JSON object", doc)

    present = "schema_version" in doc
    sv = doc.get("schema_version")
    if (
        not present
        or isinstance(sv, bool)
        or not isinstance(sv, int)
        or sv != SUPPORTED_SCHEMA_VERSION
    ):
        raise UnsupportedSchemaError(sv, present)

    host_id = _opt_str(doc, "host_id", "")
    host_id_source = _opt_str(doc, "host_id_source", "")

    reachable = doc.get("docker_reachable")
    if not isinstance(reachable, bool):
        raise _bad("docker_reachable", "true or false", reachable)

    sandboxes = _object_list(doc, "sandboxes")
    by_name: Dict[str, Dict[str, Any]] = {}
    for i, sb in enumerate(sandboxes):
        name = sb.get("name")
        if not isinstance(name, str) or name == "":
            raise _bad(f"sandboxes[{i}].name", "a non-empty string", name)
        if name in by_name:
            raise ShapeError(f"sandboxes[{i}].name", f"duplicate sandbox name {name}")
        by_name[name] = sb

    containers = doc.get("running_containers")
    if reachable:
        if containers is None:
            raise ShapeError(
                "running_containers",
                "expected a list because docker_reachable is true, got null",
            )
        containers = _object_list(doc, "running_containers")
    else:
        if containers is not None and containers != []:
            raise ShapeError(
                "running_containers",
                "docker_reachable is false but running_containers is not empty",
            )
        return HostState(
            SUPPORTED_SCHEMA_VERSION, host_id, host_id_source, False, (), (),
            _all_sandboxes(sandboxes),
        )

    sessions: List[Session] = []
    unattachable: List[Unattachable] = []
    seen = set()
    for i, c in enumerate(containers):
        cpath = f"running_containers[{i}]"
        daemon = c.get("daemon")
        if not isinstance(daemon, bool):
            raise _bad(f"{cpath}.daemon", "true or false", daemon)
        if not daemon:
            continue
        sandbox = c.get("sandbox")
        if not isinstance(sandbox, str) or sandbox == "":
            raise _bad(f"{cpath}.sandbox", "a non-empty string", sandbox)
        container = _opt_str(c, "name", cpath)
        clients = _opt_int(c, "attached_clients", cpath)
        started = _opt_str(c, "started_at", cpath)
        updated = _opt_str(c, "updated_at", cpath)

        def refuse(reason: str, message: str) -> None:
            unattachable.append(
                Unattachable(
                    sandbox, container, reason, message, clients, started, updated
                )
            )

        if sandbox in seen:
            refuse(
                DUPLICATE_SESSION,
                f"daemon session {sandbox} is listed more than once; "
                "only the first is used",
            )
            continue
        seen.add(sandbox)

        sb = by_name.get(sandbox)
        if sb is None:
            refuse(
                NO_SANDBOX_ENTRY,
                f"daemon session {sandbox} is running but sandy lists no sandbox for it",
            )
            continue
        j = sandboxes.index(sb)
        spath = f"sandboxes[{j}]"
        wp = sb.get("workspace_path")
        if wp is None:
            refuse(
                WORKSPACE_UNKNOWN,
                f"daemon session {sandbox} is running but sandy does not know "
                "its workspace path",
            )
            continue
        if not isinstance(wp, str) or wp == "":
            raise _bad(f"{spath}.workspace_path", "a non-empty string or null", wp)
        activity, activity_problem = parse_activity(c, cpath)
        cwp, cwp_problem = parse_container_path(c, cpath)
        sessions.append(
            Session(
                sandbox=sandbox,
                container=container,
                workspace_path=wp,
                workspace_exists=_opt_bool(sb, "workspace_exists", spath),
                agents=_opt_agents(sb, spath),
                attached_clients=clients,
                started_at=started,
                updated_at=updated,
                last_used_at=_opt_str(sb, "last_used_at", spath),
                activity=activity,
                activity_problem=activity_problem,
                container_workspace_path=cwp,
                container_workspace_problem=cwp_problem,
            )
        )

    return HostState(
        SUPPORTED_SCHEMA_VERSION,
        host_id,
        host_id_source,
        True,
        tuple(sessions),
        tuple(unattachable),
        _all_sandboxes(sandboxes),
    )
