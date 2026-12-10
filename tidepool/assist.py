"""``tidepool groups --assist``: walk the proposal and write the accepted
groups to ``tidepool.conf`` (docs/DESIGN.md 3.9).

``walk`` and ``show_diff`` take their input and output as arguments.
``confirm_and_write`` asks before it writes anything.
"""

from __future__ import annotations

import difflib
import re
from typing import Callable, List, Optional, Sequence, TextIO, Tuple

from tidepool.config import Config
from tidepool.confedit import (
    Change, EditError, GroupEdit, apply_change, section_lines, write_change,
)
from tidepool.groups import GroupRule, match_group, parse_group_path
from tidepool.listing import printable
from tidepool.start import _ask
from tidepool.suggest import (
    SPLIT, Cluster, Proposal, cluster_patterns, describe, taken_names,
    unique_name, wanted_name,
)
from tidepool.survey import Survey

Readline = Callable[[], Optional[str]]


def _show(cluster: Cluster, index: int, total: int, hosts: dict,
          out: TextIO) -> None:
    n = len(cluster.workspaces)
    out.write("\nGroup %d of %d: %s (%d workspace%s %s)\n" % (
        index, total, printable(cluster.name), n, "" if n == 1 else "s",
        printable(describe(cluster))))
    for i, w in enumerate(cluster.workspaces, 1):
        out.write("  %d  %s  (%s)\n" % (
            i, printable(w), ", ".join(hosts.get(w, ()))))
    for line in section_lines((cluster.name,), cluster.patterns)[1:]:
        out.write("  " + printable(line) + "\n")
    for note in cluster.notes:
        out.write("  note: %s\n" % printable(note))


def _numbers(answer: str, n: int) -> Optional[List[int]]:
    parts = [p for p in re.split(r"[\s,]+", answer) if p]
    if not parts:
        return None
    out: List[int] = []
    for p in parts:
        if not (p.isascii() and p.isdigit() and 1 <= int(p) <= n):
            return None
        out.append(int(p))
    return out


def walk(proposal: Proposal, survey: Survey, config: Config,
         readline: Readline, out: TextIO) -> Change:
    hosts = {w.path: w.hosts for w in survey.workspaces}
    all_paths = [w.path for w in survey.workspaces]
    queue: List[Cluster] = list(proposal.clusters)
    taken = taken_names(config.groups, config.ungrouped_group)
    taken.update(c.name for c in queue)
    edits: List[GroupEdit] = []
    # Rules as edited so far: configured groups, with merged patterns added.
    rules: List[GroupRule] = list(config.groups)
    pos = 0
    show = True
    while pos < len(queue):
        cluster = queue[pos]
        if show:
            _show(cluster, pos + 1, len(queue), hosts, out)
        show = True
        answer = _ask(
            out,
            "[a]ccept, [r]ename, [s]plit, [m]erge into a configured group, "
            "or s[k]ip: ", readline).lower()
        if answer in ("a", "accept"):
            edits.append(GroupEdit(
                tuple(cluster.name.split("/")), cluster.patterns,
                cluster.workspaces, True))
            pos += 1
        elif answer in ("k", "skip"):
            pos += 1
        elif answer in ("r", "rename"):
            name = _rename(cluster, taken, config, readline, out)
            if name is None:
                show = False
            elif name != cluster.name:
                taken.discard(cluster.name)
                taken.add(name)
                queue[pos] = Cluster(name, cluster.kind, cluster.key,
                                     cluster.workspaces, cluster.patterns,
                                     cluster.notes)
        elif answer in ("s", "split"):
            res = _split(cluster, all_paths, rules, taken, readline, out)
            if res is None:
                show = False
            else:
                queue[pos] = res[0]
                queue.insert(pos + 1, res[1])
                taken.add(res[1].name)
        elif answer in ("m", "merge"):
            if _merge(cluster, config, rules, edits, all_paths, readline, out):
                pos += 1
            else:
                show = False
        else:
            out.write("  type a, r, s, m or k\n")
            show = False
    return Change(tuple(edits))


def _rename(cluster: Cluster, taken, config: Config, readline: Readline,
            out: TextIO) -> Optional[str]:
    while True:
        answer = _ask(out, "New name (Enter keeps %s): " % printable(cluster.name),
                      readline)
        if answer == "":
            return None
        if parse_group_path(answer) is None:
            out.write("  not a group name: parts of letters, digits and _ . + -, "
                      "separated by /\n")
        elif answer == config.ungrouped_group:
            out.write("  %s is the iTerm2 tab group for ungrouped sessions "
                      "([iterm] ungrouped_group)\n" % printable(answer))
        elif answer != cluster.name and answer in taken:
            out.write("  %s is taken by a configured or proposed group\n"
                      % printable(answer))
        else:
            return answer


