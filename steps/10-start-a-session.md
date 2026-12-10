# Step 10: Start a session (`tidepool start`)

Planned 2026-12-09 against `build` at `eee1e44` (branch `step-10-start-a-session`).

**Read this first: two existing tests have to be edited.** The brief does not name them, and
PLAN.md says no existing test is edited unless the brief names it. Both edits follow
directly from what the brief asks for, and the operator should approve them before
implementation:

1. `tests/test_iterm_refresh.py` `DaemonTest.test_registers_function` asserts that the
   script registers exactly one function: `world.calls == [("register",
   "tidepool_refresh", [], None)]`. The brief adds a second function, `tidepool_new()`, so
   the expected list gains `("register", "tidepool_new", [], None)` after it. Nothing else
   in that test changes, and the "ready" line it checks stays word for word.
2. `tests/test_docs.py` `MacChecksTest.test_every_check_is_complete` pins the number of
   Mac checks at `38`. The brief adds new checks (seven here, S1–S7), so the number becomes
   `45`. `REQUIRED` gains `["10.S%d" % i for i in range(1, 8)]` so the new checks' source
   tokens are known and required, the way steps 06–08's are.

No other existing test or golden file changes. `StaticTest.test_script_imports` stays as
it is: the script gets **no new imports** (section 5.8).

No rule of `CLAUDE.md` is relaxed. Section 2 of `docs/DESIGN.md` is not changed; D28 is
implemented as written. One reading of D28 is a choice the operator should know about
(section 8, item 1): a chosen group that cannot take the workspace is caught **before**
sandy runs, and the start is refused (or, at the prompt, the group is asked again).

**For the operator, outside this step** (nothing here does these):
- `docs/SANDY-CONTRACTS.md` §1 says to update the consumer registration (rappdw/sandy#662)
  "when tidepool starts reading anything new". After this step tidepool runs `sandy --start
  --workspace` and reads its exit codes `0 1 6 7 8 9`. That comment on sandy's issue is an
  outward action, so it is yours to make.
- `CLAUDE.md` ("The one rule") lists the published contracts tidepool may use without
  `--start`. A step may not edit `CLAUDE.md`; you may want to add §2a there.
- Aside, not needed by this step: the `iterm2` package on PyPI (2.33) has
  `Window.async_create_tab_group(..., parent=...)` for nested groups (API protocol 1.24).
  The published documentation (0.26) does not have it, and D25 says nesting is impossible.
  If your iTerm2 supports it, D25 could be revisited later.

## 1. Outcome

`tidepool start [--config PATH] [--group GROUP | --no-group] [--] [HOST [WORKSPACE]]` starts
a sandy session. It asks on the terminal for anything not given, in this order: the host
(a numbered list), the workspace (an absolute path; anything else is refused and asked
again) and the group (a numbered list: "by the match rules", the default, then "none",
then the configured groups). Without a terminal it asks nothing, and a missing host or
workspace is exit 2. It then runs `sandy --start --workspace WORKSPACE` over `ssh -t` for
a remote host, or sandy directly for the local host (D27). sandy's output and prompts reach
the terminal untouched. tidepool prints one line saying what happened and what to do, and
exits with sandy's status (ssh's 255 for a failed connection). After exit 0, a chosen group
gets the workspace's path as one added `match` line in `tidepool.conf`. The rest of the file
stays byte for byte as it was. The edit is checked with tidepool's own matcher and parser
before it is written, and it is written atomically.

`tidepool iterm` records the start command in the layout (`start_argv`, and
`parent_profile` when configured). The iTerm2 script registers a second function,
`tidepool_new()`, for the operator to bind to a key. It opens a tab in tidepool's window
that runs `tidepool start` and then writes the exit status to a file. The script waits for
that tab's session to end. On `0` it closes the tab and runs the refresh, so the new
session gets its own tab in its group. On anything else, or when no status was written,
the tab stays open with the output and the console says why.

The README gains a "Start a session" section. `docs/DESIGN.md` gains §3.8 and additions to
§3, §3.2 and §3.5. `docs/MAC-CHECKS.md` gains checks S1–S7.

## 2. Findings

### Read

- `CLAUDE.md`; `PLAN.md` (conventions, step 10 brief); `docs/DESIGN.md` (all, including D27
  and D28); `docs/SANDY-CONTRACTS.md` (all, §2a in particular); `steps/07-refresh-key.md` (its
  iTerm2 findings and approach); `steps/09-docs-mac-checks.md` (beginning);
  `docs/MAC-CHECKS.md` (format, results table); `decisions/2026-12-09-sandy-consumer.md`.
- Code at `eee1e44`: `tidepool/{cli,hosts,config,groups,attach,iterm,iterm_files,iterm_tabs}.py`;
  `tests/fakes/{__init__,fake_host,fake_iterm2,fake_tidepool}.py`;
  `tests/{test_docs,test_iterm_tabs,test_iterm_refresh,test_attach_cli,test_refresh_argv,test_iterm_cli,test_iterm}.py`
  (the parts this step touches); `README.md`. `make check`: **544 tests, OK** (Python 3.13
  here; CI runs 3.9).

### iTerm2: what the plan relies on, and where it was read (2026-12-09)

Fetched with `curl` from iterm2.com (Python API 0.26), from PyPI (`pip download iterm2`,
version 2.33, unpacked and read as text, not imported) and from `gnachman/iTerm2` `master`
on GitHub (raw files).

| Call or behaviour | Source | Finding |
|---|---|---|
| `Window.async_create_tab(profile=None, command=None, index=None, profile_customizations=None, select=True) -> Tab or None` | docs `window.html`; `iterm2/window.py` | `profile` is a profile **name** (`None` is the default profile). `command` and `profile_customizations` are mutually exclusive. `command=X` is shorthand for a `LocalWriteOnlyProfile` with `Custom Command = "Yes"` and `Command = X`. It returns `None` when the session closed at once and raises `CreateTabException` on failure. There is **no `profile_guid`** in 0.26 or 2.33, which is why the existing code falls back on `TypeError`. |
| `Window.async_create(connection, profile=None, command=None, profile_customizations=None) -> Window or None` | docs `window.html`; `window.py` | The same options for a new window. |
| `iterm2.LocalWriteOnlyProfile()` with `set_use_custom_command("Yes")`, `set_command(str)`, `set_close_sessions_on_end(bool)`, `set_use_custom_tab_title(bool)`, `set_custom_tab_title(str)` | `iterm2/profile.py`, exported in `__init__.py` | They write the keys `Custom Command`, `Command`, `Close Sessions On End`, `Use Custom Tab Title` and `Custom Tab Title` as JSON values. `Profile.USE_CUSTOM_COMMAND_ENABLED == "Yes"`. |
| `iterm2.SessionTerminationMonitor(connection)`: `async with ... as mon: sid = await mon.async_get()` | docs `lifecycle.html`; `iterm2/lifecycle.py` | "A session is said to terminate when its command (typically `login`) has exited." `async_get()` returns the `session_id` of a terminated session. The subscription starts in `__aenter__`. |
| Termination is posted when the **program exits**, whether or not the tab then closes | iTerm2 `sources/API/iTermAPIHelper.m` observes `PTYSessionTerminatedNotification` and sends `TerminateSessionNotification` with `session.guid`. `sources/PTYSession/PTYSession.m` posts it in `cleanUpAfterBrokenPipe`, which `brokenPipeWithError:` calls when the program's output ends, before it decides whether to close | So the monitor fires when `tidepool start` exits, and the tab can still be open. |
| Whether the tab closes when its program ends | `PTYSession.m` `brokenPipeWithError:` (`switch (self.endAction)`); `sources/Settings/Profiles/ITAddressBookMgr.h`: `KEY_SESSION_END_ACTION = @"Close Sessions On End"`, enum `Default = 0, Close = 1, Restart = 2`; `sources/Settings/iTermProfilePreferences.m` (default `Default`) | The tab closes only when the action is `Close`. The start tab sets `Close Sessions On End` to `false` (JSON), which is 0 (`Default`: stay open with the output). The operator's default profile may say Close, so the tab must set it explicitly. |
| How a custom `Command` is run | `PTYSession.m` `computeArgvForCommand:` | iTerm2 splits the command with `componentsInShellCommand` and executes the words **directly, with no shell**. So `...; echo $? > FILE` only works inside an explicit `/bin/sh -c '...'`. The single-quote word syntax `shlex.quote` produces is already proven by every step 06 profile `Command`. `Command` is an interpolated string, so `\` is written `\\` and `$$` must not appear (as in DESIGN §3.5). |
| `Session.session_id`, `Session.async_close(force=False)`, `Tab.sessions`, `Tab.async_close(force=False)` | docs `session.html`, `tab.html`; `session.py`, `tab.py` | `session_id` is "the globally unique identifier" (the same value the termination notification carries). `async_close` raises `RPCException` on failure. |
| RPC registration, 5-second wait, `run_forever` | step 07 findings (re-used, not re-read) | `tidepool_new()` must return at once and run its work as a background task, like `tidepool_refresh()`. |

### Python checked here (3.13)

- `configparser` reading (`ConfigParser(interpolation=None)`, as `config._parse_ini`):
  full-line comments (`#`, `;`, any indentation) **do not end** a multi-line value. Blank
  lines are kept in it (`empty_lines_in_values=True`). A line is a continuation when its
  indentation is greater than the key line's. Example: `match = x`, blank, `# c`,
  `        y` gives `'x\n\ny'`. The section-header and option regexes are the public class
  attributes `ConfigParser.SECTCRE` (`\[(?P<header>.+)\]`, matched against the stripped
  line) and `ConfigParser.OPTCRE`. Python 3.9's `_read` has the same rules; CI proves the
  editor on 3.9.
