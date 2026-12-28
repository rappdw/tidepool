# Step 20: `tidepool restart`

Planned 2026-12-28 against `build` at `e0385ab` (branch `step-20-tidepool-restart`). The
gate was green before planning: `make check`, 1142 tests, OK.

**Read this first.**

- **The step can be built as briefed.** It needs nothing new from sandy: every sandy
  command it uses is in `docs/SANDY-CONTRACTS.md` section 4 (4.1, 4.2, 4.3) and in
  CLAUDE.md's contract list. It needs no patch to `.claude/`, `STEP-LOOP.md` or `.github/`.
- **No row of `docs/DESIGN.md` section 2 changes.** D36 is followed as written. Section 1's
  sentence "It starts sessions (D28) but does not stop or move them" is not an operator
  decision and is updated (section 3 of this plan).
- **Two existing files used by tests are edited, both additively:**
  - `tests/test_docs.py`, as in steps 10 to 19: the Mac-check count `75` becomes `80`,
    `REQUIRED` gains `20.M1` to `20.M5`, and the source comment gains
    `20.Mn: steps/20 section 6.4`. No assertion is loosened.
  - `tests/fakes/fake_host.py` gains an opt-in scenario key, `routes` (section 6.1), as
    steps 04, 10 and 13 extended the fakes. A scenario without `routes` behaves byte for
    byte as today, so every existing test is unaffected.
  No other existing test, fake or fixture changes.
- **The operator has one outward item after this step** (not a step's to do): sandy's
  consumer registration, rappdw/sandy#662, says to update it "when tidepool starts reading
  anything new". From this step tidepool reads `--print-schema` `cli_flags[].name` and
  `.sub_options`, `--update-sessions --dry-run --json` and `--restart --workspace PATH
  --json`. The step records this in `docs/SANDY-CONTRACTS.md` section 4.

## Questions for the operator

None blocks the step. The brief leaves these to the planner; each is planned as
recommended, and recorded here so the operator can review it.

1. **What NAME means in `HOST:NAME`.**
   - A: the sandbox name only (`host-a:web-1a2b3c4d`). Exact, but nobody reads slugs.
   - B: the name the tab title shows after `HOST:` (`host-a:web`) only. What the operator
     sees, but it depends on `display_name`.
   - C (recommended): either. A NAME matches a session on HOST when it equals the sandbox
     name, or the tab-title name (the `display_name` without its ` @ HOST`, the exact text
     `tidepool iterm` puts after `HOST:`), computed with the configured `display_name`.
     Within one host both are unique, so a NAME never matches two sessions there.
   - Confidence: medium. Reversing it touches `restart.resolve_names`, its tests
     (6.2 rows A3 to A5) and the README and DESIGN 3.10 sentences on NAME.
2. **`--all` with `--host` or `HOST:NAME`.** Recommended: refused, exit 2 (`--all` already
   names everything, so a combination is a typo). `--host` and `HOST:NAME` together are a
   union, each session once. Confidence high; reversing touches `sandycmd.parse_selection`
   and two tests.
3. **Exit status of a declined question.** Recommended: an answer other than `y`/`yes`
   exits `0` ("Nothing was restarted."), as `tidepool groups --assist` does when declined
   and as sandy's own `[y/N]` prompts do; end of input at the question exits `130`
   (cancelled), as every other tidepool prompt does. Confidence medium; reversing touches
   one function, two tests and DESIGN 3.10's exit table.
4. **Ctrl-C after the restarts have begun.** A restart killed between sandy's `--stop` and
   its `--start` leaves the session stopped. Recommended: the build and restart children
   run in their own session (no terminal Ctrl-C reaches them); the first Ctrl-C starts no
   further build or restart, waits for those running, reports the rest as interrupted and
   exits `130`; a second Ctrl-C kills the running children (as `gather` does) and says a
   session being restarted may be left stopped. Confidence medium; the alternative (kill at
   once, as `gather`) is simpler and riskier. Reversing touches `restart.run_restart` and
   the two tests of 6.2 row A20.

## 1. Outcome

`tidepool restart` exists. Given `--all`, `--host H` (repeatable) or `HOST:NAME` sessions,
it asks each named host, in parallel, for its support (`sandy --print-schema`) and its
sessions (`sandy --print-state light`), prints a plan (per host: the build, then each
session with its activity, unknown shown as unknown; hosts that cannot take part, with the
reason), and asks `Restart N sessions? [y/N]` unless `--yes` is given. Then, on the hosts in
parallel, it runs `sandy --update-sessions --dry-run --json` once per host and, unless a
required build failed, `sandy --restart --workspace PATH --json` for each named session on
that host, one at a time, printing one line per session from sandy's result. Its exit
status is `0` when every named session was restarted, `1` when any host or session did not
restart, `2` for usage, and `130` when interrupted. Nothing is restarted without an explicit
selector and either a `y` or `--yes`; without a terminal and without `--yes` nothing is run.

The code that step 22 (`tidepool restore`) will share (selectors, the support check, the
`{"schema_version":4,"results":[...]}` reader, running a sandy command on a host, the
stderr tail, the question) is in a new module, `tidepool/sandycmd.py`. The restart itself is
`tidepool/restart.py`.

## 2. Findings

What was checked, and how.

1. **Sandy's contracts, re-read at the source.** Fetched (read-only, `curl` of
   `raw.githubusercontent.com`) `SPEC_INTROSPECTION.md` at `v2.16.0` and `v2.17.0`,
   `SPECIFICATION.md` and `docs/guide/daemon.md` at `v2.16.0`, and sandy's script `sandy`
   at `v2.16.0`. The sections `--update-sessions --json`, `--restart --json` and the
   `cli_flags[].sub_options` note are identical at `v2.16.0` and `v2.17.0` (`diff`), and
   agree with `docs/SANDY-CONTRACTS.md` section 4. The latest release is `v2.17.0`
   (`gh api repos/rappdw/sandy/releases/latest`).
