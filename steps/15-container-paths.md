# Step 15: Cmd-click maps container paths to the host

Planned 2026-12-13 against `build` at `5065081` (branch `step-15-container-paths`).

**Read this first.**

- **The step can be built as briefed. Section 2 of `docs/DESIGN.md` is not changed.** D32
  (CONFIRMED 2026-12-13) is exactly the brief's design: the value comes from sandy, it is
  carried in the profile's Semantic History command as `--container-path=PATH`, and
  `null` leaves the command as it is today. D2 holds: tidepool never derives the value
  from sandy's mount rule.
- **The field is not in a released sandy.** It is on sandy's `build` as `dd72a4c` and
  ships in 2.14.0. The latest release is `v2.13.1` (checked 2026-12-13). As in step 14,
  it is detected by presence. With every released sandy, every session's value is `null`,
  so profiles stay byte for byte as today.
- **Some existing tests are edited, only in their key lists, because the brief adds a
  session field.** Five tests assert the exact list of session keys, and a new key breaks
  them whatever its position. I checked this by adding the key in a scratch copy and
  running the suite: 8 tests failed. Step 14 made the same kind of edit (its commit
  touched `test_carry.py`, `test_merge.py` and `test_merge_groups.py` the same way). The
  edits are:
  - `tests/test_merge.py`, `DocumentTest.test_every_entry_has_exactly_the_documented_keys`: `sk` gains `"container_workspace_path"` after `"activity"`.
  - `tests/test_merge_groups.py`, `MergeGroupsTest.test_new_keys_are_appended`: the `[-4:]` list becomes `["activity", "container_workspace_path", "group", "display_name"]`.
  - `tests/test_carry.py`, `CarryTest.test_carried_session_keys_exact`: `want` gains `"container_workspace_path"` after `"activity"`.
  - `tests/test_activity_parse.py`, `MergeTest.test_document_activity`: the key list gains `"container_workspace_path"` after `"activity"`.
  - `tests/test_activity_parse.py`, `MergeTest.test_carried_activity_is_null`: `list(s)[-3:]` becomes `["container_workspace_path", "group", "display_name"]`.
  - `tests/test_docs.py`: Mac check count `57` becomes `59`. `REQUIRED` gains `"15.M1", "15.M2"`, and its comment gains the source key for 15. This is the same edit steps 10 to 14 made for their Mac checks.

  The other three failures (`test_matches_golden_file`, `test_build_returns_fresh_objects`
  and `test_matches_grouped_golden`) are fixed without editing the tests. The goldens
  `tests/fixtures/merge/document-six-hosts.json` and `document-grouped.json` each gain
  one line, `"container_workspace_path": null`, after `"activity": null` on every
  session. Nothing else in them changes. No other test or golden changes; in particular
  `tests/fixtures/iterm/profiles-grouped.json` stays byte for byte, which is the proof
  that a `null` value leaves profiles as today.
- **The operator, not the step, updates the consumer registration** rappdw/sandy#662
  ("update it when tidepool starts reading anything new") once sandy ships 2.14.0. A
  step may not post there.

## 1. Outcome

When sandy reports `container_workspace_path` for a running daemon session:

- the parsed session and the tidepool document carry it (`tidepool list --json` shows it
  as a string). A value tidepool does not accept becomes `null` and the host gets a
  warning. The host still succeeds.
- `tidepool iterm` writes that session's Semantic History command as
  `... tidepool open [--config=C] --container-path=VALUE -- HOST WORKSPACE \1`;
- Cmd-clicking `/home/sandy/dev/proj/src/x.py:12` in that tab runs `tidepool open`,
  which maps the path to `WORKSPACE/src/x.py:12` and opens the host's file in VS Code
  (remote) or locally (local host, including the default-app rule for documents).

When the value is `null` or absent (every released sandy, a carried session), nothing
changes anywhere: the profile JSON is byte for byte today's, and `tidepool open` behaves
as before. `tidepool open --container-path` can also be run by hand with `--print` to see
the mapping.

## 2. Findings

### Sandy's field (read 2026-12-13)

