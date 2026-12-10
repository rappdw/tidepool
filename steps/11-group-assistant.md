# Step 11: Group assistant and the misc tab group

Planned 2026-12-10 against `build` at `fe82602` (branch `step-11-group-assistant`).

**Read this first.**

- **Section 2 of `docs/DESIGN.md` is not changed.** D29 and D30 are implemented as written.
  Nothing in the brief needs a section 2 change. The brief can be done as written.
- **Two existing tests and two README fixtures change.** The brief names the behaviour
  that forces each change, and nothing else in them is weakened:
  1. `tests/test_iterm_cli.py` `OutputTest.test_stdout_and_exit_0` asserts the layout's
     group names are `["work", "work/foo"]`. Under D30 the two ungrouped sessions (`zork`,
     `beta`) now sit in the `misc` tab group, so the expected list becomes
     `["work", "work/foo", "misc"]`. Nothing else in that test changes.
  2. `tests/test_docs.py` `MacChecksTest.test_every_check_is_complete` fixes the number of
     Mac checks at `45`. The brief adds checks (G1–G4 here), so it becomes `49`, and
     `REQUIRED` gains `["11.G%d" % i for i in range(1, 5)]`.
  3. `tests/fixtures/readme/host-b.json` and `tests/fixtures/readme/mac.json` each gain
     sandboxes that are **not running** (section 4.9). The README's new `tidepool groups
     --suggest` example needs them, and the existing README test runs every example. They
     are not daemon sessions, so `tidepool list`, `tidepool iterm` and every other README
     output stays as it is.
- **For the operator, outside this step:**
  - **`CLAUDE.md` and the backup file.** D29 (confirmed) asks for a backup
    `tidepool.conf.bak` beside the config. In the default location that is a second file
    under `${SANDY_HOME:-$HOME/.sandy}`. `CLAUDE.md` says `tidepool.conf` "is the only path
    under sandy's home tidepool touches". (Step 10 already writes a short-lived temporary
    file there.) The plan follows D29. You may want to change that `CLAUDE.md` line to
    allow the `.bak` and the temporary file. A step may not edit `CLAUDE.md`.
  - **The consumer registration (rappdw/sandy#662).** `docs/SANDY-CONTRACTS.md` §1 says to
    update it "when tidepool starts reading anything new". After this step tidepool reads
    `name`, `workspace_path`, `workspace_exists` and `last_used_at` of **every**
    `sandboxes[]` entry, not only those of running sessions. All four are already listed
    as fields tidepool needs, but the use is wider. Commenting on the issue is an outward
    action, so it is yours.

## 1. Outcome

`tidepool groups --suggest [--config PATH]` asks every configured host for `sandy
--print-state light`, the same way `list` does. It surveys every sandbox whose workspace
exists, running or not, as one entry per distinct normalised path. It proposes groups for
the workspaces the configuration does not group yet. Clusters come from the path alone: a
shared parent folder first, then a shared name stem. Each cluster gets the narrowest
pattern that catches exactly its workspaces in the survey: a folder pattern such as
`*/dev/forge/*`, or unique basenames. Where that fails it falls back to exact paths and
says why. The proposal is printed as `[group NAME]` sections with comment lines, ready to
paste at the end of `tidepool.conf`. `--suggest` writes nothing.

`tidepool groups --assist [--config PATH]` walks the same proposal on the terminal, one
cluster at a time: accept, rename, split, merge into a configured group, or skip. It then
shows the whole change as a unified diff of `tidepool.conf` and asks before writing. If you
confirm, it locks the file, checks it has not changed, keeps the previous text as
`tidepool.conf.bak`, and replaces the file atomically. Existing groups only ever gain
patterns, and new groups are appended at the end of the file. It then reloads the file and
checks every accepted workspace lands in its group. If one does not, it restores the
previous text. Without a terminal, `--assist` exits 2 and points at `--suggest`.

In iTerm2, ungrouped sessions get a tab group of their own, placed last. It is named `misc`
unless `[iterm] ungrouped_group` names another, and it has a neutral grey that is not in the
palette. A configured `[group]` with that same path is a configuration error. The document
and `tidepool list` do not change: those sessions still have `group: []`.

## 2. Findings

### Read (2026-12-10)

- `docs/DESIGN.md` (all of it). D29 and D30 are in section 2 and confirmed.
  `decisions/2026-12-10-group-assistant.md` was also read; the brief restates its choices.
- `docs/SANDY-CONTRACTS.md` §1. Each `sandboxes[]` entry has `name`, `workspace_path`
  (`null` for a legacy sandbox, and then `workspace_exists` is `null` too),
  `workspace_exists` and `last_used_at`. `sandboxes[]` lists every sandbox, running or not.
  When `docker_reachable` is `false`, `running_containers` is `null`, but nothing in the
  contract says `sandboxes[]` is then empty. The survey therefore uses `sandboxes[]` from
  such a host too, and a fixture covers it.
- The existing code, against which this plan is written:
  - `tidepool/printstate.py` validates only the `sandboxes[]` entries that a daemon
    container joins. `tests/test_printstate.py` `ShapeTest.test_unused_entries_not_validated`
    pins this: an unjoined sandbox with `agents: 5` must not fail the host, and the result
    must **equal** the result without it. `ParseTest.test_spec_example_yields_the_daemon_session`
    compares a whole `HostState` with `==`. A new `HostState` field must therefore be left
    out of comparison (`field(default=(), compare=False)`). An unjoined sandbox with a
    badly typed field must never become a host error.
  - `tidepool/gather.py` returns one `HostResult` per host. Its `state` is the parsed
    `HostState`, so the survey reaches `sandboxes[]` through `HostState` with no change to
    gathering.
  - `tidepool/groups.py`: `match_group`, `normalise_path`, `basename`, `parse_group_path`,
    `group_order`, `pattern_problem`.
  - `tidepool/confedit.py` (step 10): `add_match_line`, `workspace_pattern`, `_universal`,
    `_lock`, `replace_file`, `edit_problem`. `edit_problem` compares the fields `path, hosts,
    timeout, display_name, parent_profile`, so the new `Config` field must be added to that
    list.
  - `tidepool/iterm.py` `render_iterm` puts ungrouped sessions last with `"group": null`.
    `tidepool/iterm_tabs.py` `apply_layout` creates or joins a tab group per layout group,
    then removes null-group tabs from any group. `load_layout` requires a tab's `group` to
    be `null` or the `name` of a layout group, and it does not look at a group's `path`.
  - `tests/test_iterm_tabs.py` asserts the exact sequence of fake iTerm2 calls that
    `apply_layout` makes. Any refactor of the regroup must keep that order.
  - `tests/fakes` (`FakeHosts`, `fake_host.py`, `pty_driver.PtyRun`, `fake_iterm2`) are
    enough for this step. No new fake executable is needed.
- `tidepool/start.py`: `read_line` (reads byte by byte and never past the newline),
  `Cancelled`, and the `_ask` pattern. The assistant reuses `read_line` and `Cancelled`.

### Python behaviour checked here (3.13.5; the APIs used are unchanged since 3.9)

- **configparser drops a continuation line that starts with `#` or `;`** (after its
  indentation): `match = x\n        #foo\n        y` reads as `'x\ny'`. A basename pattern
  that starts with `#` or `;` would vanish on a continuation line, so the engine never
  writes one (section 5.3).
- `fnmatchcase("/home/user/dev/forge/a", "*/dev/forge/*")` is true. So are
  `/Users/u/dev/forge/a/b` (deeper; `*` matches `/`) and `/dev/forge/a`.
  `/x/mydev/forge/a` is false. `fnmatchcase("/srv/x", "*/srv/*")` is true. A folder
  pattern therefore also catches deeper workspaces, and the survey check must look for
  them.
- `difflib.unified_diff(a, b, fromfile="f", tofile="f (new)")` yields `--- f`, `+++ f
  (new)`, `@@ -1,2 +1,3 @@` and lines prefixed with ` `, `-` or `+`. The lines keep their
  own terminators. The diff shown is built from this.
- `dataclasses.field(default=(), compare=False)` keeps a field out of `__eq__` (3.7+).

### Dead ends (do not do these)

- **Do not validate every `sandboxes[]` entry strictly inside `parse_print_state`.** It
  would turn a host whose unused sandbox has a stray type into a `bad-shape` host for
  `list`, and it breaks `test_unused_entries_not_validated`. Record per-sandbox problems
  instead (4.1). The survey skips those sandboxes and says why.
- **Do not change the profiles for ungrouped sessions** (no tab colour, and the tag stays
  `tidepool/no group`). D30 is about the tab group. Keeping the profiles as they are keeps
  `profiles-grouped.json` valid and the Profiles menu unchanged.
- **Do not make `render_iterm` default to `misc`.** The pure renderer keeps the old
  behaviour when it is given no name (`ungrouped_group=None`), so its goldens stay valid.
  The CLI always passes the configured name.
- **Do not count a pattern's matches only among ungrouped workspaces.** The check is
  literal (5.3): every surveyed workspace counts. This is the reading of "a pattern that
  would catch a workspace meant elsewhere, or an earlier group claims it". It also keeps
  clusters independent of each other and of the order in which the operator accepts them.
- **Do not send Ctrl-C through `PtyRun`.** It starts the child with `start_new_session=True`
  and hands over the pty slave without the child opening it, so the child has no
  controlling terminal and `\x03` raises no SIGINT. Ctrl-D (end of input) is tested through
  the pty. Ctrl-C is tested at the unit level (a `readline` that raises
  `KeyboardInterrupt`).

### Not checkable here

- iTerm2: where a tab group created after `misc` appears in the tab bar (the script never
  reorders tabs), and how the grey shows. These are Mac checks G3 and G4.
- Real `--print-state light` from Dan's hosts. Whether `sandboxes[]` is filled when Docker
  is unreachable is planned from the contract, not seen. G1 shows real output.

## 3. Files

| File | Change |
|---|---|
| `tidepool/printstate.py` | Add `Sandbox` and `HostState.sandboxes` (compare=False): every `sandboxes[]` entry, with a per-entry problem instead of an exception. |
| `tidepool/survey.py` | **New**, pure. `survey(results)`: surveyed workspaces from `HostResult`s. |
| `tidepool/suggest.py` | **New**, pure. The proposal engine (`propose`), the pattern rules shared with the assistant, and `render_suggest` (the `--suggest` text). |
| `tidepool/assist.py` | **New**. The walk-through (`walk`, with injected `readline` and `out`), and `confirm_and_write`. |
| `tidepool/confedit.py` | Add `GroupEdit`, `Change`, `section_lines`, `apply_change`, `change_problem`, `write_change`. Add `"ungrouped_group"` to `edit_problem`'s field list. |
| `tidepool/config.py` | `[iterm] ungrouped_group`. `Config.ungrouped_group` (default `"misc"`). The clash error. `read_config(path) -> (Config, bytes)`. |
| `tidepool/iterm.py` | `render_iterm(..., ungrouped_group=None)`, `UNGROUPED_COLOR`. |
| `tidepool/iterm_tabs.py` | Extract the pure `plan_regroup` from `apply_layout`, which then carries the plan out. No new imports. |
| `tidepool/cli.py` | `groups` subcommand. `iterm` passes `config.ungrouped_group`. |
| `tests/test_survey.py` | **New**. |
| `tests/test_suggest.py` | **New**. Engine unit tests and the fixture proposal. |
| `tests/test_groups_cli.py` | **New**. `--suggest` end to end, paste-and-list, no-terminal `--assist`, exit codes. |
| `tests/test_assist.py` | **New**. Walk unit tests (scripted readline, StringIO) and write tests (real files). |
| `tests/test_assist_pty.py` | **New**. `--assist` through a pseudo-terminal. |
| `tests/test_misc_group.py` | **New**. Config, layout and script regroup for D30. |
| `tests/fixtures/groups/` | **New**: `host-a.json`, `host-b.json`, `host-m.json`, `tidepool.conf`, `suggest.stdout.txt`, `assist-accept.conf`, `assist-rename.conf`, `assist-split.conf`, `assist-merge.conf` (4.9). |
| `tests/fixtures/iterm/layout-misc.json` | **New** golden (4.9). |
| `tests/fixtures/readme/host-b.json`, `mac.json` | Gain non-running sandboxes (4.9). |
| `tests/fixtures/README.md` | Describe `groups/`, `layout-misc.json` and the readme additions. |
| `tests/test_iterm_cli.py`, `tests/test_docs.py` | The two edits named at the top. |
| `README.md` | "Set up groups" section. `ungrouped_group` under Configure. The misc tab group under iTerm2. |
| `docs/DESIGN.md` | §3 (Shape, code layout), §3.2, §3.5, new §3.9 (4.10). Section 2 untouched. |
| `docs/MAC-CHECKS.md` | Checks G1–G4 and their Results rows. |
| `docs/SANDY-CONTRACTS.md` | One sentence in §1: every `sandboxes[]` entry is now read (by the survey). |

## 4. Interfaces

### 4.1 `tidepool/printstate.py`

```python
@dataclass(frozen=True)
class Sandbox:
    name: str
    workspace_path: Optional[str]      # None: null, or (with problem) a bad value
    workspace_exists: Optional[bool]
    last_used_at: Optional[str]        # as sandy gave it; not converted here
    problem: Optional[str] = None      # e.g. "sandboxes[3].workspace_exists: expected true, false or null, got a string"

@dataclass(frozen=True)
class HostState:
    ...existing fields unchanged...
    sandboxes: Tuple[Sandbox, ...] = field(default=(), compare=False)
```

- Built for every `sandboxes[]` entry, in sandy's order, in **both** returns, including the
  `docker_reachable: false` one. `name` is already validated by the existing loop.
- For each of `workspace_path` (a non-empty string or null), `workspace_exists` (bool or
  null) and `last_used_at` (string or null), the value is taken through the existing
  `_opt_*` helpers inside `try/except ShapeError`. A wrong type, or `""` for
  `workspace_path`, sets that field to `None`. `problem` is set to the first such error's
  `str()` (path and problem). The exception is **never** raised from here.
- Joined sandboxes are still validated strictly by the existing container loop, which runs
  first and raises as before. The new pass must run after it, so the existing errors keep
  their precedence. For the `docker_reachable: false` return it runs before returning.
- The imports stay within `{__future__, dataclasses, json, typing}`
  (`PurityTest.test_printstate_imports_no_io`).

### 4.2 `tidepool/survey.py` (pure)

```python
@dataclass(frozen=True)
class SurveyedWorkspace:
    path: str                      # normalise_path(workspace_path)
    hosts: Tuple[str, ...]         # aliases, in the order of `results` (config order), each once
    last_used_at: Optional[str]    # newest of the readable values, UTC "YYYY-MM-DDTHH:MM:SSZ"; None if none readable

@dataclass(frozen=True)
class Survey:
    workspaces: Tuple[SurveyedWorkspace, ...]   # sorted by path (code point)
    answered: Tuple[str, ...]                   # aliases with a state, in results order
    failed: Tuple[Tuple[str, str, str], ...]    # (alias, error kind, error message), in results order
    warnings: Tuple[Tuple[str, str], ...]       # (alias, text), in results order

def survey(results: Sequence[HostResult]) -> Survey
```

- A sandbox is kept when `problem is None`, `workspace_exists is True` and `workspace_path`
  is not `None`. `False` or `None` existence and a `null` path are skipped silently (D29,
  decision 5).
- A sandbox with a `problem` is skipped with a warning: `"{problem}; that sandbox is left
  out"`.
- `last_used_at` goes through `utctime.normalize_sandy_time`. An unreadable value counts as
  unknown, with no warning (step 11 shows no times). "Newest" compares the normalised
  strings, which sort as times.
- A host's `docker_reachable` value plays no part.

### 4.3 `tidepool/suggest.py` (pure)

```python
FOLDER = "folder"; STEM = "stem"; SPLIT = "split"
UNGROUPED_DEFAULT = "misc"     # re-exported from config for convenience is fine
MIN_STEM = 3

@dataclass(frozen=True)
class Cluster:
    name: str                          # a group path text; proposals give one part
    kind: str                          # FOLDER, STEM or SPLIT
    key: str                           # FOLDER: "dev/forge"; STEM: "sandy"; SPLIT: the name it was split from
    workspaces: Tuple[str, ...]        # normalised paths, sorted
    patterns: Tuple[str, ...]
    notes: Tuple[str, ...]             # reasons, in the order they arose (5.3, 5.4)

@dataclass(frozen=True)
class Proposal:
    clusters: Tuple[Cluster, ...]
    ungrouped: Tuple[str, ...]                 # candidates in no cluster, sorted
    unplaceable: Tuple[Tuple[str, str], ...]   # (path, reason), sorted by path
    grouped: int                               # surveyed workspaces the configuration already groups

def folder_key(path: str) -> Tuple[str, ...]            # 5.2
def stem(base: str) -> Optional[str]                     # 5.2
def propose(paths: Sequence[str], rules: Sequence[GroupRule],
            ungrouped_group: str) -> Proposal
def cluster_patterns(kind: str, key: str, members: Sequence[str],
                     all_paths: Sequence[str], rules: Sequence[GroupRule]
                     ) -> Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[Tuple[str, str], ...]]
    # (patterns, notes, dropped (path, reason)); 5.3. Used by propose and by the assistant.
def unique_name(wanted: str, taken: Collection[str]) -> str   # 5.4
def taken_names(rules: Sequence[GroupRule], ungrouped_group: str) -> Set[str]
def render_suggest(proposal: Proposal, survey: Survey, ungrouped_group: str) -> str   # 5.6
```

`paths` passed to `propose` are the survey's paths (already normalised and sorted).

### 4.4 `tidepool/assist.py`

```python
def walk(proposal: Proposal, survey: Survey, config: Config,
         readline: Callable[[], Optional[str]], out: TextIO) -> Change
    # raises start.Cancelled on end of input; KeyboardInterrupt propagates
def show_diff(old_text: str, new_text: str, config_path: str, out: TextIO) -> None
def confirm_and_write(config_path: str, original: bytes, change: Change,
                      survey_paths: Sequence[str], readline, out: TextIO,
                      err: TextIO) -> int     # exit status: 0, 1; raises Cancelled
```

### 4.5 `tidepool/confedit.py` additions

```python
@dataclass(frozen=True)
class GroupEdit:
    path: Tuple[str, ...]          # the group
    patterns: Tuple[str, ...]      # added, in order
    workspaces: Tuple[str, ...]    # what must land in `path` afterwards
    new: bool                      # True: a new section at the end; False: added to an existing group's match

@dataclass(frozen=True)
class Change:
    edits: Tuple[GroupEdit, ...]   # in the order the operator made them

def section_lines(path: Tuple[str, ...], patterns: Sequence[str]) -> List[str]
    # ["[group A/B]", "match = p1", "        p2", ...]  (no terminators)
def apply_change(text: str, change: Change) -> str
def change_problem(old_text: str, new_text: str, change: Change,
                   survey_paths: Sequence[str], path: str) -> Optional[str]
def write_change(config_path: str, original: bytes, change: Change,
                 survey_paths: Sequence[str]) -> Tuple[int, str]   # (0 or 1, message line)
BACKUP_SUFFIX = ".bak"
```

### 4.6 `tidepool/config.py`

- `Config.ungrouped_group: str = "misc"`, as the `/`-joined text of a valid group path.
- `[iterm]` accepts the key `ungrouped_group`. The value is stripped of surrounding white
  space and must satisfy `parse_group_path`. Otherwise:
  `[iterm]: ungrouped_group must be a group name (parts of letters, digits and _ . + -,
  separated by /), not 'x y'` (the raw value through `repr`).
- After all sections are read, a configured group whose path equals
  `parse_group_path(ungrouped_group)` is an error. When `ungrouped_group` is not set:
  `[group misc]: misc is also the iTerm2 tab group for ungrouped sessions (the default of
  [iterm] ungrouped_group); rename the group, or set ungrouped_group to another name`.
  When it is set to `NAME`: `[group NAME]: NAME is also the iTerm2 tab group for ungrouped
  sessions ([iterm] ungrouped_group = NAME); rename one of them`. Only equality counts
  (D30). A group `misc/x`, or `misc` as the ancestor of a configured group, is allowed.
- `read_config(path) -> Tuple[Config, bytes]` reads the bytes once and parses
  `_universal(text)` (move `_universal` to `config.py`, or import it). Missing file,
  directory, bad UTF-8 and other OS errors raise the same `ConfigError` texts as
  `load_config`. `load_config` may call it. Used by `--assist`, which must plan from the
  same bytes it later compares.

### 4.7 `tidepool/iterm.py`

```python
UNGROUPED_COLOR = (142, 142, 147)     # neutral grey; not in PALETTE (test asserts)
def render_iterm(document, *, ..., ungrouped_group: Optional[str] = None) -> Rendered
```

With `ungrouped_group` set, and when at least one ungrouped session got a profile:

- each ungrouped tab's `"group"` is `ungrouped_group`;
- `layout["groups"]` ends with `{"name": ungrouped_group, "path": [], "color": {"r": 142,
  "g": 142, "b": 147}}`. `path` is `[]` because that is what "ungrouped" means in the
  document.

Ungrouped tabs stay last. Profiles do not change. Without ungrouped tabs, no entry is
added. If `ungrouped_group` equals the name of a layout group present, `render_iterm`
raises `ValueError`. That cannot happen from the CLI: the config forbids it, carried
sessions are re-matched with the current rules, and only configured paths become a
session's `group`.

The layout's `layout_version` stays 1. The change is additive in form: a new group entry,
and a tab whose `group` names it. `refresh_argv` stays the last key.

### 4.8 `tidepool/iterm_tabs.py`

```python
def plan_regroup(layout, current, existing):
    """Regroup actions, in the order to carry them out.

    layout: a loaded layout. current: {guid: group_id or None} for the layout's tabs that
    are in the tidepool window. existing: {name: group_id}, the first tab group of each
    name in that window.
    Returns a list of tuples:
      ("create", name, [guid, ...], (r, g, b))
      ("add", guid, name)
      ("remove", guid)
    """
```

It must reproduce today's order exactly:
1. For each layout group in order, take its members (layout tabs, in layout order, with
   that `group`, present in `current`), skipping a group with none. Then:
   - the name is not in `existing` and was not created earlier in this plan: one
     `create` with all members;
   - otherwise: an `add` for each member whose `current` group id is not that group's id.
2. Then a `remove` for each layout tab, in order, whose `group` is `None` and whose
   `current` group id is not `None`.

`apply_layout` builds `current` and `existing` from the window
(`tab.tab_group.group_id if tab.tab_group else None`; `existing` from `window.tab_groups`
with `setdefault`). It then carries out each action, keeping a `groups` dict of name to
`TabGroup` that is updated on `create`, with the same counts. The calls and counts for
every existing `test_iterm_tabs` case stay identical. The script's imports stay
`asyncio, json, os, sys, iterm2`.

### 4.9 Command line and fixtures

```
tidepool groups (--suggest | --assist) [--config PATH]
```

argparse: `sub.add_parser("groups", help="propose groups for your workspaces (--suggest) or
set them up interactively (--assist)")`, with `add_config_option`, and a **required**
mutually exclusive group of `--suggest` ("print proposed [group] sections; writes nothing")
and `--assist` ("walk through the proposal and write the accepted groups to the config
file"). Neither or both is an argparse error (exit 2).

**Fixtures** (`tests/fixtures/groups/`, invented, placeholders only). The print-state files
are minimal schema-4 documents: `schema_version`, `host_id`, `host_id_source`,
`docker_reachable`, `sandboxes` (each with `name`, `workspace_path`, `workspace_exists`,
`agents`, `last_used_at` and one unknown field such as `"path"`), and `running_containers`
(`name`, `sandbox`, `daemon`, `attached_clients`, `started_at`, `updated_at`).

- `host-a.json` (Linux, `docker_reachable: true`). Sandboxes and their `last_used_at`:

  | Workspace | Exists | `last_used_at` |
  |---|---|---|
  | `/home/user/dev/sandy` | true | `2026-12-01T10:00:00Z` |
  | `/home/user/dev/sandy-ui` | true | `2026-11-20T10:00:00Z` |
  | `/home/user/dev/sandy-plugins` | true | `2026-11-01T10:00:00Z` |
  | `/home/user/dev/notes` | true | null |
  | `/home/user/dev/recipes` | true | `2026-10-01T10:00:00Z` |
  | `/home/user/dev/forge/api` | true | `2026-12-02T10:00:00Z` |
  | `/home/user/dev/forge/web` | true | `2026-12-03T10:00:00Z` |
  | `/home/user/dev/tidepool` | true | `2026-12-04T10:00:00Z` |
  | `/home/user/dev/zork` | true | `2026-09-15T10:00:00Z` |
  | `/home/user/dev/gone` | **false** | – |
  | null (legacy) | null | – |

  Running daemon sessions: `sandy`, `sandy-ui`, `notes`, `tidepool`.
- `host-b.json` (Linux, **`docker_reachable: false`**, `running_containers: null`).
  Sandboxes: `/home/user/dev/sandy-ui` (true, `2026-12-05T10:00:00Z`: newer than host-a's,
  the same path on two hosts), `/home/user/dev/blog`, `/home/user/work/acme/site`,
  `/home/user/work/acme/app`, `/home/user/work/acme/sandy-ui` (all true).
- `host-m.json` (macOS paths). Sandboxes: `/Users/user/dev/forge/cli`,
  `/Users/user/dev/forge/web/old`, `/Users/user/dev/sandy`, `/Users/user/scratch` (all
  true). All four run as daemon sessions.
- `host-c` is not a file: the tests give it `exit=255` (unreachable).
- `tidepool.conf`:

  ```ini
  [tidepool]
  timeout = 10

  # remote hosts
  [host host-a]
  [host host-b]
  [host host-m]
  [host host-c]

  # hand-written groups
  [group tools]
  match = tidepool
          ; a comment inside the value
          /opt/*/tools-*

  [group research]
  # no match yet
  ```

  It ends with a newline after `# no match yet`.