2. **The `sub_options` sandy 2.16.0 actually emits** (from the script's schema emitter,
   lines 7598 to 7612): `--restart` `["--json","--workspace"]`; `--update-sessions`
   `["--dry-run","--idle-for","--json","--rebuild","--workspace","--yes"]`;
   `--restore-sessions` `["--dry-run","--json","--yes"]`. The fixture `schema-2.16.json`
   copies these lists exactly. `cli_flags` is a list of objects with `name`, `type`,
   `description` and (2.16.0) `sub_options`; tidepool reads only `name` and `sub_options`.
3. **`--restart` must be the first argument.** sandy dispatches it with
   `if [[ "${1:-}" == "--restart" ]]` (script line 14513), like `--restore-sessions`. Its
   own parser then accepts `--workspace PATH`, `--workspace=PATH` and `--json` in any order,
   and refuses anything else with exit 1 and no document (`_sandy_restart`). Contract 4.3
   does not say "first" for `--restart`, but its example already puts it first, and so does
   this plan: `--restart --workspace PATH --json`. The build is `--update-sessions
   --dry-run --json` (any order is accepted; first is used anyway).
4. **`--restart` checks Docker first** (`docker ps`), exiting 1 with no document when it
   is unreachable: "no document, exit 1" is a refusal before anything was stopped, as 4.3
   says.
5. **`--update-sessions --dry-run` builds but never stops or starts** (SPECIFICATION
   `--update-sessions` row; daemon guide). Its exit is `1` exactly when a required build
   failed, also under `--dry-run`. It refreshes the images of **every** daemon session on the
   host, not only the named ones; the README says so.
6. **Existing code to reuse, read in full:** `hosts.py` (`sandy_argv`, `remote_command`,
   the ssh option tuples), `gather.py` (`run_host`, `classify`, `Outcome`, `_Tracker`,
   `_killpg`, `describe_stderr`), `merge.build_document`, `printstate._load` (strict
   JSON: `NaN` refused, UTF-8 required, the first bytes kept on failure) and its
   `escape_head`, `listing.format_activity` and `printable`, `iterm.tab_title`,
   `start.read_line` (byte by byte, never past the newline), `config.Config.host`.
   `printstate.UnsupportedSchemaError`'s message names `--print-state`, so `sandycmd` writes
   its own schema messages.
7. **A minimal print-state document parses.** In a scratch run, `parse_print_state` accepted
   a document with only `schema_version`, `host_id`, `host_id_source`, `docker_reachable`,
   `sandboxes[]` (`name`, `workspace_path`, `workspace_exists`, `agents`, `last_used_at`) and
   `running_containers[]` (`name`, `sandbox`, `daemon`, `attached_clients`, `started_at`,
   `updated_at`, `activity`, `container_workspace_path`), so the restart fixtures can be
   small. `build_document` then gave `display_name` `web @ host-a`, `tab_title`
   `host-a:web`, and `format_activity` `working since 13:02` (TZ UTC). Keep fixtures
   consistent with sandy's rules: a non-null `summary` needs a non-empty `sessions`.
8. **argparse and `HOST:NAME`.** In a scratch parser with the planned options,
   `restart h:a --yes`, `restart --host x h:a h:b` and `restart -- --weird:x` parse;
   `restart h:a --yes h:b` does not ("unrecognized arguments"): argparse takes the
   positionals of a `nargs="*"` argument in one run. `parse_intermixed_args` would fix it
   but does not work with subparsers. **Dead end; do not try it.** The usage line puts the
   sessions last, and the README examples do so.
9. **The fake ssh cannot answer by command today.** `fake_host.py` gives one scenario per
   alias, or a `sequence` by call count. A restart run calls four different sandy commands on
   one host, in an order that is an implementation detail, so tests need answers chosen by
   the command: the additive `routes` key (6.1). The fake logs a record only when a call
   starts, so `routes` also logs an end record with a time, for the concurrency test.
10. **`tests/test_docs.py`** checks inline README spans that start with `--` against
    tidepool's and a fixed list of sandy's options (`SANDY_OPTIONS`, which lacks
    `--restart`, `--print-schema`, `--dry-run`, `--json` for sandy). Spans that start with
    `sandy ` are not checked. So the README writes sandy's commands as whole spans
    (`` `sandy --restart --workspace PATH --json` ``), never a bare `` `--dry-run` ``; then
    `SANDY_OPTIONS` need not change. Fenced `sh` lines in README and MAC-CHECKS that start
    with `tidepool ` must parse with the real parser.
11. **Not checkable here:** real ssh, a real sandy, Docker, iTerm2 and macOS. Everything
    above is planned from sandy's spec and source and proved against fakes; the Mac checks
    in 6.4 cover the rest. ssh's options are those `gather`, `attach` and `start` already use
    (checked against `ssh(1)` in steps 03 and 04); no ssh was run.

## 3. Files