- `str.split()` (which `config._parse_group` uses on `match`) also splits on non-ASCII
  white space such as U+00A0. So every character with `str.isspace()` must become `?` in a
  pattern, not only the ASCII space.
- `load_config` opens the file in universal-newline mode, so `\r\n` and `\r` reach the
  parser as `\n`, while `io.StringIO(text)` alone splits lines only at `\n`. The editor
  works on the raw text and splits lines at `\r\n`, `\r` or `\n` itself (section 5.4).
- `shlex.quote` output, which the script must reproduce without importing `shlex`:
  `a'b c` -> `'a'"'"'b c'`; `''` -> `''`; `/x/y-z_1.@%+=:,` unchanged (safe set:
  ASCII letters, digits, `@%+=:,./-_`).

### Dead ends (do not do these)

- **`command=` with `; echo $?`** and no `/bin/sh -c`: iTerm2 has no shell there. The `;`
  becomes an argument to `tidepool`.
- **Reading the status from iTerm2 variables** (the brief forbids it). It is not needed
  either: the exit file is enough.
- **Relying on the profile's own "close on end" setting.** It is the operator's, and it
  usually says Close. Set it in the tab's customizations.
- **`input()` or `sys.stdin.readline()` for the prompts.** Python's text buffer may read
  past the line the operator typed, and those bytes would then be lost to sandy's approval
  prompt, which reads the same terminal. Read raw bytes from fd 0, one at a time, up to
  `\n` (as `attach.wait_for_enter` does).
- **A lock file next to `tidepool.conf`.** `CLAUDE.md` allows tidepool only that one path
  under `$SANDY_HOME` (the brief's temporary file for the atomic write is the one transient
  exception). Lock the config file itself (section 5.5).
- **`os.replace` onto a symbolic link.** It would turn a dotfiles symlink into a plain file.
  Write to the link's target.
- **Never run `tmux`, `docker`, `sandy`, `ssh` or iTerm2 here.** Everything is faked.

### Not checkable here

Whether sandy's approval prompts work over tidepool's `ssh -t`. Whether `--start` on a
real host gives the documented codes (1 for a missing folder, 6 for `$HOME`). Whether
iTerm2 keeps the start tab open with `Close Sessions On End` set to `false`. Whether the
termination notification arrives for it. Whether `Window.async_create_tab` accepts
`profile_customizations` with a named parent profile. That the refresh then opens the new
session's tab in its group. These are planned from the sources above and become Mac
checks S1–S7 (section 7.2).

## 3. Files