- `suggest.stdout.txt`: the exact `--suggest` stdout for these hosts and this config. It is
  written by hand from 5.6, and it is the text in section 5.7.
- `assist-*.conf`: the expected files after the pty runs in 6.2, written by hand from 5.5.
- `tests/fixtures/iterm/layout-misc.json`: `layout-grouped.json`, with the `beta` tab's
  `"group"` changed to `"misc"` and a third group
  `{"name": "misc", "path": [], "color": {"r": 142, "g": 142, "b": 147}}` appended. It is
  written by hand. The test is `render_iterm(grouped document, tidepool_command=
  ["/usr/local/bin/tidepool"], ungrouped_group="misc")` through `dumps_json`, with the same
  call as the `layout-grouped.json` golden plus `ungrouped_group`.
- `tests/fixtures/readme/host-b.json` gains two sandboxes, `forge-api-...`
  `/home/user/dev/forge/api` and `forge-web-...` `/home/user/dev/forge/web` (exists true,
  not running). `tests/fixtures/readme/mac.json` gains `/Users/user/dev/forge/cli` (exists
  true, not running). The slugs use made-up hex like the others.

### 4.10 Documentation content

- **README**:
  - **"Set up groups"**: what `--suggest` and `--assist` do, and what is skipped
    (workspaces that no longer exist, legacy sandboxes, workspaces already in a group).
    How patterns are chosen, and that exact paths are used when a pattern would catch
    something else. That nothing is written without the diff and a yes, and that the
    `.bak` is kept.
  - A `console` example of `tidepool groups --suggest` with the README fixtures. Its
    output is in 5.7. The existing README test runs it.
  - In Configure, `ungrouped_group` in `[iterm]`, with an `ini` block such as
    `[iterm]\nungrouped_group = other`. `test_ini_blocks_load` loads it.
  - In "Open sessions in iTerm2": ungrouped sessions are in the `misc` tab group, last,
    grey. A `[group misc]` is then an error unless `ungrouped_group` is changed.
