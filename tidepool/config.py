"""Read ``tidepool.conf`` (docs/DESIGN.md 3.2)."""

from __future__ import annotations

import configparser
import math
import os
import re
from dataclasses import dataclass
from typing import Dict, Mapping, Optional, Tuple

from tidepool.groups import (
    DEFAULT_DISPLAY,
    DISPLAY_MODES,
    PROBLEM_CONTROL,
    GroupRule,
    parse_group_path,
    pattern_problem,
)
from tidepool.hosts import DEFAULT_SANDY, Host

DEFAULT_UNGROUPED = "misc"
DEFAULT_TIMEOUT = 10.0
DEFAULT_ACTIVITY_POLL = 30
ACTIVITY_POLL_MIN = 5
ACTIVITY_POLL_MAX = 3600
DEFAULT_MAX_DOCUMENT_MB = 100
MAX_DOCUMENT_MB_MIN = 1
MAX_DOCUMENT_MB_MAX = 1024
MAX_TIMEOUT = 300.0
ALIAS_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*")
_HOST_SECTION = re.compile(r"host[ \t]+(\S+)[ \t]*")
_GROUP_SECTION = re.compile(r"group[ \t]+(\S+)[ \t]*")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

ATTACH_MODES = ("enter", "select")
DEFAULT_ATTACH = "enter"


class ConfigError(Exception):
    def __init__(self, path: str, problem: str) -> None:
        super().__init__(f"{path}: {problem}")
        self.path = path
        self.problem = problem


@dataclass(frozen=True)
class Config:
    path: str
    hosts: Tuple[Host, ...]
    timeout: float
    display_name: str = DEFAULT_DISPLAY
    groups: Tuple[GroupRule, ...] = ()
    parent_profile: Optional[str] = None
    ungrouped_group: str = DEFAULT_UNGROUPED
    activity_poll: int = DEFAULT_ACTIVITY_POLL
    max_document_mb: int = DEFAULT_MAX_DOCUMENT_MB
    attach: str = DEFAULT_ATTACH

    def host(self, alias: str) -> Optional[Host]:
        for h in self.hosts:
            if h.alias == alias:
                return h
        return None


def config_path(cli_value: Optional[str], environ: Mapping[str, str]) -> str:
    if cli_value:
        return cli_value
    if environ.get("TIDEPOOL_CONFIG"):
        return environ["TIDEPOOL_CONFIG"]
    if environ.get("SANDY_HOME"):
        return os.path.join(environ["SANDY_HOME"], "tidepool.conf")
    home = environ.get("HOME") or os.path.expanduser("~")
    return os.path.join(home, ".sandy", "tidepool.conf")