| File | Change |
|---|---|
| `tidepool/hosts.py` | Add `START_SSH_OPTIONS` and `start_args(workspace)`. |
| `tidepool/start.py` (new) | Workspace checks, the prompts, running the start, and the message and exit status for each outcome. Pure apart from `run_start` and `read_line`. |
| `tidepool/confedit.py` (new) | The group placement: the plan (pure), the text edit (pure), its verification (pure), and the locked atomic file update. |
| `tidepool/cli.py` | The `start` subcommand and `_start`. `_iterm` passes `start_argv` to `render_iterm`. |
| `tidepool/iterm.py` | `start_argv(...)`. `render_iterm` gains `start_argv=None` and writes the layout keys `parent_profile` and `start_argv`. |
| `tidepool/iterm_tabs.py` | Validate the new layout keys. Factor the tidepool-window search out of `apply_layout`. Add `sh_quote`, `start_tab_command`, `read_exit_file`, `start_outcome`, `new_session`, `start_new` and the `tidepool_new()` registration. Update the module docstring. |
| `tests/fakes/fake_host.py` | Log `stdin_tty`. Add the scenario keys `ask` and `write_file`. |
| `tests/fakes/fake_iterm2.py` | Add `LocalWriteOnlyProfile`, `SessionTerminationMonitor`, `Session.async_close`, `Tab.current_session`, the default profile (`profile=None`), named non-tidepool profiles, and optionally really running a tab's command. |
| `tests/fakes/pty_driver.py` (new) | Run a command on a pseudo-terminal and converse with it, with timeouts. |
| `tests/fixtures/start/tidepool.conf` (new) | A config with comments, blank lines, continuation lines, a group without `match`, CRLF-free. |
| `tests/fixtures/start/*.expected` (new) | Golden results of the edits in 6.2 (`T_CE1`, `T_CE2`). |
| `tests/test_start.py` (new) | Unit tests of `start.py` and `hosts.py` additions. |
| `tests/test_start_cli.py` (new) | `tidepool start` end to end with fake ssh and sandy, without a terminal. |
| `tests/test_start_pty.py` (new) | The prompts and pass-through on a pseudo-terminal. |
| `tests/test_confedit.py` (new) | The config edit. |
| `tests/test_iterm_new.py` (new) | The script's `tidepool_new()`, its pure parts and the layout keys. |
| `tests/test_start_argv.py` (new) | `start_argv`, and that `tidepool iterm` writes the new layout keys. |
| `tests/test_iterm_refresh.py` | **Edited** as described at the top (one expected list). |
| `tests/test_docs.py` | **Edited** as described at the top (`38` -> `45`, `REQUIRED`). |
| `README.md` | Add "Start a session". Update the iTerm2 setup (a second key; the console's second line) and "Not planned". |
| `docs/DESIGN.md` | §3 subcommand list and diagram note; §3.2 note on the added line; §3.5 layout keys and `tidepool_new()`; a new §3.8. Section 2 is untouched. |
| `docs/MAC-CHECKS.md` | Add the section "tidepool start" with S1–S7 before "Results", add their rows, and update the "Side effects" paragraph. |

## 4. Interfaces

### 4.1 `tidepool/hosts.py`

```python
START_SSH_OPTIONS = (
    "-t",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
    "-o", "ConnectTimeout=15",
)

def start_args(workspace: str) -> List[str]:
    return ["--start", "--workspace", workspace]
```

The argv is `sandy_argv(host, start_args(ws), ssh_options=START_SSH_OPTIONS, env=env)`.
Remote: `["ssh", "-t", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", "-o",
"ConnectTimeout=15", ALIAS, "~/.local/bin/sandy --start --workspace " + shlex.quote(WS)]`.
Local: `[SANDY_PATH, "--start", "--workspace", WS]`. The keepalives end ssh within about 45
seconds of a dead network without disturbing a long image build. ssh's own options are not
part of the sandy contract, and the brief's "remote command is exactly ..." refers to the
last argument.

### 4.2 `tidepool/start.py`

```python
RULES = "rules"      # GroupChoice.mode values
NONE = "none"
GROUP = "group"

@dataclass(frozen=True)
class GroupChoice:
    mode: str                          # RULES, NONE or GROUP
    path: Tuple[str, ...] = ()         # set for GROUP only

class Cancelled(Exception):
    """End of input at a prompt."""

def workspace_problem(text: str) -> Optional[str]
    # None if usable, else one of (exact strings):
    #   "a workspace is needed"                          (empty)
    #   "the path has a control character"               ([\x00-\x1f\x7f])
    #   "not an absolute path: it must start with /"
    #   "the path has a . or .. part; give it without them"
    # Checked in that order.

def read_line(fd: int = 0) -> Optional[str]
    # Reads bytes one at a time with os.read until b"\n" (excluded) or end of
    # input; None at end of input with nothing read; decodes UTF-8 with
    # errors="replace". Never reads past the newline.

def ask_host(hosts: Sequence[Host], readline: Callable[[], Optional[str]], out: TextIO) -> Host
def ask_workspace(host: Host, readline, out) -> str          # returns normalise_path(answer)
def ask_group(config: Config, workspace: str, readline, out) -> GroupChoice
    # All raise Cancelled when readline returns None.

def rules_line(config: Config, workspace: str, choice: GroupChoice) -> Optional[str]
    # The line printed after a successful start for RULES and NONE (5.3); None when
    # no group is configured at all, or for GROUP.

def outcome_message(host: Host, workspace: str, returncode: int) -> str
def exit_status(returncode: int) -> int     # negative -N -> 128 + N; else unchanged

def run_start(host: Host, workspace: str, *, env: Optional[Mapping[str, str]] = None,
              err: TextIO = sys.stderr) -> int
    # Resolves the executable (attach.resolve_executable), prints the "starting" line,
    # runs the argv with attach.run_attempt (terminal inherited, saved and restored;
    # Ctrl-C waits for the child), prints outcome_message, returns exit_status(rc).
    # A launch failure prints the resolve/launch message and returns 127.
```

**Prompt texts** (stdout, flushed; `N` is the count). Answers are stripped of surrounding
white space.

```
Hosts:
  1  host-a
  2  host-b
  3  mac (this machine)
Host [1-3]: 
```
An answer is a number in range, or exactly a configured alias. Anything else prints
`  type a number from 1 to N, or a host's name` and asks again.

```
Workspace on host-a (absolute path): 
```
A problem prints `  ` + `workspace_problem(...)` and asks again.

```
Groups:
  1  by the match rules (default): sandy
  2  none
  3  sandy/ui
  4  sandy
Group [1-4, Enter for 1]: 
```
Item 1 ends with the group the rules give for this workspace (`"/".join`), or `no group`.
Items 3 onward are `config.groups` in file order. An empty answer means 1. A number in
range, or exactly a listed group path, chooses it. Anything else prints `  type a number
from 1 to N` and asks again. A configured group whose placement (4.3) is `earlier` or
`glob` prints `  ` + that message and asks again. When `config.groups` is empty the group
question is skipped and the choice is `RULES`.

**Outcome lines** (stderr, one line each; `A = printable(host.alias)`,
`W = printable(workspace)`):

| `returncode` | Line |
|---|---|
| `0` | `tidepool: A: started W; the session is ready to attach` |
| `1` | `tidepool: A: sandy could not start W (exit 1); see its message above: check that the folder exists on A and that Docker is running there` |
| `6` | `tidepool: A: sandy refused to start W (exit 6) and left nothing running; its message above names the cause, such as an approval not given, a refused workspace (a home folder) or an agent login (run sandy --login AGENT on A)` |
| `7` | `tidepool: A: the session for W is crash-looping (exit 7); see sandy's message above` |
| `8` | `tidepool: A: sandy timed out starting W (exit 8); the session may still be running: check with tidepool list before starting it again` |
| `9` | `tidepool: A: the named Claude session for W did not come up (exit 9); its container is left running: attach to it to see why` |
| `255`, remote host | `tidepool: A: ssh could not connect or authenticate (exit 255); check that ssh A works in a terminal` |
| `127`, remote host | `tidepool: A: ssh exited with status 127: is sandy at SANDY on A? (set sandy = PATH in [host A])`, where SANDY is `host.sandy` |
| negative `-N` | `tidepool: A: TOOL was killed by signal N; anything already started on A keeps running, and starting again is safe` (TOOL `ssh` remote, `sandy` local) |
| any other | `tidepool: A: the start exited with status RC; see the message above` |

For the local host, 255 and 127 are sandy's own and take the "any other" line. Before the
child runs, stderr gets `tidepool: A: starting W; sandy's output follows`.

### 4.3 `tidepool/confedit.py`

```python
ADD = "add"; ALREADY = "already"; EARLIER = "earlier"; GLOB = "glob"

@dataclass(frozen=True)
class Placement:
    kind: str                                   # ADD, ALREADY, EARLIER, GLOB
    group: Tuple[str, ...]
    pattern: Optional[str] = None               # ADD only
    claimer: Optional[Tuple[str, ...]] = None   # EARLIER only

class EditError(Exception): ...

def workspace_pattern(workspace: str) -> Optional[str]
    # normalise_path(workspace) with every character c where c.isspace() replaced by "?";
    # None if the normalised path contains "*", "?" or "[" (before replacement).

def plan_placement(rules: Sequence[GroupRule], group: Tuple[str, ...],
                   workspace: str) -> Placement
    # group must be the path of one of rules (caller checks). With W = normalise_path:
    #   j = index of the first rule with a pattern matching W (groups.match_group's rule),
    #   i = index of group.
    #   j < i -> EARLIER(claimer=rules[j].path); j == i -> ALREADY;
    #   else pattern = workspace_pattern(W); None -> GLOB; else ADD(pattern).
    # EARLIER and ALREADY are decided before GLOB.

def placement_message(p: Placement, workspace: str, config_path: str) -> str
    # The lines in 5.3 for ADD (after writing), ALREADY, EARLIER and GLOB.

def add_match_line(text: str, group: Tuple[str, ...], pattern: str) -> str
    # Pure. text is the file's raw text (no newline translation). Returns the text with
    # exactly one line inserted (5.4). Raises EditError if the section is not found.

def edit_problem(old_text: str, new_text: str, group: Tuple[str, ...], pattern: str,
                 workspace: str, path: str) -> Optional[str]
    # Pure. Parses both (newlines translated as universal newlines) with
    # config.parse_config. Returns None only if: both parse; every field of the two
    # Configs is equal except the target group's patterns; the new patterns are the old
    # ones plus pattern at the end; and match_group(new.groups, workspace) == group.
    # Otherwise a short reason.

def place_in_group(config_path: str, group: Tuple[str, ...],
                   workspace: str) -> Tuple[bool, str]
    # (written, message). Locked, re-read, re-planned, verified, atomically replaced (5.5).

def replace_file(path: str, data: bytes, mode: int) -> None
    # Temporary file in path's folder (".NAME.XXXX.tmp" via tempfile.mkstemp), write,
    # flush, fsync, chmod(mode), os.replace; the temporary file is removed on any failure.
```

### 4.4 `tidepool/cli.py`

```
tidepool start [--config PATH] [--group GROUP | --no-group] [--] [HOST [WORKSPACE]]
```

```python
s = sub.add_parser("start", help="start a sandy session on a host")
add_config_option(s)
g = s.add_mutually_exclusive_group()
g.add_argument("--group", metavar="GROUP",
               help="add the workspace to this configured group (default: ask on a "
                    "terminal, else leave it to the match rules)")
g.add_argument("--no-group", action="store_true",
               help="add the workspace to no group")
s.add_argument("host", nargs="?", metavar="HOST", help="host alias from the config file")
s.add_argument("workspace", nargs="?", metavar="WORKSPACE", help="absolute workspace path")
```

`main` dispatches `"start"` to `_start(args)`. Its `KeyboardInterrupt` handler (exit 130,
`tidepool: interrupted`) also covers Ctrl-C at a prompt.

**Exit status of `start`:** sandy's status (or ssh's 255) once a start has run, and
`128 + N` if the child died on signal N. `2` for a usage or configuration error, an unknown
host or group, an unusable workspace, a missing host or workspace without a terminal, or a
`--group` that cannot take the workspace. Nothing is started in any of these cases. `127`
when ssh (remote) or sandy (local) cannot be started. `130` when cancelled at a prompt
(end of input or Ctrl-C), with nothing started.