- **DESIGN**:
  - §3 shape paragraph and code layout: `groups` subcommand, `survey.py`, `suggest.py`,
    `assist.py`.
  - §3.2: `[iterm] ungrouped_group` and its error. The writers of the file are
    `tidepool start` (one line) and `tidepool groups --assist` (3.9), plus the backup
    `tidepool.conf.bak` beside it. Replace "the only time tidepool writes the file".
  - §3.5:
    - "Groups and colours": ungrouped sessions in the `ungrouped_group` tab group, last,
      colour `(142, 142, 147)`. Replaces "in no tab group".
    - Layout: the ungrouped group entry with `path: []`.
    - Script step 4: a tab whose layout group is `null` (a layout written before step 11)
      is still taken out of any group; `plan_regroup`.
  - New §3.9 `tidepool groups`: the survey (4.2), the engine (5.2–5.4), the output (5.6),
    the walk (5.5) and the write (5.8).
- **MAC-CHECKS**: G1–G4 (7.2), in a new `## tidepool groups` section before `## Results`,
  with rows G1–G4 added to the Results table.

## 5. Behaviour and edge cases

### 5.1 Candidates

`all_paths` is every surveyed path. `grouped` counts the paths where
`match_group(rules, p) != ()`. The remaining paths are the **candidates**. A candidate
whose path has a control character (`[\x00-\x1f\x7f]`) goes to `unplaceable` with
`has a control character, so it cannot be written in tidepool.conf` and takes no further
part. It still counts in `all_paths` for the checks.