def _universal(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_config(path: str) -> Tuple[Config, bytes]:
    """The parsed file and the exact bytes it was parsed from."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raise ConfigError(
            path,
            "no such file; create it with one [host ALIAS] section per host (see README)",
        )
    except IsADirectoryError:
        raise ConfigError(path, "is a directory, not a file")
    except OSError as e:
        raise ConfigError(path, f"cannot read: {e.strerror}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ConfigError(path, "is not valid UTF-8")
    return parse_config(_universal(text), path), raw


def load_config(path: str) -> Config:
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        raise ConfigError(
            path,
            "no such file; create it with one [host ALIAS] section per host (see README)",
        )
    except IsADirectoryError:
        raise ConfigError(path, "is a directory, not a file")
    except UnicodeDecodeError:
        raise ConfigError(path, "is not valid UTF-8")
    except OSError as e:
        raise ConfigError(path, f"cannot read: {e.strerror}")
    return parse_config(text, path)


def _valid_sandy(value: str) -> bool:
    if value == "" or _CONTROL.search(value) or value.endswith("/"):
        return False
    if value.startswith("/"):
        return True
    return value.startswith("~/") and len(value) > 2


def _alias_ok(alias: str) -> bool:
    return len(alias) <= 253 and ALIAS_RE.fullmatch(alias) is not None


def _parse_ini(text: str, path: str) -> configparser.ConfigParser:
    p = configparser.ConfigParser(interpolation=None)
    try:
        p.read_string(text)
    except configparser.MissingSectionHeaderError as e:
        raise ConfigError(path, f"line {e.lineno}: text before the first [section]")
    except configparser.DuplicateSectionError as e:
        raise ConfigError(path, f"line {e.lineno}: section [{e.section}] appears twice")
    except configparser.DuplicateOptionError as e:
        raise ConfigError(
            path, f"line {e.lineno}: key {e.option} appears twice in [{e.section}]"
        )
    except configparser.ParsingError as e:
        # Older Pythons store repr(line) in e.errors; take the line from the text.
        lineno = e.errors[0][0]
        line = text.splitlines()[lineno - 1]
        raise ConfigError(path, f"line {lineno}: cannot parse {line!r}")
    except configparser.Error as e:
        raise ConfigError(path, f"cannot parse: {' '.join(str(e).split())}")
    return p


def _parse_group(name, text, items, seen, path: str) -> GroupRule:
    gpath = parse_group_path(text)
    if gpath is None:
        raise ConfigError(
            path,
            f"[{name}]: {text!r} is not a valid group name (parts separated by /, "
            "each of letters, digits and _ . + -, not starting with . + or -, "
            "at most 64 characters)",
        )
    if gpath in seen:
        raise ConfigError(path, f"group {'/'.join(gpath)} is configured twice")
    seen.add(gpath)
    for key in items:
        if key != "match":
            raise ConfigError(path, f"[{name}]: unknown key {key}")
    patterns: Tuple[str, ...] = ()
    if "match" in items:
        patterns = tuple(items["match"].split())
        if not patterns:
            raise ConfigError(path, f"[{name}]: match needs at least one pattern")
    for pat in patterns:
        problem = pattern_problem(pat)
        if problem == PROBLEM_CONTROL:
            raise ConfigError(
                path, f"[{name}]: pattern {pat!r} contains a control character"
            )
        if problem is not None:
            raise ConfigError(
                path,
                f"[{name}]: pattern {pat!r} contains / so it must start with / or * "
                "(it is matched against the whole workspace path)",
            )
    return GroupRule(gpath, patterns)


def parse_config(text: str, path: str) -> Config:
    p = _parse_ini(text, path)
    if p.defaults():
        raise ConfigError(
            path,
            "[DEFAULT] is not supported; put keys in [tidepool] or a [host ALIAS] section",
        )
    hosts = []
    seen: Dict[str, str] = {}
    timeout = DEFAULT_TIMEOUT
    display_name = DEFAULT_DISPLAY
    groups = []
    group_seen = set()
    parent_profile = None
    ungrouped_group = None
    activity_poll = DEFAULT_ACTIVITY_POLL
    max_document_mb = DEFAULT_MAX_DOCUMENT_MB
    attach = DEFAULT_ATTACH
    for name in p.sections():
        items = p[name]
        if name == "iterm":
            for key in items:
                if key not in ("parent_profile", "ungrouped_group", "activity_poll", "attach"):
                    raise ConfigError(path, f"[iterm]: unknown key {key}")
            if "parent_profile" in items:
                parent_profile = items["parent_profile"].strip()
                if not parent_profile or _CONTROL.search(parent_profile):
                    raise ConfigError(
                        path,
                        "[iterm]: parent_profile must be the name of an iTerm2 "
                        f"profile, not {items['parent_profile']!r}",
                    )
            if "ungrouped_group" in items:
                raw = items["ungrouped_group"]
                value = raw.strip()
                if parse_group_path(value) is None:
                    raise ConfigError(
                        path,
                        "[iterm]: ungrouped_group must be a group name (parts of "
                        "letters, digits and _ . + -, separated by /), "
                        f"not {value!r}",
                    )
                ungrouped_group = value
            if "activity_poll" in items:
                raw = items["activity_poll"]
                value = raw.strip()
                ok = re.fullmatch(r"[0-9]+", value, re.ASCII) is not None
                n = int(value) if ok else -1
                if not ok or not (n == 0 or ACTIVITY_POLL_MIN <= n <= ACTIVITY_POLL_MAX):
                    raise ConfigError(
                        path,
                        "[iterm]: activity_poll must be 0 (off) or a whole number "
                        f"of seconds from {ACTIVITY_POLL_MIN} to "
                        f"{ACTIVITY_POLL_MAX}, not {raw!r}",
                    )
                activity_poll = n
            if "attach" in items:
                raw = items["attach"]
                if raw not in ATTACH_MODES:
                    raise ConfigError(
                        path,
                        "[iterm]: attach must be enter or select, "
                        f"not {raw!r}",
                    )
                attach = raw
            continue
        if name == "open":
            for key in items:
                if key != "max_document_mb":
                    raise ConfigError(path, f"[open]: unknown key {key}")
            if "max_document_mb" in items:
                raw = items["max_document_mb"]
                value = raw.strip()
                ok = re.fullmatch(r"[0-9]+", value, re.ASCII) is not None
                n = int(value) if ok else -1
                if not ok or not (MAX_DOCUMENT_MB_MIN <= n <= MAX_DOCUMENT_MB_MAX):
                    raise ConfigError(
                        path,
                        "[open]: max_document_mb must be a whole number of "
                        f"megabytes from {MAX_DOCUMENT_MB_MIN} to "
                        f"{MAX_DOCUMENT_MB_MAX}, not {raw!r}",
                    )
                max_document_mb = n
            continue
        if name == "tidepool":
            for key in items:
                if key not in ("timeout", "display_name"):
                    raise ConfigError(path, f"[tidepool]: unknown key {key}")
            if "timeout" in items:
                raw = items["timeout"]
                try:
                    t = float(raw)
                except ValueError:
                    t = float("nan")
                if not math.isfinite(t) or not (0 < t <= MAX_TIMEOUT):
                    raise ConfigError(
                        path,
                        "[tidepool]: timeout must be a number of seconds greater "
                        f"than 0 and at most 300, not {raw!r}",
                    )
                timeout = t
            if "display_name" in items:
                display_name = items["display_name"]
                if display_name not in DISPLAY_MODES:
                    raise ConfigError(
                        path,
                        "[tidepool]: display_name must be workspace or slug, "
                        f"not {display_name!r}",
                    )
            continue
        gm = _GROUP_SECTION.fullmatch(name)
        if gm is not None or (name.strip() == "group" and name.startswith("group")):
            if gm is None:
                raise ConfigError(
                    path, f"section [{name}] needs a group name: [group NAME]"
                )
            groups.append(_parse_group(name, gm.group(1), items, group_seen, path))
            continue
        m = _HOST_SECTION.fullmatch(name)
        if m is None:
            if name.strip() == "host" and name.startswith("host"):
                raise ConfigError(
                    path, f"section [{name}] needs an alias: [host ALIAS]"
                )
            raise ConfigError(path, f"unknown section [{name}]")
        alias = m.group(1)
        if not _alias_ok(alias):
            raise ConfigError(
                path,
                f"[{name}]: {alias!r} is not a valid host alias (letters, digits, "
                "and _ . @ -, not starting with - or .)",
            )
        if alias in seen:
            raise ConfigError(path, f"host {alias} is configured twice")
        for key in items:
            if key not in ("local", "sandy"):
                raise ConfigError(path, f"[{name}]: unknown key {key}")
        local = False
        if "local" in items:
            try:
                local = items.getboolean("local")
            except ValueError:
                raise ConfigError(
                    path, f"[{name}]: local must be yes or no, not {items['local']!r}"
                )
        sandy = DEFAULT_SANDY
        if "sandy" in items:
            sandy = items["sandy"]
            if not _valid_sandy(sandy):
                raise ConfigError(
                    path,
                    f"[{name}]: sandy must be a full path (absolute, or starting "
                    f"~/), not {sandy!r}",
                )
        seen[alias] = name
        hosts.append(Host(alias, local=local, sandy=sandy))
    locals_ = [h.alias for h in hosts if h.local]
    if len(locals_) > 1:
        raise ConfigError(
            path, f"only one host can be local; {locals_[0]} and {locals_[1]} both are"
        )
    if not hosts:
        raise ConfigError(path, "no hosts configured; add a [host ALIAS] section")
    effective = ungrouped_group if ungrouped_group is not None else DEFAULT_UNGROUPED
    clash = parse_group_path(effective)
    for g in groups:
        if g.path == clash:
            if ungrouped_group is None:
                raise ConfigError(
                    path,
                    f"[group {effective}]: {effective} is also the iTerm2 tab group "
                    "for ungrouped sessions (the default of [iterm] "
                    "ungrouped_group); rename the group, or set ungrouped_group "
                    "to another name",
                )
            raise ConfigError(
                path,
                f"[group {effective}]: {effective} is also the iTerm2 tab group "
                f"for ungrouped sessions ([iterm] ungrouped_group = {effective}); "
                "rename one of them",
            )
    return Config(
        path=path,
        hosts=tuple(hosts),
        timeout=timeout,
        display_name=display_name,
        groups=tuple(groups),
        parent_profile=parent_profile,
        ungrouped_group=effective,
        activity_poll=activity_poll,
        max_document_mb=max_document_mb,
        attach=attach,
    )