| File | Change |
|---|---|
| `tidepool/hosts.py` | Add `PRINT_SCHEMA_ARGS`, `COMMAND_SSH_OPTIONS`, `build_args()`, `restart_args(workspace)`. Additive. |
| `tidepool/sandycmd.py` | New. Shared with step 22: selectors, running a sandy command on a host, the stderr tail, a transport problem's message, the envelope reader, the support check, the question. |
| `tidepool/restart.py` | New. Probing hosts, resolving `HOST:NAME`, the plan and its text, the build verdict, a restart's report line, the run (hosts in parallel, sessions in turn), the exit status. |
| `tidepool/cli.py` | Add the `restart` subparser and `_restart(args)`; dispatch in `main`. |
| `tests/fakes/fake_host.py` | Additive `routes` key (6.1). |
| `tests/test_sandycmd.py` | New. Unit tests, pure. |
| `tests/test_restart.py` | New. Unit tests of `restart.py`'s pure functions. |
| `tests/test_restart_cli.py` | New. The real CLI as a subprocess, fake ssh and sandy, stdin `/dev/null`. |
| `tests/test_restart_pty.py` | New. The real CLI on a pseudo-terminal: the question. Bounded. |
| `tests/fixtures/restart/*` | New fixtures (6.1). |
| `tests/fixtures/README.md` | A `restart/` section listing each fixture and where it comes from. |
| `tests/test_docs.py` | Count `75` to `80`; `REQUIRED` gains `20.M1`-`20.M5`; source comment line. |
| `README.md` | New section "Restart sessions" after "Start a session"; "Not planned" first bullet becomes "Stopping sessions for good. Use `sandy --stop` on the host."; the opening paragraph, if it lists commands, gains restart. |
| `docs/DESIGN.md` | Section 1 sentence (restarts, D36); section 3 overview paragraph and code layout (`restart` subcommand, `sandycmd.py`, `restart.py`); new section **3.10 `tidepool restart`** (section 4 of this plan is its content). Section 2 untouched. |
| `docs/MAC-CHECKS.md` | New section "## tidepool restart" (checks R1 to R5, 6.4), rows in the Results table, and the "Side effects" paragraph names R3 and R4 (they restart a scratch session on a host). |
| `docs/SANDY-CONTRACTS.md` | One paragraph at the end of section 4's introduction: used since step 20 by `tidepool restart` (DESIGN 3.10): 4.1's two restart rows, 4.2 and 4.3; the registration rappdw/sandy#662 is to be updated by the operator to list them. |

No generated file (`regenerate` is empty). No version bump (the operator releases).

## 4. Interfaces

### 4.1 Command line

```
tidepool restart [--config PATH] [--yes] [--all] [--host H]... [--] [HOST:NAME ...]
```

- `--all`: every running daemon session on every configured host.
- `--host H`: every running daemon session on host H (an alias from the config);
  repeatable; a repeated H counts once.
- `HOST:NAME`: one session. Split at the first `:` (aliases cannot contain one). HOST is a
  configured alias; NAME is the session's sandbox name or its tab-title name (question 1).
  Repeatable; the same session named twice counts once.
- `--yes`: do not ask.
- Help line: `restart sessions on your hosts (sandy --restart), after building their images once per host`.

Usage errors (stderr, exit 2, no host contacted), checked in this order after the config
loads (a config error is `tidepool: MESSAGE`, exit 2, as elsewhere):

1. No selector: `tidepool: restart: say which sessions to restart: --all (every session on every host), --host H (every session on H; it may repeat) or HOST:NAME (one session; it may repeat); nothing was restarted`
2. `--all` with `--host` or a `HOST:NAME`: `tidepool: restart: --all cannot be combined with --host or HOST:NAME`
3. A session argument without `:`, or with an empty HOST or NAME: `tidepool: restart: 'TEXT' is not HOST:NAME` (TEXT through `printable`, `repr` quoting as in `start`).
4. An unknown alias (from `--host` or `HOST:NAME`, first in argument order): `tidepool: CONFIG: no host H; configured hosts: A, B` (the wording `attach` and `start` use).
5. Not a terminal on stdin and no `--yes`: `tidepool: restart: there is no terminal to ask on; pass --yes to restart without asking (nothing was run)`.

After the hosts are asked (6.2 A3): a `HOST:NAME` whose host answered (print-state ok, Docker
reachable) and supports restart, but which names none of its running daemon sessions:
`tidepool: restart: HOST has no running session named NAME; its sessions: N1, N2 (or: it has no running sessions); nothing was restarted`, exit 2, where the list is each session's
tab-title name, then ` (SANDBOX)` when that differs. Every such NAME is reported, then exit 2.
No build or restart runs. A `HOST:NAME` on a host that did not answer or does not support
restart is not checked: the host is reported in the plan.

### 4.2 `tidepool/hosts.py` (additions)

```python
PRINT_SCHEMA_ARGS = ("--print-schema",)
COMMAND_SSH_OPTIONS = (
    "-n", "-T", "-o", "BatchMode=yes",
    "-o", "ConnectTimeout=15",
    "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
)
def build_args() -> List[str]: ...            # ["--update-sessions", "--dry-run", "--json"]
def restart_args(workspace: str) -> List[str]: ...  # ["--restart", "--workspace", workspace, "--json"]
```

`--print-schema` and `--print-state light` use `GATHER_SSH_OPTIONS` (as `gather`). The build
and the restarts use `COMMAND_SSH_OPTIONS`: no terminal (contract 4: none of them asks),
stdin `/dev/null`, no password prompt, and keepalives so a dropped network ends ssh (255)
during a build that is silent for minutes. The local host (D27) runs sandy directly
(`sandy_argv` does this).

### 4.3 `tidepool/sandycmd.py`

