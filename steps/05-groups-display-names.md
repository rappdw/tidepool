# Step 05: Groups and display names

Planned 2026-12-08 against `build` at `13ad5f9` (branch `step-05-groups-display-names`).
The step can be planned as briefed. No rule of `CLAUDE.md` is relaxed and no open
question in `docs/DESIGN.md` section 5 is needed. Section 2 of the design is not changed.

**One convention is met only with named edits:** the brief changes outputs that existing
tests pin exactly (the document's key set, the `list` table's columns). Four existing
test methods and two golden fixtures change, additively and mechanically; each is listed
in section 8 with its exact before and after. No other existing test may change.

The planner has **already written** the contracts in `docs/DESIGN.md`: §3.1 (the
`groups`, `group` and `display_name` fields, and how a consumer reads a document
without them), §3.2 (the `display_name` key and `[group PATH]` sections, with a second
example), and the new §3.4 (matching, precedence, tree order, display names). The
implementer codes to them, and changes them only to fix a disagreement with this plan,
explained in the step report. `make check` passes with those edits (214 tests, run
2026-12-08).

## 1. Outcome

`tidepool.conf` can declare `[group PATH]` sections (`sandy`, `sandy/ui`) with `match`
patterns against a session's workspace (basename, or the whole path when the pattern has
`/`), and `[tidepool] display_name = workspace | slug`. `build_document` resolves them:
every session in the document gains `group` (the group's path as a list, `[]` when
ungrouped) and `display_name` (unique within the document, a host added only where two
sessions would share a name), and the document gains a top-level `groups` list in tree
order. `schema_version` stays 1. `tidepool list` shows a NAME column and, when any
session is in a group, prints the sessions in blocks headed `[sandy]`, `[sandy/ui]`, …,
then `[no group]`. `tidepool list --display-name slug|workspace` overrides the config.
New module `tidepool/groups.py` (pure); changes to `config.py`, `merge.py`,
`listing.py`, `cli.py`, README and fixtures.

## 2. Findings

### What was read

- `CLAUDE.md`, `PLAN.md` (conventions, briefs 05 and 06), `docs/DESIGN.md` (D9, D10,
  D18, D19, D25, §3.1–3.3), `docs/SANDY-CONTRACTS.md` (nothing new is needed from sandy:
  grouping and naming use only `workspace_path`, `sandbox` and the host alias, all
  already in the document), `steps/02-merge-hosts.md`, `steps/03-config-gather-list.md`,
  `spikes/d18-groups/` (README results and `profiles.py`, which named profiles
  `basename @ host` and tagged `tidepool-spike/<group>`).
- Code on `build` at `13ad5f9`: `tidepool/{config,merge,listing,cli,hosts,attach}.py`
  and the tests that pin their output.

### Existing tests that pin what this step changes (read, not run individually)

- `tests/test_merge.py`, `test_every_entry_has_exactly_the_documented_keys`: asserts the exact top-level and
  session key lists. `test_matches_golden_file` and
  `test_same_input_differs_only_in_generated_at` compare against
  `tests/fixtures/merge/document-six-hosts.json`. `SourceTest.test_merge_and_utctime_import_no_io`
  allows `merge` to import only `__future__, dataclasses, datetime, json, typing,
  tidepool.printstate, tidepool.utctime`.
- `tests/test_listing.py::test_golden_six_hosts` compares with
  `tests/fixtures/list/six-hosts.stdout.txt` (and `.stderr.txt`, unchanged by this step);
  `test_nulls_shown_as_unknown` asserts `lines[1].split()` exactly; its `session()`
  helper builds sessions **without** the new keys (so `render_list` must tolerate their
  absence, which §3.1 now requires anyway). `test_listing_imports_no_io` allows
  `listing` to import only `__future__, datetime, re, typing, tidepool.utctime`: the new
  listing code must stay within that.
- `tests/test_list_cli.py::test_list_json_equals_document` compares CLI `--json` output
  with `build_document(results, t)` called with defaults: it keeps passing unchanged
  **only if** `build_document`'s defaults (no groups, `workspace`) equal what the CLI does
  with a config that has no group sections and no `display_name`. The plan keeps that.
  `test_list_human_end_to_end` asserts the header split and `l.startswith("host-c")`.
- `tests/test_config.py::test_example_in_design_parses` parses the **first** ` ```ini `
  block after `### 3.2`. The planner's design edit adds a second block after it; the
  first is unchanged (gate run confirms).

### Library behaviour checked (Python 3.13 here; only 3.9 features planned)