### 5.2 Clusters

**Folder key.** Split the normalised path into parts `p1..pn`. The home length `h` is `2`
when `n >= 2` and `p1` is `home` or `Users`; `1` when `p1` is `root`; else `0`. The parent
parts below home are `p(h+1)..p(n-1)`. The key is the last two of them, or the last one if
there is only one, or `()` if there are none (a workspace directly in the home folder, or
`/x`). A key is **usable** when it is non-empty and no part has white space, `*`, `?`, `[`
or a control character. Examples:

| Path | Key |
|---|---|
| `/home/user/dev/forge/api` | `(dev, forge)` |
| `/Users/user/dev/x` | `(dev,)` |
| `/srv/proj/a` | `(srv, proj)` |
| `/home/user/scratch` | `()` |

**Flat.** A key is flat when more than half of **all** surveyed paths (grouped, unplaceable
and candidates alike) have that key: `2 * count > len(all_paths)`.

**Stem.** The leading run of `[A-Za-z0-9]` of the basename, kept only if it is at least
`MIN_STEM` (3) characters long. Otherwise there is none. Case is kept.
`sandy-ui` gives `sandy`; `sandy_plugins` gives `sandy`; `go-x` gives no stem; `.dotfiles`
gives no stem.

Short stems such as `my` or `go` are usually prefixes, not projects.

**Order of work.**
1. **Folder clusters.** Group the candidates by usable, non-flat key. A key's candidates
   form a cluster when they have at least **two distinct basenames**. (The same project at
   two paths, for example on two hosts, is one workspace for this rule, and D29 says a
   single workspace stays ungrouped.) Kind `FOLDER`, key text `"/".join(key)`.
2. **Stem clusters**, among the candidates not in a folder cluster. Group them by stem. A
   stem's candidates form a cluster when they have at least two distinct basenames. Kind
   `STEM`, key = the stem.
3. **Patterns** for each cluster with `cluster_patterns` (5.3). Dropped members go to
   `unplaceable`. A cluster left with fewer than two distinct basenames is dropped: its
   remaining members go back to `ungrouped`.
4. **Order**: folder clusters sorted by the text of their folder pattern
   (`*/` + key + `/*`), then stem clusters sorted by stem.
5. **Names** in that order (5.4).

Members are always sorted by path (code point).

### 5.3 Patterns (`cluster_patterns`)

**Candidate patterns.**
- `FOLDER`: one, `"*/" + key + "/*"`. Its members are all the cluster's workspaces.
- `STEM` and `SPLIT`: one per distinct basename, in sorted order. Its members are the
  cluster's workspaces with that basename. A basename that contains `*`, `?` or `[`, or
  starts with `#` or `;`, has no candidate pattern: its members go straight to exact paths
  with the note `BASENAME cannot be written as a pattern, so exact paths are used`. White
  space in a basename is written `?`.

**The literal check.** A pattern is good when every path in `all_paths` that it matches is
one of its members. Matching is by the rule of 3.4: a pattern with `/` is tested against
the path, any other against the basename, with `fnmatchcase`. When a pattern is not good,
it is replaced, in place, by the exact paths of its members. The note is `PATTERN would
also catch PATH, so exact paths are used`, or `... catch PATH and K more, ...` when K more
paths are caught. `PATH` is the first offending path in sorted order. When the configured
rules already group `PATH`, ` (in group G)` follows it.

**Exact paths.** These are `confedit.workspace_pattern(path)`: the normalised path with
white space written `?`. When that is `None` (the path has `*`, `?` or `[`), the member is
dropped with `contains * ? or [, so no pattern can name it`. When the exact pattern itself
fails the literal check (possible only through a `?`), the member is dropped with `PATTERN
would also catch PATH`. Exact paths replacing one candidate are sorted by path. Duplicate
patterns are dropped, keeping the first.

**Final check.** With `rules + earlier clusters' rules + this cluster` (for a merge, with
the patterns added to that group in place), every remaining member must have
`match_group` equal to the cluster's group. A member that does not is dropped with `group G
comes first and claims it`. Given 5.1 and the literal check this cannot happen in a
proposal, but the assistant's merge uses the same function and it is tested directly.

`cluster_patterns` returns `(patterns, notes, dropped)`. Dropped paths are
`(path, reason)`.

### 5.4 Names

- **Wanted name:** for `FOLDER`, the last key part; for `STEM`, the stem; for `SPLIT`, the
  original's name plus `-2`. Then:
  - every character outside `[A-Za-z0-9_.+-]` is changed to `-`;
  - leading `.`, `+` and `-` are stripped;
  - the result is cut to 64 characters;
  - an empty result becomes `group`.
- **Taken:**
  - every path of `group_order(rules)` joined with `/` (configured groups and their
    ancestors);
  - `ungrouped_group`;
  - every name already given in this proposal or walk, whether accepted or still pending.
- **`unique_name`**: the wanted name, else `NAME-2`, `NAME-3` and so on, the base cut so
  the whole stays within 64 characters.

### 5.5 The walk (`--assist`)

The walk keeps a queue of clusters (the proposal's, in order), the list of `GroupEdit`s and
the taken names. For each cluster it prints:

```