```python
SUPPORTED_SCHEMA_VERSION = 4

@dataclass(frozen=True)
class Selection:
    hosts: Tuple[Host, ...]               # hosts to contact, in config order, each once
    whole: FrozenSet[str]                 # aliases all of whose sessions are named (--all, --host)
    names: Tuple[Tuple[str, str], ...]    # (alias, NAME) from HOST:NAME, argument order, deduped

class SelectionError(Exception):
    message: str                          # the full stderr line, without "tidepool: "

def parse_selection(config: Config, all_hosts: bool, host_opts: Sequence[str],
                    names: Sequence[str], *, command: str) -> Selection
    # raises SelectionError for rules 1-4 of 4.1 (command is "restart" in the messages)

def run_sandy(host: Host, args: Sequence[str], ssh_options: Sequence[str],
              env: Mapping[str, str], tracker: "gather._Tracker",
              timeout: Optional[float] = None) -> gather.Outcome
    # as gather.run_host's process part: ssh found with shutil.which on env PATH (else
    # Outcome with launch_error FileNotFoundError and executable None); Popen with
    # stdin DEVNULL, stdout and stderr PIPE, env, start_new_session=True; tracked;
    # on timeout the process group is killed and timed_out set. timeout None waits.

def transport_problem(host: Host, outcome: Outcome) -> Optional[str]
    # the message of gather.classify(host, outcome, 0).error for a launch error, a
    # timeout, death by a signal, and, for a remote host, exit 255 or 127; else None.

def stderr_tail(raw: bytes, limit: int = 300) -> str
    # decode UTF-8 (replace), split lines, strip, drop empty, keep the last 3, join with
    # " / ", escape control characters as listing.printable does; longer than limit:
    # "..." + the last limit characters. None left: "(no error output)".

class EnvelopeError(Exception):
    message: str

def read_envelope(raw: bytes, what: str) -> Optional[List[Any]]
    # None: stdout empty or only white space (no document: sandy refused).
    # Otherwise exactly one JSON document, read with printstate._load (NotJSONError's
    # message, with the first bytes, becomes EnvelopeError). It must be an object whose
    # schema_version is the integer 4 (not a bool) and whose results is a list; else
    # EnvelopeError: "sandy WHAT reported schema_version X; tidepool supports
    # schema_version 4" / "... no schema_version" / "sandy WHAT's results is not a list".
    # Unknown keys are ignored. Returns results (elements are not checked here).

def support_problem(schema_raw: bytes, required: Mapping[str, Sequence[str]],
                    command: str) -> Optional[str]
    # None when supported. Strict JSON as above; schema_version must be 4 ("sandy
    # --print-schema reported schema_version X; tidepool supports schema_version 4");
    # cli_flags must be a list ("sandy's --print-schema could not be read: cli_flags is
    # not a list"). For each required entry, in the mapping's order: the first cli_flags
    # element that is an object whose name equals it (others ignored); none:
    # "sandy's --print-schema has no FLAG command (it is new in sandy 2.16.0)"; no
    # sub_options key, or sub_options null: "sandy's --print-schema lists no sub-options
    # for FLAG (a sandy before 2.16.0)"; sub_options not a list of strings: "sandy's
    # --print-schema could not be read: FLAG's sub_options is not a list of names"; a
    # required option missing: "sandy's FLAG does not accept OPTION". Membership only;
    # sandy.version is never read.

RESTART_SUPPORT = {"--update-sessions": ("--dry-run", "--json"),
                   "--restart": ("--json", "--workspace")}   # in restart.py

def ask_yes(question: str, readline: Callable[[], Optional[str]], out: TextIO) -> Optional[bool]
    # writes question, flushes, reads one line; None at end of input (after writing
    # "\n"); True only for "y" or "yes" after strip() and lower(); else False.
```

Messages from `support_problem` are prefixed `does not support COMMAND: ` by the caller.

### 4.4 `tidepool/restart.py`

```python
@dataclass(frozen=True)
class HostPlan:
    host: Host
    problem: Optional[str]                 # why the host is skipped (plan line), or None
    sessions: Tuple[Mapping[str, Any], ...]  # document session entries to restart, doc order
    notes: Tuple[str, ...]                 # unattachable sessions (whole hosts only)

def probe(host, timeout, env, tracker) -> Tuple[Optional[str], Optional[HostResult]]
    # print-schema (timeout), then, if supported, gather.run_host (print-state).
    # Returns (problem, None) or (None, result); result may itself be an error.

def resolve_names(document, selection) -> Tuple[Dict[str, List[session]], List[str]]
    # per alias, the sessions named; and the stderr lines for unknown NAMEs (4.1).

def make_plans(selection, probes, document) -> List[HostPlan]   # config order
def render_plan(plans, generated_at, tz=None) -> str
def build_verdict(host, outcome) -> Tuple[bool, str]            # (go on?, line after "HOST: ")
def restart_line(host, workspace, outcome) -> Tuple[bool, str]  # (restarted?, text after "LABEL: ")
def exit_status(plans, outcomes) -> int
def run_restart(config, selection, *, yes, readline, out, err, env=None, tz=None) -> int
```

`cli._restart(args)` loads the config, builds the `Selection` (printing `SelectionError`'s
message, exit 2), applies rule 5, and calls `run_restart`. The document is built with
`merge.build_document(results, now, groups=config.groups, display_name=config.display_name)`
from the hosts that answered, so names and activity are as `tidepool list` and the tabs show
them.

### 4.5 Output

All on stdout, through `printable`, except usage errors and the interrupt and cancel lines
(stderr). Labels are `iterm.tab_title(session)` (`host-a:web`).

The plan, for each contacted host in config order:

```
Restart plan:
host-a: build the images once (sandy --update-sessions --dry-run --json), then restart one at a time:
  host-a:web (web-1a2b3c4d)  /home/user/dev/web  working since 13:02  1 client attached
  host-a:api (api-5e6f7a8b)  /home/user/dev/api  activity unknown
  host-a: gone-0000aaaa cannot be restarted: MESSAGE
host-b: skipped: does not support restart: sandy's --print-schema has no --restart command (it is new in sandy 2.16.0)
host-c: skipped: did not answer: unreachable: ssh could not reach the host (exit 255): ...
host-d: skipped: Docker is not reachable on this host; its sessions are unknown
host-e: no sessions to restart
```

- A session line: two spaces, the label, ` (SANDBOX)` only when the label's name differs
  from the sandbox name, two spaces, `workspace_path`, two spaces, the activity
  (`listing.format_activity(s, generated_at, tz)`, or `activity unknown` when it is blank),
  then, when `attached_clients` > 0, two spaces and `N client(s) attached` (`1 client
  attached`, `2 clients attached`): the restart ends that client's attach (its tab shows
  "Session ended", step 19).