`SPEC_INTROSPECTION.md` at rappdw/sandy `dd72a4c`, the copy the operator's session
fetched. I fetched it again with
`gh api 'repos/rappdw/sandy/contents/SPEC_INTROSPECTION.md?ref=dd72a4c'` and `cmp`
found it identical. `gh api repos/rappdw/sandy/commits/dd72a4c` gives
`dd72a4c30f03...` "step 16: `--print-state` publishes each running container's
in-container workspace path (#689) (#695)". Issue #689 is open. The releases are
`v2.13.1`, `v2.13.0` and `v2.12.1`; there is no 2.14.0 yet.

- **The paragraph (spec lines 574–591).** The field is on every `running_containers[]`
  entry, in both modes, right after `activity`. Additive, so `schema_version` stays 4.
  It is a JSON string or `null`: the absolute path at which the workspace is mounted
  inside the container (also the container's working directory). Sandy reads it from
  the launch's copy of the marker and re-validates it, and never computes it from the
  mount rule, which "is not a contract and may change". Sandy guarantees: well-formed
  UTF-8, no control characters, **at most 4096 bytes**, no empty, `.` or `..`
  component, no trailing `/` (except `/` itself), and no Unicode normalisation. `null`
  means unknown: a container from a sandy before 2.14.0, a foreign container, a proxy
  sidecar, an unsafe or missing sandbox, launch directory or copy, or a marker that
  fails validation.
- **The join rule (lines 593–598).** Join on `sandbox` to get the host `workspace_path`.
  A path P maps to `workspace_path + REST` only when P is
  `container_workspace_path + REST` and REST is empty or starts with `/`. So
  `/home/sandy/dev/p` matches `/home/sandy/dev/p/x` but not `/home/sandy/dev/proj`, and
  when the value is `/` every absolute path matches. Every other path is left alone.
- **Caveat, host spelling (600–604).** `workspace_path` is sandy's canonical spelling
  (`pwd -P`; `/Users/x/...` on macOS for sandboxes written by 2.12.1 or later, while an
  older record may hold `/System/Volumes/Data/...`). The mapped path can be spelled
  differently from what the user typed, but it names the same file.
- **Caveat, paths outside the workspace (606–608).** `/home/sandy/.claude/...`,
  `/tmp/...` and the like are not mapped.
- **The example output (lines 375–406).** A daemon entry has
  `"container_workspace_path": "/home/sandy/dev/zork"` after `activity`. A non-daemon
  entry has `null`.
- **The changelog (line 1280).** "`2.14.0` (#689): additive ... gains
  `container_workspace_path` (right after `activity`; a string or `null`) ...
  `--print-schema` gains a top-level `container_workspace_path` object (`since`,
  `max_bytes`)". tidepool does not call `--print-schema`, which is not one of its
  contracts.
- Light and full mode carry the same value (line 1094). It costs no process.

### iTerm2: does a refreshed Semantic History reach an open tab? (read 2026-12-13)

This matters because a tab opened before this step, or before sandy 2.14.0, has the old
command. Source: `gnachman/iTerm2` `master`, fetched raw with `curl`.
`sources/PTYSession/PTYSession.m`:

- `reloadProfile` calls `sharedProfileDidChange` when the shared (dynamic) profile
  changed. That leads to `applyUpdatedProfile:` and then
  `setPreferencesFromAddressBookEntry:plan:`.
- `setPreferencesFromAddressBookEntry:plan:` does a full reload unless every changed key
  is in the colours scope. The full reload runs
  `[_textview setSemanticHistoryPrefs:aDict[KEY_SEMANTIC_HISTORY]]` (line ~7056).

So a refresh that rewrites a profile's Semantic History should reach open tabs that use
it. This is the master branch, not Dan's iTerm2 version, so Mac check F3 (15.M2)
confirms it. If it fails, the fallback is to close and reopen the tab. Nothing in this
step depends on it.

### The code as it is (`5065081`)

- `printstate.Session` is a frozen dataclass built positionally by older tests. Step 14
  added `activity` and `activity_problem` last, with defaults. New fields go after them,
  with defaults. `parse_activity(container, cpath) -> (value, problem)` never raises;
  `merge._activity` turns a problem into the host warning
  `"{sandbox}: activity is not understood ({problem}); shown as unknown"`. This step
  copies that pattern.
- `merge._host_entry` builds each session dict in key order and sets `entry["activity"]`
  last before `group` and `display_name` are added in `build_document`.
- `carry._SESSION_KEYS` lists the keys of a carried session; `_rebuild` copies each key
  from the previous document except `group` (recomputed), `display_name` and `activity`
  (set to `None`). A previous document written before this step has no
  `container_workspace_path`, so `_rebuild` must set it, not copy it.
  `check_previous` validates only some keys and must keep accepting documents without
  the new key.
- `iterm.open_argv(tidepool_command, session, config_path, path)` builds
  `[/usr/bin/env PATH=..] TOOL open [--config=..] -- HOST WORKSPACE`. `render_iterm`
  skips a session (no profile) when any word of the attach or open argv has a control
  character, `$$` or `\1`. `semantic_history(argv)` returns
  `{"action": "raw command", "text": command_line(argv) + " \\1"}`, and `command_line`
  quotes each word with `shlex.quote` and then doubles every `\` (`interp_escape`).
- `cli._open_clicked`: config, host, absolute `WORKSPACE` (exit 2 each), then URL
  (`parse_url`), then `parse_clicked` (clean-up and position), then `resolve` (relative
  joins `WORKSPACE`, `~` local only, `os.path.normpath`), then the local existence check,
  the local document check and `code`. `--print` prints the command.
- `openfile.py`'s module docstring says sandy mounts the workspace "at the same path in
  the container". That is wrong and is corrected here. DESIGN 3.7 and section 5 item 5
  say the same and are corrected too.
- The gate: `make check` ran **941 tests, OK** here (Python 3.13.5; CI runs 3.9).

### Dead ends (do not do these)

- **Computing the container path** from `$HOME` and the workspace (`/home/sandy/` plus
  the path relative to home). That is sandy's mount rule, which is not a contract (D2,
  D32).
- **Matching with a bare `startswith(container_path)`.** `/home/sandy/dev/p` would then
  catch `/home/sandy/dev/proj/x`. The match must end at the end of the string or at a
  `/`.
- **Matching the raw clicked text without normalising it first.**
  `/home/sandy/dev/proj/../other/x` would map to `WORKSPACE/../other/x`, which is
  outside the workspace on the host. Normalise P first (section 5); it is then outside
  the container workspace and is not mapped.
- **Asking sandy at click time** (`--print-state` from `tidepool open`). D32 chose the
  profile so a click stays instant and works offline.
- **Mapping in the iTerm2 script, or in an iTerm2 smart-selection rule.** The script
  does not handle clicks, and `tidepool open` is the one place paths are resolved.
- **Skipping the profile when the value is unusable.** The brief says to leave the
  option out and still write the profile.
- **Reading `/etc/sandy-session.json` or anything under `~/.sandy`.** Not a contract.

## 3. Files

| File | Change |
|---|---|
| `tidepool/containerpath.py` (new) | Pure, standard library only. `MAX_BYTES`, `container_path_problem(value)` (sandy's rules for a container workspace path) and `map_container_path(path, container_path, workspace)` (the join rule). |
| `tidepool/printstate.py` | `Session.container_workspace_path` and `Session.container_workspace_problem`, last, with default `None`. `parse_container_path(container, cpath)`. It is called for each daemon session that becomes a `Session`. |
| `tidepool/merge.py` | Each session dict gains `container_workspace_path` directly after `activity`. A problem becomes a host warning. |
| `tidepool/carry.py` | `_SESSION_KEYS` gains the key after `activity`. `_rebuild` sets it to `None`. `check_previous` is unchanged: it neither requires nor checks the key. |
| `tidepool/iterm.py` | `usable_container_path(session)`. `open_argv` adds `--container-path=VALUE` (after `--config=`, before `--`) when that returns a value. |
| `tidepool/cli.py` | The `open` parser gains `--container-path PATH`. `_open_clicked` validates it (exit 2) and maps the target between `parse_clicked` and `resolve`. |
| `tidepool/openfile.py` | `map_target(target, container_path, workspace) -> Target`, a thin wrapper over `map_container_path` that keeps the position. The module docstring is corrected (no "same path" claim; it describes the mapping). |
| `tests/fixtures/print-state/light-container-path.json` (new) | Section 6.1. |
| `tests/fixtures/merge/document-six-hosts.json`, `document-grouped.json` | One added line per session: `"container_workspace_path": null` after `"activity": null`. |
| `tests/fixtures/README.md` | A row for the new fixture (spec-derived from `dd72a4c`, not real output) and a note that step 15 regenerated the two merge goldens additively. |
| `tests/test_container_path.py` (new) | Validator, mapping, parse, merge, carry and `list --json`. |
| `tests/test_container_path_iterm.py` (new) | Rendering, the `tidepool iterm` CLI, and the profile-to-open round trip. |
| `tests/test_container_path_open.py` (new) | `tidepool open --container-path`, local and remote. |
| `tests/test_merge.py`, `test_merge_groups.py`, `test_carry.py`, `test_activity_parse.py`, `test_docs.py` | Only the edits listed under "Read this first". |
| `docs/SANDY-CONTRACTS.md` | Section 1a covers both proposed fields (section 4.6). |
| `docs/DESIGN.md` | 3.1, 3.5, 3.7 and section 5 item 5 (section 8). Not section 2. |
| `README.md` | "Open files in VS Code": absolute container paths. |
| `docs/MAC-CHECKS.md` | F2 (15.M1) and F3 (15.M2), and their rows in the results table. |

No change to `iterm_tabs.py`, the layout, `listing.py`, `config.py` or the installer.

## 4. Interfaces

### 4.1 `tidepool/containerpath.py`

```python
MAX_BYTES = 4096

def container_path_problem(value: str) -> Optional[str]:
    """None if VALUE is a container workspace path as sandy publishes it, else
    the first reason it is not (exact strings, checked in this order):
      "not valid UTF-8"                    value.encode("utf-8") raises (a lone surrogate)
      "longer than 4096 bytes"             len(value.encode("utf-8")) > MAX_BYTES
      "contains a control character"       any of U+0000-U+001F, U+007F, U+0080-U+009F
      "not an absolute path"               not value.startswith("/")  ("" included)
      "ends with /"                        value != "/" and value.endswith("/")
      "has an empty, . or .. component"    value != "/" and any part of
                                           value[1:].split("/") is "", "." or ".."
    """

def map_container_path(path: str, container_path: str, workspace: str) -> Optional[str]:
    """The host path for PATH, or None when PATH is not under CONTAINER_PATH.
    CONTAINER_PATH must pass container_path_problem (the caller has checked)."""
```

`map_container_path` works like this (section 5.2 gives the reasons):

```python
if not path.startswith("/"):
    return None
p = posixpath.normpath(path)
if p.startswith("//"):
    p = "/" + p.lstrip("/")
if container_path == "/":
    rest = "" if p == "/" else p
elif p == container_path:
    rest = ""
elif p.startswith(container_path + "/"):
    rest = p[len(container_path):]
else:
    return None
return workspace if rest == "" else posixpath.join(workspace, rest[1:])
```

### 4.2 `tidepool/printstate.py`

```python
@dataclass(frozen=True)
class Session:
    ...                                   # unchanged, then:
    activity: Optional[Activity] = None
    activity_problem: Optional[str] = None
    container_workspace_path: Optional[str] = None
    container_workspace_problem: Optional[str] = None   # why a present value was refused

def parse_container_path(container: Dict[str, Any], cpath: str) -> Tuple[Optional[str], Optional[str]]:
    """(value, None), (None, None) for null or absent, or (None, problem). Never raises."""
```

`problem` is `f"{cpath}.container_workspace_path: {reason}"`, where `reason` is
`container_path_problem`'s string, or `"expected a string or null, got " + _describe(v)`
for a value that is not a string (for example `got a number`, `got a list`). Only
daemon containers that become a `Session` are read. Non-daemon containers and
`unattachable` entries ignore the field, and an odd value there causes no warning.

### 4.3 The document (DESIGN 3.1)

Session entry, after `activity`:

| Field | Type | Meaning |
|---|---|---|
| `container_workspace_path` | string or `null` | Added with step 15. Where the session's container sees its workspace (sandy's `container_workspace_path`, `docs/SANDY-CONTRACTS.md` 1a). `null` is unknown: sandy did not report it (every sandy before 2.14.0), reported `null`, or reported a value tidepool refused (the host then has a warning). A carried session (3.5) has `null` too. |

Host warning, appended right after that session's activity warnings (sessions in
`sandbox` order, as today):
`"{sandbox}: container_workspace_path is not understood ({problem}); shown as unknown"`.

A document without the key (written before step 15) is read as `null` by every
consumer.

### 4.4 `tidepool/iterm.py`

```python
def usable_container_path(session: Mapping[str, Any]) -> Optional[str]:
    """session["container_workspace_path"] when it is a str, passes
    container_path_problem, and the word "--container-path=" + value has no
    control character (the module's _CONTROL), no "$$" and no "\\1"; else None.
    A missing key is None."""

def open_argv(tidepool_command, session, config_path=None, path=None) -> List[str]:
    # [/usr/bin/env PATH=RUNPATH] TOOL open [--config=CONFIG] [--container-path=VALUE] -- HOST WORKSPACE
```

The signature is unchanged. `open_argv` calls `usable_container_path(session)` itself.
Example (no `PATH`, no config):
`"/usr/local/bin/tidepool open --container-path=/home/sandy/dev/zork -- host-a /home/user/dev/zork \\1"`
as the JSON-decoded `text`. A value with a space is quoted as one word:
`'--container-path=/home/sandy/dev/my proj'`.

### 4.5 `tidepool open`

```
tidepool open [--config PATH] [--container-path PATH] [--print] [--] HOST WORKSPACE TEXT
```

- `--container-path PATH` (metavar `PATH`, `dest="container_path"`, default `None`).
  Help text: "where the session's container sees WORKSPACE (from sandy); an absolute
  path under it is opened at the same place under WORKSPACE".
- Checked after `WORKSPACE`'s check, before anything else. A value that fails
  `container_path_problem` exits 2 with
  `open: --container-path must be an absolute path as sandy reports it (REASON), not REPR`,
  where `REPR` is `printable(repr(value))`. As with every `_OpenFailed`, the
  notification follows when the run is not `--print` and stderr is not a terminal.
- `openfile.map_target(target, container_path, workspace) -> Target`: returns
  `Target(mapped, target.line, target.column)` when `map_container_path` returns a path,
  and `target` unchanged otherwise.

### 4.6 `docs/SANDY-CONTRACTS.md`

Rename section 1a to
`## 1a. Proposed, shape fixed for sandy 2.14.0 (not yet released): activity and container_workspace_path`.
Keep the `activity` text under a `### activity (rappdw/sandy#685)` sub-heading. Add
`### container_workspace_path (rappdw/sandy#689)`: "Read 2026-12-13 from
`SPEC_INTROSPECTION.md` at sandy `dd72a4c` (merged to sandy's `build`)". Under it go the
field's definition and guarantees (4.2's list, 4096 bytes included), the meaning of
`null`, the join rule quoted, both caveats quoted, and how tidepool treats it: detected
by presence, a refused value becomes `null` with a host warning, carried sessions get
`null`, never derived from the mount rule. The section intro's instruction ("when sandy
ships it, move this into section 1's field table, and the operator updates ...
rappdw/sandy#662") applies to both fields.

## 5. Behaviour and edge cases

### 5.1 Parse

- The value is checked as sandy promises it. An absolute path that breaks a rule is
  refused, not repaired: no trailing-slash trimming and no normalising. Sandy
  guarantees the form, so a value that breaks it is a sign of something wrong.
- The value is kept exactly as sent: no Unicode normalisation, and matching later
  compares code points (case-sensitive).
- `"/"` is valid.
- The 4096-byte limit and the UTF-8 check are sandy's own guarantees. The brief does not
  list them. See Deviations.
- A problem never makes the host an error and does not touch `activity`. The two
  fields are independent.

### 5.2 Mapping in `tidepool open`

Order in `_open_clicked`: config, then host, then `WORKSPACE` absolute, then
`--container-path` valid, then the URL check (unchanged, so a URL is never mapped), then
`parse_clicked` (the existing clean-up: quotes, brackets, trailing punctuation,
`:LINE[:COLUMN]`), then **`map_target` when `--container-path` was given**, then
`resolve`, then the local existence check, the local document check and `code`. So:

- Only an absolute path is mapped. A relative path, `~/...` and a bare word go on as
  today.
- **P is normalised before matching** (`posixpath.normpath`, then a leading `//` folded
  to `/`). `P/./x`, `P//x` and a trailing `/` all match. `..` that leaves the container
  workspace makes P not match, so `/home/sandy/dev/proj/../other/x` stays
  `/home/sandy/dev/other/x`, exactly as today. The leading-`//` fold applies only to
  matching. An unmatched path goes to `resolve` as clicked, so its output is today's
  byte for byte.
- The match ends at a component boundary: P equal to the value, or P starting with
  value + `/`. Value `/home/sandy/dev/p` does **not** match `/home/sandy/dev/proj/x`.
- Value `/`: every absolute path matches. `/` maps to `WORKSPACE`, and `/src/x` maps to
  `WORKSPACE/src/x`.
- The result is `WORKSPACE` itself (P equals the value) or `posixpath.join(WORKSPACE, REST[1:])`.
  It then goes through `resolve`, whose `normpath` tidies a `WORKSPACE` with a trailing
  `/`. With `WORKSPACE` `/`, the join gives `/src/x`, not `//src/x`.
- The position is kept: `CP/a.py:12:3` goes to `code ... -g WORKSPACE/a.py:12:3`.
- The local host: the mapped path is what is checked for existence and for the document
  extension. A mapped `.docx` opens with `/usr/bin/open WORKSPACE/....docx`, and a
  missing mapped file is `open: WORKSPACE/...: no such file`, exit 1.
- The remote host: `code --remote ssh-remote+HOST -g MAPPED`. As today, nothing is
  checked on the host.
- `--print` prints the mapped command. Nothing says that a mapping happened (the
  command shows it).
- Paths outside the container workspace (`/tmp/x.log`, `/home/sandy/.claude/...`) are
  not mapped and go on as today. On a remote host VS Code then opens that path on the
  host, which is usually not what the agent meant. That is the spec's caveat, and the
  README says so.
- **Host spelling caveat.** On a Mac host `WORKSPACE` may be the data-volume spelling.
  The file is the same, and nothing is done about it.

### 5.3 Profiles

- The option is written only when `usable_container_path` returns a value. `null`, a
  missing key, a non-string, a value failing `container_path_problem` (a hand-edited
  document), and a value with `$$` or `\1` (both valid for sandy) all leave it out, and
  the profile is still written. Nothing is printed for an option left out: the value is
  valid sandy output, and the effect is only that a click behaves as today.
- The session-skip rule is unchanged. Because the option is added only when it passes
  the same tests, it can never cause a profile to be skipped.
- With the option left out, the profile (every key) is identical to today's, byte for
  byte through `dumps_json`.
- The GUID depends only on host and sandbox. `Command` (attach), `Name`, tab title and
  `Tags` do not change with the value. Only `Semantic History.text` does.
- A refresh rewrites the profile, so a value that appears after sandy 2.14.0 is
  installed reaches the profile on the next refresh, and reaches open tabs too, by the
  finding in section 2 (Mac check F3).
- Carried sessions (host down) have `null`, so their profiles drop the option until the
  host answers again (D32: "Unknown ... a carried session"). Clicks in those tabs
  behave as before.

### 5.4 Not changed

`tidepool list` text output (no new column). The layout file. The iTerm2 script. The
activity poll. `tidepool attach`. `tidepool start`. `tidepool groups`.

## 6. Tests

All tests use `unittest`, write only to temporary directories, and run no real ssh,
sandy, tmux, docker or iTerm2.

### 6.1 Fixture `tests/fixtures/print-state/light-container-path.json`

Schema 4, `host_id` `"host-a"`, `host_id_source` `"hostname"`, `docker_reachable`
`true`. Each of the 16 sandboxes `NAME-5a5a5aNN` has `workspace_path`
`/home/user/dev/NAME` (the last one `/home/user/dev/my proj`), `workspace_exists`
`true`, `agents` `["claude"]`, `last_used_at` `2026-12-07T11:00:00Z`. There is one
daemon container per sandbox, **in this order** (its index in `running_containers` is
given), each with `"daemon": true`, `"attached_clients": 0`,
`"started_at": "2026-12-07T10:00:00Z"`, `"updated_at": null`, `"activity": null`, and:

| idx | sandbox | `container_workspace_path` | Parsed value / problem reason |
|---|---|---|---|
| 0 | `zork-5a5a5a01` | `"/home/sandy/dev/zork"` | that string |
| 1 | `root-5a5a5a02` | `"/"` | `"/"` |
| 2 | `nulled-5a5a5a03` | `null` | `None`, no problem |
| 3 | `absent-5a5a5a04` | key absent | `None`, no problem |
| 4 | `relative-5a5a5a05` | `"home/sandy/dev/relative"` | not an absolute path |
| 5 | `dotdot-5a5a5a06` | `"/home/sandy/../dev/dotdot"` | has an empty, . or .. component |
| 6 | `dot-5a5a5a07` | `"/home/sandy/./dev/dot"` | has an empty, . or .. component |
| 7 | `empty-5a5a5a08` | `"/home/sandy//dev/empty"` | has an empty, . or .. component |
| 8 | `trailing-5a5a5a09` | `"/home/sandy/dev/trailing/"` | ends with / |
| 9 | `control-5a5a5a0a` | `"/home/sandy/dev/con\u0007trol"` | contains a control character |
| 10 | `c1-5a5a5a0b` | `"/home/sandy/dev/c1\u009b"` | contains a control character |
| 11 | `number-5a5a5a0c` | `7` | expected a string or null, got a number |
| 12 | `list-5a5a5a0d` | `["/home/sandy/dev/list"]` | expected a string or null, got a list |
| 13 | `surrogate-5a5a5a0e` | `"/home/sandy/dev/\ud800"` (JSON escape) | not valid UTF-8 |
| 14 | `blank-5a5a5a0f` | `""` | not an absolute path |
| 15 | `spaced-5a5a5a10` | `"/home/sandy/dev/my proj"` | that string |
| 16 | proxy, `"daemon": false`, `sandbox` `zork-5a5a5a01`, `attached_clients` `null` | `7` | ignored: no session, no warning |

`/home/sandy` is sandy's fixed in-container user, as in sandy's spec and the brief, not
a person's home. Host paths use the placeholder `/home/user`. The fixture README row says
the fixture is spec-derived from `dd72a4c`, not real output.

### 6.2 Fakes

- Hosts: the existing `tests.fakes.FakeHosts` (fake `ssh` first on a test-local `PATH`)
  serves the fixture for the CLI tests. Nothing new.
- VS Code: a fake `code` script that logs its argv, built in `setUp` as in
  `tests/test_openfile.py` `CliTest`, plus the fake `osascript`. Copy that pattern into
  the new test file; do not import a `TestCase` subclass from `test_openfile.py`, or its
  tests would run twice. `run_tidepool` comes from `tests.test_list_cli`.
- `/bin/sh` is real in the round-trip test. It runs `python -m tidepool` with the fake
  `code`.

### 6.3 Criteria and tests

| # | Criterion | Tests | Proof against |
|---|---|---|---|
| 1 | Fixture values parse as expected; nothing is a host error | `test_container_path.ParseTest.test_fixture_values` (the parsed `Session.container_workspace_path` and `container_workspace_problem` for each row of 6.1; the problem is `running_containers[IDX].container_workspace_path: REASON`); `test_fixture_host_is_ok` (`HostResult.from_output` has a state, 16 sessions) | real parser, recorded fixture |
| 2 | Existing fixtures without the field still parse unchanged | `ParseTest.test_old_fixtures_have_none` (every existing `print-state/*.json` gives sessions with `None` and `None`, and equal `Session`s to those built before this step, since the new fields default to `None`) plus the untouched goldens `test_matches_golden_file` and `test_matches_grouped_golden` | real |
| 3 | Validator rules | `ValidatorTest.test_valid` (`/`, `/a`, `/home/sandy/dev/zork`, non-ASCII `/home/sandy/dev/café`, `"/" + "a"*4095`); `test_each_reason` (one value per reason string, checked in order: `"/x/\ud800/"` is "not valid UTF-8", `"/" + "é"*2048` (4097 bytes) is "longer than 4096 bytes", `"/" + "a"*4096` is too long, `"\x07"`, `"\x7f"`, `"\x85"` and `"/a\x00"` are control characters, `""` and `"a/b"` are not absolute, `"/a/"` ends with /, `"/a/./b"`, `"/a/../b"`, `"/a//b"` and `"/.."` are components) | real |
| 4 | Merged values and warnings | `MergeTest.test_document_values` (key right after `activity`; strings for `zork`, `root` and `spaced`, `null` for every other); `test_warnings_exact` (the host's `warnings` equals the 11 strings of 4.3, in sandbox order: blank, c1, control, dot, dotdot, empty, list, number, relative, surrogate, trailing); `test_list_json_carries_field` (`tidepool list --json` through `FakeHosts` shows `"/home/sandy/dev/zork"` and `null`, exit 0) | real merge; the CLI with fake ssh |
| 5 | A carried session has `null`; older previous documents are accepted | `CarryTest.test_carried_is_null` (previous document built from the fixture, host down, so every carried session has `container_workspace_path` `None` and its key sits after `activity`); `test_previous_without_key` (keys deleted, so `check_previous` is `None` and carry still works) | real |
| 6 | Mapping rule (pure) | `MapTest`: value `/home/sandy/dev/proj` with workspace `/Users/user/dev/proj`: equal (to WS), under (`/src/x.py`), trailing `/`, `/./`, `//` inside, the sibling `/home/sandy/dev/projx/a` (None), value `/home/sandy/dev/p` with `/home/sandy/dev/proj/x` (None), outside (`/tmp/x`, `/home/sandy/.claude/s.json`: None), `..` escaping (None), `..` staying inside (`/home/sandy/dev/proj/a/../b` to `WS/b`), relative (None), value `/` (`/` to WS, `/src/x` to `WS/src/x`), workspace `/` with value `/c` (`/c/x` to `/x`), leading `//home/sandy/dev/proj/x` to `WS/x` | real |
| 7 | Profiles: with a value, Semantic History has `--container-path=VALUE`, correctly quoted | `test_container_path_iterm.RenderTest.test_option_text` (the exact `text` for `/home/sandy/dev/zork`, no PATH or config, as in 4.4); `test_option_order_with_config_and_path` (`/usr/bin/env PATH=... TOOL open --config=/c/t.conf --container-path=... -- ...`); `test_quoting` (a space, a single quote `/home/sandy/it's`, a backslash `/home/sandy/a\b`: the text equals `interp_escape(" ".join(shlex.quote(w) ...)) + " \\1"` computed by hand in the test for each, and after un-escaping `\\` and `shlex.split`, the word is exactly `--container-path=VALUE`); `test_root_value` (`--container-path=/`) | real renderer |
| 8 | Profiles: `null` or absent gives today's command byte for byte | `RenderTest.test_null_absent_identical` (one session dict with the key absent, one with `None` and one with an invalid value such as `"rel"`: `dumps_json` of the three `profiles` are equal, and the text equals the existing expected `"/usr/local/bin/tidepool open -- host-a /home/user/dev/s \\1"`); the unchanged golden `profiles-grouped.json` (its document now carries `null`), through the existing golden test | real |
| 9 | Unsafe value leaves the option out, never skips the profile | `RenderTest.test_unsafe_value_dropped_not_profile` (`/home/sandy/a$$b`, `/home/sandy/a\1b`, `"/home/sandy/a\x1bb"`: one profile written, `skipped == []`, no `--container-path` in the text, the text equals the null case) | real |
| 10 | GUIDs (and other keys) unchanged by the value | `RenderTest.test_only_semantic_history_changes` (the same document with values and with every value `None`: every profile key except `Semantic History` is equal, and the layouts are equal) | real |
| 11 | `tidepool iterm` end to end | `CliTest.test_iterm_writes_option` (FakeHosts serving the fixture: the `zork` profile's text contains `--container-path=/home/sandy/dev/zork`, `spaced` contains `'--container-path=/home/sandy/dev/my proj'`, `nulled`, `absent` and every refused one has none; exit 0; stderr contains `relative-5a5a5a05: container_workspace_path is not understood`) | CLI with fake ssh |
| 12 | The profile's command, run as iTerm2 runs it, maps a click (own criterion) | `CliTest.test_semantic_history_round_trip`: take the `zork` profile's `text` from 11, check it ends with ` \1`, un-escape `\\` to `\` in the rest, append `shlex.quote("/home/sandy/dev/zork/src/x.py:7")`, and run it with `/bin/sh -c` with the fake `code` on `PATH`. The fake `code` logs `["--remote", "ssh-remote+host-a", "-g", "/home/user/dev/zork/src/x.py:7"]` | real sh and tidepool, fake `code` |
| 13 | `open --print`, remote host: each briefed case | `test_container_path_open.RemoteTest` (host `host-b`, `--container-path=/home/sandy/dev/proj`, `WORKSPACE` a temp folder, `--print`, exit 0, stdout exact): equal to CP gives `-g WS`; under it gives `-g WS/src/x.py`; under it with `:12` and `:12:3` gives the same position; wrapped as `` `CP/a.py:3`, `` maps; the sibling (value `/home/sandy/dev/p`, click `/home/sandy/dev/proj/x`) is unmapped (`-g /home/sandy/dev/proj/x`); outside (`/tmp/x.log`, `/home/sandy/.claude/settings.json`) is unmapped; relative `src/x.py` gives `WS/src/x.py`; `/` (value `/`, click `/src/x.py`) gives `WS/src/x.py`; `..` out (`CP/../other/x`) gives `/home/sandy/dev/other/x` | CLI, fake `code` |
| 14 | `open --print`, local host: mapped before the existence and document checks | `LocalTest` (host `mac`, `local = yes`, files `WS/src/x.py` and `WS/r.docx` made): `CP/src/x.py:4` gives `code -g WS/src/x.py:4`; `CP/r.docx` gives `/usr/bin/open WS/r.docx`; `CP/missing.py` gives exit 1, `no such file` naming `WS/missing.py`; the same click without `--container-path` gives exit 1, `no such file` naming `/home/sandy/dev/proj/src/x.py` (today); `/`, the sibling and the outside case as in 13 for local; `~/x` with the option is expanded as today | CLI, fake `code` |
| 15 | Without `--container-path`, behaviour is unchanged | every existing `tests/test_openfile.py` test unchanged; plus `RemoteTest.test_no_option_passes_container_path_through` (`/home/sandy/dev/proj/x.py` gives `-g /home/sandy/dev/proj/x.py`) | CLI |
| 16 | The option is validated (own criterion) | `OptionTest.test_invalid_values_exit_2` (`rel`, `/a/`, `/a/../b`, `""` and `/a\x01b`: exit 2, stderr `open: --container-path must be an absolute path as sandy reports it (REASON), not ...`, nothing run); `test_invalid_is_notified_on_click` (no `--print`, stderr not a terminal: one notification); `test_url_not_mapped` (a URL with the option still gives `/usr/bin/open URL`) | CLI, fake `code` and `osascript` |
| 17 | The new module is pure and 3.9-safe | `ValidatorTest.test_module_imports` (`containerpath.py` imports only `posixpath`, `typing` and `__future__`, checked with `ast`); the existing `test_python_floor` covers 3.9 syntax for the new files | real |
| 18 | Docs | the existing `tests/test_docs.py` with the edits listed (59 checks, `15.M1` and `15.M2` required, results rows, README spans: any `--container-path` named in the README must be a real `open` option, which it is) | real |
| 19 | Existing tests pass, except the named key-list edits | `make check` | real |
| — | **Mac check** (after sandy 2.14.0 is on a host) | F2 (15.M1) and F3 (15.M2) in `docs/MAC-CHECKS.md`, below | the real Mac, by Dan |

### 6.4 Mac checks to add (`docs/MAC-CHECKS.md`, "File windows")

**F2. Absolute container paths open on the host.** Source: `15.M1`. Run:

1. On a host with sandy 2.14.0 or later, with a session running, run
   `tidepool list --json` and find that session's `container_workspace_path` (for
   example `/home/sandy/dev/proj`). Before 2.14.0 it is `null` and the rest of this
   check does not apply.
2. Press the refresh key, or run `tidepool iterm`.
3. In that session's tab on a remote host, attach and ask the agent to print an absolute
   path of a file in the workspace (or run `realpath README.md`). Cmd-click it, then
   the same path with `:5`.
4. Cmd-click a relative path, such as `README.md`.
5. Do steps 3 and 4 in a tab for a session on this Mac.
6. Cmd-click `/tmp` or a path under `/home/sandy/.claude`.
7. In a terminal:
   `tidepool open --print --container-path=/home/sandy/dev/proj -- ALIAS WORKSPACE /home/sandy/dev/proj/README.md:5`,
   with that session's value and `WORKSPACE`.

Expect: (3) VS Code opens the host's file (not an empty, unsaved one), then at line 5.
(4) The file opens as before. (5) The local file opens. A `.docx` opens in Word. (6)
Not mapped: the path is passed as clicked. (7)
`.../code --remote ssh-remote+ALIAS -g WORKSPACE/README.md:5`. If not: report the
profile's Semantic History text (Settings > Profiles > that profile > Advanced) and the
output of step 7.

**F3. A tab open before the refresh picks up the new command.** Source: `15.M2`. Run:

1. With a tab open from before sandy 2.14.0 was installed on its host, or from before
   this version of tidepool, press the refresh key without closing the tab.
2. Cmd-click an absolute container path in it.

Expect: it opens the host file, as in F2, without reopening the tab. If not: close and
reopen the tab, try again, and record which one worked. That tells whether iTerm2 3.x
applies a changed dynamic profile's Semantic History to open tabs.

Both checks get rows `| F2 | |` and `| F3 | |` after `| F1 | |` in the results table.
`tests/test_docs.py`'s comment line for sources gains `15.Mn: steps/15 section 6.4`.

## 7. Verification

```sh
cd /home/sandy/dev/tidepool
make check                                   # whole suite, must be OK
python3 -m unittest -v tests.test_container_path tests.test_container_path_iterm tests.test_container_path_open
git diff --stat build -- tests/ | cat        # only the files named in section 3 changed under tests/
git diff build -- tests/fixtures/merge/ | grep '^[-+] ' | sort | uniq -c   # only '+ "container_workspace_path": null,' lines
git diff build -- tests/fixtures/iterm/      # empty
git diff build -- tests/test_merge.py tests/test_merge_groups.py tests/test_carry.py tests/test_activity_parse.py tests/test_docs.py   # key lists, count, REQUIRED only
git diff build -- docs/DESIGN.md | grep -n '^[-+]| D'                      # empty: section 2 untouched
python3 -m tidepool open --help | grep -- --container-path
```

A hand run of the mapping (a temp config, no host is contacted with `--print`):

```sh
d=$(mktemp -d); printf '[host host-b]\n' > "$d/t.conf"; mkdir -p "$d/bin"
printf '#!/bin/sh\n' > "$d/bin/code"; chmod +x "$d/bin/code"
PATH="$d/bin:$PATH" python3 -m tidepool open --config "$d/t.conf" --print \
  --container-path=/home/sandy/dev/proj -- host-b /home/user/dev/proj '`/home/sandy/dev/proj/src/x.py:12`,'
# expect: .../code --remote ssh-remote+host-b -g /home/user/dev/proj/src/x.py:12
PATH="$d/bin:$PATH" python3 -m tidepool open --config "$d/t.conf" --print \
  --container-path=/home/sandy/dev/p -- host-b /home/user/dev/p /home/sandy/dev/proj/x
# expect: ... -g /home/sandy/dev/proj/x   (sibling, not mapped)
rm -rf "$d"
```

The verifier also reads `README.md`, `docs/DESIGN.md` 3.1, 3.5, 3.7 and 5, and
`docs/SANDY-CONTRACTS.md` 1a against section 8. Sandy's spec at `dd72a4c` can be fetched
again with
`gh api 'repos/rappdw/sandy/contents/SPEC_INTROSPECTION.md?ref=dd72a4c' --jq .content | base64 -d`.

## 8. Documentation changes

- **DESIGN 3.1**: the row of 4.3 after `activity`. After the `activity` object
  paragraph, add: "**Documents without `container_workspace_path`** (written before step
  15): a consumer treats it as `null`."
- **DESIGN 3.5**, `Semantic History` row: `OPEN` becomes
  `[/usr/bin/env PATH=RUNPATH] tidepool open [--config=PATH] [--container-path=CPATH] -- HOST WORKSPACE`.
  `--container-path` is written, since step 15 (D32), when the session's
  `container_workspace_path` is a string that passes sandy's rules and has no control
  character, `$$` or `\1`. Otherwise it is left out and the profile is still written. A
  carried session has `null`. A refresh rewrites it, and iTerm2 reloads a changed
  Semantic History into open tabs (`PTYSession.m`, read 2026-12-13; Mac check F3).
- **DESIGN 3.7**: the synopsis gains `[--container-path PATH]`. In "The path", replace
  "and the container sees the workspace at the same path as the host (sandy mounts it
  there)" with: sandy mounts a workspace under `$HOME` elsewhere in the container
  (`/home/sandy/...`). An absolute path is therefore mapped first when the profile
  passes `--container-path` (D32). Then add a bullet, **Container paths** (step 15),
  with the rules of 5.2: validation and exit 2, normalise then match at a component
  boundary, `/`, the order (after the clean-up, before `resolve`, the existence and
  document checks), no mapping of URLs, relative paths or paths outside, and both
  caveats.
- **DESIGN section 5 item 5**: replace "The path seen inside the container is the
  workspace path, because sandy mounts the workspace at the same path." with: "The path
  seen inside the container is not the host path: sandy mounts a workspace under
  `$HOME` at `/home/sandy/<path relative to $HOME>` (tidepool#41). Relative paths work
  as they are. Absolute ones are mapped with the value sandy publishes from 2.14.0
  (D32, 3.7)."
- **DESIGN 3** ("Code layout"): add `containerpath.py` (step 15, pure).
- **README**, "Open files in VS Code", after the sentence on relative and absolute
  paths: an absolute path an agent prints inside its container (such as
  `/home/sandy/dev/project/src/x.py`) opens the same file on the host, once the host
  runs sandy 2.14.0 or later and you have refreshed. Before that, such a path opens as
  clicked, which usually means an empty file. Paths outside the workspace (`/tmp/...`,
  `/home/sandy/.claude/...`) are not mapped. Add the `--print` example with
  `--container-path` (a `sh` fenced line, so `test_command_lines_parse` checks it). Add
  that a link an agent's terminal output marks as a hyperlink (such as a rendered
  markdown link) is opened by iTerm2 itself and never reaches tidepool.
- **`docs/SANDY-CONTRACTS.md`**: 4.6.
- **`docs/MAC-CHECKS.md`**: 6.4.
- **`tests/fixtures/README.md`**: section 3.

## 9. Deviations

- **Stricter parse than the brief lists.** Besides the brief's rules (absolute, no
  control character, no empty, `.` or `..` component, no trailing `/`), a value must
  be valid UTF-8 (a JSON `\ud800` escape is not) and at most 4096 bytes. Both are
  sandy's own published guarantees (the paragraph and `--print-schema`'s `max_bytes`),
  so a value breaking them is as malformed as one with `..`. "Control character"
  includes C1 (U+0080 to U+009F) as well as C0 and DEL.
- **P is normalised before matching** (5.2). The brief says P is mapped "when P is
  `PATH + REST`". Read literally on raw text, `PATH/../x` would map outside the
  workspace. Normalising first keeps the spec's intent (the match is about the
  container workspace) and changes nothing for unmatched paths.
- **An invalid `--container-path` exits 2.** The brief does not say. It matches the
  existing handling of a relative `WORKSPACE`. Profiles never write an invalid value.
- **A refused value is a host warning**, as a malformed `activity` is. The brief says
  only "unknown for that session only, never an error for the host". The warning does
  not echo the value: it may hold control characters.
- **Five existing tests have their key lists edited**, and the Mac-check count and
  required list in `test_docs.py` change. See "Read this first". The brief's new
  document field forces this.
- `docs/DESIGN.md` 3.1, 3.5, 3.7 and section 5 change as the brief asks. Nothing in
  section 2 changes.

## 10. Out of scope

- Updating rappdw/sandy#662 (operator, once 2.14.0 ships) and moving section 1a into
  section 1 of the contracts doc (a later change, when sandy releases).
- Mapping paths outside the workspace (`~/.claude`, `/tmp`), or translating the
  host-spelling differences.
- A `tidepool list` column, or anything in the layout or the iTerm2 script.
- Choosing behaviour by sandy's version, or calling `--print-schema`.
- OSC 8 hyperlinks (iTerm2 opens them before Semantic History).

## Orchestrator additions (2026-12-13)

Approved after the implementer reported them. These are deviations from section 3, which
said no other test changes.

- `tests/test_iterm.py`, `PureTest.test_iterm_imports_pure`: `"tidepool.containerpath"`
  added to the allowed modules, since `iterm.py` imports the pure validator.
- `tests/test_printstate.py`, `PurityTest.test_printstate_imports_no_io`: tightened to
  compare full module names (it used the top-level package before). It allows exactly
  `tidepool.containerpath` besides the earlier standard-library modules, so an import of
  for example `tidepool.gather` still fails.
- `tests/test_printstate.py`, `FixtureHygieneTest`: the allowed path prefixes gain the
  exact prefix `/home/sandy/` (sandy's fixed in-container user, used by the new fixture).
- Existing tests whose only change is the key lists, the Mac-check count and
  `REQUIRED` are as listed in "Read this first".