### 4.5 `tidepool/iterm.py`

```python
def start_argv(tidepool_command: Sequence[str], config_path: Optional[str] = None) -> List[str]:
    # list(tidepool_command) + ["start"] + (["--config=" + config_path] if config_path else [])

def render_iterm(document, *, tidepool_command, config_path=None, refresh_argv=None,
                 path_env=None, parent_profile=None, start_argv=None) -> Rendered
```

Layout key order is unchanged up to `path`. Then `parent_profile` (only when
`parent_profile` is set), then `start_argv` (only when given), then `refresh_argv` (only
when given, **still last**). Without the new arguments the layout is byte-identical to
today's, so the goldens stay. `_iterm` passes `start_argv=start_argv(command, cmd_config)`
(`cmd_config` is the same value the profiles' `--config` uses).

### 4.6 The layout (DESIGN §3.5), additive, `layout_version` stays 1

- `start_argv`: a non-empty list of non-empty strings, `TIDEPOOL [--config=PATH] start`.
  It is absent from layouts written before this step, and `tidepool_new()` then fails with
  "run `tidepool iterm` once in a terminal first".
- `parent_profile`: a non-empty string, the `[iterm]` `parent_profile`. The start tab is
  built on it.

`load_layout` rejects a present `start_argv` that is not such a list
(`"%s: start_argv is not a list of strings"`) and a present `parent_profile` that is not a
non-empty string (`"%s: parent_profile is not a non-empty string"`).

### 4.7 `tidepool/iterm_tabs.py`

```python
START_ALERT_TITLE = "tidepool new session failed"
START_TAB_TITLE = "tidepool: new session"
EXIT_PREFIX = "start-"; EXIT_SUFFIX = ".exit"
_starts = set()            # running new-session tasks (keeps references)

def sh_quote(s):           # identical output to shlex.quote, without importing shlex/re
def start_tab_command(start_argv, exit_path, path=None):
    # inner = " ".join(sh_quote(a) for a in start_argv) + "; echo $? > " + sh_quote(exit_path)
    # words = (["/usr/bin/env", "PATH=" + path] if path else []) + ["/bin/sh", "-c", inner]
    # None if any word has a control character ([\x00-\x1f\x7f]) or "$$";
    # else " ".join(sh_quote(w) for w in words).replace("\\", "\\\\")
def read_exit_file(path):  # -> (status or None, problem or None); removes the file after reading
def start_outcome(status, problem):  # -> (close: bool, message: str); pure
async def find_tidepool_window(app, prefix):  # -> (by_guid, window); factored from apply_layout
async def new_session(connection, home=None):
    # -> {"exit": int or None, "closed": bool, "refreshed": bool, "error": str or None}
def start_new(connection, home=None):  # schedules new_session; returns "started"
```

`read_exit_file` and `start_outcome`, exactly:

| File | `read_exit_file` | `start_outcome` |
|---|---|---|
| holds `0` (surrounding white space ignored) | `(0, None)` | `(True, "tidepool: new session: started; closing its tab and refreshing")` |
| holds an integer 1–255 | `(N, None)` | `(False, "tidepool: new session: tidepool start exited with status N; its tab is left open")` |
| missing | `(None, "no exit status was written (PATH not found)")` | `(False, "tidepool: new session: " + problem + "; its tab is left open")` |
| unreadable (`OSError`) | `(None, "cannot read PATH: STRERROR")` | as above |
| anything else (not UTF-8, not an integer, outside 0–255) | `(None, "PATH does not hold an exit status")` | as above |

`daemon` registers `tidepool_refresh()` first, exactly as today (its failure message and
early return are unchanged), then `tidepool_new()` (`@iterm2.RPC async def tidepool_new():
return start_new(connection)`). If the second registration fails it prints `tidepool: could
not register tidepool_new(): E` and goes on. After the ready line it prints `tidepool: bind
a key to the script function tidepool_new() to start a session`.

### 4.8 Fakes

`tests/fakes/fake_host.py`:
- Every `ssh` and `sandy` record gains `"stdin_tty": os.isatty(0)`. This is additive, and no
  existing test compares whole records.
- Scenario key `"ask": PROMPT`: write `PROMPT` to stdout (flushed), read one line from
  stdin, and log `{"role": ROLE, "answer": LINE_WITHOUT_NEWLINE}`. This runs before
  `scripted`'s output.
- Scenario key `"write_file": {"path": P, "text": T}`: overwrite `P` with `T` before
  exiting. It simulates the config changing during a start.

`tests/fakes/fake_iterm2.py` (behaviour only as documented in 2):
- `LocalWriteOnlyProfile` with the five setters in 2, storing `values` as
  `{iTerm2 key: python value}`.
- `World.monitors` (a list of `asyncio.Queue`), `World.run_commands = False`,
  `World.other_profiles = set()` (names of non-tidepool profiles that exist), and
  `World.terminate(session_id)`, which puts the id on every queue.
- `iterm2.SessionTerminationMonitor(connection)`: `__aenter__` records `("monitor_enter",)`,
  adds a queue and returns self. `async_get()` returns the next id. `__aexit__` records
  `("monitor_exit",)` and removes the queue.
- In `FakeWindow._resolve`, both `profile` and `profile_guid` absent or `None` means the
  default profile (allowed). A `profile` name in `world.other_profiles` is allowed. Any other
  unknown name raises `CreateTabException("INVALID_PROFILE_NAME")`. Calls with
  `profile_customizations` are recorded as `("create_tab", window_id, {"profile": NAME,
  "customizations": dict(values)})`, and `Window.async_create` likewise as
  `("Window.async_create", {...})`. With `world.run_commands` true and a `Command` in the
  customizations, the fake evaluates it (`\\` -> `\`), splits it with `shlex.split`, starts
  it with `subprocess.Popen` (stdin `DEVNULL`, output to `world.command_output` or
  `DEVNULL`), and starts an asyncio task that polls `poll()` every 0.01 s and then calls
  `world.terminate(session_id)`.
- `FakeSession.async_close(force=False)` records `("close_session", session_id, force)` and
  removes its tab from its window. `FakeTab.current_session` returns `sessions[0]`.

`tests/fakes/pty_driver.py`:

```python
class PtyRun:
    def __init__(self, argv, env, cwd): ...   # pty.openpty(); Popen(stdin=stdout=stderr=slave)
    def expect(self, text, timeout=15) -> str: ... # read master (select) until text appears; AssertionError with all output on timeout
    def send(self, data: bytes) -> None: ...
    def wait(self, timeout=30) -> int: ...      # child's status; drains output; EIO at EOF is end
    def output(self) -> str: ...                # everything read, decoded, "\r\n" -> "\n"
```

### 4.9 Documentation content

- **README, new section "Start a session"** (after "Attach from a terminal"). Cover the
  usage line. Show examples in `sh` blocks, not `console` blocks, because the README
  example test would run a `console` block and change its config: `tidepool start`,
  `tidepool start --group sandy -- host-a /home/user/dev/tidepool` and `tidepool start
  --no-group -- mac /Users/user/dev/scratch`. Then cover:
  - the prompts and their order;
  - the "no terminal" rule;
  - that sandy's prompts and build output appear as they are;
  - a table of exit statuses with what each means and what to do (the 4.2 lines in plain
    words, plus 2, 127 and 130);
  - group placement: one added line, rules and none, the earlier-group refusal, the
    wildcard refusal, the config re-read after the start, the edit done in place
    atomically, and a symbolic link followed;
  - that a folder that does not exist is refused by sandy, not created;
  - that interrupting leaves whatever started running, and running it again is safe;
  - the iTerm2 key `tidepool_new()`: bind it like the refresh key, run `tidepool iterm` once
    after updating, the tab closes on success and the refresh opens the session's tab, and
    a failure leaves the tab open.
- **README elsewhere.** Step 3 of the iTerm2 setup: the console also prints the
  `tidepool_new()` line. Step 4: an optional second key. "Not planned": "Stopping sessions.
  Use `sandy --stop` on the host." and the line about moving sessions.
- **`docs/DESIGN.md`.** §3: subcommands `list`, `iterm`, `attach`, `open`, `start`. §3.2: one
  sentence saying `tidepool start` may add one `match` line (§3.8), the only time tidepool
  writes the file. §3.5: the two layout keys (4.6) and *New session* (5.6, in the style of
  *Refresh*). §3.8 `tidepool start`: usage, prompts, running, the outcome table, exit
  status, the placement and the edit rule (5.1–5.5), written 2026-12-09 with step 10,
  citing D27, D28 and SANDY-CONTRACTS §2a.
- **`docs/MAC-CHECKS.md`.** Add a section `## tidepool start` before `## Results` with S1–S7
  (7.2), each with `**Source:**`, `**Run:**` (a fenced block or numbered clicks) and
  `**Expect:**`. Add their rows to the results table in order. In "Side effects", add that
  S1–S7 start scratch sessions and that S6 edits only `/tmp/tp.conf`.

## 5. Behaviour and edge cases

### 5.1 Argument handling, in order (before anything runs)

1. Load the config (`config_path(args.config, os.environ)`). A `ConfigError` gives exit 2.
2. `--group G`: `parse_group_path(G)` must succeed and match a configured `GroupRule.path`.
   Otherwise `tidepool: PATH: no group G; configured groups: a, b/c` (or `none`), exit 2.
3. A HOST argument must be a configured alias. Otherwise the same message as `attach`
   (`tidepool: PATH: no host X; configured hosts: ...`), exit 2.
4. A WORKSPACE argument must pass `workspace_problem`. Otherwise
   `tidepool: start: WORKSPACE 'TEXT': PROBLEM` (the text through `printable(repr(...))`),
   exit 2. It is then normalised (`groups.normalise_path`, which drops a trailing `/` and
   repeated `/`). The normalised path is what sandy receives and what the config gets.
5. "A terminal" means `os.isatty(0)`. Without one, a missing HOST or WORKSPACE gives
   `tidepool: start: HOST and WORKSPACE are needed when there is no terminal to ask on`,
   exit 2, with **nothing written to stdout** and nothing run. A missing group choice
   without a terminal means `RULES` (it has a default, so it is not "missing").
6. With a terminal, ask in order for whatever is missing: host, then workspace, then group
   (the group question comes last because its first item shows the rules' result for that
   workspace). The group is asked whenever neither `--group` nor `--no-group` was given and
   at least one group is configured.
7. `--group` given (or chosen at the prompt): run `plan_placement`. `EARLIER` or `GLOB` with
   `--group` prints `placement_message(...)`, then `tidepool: start: nothing was started`,
   and exits 2 without running anything. At the prompt, the message is shown and the
   group asked again (6). `ALREADY` and `ADD` go on.

Answers that end input (`Cancelled`) print `tidepool: start: cancelled; nothing was
started`, exit 130.

### 5.2 Running the start

- Messages are on stderr, prompts on stdout. sandy's stdin, stdout and stderr are
  tidepool's own (no pipes). tidepool reads none of sandy's output and writes nothing while
  it runs.
- The terminal is saved before and restored after (`attach.run_attempt` does both). Ctrl-C
  while sandy runs reaches the child in the same foreground group, and tidepool keeps waiting
  for the child's real status.
- `resolve_executable` (from `attach`): ssh not on `PATH`, or a local sandy missing or not
  executable, prints its existing message and gives exit 127 with nothing run.
- After a non-zero status the config is not touched, and nothing about groups is printed.

### 5.3 After exit 0

1. `outcome_message` (the "started" line).
2. `GROUP`: `place_in_group(config_path, group, workspace)`, then print its message.
   `RULES` or `NONE`: print `rules_line`, which is one of:
   - `tidepool: the match rules put W in group G`
   - `tidepool: W matches no group's rules, so it is ungrouped`
   - for `NONE`, the same with `no group chosen; ` after `tidepool: `
   - nothing at all when no group is configured.
3. Exit 0 whatever the placement's result (the brief: exit with sandy's code).

`placement_message` lines (`G` and `E` are `/`-joined group paths, `C` is `printable(config
path)`):

| Kind | Line |
|---|---|
| ADD (written) | `tidepool: added PATTERN to the match of [group G] in C` |
| ALREADY | `tidepool: W is already in group G; C not changed` |
| EARLIER | `tidepool: group E comes before group G in C and matches W, so the session would stay in E; C not changed (move [group G] above [group E], or choose E)` |
| GLOB | `tidepool: W contains * ? or [, which a match pattern would read as wildcards; C not changed (add a pattern for it to [group G] by hand)` |

These lines can only come from `place_in_group` (each means `C not changed`):
- `tidepool: C has no group G now; not changed`
- `tidepool: ` + str(ConfigError) + `; not changed` (the config no longer loads)
- `tidepool: could not add PATTERN to [group G] safely; C not changed (add it to the match by hand)` (`EditError` or `edit_problem`)
- `tidepool: cannot write C: STRERROR; not changed`

Before the start, the `EARLIER` and `GLOB` lines read the same (`C not changed` is still
true).

### 5.4 The text edit (`add_match_line`)

- **Lines.** Split the raw text into lines, each with its own terminator (`\r\n`, `\r` or
  `\n`; the last line may have none), so that joining them gives the input back exactly.
  For each line, take `stripped = line content.strip()`.
- **Walk the lines as configparser does** (comment prefixes `#` and `;` on the stripped
  line; `ConfigParser.SECTCRE` and `OPTCRE` from an instance; key names through
  `optionxform`):
  - an empty stripped line, or a comment line: no change of state;
  - a line indented more than the current option's key line, while inside an option: a
    continuation line;
  - otherwise a section header (`SECTCRE.match(stripped)`) or an option line.
- **The target section** is the header whose name matches `config._GROUP_SECTION` and whose
  path (`parse_group_path`) equals `group`. If none is found, raise `EditError`.
- **Section with `match`.** Let `last` be the last line that belongs to the `match` value:
  the key line, or its last continuation line. Blank lines and comments after it are not
  part of it. Insert one new line directly after `last`.
  - Indentation: the leading white space of `last` if `last` is a continuation line;
    otherwise the key line's leading white space plus eight spaces.
  - Content: indentation + pattern.
  - Terminator: `last`'s own terminator; if `last` has none (end of file), add `\n` to it
    first and end the new line with `\n`.
- **Section without `match`** (only blank lines and comments, since a group section allows
  no other key): insert `match = PATTERN` directly after the header line, with no
  indentation and the header's terminator (or `\n` added as above).
- **Nothing else changes.** Every other byte is the same, so the output is the input with
  one line added (plus at most one added terminator when the file did not end with one).
- **Verification before writing** (`edit_problem`): re-parse old and new with
  `parse_config`. The edit is refused unless the only difference is `pattern` appended to
  the target group's patterns and the matcher then puts the workspace in that group. This
  catches any case the walk gets wrong (an odd indentation, a pattern that would split, a
  different Python's parser).
- **Pattern.** `workspace_pattern`: the normalised path. A path containing `*`, `?` or `[`
  is refused (`GLOB`). Every `isspace()` character becomes `?`. Control characters cannot
  occur (the workspace was refused). `]`, `\`, `#`, `;`, `=`, `:` and `%` are literal for
  both `fnmatchcase` and `configparser` (no interpolation, no inline comments, and the line
  starts with `/`), so they are kept.

### 5.5 Writing the file (`place_in_group`)

1. `real = os.path.realpath(config_path)`. A symlinked config is edited at its target, and
   the link stays a link.
2. Lock: loop { `fd = os.open(real, O_RDONLY)`; `fcntl.flock(fd, LOCK_EX)`; if
   `os.fstat(fd)` and `os.stat(real)` agree on `(st_dev, st_ino)`, stop; else close and try
   again }. The lock is held until after the rename, then closed. Another `tidepool start`
   placing a workspace at the same moment waits. No lock file is created.
3. Read all bytes from `fd`. They must decode as UTF-8, else return the ConfigError-style
   line. Parse (universal newlines) with `parse_config(text, config_path)`.
4. If the group is gone, report it. Otherwise `plan_placement` on the **fresh** rules; only
   `ADD` writes. `add_match_line`, then `edit_problem`; refuse on any problem.
5. `replace_file(real, new_text.encode("utf-8"), stat.S_IMODE(os.stat(real).st_mode))`. An
   `OSError` reports `cannot write` and leaves the original untouched (the temporary file
   is removed).

The brief's temporary file in the config's folder is the only other path tidepool creates
under `$SANDY_HOME`, and it lasts only until the rename.

### 5.6 `tidepool_new()` in the iTerm2 script

`start_new` schedules `new_session` with `asyncio.ensure_future`, adds the task to
`_starts` (removed by a done callback), and returns `"started"` at once. Several may run
together: each press opens its own start tab. `new_session(connection, home)`:

1. `path = default_layout_path(home or ~)`; `load_layout`. A missing `start_argv` fails:
   `"%s: has no start command; run `tidepool iterm` once in a terminal first" % path`.
2. `exit_path = os.path.join(os.path.dirname(path), EXIT_PREFIX + os.urandom(8).hex() +
   EXIT_SUFFIX)`. `command = start_tab_command(layout["start_argv"], exit_path,
   layout.get("path"))`. `None` fails with `"the start command cannot be put in an iTerm2
   command"`.
3. Customizations (`iterm2.LocalWriteOnlyProfile()`): `set_use_custom_command("Yes")`,
   `set_command(command)`, `set_close_sessions_on_end(False)`,
   `set_use_custom_tab_title(True)`, `set_custom_tab_title(START_TAB_TITLE)`.
4. `app = await iterm2.async_get_app(connection)` (first, as always), then
   `find_tidepool_window(app, layout["guid_prefix"])`.
5. `async with iterm2.SessionTerminationMonitor(connection) as mon:` **subscribe before
   creating the tab**, so a start that ends at once is not missed. Then create the tab:
   `window.async_create_tab(profile=parent, profile_customizations=lwp)`, or with no
   tidepool window, `iterm2.Window.async_create(connection, profile=parent,
   profile_customizations=lwp)` and its `current_tab`. `parent =
   layout.get("parent_profile")`. If creating with a named parent raises, try once more with
   `profile=None` and say `tidepool: new session: profile NAME could not be used (E); using
   the default profile`. If that fails too, it fails (`"could not open a tab: E"`).
6. `sid = tab.sessions[0].session_id`, then loop `await mon.async_get()` until it returns
   `sid`. There is no time limit: a first start may build images for many minutes. If
   creation returned `None` (the session ended at once), skip the wait.
7. `status, problem = read_exit_file(exit_path)`, then `close, message =
   start_outcome(...)`, and `say(message)`.
8. When `close` is true: `await session.async_close(force=True)`. A failure is reported
   (`tidepool: new session: could not close its tab: E`) and the refresh still runs. Then
   wait for any refresh task still running (await it; it handles its own errors). Then
   `start_refresh(connection, home)` and await the new task. The result's `refreshed` is
   true.
9. When `close` is false, the tab stays open and nothing else happens. There is no alert:
   the tab itself shows what went wrong.

A failure in steps 1–5 (before a tab exists) uses `_fail`-style reporting with
`START_ALERT_TITLE`: a console line `tidepool: new session failed: MESSAGE` and an iTerm2
alert. Any unexpected exception in `new_session` is reported the same way, so the
background task never dies silently. The exit file is removed by `read_exit_file`, and a
leftover from a crash is harmless.

### 5.7 Prompts and the terminal

- Prompts are read with `read_line(0)`. Because it reads byte by byte and never past `\n`,
  everything the operator types after their answer stays in the terminal for sandy.
- The workspace is not checked on the host before starting. A folder that does not exist is
  refused by sandy (`--start` exit 1, contract §2a), which is how D28's "refused, not
  created" is met. tidepool never creates it.
- `--` lets a host alias or workspace that starts with `-` through. The README shows
  `tidepool start -- HOST WORKSPACE`.

### 5.8 The script stays import-clean

`iterm_tabs.py` keeps exactly the imports `asyncio, json, os, sys, iterm2`. `sh_quote`
reproduces `shlex.quote` with a literal safe-character set. Random names use
`os.urandom(...).hex()`. Control characters are checked with `any(ord(c) < 32 or ord(c) ==
127 for c in w)`. No `re`, `shlex`, `uuid`, `tempfile` or `subprocess`.

### 5.9 Things that are easy to get wrong

- `refresh_argv` must stay the **last** layout key (`test_refresh_argv` asserts it).
- `tidepool start` with `--group` must not run sandy when the placement is `EARLIER` or
  `GLOB`, and the fake log must show it.
- The config file is re-read after the start. Never write text computed before the start,
  because the operator may have edited the file during a long image build.
- A path with a trailing `/` is normalised **before** it is passed to sandy, so the pattern
  matches what was started.
- The start tab is the only place the script sets `Close Sessions On End`. Profiles written
  by `tidepool iterm` are unchanged.

## 6. Tests

All tests run here against fakes. Nothing touches a real host, ssh, sandy, iTerm2 or a real
config. Each criterion's proof is **against fakes** (fake `ssh` and `sandy` executables from
`tests/fakes`, the fake `iterm2` module, a real pseudo-terminal) with the **real** tidepool
code, parser, config loader and matcher. What only a real host or iTerm2 can show is in
7.2.

### 6.1 Acceptance criteria -> tests

| # | Criterion (brief, then added) | Tests | Proof |
|---|---|---|---|
| A1 | Each exit code `0 1 6 7 8 9 255` gives its documented message and exit status | `test_start_cli.ExitCodeTest.test_each_code_remote` (subTests 0,1,6,7,8,9,255: exact stderr line, returncode), `test_start.OutcomeTest.test_table` (every row of 4.2, remote and local), `test_start_cli.ExitCodeTest.test_signal_is_128_plus_n`, `test_start_cli.ExitCodeTest.test_remote_127_names_sandy_path` | fake ssh scripted exit codes; real CLI |
| A2 | Remote command is exactly `sandy --start --workspace WS` with `ssh -t`, WS quoted for the remote shell | `test_start_cli.CommandTest.test_remote_argv_exact` (whole ssh argv), `test_start_cli.CommandTest.test_workspace_with_spaces_and_quotes_reaches_sandy_intact` (exec-mode fake host runs `/bin/sh -c`; fake sandy logs `["--start","--workspace", WS]` for `/home/user/dev/it's a "test"`) | fake ssh (exec mode) and fake remote sandy |
| A3 | Local host runs sandy directly, inheriting the terminal | `test_start_pty.LocalTest.test_local_sandy_direct_with_tty` (no ssh record; sandy argv; `stdin_tty` true), `test_start_cli.CommandTest.test_local_argv` | fake local sandy, real pty |
| A4 | sandy's output and prompts pass through unchanged | `test_start_pty.PassThroughTest.test_approval_prompt_answered` (fake sandy `ask`; prompt seen on the pty; answer `y` logged by sandy; exit 0), `test_start_cli.CommandTest.test_output_not_captured` (sandy's stdout/stderr bytes appear verbatim in tidepool's) | fake sandy, real pty |
| A5 | Prompts choose host, workspace and group by number | `test_start_pty.PromptTest.test_choose_all_by_number` (3 hosts, picks 2; workspace; group 3; asserts ssh alias, sandy argv and the config line added) | real pty, fake ssh |
| A6 | Relative workspace refused and asked again | `test_start_pty.PromptTest.test_relative_workspace_asked_again`; `test_start.PromptUnitTest.test_workspace_problems` (each problem string) | real pty; StringIO |
| A7 | Without a terminal, missing values give exit 2 and no prompt | `test_start_cli.NoTerminalTest.test_missing_host`, `test_missing_workspace` (exit 2, stdout `""`, exact stderr line, fake log empty), `test_group_defaults_to_rules` (HOST and WS given: runs, no prompt) | real CLI, stdin `/dev/null` |
| A8 | Config edit: output differs from input by exactly the added line | `test_confedit.EditTest.test_continuation_line_added` (golden `sandy.expected`; also asserts `out.splitlines(True)` equals input lines with one inserted at the right index), `test_confedit.EditTest.test_key_line_only_indent_8`, `test_confedit.EditTest.test_comments_and_blank_after_value_stay_after` | pure, real fixture |
| A9 | A group whose section has no `match` gets one | `test_confedit.EditTest.test_section_without_match` (golden `research.expected`) | pure |
| A10 | Nothing is written when the start fails, when an earlier group claims the path, or when the group already matches | `test_start_cli.GroupTest.test_failed_start_writes_nothing` (exit 6; bytes, inode and mtime unchanged), `test_start_cli.GroupTest.test_earlier_group_refused_before_start` (exit 2, no ssh record, file unchanged), `test_start_cli.GroupTest.test_already_matches_writes_nothing` (exit 0, message, file unchanged), `test_start_cli.GroupTest.test_config_changed_during_start` (fake sandy `write_file` adds an earlier claiming group; exit 0; file equals what sandy wrote; EARLIER message), `test_confedit.PlanTest` (each kind) | fake ssh; real files in a temp dir |
| A11 | The file is replaced atomically | `test_confedit.WriteTest.test_replaced_by_rename` (new inode, mode 0600 kept, no `.tmp` left in the folder), `test_confedit.WriteTest.test_failed_replace_leaves_original` (`os.replace` patched to raise: original bytes kept, temporary file removed, `cannot write` message), `test_confedit.WriteTest.test_symlink_target_edited` | real files |
| A12 | Afterwards `tidepool list` puts the session in the chosen group | `test_start_cli.GroupTest.test_list_after_start_shows_group` (config `[group first] match = beta` / `[group chosen]`; `start --group chosen -- host-a /home/user/dev/alpha/`; then `list --json` with `light-two-sessions.json`: alpha's `group == ["chosen"]`, beta's `["first"]`) | fake ssh, real list |
| A13 | Script decision: exit `0` closes and refreshes; non-zero leaves open; missing or unreadable file leaves open and says so | `test_iterm_new.DecisionTest.test_table` (each row of 4.7, pure, no iTerm2 object), `test_iterm_new.ExitFileTest` (real files: 0, 6, missing, directory in place of file, `abc`, `300`; file removed after), `test_iterm_new.FlowTest.test_zero_closes_and_refreshes`, `test_nonzero_left_open`, `test_no_exit_file_left_open` | fake iterm2, really running the tab's command (`world.run_commands`) with `fake_tidepool.py` |
| A14 | The tab runs `tidepool start` with the recorded `PATH` and the refresh's `--config` | `test_start_argv.RenderTest` (`start_argv` value and key order; goldens unchanged without it), `test_start_argv.CliTest.test_iterm_writes_start_argv_and_parent` (real `tidepool iterm --config`: `start_argv == [cmd..., "start", "--config=ABS"]`, `parent_profile` present), `test_iterm_new.CommandTest.test_start_tab_command` (exact string; `PATH=` word from layout `path`; `\` doubled; `$$` or control character -> `None`), `test_iterm_new.FlowTest.test_customizations` (the five keys) | pure; real CLI; fake iterm2 |
| A15 | Mac checks listed | `test_docs.MacChecksTest` (edited count 45; `10.S1`–`10.S7` required) | docs |
| B1 | (added) The start tab is subscribed before it is created, matched by session id, and another session's termination is ignored | `test_iterm_new.FlowTest.test_monitor_before_create_and_matches_id` (calls order `monitor_enter` before `create_tab`; a `world.terminate("other")` first does not end the wait) | fake iterm2 |
| B2 | (added) No tidepool window: a new window; named parent profile unknown: retried with the default | `test_iterm_new.FlowTest.test_new_window_when_none`, `test_unknown_parent_falls_back` | fake iterm2 |
| B3 | (added) A refresh already running is waited for, then a fresh refresh runs | `test_iterm_new.FlowTest.test_waits_for_running_refresh` (`FAKE_TIDEPOOL_WAIT_FOR` holds the first refresh; two refresh child runs, the second started after the start tab closed) | fake iterm2, `fake_tidepool.py` |
| B4 | (added) No `start_argv` in the layout: alert, nothing opened | `test_iterm_new.FlowTest.test_layout_without_start_argv` | fake iterm2 |
| B5 | (added) `tidepool_new()` registered and returns at once; registration failure reported | `test_iterm_new.DaemonTest.test_new_registered_and_started`, `test_new_register_failure`; the edited `test_iterm_refresh.DaemonTest.test_registers_function` | fake iterm2 |
| B6 | (added) A real `tidepool start` in the tab, end to end | `test_iterm_new.FlowTest.test_real_tidepool_start_in_tab` (layout `start_argv` = real CLI with `--config`, `--no-group`, `--`, `host-a`, `/w`; fake ssh exit 0; exit file `0`; tab closed; refresh child run) | fake iterm2, fake ssh, real CLI |
| B7 | (added) `sh_quote` equals `shlex.quote` | `test_iterm_new.CommandTest.test_sh_quote_matches_shlex` (about 15 strings: empty, safe, space, `'`, `"`, `$`, `\`, non-ASCII) | pure |
| B8 | (added) Prompt input is read without buffering past the line | `test_start.ReadLineTest.test_stops_at_newline` (a pipe holding `2\nrest`: `read_line` returns `"2"`, then `os.read` gets `b"rest"`); `test_start.ReadLineTest.test_eof_none` | real pipe |
| B9 | (added) Cancel at a prompt | `test_start_pty.PromptTest.test_ctrl_d_cancels` (exit 130, message, no ssh record) | real pty |
| B10 | (added) Group choice at the prompt that cannot take the workspace is explained and asked again | `test_start_pty.PromptTest.test_earlier_group_asked_again`; `test_start.PromptUnitTest.test_group_menu_text` (exact menu with the rules item) | real pty; StringIO |
| B11 | (added) Unknown `--group`, unknown HOST, bad WORKSPACE argument: exit 2, nothing run | `test_start_cli.UsageTest` (each, exact message, empty log); `--group` with `--no-group` is an argparse error (exit 2) | real CLI |
| B12 | (added) Lock: a second editor waits | `test_confedit.WriteTest.test_waits_for_lock` (test holds `flock` on the config; `place_in_group` in a thread has not written after 0.3 s; after release it writes) | real files |
| B13 | (added) Edits on awkward files | `test_confedit.EditTest.test_crlf_file` (new line ends `\r\n`), `test_no_final_newline`, `test_indented_key`, `test_tab_indented_continuation`, `test_whitespace_becomes_question_mark` (space and U+00A0), `test_glob_refused`, `test_unverifiable_edit_refused` (a monkeypatched walk that inserts at the wrong place is caught by `edit_problem`) | pure |
| B14 | (added) Layout validation of the new keys | `test_iterm_new.LayoutTest.test_bad_start_argv`, `test_bad_parent_profile` | fake iterm2 |
| B15 | (added) README commands parse; docs updated | existing `test_docs.ReadmeCommandsTest` (it parses every `tidepool start` line in `sh` blocks and inline spans) | real parser |

### 6.2 Details

- **Fixture `tests/fixtures/start/tidepool.conf`** (placeholders only):

  ```ini
  [tidepool]
  timeout = 10

  [host host-a]

  # this Mac
  [host mac]
  local = yes

  # specific groups first
  [group sandy/ui]
  match = sandy-ui

  [group sandy]
  match = sandy
          /home/*/dev/sandy-*
  ; a comment inside the value's run

  [group research]
  # filled in by tidepool start
  ```

  `T_CE1`: `add_match_line(text, ("sandy",), "/home/user/dev/tidepool")` gives
  `sandy.expected`, with the new line `        /home/user/dev/tidepool` after
  `        /home/*/dev/sandy-*`. `T_CE2`: `("research",)` and `/home/user/dev/notes` give
  `research.expected`, with `match = /home/user/dev/notes` directly after
  `[group research]`. Both goldens are written once by hand from the rule in 5.4, not
  generated by the code under test.
- **CLI tests** run `python -m tidepool start` as a subprocess with `FakeHosts.env()`,
  stdin `/dev/null` unless on a pty, a config in the temp dir, `timeout=60`.
- **pty tests** use `PtyRun` with `TZ=UTC` and the fake env, each `expect` bounded at 15 s and
  each run at 30 s. If `pty.openpty` is unavailable they are skipped with a reason. That
  does not happen on Linux or macOS CI, and the skip is visible in `-v` output.
- **Fake iTerm2 flow tests** write a layout into `default_state_dir({"HOME": tmp})`, set
  `world.run_commands = True`, use `fake_tidepool.py` as `start_argv` (with
  `FAKE_TIDEPOOL_EXIT`) and as `refresh_argv`, patch `os.environ` for `HOME` and
  `FAKE_TIDEPOOL_LOG`, and run `asyncio.run(asyncio.wait_for(mod.new_session(object(),
  home=tmp), 20))`.

## 7. Verification

### 7.1 Here

```sh
make check
python3 -m unittest -v tests.test_start tests.test_start_cli tests.test_start_pty \
    tests.test_confedit tests.test_iterm_new tests.test_start_argv
python3 -m unittest -v tests.test_iterm_refresh tests.test_iterm_tabs tests.test_refresh_argv \
    tests.test_iterm tests.test_docs tests.test_python_floor
git diff --stat build -- tests/ | cat     # only the two named existing tests change
git diff build -- tests/test_iterm_refresh.py tests/test_docs.py     # exactly the edits described at the top
python3 - <<'EOF'
import ast
t = open("tidepool/iterm_tabs.py").read()
mods = {n.names[0].name for n in ast.walk(ast.parse(t)) if isinstance(n, ast.Import)}
mods |= {n.module for n in ast.walk(ast.parse(t)) if isinstance(n, ast.ImportFrom)}
print(sorted(mods))      # expect ['asyncio', 'iterm2', 'json', 'os', 'sys']
EOF
python3 -m tidepool start --help
grep -n "tidepool_new" README.md docs/DESIGN.md docs/MAC-CHECKS.md
git diff build -- docs/DESIGN.md | grep '^[-+]| D' || echo "section 2 untouched"
```

The verifier also reads `tests/fixtures/start/*.expected` against the input and the rule in
5.4 by eye. The goldens must not be outputs pasted from the code.

### 7.2 Mac checks for Dan (added to `docs/MAC-CHECKS.md` as S1–S7, Source `10.S1`–`10.S7`)

Placeholders as in that file. `SCRATCH` is a new empty folder on the host, such as
`/home/YOU/dev/tp-scratch` (on a Mac host, `/Users/YOU/dev/tp-scratch`), made with `mkdir`
first. Each check that starts a session says to stop it afterwards on the host with sandy,
as usual.

- **S1. Start on a remote host.** `tidepool start --no-group -- ALIAS SCRATCH`. Expect:
  `tidepool: ALIAS: starting SCRATCH; sandy's output follows`, sandy's own output, then
  `tidepool: ALIAS: started SCRATCH; the session is ready to attach`, exit 0
  (`echo $?`). `tidepool list` shows it.
- **S2. Start on the local host.** The same with `LOCAL` and a local scratch folder. Expect
  the same lines, and no ssh involved (it works with Remote Login off).
- **S3. An approval prompt over `ssh -t`.** A scratch workspace on a remote host with a
  `.sandy/Dockerfile` (contents `FROM` sandy's base, as sandy's docs say), first start:
  `tidepool start --no-group -- ALIAS SCRATCH2`. Expect sandy's approval question in the
  terminal. Answer it; the start goes on (a build may take minutes), and exit 0.
- **S4. A workspace that does not exist.** `tidepool start --no-group -- ALIAS
  /home/YOU/dev/does-not-exist`. Expect sandy's message, then the exit-1 line, exit 1;
  nothing is created on the host (`ssh ALIAS ls -d /home/YOU/dev/does-not-exist` fails).
- **S5. A refused workspace.** `tidepool start --no-group -- ALIAS /home/YOU` (the host's
  `$HOME`). Expect sandy's refusal, the exit-6 line, exit 6.
- **S6. Prompts and a group, on a copy of the config.** `cp ~/.sandy/tidepool.conf
  /tmp/tp.conf`, then `tidepool start --config /tmp/tp.conf`. Pick a host by number, type a
  relative path once (expect it refused and asked again), then `SCRATCH`, then a group by
  number. Expect exit 0 and `added SCRATCH to the match of [group G] in /tmp/tp.conf`.
  `diff ~/.sandy/tidepool.conf /tmp/tp.conf` shows exactly one added line, and `tidepool
  list --config /tmp/tp.conf` shows the session under `G`.
- **S7. The key.** Settings > Keys > Key Bindings > `+`, an unused shortcut, *Invoke Script
  Function*, `tidepool_new()`. After installing, restart iTerm2 and run `tidepool iterm` once
  in a terminal (to record `start_argv`). Press the key. Expect a tab titled `tidepool: new
  session` in tidepool's window asking for the host. Answer for a scratch workspace and a
  group. On success the tab closes by itself. Within the host timeout the refresh runs
  (console: `tidepool: new session: started; closing its tab and refreshing`, then the
  refresh lines), and the session's own tab appears in its group at the placeholder. Press
  the key again and give a folder that does not exist. Expect the tab to stay open showing
  sandy's message and the exit-1 line, and the console to say `tidepool start exited with
  status 1; its tab is left open`. **If not:** record whether the tab closed by itself
  (`Close Sessions On End` not honoured) and the iTerm2 version.

## 8. Deviations

1. **A group that cannot take the workspace is caught before the start** (D28 says tidepool
   "says so and writes nothing"; it does not say whether the start runs). With `--group`,
   tidepool exits 2 without starting. At the prompt, it explains and asks for the group
   again. The check is repeated on the re-read file after the start, as the brief requires
   ("before writing"). Why: in the iTerm2 flow the tab closes on success, so a message
   printed after a successful start is never seen. The operator learns of the conflict while
   it can still be fixed, and the session does not silently land in the other group. If you
   would rather start anyway and only skip the write, the change is local to `_start`
   (5.1, step 7).
2. **A workspace with `*`, `?` or `[` cannot be given a group at all** (the brief: refuse the
   write, with a message saying what to add by hand). Because of item 1 this is now also
   refused before the start; the message is the one the brief asks for.
3. **Workspaces with `.` or `..` parts are refused** (not in the brief). The pattern must
   match the path sandy reports, and a path with `..` would not. Also not handled: a path
   that sandy resolves through a symbolic link (on a Mac, `/tmp` is `/private/tmp`). Then
   the added pattern does not match; S6 would show it. A fix needs sandy to report the
   resolved path at `--start` (D2), which is not planned.
4. **Without a terminal, a missing group choice means "by the match rules"** rather than exit
   2. The brief lists it among the prompted values, but it has a default.
5. **Two existing tests are edited** (top of this plan).
6. **Exit 130 when cancelled at a prompt**, and `128 + N` after a signal. The brief does not
   cover these cases.
7. **`docs/DESIGN.md`**: the implementer adds §3.8 and the §3, §3.2 and §3.5 additions from
   sections 4 and 5 of this plan. The planner did not edit the design; no contract of an
   earlier step changes.

## 9. Out of scope

- Stopping sessions (D28), and any `--stop` or `--approvals` use.
- Checking the workspace on the host before starting, or creating it.
- Writing iTerm2 key bindings (done by hand, as for `tidepool_refresh()`).
- Grouping from the UI beyond the one added `match` line: no new `[group]` sections, no
  removal or reordering of lines, no moving a session between groups.
- Notifying sandy's maintainers (the #662 update) and editing `CLAUDE.md`: the operator's,
  listed at the top.

## Operator answers (2026-12-10)

Dan, through a decide-with-me pass on 2026-12-10:

1. **A group that cannot take the workspace (EARLIER or GLOB) is refused before sandy runs**, as this plan has it. With `--group`, exit 2; at the prompt, ask again. D28 gets a one-line clarification to match, made by the operator outside this step.
2. **The two existing tests may change as planned:**
   - `test_iterm_refresh.DaemonTest.test_registers_function` also expects `tidepool_new`;
   - `test_docs.MacChecksTest` goes from 38 to 45 checks, with the `10.S1`–`10.S7` sources added to `REQUIRED`.

   Nothing else in them is weakened.
3. **The planner's smaller choices stand:**
   - `.` and `..` parts are refused;
   - with no terminal and no group given, the match rules decide;
   - cancelling at a prompt exits 130, and a signal gives 128+N;
   - the symlink limit is recorded, and S6 shows it.
4. **Outside the step, done by the operator's session:** `--start` added to CLAUDE.md's contract list. sandy#662 is updated after this step merges. D25 (nesting) is not revisited here.
