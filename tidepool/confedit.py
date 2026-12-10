"""Place a started workspace in a group by adding one ``match`` line to
``tidepool.conf`` (docs/DESIGN.md 3.8).

The text edit and its verification are pure. ``place_in_group`` locks the file,
re-reads it, re-plans, verifies and replaces it atomically.
"""

from __future__ import annotations

import configparser
import fcntl
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Dict, List, Optional, Sequence, Tuple

from tidepool.config import _GROUP_SECTION, ConfigError, _universal, parse_config, read_config
from tidepool.groups import (
    GroupRule,
    basename,
    match_group,
    normalise_path,
    parse_group_path,
)
from tidepool.listing import printable

ADD = "add"
ALREADY = "already"
EARLIER = "earlier"
GLOB = "glob"

_LINE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")


@dataclass(frozen=True)
class Placement:
    kind: str
    group: Tuple[str, ...]
    pattern: Optional[str] = None
    claimer: Optional[Tuple[str, ...]] = None


class EditError(Exception):
    pass


def workspace_pattern(workspace: str) -> Optional[str]:
    norm = normalise_path(workspace)
    if any(c in norm for c in "*?["):
        return None
    return "".join("?" if c.isspace() else c for c in norm)


def _first_match(rules: Sequence[GroupRule], workspace: str) -> Optional[int]:
    norm = normalise_path(workspace)
    base = basename(workspace)
    for i, rule in enumerate(rules):
        for pattern in rule.patterns:
            subject = norm if "/" in pattern else base
            if fnmatchcase(subject, pattern):
                return i
    return None


def plan_placement(rules: Sequence[GroupRule], group: Tuple[str, ...],
                   workspace: str) -> Placement:
    w = normalise_path(workspace)
    i = next(n for n, r in enumerate(rules) if r.path == group)
    j = _first_match(rules, w)
    if j is not None and j < i:
        return Placement(EARLIER, group, claimer=rules[j].path)
    if j == i:
        return Placement(ALREADY, group)
    pattern = workspace_pattern(w)
    if pattern is None:
        return Placement(GLOB, group)
    return Placement(ADD, group, pattern=pattern)


def placement_message(p: Placement, workspace: str, config_path: str) -> str:
    g = printable("/".join(p.group))
    c = printable(config_path)
    w = printable(workspace)
    if p.kind == ADD:
        return "tidepool: added %s to the match of [group %s] in %s" % (
            printable(p.pattern or ""), g, c)
    if p.kind == ALREADY:
        return "tidepool: %s is already in group %s; %s not changed" % (w, g, c)
    if p.kind == EARLIER:
        e = printable("/".join(p.claimer or ()))
        return (
            "tidepool: group %s comes before group %s in %s and matches %s, so the "
            "session would stay in %s; %s not changed (move [group %s] above "
            "[group %s], or choose %s)" % (e, g, c, w, e, c, g, e, e))
    return (
        "tidepool: %s contains * ? or [, which a match pattern would read as "
        "wildcards; %s not changed (add a pattern for it to [group %s] by hand)"
        % (w, c, g))


def _split(text: str) -> List[str]:
    return _LINE.findall(text)


def _content(line: str) -> str:
    return line.rstrip("\r\n")


def _terminator(line: str) -> str:
    return line[len(_content(line)):]


def _indent(line: str) -> str:
    c = _content(line)
    return c[: len(c) - len(c.lstrip())]


def add_match_line(text: str, group: Tuple[str, ...], pattern: str) -> str:
    lines = _split(text)
    cp = configparser.ConfigParser(interpolation=None)
    sect, opt = cp.SECTCRE, cp.OPTCRE
    header = None        # index of the target section's header line
    in_target = False
    optname = None
    indent_level = 0
    key_line = None
    last = None          # last line of the target's match value
    for n, line in enumerate(lines):
        stripped = _content(line).strip()
        if stripped == "" or stripped.startswith(("#", ";")):
            continue
        cur = len(_content(line)) - len(_content(line).lstrip())
        if optname is not None and cur > indent_level:
            if in_target and optname == "match":
                last = n
            continue
        indent_level = cur
        mo = sect.match(stripped)
        if mo is not None:
            optname = None
            name = mo.group("header")
            gm = _GROUP_SECTION.fullmatch(name)
            in_target = (
                header is None and gm is not None
                and parse_group_path(gm.group(1)) == tuple(group)
            )
            if in_target:
                header = n
            continue
        mo = opt.match(stripped)
        if mo is None:
            optname = None
            continue
        optname = cp.optionxform(mo.group("option").rstrip())
        if in_target and optname == "match":
            key_line = n
            last = n
    if header is None:
        raise EditError("no [group %s] section found" % "/".join(group))
    if last is not None:
        at = last
        if last == key_line:
            indent = _indent(lines[key_line]) + " " * 8
        else:
            indent = _indent(lines[last])
        new = indent + pattern
    else:
        at = header
        new = "match = " + pattern
    term = _terminator(lines[at])
    if term == "":
        lines[at] = lines[at] + "\n"
        term = "\n"
    lines.insert(at + 1, new + term)
    return "".join(lines)