- A `workspace_path` that does not start with `/` or has a control character is not
  restartable: `  host-a: SANDBOX cannot be restarted: its workspace path is not an absolute path`
  and it is not counted.
- `cannot be restarted` notes come from the host entry's `unattachable` messages, only for a
  host in `whole`.
- `did not answer: KIND: MESSAGE` uses the host entry's error.
- `no sessions to restart`: a host in `whole` that answered with none (and nothing named).

Then, when N (sessions to restart) is 0: `Nothing to restart.` and the exit status (4.6).
Otherwise:

```
Each restart stops the session and starts it again with the agents it was started with, and the conversation resumes. Its workspace and agent home are kept; anything else in the container (/tmp, running processes, unsaved buffers) is lost. tidepool does not check whether an agent is busy.
Restart 2 sessions? [y/N] 
```

(`Restart 1 session? [y/N] ` for one.) With `--yes` the question is replaced by
`Restarting 2 sessions (--yes).`. A declined answer prints `Nothing was restarted.`, exit 0.
End of input: stderr `tidepool: restart: cancelled; nothing was restarted`, exit 130.

The report, lines printed as each event happens (a lock keeps lines whole):

```
host-a: building images...
host-a: build: sandy-base current (up to date); sandy-claude-code built (rebuilt for claude@2.1.300)
host-a:web: restarting...
host-a:web: restarted
host-a:api: restarting...
host-a:api: refused, still running: refused before stopping (approval pending: dockerfile)
Restarted 1 of 2 sessions.
```

- Build line: each entry as `IMAGE RESULT (REASON)` joined by `; ` (image `null`:
  `unknown image`; reason not a string: left out); `results: []`: `build: nothing to build`.
- Build failure (6.2 A11): `host-a: build failed, so no session on host-a is restarted: DETAIL`, then each of its sessions `LABEL: not restarted: the build on host-a failed`.
  DETAIL is the failed and unknown entries as `IMAGE: REASON` (an unknown result as
  `IMAGE: unknown result "X": REASON`) joined by `; `; or a transport problem; or
  `the build printed no result (exit N): TAIL`; or `sandy's build result could not be read: PROBLEM`;
  or `the build exited with status N but reported no failed image: TAIL`.
- Restart lines (`restart_line`, the text after `LABEL: `):

| Outcome | Restarted | Text |
|---|---|---|
| doc, `restarted` | yes | `restarted` |
| doc, `no_session` | no | `not restarted: sandy found no session for its workspace (it may have ended): REASON` |
| doc, `refused` | no | `refused, still running: REASON` |
| doc, `failed`, exit 5 | no | `failed (exit 5): REASON; the stop failed, so it may still be running: check tidepool list` |
| doc, `failed`, exit 9 | no | `failed (exit 9): REASON; its container is left running: attach to see why` |
| doc, `failed`, other exit N | no | `failed (exit N): REASON; it is stopped: start it with tidepool start -- HOST WORKSPACE` |
| doc, any other `result` X | no | `failed: sandy reported the unknown result "X" (exit N): REASON; check tidepool list` |
| no doc, exit 1 | no | `refused before starting (exit 1), nothing was stopped: TAIL` |
| transport problem | no | `PROBLEM; check tidepool list` |
| no doc, other exit N | no | `failed with no result (exit N): TAIL; check tidepool list` |
| doc unreadable, or `results` not exactly one object with a string `result` | no | `failed: sandy's result could not be read (PROBLEM; exit N); check tidepool list` |
| not started after Ctrl-C | no | `not restarted: interrupted` |

  REASON is sandy's `reason` (shown, never parsed; not a string: `no reason given`).
  The document decides the line; the exit status is only shown.
- Last line: `Restarted R of M sessions.` (M is N of the plan).

### 4.6 Exit status (DESIGN 3.10)

| Status | When |
|---|---|
| `0` | Every session in the plan was restarted, and every contacted host answered and supports restart (also when there was nothing to restart); or the question was declined. |
| `1` | Any contacted host was skipped (did not answer, Docker unreachable, no support, unreadable `--print-schema`), any host's build failed, or any session was not restarted. |
| `2` | Usage or configuration error, unknown host, unknown `HOST:NAME`, or no terminal without `--yes`. Nothing was restarted. |
| `130` | Ctrl-C (anywhere), or end of input at the question. |

## 5. Behaviour and edge cases

1. **Order of work.** Config; selectors (4.1 rules 1 to 4); terminal rule 5; then phase 1
   (probe every host of `Selection.hosts` in parallel, one thread each: print-schema with
   `config.timeout`, then print-state with `config.timeout` if supported); unknown NAMEs
   (exit 2); the plan; the question; phase 2. Nothing in phase 2 starts before the answer.
2. **Phase 1 Ctrl-C** kills every tracked child (as `gather`) and exits 130 through
   `main`'s `KeyboardInterrupt` handler; nothing has been built or restarted.
3. **Phase 2, per host, in parallel** (a thread per host with something to restart):
   `building images...`, the build (no timeout), its line; if it does not go on, the
   not-restarted lines and stop; else each session in plan order: `restarting...`, the
   restart (no timeout), its line. A build or restart is never started after the stop
   flag is set (question 4). No timeout: a first build can take many minutes and
   `--restart` waits up to sandy's own limits; ssh's keepalives end a dead connection.
4. **Build verdict.** Transport problem: stop. No document: stop (`printed no result`).
   Unreadable document, or an element that is not an object or whose `result` is not a
   string: stop. Any `failed` or unknown `result`: stop, naming them. Otherwise, exit
   status not 0: stop (conservative: sandy says 1 means a failed required build). Otherwise
   go on. `built`, `current`, `held_back`, `skipped` never stop it. The same image may
   appear twice: never key on `image`.