def _split(cluster: Cluster, all_paths, rules, taken, readline: Readline,
           out: TextIO) -> Optional[Tuple[Cluster, Cluster]]:
    n = len(cluster.workspaces)
    while True:
        answer = _ask(
            out, "Numbers of the workspaces to take out (Enter for none): ",
            readline)
        if answer == "":
            return None
        nums = _numbers(answer, n)
        if nums is None:
            out.write("  type numbers from 1 to %d, such as 1 3\n" % n)
            continue
        out_set = set(nums)
        if len(out_set) == n:
            out.write("  that takes out every workspace; to leave them all "
                      "ungrouped, skip\n")
            continue
        break
    kept = [w for i, w in enumerate(cluster.workspaces, 1) if i not in out_set]
    gone = [w for i, w in enumerate(cluster.workspaces, 1) if i in out_set]
    new_name = unique_name(wanted_name(SPLIT, cluster.name), taken)
    first = _rebuild(cluster.name, cluster.kind, cluster.key, kept, all_paths,
                     rules, out)
    second = _rebuild(new_name, SPLIT, cluster.name, gone, all_paths,
                      rules + [GroupRule(("\0kept",), first.patterns)], out)
    out.write("  %s is proposed next for the ones taken out\n" % printable(new_name))
    return first, second


def _rebuild(name, kind, key, members, all_paths, rules, out) -> Cluster:
    pats, notes, dropped = cluster_patterns(kind, key, members, all_paths, rules)
    for path, reason in dropped:
        out.write("  note: %s: %s\n" % (printable(path), printable(reason)))
    dead = {p for p, _ in dropped}
    return Cluster(name, kind, key, tuple(w for w in sorted(members) if w not in dead),
                   pats, notes)


def _merge(cluster: Cluster, config: Config, rules: List[GroupRule],
           edits: List[GroupEdit], all_paths, readline: Readline,
           out: TextIO) -> bool:
    if not config.groups:
        out.write("  no groups are configured to merge into\n")
        return False
    n = len(config.groups)
    out.write("Configured groups:\n")
    for i, g in enumerate(config.groups, 1):
        out.write("  %d  %s\n" % (i, printable("/".join(g.path))))
    while True:
        answer = _ask(out, "Merge into [1-%d, Enter to go back]: " % n, readline)
        if answer == "":
            return False
        target = None
        nums = _numbers(answer, n)
        if nums is not None and len(nums) == 1:
            target = config.groups[nums[0] - 1].path
        else:
            for g in config.groups:
                if "/".join(g.path) == answer:
                    target = g.path
        if target is not None:
            break
        out.write("  type a number from 1 to %d, or a group's name\n" % n)
    idx = next(i for i, r in enumerate(rules) if r.path == target)
    have = list(rules[idx].patterns)
    add = tuple(cluster.patterns)
    trial = list(rules)
    trial[idx] = GroupRule(target, tuple(have) + add)
    keep: List[str] = []
    for w in cluster.workspaces:
        if match_group(trial, w) == target:
            keep.append(w)
        else:
            g = match_group(trial, w)
            out.write("  note: %s: group %s comes first and claims it\n" % (
                printable(w), printable("/".join(g))))
    rules[idx] = trial[idx]
    edits.append(GroupEdit(target, add, tuple(keep), False))
    out.write("  merged into %s\n" % printable("/".join(target)))
    return True


def show_diff(old_text: str, new_text: str, config_path: str,
              out: TextIO) -> None:
    c = printable(config_path)
    for line in difflib.unified_diff(
            old_text.splitlines(True), new_text.splitlines(True),
            fromfile=c, tofile=c + " (new)"):
        body = line.rstrip("\r\n")
        out.write(printable(body) + "\n")


def confirm_and_write(config_path: str, original: bytes, change: Change,
                      survey_paths: Sequence[str], readline: Readline,
                      out: TextIO, err: TextIO) -> int:
    c = printable(config_path)
    if not change.edits:
        err.write("tidepool: nothing to change; %s not changed\n" % c)
        return 0
    old_text = original.decode("utf-8")
    try:
        new_text = apply_change(old_text, change)
    except EditError as e:
        err.write("tidepool: could not make the change safely (%s); %s not "
                  "changed\n" % (printable(str(e)), c))
        return 1
    show_diff(old_text, new_text, config_path, out)
    answer = _ask(out, "Write this to %s? [y/N]: " % c, readline).lower()
    if answer not in ("y", "yes"):
        err.write("tidepool: %s not changed\n" % c)
        return 0
    status, message = write_change(config_path, original, change, survey_paths)
    err.write(message + "\n")
    return status