- `configparser` (interpolation off): a value continued on indented lines comes back
  joined with `\n` (`match = sandy tidepool\n    sandy-ui\n  */dev/x*` →
  `'sandy tidepool\nsandy-ui\n*/dev/x*'`); `.split()` then gives the four patterns.
  `match =` gives `''`. Section names keep inner whitespace (`[group  sandy/ui]` is
  `'group  sandy/ui'`), as for hosts.
- `fnmatch.fnmatchcase`: `*` matches `/` (`fnmatchcase('/home/user/dev/a/b',
  '/home/user/dev/*')` is True); `[ ]` matches a space; an unclosed `[` is literal
  (`fnmatchcase('a[b', 'a[b')` True); case-sensitive (`'Sandy'` vs `'sandy'` False).
  `fnmatchcase` (not `fnmatch`) so behaviour does not depend on the platform's `normcase`.
  These semantics are unchanged since well before 3.9; not re-run on 3.9 here (CI does).
- `str.split()` with no argument also splits on `\x1c`–`\x1f`; the remaining control
  characters can survive in a pattern and are rejected by the config (section 4.2).
- Expected table text was computed with a scratch script reproducing `render_list`'s
  width rule (section 4.4); the two goldens in section 6.3 are its output.

### Design decisions taken here (the brief left them to the planner)

- **Ungrouped is `[]`, not `null`:** §3.1 says `null` means unknown, never "no".
- **Precedence is file order only** (first `[group]` section with a matching pattern
  wins). Considered and rejected: "deepest group wins" (arbitrary between unrelated
  groups) and "most specific pattern wins" (hard to state and to predict).
