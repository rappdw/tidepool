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
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from tidepool.containerpath import container_path_problem
from tidepool.listing import activity_summary, printable

GUID_PREFIX = "tidepool-"
GUID_NAMESPACE = uuid.UUID("e5b72144-44c6-4314-9d14-97598ec97db8")
LAYOUT_VERSION = 1
TAG_ROOT = "tidepool"
UNGROUPED_TAG = "tidepool/no group"
ATTACHED_SUFFIX = " (attached)"
ACTIVITY_SEPARATOR = " \u00b7 "
PALETTE = (
    (0, 122, 255), (175, 82, 222), (52, 199, 89), (255, 149, 0),
    (255, 45, 85), (90, 200, 250), (255, 204, 0), (88, 86, 214),
)

UNGROUPED_COLOR = (142, 142, 147)     # neutral grey; not in PALETTE

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


TAB_COLOR_SUFFIXES = ("", " (Light)", " (Dark)")


def profile_guid(host: str, sandbox: str) -> str:
    return GUID_PREFIX + str(uuid.uuid5(GUID_NAMESPACE, host + "\0" + sandbox))


def interp_escape(text: str) -> str:
    return text.replace("\\", "\\\\")


def _name(session: Mapping[str, Any]) -> str:
    name = session.get("display_name")
    return name if isinstance(name, str) else session["sandbox"]


def tab_title(session: Mapping[str, Any]) -> str:
    """``HOST:NAME``: the display name, without the `` @ HOST`` it may carry."""
    host = session["host"]
    name = re.sub(" @ " + re.escape(host) + r"(?= \[|$)", "", _name(session), count=1)
    return printable(f"{host}:{name}")


def activity_suffix(session: Mapping[str, Any]) -> str:
    """`` · STATE`` for a known activity summary, else nothing."""
    summary = activity_summary(session)
    return "" if summary is None else ACTIVITY_SEPARATOR + summary


def usable_path(path: Optional[str]) -> Optional[str]:
    """``path`` if it can go in a profile's command, else None."""
    if not path or _CONTROL.search(path) or "$$" in path:
        return None
    return path


def usable_container_path(session: Mapping[str, Any]) -> Optional[str]:
    """The session's ``container_workspace_path`` when it can go in a profile's
    command (D32), else None: a string sandy's rules accept, whose
    ``--container-path=`` word has no control character, ``$$`` or ``\\1``."""
    value = session.get("container_workspace_path")
    if not isinstance(value, str) or container_path_problem(value) is not None:
        return None
    word = "--container-path=" + value
    if _CONTROL.search(word) or "$$" in word or "\\1" in word:
        return None
    return value


def attach_argv(
    tidepool_command: Sequence[str],
    session: Mapping[str, Any],
    config_path: Optional[str] = None,
    path: Optional[str] = None,
    on_select: bool = False,
) -> List[str]:
    # iTerm2 runs a profile's command with only the system PATH, so a local
    # sandy would not find docker: carry the PATH `tidepool iterm` ran with.
    argv = ["/usr/bin/env", "PATH=" + path] if path else []
    argv += list(tidepool_command) + ["attach"]
    if config_path:
        argv.append("--config=" + config_path)
    argv.append("--placeholder")
    if on_select:
        argv.append("--on-select")
    argv.append("--name=" + _name(session))
    started = session.get("started_at")
    if started is not None:
        argv.append("--started-at=" + started)
    clients = session.get("attached_clients")
    if clients is not None:
        argv.append("--attached-clients=" + str(clients))
    argv += ["--", session["host"], session["workspace_path"]]
    return argv


def open_argv(
    tidepool_command: Sequence[str],
    session: Mapping[str, Any],
    config_path: Optional[str] = None,
    path: Optional[str] = None,
) -> List[str]:
    """``tidepool open`` for this session, less the clicked text (``\\1``)."""
    argv = ["/usr/bin/env", "PATH=" + path] if path else []
    argv += list(tidepool_command) + ["open"]
    if config_path:
        argv.append("--config=" + config_path)
    container_path = usable_container_path(session)
    if container_path is not None:
        argv.append("--container-path=" + container_path)
    return argv + ["--", session["host"], session["workspace_path"]]


def semantic_history(argv: Sequence[str]) -> Dict[str, str]:
    """iTerm2's Semantic History setting: on Cmd-click, run ``argv`` with the
    clicked text added. "raw command" runs for any clicked text, without
    first looking for the file on the Mac, and substitutes it for ``\\1``
    shell-escaped (iTermSemanticHistoryController.m, openPath:)."""
    return {"action": "raw command", "text": command_line(argv) + " \\1"}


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