5. **One failure never stops the rest.** A failed restart moves on to the next session; a
   failed host does not affect other hosts.
6. **Same sandbox on two hosts** (`web-1a2b3c4d` on host-a and host-b) is two sessions,
   two labels, two restarts, each with its own host's workspace.
7. **`HOST:NAME` and `--host` on one host** give the union; a session is restarted once.
   For a host in `whole`, every session it reports is in the plan.
8. **Children** get stdin `/dev/null`, the environment of tidepool, and their own session
   (`start_new_session=True`). stdout is read whole (the document); stderr is kept for the
   tail only, not shown live.
9. **Phase 2 Ctrl-C** (question 4): first, stderr
   `tidepool: restart: interrupted; waiting for the build or restart running on each host to finish (Ctrl-C again to stop waiting: a session being restarted may then be left stopped)`;
   sessions not yet started get `not restarted: interrupted`; the summary line; exit 130.
   Second: kill all tracked children, stderr
   `tidepool: restart: stopped waiting; a session that was being restarted may be stopped: check tidepool list`,
   each killed session gets its line (a signal: transport problem), exit 130.
10. **Output order.** The plan is written in full before the question; report lines are
    written and flushed whole, under one lock, so host lines interleave but never mix.
11. **The workspace sent to sandy** is the session's `workspace_path` from print-state,
    unchanged (sandy's canonical spelling), quoted by `remote_command`.
12. **No refresh of the iTerm2 window**, no marker, no notice to agents (steps 21 and 22,
    tidepool#55).

## 6. Tests

### 6.1 Fakes and fixtures

**`routes`** in `tests/fakes/fake_host.py`. A scenario (the `HOST.json` of `add_remote`, or
a `.sandy.json`) may hold `"routes": [{"args": [...], ...scenario...}, ...]`. For the `ssh`
role in scripted mode the sandy arguments are `shlex.split(command)[1:]`; for the `sandy`
role they are its argv. The first route whose `args` is a prefix of them is used as the
scenario (it may itself have `sequence`, counted per route: the count file is named with
`alias + ".route" + index`). The log record gains `"route": index` and `"t0": time.time()`;
after the scenario ends, a second record `{"role": ROLE + "-end", "alias": ALIAS, "route":
index, "t1": time.time()}` is logged before exiting. No route matches: stderr `fake: no
route for ARGS`, exit 98. Without `routes` nothing changes.

**Fixtures** in `tests/fixtures/restart/`, each one line ending in a newline, placeholders
only, recorded in `tests/fixtures/README.md` as spec-derived (sandy `v2.16.0`), not real
output:

| File | Content |
|---|---|
| `schema-2.16.json` | `schema_version` 4, `sandy.version` `2.16.0`, `cli_flags` with `--print-state`, `--start`, `--restart`, `--update-sessions`, `--restore-sessions`, `sub_options` copied from finding 2. |
| `schema-2.15.json` | As above with `sandy.version` `2.15.1`, no `--restart` or `--restore-sessions` entry, and no `sub_options` anywhere. |
| `schema-label-old.json` | `sandy.version` `2.15.0` but `sub_options` as 2.16.0 (supported: membership, not version). |
| `schema-label-new-no-subopts.json` | `sandy.version` `2.17.0`, `--restart` and `--update-sessions` present, no `sub_options` (unsupported). |
| `schema-no-json.json` | `--update-sessions` `sub_options` without `--json`. |
| `schema-no-workspace.json` | `--restart` `sub_options` `["--json"]`. |
| `schema-v5.json` | `schema_version` 5. |
| `state-host-a.json` | Two daemon sessions: `web-1a2b3c4d` at `/home/user/dev/web` (activity `working` since `2026-12-27T13:02:00Z`, one agent session, `attached_clients` 1) and `api-5e6f7a8b` at `/home/user/dev/api` (activity `null`, 0 clients); one daemon container for `gone-0000aaaa` with no sandbox entry (unattachable); one non-daemon container. |
| `state-host-b.json` | One daemon session `web-1a2b3c4d` at `/home/user/dev/web` (no `activity` key: an older sandy). |
| `state-empty.json` | Docker reachable, `running_containers: []`. |
| `build-ok.json` | Entries `built`, `current`, `held_back`, `skipped` (one image twice). |
| `build-failed.json` | `current` and `failed` (`sandy-codex`, `build failed (docker build exit 17) and no previous image exists`). |
| `build-unknown.json` | One entry with `result` `exploded`. |
| `build-empty.json` | `results: []`. |
| `restart-restarted.json`, `restart-no-session.json`, `restart-refused.json`, `restart-failed.json`, `restart-unknown.json` | One result each: `restarted`; `no_session`; `refused` (`refused before stopping (approval pending: dockerfile)`); `failed` (`start failed (exit 7): crash-looping`); `rebooted`. |
| `restart-two.json` | Two results (unreadable). |

Tests serve them with routes, for example `fh.add_remote("host-a", routes=[{"args":
["--print-schema"], "stdout_file": F("schema-2.16.json")}, {"args": ["--print-state"], ...},
{"args": ["--update-sessions"], "stdout_file": ..., "exit": 0}, {"args": ["--restart",
"--workspace", "/home/user/dev/web"], "stdout_file": ..., "exit": 0}, ...])`. A helper in the
test module builds the usual set. CLI tests run `python -m tidepool restart --config CONF`
with `fh.env(TZ="UTC")`, `cwd` the repository, `timeout=60`.

### 6.2 Acceptance criteria and their proofs

All proofs run the real tidepool code. "Fake" means fake ssh and sandy executables
(`tests/fakes`); nothing real is touched.

| # | Criterion (brief, or added) | Tests | Against |
|---|---|---|---|
| A1 | No selector: exit 2, message names `--all`, `--host H`, `HOST:NAME`; no host contacted | `test_restart_cli.UsageTest.test_no_selector_contacts_nobody` (log `[]`); `test_sandycmd.SelectionTest.test_none_is_an_error` | fake (CLI), pure |
| A2 | Unknown host (`--host nope`, `nope:web`): exit 2, nothing run | `UsageTest.test_unknown_host_option`, `test_unknown_host_in_name` (log `[]`) | fake |
| A3 | `HOST:NAME` naming no running daemon session: exit 2, no `--update-sessions` or `--restart` | `UsageTest.test_unknown_name_runs_nothing` (log has only print-schema and print-state; stderr lists `web`, `api`) | fake |
| A4 | NAME matches the sandbox name or the tab-title name (question 1) | `test_restart.NamesTest.test_slug_and_title_name`, `test_title_name_under_slug_mode`; `test_restart_cli.RunTest.test_name_by_title_restarts_that_session` (restart argv carries `/home/user/dev/web`) | pure, fake |
| A5 | Same sandbox on two hosts are two sessions | `RunTest.test_same_slug_two_hosts` (`--all`: two restarts, one per alias, each with its host's workspace) | fake |
| A6 | `--all` with others refused; `--host` plus `HOST:NAME` is a union, deduped; malformed `HOST:NAME` | `SelectionTest.test_all_exclusive`, `test_union_dedup`, `test_not_host_name` | pure |
| A7 | The plan lists per host the build then each session with its activity, unknown as unknown, and skipped hosts with reasons | `test_restart.PlanTest.test_render_plan_exact` (exact text for 4.5's example, TZ UTC); `RunTest.test_plan_printed_before_anything_runs` | pure, fake |
| A8 | `Restart N sessions? [y/N]`; `n`, empty, other text, or EOF runs nothing; `y`, `yes`, `Y` run | `test_restart_pty.QuestionTest.test_no_runs_nothing`, `test_enter_runs_nothing`, `test_other_text_runs_nothing`, `test_eof_cancels_130`, `test_yes_restarts`, `test_y_upper_restarts`; `test_sandycmd.AskTest` (pure, fake readline) | pty, fake |
| A9 | `--yes` runs without asking; no terminal and no `--yes`: nothing run, exit 2 | `RunTest.test_yes_without_terminal_runs`; `UsageTest.test_no_terminal_without_yes` (log `[]`) | fake |
| A10 | Support read by membership; each missing piece reported and that host skipped, others go on; unknown schema refused | `test_sandycmd.SupportTest` (each fixture: 2.16 ok, 2.15, label-old ok, label-new-no-subopts, no-json, no-workspace, v5, not JSON with noise, `cli_flags` not a list, `sub_options` not a list); `RunTest.test_unsupported_host_skipped_others_go_on` (host-a `schema-no-json`, host-b restarts; exit 1) | pure, fake |
| A11 | Build exactly once per host, before any restart, however many sessions | `RunTest.test_build_once_before_restarts` (host-a two sessions: one `--update-sessions` record; its `t1` ≤ first restart's `t0`) | fake |
| A12 | `failed` entry skips that host's restarts naming image and reason; `held_back`, `current`, `built`, `skipped` do not; unknown result treated as failed | `test_restart.BuildVerdictTest` (each case); `RunTest.test_build_failed_skips_host` (no `--restart` on host-a, line names `sandy-codex` and its reason, host-b restarted, exit 1); `RunTest.test_build_ok_mixed_goes_on` | pure, fake |
| A13 | A build with no document is a host failure with its stderr tail; no restart | `BuildVerdictTest.test_no_document_exit_1`, `test_ssh_255`, `test_exit_1_without_failed_entry`; `RunTest.test_build_no_document` | pure, fake |
| A14 | `--restart --workspace PATH --json` once per session, absolute path, `--restart` first; exact argv | `RunTest.test_restart_argv_exact` (remote: `["-n","-T","-o","BatchMode=yes","-o","ConnectTimeout=15","-o","ServerAliveInterval=15","-o","ServerAliveCountMax=3","host-a","~/.local/bin/sandy --restart --workspace /home/user/dev/web --json"]`); `test_local_host_runs_sandy_directly`; `test_workspace_with_spaces_reaches_sandy` (exec mode, a path with a space and a quote in the fixture written by the test) | fake |
| A15 | One at a time on a host; two hosts concurrently | `RunTest.test_one_host_in_turn_hosts_in_parallel` (routes sleep 0.5 s; host-a's two restart intervals do not overlap; host-a's and host-b's overlap: `max(t0) < min(t1)`) | fake |
| A16 | One line per session from `result`: restarted, no_session, refused (still running), failed with exit; unknown is failed; no document exit 1 is refused before starting | `test_restart.RestartLineTest` (every row of 4.5's table); `RunTest.test_report_lines_each_result` (five sessions over two hosts, one of each) | pure, fake |
| A17 | One session's failure never stops the rest | `RunTest.test_failure_does_not_stop_next` (host-a `web` refused, `api` restarted: both run) | fake |
| A18 | Exit status: 0 all restarted; 1 any host or session did not; 2 usage; 0 declined; 0 or 1 when nothing to restart | `test_restart.ExitStatusTest`; the CLI tests above assert the status | pure, fake |
| A19 | Envelope read strictly: noise, two documents, `NaN`, schema 5, `results` not a list are refused; empty is "no document" | `test_sandycmd.EnvelopeTest` | pure |
| A20 | (added) Ctrl-C after restarts began waits for the running one, starts none after, exit 130; a second Ctrl-C kills | `RunTest.test_ctrl_c_waits_then_stops` (host-a two sessions, first restart route sleeps 2 s; SIGINT to tidepool's pid once the first `--restart` record appears in the log, bounded 10 s; first ends `restarted`, second `not restarted: interrupted`, one `--restart` record, exit 130); `test_second_ctrl_c_kills` (route sleeps 30 s; two SIGINTs; exit 130 within 10 s) | fake |
| A21 | (added) Phase 1 Ctrl-C runs nothing | `RunTest.test_ctrl_c_while_probing` (print-state route sleeps 30 s; SIGINT; exit 130; no `--update-sessions`) | fake |
| A22 | (added) Stderr tail is bounded and printable | `test_sandycmd.TailTest` | pure |
| A23 | No test runs real ssh, sandy or Docker; existing tests pass unchanged except `test_docs` as named | the gate; review of the diff | real gate |
| A24 | Docs: README examples parse, Mac checks complete and counted | existing `test_docs` (edited count and `REQUIRED`) | real CLI parser |

The signal tests start tidepool with `start_new_session=True` and send `SIGINT` to its pid
only (never `pkill -f`), wait with a deadline, and kill the group in `addCleanup`.

### 6.3 What is faked

Every host. The fakes return the recorded documents and exit codes that sandy's spec
gives; whether the real sandy behaves so is Mac checks R2 to R5.

### 6.4 Mac checks (`docs/MAC-CHECKS.md`, section "tidepool restart")

Use a scratch session (`SCRATCH`, as in the `tidepool start` section): `tidepool start
--no-group -- ALIAS SCRATCH` first. R3 and R4 restart sessions on the host.

- **R1. No selector** (Source `20.M1`). Run `tidepool restart; echo $?`. Expect the line
  naming `--all`, `--host H` and `HOST:NAME`, then `2`; nothing happens on any host.
- **R2. The plan, declined** (`20.M2`). Run `tidepool restart ALIAS:NAME` (NAME as the tab
  title shows it after `ALIAS:`), answer `n`, then `tidepool list`. Expect `Restart plan:`,
  the build line for ALIAS, the session with its activity (or `activity unknown`), the
  warning paragraph, `Restart 1 session? [y/N]`, then `Nothing was restarted.`, exit 0; the
  list shows the same STARTED time as before.
- **R3. Restart one** (`20.M3`). Same, answer `y`. Expect `ALIAS: building images...`, a
  `build:` line, `ALIAS:NAME: restarting...`, `ALIAS:NAME: restarted`, `Restarted 1 of 1
  sessions.`, exit 0. `tidepool list` shows the session with a later STARTED time. An open
  tab for it shows "Session ended"; Enter reattaches and the conversation is the same.
- **R4. A whole host after one build** (`20.M4`). With two scratch sessions on ALIAS, run
  `tidepool restart --host ALIAS --yes`. Expect one `building images...` line for ALIAS, then
  each session restarting and restarted in turn, exit 0.
- **R5. An older sandy** (`20.M5`). On a host with sandy older than 2.16.0 (`sandy
  --version` there), run `tidepool restart --host OLD --yes; echo $?`. Expect
  `OLD: skipped: does not support restart: ...`, `Nothing to restart.`, `1`. If no host has
  an older sandy, write `n/a`.

## 7. Verification

1. `make check` (timeout 600000 ms; one suite at a time). Expect `OK` and more than 1142
   tests.
2. Focused: `python3 -m unittest tests.test_sandycmd tests.test_restart tests.test_restart_cli tests.test_restart_pty tests.test_docs -v`.
3. `python3 -m tidepool restart --help` shows the usage of 4.1.
4. `git diff --stat build` touches only the files of section 3; `git diff build --
   tests/test_docs.py tests/fakes/fake_host.py` shows only the additive changes named at the
   top; `docs/DESIGN.md` section 2 is unchanged (`git diff build -- docs/DESIGN.md` shows no
   line between `## 2.` and `## 3.`).
5. Mutations worth trying (each should fail at least one named test):
   - accept a host by `sandy.version` instead of `sub_options` membership (A10);
   - drop the `--json` requirement on `--update-sessions` (A10);
   - run the build per session instead of per host (A11);
   - treat an unknown build `result` as ok (A12), or let `held_back` stop the host (A12);
   - run the restarts of all hosts in one thread, or of one host in parallel (A15);
   - stop the host's loop after a refused restart (A17);
   - read the exit status instead of the document for the line (A16: `restart-failed.json`
     served with exit 0);
   - ask the question after starting the build (A8, A7);
   - remove the terminal check (A9);
   - map `no_session` to restarted (A16, A18);
   - search for JSON after shell noise in `read_envelope` (A19);
   - put `--workspace` before `--restart` (A14).
6. No process is left: the signal tests clean up their groups.

## 8. Deviations

- **The brief's "Restart N sessions? [y/N]"** reads `Restart 1 session? [y/N]` for one.
- **The confirmation step's exit statuses** (declined 0, end of input 130) and **the
  two-stage Ctrl-C** are this plan's proposals (questions 3 and 4); the brief leaves exit
  status to the planner and says nothing about Ctrl-C.
- **A non-zero build exit with no failed entry stops the host** (5.4): stricter than reading
  the document alone, since sandy's contract says the two agree.
- **`tests/fakes/fake_host.py`** is extended (additively); the brief names fakes but not this
  file.
- **The README writes sandy's options only inside `sandy ...` spans** so `test_docs`'s
  `SANDY_OPTIONS` does not need to change (finding 10).

## 9. Out of scope

- The marker and the automatic reattach after a restart (step 21). `run_restart`'s
  per-session loop is where step 21 will write the marker before each `--restart`; this step
  adds no hook for it.
- `tidepool restore`, and `allow HOST:NAME or not` in `parse_selection` (step 22 adds what it
  needs); the iTerm2 refresh at the end (step 22's, not restart's).
- A busy check, a notice to agents, `--force`, `--group G` (tidepool#55; not decided).
- A key or menu item in iTerm2 for restart.
- Updating rappdw/sandy#662 (the operator's).
