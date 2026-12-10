"""Propose groups for workspaces the configuration does not group yet
(docs/DESIGN.md 3.9).

Pure: no clock, no I/O. Clusters come from the path alone: a shared parent
folder first, then a shared name stem. Each cluster gets the narrowest pattern
that catches exactly its workspaces among all surveyed ones.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import (
    Collection, Dict, List, Optional, Sequence, Set, Tuple,
)

from tidepool.confedit import section_lines, workspace_pattern
from tidepool.groups import (
    GroupRule, basename, group_order, match_group, normalise_path,
)
from tidepool.listing import printable
from tidepool.survey import Survey

FOLDER = "folder"
STEM = "stem"
SPLIT = "split"
UNGROUPED_DEFAULT = "misc"
MIN_STEM = 3
MAX_NAME = 64

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_BAD_KEY_PART = re.compile(r"[\s*?\[\x00-\x1f\x7f]")
_STEM = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True)
class Cluster:
    name: str
    kind: str
    key: str
    workspaces: Tuple[str, ...]
    patterns: Tuple[str, ...]
    notes: Tuple[str, ...]


@dataclass(frozen=True)
class Proposal:
    clusters: Tuple[Cluster, ...]
    ungrouped: Tuple[str, ...]
    unplaceable: Tuple[Tuple[str, str], ...]
    grouped: int


def folder_key(path: str) -> Tuple[str, ...]:
    norm = normalise_path(path)
    parts = [p for p in norm.split("/") if p]
    n = len(parts)
    if n >= 2 and parts[0] in ("home", "Users"):
        h = 2
    elif n >= 1 and parts[0] == "root":
        h = 1
    else:
        h = 0
    parents = parts[h:n - 1] if n else []
    return tuple(parents[-2:])


def _usable(key: Tuple[str, ...]) -> bool:
    return bool(key) and not any(_BAD_KEY_PART.search(p) for p in key)


def stem(base: str) -> Optional[str]:
    m = _STEM.match(base)
    if m is None or len(m.group(0)) < MIN_STEM:
        return None
    return m.group(0)


def _matches(pattern: str, path: str) -> bool:
    subject = path if "/" in pattern else basename(path)
    return fnmatchcase(subject, pattern)


def _wanted(kind: str, key: str) -> str:
    base = key.split("/")[-1] if kind == FOLDER else key
    if kind == SPLIT:
        base = key + "-2"
    name = re.sub(r"[^A-Za-z0-9_.+-]", "-", base).lstrip(".+-")[:MAX_NAME]
    return name or "group"


def wanted_name(kind: str, key: str) -> str:
    return _wanted(kind, key)


def unique_name(wanted: str, taken: Collection[str]) -> str:
    if wanted not in taken:
        return wanted
    n = 2
    while True:
        suffix = "-%d" % n
        name = wanted[:MAX_NAME - len(suffix)] + suffix
        if name not in taken:
            return name
        n += 1


def taken_names(rules: Sequence[GroupRule], ungrouped_group: str) -> Set[str]:
    out = {"/".join(p) for p in group_order(rules)}
    out.add(ungrouped_group)
    return out


def _group_text(rules: Sequence[GroupRule], path: str) -> str:
    real = [r for r in rules if not r.path[0].startswith("\0")]
    g = match_group(real, path)
    return " (in group %s)" % "/".join(g) if g else ""


def cluster_patterns(
    kind: str, key: str, members: Sequence[str], all_paths: Sequence[str],
    rules: Sequence[GroupRule],
) -> Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[Tuple[str, str], ...]]:
    members = sorted(set(members))
    notes: List[str] = []
    dropped: List[Tuple[str, str]] = []
    cands: List[Tuple[Optional[str], List[str]]] = []
    if kind == FOLDER:
        cands.append(("*/" + key + "/*", list(members)))
    else:
        by_base: Dict[str, List[str]] = {}
        for m in members:
            by_base.setdefault(basename(m), []).append(m)
        for b in sorted(by_base):
            if re.search(r"[*?\[]", b) or b.startswith(("#", ";")):
                notes.append(
                    "%s cannot be written as a pattern, so exact paths are used" % b)
                cands.append((None, by_base[b]))
            else:
                cands.append(("".join("?" if c.isspace() else c for c in b),
                              by_base[b]))

    def offenders(pattern: str, own: Collection[str]) -> List[str]:
        return [p for p in all_paths if _matches(pattern, p) and p not in own]

    def exact(ms: Sequence[str]) -> List[Tuple[str, List[str]]]:
        out: List[Tuple[str, List[str]]] = []
        for m in sorted(ms):
            pat = workspace_pattern(m)
            if pat is None:
                dropped.append((m, "contains * ? or [, so no pattern can name it"))
                continue
            bad = offenders(pat, (m,))
            if bad:
                dropped.append((m, "%s would also catch %s" % (pat, bad[0])))
                continue
            out.append((pat, [m]))
        return out

    built: List[Tuple[str, List[str]]] = []
    for pattern, ms in cands:
        if pattern is None:
            built += exact(ms)
            continue
        bad = offenders(pattern, set(ms))
        if not bad:
            built.append((pattern, ms))
            continue
        more = " and %d more" % (len(bad) - 1) if len(bad) > 1 else ""
        notes.append("%s would also catch %s%s%s, so exact paths are used" % (
            pattern, bad[0], _group_text(rules, bad[0]), more))
        built += exact(ms)
    seen: Set[str] = set()
    uniq: List[Tuple[str, List[str]]] = []
    for pat, ms in built:
        if pat not in seen:
            seen.add(pat)
            uniq.append((pat, ms))
    # The final check: the cluster's own rule must be the first to match.
    mine = ("\0cluster",)
    full = list(rules) + [GroupRule(mine, tuple(p for p, _ in uniq))]
    claimed: Set[str] = set()
    for _, ms in uniq:
        for m in ms:
            g = match_group(full, m)
            if g != mine:
                claimed.add(m)
                dropped.append(
                    (m, "group %s comes first and claims it" % "/".join(g)))
    patterns = tuple(p for p, ms in uniq if any(m not in claimed for m in ms))
    return patterns, tuple(notes), tuple(dropped)


def _distinct_bases(paths: Sequence[str]) -> int:
    return len({basename(p) for p in paths})


def propose(paths: Sequence[str], rules: Sequence[GroupRule],
            ungrouped_group: str) -> Proposal:
    all_paths = list(paths)
    grouped = sum(1 for p in all_paths if match_group(rules, p) != ())
    unplaceable: List[Tuple[str, str]] = []
    cands: List[str] = []
    for p in all_paths:
        if match_group(rules, p) != ():
            continue
        if _CONTROL.search(p):
            unplaceable.append(
                (p, "has a control character, so it cannot be written in "
                    "tidepool.conf"))
        else:
            cands.append(p)
    counts = Counter(folder_key(p) for p in all_paths)
    flat = {k for k, c in counts.items() if 2 * c > len(all_paths)}

    raw: List[Tuple[str, str, List[str]]] = []     # kind, key, members
    by_key: Dict[Tuple[str, ...], List[str]] = {}
    for p in cands:
        k = folder_key(p)
        if _usable(k) and k not in flat:
            by_key.setdefault(k, []).append(p)
    in_folder: Set[str] = set()
    folders = []
    for k, ms in by_key.items():
        if _distinct_bases(ms) >= 2:
            folders.append(("*/" + "/".join(k) + "/*", "/".join(k), ms))
            in_folder.update(ms)
    for _pat, key, ms in sorted(folders):
        raw.append((FOLDER, key, ms))
    by_stem: Dict[str, List[str]] = {}
    for p in cands:
        if p in in_folder:
            continue
        s = stem(basename(p))
        if s is not None:
            by_stem.setdefault(s, []).append(p)
    for s in sorted(by_stem):
        if _distinct_bases(by_stem[s]) >= 2:
            raw.append((STEM, s, by_stem[s]))

    built: List[Tuple[str, str, List[str], Tuple[str, ...], Tuple[str, ...]]] = []
    placed: Set[str] = set()
    earlier: List[GroupRule] = []
    for kind, key, ms in raw:
        pats, notes, drops = cluster_patterns(
            kind, key, ms, all_paths, list(rules) + earlier)
        dead = {p for p, _ in drops}
        unplaceable.extend(drops)
        left = sorted(set(ms) - dead)
        if _distinct_bases(left) < 2:
            continue
        earlier.append(GroupRule(("\0%d" % len(earlier),), pats))
        placed.update(left)
        built.append((kind, key, left, pats, notes))
    taken = taken_names(rules, ungrouped_group)
    clusters = []
    for kind, key, left, pats, notes in built:
        name = unique_name(_wanted(kind, key), taken)
        taken.add(name)
        clusters.append(Cluster(name, kind, key, tuple(left), pats, notes))
    dead_all = {p for p, _ in unplaceable}
    ungrouped = tuple(sorted(p for p in cands if p not in placed and p not in dead_all))
    return Proposal(tuple(clusters), ungrouped,
                    tuple(sorted(unplaceable)), grouped)


def _plural(n: int, word: str) -> str:
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def describe(cluster: Cluster) -> str:
    if cluster.kind == FOLDER:
        return "in folder " + cluster.key
    if cluster.kind == STEM:
        return "named %s*" % cluster.key
    return "split from " + cluster.key


def render_suggest(proposal: Proposal, survey: Survey,
                   ungrouped_group: str) -> str:
    hosts = {w.path: w.hosts for w in survey.workspaces}

    def where(path: str) -> str:
        return "(%s)" % ", ".join(hosts.get(path, ()))

    left = len(proposal.ungrouped) + len(proposal.unplaceable)
    out: List[str] = [
        "# tidepool groups --suggest: %s proposed from %s on %s" % (
            _plural(len(proposal.clusters), "group"),
            _plural(len(survey.workspaces), "workspace"),
            _plural(len(survey.answered), "host")),
        "# %d already in a group, %d left ungrouped" % (proposal.grouped, left),
    ]
    if survey.failed:
        out.append(
            "# not surveyed: %s (did not answer); the patterns were not "
            "checked against their workspaces" % ", ".join(
                a for a, _k, _m in survey.failed))
    if proposal.clusters:
        out.append("# add the sections below at the end of tidepool.conf, "
                   "or run tidepool groups --assist")
    else:
        out.append("# nothing to propose")
    for c in proposal.clusters:
        out.append("")
        out.append("# %s: %s %s" % (
            c.name, _plural(len(c.workspaces), "workspace"), describe(c)))
        for n in c.notes:
            out.append("# note: " + n)
        for w in c.workspaces:
            out.append("#   %s  %s" % (w, where(w)))
        out.extend(section_lines(tuple(c.name.split("/")), c.patterns))
    if left:
        out.append("")
        out.append("# left ungrouped (in iTerm2, the %s tab group):" % ungrouped_group)
        rest = [(p, "") for p in proposal.ungrouped]
        rest += [(p, ": " + r) for p, r in proposal.unplaceable]
        for p, reason in sorted(rest):
            out.append("#   %s  %s%s" % (p, where(p), reason))
    return "".join(printable(line) + "\n" for line in out)