def start_argv(tidepool_command: Sequence[str],
               config_path: Optional[str] = None) -> List[str]:
    """The command the new-session tab runs (layout `start_argv`)."""
    argv = list(tidepool_command) + ["start"]
    if config_path:
        argv.append("--config=" + config_path)
    return argv


def activity_argv(
    tidepool_command: Sequence[str], config_path: Optional[str] = None
) -> List[str]:
    """The command the iTerm2 script polls (layout `activity_argv`)."""
    argv = list(tidepool_command) + ["list", "--json"]
    if config_path:
        argv.append("--config=" + config_path)
    return argv


def render_iterm(
    document: Mapping[str, Any],
    *,
    tidepool_command: Sequence[str],
    config_path: Optional[str] = None,
    refresh_argv: Optional[Sequence[str]] = None,
    path_env: Optional[str] = None,
    parent_profile: Optional[str] = None,
    start_argv: Optional[Sequence[str]] = None,
    ungrouped_group: Optional[str] = None,
    activity_poll: Optional[int] = None,
    activity_argv: Optional[Sequence[str]] = None,
    attach_mode: Optional[str] = None,
) -> Rendered:
    if attach_mode not in (None, "enter", "select"):
        raise ValueError(f"attach_mode {attach_mode!r}; expected enter or select")
    on_select = attach_mode == "select"
    path_env = usable_path(path_env)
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
            argv = attach_argv(
                tidepool_command, s, config_path, path_env, on_select=on_select
            )
            oargv = open_argv(tidepool_command, s, config_path, path_env)
            if any(
                _CONTROL.search(a) or "$$" in a or "\\1" in a
                for a in argv + oargv
            ):
                skipped.append(
                    f"{printable(host)}: {printable(sandbox)}: workspace "
                    f"{printable(s['workspace_path'])} cannot be put in an "
                    "iTerm2 command; no profile written"
                )
                continue
            clients = s.get("attached_clients") or 0
            name = (
                printable(_name(s))
                + (ATTACHED_SUFFIX if clients > 0 else "")
                + activity_suffix(s)
            )
            title = tab_title(s)
            profile: Dict[str, Any] = {
                "Name": interp_escape(name),
                "Guid": profile_guid(host, sandbox),
                "Tags": [TAG_ROOT + "/" + "/".join(path)] if path else [UNGROUPED_TAG],
                # No badge: an empty one overrides any badge the parent has.
                "Badge Text": "",
                # Set as the tab's title override when the tab opens, so the
                # shell and tmux cannot replace it (iTerm2 PseudoTerminal.m).
                "Use Custom Tab Title": True,
                "Custom Tab Title": interp_escape(title + activity_suffix(s)),
                "Custom Command": "Yes",
                "Command": command_line(argv),
                "Semantic History": semantic_history(oargv),
            }
            if parent_profile:
                # Everything not set here comes from this profile instead of
                # iTerm2's default profile (Dynamic Profiles documentation).
                profile["Dynamic Profile Parent Name"] = parent_profile
            if path:
                # Every form of the key: a mode-less colour key alone makes
                # iTerm2 turn off the parent's separate light/dark colours
                # (iTermDynamicProfileManager.m), which shows light colours.
                rgb = _tab_color(color(path))
                for suffix in TAB_COLOR_SUFFIXES:
                    profile["Use Tab Color" + suffix] = True
                for suffix in TAB_COLOR_SUFFIXES:
                    profile["Tab Color" + suffix] = dict(rgb)
                used.add(path)
            profiles.append(profile)
            tabs.append(
                {
                    "guid": profile["Guid"],
                    "profile": profile["Name"],
                    "group": "/".join(path) or None,
                    "host": host,
                    "sandbox": sandbox,
                    "title": interp_escape(title),
                }
            )
    misc_used = False
    if ungrouped_group is not None:
        if any("/".join(p) == ungrouped_group for p in order if p in used):
            raise ValueError(
                f"ungrouped_group {ungrouped_group!r} is also the name of a group")
        for t in tabs:
            if t["group"] is None:
                t["group"] = ungrouped_group
                misc_used = True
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
        ] + (
            [{"name": ungrouped_group, "path": [],
              "color": dict(zip("rgb", UNGROUPED_COLOR))}]
            if misc_used else []
        ),
        "tabs": tabs,
    }
    if path_env is not None:
        layout["path"] = path_env
    if parent_profile:
        layout["parent_profile"] = parent_profile
    if start_argv is not None:
        layout["start_argv"] = list(start_argv)
    if activity_poll is not None:
        layout["activity_poll"] = activity_poll
    if activity_argv is not None:
        layout["activity_argv"] = list(activity_argv)
    if refresh_argv is not None:
        layout["refresh_argv"] = list(refresh_argv)
    return Rendered({"Profiles": profiles}, layout, skipped)


def dumps_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