def edit_problem(old_text: str, new_text: str, group: Tuple[str, ...], pattern: str,
                 workspace: str, path: str) -> Optional[str]:
    try:
        old = parse_config(_universal(old_text), path)
    except ConfigError as e:
        return "the file does not load: %s" % e.problem
    try:
        new = parse_config(_universal(new_text), path)
    except ConfigError as e:
        return "the edited file does not load: %s" % e.problem
    for field in ("path", "hosts", "timeout", "display_name", "parent_profile",
                  "ungrouped_group"):
        if getattr(old, field) != getattr(new, field):
            return "the edit changed %s" % field
    if [r.path for r in old.groups] != [r.path for r in new.groups]:
        return "the edit changed the groups"
    for a, b in zip(old.groups, new.groups):
        want = a.patterns + (pattern,) if a.path == tuple(group) else a.patterns
        if b.patterns != want:
            return "the edit changed the patterns of group %s" % "/".join(a.path)
    if match_group(new.groups, workspace) != tuple(group):
        return "the workspace would not be in group %s" % "/".join(group)
    return None


def replace_file(path: str, data: bytes, mode: int) -> None:
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(
        prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _lock(real: str) -> int:
    while True:
        fd = os.open(real, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            a, b = os.fstat(fd), os.stat(real)
            if (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino):
                return fd
        except BaseException:
            os.close(fd)
            raise
        os.close(fd)


def place_in_group(config_path: str, group: Tuple[str, ...],
                   workspace: str) -> Tuple[bool, str]:
    c = printable(config_path)
    g = printable("/".join(group))
    fd = None
    try:
        real = os.path.realpath(config_path)
        fd = _lock(real)
        with os.fdopen(os.dup(fd), "rb") as f:
            raw = f.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return False, "tidepool: %s: is not valid UTF-8; not changed" % c
        try:
            config = parse_config(_universal(text), config_path)
        except ConfigError as e:
            return False, "tidepool: %s; not changed" % printable(str(e))
        if group not in [r.path for r in config.groups]:
            return False, "tidepool: %s has no group %s now; not changed" % (c, g)
        plan = plan_placement(config.groups, group, workspace)
        if plan.kind != ADD:
            return False, placement_message(plan, workspace, config_path)
        pattern = plan.pattern or ""
        unsafe = (
            "tidepool: could not add %s to [group %s] safely; %s not changed "
            "(add it to the match by hand)" % (printable(pattern), g, c))
        try:
            new_text = add_match_line(text, group, pattern)
        except EditError:
            return False, unsafe
        if edit_problem(text, new_text, group, pattern, workspace, config_path):
            return False, unsafe
        replace_file(real, new_text.encode("utf-8"), stat.S_IMODE(os.stat(real).st_mode))
        return True, placement_message(plan, workspace, config_path)
    except OSError as e:
        return False, "tidepool: cannot write %s: %s; not changed" % (
            c, printable(e.strerror or str(e)))
    finally:
        if fd is not None:
            os.close(fd)


BACKUP_SUFFIX = ".bak"


@dataclass(frozen=True)
class GroupEdit:
    path: Tuple[str, ...]
    patterns: Tuple[str, ...]
    workspaces: Tuple[str, ...]
    new: bool


@dataclass(frozen=True)
class Change:
    edits: Tuple[GroupEdit, ...]


def section_lines(path: Tuple[str, ...], patterns: Sequence[str]) -> List[str]:
    lines = ["[group %s]" % "/".join(path)]
    for i, p in enumerate(patterns):
        lines.append(("match = " if i == 0 else " " * 8) + p)
    return lines


def apply_change(text: str, change: Change) -> str:
    for e in change.edits:
        if not e.new:
            for pattern in e.patterns:
                text = add_match_line(text, e.path, pattern)
    news = [e for e in change.edits if e.new]
    if not news:
        return text
    first = _split(text)
    term = _terminator(first[0]) if first else ""
    term = term or "\n"
    if text and not text.endswith(("\n", "\r")):
        text += term
    for e in news:
        text += term + term.join(section_lines(e.path, e.patterns)) + term
    return text


def change_problem(old_text: str, new_text: str, change: Change,
                   survey_paths: Sequence[str], path: str) -> Optional[str]:
    try:
        old = parse_config(_universal(old_text), path)
    except ConfigError as e:
        return "the file does not load: %s" % e.problem
    try:
        new = parse_config(_universal(new_text), path)
    except ConfigError as e:
        return "the edited file does not load: %s" % e.problem
    for field in ("path", "hosts", "timeout", "display_name", "parent_profile",
                  "ungrouped_group"):
        if getattr(old, field) != getattr(new, field):
            return "the edit changed %s" % field
    n = len(old.groups)
    if [r.path for r in old.groups] != [r.path for r in new.groups[:n]]:
        return "the edit changed the groups"
    added: Dict[Tuple[str, ...], List[str]] = {}
    for e in change.edits:
        if not e.new:
            added.setdefault(e.path, []).extend(e.patterns)
    for a, b in zip(old.groups, new.groups):
        if b.patterns != a.patterns + tuple(added.get(a.path, ())):
            return "the edit changed the patterns of group %s" % "/".join(a.path)
    want = [(e.path, e.patterns) for e in change.edits if e.new]
    got = [(r.path, r.patterns) for r in new.groups[n:]]
    if got != want:
        return "the new groups are not the ones asked for"
    for e in change.edits:
        for w in e.workspaces:
            if match_group(new.groups, w) != e.path:
                return "%s would not be in group %s" % (w, "/".join(e.path))
    for w in survey_paths:
        if match_group(new.groups, w) != match_group(old.groups, w):
            if not any(w in e.workspaces for e in change.edits):
                return "the edit would move %s to another group" % w
    return None


def write_change(config_path: str, original: bytes, change: Change,
                 survey_paths: Sequence[str]) -> Tuple[int, str]:
    c = printable(config_path)
    fd = None
    failed = config_path
    restore = None
    real = config_path
    mode = 0o600
    try:
        real = os.path.realpath(config_path)
        failed = real
        fd = _lock(real)
        with os.fdopen(os.dup(fd), "rb") as f:
            raw = f.read()
        if raw != original:
            return 1, (
                "tidepool: %s changed while the assistant ran; not changed "
                "(run tidepool groups --assist again)" % c)
        try:
            old_text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return 1, "tidepool: %s: is not valid UTF-8; not changed" % c
        try:
            new_text = apply_change(old_text, change)
        except EditError as e:
            return 1, ("tidepool: could not make the change safely (%s); %s not "
                       "changed" % (printable(str(e)), c))
        problem = change_problem(old_text, new_text, change, survey_paths,
                                 config_path)
        if problem:
            return 1, ("tidepool: could not make the change safely (%s); %s not "
                       "changed" % (printable(problem), c))
        mode = stat.S_IMODE(os.stat(real).st_mode)
        failed = config_path + BACKUP_SUFFIX
        replace_file(config_path + BACKUP_SUFFIX, original, mode)
        failed = real
        restore = original
        replace_file(real, new_text.encode("utf-8"), mode)
        problem = None
        try:
            loaded, _ = read_config(config_path)
        except ConfigError as e:
            problem = printable(str(e))
        else:
            for e in change.edits:
                for w in e.workspaces:
                    if match_group(loaded.groups, w) != e.path:
                        problem = "after writing, %s would not be in group %s" % (
                            printable(w), printable("/".join(e.path)))
                        break
                if problem:
                    break
        if problem:
            replace_file(real, original, mode)
            restore = None
            return 1, "tidepool: %s; %s restored to its previous text" % (problem, c)
        restore = None
        return 0, (
            "tidepool: wrote %s (the previous text is in %s%s); run tidepool "
            "iterm, or press the refresh key, to see the new groups"
            % (c, c, BACKUP_SUFFIX))
    except OSError as e:
        extra = ""
        if restore is not None:
            try:
                replace_file(real, restore, mode)
            except OSError:
                extra = " (restoring the previous text failed too)"
        return 1, "tidepool: cannot write %s: %s; %s not changed%s" % (
            printable(failed), printable(e.strerror or str(e)), c, extra)
    finally:
        if fd is not None:
            os.close(fd)