- **Display default is `workspace`** (D19's reason: slugs are cryptic). The workspace
  name is the basename, widened to more of the path only when two *different* paths on
  the same host share a basename; the same project on two hosts gets ` @ host` instead
  of a longer path (widening `/Users/user/dev/sandy` against `/home/user/dev/sandy` would
  give two long, ugly names). This matches the spike's `name @ host` form.
- **The top-level `groups` list exists** because renderers read only the document (D9)
  and the operator's order of groups (file order) is not recoverable from sessions;
  step 06 needs a stable group order with a nested group after its parent (D25).
- **Not done:** per-host restriction of a group rule, grouping from the UI (D18 says
  later), any change to the order of `sessions` in the document.

### Not checkable here

Nothing in this step needs a real host or iTerm2. The real-host `list` check is already
step 09's; section 7 gives an optional one for groups.

## 3. Files

| File | Change |
|---|---|
| `tidepool/groups.py` | New, pure. `GroupRule`, display-mode constants, path/pattern validation helpers, `match_group`, `group_order`, `display_names`. |
| `tidepool/config.py` | Change. `[group PATH]` sections, `[tidepool] display_name`; `Config` gains `display_name` and `groups` (defaulted fields after `timeout`). |
| `tidepool/merge.py` | Change. `build_document` gains keyword-only `groups` and `display_name`; adds `group`, `display_name` to every session and top-level `groups`. Imports `tidepool.groups`. |
| `tidepool/listing.py` | Change. NAME column first; group blocks; tolerant of documents without the new fields. |
| `tidepool/cli.py` | Change. `list --display-name {workspace,slug}`; passes config groups and the chosen mode to `build_document`. |
| `tests/test_groups.py` | New. Pure rules (6.2). |
| `tests/test_config_groups.py` | New. Config parsing of groups and `display_name` (6.2). |
| `tests/test_merge_groups.py` | New. Document fields, golden grouped document (6.2). |
| `tests/test_listing_groups.py` | New. Grouped and flat rendering (6.2). |
| `tests/test_list_groups_cli.py` | New. End-to-end with fake hosts (6.2). |
| `tests/test_merge.py`, `tests/test_listing.py`, `tests/test_list_cli.py` | Edited, only as section 8 lists. |
| `tests/fixtures/merge/document-six-hosts.json` | Regenerated: new keys only (section 6.3). |
| `tests/fixtures/list/six-hosts.stdout.txt` | Rewritten by hand to section 6.3's text. |
| `tests/fixtures/merge/document-grouped.json` | New golden (section 6.3). |
| `tests/fixtures/list/grouped.stdout.txt` | New golden, exact text in section 6.3. |
| `tests/fixtures/README.md` | Describe the two new files and the regeneration of the two old ones (with the step and reason). |
| `README.md` | Status line (grouping and display names now work); `list` section (NAME column, group blocks, `--display-name`); config section (`display_name`, `[group PATH]`, `match` rules, precedence, the space-in-pattern note). |
| `docs/DESIGN.md` | Already changed by the planner (§3.1, §3.2, §3.4). Nothing more unless a disagreement is found. |

Not changed: `tidepool/{printstate,utctime,hosts,gather,attach}.py`,
`docs/SANDY-CONTRACTS.md`, `.github/`, `.claude/`, every other test and fixture.

## 4. Interfaces

All modules keep `from __future__ import annotations`, standard library only, 3.9.

### 4.1 `tidepool/groups.py` (pure: no I/O, no clock)

Allowed imports: `__future__`, `collections`, `dataclasses`, `fnmatch`, `re`, `typing`.

```python
DISPLAY_WORKSPACE = "workspace"
DISPLAY_SLUG = "slug"
DISPLAY_MODES = (DISPLAY_WORKSPACE, DISPLAY_SLUG)
DEFAULT_DISPLAY = DISPLAY_WORKSPACE
SEGMENT_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*")   # fullmatch, len <= 64
UNGROUPED: Tuple[str, ...] = ()

@dataclass(frozen=True)
class GroupRule:
    path: Tuple[str, ...]          # >= 1 valid segment
    patterns: Tuple[str, ...] = () # empty: the group matches nothing itself

def parse_group_path(text: str) -> Optional[Tuple[str, ...]]: ...
def pattern_problem(pattern: str) -> Optional[str]: ...
def normalise_path(path: str) -> str: ...
def basename(path: str) -> str: ...
def match_group(rules: Sequence[GroupRule], workspace_path: str) -> Tuple[str, ...]: ...
def group_order(rules: Sequence[GroupRule]) -> List[Tuple[str, ...]]: ...
def display_names(sessions: Sequence[Tuple[str, str, str]], mode: str) -> List[str]: ...
```

- `parse_group_path("sandy/ui")` → `("sandy", "ui")`. `None` when empty, when any part
  is empty (`a//b`, `/a`, `a/`), fails `SEGMENT_RE`, or is longer than 64.
- `pattern_problem(p)` → `None` if fine; otherwise the tail of the config message
  (section 4.2): a control character (`[\x00-\x1f\x7f]`) present; or `/` in `p` and `p`
  starts with neither `/` nor `*`.
- `normalise_path(p)`: parts = `[c for c in p.split("/") if c]`; return `"/" +
  "/".join(parts)` (so `"/"` and `""` give `"/"`). `basename(p)`: last part, or `"/"`
  if none.
- `match_group(rules, path)`: for each rule in order, for each pattern: if `"/"` in the
  pattern test `fnmatchcase(normalise_path(path), pattern)`, else
  `fnmatchcase(basename(path), pattern)`; first match returns `rule.path`. None →
  `UNGROUPED` (`()`).
- `group_order(rules)`: §3.4 "Tree order". Implementation hint: an ordered
  `dict` tree keyed by segment; insert every prefix of each rule's path in file order;
  pre-order walk. Duplicates in input are tolerated (inserted once).
  `[GroupRule(("b","x")), GroupRule(("a",)), GroupRule(("b",))]` →
  `[("b",), ("b","x"), ("a",)]`.
- `display_names(sessions, mode)`: `sessions` is a sequence of `(host, sandbox,
  workspace_path)`; returns names in the same order. `ValueError` if `mode` not in
  `DISPLAY_MODES`. §3.4 "Display names", exactly:
  - base, `slug`: `sandbox`.
  - base, `workspace`: `parts(p)` = non-empty components; `tail(p, k)` =
    `normalise_path(p)` if `k >= len(parts(p))` else `"/".join(parts(p)[-k:])`. For
    session `s` on host `h`: the smallest `k >= 1` such that for every other session
    `t` on `h` with `normalise_path(t) != normalise_path(s)`, `tail(t, k) != tail(s, k)`.
    (Terminates at `k = max(1, len(parts(s)))`: a full tail starts with `/` and a partial
    one never does.)
  - levels: `0` → `base`; `1` → `f"{base} @ {host}"`; `2` →
    `f"{base} @ {host} [{sandbox}]"`. All start at 0. Loop: compute names; count them
    (`collections.Counter`); every index whose name has count > 1 and level < 2 goes up
    one; stop when none went up. Return the last computed names.
  - The result does not depend on the order of `sessions` (each name is a function of
    the whole set): tested.

### 4.2 `tidepool/config.py`

```python
@dataclass(frozen=True)
class Config:
    path: str
    hosts: Tuple[Host, ...]
    timeout: float
    display_name: str = DEFAULT_DISPLAY
    groups: Tuple[GroupRule, ...] = ()     # file order
    def host(self, alias: str) -> Optional[Host]: ...  # unchanged
```

Section names: `tidepool`; `host ...` as today; `group[ \t]+(\S+)[ \t]*` (fullmatch) is a
group section with path text group 1; a name whose `.strip() == "group"` and that starts
with `group` is the "needs a name" case; anything else is `unknown section [...]` as
today (`[group a b]`, `[Group a]`, `[groups a]`).

New problems (`ConfigError(path, problem)`, exact strings; checked in file order, first
wins, within a section in this table's order):

| Condition | `problem` |
|---|---|
| `[group]` / `[group ]` | `section [{name}] needs a group name: [group NAME]` |
| path fails `parse_group_path` | `[{name}]: {text!r} is not a valid group name (parts separated by /, each of letters, digits and _ . + -, not starting with . + or -, at most 64 characters)` |
| same path twice (`[group a]`, `[group  a]`) | `group {path} is configured twice` (path joined by `/`) |
| key other than `match` | `[{name}]: unknown key {key}` |
| `match` empty after `.split()` | `[{name}]: match needs at least one pattern` |
| `pattern_problem` says control character | `[{name}]: pattern {p!r} contains a control character` |
| `pattern_problem` says bad `/` | `[{name}]: pattern {p!r} contains / so it must start with / or * (it is matched against the whole workspace path)` |
| `[tidepool]` key other than `timeout`, `display_name` | `[tidepool]: unknown key {key}` (existing message) |
| `display_name` not exactly `workspace` or `slug` | `[tidepool]: display_name must be workspace or slug, not {value!r}` |

`pattern_problem` returns a code or message the config maps to the two rows above; the
implementer picks the mechanism. Patterns are kept in the order written. A host-only
config (no group sections, no `display_name`) gives `display_name == "workspace"` and
`groups == ()`; every existing config test keeps passing.

### 4.3 `tidepool/merge.py`

```python
def build_document(results: Sequence[HostResult], generated_at: datetime, *,
                   groups: Sequence[GroupRule] = (),
                   display_name: str = DEFAULT_DISPLAY) -> Dict[str, Any]: ...
```

- `display_name` not in `DISPLAY_MODES` → `ValueError` (before anything else is built).
- After all sessions are collected (current order unchanged), compute
  `names = display_names([(s["host"], s["sandbox"], s["workspace_path"]) ...], mode)` and,
  for each session in order, append keys **after `container`**: `"group":
  list(match_group(groups, s["workspace_path"]))`, `"display_name": names[i]`.
- Top level keys: `schema_version, generated_at, hosts, sessions, groups`, with
  `"groups": [{"path": list(p)} for p in group_order(groups)]`.
- Unattachable entries and host entries are unchanged.
- Module docstring keeps "Pure: no clock, no I/O."

### 4.4 `tidepool/listing.py`

Signature of `render_list` unchanged; stderr part unchanged; `exit_status` unchanged.

- Header: `NAME, HOST, WORKSPACE, AGENTS, CLIENTS, STARTED`. Name cell:
  `s.get("display_name")`, or `s["sandbox"]` when the key is absent or not a string.
- Group of a session: `s.get("group")`; absent, `None` or not a list → `[]`.
- **Flat** when no session has a non-empty group: header then rows in document order,
  exactly as today plus the NAME column; no heading lines.
- **Grouped** otherwise. Block order: each `entry["path"]` of `document.get("groups")
  or []` in order; then any other non-empty group paths found on sessions, sorted by the
  `/`-joined text (code-point order); then ungrouped. A block is printed only if at
  least one session's group equals its path exactly. Each block: a heading line
  `"[" + "/".join(path) + "]"` (ungrouped: `[no group]`; a space cannot occur in a
  group part, so this cannot clash with a real group), then its sessions' rows in
  document order.
- Column widths are computed over the header and every session row (headings are not
  cells); cells and headings pass through `printable`; each line is `rstrip()`ed; the
  legend rule is unchanged. `no running sessions\n` when there are none.
- Only names already allowed in `listing`'s imports (`re`, `typing`, `datetime`,
  `tidepool.utctime`) may be used; no import of `tidepool.groups` (not needed: the
  document carries everything).

### 4.5 `tidepool/cli.py`

```
tidepool list [--json] [--config PATH] [--display-name {workspace,slug}]
```

`--display-name` (argparse `choices`, default `None`, help "name sessions by workspace or
by sandbox slug (default: the config's display_name, else workspace)"). `_list` calls
`build_document(results, now, groups=config.groups, display_name=args.display_name or
config.display_name)`. `attach` is unchanged.

## 5. Behaviour and edge cases

- **Matching uses `workspace_path` only**, never the host: criterion 1's cross-host
  grouping follows. A group rule cannot match a host error or an unattachable session
  (they are not sessions).
- **First section wins, not first pattern across sections**: with `[group a] match = *`
  before `[group a/b] match = proj`, `proj` lands in `a`. Documented in §3.2 and README
  ("put specific groups before general ones").
- **A pattern with `/` must start with `/` or `*`**: `dev/sandy` is refused rather than
  silently never matching (paths are absolute).
- **Trailing slashes and `/`**: `/home/user/dev/x/` matches `x` and `/home/user/dev/x`;
  the root workspace's basename and display base are `/`.
- **`*` crosses `/`** in path patterns (`/home/*/dev/*` matches
  `/home/user/dev/a/b`). Documented.
- **Implied parents**: `[group sandy/ui]` alone makes `groups` contain `["sandy"]` then
  `["sandy","ui"]`; no session is in `["sandy"]` unless a rule says so.
- **A group with no `match`** is legal and matches nothing; it still appears in `groups`.
- **Display names are labels**: never used as keys; the session key stays (host,
  sandbox). Uniqueness: guaranteed for every input except names crafted so a level-2
  form of one equals another (a workspace literally named `x @ host-a [s]`); the
  algorithm then stops at level 2 and leaves the clash, which is harmless because names
  are not keys. Tested: realistic collisions resolve, and a seeded random property test
  over safe alphabets always gives unique names.
- **Only colliding sessions get ` @ host`**; a unique name stays bare, so a typical
  list has few host suffixes.
- **`display_name` value is exact**: `Slug` or ` slug` with inner whitespace is an error
  (configparser strips outer whitespace, so `display_name =  slug ` is fine).
- **`--display-name` beats the config** for that run, for both the table and `--json`.
- **Older documents** (no `groups`/`group`/`display_name`) render flat with the sandbox
  as NAME; §3.1 states the rule for every consumer.
- **No change to `sessions` order** in the document; grouping is the renderer's job.

## 6. Tests

All proofs are against the real code with fixtures; the only fake is step 03's fake
`ssh` (`tests/fakes/`), used unchanged for the end-to-end CLI tests. No new fake.

### 6.1 Acceptance criteria → tests

| # | Criterion | Tests | Fake or real |
|---|---|---|---|
| 1 | A config with a group (`sandy`, nested `sandy/ui`) and rules places matching sessions from different hosts in the same group; no match → documented default (ungrouped) | `test_merge_groups.MergeGroupsTest.test_same_group_across_hosts`, `.test_nested_group_and_parent`, `.test_unmatched_is_ungrouped_empty_list`, `test_merge_groups.test_matches_grouped_golden`, `test_list_groups_cli.test_grouped_list_end_to_end` | real code; CLI test uses fake `ssh` |
| 2 | The matching rule is precise; precedence when two rules match is deterministic and tested | `test_groups.MatchTest.test_basename_pattern`, `.test_path_pattern`, `.test_star_crosses_slash`, `.test_case_sensitive`, `.test_trailing_slash_and_root`, `.test_first_section_wins_both_orders`, `.test_nested_does_not_outrank_parent`, `.test_patterns_within_section_are_alternatives`, `.test_rule_without_patterns_matches_nothing`; `test_config_groups.*` | real |
| 3 | Display setting switches every session's name between slug and workspace; default documented; would-be duplicates disambiguated | `test_groups.NamesTest.*` (below); `test_merge_groups.test_display_toggle_switches_every_name`, `.test_default_display_is_workspace`; `test_config_groups.test_display_name_default_and_values`; `test_list_groups_cli.test_display_name_flag_overrides_config`, `.test_config_display_name_slug` | real; CLI tests use fake `ssh` |
| 4 | The document gains group path and display name additively; `docs/DESIGN.md` updated | `test_merge_groups.test_new_keys_are_appended` (session keys = old list + `group`, `display_name`; top level = old + `groups`; `schema_version` still 1), `.test_groups_list_in_tree_order`, `.test_design_documents_new_fields` (§3.1 text names `groups`, `group`, `display_name`; §3.4 exists), edited `test_merge.test_every_entry_has_exactly_the_documented_keys`, `test_matches_golden_file` | real |
| 5 | `list` groups its output by group path | `test_listing_groups.test_grouped_golden`, `.test_block_order_follows_document_groups`, `.test_unknown_group_paths_after_sorted`, `.test_flat_when_nothing_grouped`, `.test_empty_groups_not_printed`; `test_list_groups_cli.test_grouped_list_end_to_end` | real; CLI uses fake `ssh` |
| 6 (added) | Configuration errors for groups and `display_name` name the file and problem; exit 2 | `test_config_groups.test_problems` (subTests over every row of 4.2), `test_list_groups_cli.test_bad_group_config_exit_2` | real; CLI uses fake `ssh` |
| 7 (added) | Old-format documents still render | `test_listing_groups.test_document_without_new_fields_renders_flat_with_sandbox_names` | real |
| 8 (added) | Purity: `groups.py` does no I/O | `test_groups.test_groups_imports_no_io` (ast: imports within 4.1's list; no `open`, `print`, `now`, `environ`, `time`) | real |

### 6.2 New tests (outcomes, not existence)

`tests/test_groups.py`
- `MatchTest`: as named above. `test_first_section_wins_both_orders` builds rules
  `[a: proj*]`, `[b: project]` and the reverse, and asserts `project` → `("a",)` then
  `("b",)`. `test_nested_does_not_outrank_parent`: `[sandy: sandy*]` before
  `[sandy/ui: sandy-ui]` gives `sandy-ui` → `("sandy",)`; reversed gives
  `("sandy","ui")`.
- `OrderTest.test_tree_order`: the `b/x, a, b` example → `b, b/x, a`;
  `.test_implied_ancestors` (`a/b/c` alone → `a, a/b, a/b/c`); `.test_duplicates_once`.
- `NamesTest`: `test_workspace_basename` (distinct basenames stay bare);
  `test_same_path_two_hosts_gets_host` (`/home/user/dev/sandy` on host-a and
  `/Users/user/dev/sandy` on host-b → `sandy @ host-a`, `sandy @ host-b`, a third
  unique session stays bare); `test_same_host_same_basename_widens`
  (`/home/user/a/proj`, `/home/user/b/proj` on one host → `a/proj`, `b/proj`);
  `test_suffix_path` (`/a/proj`, `/x/a/proj` → `/a/proj`, `a/proj`);
  `test_widening_then_host` (same two paths on two hosts → `a/proj @ host-a` etc.);
  `test_same_host_same_path_two_sandboxes_level2` (→ `proj @ host-a [s1]`,
  `proj @ host-a [s2]`); `test_slug_mode` (bare slugs); `test_slug_same_on_two_hosts`
  (`alpha-1111aaaa @ host-c`, `alpha-1111aaaa @ host-d`);
  `test_crafted_collision_resolves` (workspace basename literally `x @ host-b` on
  host-a plus `x` twice on host-b and host-c: all names distinct);
  `test_root_and_trailing_slash` (`/` → `/`; `/home/user/p/` → `p`);
  `test_order_independent` (shuffle input with `random.Random(5)`, names per (host,
  sandbox) unchanged); `test_unique_property` (`random.Random(0)`, 200 cases of 1–8
  sessions over hosts `host-a..c`, paths built from parts `a b c proj` up to depth 4,
  sandbox `s<i>`: names all distinct); `test_unknown_mode_raises`.

`tests/test_config_groups.py`
- `test_design_groups_example_parses`: the **second** ` ```ini ` block after `### 3.2`
  parses to `display_name == "workspace"` and `groups == (GroupRule(("sandy","ui"),
  ("sandy-ui",)), GroupRule(("sandy",), ("sandy", "tidepool", "/home/*/dev/sandy-*")),
  GroupRule(("research",), ()))`. (It has no host section, so append `[host h]\n`
  before parsing.)
- `test_display_name_default_and_values` (absent → `workspace`; `slug`; `workspace`).
- `test_group_order_is_file_order`, `test_multiline_match_split`,
  `test_group_section_spacing` (`[group  a]` → path `("a",)`).
- `test_problems`: one subTest per row of 4.2's table, asserting `str(e) ==
  f"x.conf: {problem}"` exactly; includes `[group a//b]`, `[group .a]`, a 65-character
  part, `[group a]` + `[group  a]`, `[group a]\nhosts = x`, `match =`,
  `match = dev/x`, `match = a\x01b`, `display_name = Slug`, `[group]`, `[group a b]`
  (→ `unknown section [group a b]`).

`tests/test_merge_groups.py` (uses `print-state` fixtures; rules built directly)
- Inputs for the grouped scenario: `host-c` ← `light-two-sessions.json`, `host-a` ←
  `light-spec-example.json`, `host-d` ← `light-unattachable.json`; rules
  `GroupRule(("work",), ("alpha",))`, `GroupRule(("work","foo"), ("/Users/*/dev/foo/*",))`.
- `test_same_group_across_hosts`: `alpha-1111aaaa` on host-c and host-d both `["work"]`.
- `test_nested_group_and_parent`: zork → `["work","foo"]`; `groups` ==
  `[{"path":["work"]},{"path":["work","foo"]}]`.
- `test_unmatched_is_ungrouped_empty_list`: beta → `[]` (not `None`).
- `test_matches_grouped_golden`: `dumps_document(build_document(..., T0, groups=...))`
  equals `tests/fixtures/merge/document-grouped.json`.
- `test_display_toggle_switches_every_name`: workspace → `["alpha @ host-c", "beta",
  "zork", "alpha @ host-d"]`; slug → `["alpha-1111aaaa @ host-c", "beta-2222bbbb",
  "zork-3dfda686", "alpha-1111aaaa @ host-d"]`.
- `test_default_display_is_workspace`, `test_unknown_display_raises`,
  `test_new_keys_are_appended`, `test_groups_list_in_tree_order`,
  `test_no_groups_gives_empty_lists`, `test_error_hosts_unaffected`,
  `test_design_documents_new_fields`.

`tests/test_listing_groups.py` (UTC−5 as `test_listing.UTC5`)
- `test_grouped_golden`: `render_list(json.loads(document-grouped.json), tz=UTC5)[0]`
  equals `tests/fixtures/list/grouped.stdout.txt`.
- the others named in 6.1, with hand-built documents.

`tests/test_list_groups_cli.py` (uses `tests.fakes.FakeHosts`, `run_tidepool` as in
`test_list_cli`; env `TZ=EST5`)
- `test_grouped_list_end_to_end`: config `[host host-c]`, `[host host-a]`,
  `[host host-d]` (fixtures as above) plus the two group sections; stdout equals
  `grouped.stdout.txt`; exit 0.
- `test_json_carries_groups`: `--json` has `groups` and each session's `group` and
  `display_name` as in the grouped golden (ignore `generated_at`).
- `test_display_name_flag_overrides_config`: config `display_name = workspace`,
  `--display-name slug` → NAME column shows slugs; and the reverse.
- `test_config_display_name_slug`: config `slug`, no flag → slugs.
- `test_bad_display_name_flag_exit_2`: `--display-name x` → exit 2, `invalid choice`.
- `test_bad_group_config_exit_2`: `[group a]\nmatch = dev/x` → exit 2, stderr
  `tidepool: {path}: [group a]: pattern 'dev/x' contains / so it must start with / or *
  (it is matched against the whole workspace path)`.

### 6.3 Golden content

`tests/fixtures/list/six-hosts.stdout.txt` (new content, exact):

```
NAME            HOST    WORKSPACE       AGENTS   CLIENTS  STARTED
alpha @ host-c  host-c  ~/dev/alpha     claude   0        2026-12-01 03:00
beta            host-c  ~/dev/beta      unknown  2 !      2026-12-02 05:15
zork            host-a  ~/dev/foo/zork  claude   1 !      2026-04-20 09:00
alpha @ host-d  host-d  ~/dev/alpha     claude   1 !      2026-12-01 03:00

! a client is attached: opening that session from tidepool will displace it (the last attach wins)
```

`tests/fixtures/list/grouped.stdout.txt` (new, exact):

```
NAME            HOST    WORKSPACE       AGENTS   CLIENTS  STARTED
[work]
alpha @ host-c  host-c  ~/dev/alpha     claude   0        2026-12-01 03:00
alpha @ host-d  host-d  ~/dev/alpha     claude   1 !      2026-12-01 03:00
[work/foo]
zork            host-a  ~/dev/foo/zork  claude   1 !      2026-04-20 09:00
[no group]
beta            host-c  ~/dev/beta      unknown  2 !      2026-12-02 05:15

! a client is attached: opening that session from tidepool will displace it (the last attach wins)
```

`six-hosts.stderr.txt` is unchanged.

`tests/fixtures/merge/document-six-hosts.json`: the current file with, in each session
after `"container"`, `"group": []` and `"display_name"` = `alpha @ host-c`, `beta`,
`zork`, `alpha @ host-d` in that order, and a final top-level `"groups": []`. Nothing
else may differ; the verifier checks the diff contains only added lines (plus the
comma added to each preceding line).

`tests/fixtures/merge/document-grouped.json`: `dumps_document` of the grouped scenario
(6.2) at `generated_at` `2026-12-07T12:00:00Z`, generated once by the implementer and
reviewed against: sessions host-c alpha (`["work"]`, `alpha @ host-c`), host-c beta
(`[]`, `beta`), host-a zork (`["work","foo"]`, `zork`), host-d alpha (`["work"]`,
`alpha @ host-d`); `groups` `[{"path":["work"]},{"path":["work","foo"]}]`. Placeholders
only (`test_golden_uses_placeholders`-style check is in `test_merge_groups`).

## 7. Verification

```sh
make check
python3 -m unittest -v tests.test_groups tests.test_config_groups tests.test_merge_groups \
    tests.test_listing_groups tests.test_list_groups_cli
git diff build -- tests/test_merge.py tests/test_listing.py tests/test_list_cli.py   # only section 8's edits
git diff build -- tests/fixtures/merge/document-six-hosts.json                        # only added keys
python3 - <<'EOF'
import ast, pathlib
for p in pathlib.Path("tidepool").glob("*.py"):
    ast.parse(p.read_text(), feature_version=(3, 9))
EOF
grep -n "display_name\|\[group" README.md
```

Also: read §3.1, §3.2, §3.4 of `docs/DESIGN.md` against the code (names, error strings,
algorithm), and check no file outside section 3's table changed
(`git diff --stat build`).

**Optional Mac check (Dan; not required for this step):** add to `~/.sandy/tidepool.conf`
a `[group NAME]` with `match = <a workspace basename you have running>` and run
`tidepool list` (from a checkout: `python3 -m tidepool list`). Expect a `[NAME]` heading
above that session's row and `[no group]` above the rest; `tidepool list --display-name
slug` shows sandbox slugs in the NAME column.

## 8. Deviations

1. **Existing tests edited** (the brief's criteria 4 and 5 change outputs these pin; the
   edits are the minimum and additive):
   - `tests/test_merge.py::test_every_entry_has_exactly_the_documented_keys`: the
     top-level list becomes `["schema_version", "generated_at", "hosts", "sessions",
     "groups"]`; `sk` gains `"group", "display_name"` at the end.
   - `tests/test_merge.py::SourceTest.test_merge_and_utctime_import_no_io`: `merge`'s
     allowed set gains `"tidepool.groups"`.
   - `tests/test_listing.py::test_nulls_shown_as_unknown`: `lines[1].split()` expected
     becomes `["a", "host-a", "~/p", "unknown", "unknown", "unknown"]`;
     `lines[2].split()[:4]` becomes `lines[2].split()[:5] == ["b", "host-a", "~/p",
     "none", "0"]`.
   - `tests/test_list_cli.py::test_list_human_end_to_end`: header expected
     `["NAME", "HOST", "WORKSPACE", "AGENTS", "CLIENTS", "STARTED"]`; the two
     `l.startswith("host-X")` checks become `l.split()[1:2] == ["host-X"]` (names in
     that scenario have no spaces).
   - Golden fixtures `merge/document-six-hosts.json` and `list/six-hosts.stdout.txt`
     change as in 6.3 (the fixtures README allows regeneration when the format changes
     on purpose; the list golden is rewritten by hand from this plan, not generated).
2. **`docs/DESIGN.md` §3.1, §3.2 and new §3.4 written by the planner** (contracts, not
   section 2).
3. **`list --display-name`** is added beyond the brief's "setting": D19 says the name
   "can be toggled", and a per-run override is the cheap way to toggle from a shell.
4. **Ungrouped is `[]`**, where the brief said "a documented default (ungrouped)", because
   `null` already means unknown in the document.

## 9. Out of scope

- iTerm2 profiles, tags, tab groups and their order (step 06 reads `groups`, `group` and
  `display_name`).
- Grouping from the UI (D18 later), per-host group rules, group colours or other group
  attributes (the `{"path": ...}` object leaves room to add them additively).
- Changing the order of `sessions` in the document, or `attach`'s placeholder text.
- Live status (D22).

## Operator answers (2026-12-08)

1. **Existing test edits approved.** The four existing tests and two golden fixtures listed in section 8 may be edited, additively only, as listed there. Nothing else in them changes.
2. **Precedence: first in file wins.** The first `[group]` section in file order with a matching pattern wins; nesting does not outrank order.
3. **`tidepool list --display-name slug|workspace` is kept** as a per-run override of the config.
4. **`DocumentTest.test_no_hosts` edit approved** (operator, after verify round 1): its expected document gains `"groups": []` and nothing else. This is a fifth approved additive test edit.