Group 1 of 3: forge (3 workspaces in folder dev/forge)
  1  /Users/user/dev/forge/cli  (host-m)
  2  /home/user/dev/forge/api  (host-a)
  3  /home/user/dev/forge/web  (host-a)
  match = /Users/user/dev/forge/cli
          /home/user/dev/forge/api
          /home/user/dev/forge/web
  note: */dev/forge/* would also catch /Users/user/dev/forge/web/old, so exact paths are used
[a]ccept, [r]ename, [s]plit, [m]erge into a configured group, or s[k]ip: 
```

- **The header.** `N of M` counts the queue as it is now. The description is `in folder
  KEY`, `named STEM*` or `split from NAME`. Paths and names go through `printable`.
- **Answers.** Answers are stripped and compared lower-case. `a`/`accept`, `r`/`rename`,
  `s`/`split`, `m`/`merge`, `k`/`skip`. Anything else, including an empty line, prints
  `  type a, r, s, m or k` and asks again.
- **Accept.** Adds `GroupEdit(path=parse_group_path(name), patterns, workspaces,
  new=True)`.
- **Rename.**
  - Prompt `New name (Enter keeps NAME): `. Enter returns to the menu.
  - Refusals, after which it asks again:
    - `  not a group name: parts of letters, digits and _ . + -, separated by /`;
    - `  NAME is the iTerm2 tab group for ungrouped sessions ([iterm] ungrouped_group)`;
    - `  NAME is taken by a configured or proposed group`.
  - On success the cluster is shown again with its new name. A nested path such as
    `sandy/extras` is allowed.
- **Split.**
  - Prompt `Numbers of the workspaces to take out (Enter for none): `. The answer is
    numbers separated by spaces or commas, each from 1 to N. Enter returns to the menu.
  - A number out of range, or something that is not a number:
    `  type numbers from 1 to N, such as 1 3`, and ask again.
  - Taking out every workspace: `  that takes out every workspace; to leave them all
    ungrouped, skip`, and ask again.
  - Otherwise the remaining cluster keeps its name and kind, and its patterns are
    recomputed with `cluster_patterns`. A folder pattern then usually catches the
    workspaces taken out and falls back to exact paths, with the note.
  - The ones taken out become a new `SPLIT` cluster, inserted directly after the current
    one. Its name is `unique_name(NAME + "-2")` and its patterns come from
    `cluster_patterns(SPLIT, ...)`. It prints `  NEWNAME is proposed next for the ones
    taken out`.
  - Dropped members print their reasons as `  note:` lines. The current cluster is shown
    again.
- **Merge.**
  - With no configured groups: `  no groups are configured to merge into` and the menu.
  - Otherwise it lists `Configured groups:`, then `  i  PATH` for `config.groups` in file
    order, then the prompt `Merge into [1-N, Enter to go back]: `. A number or an exact
    path is accepted. Otherwise `  type a number from 1 to N, or a group's name` and ask
    again.
  - The patterns are the cluster's current ones (already literal-checked). They go through
    the final check of 5.3 against the rules as edited so far, with these patterns appended
    to that group in place. Patterns the group already has are not added again.
  - It adds `GroupEdit(path, patterns, workspaces, new=False)` and prints `  merged into
    PATH`, then the next cluster.
- **Skip.** Nothing is added.
- **End of input (Ctrl-D)** at any prompt raises `Cancelled`. Ctrl-C raises
  `KeyboardInterrupt`. Neither writes anything.

After the queue, `walk` returns `Change(tuple(edits))`.

### 5.6 `--suggest` text (`render_suggest`)

All path text goes through `printable`. Plurals are `1 group`, `2 groups`, `1 workspace`
and so on. Lines, in order:

1. `# tidepool groups --suggest: {G groups} proposed from {W workspaces} on {H hosts}`. W
   counts all surveyed paths. H counts the hosts that answered.
2. `# {grouped} already in a group, {left} left ungrouped`, where left is
   `len(ungrouped) + len(unplaceable)`.
3. Only when some host failed: `# not surveyed: A, B (did not answer); the patterns were
   not checked against their workspaces`.
4. `# add the sections below at the end of tidepool.conf, or run tidepool groups --assist`
   when there are clusters, else `# nothing to propose`.
5. For each cluster:
   - a blank line;
   - `# NAME: {N workspaces} DESCRIPTION`;
   - `# note: TEXT` for each note;
   - `#   PATH  (HOST, HOST)` for each member;
   - then `section_lines` (`[group NAME]`, `match = P1`, then `        P2` and so on, with
     eight spaces).
6. When any are left: a blank line, then `# left ungrouped (in iTerm2, the
   {ungrouped_group} tab group):`, then for every path of `ungrouped` and `unplaceable`,
   merged and sorted, `#   PATH  (HOSTS)`, with `: REASON` added for an unplaceable one.

Every line ends with `\n`. There is nothing else on stdout. On stderr, through
`printable`, come `tidepool: ALIAS: KIND: MESSAGE` for each failed host and `tidepool:
ALIAS: warning: TEXT` for each survey warning, in host order.

**Exit status:**
- `0` when every host answered;
- `1` when at least one did not (the proposal is still printed);
- `2` for a configuration error;
- `130` on Ctrl-C (the existing handler in `main`).

### 5.7 Expected `--suggest` outputs

**Fixture set** (hosts `host-a`, `host-b`, `host-m`, `host-c` unreachable; config 4.9).
There are 17 surveyed paths, and key `(dev,)` holds 9 of them, which is flat. The
`suggest.stdout.txt` golden is:

```
# tidepool groups --suggest: 3 groups proposed from 17 workspaces on 3 hosts
# 1 already in a group, 6 left ungrouped
# not surveyed: host-c (did not answer); the patterns were not checked against their workspaces
# add the sections below at the end of tidepool.conf, or run tidepool groups --assist

# forge: 3 workspaces in folder dev/forge
# note: */dev/forge/* would also catch /Users/user/dev/forge/web/old, so exact paths are used
#   /Users/user/dev/forge/cli  (host-m)
#   /home/user/dev/forge/api  (host-a)
#   /home/user/dev/forge/web  (host-a)
[group forge]
match = /Users/user/dev/forge/cli
        /home/user/dev/forge/api
        /home/user/dev/forge/web

# acme: 3 workspaces in folder work/acme
#   /home/user/work/acme/app  (host-b)
#   /home/user/work/acme/sandy-ui  (host-b)
#   /home/user/work/acme/site  (host-b)
[group acme]
match = */work/acme/*

# sandy: 4 workspaces named sandy*
# note: sandy-ui would also catch /home/user/work/acme/sandy-ui, so exact paths are used
#   /Users/user/dev/sandy  (host-m)
#   /home/user/dev/sandy  (host-a)
#   /home/user/dev/sandy-plugins  (host-a)
#   /home/user/dev/sandy-ui  (host-a, host-b)
[group sandy]
match = sandy
        sandy-plugins
        /home/user/dev/sandy-ui

# left ungrouped (in iTerm2, the misc tab group):
#   /Users/user/dev/forge/web/old  (host-m)
#   /Users/user/scratch  (host-m)
#   /home/user/dev/blog  (host-b)
#   /home/user/dev/notes  (host-a)
#   /home/user/dev/recipes  (host-a)
#   /home/user/dev/zork  (host-a)
```

The exit status is 1, because host-c failed. stderr starts `tidepool: host-c: unreachable:
`.

**README fixtures** (host-a, host-b, the local mac, with the README's config). There are 8
surveyed paths, and `(dev,)` holds 4, which is not flat, but its only candidate is `notes`.
The README `console` block is:

```
$ tidepool groups --suggest
# tidepool groups --suggest: 1 group proposed from 8 workspaces on 3 hosts
# 3 already in a group, 2 left ungrouped
# add the sections below at the end of tidepool.conf, or run tidepool groups --assist

# forge: 3 workspaces in folder dev/forge
#   /Users/user/dev/forge/cli  (mac)
#   /home/user/dev/forge/api  (host-b)
#   /home/user/dev/forge/web  (host-b)
[group forge]
match = */dev/forge/*

# left ungrouped (in iTerm2, the misc tab group):
#   /home/user/dev/notes  (host-a)
#   /home/user/scratch  (host-b)
```

The implementer re-derives both by hand from 5.1–5.6 and must not paste program output.
If the derivation disagrees with this plan, the plan's rule wins and the disagreement is
reported.

### 5.8 Writing (`apply_change`, `change_problem`, `write_change`)

**`apply_change`:**
1. First the `new=False` edits in order: for each pattern, `add_match_line(text, path,
   pattern)`. Successive patterns of one group stack after each other, because each added
   line becomes the value's last line.
2. Then the `new=True` edits, appended at the end. If the text is non-empty and does not
   end with a line terminator, the terminator of its first line (or `\n`) is added. The
   terminator used is the file's first line terminator (`\r\n`, `\r` or `\n`), or `\n`
   when it has none. For each new group it appends that terminator (a blank line), then
   `section_lines` joined and ended with it.

Example (accept all three in the fixture): the file plus

```

[group forge]
match = /Users/user/dev/forge/cli
        /home/user/dev/forge/api
        /home/user/dev/forge/web

[group acme]
match = */work/acme/*

[group sandy]
match = sandy
        sandy-plugins
        /home/user/dev/sandy-ui
```

**`change_problem`**: `None`, or the first problem among the following.
- Either text fails `parse_config(_universal(...))`.
- `path`, `hosts`, `timeout`, `display_name`, `parent_profile` or `ungrouped_group`
  differ.
- The old groups are not a prefix of the new ones (by path).
- An old group's patterns are not its old patterns followed by exactly the patterns its
  `new=False` edits added, in order.
- The groups after the prefix are not exactly the `new=True` edits' `(path, patterns)`, in
  order.
- Some edit workspace has `match_group(new) != edit.path`.
- Some other surveyed path has `match_group(new) != match_group(old)`.

**`write_change(config_path, original, change, survey_paths)`:**
1. `real = os.path.realpath(config_path)`. Then `fd = _lock(real)` (the step 10 lock) and
   read the bytes under the lock.
2. If the bytes differ from `original`: `(1, "tidepool: C changed while the assistant ran;
   not changed (run tidepool groups --assist again)")`.
3. Decode them. Build the new text with `apply_change` and run `change_problem`. On a
   problem: `(1, "tidepool: could not make the change safely (PROBLEM); C not changed")`.
4. **Backup.** `replace_file(config_path + ".bak", original, mode)`, where `mode` is the
   config's mode. It goes beside the path the operator gave (the default is
   `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf.bak`, as D29 names it), not beside a link's
   target. It overwrites any earlier `.bak`. If it fails, nothing else is written.
5. `replace_file(real, new_bytes, mode)`. A symbolic link stays a link.
6. **Re-load** the file from disk (`read_config(config_path)`) and check every edit's
   workspaces land in `edit.path`. If one does not, or the re-load fails, restore with
   `replace_file(real, original, mode)` and return `(1, "tidepool: after writing, PATH
   would not be in group G; C restored to its previous text")`, or the load error in place
   of that clause.
7. On success: `(0, "tidepool: wrote C (the previous text is in C.bak); run tidepool iterm,
   or press the refresh key, to see the new groups")`.
8. An `OSError` anywhere gives `(1, "tidepool: cannot write P: ERR; C not changed")`, where
   P is the path that failed. If it happens after step 5, the restore is attempted too.

`C` is `printable(config_path)`. The lock is released in `finally`.

**`confirm_and_write`:**
1. If `change.edits` is empty: err gets `tidepool: nothing to change; C not changed`, and
   it returns 0.
2. Otherwise `show_diff` writes `difflib.unified_diff(old.splitlines(True),
   new.splitlines(True), fromfile=C, tofile=C + " (new)")` to `out`, each line through
   `printable` on its content, with `\n` endings.
3. It asks `Write this to C? [y/N]: `. `y` or `yes` (any case) calls `write_change` and
   prints its message on err, then returns its status. Anything else prints `tidepool: C
   not changed` and returns 0. End of input raises `Cancelled`.

### 5.9 `tidepool groups` in `cli.py`

1. Resolve the path and `read_config` it. A `ConfigError` exits 2 with `tidepool: {e}`, as
   the other commands do.
2. `--assist` and `not os.isatty(0)`: stderr gets `tidepool: groups: --assist asks
   questions on a terminal; without one, use tidepool groups --suggest`, and it exits 2.
   Nothing is gathered.
3. `gather(config.hosts, config.timeout)`, then `survey`, then
   `propose([w.path for w in survey.workspaces], config.groups, config.ungrouped_group)`.
4. `--suggest`: stdout `render_suggest(...)`, stderr the failures and warnings, exit
   0 or 1 (5.6).
5. `--assist`: stderr the failures and warnings, the same lines as `--suggest`. Then:
   - with no clusters: `tidepool: no groups to propose; C not changed`, exit 0;
   - otherwise `walk` (stdout, `read_line`), then `confirm_and_write`, whose status is the
     exit status;
   - `Cancelled` prints `tidepool: groups: cancelled; C not changed` and exits 130;
   - `KeyboardInterrupt` goes to `main`'s handler (130).

   Host failures do not change the exit status of `--assist`: the operator saw them before
   the walk.

`_iterm` passes `ungrouped_group=config.ungrouped_group` to `render_iterm`. `confedit`
`edit_problem` adds `"ungrouped_group"` to its field list.

### 5.10 Things that are easy to get wrong

- The literal check covers **all** surveyed paths, the grouped ones included. A basename
  pattern that is shared with a grouped workspace falls back to exact paths with
  `(in group G)`.
- Folder patterns also catch deeper paths (`*` matches `/`). That is how
  `*/dev/forge/web/old` defeats `*/dev/forge/*` in the fixture.
- A `docker_reachable: false` host's `sandboxes[]` are still surveyed (host-b).
- `--assist` plans from the bytes it read and refuses to write if the file changed. It never
  re-plans silently.
- The `.bak` is written **before** the config, and the config only if the backup succeeded.
- `plan_regroup` must keep the exact call order the existing fake iTerm2 tests assert.
- Proposed and renamed names may never equal `ungrouped_group`. If they did, the written
  file would be a configuration error. `change_problem` would also catch it, because the
  edited file would not parse.
- `render_iterm` adds the ungrouped group entry only when an ungrouped tab exists.
  `load_layout` would refuse a tab naming a group that is not listed.

## 6. Tests

Everything runs here against fakes: the fake `ssh` of `tests/fakes` serving the fixtures,
fake iTerm2, real pseudo-terminals and temporary directories. It runs with the **real**
parser, config loader, matcher, engine, CLI and file writing. Nothing touches a real host,
ssh, sandy, iTerm2 or a real config. What only the Mac can show is in 7.2.

### 6.1 Acceptance criteria -> tests

| # | Criterion (brief, then added) | Tests | Proof |
|---|---|---|---|
| A1 | The survey's entries from multi-host fixtures, exactly: a host that fails, sandboxes not on disk, a legacy `null` path, the same path on two hosts, a Docker-unreachable host | `test_survey.SurveyTest.test_fixture_entries`: `gather` with FakeHosts (host-a, host-b, host-m, host-c unreachable) then `survey`. The 17 `SurveyedWorkspace`s are compared whole, including `/home/user/dev/sandy-ui` with hosts `("host-a", "host-b")` and `last_used_at` `2026-12-05T10:00:00Z`, `notes` with `None`, no `gone` and no legacy entry. `answered == ("host-a", "host-b", "host-m")`, and `failed` has host-c `unreachable`. Also `test_survey.SurveyTest.test_normalises_and_dedupes` (pure HostResults: `/home/user/x/` and `/home/user/x` on one host give one entry and one host) and `test_problem_sandbox_warned_and_skipped` | fake ssh; real gather and parser |
| A2 | Proposal clusters, names, patterns and caught workspaces, exactly | `test_suggest.FixtureTest.test_proposal`: `propose` on the fixture survey. The three `Cluster`s are compared whole (5.7), as are `ungrouped`, `unplaceable == ()` and `grouped == 1`. Plus `test_patterns_catch_exactly_members`: for every cluster, the set of surveyed paths matched by its patterns equals its workspaces | pure, real matcher |
| A3 | A pattern that would over-catch falls back to exact paths, with its reason | `FixtureTest.test_proposal` (forge folder note, sandy `sandy-ui` note), `test_suggest.PatternTest.test_folder_overcatch_deeper_path`, `test_basename_shared_with_grouped_workspace` (note ends `(in group tools)`), `test_and_k_more` | pure |
| A4 | Workspaces already grouped are not proposed | `FixtureTest.test_proposal` (`/home/user/dev/tidepool` in no cluster, `grouped == 1`), `test_suggest.CandidateTest.test_grouped_left_out` | pure |
| A5 | Path-only clustering rules: parent folder first, then stem; a flat folder is not a cluster by itself; a single workspace is not a cluster | `test_suggest.ClusterTest`: `test_folder_key_table` (the 5.2 table plus `/root/a/b`, `/x`, `/`), `test_flat_more_than_half` (exactly half is not flat: 4 of 8 clusters; 5 of 9 is flat), `test_flat_folder_still_gives_stem_clusters`, `test_one_basename_two_hosts_not_a_cluster` (`/home/user/dev/p` and `/Users/user/dev/p` alone: no cluster), `test_stem_rule` (`sandy-ui`, `sandy_x`, `go-x`, `.dot`, `Sandy` vs `sandy`), `test_clean_folder_pattern` (`*/work/acme/*` kept), `test_order_folder_then_stem` | pure |
| A6 | Proposed names are valid, not configured, unique | `test_suggest.NameTest`: `test_configured_name_gets_suffix` (configured `forge` gives `forge-2`), `test_ancestor_is_taken` (`[group forge/x]` gives `forge-2`), `test_ungrouped_name_taken` (stem `misc` gives `misc-2`; with `ungrouped_group = other`, stem `other` gives `other-2`), `test_sanitised` (folder `my proj` is not usable as a key; folder `v1.0~old` gives `v1.0-old`), `test_cut_to_64` | pure |
| A7 | Unplaceable workspaces | `test_suggest.PatternTest.test_glob_path_dropped` (`/home/user/dev/a[1]` in a folder cluster keeps the folder pattern; in a stem cluster it is dropped with its reason), `test_control_char_unplaceable`, `test_hash_basename_uses_exact_path` (`#tmp`), `test_whitespace_question_mark`, `test_cluster_below_two_after_drops_is_dropped` | pure |
| A8 | The final check drops a member an earlier group claims | `test_suggest.PatternTest.test_earlier_group_claims` (`cluster_patterns` with rules where a group before the target matches a member: member dropped, `group G comes first and claims it`) | pure |
| A9 | `--suggest` prints `[group]` sections with comments, writes nothing | `test_groups_cli.SuggestTest.test_stdout_golden` (stdout equals `suggest.stdout.txt`; exit 1; stderr has the host-c line; the config bytes and mtime are unchanged; no `.bak`), `test_all_answer_exit_0` (without host-c), `test_bad_config_exit_2`, `test_nothing_to_propose` | fake ssh, real CLI |
| A10 | `--suggest` output pasted into the fixture configuration puts each proposed workspace in its proposed group and changes no other session's group | `test_groups_cli.SuggestTest.test_paste_then_list`: config text plus stdout goes to a new file. (a) `parse_config` of it, and for every surveyed path `match_group` is the cluster's group for members, else the old group. (b) `tidepool list --json` before and after: the sessions in clusters (host-a `sandy`, `sandy-ui`; host-m `cli`, `sandy`) move to `forge`/`sandy`, and every other session (`notes`, `tidepool` in `tools`, host-m `old`, `scratch`) keeps its group | fake ssh, real list |
| A11 | `--assist` through a pty: accept, rename, split, merge and skip each give the expected file | `test_assist_pty.WalkTest.test_accept_all` (`assist-accept.conf`), `test_rename` (`assist-rename.conf`), `test_split` (`assist-split.conf`), `test_merge` (`assist-merge.conf`), `test_skip_all_nothing_to_change` (no write prompt, file and inode unchanged, no `.bak`) | real pty, fake ssh, real files |
| A12 | The diff shown matches what is written | in each writing pty test: the output between the walk's last line and the `Write this to` prompt equals `difflib.unified_diff` of the fixture text and the written text, with C names | real pty |
| A13 | Declining writes nothing | `test_assist_pty.WalkTest.test_decline` (accept forge, skip the rest, answer `n`: exit 0, `not changed`, bytes, inode and mtime unchanged, no `.bak`) | real pty |
| A14 | The `.bak` holds the previous text | every writing pty test asserts that `CONF.bak` bytes equal the fixture. `test_assist.WriteTest.test_backup_overwritten_and_mode_kept` (mode 0600 kept on both files) | real files |
| A15 | Comments and continuation lines elsewhere survive byte for byte | the expected files are the fixture plus exactly the added lines. Each test also asserts that `difflib.ndiff` of fixture and result shows only `+` lines (no `-`) | real files |
| A16 | No terminal: exit 2 and no prompt | `test_groups_cli.AssistTest.test_no_terminal` (stdin `/dev/null`: exit 2, the exact stderr line, stdout `""`, fake log empty: nothing gathered) | real CLI |
| A17 | Ctrl-D before the write leaves the file untouched (exit 130) | `test_assist_pty.WalkTest.test_ctrl_d_at_menu` and `test_ctrl_d_at_write_prompt` (send `\x04`: exit 130, the cancelled line, file unchanged, no `.bak`) | real pty |
| A18 | Ctrl-C before the write leaves the file untouched | `test_assist.WalkUnitTest.test_keyboard_interrupt_propagates` (a readline that raises `KeyboardInterrupt`: it propagates out of `walk`, and nothing is written) and `test_groups_cli.AssistTest.test_interrupt_exit_130` (`cli.main` with `walk` patched to raise, stdin patched as a tty: 130, file unchanged) | unit, real files |
| A19 | Writing: locked, re-read, atomic; refuses a changed file; verifies after writing and restores on failure | `test_assist.WriteTest`: `test_replaced_by_rename` (new inode, no temp left), `test_changed_meanwhile_refused`, `test_waits_for_lock` (as step 10's B12), `test_post_write_check_restores` (the re-load in step 6 of `write_change` patched to return the old `Config`, so the check fails after writing: original bytes restored, `.bak` present, status 1, message; patch the name `write_change` calls, not `match_group`, which `change_problem` also uses before writing), `test_unsafe_change_refused` (`apply_change` patched to drop a line: `change_problem` refuses, nothing written), `test_symlink_stays_link` (`.bak` beside the link) | real files |
| A20 | `change_problem` catches each kind of bad edit | `test_assist.ChangeProblemTest` (one subTest per bullet in 5.8) | pure |
| A21 | `apply_change` on awkward files | `test_assist.ApplyTest`: `test_crlf` (appended lines use `\r\n`), `test_no_final_newline`, `test_two_merges_into_one_group_stack`, `test_merge_into_group_without_match` | pure |
| A22 | Walk details | `test_assist.WalkUnitTest` (scripted readline, StringIO): `test_menu_text_exact` (5.5 block), `test_rename_refusals` (invalid, `misc`, a taken name), `test_split_validation` (out of range, all, empty), `test_split_offs_proposed_next` (name `sandy-2`, patterns, count `of 4`), `test_merge_lists_groups_and_accepts_name`, `test_merge_without_groups`, `test_unknown_answer` | unit |
| A23 | Layout: ungrouped sessions in the `misc` tab group, last; the configured name; neutral colour not in the palette | `test_misc_group.LayoutTest.test_golden` (`layout-misc.json`; profiles equal `profiles-grouped.json`), `test_configured_name`, `test_no_ungrouped_no_entry`, `test_color_not_in_palette`, `test_name_clash_raises`, `test_without_name_old_behaviour` (equals `layout-grouped.json`). `test_misc_group.CliTest.test_iterm_writes_misc` (real `tidepool iterm`: `beta` and `zork` tabs have `"group": "misc"`, last group `misc`) and `test_iterm_cli` (the edited assertion) | pure; real CLI |
| A24 | A `[group misc]` with the default name is a configuration error; the configured name likewise; ancestors and nested names allowed | `test_misc_group.ConfigTest`: `test_default_clash` (exact message), `test_configured_clash`, `test_renamed_frees_misc` (`ungrouped_group = other` with `[group misc]`: loads), `test_nested_and_ancestor_allowed` (`[group misc/x]`), `test_invalid_value`, `test_list_exit_2` (`tidepool list` with `[group misc]` exits 2 with the message) | pure; real CLI |
| A25 | The script's regroup puts those tabs into that tab group (pure decision, without iTerm2 objects) | `test_misc_group.RegroupPlanTest` (load the script with the fake module, then call only `plan_regroup` with dicts): `test_misc_created_not_removed`, `test_misc_existing_joined`, `test_null_group_removed` (old layout), `test_order_matches_apply` (the plan for the `layout-grouped.json` cases equals the order `test_iterm_tabs` asserts). `test_misc_group.ApplyTest.test_misc_layout_with_fake` (`apply_layout(layout-misc.json)`: `create_tab_group("misc", [T4], (142,142,147))` last, no `remove_from_tab_group`) and the unchanged `test_iterm_tabs` suite | pure; fake iterm2 |
| A26 | `HostState.sandboxes` | `test_survey.ParseTest`: `test_all_sandboxes_listed` (two-sessions fixture: 3 entries including the non-running `gamma` with `workspace_exists False`), `test_docker_unreachable_keeps_sandboxes`, `test_bad_field_becomes_problem_not_error` (unjoined `workspace_exists: "yes"`: host parses, problem names the path), `test_not_compared` (equality ignores it). The unchanged `test_printstate` suite | pure |
| A27 | README example runs; commands parse; Mac checks complete | the existing `test_docs` (console example runs `tidepool groups --suggest` against the README fixtures; edited count 49 and `11.G1`–`11.G4`) | real CLI, fakes |
| A28 | The script stays import-clean | the existing `StaticTest.test_script_imports` | static |

### 6.2 The pty runs

Each pty run uses `PtyRun([sys.executable, "-m", "tidepool", "groups", "--assist",
"--config", CONF], env=fh.env(TZ="UTC"), cwd=ROOT)`. CONF is a copy of
`fixtures/groups/tidepool.conf` in the temporary folder. The fakes are host-a, host-b and
host-m from the fixtures, and host-c with `exit=255`. Each `expect` waits up to 15 s and
each run up to 60 s. Answers are sent as `b"x\n"` after the matching prompt text has been
seen.

| Test | Answers (cluster order forge, acme, sandy) | Expected file |
|---|---|---|
| `test_accept_all` | `a`, `a`, `a`, `y` | the fixture plus the 5.8 example |
| `test_rename` | forge: `r`, `forge-tools`, `a`; acme `k`; sandy `k`; `y` | the fixture plus `\n[group forge-tools]\nmatch = /Users/user/dev/forge/cli\n        /home/user/dev/forge/api\n        /home/user/dev/forge/web\n` |
| `test_split` | forge `k`; acme `k`; sandy: `s`, `3 4`, `a`; then sandy-2 (shown as `Group 4 of 4`): `r`, `sandy/extras`, `a`; `y` | the fixture plus `\n[group sandy]\nmatch = sandy\n\n[group sandy/extras]\nmatch = sandy-plugins\n        /home/user/dev/sandy-ui\n` |
| `test_merge` | forge: `m`, `1` (tools); acme: `m`, `research`; sandy `k`; `y` | the fixture with three lines `        /Users/user/dev/forge/cli`, `        /home/user/dev/forge/api`, `        /home/user/dev/forge/web` after `        /opt/*/tools-*`, and `match = */work/acme/*` directly after `[group research]` (before `# no match yet`) |

In `test_split`, the remaining `sandy` cluster has workspaces `/Users/user/dev/sandy` and
`/home/user/dev/sandy`. Its basename pattern `sandy` catches only those two, so it is kept.
That leaves one distinct basename, which is allowed after a split. The split-off cluster
has `sandy-plugins`, then `/home/user/dev/sandy-ui` (its `sandy-ui` basename would catch
the acme one).

After each writing run the test asserts:
- the exit status is 0;
- `CONF` equals the expected golden;
- `CONF.bak` equals the fixture;
- the stderr line begins `tidepool: wrote`;
- the diff check (A12) holds;
- re-running `tidepool list --json --config CONF` puts host-a's `sandy` session where the
  golden says: in `sandy` for accept-all and split, and ungrouped for rename and merge.

### 6.3 Fakes

No new fake executables. `tests/fakes/FakeHosts` serves the new fixtures through
`add_remote(alias, stdout_file=...)`, and `add_remote("host-c", exit=255,
stderr="ssh: connect to host host-c: Connection refused\n")`. `pty_driver.PtyRun` and
`fake_iterm2` are used as they are. Unit tests of `walk` use a list-backed `readline`
(`lambda: next(it, None)`) and `io.StringIO`.

## 7. Verification

### 7.1 Here

```sh
make check
python3 -m unittest -v tests.test_survey tests.test_suggest tests.test_groups_cli \
    tests.test_assist tests.test_assist_pty tests.test_misc_group
python3 -m unittest -v tests.test_printstate tests.test_iterm tests.test_iterm_tabs \
    tests.test_iterm_cli tests.test_confedit tests.test_start_cli tests.test_docs \
    tests.test_python_floor
git diff --stat build -- tests/ | cat
git diff build -- tests/test_iterm_cli.py tests/test_docs.py tests/test_printstate.py tests/test_iterm_tabs.py
    # only the two edits named at the top; test_printstate and test_iterm_tabs unchanged
git diff build -- tests/fixtures/readme/ | grep '^[-+] ' | grep -v '^+' || echo "readme fixtures: additions only"
python3 - <<'EOF'
import ast
t = open("tidepool/iterm_tabs.py").read()
mods = {n.names[0].name for n in ast.walk(ast.parse(t)) if isinstance(n, ast.Import)}
mods |= {n.module for n in ast.walk(ast.parse(t)) if isinstance(n, ast.ImportFrom)}
print(sorted(mods))      # expect ['asyncio', 'iterm2', 'json', 'os', 'sys']
EOF
python3 -m tidepool groups --help
python3 -m tidepool groups; echo "exit $?"           # argparse: one of --suggest/--assist required, exit 2
python3 -m tidepool groups --assist --config tests/fixtures/groups/tidepool.conf </dev/null; echo "exit $?"   # exit 2, nothing gathered
git diff build -- docs/DESIGN.md | grep '^[-+]| D' || echo "section 2 untouched"
grep -n "ungrouped_group\|groups --suggest\|groups --assist" README.md docs/DESIGN.md docs/MAC-CHECKS.md
```

The verifier also:
- re-derives `suggest.stdout.txt`, the `assist-*.conf` goldens and `layout-misc.json` by
  hand from 5.2–5.8 and 4.7, and checks they are not pasted program output (step 10's
  rule);
- checks that `plan_regroup` reproduces the old call order (the `test_iterm_tabs` suite
  passes with no edits).

### 7.2 Mac checks for Dan (added to `docs/MAC-CHECKS.md` as G1–G4, Source `11.G1`–`11.G4`)

- **G1. Suggestions from your real hosts.**
  - Run `tidepool groups --suggest`, then `cp ~/.sandy/tidepool.conf /tmp/tp.conf`,
    `tidepool groups --suggest >> /tmp/tp.conf` and
    `tidepool list --config /tmp/tp.conf`.
  - Expect: the header line counts your workspaces and hosts, and no host is reported
    unless it is really down. Every proposal lists real workspaces under a plausible name,
    with notes where a pattern was replaced by exact paths. No sandbox whose folder you
    deleted appears. `list` loads `/tmp/tp.conf` without an error and shows the proposed
    groups for running sessions in them.
  - If not: record which workspace was clustered or named wrongly, and the line.
- **G2. An assisted write, on a copy.**
  - Run `cp ~/.sandy/tidepool.conf /tmp/tp.conf` and `tidepool groups --assist --config
    /tmp/tp.conf`. Accept one group, rename one, split one, merge one into an existing
    group if offered, skip the rest. Read the diff, answer `y`.
  - Expect:
    - `tidepool: wrote /tmp/tp.conf (the previous text is in /tmp/tp.conf.bak) ...`;
    - `cmp /tmp/tp.conf.bak ~/.sandy/tidepool.conf` is silent;
    - `diff ~/.sandy/tidepool.conf /tmp/tp.conf` shows only added lines, the same as the
      diff shown;
    - `tidepool list --config /tmp/tp.conf` shows the sessions in their new groups.
  - Then run it again and press Ctrl-D at the first question: exit 130, file unchanged.
- **G3. The new tab groups and misc after a refresh.**
  - After accepting groups into your real `~/.sandy/tidepool.conf` (or copying `/tmp/tp.conf`
    over it), install this version's `tidepool_tabs.py` as in I1/I2 and restart iTerm2. Run
    `tidepool iterm` once, then press the refresh key.
  - Expect: the new groups appear as tab groups with their colours. Ungrouped sessions are
    in a grey tab group named `misc`, collapsible like the others. In a fresh window (close
    tidepool's window first) `misc` is last.
  - Record: in an existing window, where a tab group created after `misc` appears (before
    or after it). The script does not reorder tabs.
- **G4. Renaming the misc group.**
  - Add `[iterm]` `ungrouped_group = other` (in your existing `[iterm]` section if you
    have one) and press the refresh key.
  - Expect: a grey `other` tab group holds the ungrouped tabs. The old `misc` group is left
    empty or closes, since the script never renames groups. Record which.
  - Then add a `[group other]` section with any `match` and run `tidepool list`. Expect
    exit 2 and `[group other]: other is also the iTerm2 tab group for ungrouped sessions
    ([iterm] ungrouped_group = other); rename one of them`. Undo both edits afterwards.

## 8. Deviations

1. **Strictness of unused sandboxes.** The survey now reads every `sandboxes[]` entry, but a
   badly typed field in an entry no session uses is still not a host error: step 01's
   `test_unused_entries_not_validated` stays true. That sandbox is left out of the survey
   with a warning naming the field. Reason: one bad entry must not stop `list`, and the
   problem is still shown, not guessed around.
2. **"Single workspace" counts distinct basenames.** A cluster needs at least two distinct
   basenames, so the same project at two paths (typically on two hosts) is not a group on
   its own. The brief says a single workspace stays ungrouped; this reads the same project
   on two hosts as one workspace.
3. **"Most of all the workspaces" is "more than half".** Counted over every surveyed path,
   grouped or not.
4. **The stem needs at least 3 letters or digits.** The brief gives no minimum.
5. **The over-catch check is literal.** A pattern may catch no surveyed workspace outside
   its cluster, even one an earlier group already claims. This reads D29's "would catch a
   workspace meant elsewhere, or an earlier group claims it" as both conditions. It is
   stricter than the effect-based reading and leaves nothing to surprise the operator if
   groups are later reordered.
6. **Split puts the workspaces taken out into a new proposed cluster**, shown next, which
   the operator may skip to leave them ungrouped. The brief says only "choose which
   workspaces leave".
7. **Merge offers only groups configured in the file**, not groups accepted earlier in the
   same walk.
8. **`--assist`'s exit status follows the write** (0 written, declined or nothing to do; 1
   when the write failed), not the hosts. `--suggest` exits 1 when a host failed, as
   `list` does.
9. **The `.bak` goes beside the path given**, not beside a link's target, and is written
   before the config. That matches D29's name `tidepool.conf.bak`. `CLAUDE.md`'s "only
   path" wording lags D29 (top of this plan).
10. **Profiles of ungrouped sessions are unchanged.** There is no grey tab colour; only the
    tab group is grey. D30 asks for a colour for the heading, and the tab group carries it.
11. **`render_iterm`'s default stays the old behaviour** (`ungrouped_group=None`). Only the
    CLI turns misc on. Its goldens stay valid.
12. **The existing test and fixture edits** listed at the top.
13. **`docs/DESIGN.md`** gains §3.9 and the §3, §3.2 and §3.5 changes from section 4.10.
    The implementer writes them; the planner did not edit the design. No earlier contract
    changes, apart from §3.5's "ungrouped tabs are in no tab group", which D30 already
    replaces.

## 9. Out of scope

- The workspace picker for `tidepool start` (step 12), which will reuse `survey`.
- A git-remote hint from sandy (D29's later proposal, D2), and any message to sandy's
  maintainers, including the #662 update (operator).
- Grouping from iTerm2 itself, moving groups or patterns, removing or reordering anything in
  `tidepool.conf`, and nested tab groups (D25).
- Reordering existing tabs or tab groups in iTerm2 so that `misc` stays last in an existing
  window.
- Editing `CLAUDE.md` (operator, top of this plan).
