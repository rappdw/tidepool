"""Render the tidepool document as iTerm2 Dynamic Profiles and a tab layout.

Pure: no I/O, no clock. The formats are ``docs/DESIGN.md`` 3.5. Reads only the
document (D9): no config, no group rules.
"""

from __future__ import annotations

import json
import re
import shlex
import uuid
from dataclasses import dataclass
from datetime import tzinfo
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from tidepool.listing import format_started, printable

GUID_PREFIX = "tidepool-"
GUID_NAMESPACE = uuid.UUID("e5b72144-44c6-4314-9d14-97598ec97db8")
LAYOUT_VERSION = 1
TAG_ROOT = "tidepool"
UNGROUPED_TAG = "tidepool/no group"
ATTACHED_SUFFIX = " (attached)"
PALETTE = (
    (0, 122, 255), (175, 82, 222), (52, 199, 89), (255, 149, 0),
    (255, 45, 85), (90, 200, 250), (255, 204, 0), (88, 86, 214),
)

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def profile_guid(host: str, sandbox: str) -> str:
    return GUID_PREFIX + str(uuid.uuid5(GUID_NAMESPACE, host + "\0" + sandbox))


def interp_escape(text: str) -> str:
    return text.replace("\\", "\\\\")


def _name(session: Mapping[str, Any]) -> str:
    name = session.get("display_name")
    return name if isinstance(name, str) else session["sandbox"]


def attach_argv(
    tidepool_command: Sequence[str],
    session: Mapping[str, Any],
    config_path: Optional[str] = None,
) -> List[str]:
    argv = list(tidepool_command) + ["attach"]
    if config_path:
        argv.append("--config=" + config_path)
    argv += ["--placeholder", "--name=" + _name(session)]
    started = session.get("started_at")
    if started is not None:
        argv.append("--started-at=" + started)
    clients = session.get("attached_clients")
    if clients is not None:
        argv.append("--attached-clients=" + str(clients))
    argv += ["--", session["host"], session["workspace_path"]]
    return argv


def command_line(argv: Sequence[str]) -> str:
    return interp_escape(" ".join(shlex.quote(a) for a in argv))


@dataclass(frozen=True)
class Rendered:
    profiles: Dict[str, Any]
    layout: Dict[str, Any]
    skipped: List[str]


def _group(s: Mapping[str, Any]) -> Tuple[str, ...]:
    g = s.get("group")
    if not isinstance(g, list):
        return ()
    return tuple(str(x) for x in g)


def _document_groups(document: Mapping[str, Any]) -> List[Tuple[str, ...]]:
    out: List[Tuple[str, ...]] = []
    for entry in document.get("groups") or []:
        try:
            path = tuple(str(x) for x in entry["path"])
        except (KeyError, TypeError):
            continue
        if path and path not in out:
            out.append(path)
    return out


def _tab_color(rgb: Tuple[int, int, int]) -> Dict[str, Any]:
    r, g, b = rgb
    return {
        "Red Component": round(r / 255, 4),
        "Green Component": round(g / 255, 4),
        "Blue Component": round(b / 255, 4),
        "Alpha Component": 1,
        "Color Space": "sRGB",
    }


def refresh_argv(
    tidepool_command: Sequence[str],
    *,
    config_path: Optional[str] = None,
    display_name: Optional[str] = None,
    profiles_dir: Optional[str] = None,
    state_dir: Optional[str] = None,
    tidepool_command_text: Optional[str] = None,
) -> List[str]:
    """The command that repeats a `tidepool iterm` run (layout `refresh_argv`)."""
    argv = list(tidepool_command) + ["iterm"]
    if config_path:
        argv.append("--config=" + config_path)
    if display_name:
        argv.append("--display-name=" + display_name)
    if profiles_dir:
        argv.append("--profiles-dir=" + profiles_dir)
    if state_dir:
        argv.append("--state-dir=" + state_dir)
    if tidepool_command_text is not None:
        argv.append("--tidepool-command=" + tidepool_command_text)
    return argv


def render_iterm(
    document: Mapping[str, Any],
    *,
    tidepool_command: Sequence[str],
    config_path: Optional[str] = None,
    tz: Optional[tzinfo] = None,
    refresh_argv: Optional[Sequence[str]] = None,
) -> Rendered:
    version = document.get("schema_version")
    if version != 1 or isinstance(version, bool):
        raise ValueError(
            f"tidepool document schema_version {version!r}; this tidepool reads 1"
        )
    sessions = list(document["sessions"])
    groups = [_group(s) for s in sessions]
    present = set(groups)
    declared = _document_groups(document)
    order: List[Tuple[str, ...]] = [g for g in declared if g in present]
    extra = sorted(
        {g for g in present if g and g not in declared}, key=lambda g: "/".join(g)
    )
    order += extra
    tops: List[str] = []
    for g in declared + extra:
        if g[0] not in tops:
            tops.append(g[0])

    def color(path: Tuple[str, ...]) -> Tuple[int, int, int]:
        return PALETTE[tops.index(path[0]) % len(PALETTE)]

    profiles: List[Dict[str, Any]] = []
    tabs: List[Dict[str, Any]] = []
    skipped: List[str] = []
    used = set()
    blocks = [(p, [s for s, g in zip(sessions, groups) if g == p]) for p in order]
    blocks.append(((), [s for s, g in zip(sessions, groups) if not g]))
    for path, members in blocks:
        for s in members:
            host, sandbox = s["host"], s["sandbox"]
            argv = attach_argv(tidepool_command, s, config_path)
            if any(_CONTROL.search(a) for a in argv) or "$$" in command_line(argv):
                skipped.append(
                    f"{printable(host)}: {printable(sandbox)}: workspace "
                    f"{printable(s['workspace_path'])} cannot be put in an "
                    "iTerm2 command; no profile written"
                )
                continue
            clients = s.get("attached_clients") or 0
            name = printable(_name(s)) + (ATTACHED_SUFFIX if clients > 0 else "")
            lines = ["/".join(path) if path else "no group"]
            lines.append(f"{host}, started {format_started(s.get('started_at'), tz)}")
            if clients > 0:
                lines.append(f"! {clients} attached: opening displaces it")
            profile: Dict[str, Any] = {
                "Name": interp_escape(name),
                "Guid": profile_guid(host, sandbox),
                "Tags": [TAG_ROOT + "/" + "/".join(path)] if path else [UNGROUPED_TAG],
                "Badge Text": interp_escape("\n".join(printable(x) for x in lines)),
                "Custom Command": "Yes",
                "Command": command_line(argv),
            }
            if path:
                profile["Use Tab Color"] = True
                profile["Tab Color"] = _tab_color(color(path))
                used.add(path)
            profiles.append(profile)
            tabs.append(
                {
                    "guid": profile["Guid"],
                    "profile": profile["Name"],
                    "group": "/".join(path) or None,
                    "host": host,
                    "sandbox": sandbox,
                }
            )
    layout = {
        "layout_version": LAYOUT_VERSION,
        "generated_at": document["generated_at"],
        "guid_prefix": GUID_PREFIX,
        "groups": [
            {
                "name": "/".join(p),
                "path": list(p),
                "color": dict(zip("rgb", color(p))),
            }
            for p in order
            if p in used
        ],
        "tabs": tabs,
    }
    if refresh_argv is not None:
        layout["refresh_argv"] = list(refresh_argv)
    return Rendered({"Profiles": profiles}, layout, skipped)


def dumps_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
