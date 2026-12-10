# Step 12: Workspace picker for `tidepool start`

Planned 2026-12-10 against `build` at `d42d90a` (branch `step-12-workspace-picker`).

**Read this first.**

- **One acceptance criterion cannot hold as written: "The existing step 10 tests still
  pass unchanged."** Two step 10 tests in `tests/test_start_pty.py` contradict the brief's
  own behaviour, and need a one-line edit each. **The operator must approve this before the
  step is implemented.**
  - The tests are `PromptTest.test_choose_all_by_number` (line 52) and
    `PromptTest.test_relative_workspace_asked_again` (line 85).
  - Each runs `tidepool start` on a terminal without a WORKSPACE. Under this step that
    makes tidepool ask the host for `--print-state light` over ssh before the start (the
    brief: "After the host is chosen and when no workspace was given, ask that host's
    sandy").
  - Each test then unpacks the fake ssh log with
    `(rec,) = [r for r in self.fh.log() if r["role"] == "ssh"]`, which demands exactly
    one ssh call. There are now two, so both tests fail with `ValueError: too many values
    to unpack`.
  - I confirmed this by patching a scratch copy of the repository so that `_start` runs
    `gather([host], ...)` before `ask_workspace` (2026-12-10). Exactly these two tests
    failed. The other 84 tests in `test_start_pty`, `test_start_cli`, `test_start` and
    `test_iterm_new` passed.
  - The fake ssh is shared with the gather tests (`tests/test_gather.py` asserts
    print-state calls under role `"ssh"`), so changing the fake's log is not a way out.
  - **Options:**
    - **(A, planned and recommended)** Narrow the filter on those two lines to the start
      call: `... if r["role"] == "ssh" and "--start" in r["argv"][-1]]`. Nothing else in
      either test changes. The prompts they expect still appear, because the fake host
      prints nothing for the print-state call. tidepool then falls back to the same
      `Workspace on HOST (absolute path): ` prompt, which is itself a criterion of this
      step.
    - **(B)** Make the list opt-in, for example a `--pick` option that the iTerm2 key
      passes. The step 10 tests then stay byte for byte. But a plain `tidepool start` would
      not offer the list, which goes against the brief's goal ("When `tidepool start` ...
      asks for a workspace, Dan picks one ...").
    - **(C)** Drop the criterion's word "unchanged" and accept any edit to step 10 tests.
      Not recommended: (A) is the minimum.
- **Section 2 of `docs/DESIGN.md` is not changed.** D28 and D29 cover this, and nothing
  needs a section 2 change.
- **A second existing test is edited, as in steps 10 and 11, because the brief adds Mac
  checks.** `tests/test_docs.py` `MacChecksTest.test_every_check_is_complete` pins the
  number of checks at `49`. It becomes `51` (S8 and S9 here), and `REQUIRED` gains
  `["12.W1", "12.W2"]`.
- No new sandy field is read. Step 11 already reads every `sandboxes[]` entry, and
  `running_containers[]` has been read since step 01. `docs/SANDY-CONTRACTS.md` and the
  consumer registration (rappdw/sandy#662) need no update.

## 1. Outcome

You run `tidepool start` on a terminal without a WORKSPACE (directly, or from the iTerm2
`tidepool_new()` key) and choose a host. tidepool prints `Asking HOST for its
workspaces...` and runs `sandy --print-state light` on that one host, the same way `list`
and `groups` do: over `ssh -n -T -o BatchMode=yes`, or directly for the local host, with
the configured timeout.

It then shows a numbered list of that host's workspaces that exist, newest `last_used_at`
first, each with its last-use time in local time. A workspace with a daemon session
running on that host now is marked `running`. `0` is "another path". You answer with:

- a number, which starts that workspace;
- `0`, which asks for a path with today's prompt;
- an absolute path typed straight in, which is used as if typed at that prompt.

If the host does not answer, or knows no existing workspace, tidepool says so and asks for
the path as before. Choosing a running workspace is allowed, and tidepool says the start
will leave that session as it is. Everything after the workspace is as in step 10: the
group question, the refusals before the start, the start itself, the exit codes and the
config edit.

Nothing changes in these cases:

- there is no terminal;
- the WORKSPACE is given on the command line;
- `tidepool start` is used in any non-interactive way.

## 2. Findings

### Read (2026-12-10)

- `CLAUDE.md`, `PLAN.md` (conventions and the step 12 brief), and `docs/DESIGN.md` in
  full: section 2 D28 and D29, 3.1, 3.2, 3.4, 3.5 "New session", 3.8 and 3.9.
- `docs/SANDY-CONTRACTS.md` §1 and §2a.
  - `sandboxes[]` lists every sandbox, running or not, with `workspace_path`,
    `workspace_exists` and `last_used_at`.
  - `running_containers[]` carries `daemon` and `sandbox`, the join key to
    `sandboxes[].name`.
  - When `docker_reachable` is `false`, `running_containers` is `null`, so which sessions
    are running is unknown. That is not the same as "none running".
  - §2a: "A second `--start` of a running session is a no-op." While a supervisor is still
    finishing, the workspace is locked and `--start` fails until it is done.
- `steps/10-start-a-session.md` and `steps/11-group-assistant.md` (structure, and the
  precedent for editing `test_docs`).
- The code as it is: `tidepool/start.py`, `tidepool/cli.py` (`_start`, `_groups`,
  `main`), `tidepool/gather.py`, `tidepool/hosts.py`, `tidepool/printstate.py`
  (`Sandbox`, `HostState.sandboxes`, `Session`), `tidepool/merge.py` (`HostResult`,
  `HostError`), `tidepool/survey.py`, `tidepool/listing.py` (`printable`,
  `format_started`), `tidepool/groups.py` (`normalise_path`) and `tidepool/iterm.py`
  (`start_argv`).
- The tests and fakes: `tests/test_start_pty.py`, `tests/test_start_cli.py`,
  `tests/test_start.py`, `tests/test_iterm_new.py`, `tests/test_docs.py`,
  `tests/fakes/__init__.py`, `tests/fakes/fake_host.py`, `tests/fakes/pty_driver.py`,
  and `tests/fixtures/README.md` with `tests/fixtures/groups/host-{a,b,m}.json`.

### Verified by running (this machine, Python 3.13.5; CI proves 3.9)

- `make check` on the branch as checked out: 799 tests, OK.
- The prototype described at the top: with one extra `gather` before `ask_workspace`,
  only `test_choose_all_by_number` and `test_relative_workspace_asked_again` fail.
- `normalize_sandy_time` (`tidepool/utctime.py`):
  - `"2026-12-06T07:30:00.5Z"` becomes `2026-12-06T07:30:00Z`;
  - `"2026-12-05 10:00:00 -0700 MST"` becomes `2026-12-05T17:00:00Z`;
  - `"last week"` and `None` become `None`.
- `normalise_path("dev/relative")` returns `"/dev/relative"`. **Dead end:** normalising
  first would turn a relative `workspace_path` into a wrong absolute one. So the raw path
  is checked with `workspace_problem` before it is normalised (5.1).
- `format_started("2026-12-05T17:00:00Z", timezone.utc)` returns `"2026-12-05 17:00"`.
  For `None` it returns `"unknown"`.

### What the existing code already gives

- **`gather([host], timeout)`** returns one `HostResult`. It already handles a local host
  (sandy run directly), every error kind (`timeout`, `unreachable`, `sandy-not-found`,
  `not-json`, ...) and Ctrl-C: on `KeyboardInterrupt` it kills its children and re-raises.
  Its child's stdin is `/dev/null`, so the query never eats what the user types ahead.
- **`main`** turns `KeyboardInterrupt` into `tidepool: interrupted` and exit 130. Ctrl-C
  during the query therefore ends tidepool with nothing started, without new code.
- **`HostState.sandboxes`** holds every `sandboxes[]` entry as a `Sandbox`. A badly typed
  field sets `problem` rather than failing the host (step 11).
- **`HostState.sessions`** holds the daemon sessions that join a sandbox with a
  `workspace_path`. Non-daemon containers are not in it. When Docker is unreachable it
  is `()`.
- **`survey()` (step 11) is not reused.** It merges hosts, and it normalises before any
  check, which is the dead end above. A one-host function in `start.py` is simpler, and it
  sits beside the rules it applies (`workspace_problem`), so `survey.py` (step 11's,
  shared with `groups`) is left alone.
- **The fake ssh supports `sequence`** (`tests/fakes/fake_host.py` `pick`). One
  invocation counter is kept per role and alias, so
  `add_remote("host-a", sequence=[{"stdout_file": F}, {"exit": 0}])` answers the
  print-state call with the fixture and the start with exit 0. The fake local sandy
  supports the same: `add_local_sandy(sequence=[...])`.
- **Ctrl-C cannot be tested through `PtyRun`.** `PtyRun` starts the child with
  `start_new_session=True` and never makes the pty its controlling terminal, so `^C`
  raises no SIGINT. Ctrl-D (end of input) works, and the step 10 tests use it. Ctrl-C
  during the query is therefore proved at unit level (6, B10), on top of `main`'s
  existing handler.

### Not checkable here

The real list from Dan's hosts, the `running` marks against `tidepool list`, and the
iTerm2 key showing the list. These are Mac checks S8 and S9 (section 6). The fakes play
back sandy's documented `--print-state light` shape, invented for this step (5.6).

## 3. Files

| File | Change |
|---|---|
| `tidepool/start.py` | Add `KnownWorkspace`, `KnownWorkspaces`, `known_workspaces()`, `render_workspace_list()` and `choose_workspace()`. Existing functions unchanged (`ask_workspace` is called by `choose_workspace` for "another path" and the fallbacks). |
| `tidepool/cli.py` | In `_start`, when `workspace is None`, call `choose_workspace(host, fetch, read_line, sys.stdout)` instead of `ask_workspace(...)`, with `fetch = lambda h: gather([h], config.timeout)[0]`. The help text of the `workspace` positional gains "(default: ask, with a list of the host's workspaces)". Nothing else. |
| `tests/test_start_picker.py` | New. Unit tests of the four new functions, with a fake `fetch` and `feeder`. |
| `tests/test_start_picker_pty.py` | New. The real CLI on a pseudo-terminal, with fake ssh and sandy (`tests/fakes`). |
| `tests/fixtures/start/picker-host.json` | New. A one-host `--print-state light` document with the edge cases of 5.6. |
| `tests/fixtures/README.md` | One row for `start/picker-host.json` in the `start/` table. |
| `tests/test_start_pty.py` | **Two-line edit, pending the operator (see the top).** Lines 52 and 85 only. |
| `tests/test_docs.py` | `49` becomes `51`, and `REQUIRED` gains `+ ["12.W1", "12.W2"]`. |
| `README.md` | "Start a session": item 2 rewritten, plus a short example block (7.1). |
| `docs/DESIGN.md` | 3 (the sentence on `tidepool start` beside the flow), and 3.8: a new paragraph "The workspace list" and an exit-status clause (7.2). Not section 2. |
| `docs/MAC-CHECKS.md` | New checks S8 and S9 under "tidepool start", two Results rows, the side-effects paragraph ("S1 to S7" becomes "S1 to S9"), and S6's Run wording (7.3). |

No change to `tidepool_tabs.py`, `iterm.py`, `gather.py`, `survey.py`, `printstate.py`
or the fakes. The new-session tab already runs `tidepool start --config=...` with no host
or workspace, on a terminal, so it gets the list as it stands.

## 4. Interfaces

All in `tidepool/start.py`. 3.9 syntax, with `from __future__ import annotations` (already
there). New imports: `datetime.tzinfo`; `HostResult` from `tidepool.merge`;
`format_started` from `tidepool.listing`; `normalize_sandy_time` from `tidepool.utctime`.

```python
@dataclass(frozen=True)
class KnownWorkspace:
    path: str                    # normalised (groups.normalise_path); passes workspace_problem
    last_used_at: Optional[str]  # UTC "YYYY-MM-DDTHH:MM:SSZ", or None (unknown)
    running: Optional[bool]      # a daemon session for it runs on the host now;
                                 # None when Docker was not reachable (unknown)


@dataclass(frozen=True)
class KnownWorkspaces:
    alias: str
    workspaces: Tuple[KnownWorkspace, ...]  # in list order (5.2); () when error is set
    error: Optional[str]                    # the HostError message when the host did not answer
    docker_reachable: Optional[bool]        # None when error is set


def known_workspaces(result: HostResult) -> KnownWorkspaces: ...
    # Pure.

def render_workspace_list(known: KnownWorkspaces,
                          tz: Optional[tzinfo] = None) -> str: ...
    # Pure. The header, the item lines and the "0" line; no prompt. tz=None means local
    # time (as format_started).

def choose_workspace(host: Host,
                     fetch: Callable[[Host], HostResult],
                     readline: Callable[[], Optional[str]],
                     out: TextIO,
                     tz: Optional[tzinfo] = None) -> str: ...
    # Returns a normalised absolute path. Raises Cancelled on end of input.
    # Lets KeyboardInterrupt from fetch or readline propagate.
```

**CLI.** No new option. `tidepool start [--config PATH] [--group GROUP | --no-group] [--]
[HOST [WORKSPACE]]` as before. Exit statuses are as in 3.8. Ctrl-C while the host is being
asked gives `tidepool: interrupted` and 130, through `main`'s existing handler.

### Exact texts

All of these go to `out`, which is stdout in the CLI, like the other prompts. `A` is
`printable(host.alias)` and `P` is `printable(path)`.

| When | Text |
|---|---|
| before `fetch` | `Asking A for its workspaces...\n` (flushed before `fetch` is called) |
| host failed | `  could not list the workspaces on A: MSG\n`, where MSG is `printable(error)`; then `ask_workspace` |
| no workspace in the list | `  sandy knows no existing workspace on A\n`; then `ask_workspace` |
| list header | `Workspaces on A (last used, newest first):\n` |
| Docker unreachable (after the header) | `  (Docker is not reachable on A, so running sessions are not marked)\n` |
| item line | see the format below |
| last list line | `  ` + `"0".rjust(w)` + `  another path\n` |
| prompt | `Workspace [0-N, or a path]: ` (N is the number of items) |
| bad number, or empty answer | `  type a number from 0 to N, or an absolute path\n`, then the prompt again |
| typed text that is not a usable path | `  ` + `workspace_problem(text)` + `\n`, then the prompt again (the list is not reprinted) |
| a running workspace chosen (by number or typed) | `  P already has a running session on A; starting it again leaves it as it is\n` |

**Item line.** Let `n = len(items)`, `w = len(str(n))`, and
`pw = max(len(printable(x.path)) for x in items)`. Then:

```python
line = ("  %s  %s  %s  %s" % (str(i).rjust(w), printable(x.path).ljust(pw),
                              format_started(x.last_used_at, tz).ljust(16),
                              "running" if x.running is True else "")).rstrip() + "\n"
```

For `tests/fixtures/groups/host-a.json` at UTC this gives exactly the text below (the PTY
test asserts it). The prompt has a trailing space and no newline.

```
Workspaces on host-a (last used, newest first):
  1  /home/user/dev/tidepool       2026-12-04 10:00  running
  2  /home/user/dev/forge/web      2026-12-03 10:00
  3  /home/user/dev/forge/api      2026-12-02 10:00
  4  /home/user/dev/sandy          2026-12-01 10:00  running
  5  /home/user/dev/sandy-ui       2026-11-20 10:00  running
  6  /home/user/dev/sandy-plugins  2026-11-01 10:00
  7  /home/user/dev/recipes        2026-10-01 10:00
  8  /home/user/dev/zork           2026-09-15 10:00
  9  /home/user/dev/notes          unknown           running
  0  another path
Workspace [0-9, or a path]: 
```

## 5. Behaviour and edge cases

### 5.1 Which workspaces are listed (`known_workspaces`)

- **`result.error` is set:** return `KnownWorkspaces(alias, (), error.message, None)`.
- **Otherwise**, `state = result.state`. Walk `state.sandboxes` in order and keep an entry
  only when all of these hold:
  - `problem is None`;
  - `workspace_exists is True` (`False` and `None` are skipped);
  - `workspace_path is not None`;
  - `workspace_problem(workspace_path) is None`, checked on the **raw** path, before it is
    normalised. This keeps out a relative path, a control character, and a `.` or `..`
    part. A path `tidepool start` would refuse is never offered.
- **Normalise the path** of each kept entry with `normalise_path`. Entries with the same
  normalised path are one item:
  - its `last_used_at` is the newest of their `normalize_sandy_time(last_used_at)` values
    (an unreadable time counts as `None`);
  - it is running if any of them is (below).
- **Running.**
  - When `state.docker_reachable` is `False`, `running` is `None` for every item.
  - Otherwise, `running` is `True` when the normalised path equals
    `normalise_path(s.workspace_path)` for some `s` in `state.sessions`, and `False`
    when not.
  - Only daemon sessions count, because `sessions` holds only those. A foreground
    (`daemon: false`) container does not make its workspace `running`.
  - A daemon session whose sandbox has `workspace_exists: false` marks nothing, because
    that workspace is not listed.
- **Warnings are not printed.** A sandbox with a `problem` is left out silently (unlike
  `groups`, which warns). The list is a convenience, and the path prompt is always one
  `0` away.

### 5.2 Order

- Items with a `last_used_at` come first, newest first.
- Then items whose `last_used_at` is `None`.
- Ties within either part go by `path` in code-point order.

All times are the same UTC `...Z` form, so comparing the strings is comparing the times.
For example: sort by `path`, then do a stable sort by time descending, with `None` last.

### 5.3 The conversation (`choose_workspace`)

1. Write the "Asking" line, flush, and call `fetch(host)` once. Do not catch exceptions
   around `fetch`: `KeyboardInterrupt` must reach `main`. `gather` turns any other
   failure into a `HostResult` error itself.
2. `known = known_workspaces(result)`. If `known.error` is set, write the fallback line
   and `return ask_workspace(host, readline, out)`. If `known.workspaces` is empty, write
   the "no workspace" line and do the same.
3. Write `render_workspace_list(known, tz)`. Then loop on the prompt through `_ask`,
   which strips the answer and raises `Cancelled` at end of input:
   - **All ASCII digits** (`answer.isascii() and answer.isdigit()`):
     - `0`: `return ask_workspace(host, readline, out)`;
     - `1..N`: the item;
     - anything else: the "type a number" line, then loop.
   - **Empty:** the "type a number" line, then loop.
   - **Anything else** is a typed path. If `workspace_problem(answer)` gives a problem,
     write it and loop. Otherwise the result is `normalise_path(answer)`. If that equals
     a listed item's path, use that item, so a typed running path also gets the note.
4. If the chosen item has `running is True`, write the note line. Return its `path`.

Other rules:

- The list is printed once. A re-prompt does not reprint it.
- There is no default for an empty answer. Enter alone must not start anything.
- A number with spaces around it (`" 3 "`) is accepted, since `_ask` strips the answer.
- The list has no length cap. All items are shown (Out of scope).

### 5.4 The CLI (`_start`)

- Only the line `workspace = ask_workspace(host, read_line, sys.stdout)` changes. It
  becomes `workspace = choose_workspace(host, lambda h: gather([h], config.timeout)[0],
  read_line, sys.stdout)`.
  - It runs only where `ask_workspace` ran before: on a terminal, when no WORKSPACE was
    given.
  - Without a terminal, `_start` returns 2 earlier, before any query (unchanged; the
    existing `test_start_cli.ArgsTest.test_missing_workspace` asserts the fake log is
    empty).
- The query happens **after** the host is chosen, and **before** the group question.
  `ask_group` gets the chosen path exactly as it would have got a typed one. So the
  group menu's first line, the `earlier`/`glob` refusals and the config edit behave as in
  step 10.
- The query uses `gather`, so a remote host is asked with
  `ssh -n -T -o BatchMode=yes ALIAS '~/.local/bin/sandy --print-state light'`, the
  configured sandy path and `config.timeout`. A local host runs its sandy directly.
  - `BatchMode=yes` means a host that needs a password fails the query (`unreachable`).
    tidepool then falls back to the path prompt, and the start itself (`ssh -t`, no
    BatchMode) can still ask for the password. The README says so.
- The start uses the normalised path from the list. That is the path sandy reported, so
  a group pattern added for it matches what `list` shows later.

### 5.5 Things easy to get wrong

- **Write to `out`, not stderr.** On a pty both appear, but the ordering with the prompts
  must hold. Every other prompt-time message in `start.py` already goes to `out`.
- **Do not reuse `survey()`.** It normalises before checking (2, dead end) and merges
  hosts.
- **`running` uses `is True`.** `None` (unknown) must not print `running`, and must not
  be shown as "not running" either. The Docker line says why nothing is marked.
- **Do not catch `Exception`** around `fetch` or the prompts.
- **Escape everything printed** from sandy with `printable`: the alias, the paths and the
  error message.
- **The `0` path and the fallbacks call the existing `ask_workspace`,** so its prompt
  text `Workspace on A (absolute path): ` stays exactly as step 10's tests expect.

### 5.6 The new fixture `tests/fixtures/start/picker-host.json`

This is a minimal schema-4 light document, invented with placeholders only, like
`groups/*.json`: top-level `schema_version: 4`, `host_id: "host-a"`,
`host_id_source: "hostname"`, `docker_reachable: true`. Each sandbox has `name`,
`workspace_path`, `workspace_exists`, `agents: ["claude"]`, `last_used_at`, and one
unknown field `"path"`.

**`sandboxes[]`, in this order:**

| name | workspace_path | exists | last_used_at |
|---|---|---|---|
| `alpha-5a5a0001` | `/home/user/dev/alpha` | true | `2026-12-05T09:00:00Z` |
| `beta-5a5a0002` | `/home/user/dev/beta/` | true | `2026-12-01T08:00:00Z` |
| `beta-5a5a0003` | `/home/user/dev/beta` | true | `2026-12-06T07:30:00.5Z` |
| `gamma-5a5a0004` | `/home/user/dev/gamma` | true | `2026-12-05 10:00:00 -0700 MST` |
| `delta-5a5a0005` | `/home/user/dev/delta` | true | `2026-12-05T09:00:00Z` |
| `eps-5a5a0006` | `/home/user/dev/eps` | true | `null` |
| `zeta-5a5a0007` | `/home/user/dev/zeta` | true | `"last week"` |
| `gone-5a5a0008` | `/home/user/dev/gone` | false | `2026-12-07T00:00:00Z` |
| `legacy-5a5a0009` | `null` | `null` | `null` |
| `dots-5a5a000a` | `/home/user/dev/../etc/x` | true | `2026-12-07T00:00:00Z` |
| `bell-5a5a000b` | `"/home/user/dev/be\u0007ll"` | true | `2026-12-07T00:00:00Z` |
| `rel-5a5a000c` | `dev/relative` | true | `2026-12-07T00:00:00Z` |
| `bad-5a5a000d` | `/home/user/dev/bad` | `"yes"` (a string: `problem`) | `2026-12-07T00:00:00Z` |

**`running_containers[]`** (each with `name`, `sandbox`, `daemon`, `attached_clients`,
`started_at` `2026-12-07T08:00:00Z`, `updated_at` `null`):

- `beta-5a5a0002`, daemon `true`, 0 clients;
- `alpha-5a5a0001`, daemon `true`, 1 client;
- `gamma-5a5a0004`, daemon `false`, clients `null`;
- `gone-5a5a0008`, daemon `true`, 0 clients.

Checked while planning (2026-12-10): built in memory exactly as above,
`parse_print_state` accepts it. The daemon `gone` session still joins, because its
sandbox has a path, and `bad` only gets a `problem`. A throwaway script applying 5.1 and
5.2 to it gave the table below.

**Expected `known_workspaces`** (alias `host-a`):

| # | path | last_used_at | running |
|---|---|---|---|
| 1 | `/home/user/dev/beta` | `2026-12-06T07:30:00Z` | True |
| 2 | `/home/user/dev/gamma` | `2026-12-05T17:00:00Z` | False |
| 3 | `/home/user/dev/alpha` | `2026-12-05T09:00:00Z` | True |
| 4 | `/home/user/dev/delta` | `2026-12-05T09:00:00Z` | False |
| 5 | `/home/user/dev/eps` | None | False |
| 6 | `/home/user/dev/zeta` | None | False |

`docker_reachable` is True and `error` is None.

Why each row is where it is:

- **beta:** merges two sandboxes. It takes the newer time, with the fraction dropped,
  and it is running through the trailing-slash entry.
- **gamma:** the Docker time form, converted to UTC. Its container is not a daemon, so it
  is not running.
- **alpha before delta:** a tie, broken by path.
- **eps and zeta:** `None` times, last, by path. zeta's time is unreadable.
- **Left out:** `gone`, `legacy`, `dots`, `bell`, `rel` and `bad`.

## 6. Tests

Fakes: `tests/fakes` (`FakeHosts`, `fake_host.py`, `PtyRun`), unchanged. Unit tests use a
fake `fetch` defined in the test, which returns a `HostResult` built with
`HostResult.from_output(alias, bytes)` from a fixture, or
`HostResult(alias, error=HostError(kind, msg))`, and records each call. Unit tests also
use `feeder` (a copy of the one in `test_start.py`) and `io.StringIO`.

`tests/test_start_picker.py` (unit):

- `KnownTest`
  - `test_fixture_order_and_marks`: `picker-host.json` gives exactly the 5.6 table.
  - `test_groups_fixture`: `groups/host-a.json` gives the nine paths in the 4 order, with
    `running` True for tidepool, sandy, sandy-ui and notes and False for the rest.
  - `test_docker_unreachable_running_unknown`: `groups/host-b.json`. Every `running` is
    None and `docker_reachable` is False. The order is
    `/home/user/dev/sandy-ui`, `/home/user/work/acme/sandy-ui`, `/home/user/work/acme/app`,
    `/home/user/work/acme/site`, `/home/user/dev/blog`.
  - `test_error_result`: `error` is the message, `workspaces == ()` and
    `docker_reachable` is None.
  - `test_no_sandboxes`: an inline minimal document (`sandboxes: []`,
    `running_containers: []`) gives `()` with no error. (`print-state/light-no-sessions.json`
    is not suitable: it has existing workspaces.)
- `RenderTest`
  - `test_exact_text_groups_fixture`: equals the 4 block without the prompt line, at
    `tz=timezone.utc`.
  - `test_docker_line`: for `groups/host-b.json`, the second line is the Docker line and
    no line ends with `running`.
  - `test_width_ten_or_more`: twelve items. The number column is two wide (` 1`, `12`)
    and the last line is `   0  another path`.
  - `test_control_characters_escaped`: an alias with `\x1b` is shown escaped. Build the
    `KnownWorkspaces` by hand; the paths are already filtered.
- `ChooseTest` (all with `tz=timezone.utc`)
  - `test_asking_line_before_fetch`: the fake fetch records `out.getvalue()` when it is
    called. That value ends with `Asking host-a for its workspaces...\n`, and fetch is
    called exactly once, with the host.
  - `test_number_returns_path`: answer `4` returns `/home/user/dev/sandy`.
  - `test_zero_asks_path`: answers `0`, then `/home/user//x/`. Returns `/home/user/x`,
    and the output contains `Workspace on host-a (absolute path): `.
  - `test_typed_absolute_path`: answer `/home/user/dev/new/` returns
    `/home/user/dev/new`, with no path prompt.
  - `test_typed_relative_refused_and_reasked`: answers `dev/x`, then `2`. The output has
    `  not an absolute path: it must start with /\n` followed by a second
    `Workspace [0-9, or a path]: `, and the list appears only once.
  - `test_out_of_range_and_empty`: answers `10`, ``, then `1`. Two "type a number" lines.
  - `test_running_choice_noted`: answer `1` (tidepool, running) gives the note line.
    Answer `2` (not running) gives none. A typed `/home/user/dev/sandy/` also gives the
    note.
  - `test_failed_host_falls_back`: an error result with message `no answer within 10
    seconds`. The output is the Asking line, then
    `  could not list the workspaces on host-a: no answer within 10 seconds\n`, then the
    path prompt. No list is shown.
  - `test_empty_list_falls_back`: the "no existing workspace" line, then the path prompt.
  - `test_cancel_at_list`: end of input raises `Cancelled`.
  - `test_keyboard_interrupt_propagates`: the fetch raises `KeyboardInterrupt`;
    `choose_workspace` raises it, and nothing is read.

`tests/test_start_picker_pty.py` (the real CLI on a pty; `TZ=UTC`). The config is
`[host host-a]\n[host host-x]\n[host mac]\nlocal = yes\n[group g]\nmatch = nothing\n`.
`host-x` has no fake file, so ssh exits 255.

- `test_list_order_and_marks_then_start`
  - Setup: `add_remote("host-a", sequence=[{"stdout_file":
    "tests/fixtures/groups/host-a.json"}, {"exit": 0}])`.
  - Run `start host-a`. Expect the Asking line, then the exact 4 block.
  - Send `4`, then `2` (no group) at `Group [1-3, Enter for 1]: `. The exit is 0.
  - The ssh log has two records, in order:
    - the first `argv` equals `["-n", "-T", "-o", "BatchMode=yes", "host-a",
      "~/.local/bin/sandy --print-state light"]`;
    - the second ends with `"~/.local/bin/sandy --start --workspace /home/user/dev/sandy"`
      and has `-t`.
  - The output contains the running note for `/home/user/dev/sandy`.
- `test_choose_by_number_with_group`
  - Same setup. Choose `2` (`/home/user/dev/forge/web`), then group `3` (`g`). The exit
    is 0.
  - The config gains `/home/user/dev/forge/web` as a continuation line after
    `match = nothing`, as step 10's rule gives. The start record names that path.
  - No running note.
- `test_zero_asks_for_path`: choose `0`, expect `Workspace on host-a (absolute path): `,
  send `/home/user/dev/new`. The start record names it.
- `test_not_json_falls_back`
  - Setup: `sequence=[{"stdout": "\u001b]0;title\u0007{}"}, {"exit": 0}]`.
  - Expect `  could not list the workspaces on host-a: output is not a single JSON
    document`. Assert this prefix only; the rest is step 01's message, already tested.
  - Then the path prompt. Send a path; the exit is 0.
- `test_unreachable_host_falls_back`: choose host `host-x` by name at the host prompt
  (run `start` without arguments). Expect
  `  could not list the workspaces on host-x: ssh could not reach the host (exit 255)`,
  then the path prompt. Send a path, then `2`. The exit is 255 (the start fails too), and
  there are two ssh records.
- `test_local_host_list`
  - Setup: `add_local_sandy(sequence=[{"stdout_file":
    "tests/fixtures/groups/host-m.json"}, {"exit": 0}])`.
  - Run `start mac`. The list shows host-m's four paths, all `running`, in the order
    `/Users/user/scratch`, `/Users/user/dev/sandy`, `/Users/user/dev/forge/cli`,
    `/Users/user/dev/forge/web/old`.
  - Choose `1`, then `2`. The exit is 0.
  - The log holds two `sandy` records: argv `["--print-state", "light"]`, then
    `["--start", "--workspace", "/Users/user/scratch"]`. There is no ssh record.
- `test_docker_unreachable_list`: with `groups/host-b.json` the Docker line is shown and
  `running` is not. Choose `1`; the exit is 0.
- `test_ctrl_d_at_list`: send `\x04` at the list prompt. The exit is 130, with
  `cancelled; nothing was started`, and exactly one ssh record (the print-state call).
- `test_workspace_given_no_query`: `start --no-group -- host-a /home/user/dev/x` on the
  pty with `add_remote("host-a")`. There is exactly one ssh record, the start, and no
  `Asking` in the output.

### Criteria

| # | Criterion | Proved by | Against |
|---|---|---|---|
| A1 | The list's order and marks, from a fixture | `test_start_picker_pty.test_list_order_and_marks_then_start` (exact text); `test_start_picker.KnownTest.*`, `RenderTest.test_exact_text_groups_fixture` | fake ssh and fixtures; pure code |
| A2 | Choosing by number starts that workspace | `test_list_order_and_marks_then_start`, `test_choose_by_number_with_group`, `test_local_host_list`; `ChooseTest.test_number_returns_path` | fake ssh, fake local sandy |
| A3 | `0` asks for a path | `test_zero_asks_for_path`; `ChooseTest.test_zero_asks_path` | fake ssh |
| A4 | A failed host falls back to the path prompt with a message | `test_not_json_falls_back`, `test_unreachable_host_falls_back`; `ChooseTest.test_failed_host_falls_back` | fake ssh (bad output, exit 255) |
| A5 | A running session is marked | `test_list_order_and_marks_then_start` (`running` on lines 1, 4, 5, 9); `KnownTest.test_fixture_order_and_marks` (daemon only; trailing-slash merge); `ChooseTest.test_running_choice_noted` | fixtures |
| A6 | The step 10 tests still pass | the full gate. `test_start_pty`'s two lines are edited as the top says, pending the operator; `test_start`, `test_start_cli`, `test_start_argv` and `test_iterm_new` are unchanged | real CLI, fakes |
| A7 | Mac check: the key shows the list for a real host and starts the choice | `docs/MAC-CHECKS.md` S9 (and S8 for the terminal), present per `test_docs.MacChecksTest` (count 51, `12.W1`, `12.W2`) | real Mac: Dan |
| B1 | Without a terminal nothing changes: no query, exit 2 | existing `test_start_cli.ArgsTest.test_missing_workspace` (log empty) | fake ssh |
| B2 | A given WORKSPACE means no query | `test_workspace_given_no_query`; existing `test_iterm_new.test_real_tidepool_start_in_tab` (one ssh record) | fake ssh |
| B3 | The local host is asked directly, without ssh | `test_local_host_list` | fake local sandy |
| B4 | Docker unreachable: running is unknown, not "no" | `KnownTest.test_docker_unreachable_running_unknown`, `RenderTest.test_docker_line`, `test_docker_unreachable_list` | fixture |
| B5 | Typed paths at the list: absolute accepted, relative refused and asked again; out of range and empty asked again; no default | `ChooseTest.test_typed_absolute_path`, `test_typed_relative_refused_and_reasked`, `test_out_of_range_and_empty` | pure |
| B6 | Ctrl-D at the list: 130, nothing started | `test_ctrl_d_at_list`; `ChooseTest.test_cancel_at_list` | fake ssh |
| B7 | Unusable sandboxes are never offered (exists false or null, null path, `..`, control character, relative, badly typed) | `KnownTest.test_fixture_order_and_marks` | fixture |
| B8 | The group question follows and works on the chosen path | `test_choose_by_number_with_group` | fake ssh |
| B9 | The query is exactly gather's command | `test_list_order_and_marks_then_start` (argv asserted) | fake ssh |
| B10 | Ctrl-C during the query is not swallowed | `ChooseTest.test_keyboard_interrupt_propagates` (with `main`'s existing handler; PTY cannot raise SIGINT, see 2) | pure |
| B11 | The Asking line comes before the wait | `ChooseTest.test_asking_line_before_fetch` | pure |
| B12 | Docs: Mac checks complete, README commands parse | `test_docs` (edited count; existing parsers) | docs |

**Mac checks** (written into `docs/MAC-CHECKS.md` by the implementer; 7.3): W1 is S8,
the list in a terminal. W2 is S9, the list from the key.

## 7. Docs to write

### 7.1 README, "Start a session"

- **Replace item 2 with:** "**The workspace.** tidepool asks that host's sandy (the same
  `--print-state light` as `list`) and shows the workspaces it knows there, the
  most recently used first, with the time each was last used. Workspaces with a session
  running now are marked `running`. Answer with a number. Choosing a running one is
  allowed: sandy leaves that session as it is. `0` asks for another path. You can also type
  an absolute path straight away. A relative path, or one with a `.` or `..` part, is
  refused and asked again. If the host does not answer in time (or needs a password: the
  question runs with ssh's `BatchMode`), or knows no workspace, tidepool says so and asks
  for the path. tidepool does not check that a typed folder exists; sandy does (see
  below)."
- **Add a ` ```text ` block** with a short example. Not `console`, because `test_docs`
  runs every `console` block. Use placeholder paths and three items, in the 4 format.
- In "Without a terminal ...", add: "Nothing is asked of the host either."
- In the iTerm2 paragraph, "asks the same questions" stays true; add "including the
  workspace list".

### 7.2 `docs/DESIGN.md`

- **Section 3, the sentence after the diagram:** "`tidepool start` (3.8) is outside this
  flow: it asks one host for its workspaces (gather, for that host only) when it needs to
  ask for one, runs `sandy --start` on that host and, for a chosen group, adds one line
  to the configuration file."
- **3.8, "Arguments":** "the workspace" in the order of questions becomes "the workspace
  (from a list, below)".
- **3.8, a new paragraph "The workspace list"** after "Arguments". Written with step 12,
  2026-12-10, and it summarises 5.1 to 5.4:
  - when it is asked: a terminal and no WORKSPACE;
  - how the host is asked: `gather` for that one host, `config.timeout`;
  - which entries are listed: 5.1's filter, the raw path checked by the workspace rules
    before it is normalised, and duplicates merged;
  - the order (5.2) and the line format, with times in local time (D15);
  - `running`: a daemon session for that path in `running_containers[]`, and unknown when
    Docker is not reachable;
  - the answers: a number, `0`, or a typed path; no default;
  - the fallbacks: a failed host, or an empty list;
  - the note for a running choice (contract 2a: a second `--start` is a no-op);
  - that messages go to stdout with the prompts.
- **3.8, "Exit status":** `130` "when cancelled at a prompt (end of input or Ctrl-C), or
  by Ctrl-C while the host is asked for its workspaces, nothing started".

### 7.3 `docs/MAC-CHECKS.md`

- **Side effects paragraph:** "S1 to S7" becomes "S1 to S9". Add: "S8 starts only a
  workspace that is already running, which sandy leaves as it is."
- **S6 Run:** "At the workspace prompt type a relative path ..." becomes "At the
  workspace list type a relative path such as `dev/x` once (or, if the host did not
  answer, at the path prompt), then `/home/YOU/dev/tp-scratch`, then choose a group by
  number." The Expect is unchanged; the refusal text is the same at the list.
- **New `### S8. The workspace list in a terminal`**, `**Source:** 12.W1`.
  - Run (in a `sh` block): `tidepool list`, then `tidepool start --no-group`.
  - Steps: choose `ALIAS` by number; at the list, choose a workspace marked `running`;
    afterwards `echo $?`.
  - Expect:
    - `Asking ALIAS for its workspaces...`, then `Workspaces on ALIAS (last used, newest
      first):`;
    - the host's existing workspaces, newest first, times in local time;
    - exactly the sessions `tidepool list` shows for `ALIAS` marked `running`;
    - `0  another path` last;
    - after the choice, the `already has a running session` line, sandy's output, the
      `started` line and `0`.
  - If not: report the list (paths replaced), which sessions were or were not marked, and
    the output of `ssh -o BatchMode=yes ALIAS true`.
  - Also: run it once more with the Mac's network off. The message `could not list the
    workspaces on ALIAS: ...` appears, then the path prompt; Ctrl-D leaves with 130.
- **New `### S9. The workspace list from the key`**, `**Source:** 12.W2`.
  - Run (numbered clicks):
    1. Make sure the scratch workspace from S1 exists on `ALIAS` and is stopped
       (`sandy --stop --workspace SCRATCH`).
    2. Press the `tidepool_new()` key and choose `ALIAS`.
    3. Choose the scratch workspace by its number, and "none" for the group.
  - Expect: the list appears in the `tidepool: new session` tab, with the scratch
    workspace not marked `running`. The start succeeds, the tab closes, and the session's
    own tab appears after the refresh.
  - If not: report the tab's text and the script console.
- **Results table:** add `| S8 | |` and `| S9 | |` after `S7`, keeping the table's order
  the same as the checks'.

### 7.4 `tests/fixtures/README.md`

Add a row to the `start/` table: "`picker-host.json`: step 12, invented, placeholders
only. One host's `--print-state light` with the workspace-list edge cases (a duplicate
path with a trailing slash, the Docker time form, a tie, null and unreadable times, a
non-daemon container, and sandboxes that must not be offered). Expected result in
`steps/12-workspace-picker.md` 5.6."

## 8. Verification

```sh
make check
python3 -m unittest -v tests.test_start_picker tests.test_start_picker_pty \
    tests.test_start_pty tests.test_start tests.test_start_cli tests.test_start_argv \
    tests.test_iterm_new tests.test_docs tests.test_python_floor
git diff build -- tests/test_start_pty.py     # exactly the two lines at the top, and only if the operator approved
git diff build -- tests/test_docs.py          # 49 -> 51 and REQUIRED + ["12.W1", "12.W2"]
git diff build --stat                         # only the files in section 3
python3 - <<'EOF'
import ast, pathlib
for p in pathlib.Path("tidepool").rglob("*.py"):
    ast.parse(p.read_text(), feature_version=(3, 9))
for p in pathlib.Path("tests").rglob("*.py"):
    ast.parse(p.read_text(), feature_version=(3, 9))
print("3.9 syntax ok")
EOF
grep -rnE "/home/[a-z]+|/Users/[a-z]+" tests/fixtures/start/picker-host.json   # only /home/user
```

The verifier should also check by reading:

- `choose_workspace` catches no exception around `fetch`;
- `known_workspaces` checks the raw path before normalising;
- every printed string from sandy goes through `printable`;
- 3.8 in `docs/DESIGN.md` describes what the code does (7.2).

## 9. Deviations

- **The edit to two lines of `tests/test_start_pty.py`**, against the brief's "unchanged".
  It is forced by the brief's own behaviour (see the top) and needs the operator's
  approval. If it is refused, the operator chooses between options B and C at the top.
- **`tests/test_docs.py` count and `REQUIRED`**, as steps 10 and 11 did, because the
  brief adds Mac checks.
- **Two Mac checks instead of the brief's one.** S9 is the brief's check (the key). S8
  adds the terminal list with the `running` marks against `tidepool list` and the
  fallback, which a terminal shows more plainly than a tab.
- **Additions the brief does not ask for:**
  - the last-use time on each line (D15: local time), because it explains the order;
  - the note when a running workspace is chosen;
  - typing a path directly at the list. The brief allows this: "(or typed text)".
- `docs/DESIGN.md` is not edited by this plan. The implementer writes 7.2; no contract
  changes.

## 10. Out of scope

- **Long lists:** paging, filtering or search, and a cap on the number of items.
- Workspaces known on other hosts, and suggesting a host for a workspace.
- Caching the host's answer, or reusing the last `tidepool iterm` document instead of
  asking.
- Any change to the iTerm2 script, the layout, `gather` or the fakes.
- Showing agents or attached clients in the list. Starting does not attach, so D24 does
  not apply.
- Creating a workspace folder. sandy refuses one that does not exist (exit 1), as in
  step 10.

## Operator answers (2026-12-10)

- **Step 10 tests:** option A. In `tests/test_start_pty.py`, the two ssh-count assertions (lines 52 and 85) are narrowed to count only the `--start` call (`... and "--start" in r["argv"][-1]`). Nothing else in either test changes. This is the only approved edit to an existing step 10 test.
- **Additions beyond the brief:** approved, as planned: the last-use time on each line, the note when a running workspace is chosen, typing a path at the list, and Mac checks S8 and S9.
