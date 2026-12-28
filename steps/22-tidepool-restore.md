# Step 22: `tidepool restore`

Planned 2026-12-28 against `build` at `f666c4e` (branch `step-22-tidepool-restore`). The
gate was green before planning: `make check`, 1266 tests, OK.

**Read this first.**

- **The step can be built as briefed, with one finding the operator should see
  (question 1).** The brief says "at the end, the refresh `tidepool iterm` performs, so tabs
  appear for restored sessions". Running `tidepool iterm` does **not** open tabs: it writes
  the profiles and the layout, and tabs are opened only when the iTerm2 script applies the
  layout, which it does only when its function `tidepool_refresh()` runs (the key binding;
  DESIGN 3.5 "Refresh", `iterm_tabs.daemon`/`start_refresh`). iTerm2's own scripting
  dictionary has an application command, `invoke API expression`, that runs a registered
  function such as `tidepool_refresh()` (finding 4). This plan asks iTerm2 to run
  `tidepool_refresh()` that way, and falls back to running `tidepool iterm` in-process
  (profiles current, tabs on the next key press) when it cannot. That mechanism is
  unverified from here and is a Mac check (B6, B7).
- **No row of `docs/DESIGN.md` section 2 changes.** D38 is followed as written ("refreshes
  the tidepool window"). Section 1's sentence about what tidepool does is not an operator
  decision and gains restore.
- **It needs nothing new from sandy.** Every sandy command used is in
  `docs/SANDY-CONTRACTS.md` 4.1 and 4.4 and in CLAUDE.md's contract list (D38). No patch to
  `.claude/`, `STEP-LOOP.md` or `.github/`.
- **Existing files used by tests that change, all additively:**
  - `tests/test_docs.py`, as in steps 10 to 21: the Mac-check count `83` becomes `90`,
    `REQUIRED` gains `22.M1` to `22.M7`, the source comment gains `22.Mn: steps/22 section
    6.4`. No assertion is loosened.
  - `tests/fakes/__init__.py` gains `FakeHosts.add_osascript(...)` (6.1); a new fake
    `tests/fakes/fake_osascript.py`. Nothing existing changes behaviour.
  No other existing test, fake or fixture changes. `tests/fixtures/restart/` is reused
  read-only.
- **Two refactors of existing code**, each behaviour-preserving and guarded by the
  existing tests, which must pass unchanged: `cli._iterm`'s body moves into `run_iterm`
  (4.5), and restart's two parallel runners move into `sandycmd` (4.3) so restore shares
  them, as the brief asks.
- **The operator has one outward item after this step** (not a step's to do): sandy's
  consumer registration, rappdw/sandy#662, should list `--restore-sessions --dry-run --json`,
  `--restore-sessions --yes --json` and the `--restore-sessions` row of `cli_flags`.

## Questions for the operator

None blocks the step. Each is planned as recommended and recorded so the operator can
review it.

1. **How the tidepool window is refreshed at the end.**
   - A: run `tidepool iterm` (in-process, with restore's `--config`). Profiles and layout
     become current; **no tab opens** until the operator presses the refresh key. Fully
     provable here; adds no new interface to iTerm2. Mac check (1)'s "their tabs appear"
     then needs a key press.
   - B (recommended): ask iTerm2 to run the script function `tidepool_refresh()` with
     `osascript` and iTerm2's AppleScript command `invoke API expression`, only when iTerm2
     is already running (never launching it). That is exactly the key's refresh: the window
     comes to the front, `tidepool iterm` runs as last recorded, and tabs open for the
     restored sessions. If `osascript` is missing, iTerm2 is not running, or the call fails
     or takes more than 30 s, fall back to A and say to press the refresh key.
   - C: make the iTerm2 script watch the layout file and apply it whenever it changes.
     Changes what every `tidepool iterm` run does (D21's "refresh by key"), larger, and
     touches the script every user loads.
   Recommendation B: it is what D38 says ("refreshes the tidepool window") and what Mac
   check (1) expects, and the fallback keeps it safe where it does not work. Confidence:
   medium (the command is in iTerm2's dictionary at `master`; its behaviour when the script
   is not loaded, and the iTerm2 version that added it, are not known: Mac checks B6, B7).
   Reversing: `tidepool/iterm_refresh.py`, `cli._restore`'s refresh callback, README,
   DESIGN 3.11, checks B6 and B7; nothing else depends on it.

2. **A plan entry tidepool cannot read** (an unknown planned value such as `migrate`, an
   outcome value such as `restored` in a plan, or an entry that is not an object with a
   string `result`).
   - A (recommended): report it as failed and **skip that host** (nothing is run there):
     `--restore-sessions --yes` acts on the whole host, so tidepool cannot leave one session
     out, and it cannot tell the operator what sandy would do to it; the contract says to
     treat it as failed or worse.
   - B: report it as failed and run the host anyway.
   Recommendation A, confidence high. Reversing: one condition in `restore.plan_from_outcome`
   and its tests.

3. **Exit status** (the brief leaves it to the planner, "in line with step 20's"). `0`:
   every contacted host's plan was read, every host that was run reported, and every
   session ended running (`restored`, `taken_over`, `already_running`, or planned
   `already_running` on a host not run), including nothing to do; or the question was
   declined. `1`: a host was skipped (unsupported, no answer, refused, unreadable plan,
   unknown plan value), a run failed on a host, or any session was skipped, failed or
   unknown (in a run, or in the plan of a host not run). `2`: usage or configuration error,
   unknown host, `HOST:NAME`, or no terminal without `--yes`. `130`: Ctrl-C, or end of input
   at the question. A failed window refresh does not change it. Confidence high; reversing is
   `restore.exit_status`, README and DESIGN 3.11.

4. **Not planned, for later:** `tidepool restore` writes no step-21 restart marker for a
   take-over, so an open tab attached to a taken-over session shows "Session ended" (step 19)
   rather than reattaching by itself. Adding markers for `take_over` entries would be a small
   later step; D37 names only `tidepool restart`, so it is the operator's to add.

## 1. Outcome

`tidepool restore (--all | --host H ...) [--yes] [--config PATH]` exists. For each named
host, in parallel, it checks `sandy --print-schema` for `--restore-sessions` with
`--dry-run`, `--json` and `--yes`, then runs `sandy --restore-sessions --dry-run --json`, and
prints one combined plan (per host: restore, take over, already running, skip, failed, with
sandy's reason; hosts that cannot take part with why; hosts with nothing to do as such).
It asks `Restore N sessions? [y/N]` (or not, with `--yes`), then runs `sandy
--restore-sessions --yes --json` on every host that has something to do, in parallel,
prints one line per session from its result, a summary line, and refreshes the tidepool
window once, after every host has finished (question 1). `HOST:NAME` and no selector are
refused with exit 2, nothing run. Restart shares the selectors, support check, envelope
reader, question and parallel runners from `tidepool/sandycmd.py`. README, DESIGN (3.11
new), SANDY-CONTRACTS section 4 and MAC-CHECKS (B1 to B7) describe it.

## 2. Findings

1. **Sandy's contract, re-read at the source.** Fetched (read-only `curl` of
   `raw.githubusercontent.com`) `SPEC_INTROSPECTION.md` at `v2.16.0` and `v2.17.0` and
   `SPECIFICATION.md` at `v2.16.0` and `v2.17.0`. The `--restore-sessions --json` section is
   byte-identical in both (md5 of the section), and so is the `--restore-sessions` row of
   SPECIFICATION section 1. The latest release is `v2.17.0` (`gh api
   repos/rappdw/sandy/releases/latest`). It agrees with `docs/SANDY-CONTRACTS.md` 4.4. Points
   that shape this plan:
   - `--restore-sessions` must be the first argument; `[--dry-run] [--yes] [--json]` follow
     in any order. tidepool sends `--restore-sessions --dry-run --json` and
     `--restore-sessions --yes --json`.
   - Classification is one `docker ps` (no `docker exec`, no tmux, no build): the dry run is
     cheap, so it runs under `config.timeout` like `--print-schema`. The real run builds
     images and starts sessions one at a time: no timeout, ssh keepalives (as restart).
   - Results: each element has `session` (string or `null`), `workspace` (string, `null`
     only for a `failed` record object), `result`, `reason` (printable ASCII; wording not a
     contract). Run values `restored`, `taken_over`, `already_running`, `skipped`,
     `failed`; plan values `restore`, `take_over`, `already_running`, `skip`, plus `failed`
     for an unreadable record or line. An unknown value is failed or worse, in both.
   - Exit with a document: run `0` when every session ended running or nothing to do, `1`
     on any `skipped`/`failed`; dry run `1` only with a `failed` object. No document and
     exit `1`: refused (unknown argument, Docker unreachable, off a terminal without `--yes`),
     nothing changed.
   - A skip in a dry run can only be a workspace that is missing or refused: build failures
     and pending approvals are found in the run (the build pass and the per-session
     approval check come after the plan). So a run may skip a session the plan said to
     restore; the report comes from the run.
   - The record is private to sandy; tidepool never reads it (it only runs the commands).
2. **`sub_options` for `--restore-sessions` in sandy 2.16.0** are `["--dry-run", "--json",
   "--yes"]` (step 20 finding 2; `tests/fixtures/restart/schema-2.16.json` has them). In a
   scratch run, `sandycmd.support_problem(schema-2.16, {"--restore-sessions": ("--dry-run",
   "--json", "--yes")}, "restore")` is `None`, and with `schema-2.15.json` it is `sandy's
   --print-schema has no --restore-sessions command (it is new in sandy 2.16.0)`. So the
   support check needs no change.
3. **`read_envelope(b'{"schema_version":4,"results":[]}\n', "--restore-sessions")`** returns
   `[]` (scratch run): the shared reader works as is.
4. **iTerm2's AppleScript `invoke API expression`.** Downloaded iTerm2's scripting
   dictionary, `iTerm2.sdef`, at `gnachman/iTerm2` `master`: in the "iTerm2 Suite",
   `<command name="invoke API expression" code="Itrmiaex" description="Invokes an
   expression, such as a registered function.">`, direct parameter text ("The expression to
   invoke, such as a function call."), result text ("Function calls' return values are not
   available."). It is an application-level command (beside `launch API script named`). The
   iTerm2 scripting pages (`documentation-scripting.html`, `-fundamentals.html`) do not
   describe it. **Not found:** the class implementing it (`iTermInvokeAPIExpressionCommand`
   is not under that name in the source tree), which iTerm2 version added it, and what it
   does when no script has registered the function. `tidepool_refresh()` takes no arguments
   and needs no session context (`iterm_tabs.daemon`), so an application-level call fits.
   The repository already uses `tell application "iTerm2"` from `osascript`
   (`spikes/iterm-hang/capture.sh`). Everything about the real call is Mac checks B6, B7.
   Dead end: GitHub code search needs authentication; do not spend time on it.
5. **`tidepool iterm` alone does not open tabs** (DESIGN 3.5; `iterm_tabs.refresh` applies
   the layout only inside the script). The key's `tidepool_refresh()` runs `start_refresh(...,
   quick=True)`: the quick phase brings the tidepool window to the front (or opens it from
   the last layout), then the layout's `refresh_argv` runs and the layout is applied. If a
   refresh is already running it is skipped ("a refresh is already running"), which is
   acceptable here.
6. **argparse.** A scratch parser with `--yes`, `--all`, `--host` (append) and a hidden
   positional `names` (`nargs="*"`, `help=argparse.SUPPRESS`) parses `restore --host a b:c`
   to `hosts=['a'], names=['b:c']` and `restore b:c --yes` too, so `HOST:NAME` can be
   refused with tidepool's own message (exit 2) instead of argparse's "unrecognized
   arguments".
7. **`parse_selection`'s messages are restart's.** Its no-selector message names
   `HOST:NAME` and ends `nothing was {command}ed`, which for `restore` would read
   "restoreed". Restore needs its own wording (4.3).
8. **The macOS CI job has a real `/usr/bin/osascript`.** `FakeHosts.env()` puts the fake
   `bin` first but keeps the real `PATH` after it. So every CLI test that can reach the
   refresh must install the fake `osascript` (6.1), or a test on macOS would send an Apple
   Event. The unit tests of the refresh inject `which` and `run`.
9. **Reused code, read in full:** `sandycmd.py` (selection, `run_sandy`,
   `transport_problem`, `stderr_tail`, `read_envelope`, `support_problem`, `ask_yes`),
   `restart.py` (`_probe_all`, `_restart_all` with its two-stage Ctrl-C), `hosts.py`
   (`sandy_argv`, `COMMAND_SSH_OPTIONS`, `GATHER_SSH_OPTIONS`, `PRINT_SCHEMA_ARGS`),
   `gather.py` (`classify`, `Outcome`, `_Tracker`), `cli._iterm` and `cli._restart`,
   `openfile.notify_failure` (how `osascript` is looked up on `PATH` today),
   `tests/fakes` (the `routes` key with `t0`/`t1` records from step 20),
   `tests/test_restart_cli.py` and `tests/test_restart_pty.py` (harnesses to copy),
   `tests/test_docs.py` (Mac-check count 83; `SANDY_OPTIONS` lacks `--restore-sessions`, so
   README writes it only inside `sandy ...` spans, step 20 finding 10).
10. **Not checkable here:** real ssh, sandy, Docker, iTerm2, `osascript` and macOS. All
    behaviour is planned from sandy's spec and iTerm2's dictionary and proved against
    fakes; the Mac checks in 6.4 cover the rest.

## 3. Files

| File | Change |
|---|---|
| `tidepool/restore.py` (new) | `tidepool restore`: plan entries, per-host plan from the dry run, rendering, the run report, exit status, `run_restore` (4.4). |
| `tidepool/iterm_refresh.py` (new) | Ask iTerm2 to run `tidepool_refresh()` with `osascript`; the fallback to `tidepool iterm` (4.6). Does not import `iterm2`. |
| `tidepool/sandycmd.py` | `parse_selection` gains `allow_names` (4.3); new `probe_hosts` and `run_hosts` (moved from `restart.py`, generalised). |
| `tidepool/restart.py` | Uses `sandycmd.probe_hosts` and `sandycmd.run_hosts` instead of its own `_probe_all` / thread loop. Output, order and exit status byte-identical. |
| `tidepool/hosts.py` | `restore_plan_args()`, `restore_run_args()` (4.2). |
| `tidepool/cli.py` | `restore` subcommand and `_restore`; `_iterm`'s body becomes `run_iterm(...)` (4.5), `_iterm` calls it. |
| `tests/fakes/fake_osascript.py` (new), `tests/fakes/__init__.py` | Fake `osascript` and `FakeHosts.add_osascript` (6.1). |
| `tests/fixtures/restore/*.json` (new), `tests/fixtures/README.md` | Recorded documents (6.1) and their table. |
| `tests/test_restore.py` (new) | Pure: entries, plans, rendering, run lines, exit status. |
| `tests/test_restore_cli.py` (new) | The real CLI with fake hosts and fake `osascript`. |
| `tests/test_restore_pty.py` (new) | The question on a pseudo-terminal. |
| `tests/test_iterm_refresh.py` (new) | The refresh decision with injected `which`/`run`. |
| `tests/test_sandycmd.py` | **Not edited.** New selection tests go in `tests/test_restore.py`. |
| `tests/test_docs.py` | Count 83 to 90, `REQUIRED` gains `22.M1`-`22.M7`, comment line. |
| `README.md` | New section "Restore sessions after a reboot" after "Restart sessions" (5.9). |
| `docs/DESIGN.md` | Section 1 sentence (restores, D38); section 3 shape paragraph and code-layout list (`restore`, `restore.py`, `iterm_refresh.py`; `sandycmd` now holds the runners); 3.10's "what `tidepool restore` will share" becomes "shares"; new **3.11 `tidepool restore`**. Section 2 untouched. |
| `docs/SANDY-CONTRACTS.md` | Section 4 intro: "Used since step 22 by `tidepool restore` (DESIGN 3.11): 4.1's `--restore-sessions` row and 4.4", re-read at `v2.17.0` 2026-12-28 unchanged; the registration line names these too. Nothing else changes. |
| `docs/MAC-CHECKS.md` | New section "tidepool restore", checks B1-B7 (6.4), Results rows B1-B7 after R8. |

Nothing is generated (`regenerate: []`). `PLAN.md` and `COUNT.jsonl` are the orchestrator's.

## 4. Interfaces

### 4.1 Command line

```
tidepool restore [--config PATH] [--yes] [--all] [--host H]...
```

Added to `build_parser` after `restart`:

- `help="put sessions back on your hosts after a reboot (sandy --restore-sessions)"`,
  `usage="tidepool restore [--config PATH] [--yes] [--all] [--host H]..."`.
- `add_config_option`; `--yes` (`store_true`, "do not ask before restoring"); `--all`
  (`dest="all_hosts"`, "every configured host"); `--host` (`action="append"`,
  `metavar="H"`, `dest="hosts"`, `default=[]`, "host H (may repeat)"); a hidden positional
  `names` (`nargs="*"`, `help=argparse.SUPPRESS`) only so `HOST:NAME` gets tidepool's message.
- `main` dispatches `restore` to `_restore(args)`.

`_restore(args)`, in this order, before any host is contacted:
1. Load the config (`ConfigError` → `tidepool: MESSAGE`, exit 2).
2. `parse_selection(config, args.all_hosts, args.hosts, args.names, command="restore",
   allow_names=False)`; `SelectionError` → `tidepool: MESSAGE`, exit 2.
3. Not `--yes` and `os.isatty(0)` false → stderr `tidepool: restore: there is no terminal to
   ask on; pass --yes to restore without asking (nothing was run)`, exit 2.
4. `return run_restore(config, selection, yes=args.yes, readline=read_line,
   out=sys.stdout, err=sys.stderr, refresh=lambda: refresh_window(os.environ, sys.stdout,
   sys.stderr, lambda: run_iterm(args.config)))`.

### 4.2 `tidepool/hosts.py`

```python
def restore_plan_args() -> List[str]:   # ["--restore-sessions", "--dry-run", "--json"]
def restore_run_args() -> List[str]:    # ["--restore-sessions", "--yes", "--json"]
```
With a comment: sandy dispatches `--restore-sessions` only as the first argument.

### 4.3 `tidepool/sandycmd.py`

```python
def parse_selection(config, all_hosts, host_opts, names, *, command: str,
                    allow_names: bool = True) -> Selection
```
`allow_names=True` is today's behaviour, byte for byte. With `allow_names=False`:
- no `--all`, no `--host` (names ignored for this test): `SelectionError("restore: say which
  hosts to restore: --all (every configured host) or --host H (it may repeat); nothing was
  restored")`. Write the text per command, not from `{command}ed`: for `allow_names=False`
  the function takes the strings from a small table keyed by `command` (only `"restore"` is
  needed; another value raises `ValueError`, a programming error).
- `--all` with `--host`: the existing message (`restore: --all cannot be combined with
  --host or HOST:NAME`) is acceptable; keep it.
- any `names`: `SelectionError(f"restore: {printable(names[0])}: restore works on whole
  hosts, not single sessions; use --host {printable(alias)} (or --all); nothing was
  restored")`, where `alias` is the text before the first `:` (or the whole word if there
  is none).
- Order of checks for `allow_names=False`: names present (the message above) first, so a
  bare `tidepool restore host-a:web` gets it; then no selector; then `--all` with `--host`;
  then unknown hosts.
- Selection returned: `hosts` in config order, `whole` = those aliases, `names=()`.

Moved from `restart.py` and generalised (restart then calls these):

```python
T = TypeVar("T")

def probe_hosts(hosts: Sequence[Host],
                one: Callable[[Host, gather._Tracker], T],
                on_error: Callable[[Host, Exception], T]) -> Dict[str, T]
```
Runs `one` per host in a `ThreadPoolExecutor(max_workers=len(hosts))` (at least 1), returns
by alias; an exception in `one` becomes `on_error(host, e)`; `KeyboardInterrupt` kills the
tracker's children and re-raises; the executor is shut down with `wait=True` (exactly
`restart._probe_all`'s shape).

```python
class Reporter:
    def say(self, text: str, to_err: bool = False) -> None  # one line, locked, flushed, OSError/ValueError ignored
    def stopped(self) -> bool                                # a Ctrl-C has been pressed

def run_hosts(jobs: Sequence[Callable[[Reporter, gather._Tracker], None]], *,
              out: TextIO, err: TextIO, first: str, second: str) -> bool
```
One thread per job; SIGINT handler counts presses; the main loop polls every 0.05 s, writes
`first` to `err` at the first press, `second` at the second and kills the tracker; restores
the previous handler in `finally`; joins all threads; returns whether any press happened.
This is `restart._restart_all`'s loop with the job body passed in. Restart passes its
existing `FIRST_INTERRUPT`/`SECOND_INTERRUPT` and a job per active plan that does exactly
what `one(plan)` does now (via `reporter.say` / `reporter.stopped()`). Restart's output,
order, markers and exit status do not change; every existing restart test passes unchanged.

### 4.4 `tidepool/restore.py`

```python
RESTORE_SUPPORT = {"--restore-sessions": ("--dry-run", "--json", "--yes")}
PLANNED = {"restore": "restore", "take_over": "take over",
           "already_running": "already running", "skip": "skip", "failed": "failed"}
ENDED_RUNNING = ("restored", "taken_over", "already_running")

@dataclass(frozen=True)
class Entry:
    session: Optional[str]     # None: unknown (null, or not a string)
    workspace: Optional[str]   # None: unknown
    result: Optional[str]      # None: the entry could not be read
    reason: str                # sandy's reason, made printable, or "no reason given"

def read_entries(results: Sequence[Any]) -> List[Entry]
```
An element that is not a dict, or whose `result` is not a string, gives `Entry(None, None,
None, "an entry tidepool cannot read")`. `session`/`workspace` that are not strings are
`None`. `reason` not a string → `"no reason given"`. All text passes through `printable`.

```python
@dataclass(frozen=True)
class HostPlan:
    host: Host
    problem: Optional[str]          # why the host is skipped, or None
    entries: Tuple[Entry, ...]      # the plan as sandy gave it (also when skipped for an unknown value)
    def count(self, planned: str) -> int
    @property
    def runnable(self) -> bool      # problem is None and count("restore") + count("take_over") > 0

def plan_from_outcome(host: Host, outcome: gather.Outcome, timeout: float) -> HostPlan
def probe(host: Host, timeout: float, env: Mapping[str, str], tracker) -> HostPlan
```
`probe`: `--print-schema` with `GATHER_SSH_OPTIONS` and `timeout`; non-zero →
`problem = "did not answer: KIND: MESSAGE"` (from `gather.classify`, as restart);
`support_problem(..., RESTORE_SUPPORT, "restore")` → `"does not support restore: " + it`;
then `restore_plan_args()` with `GATHER_SSH_OPTIONS` and `timeout`, and `plan_from_outcome`.

`plan_from_outcome`, in order:
1. `transport_problem(host, outcome)` (timeout, launch failure, signal, ssh 255/127) →
   `problem = "did not answer: " + that` (for a timeout use `gather.classify`'s
   `no answer within Ns`).
2. `read_envelope(stdout, "--restore-sessions")` raises → `"sandy's plan could not be read:
   MSG"`.
3. No document → `f"sandy refused the plan (exit {code}): {stderr_tail(stderr)}"`.
4. Document with exit not 0 or 1 → `f"sandy's plan exited with status {code}"`.
5. Entries read; any entry with `result is None` or `result not in PLANNED` →
   `problem = f"sandy's plan has a value tidepool does not know; nothing is run on
   {alias}"` (question 2), entries kept for display.
6. Else no problem.

```python
def render_plan(plans: Sequence[HostPlan]) -> str
def run_report(host: Host, outcome: gather.Outcome) -> "HostReport"

@dataclass(frozen=True)
class HostReport:
    lines: Tuple[str, ...]          # each without trailing newline, already printable
    failed_host: bool               # no per-session results could be read
    counts: Mapping[str, int]       # restored, taken_over, already_running, skipped, failed

def exit_status(plans: Sequence[HostPlan], reports: Mapping[str, HostReport]) -> int
def run_restore(config: Config, selection: Selection, *, yes: bool,
                readline: Callable[[], Optional[str]], out: TextIO, err: TextIO,
                refresh: Callable[[], None], env: Optional[Mapping[str, str]] = None) -> int
```

`run_restore`:
1. `plans = probe_hosts(selection.hosts, probe..., on_error=lambda h, e:
   HostPlan(h, "did not answer: launch-failed: " + (str(e) or type(e).__name__), ()))`,
   in `selection.hosts` order.
2. Write `render_plan(plans)` to `out`.
3. `total = sum(p.count("restore") + p.count("take_over") for p in plans if p.runnable)`.
   `total == 0` → `Nothing to restore.`, return `exit_status(plans, {})`.
4. Write the warning (4.7). `--yes` → `Restoring N sessions (--yes).`; else
   `ask_yes("Restore N sessions? [y/N] ", readline, out)`: `None` → stderr `tidepool:
   restore: cancelled; nothing was restored`, 130; false → `Nothing was restored.`, 0.
5. `run_hosts` with one job per runnable plan: `say(f"{alias}: restoring {N}...")`
   unless stopped (stopped before start → `say(f"{alias}: not restored: interrupted")`,
   and the report is a failed host); `run_sandy(host, restore_run_args(),
   COMMAND_SSH_OPTIONS, env, tracker)` (no timeout); `run_report`; say each line. Any
   exception in the job → a failed-host report with `f"{alias}: failed: {e}; check tidepool
   list"`.
6. Summary line (4.7) after all jobs.
7. Interrupted → stderr `tidepool: restore: interrupted; the tidepool window was not
   refreshed (press the refresh key)`, return 130 (no refresh).
8. Else `refresh()` exactly once (also when every run failed: something may have started),
   then return `exit_status(plans, reports)`. Exceptions from `refresh` other than
   `KeyboardInterrupt` are caught and reported as `tidepool: restore: could not refresh the
   tidepool window: E`; the exit status is unchanged.

### 4.5 `tidepool/cli.py`: `run_iterm`

```python
def run_iterm(config_arg: Optional[str], *, display_name: Optional[str] = None,
              profiles_dir: Optional[str] = None, state_dir: Optional[str] = None,
              tidepool_command_text: Optional[str] = None) -> int
```
The body of today's `_iterm`, reading these parameters instead of `args.*`. `_iterm(args)`
becomes `return run_iterm(args.config, display_name=args.display_name,
profiles_dir=args.profiles_dir, state_dir=args.state_dir,
tidepool_command_text=args.tidepool_command)`. Every existing iterm test passes unchanged.

### 4.6 `tidepool/iterm_refresh.py`

```python
OSASCRIPT = "osascript"
ASK_TIMEOUT = 30.0
SCRIPT = (
    'if application "iTerm2" is running then',
    'tell application "iTerm2" to invoke API expression "tidepool_refresh()"',
    'return "sent"',
    'end if',
    'return "not running"',
)

def ask_argv(osascript: str) -> List[str]   # [osascript, "-e", line1, "-e", line2, ...]

def ask_iterm(env: Mapping[str, str], *, which=shutil.which, run=subprocess.run,
              timeout: float = ASK_TIMEOUT) -> Tuple[str, str]
```
Returns `("sent", "")`, `("not-running", "")` or `("failed", WHY)`. `osascript` is looked up
with `which(OSASCRIPT, path=env.get("PATH", ""))` (as `openfile.notify_failure`); none →
`("failed", "osascript was not found")`. Run with `stdin=DEVNULL`, captured output, `env`,
`timeout`. Timeout → `("failed", "osascript did not finish within 30 seconds")`; `OSError` →
`("failed", strerror)`; exit not 0 → `("failed", f"osascript exited with status {rc}: " +
stderr_tail(stderr))`; stdout stripped `sent` / `not running` → those; anything else →
`("failed", "osascript said " + printable(first 80 chars))`.

```python
def refresh_window(env, out: TextIO, err: TextIO, run_iterm: Callable[[], int], *,
                   ask=ask_iterm) -> None
```
- `sent` → `out`: `Asked iTerm2 to refresh the tidepool window; tabs for restored sessions
  open in a few seconds (Scripts > Manage > Console shows the refresh).` Nothing else runs.
- `not-running` → `err`: `tidepool: restore: iTerm2 is not running; updating the profiles
  with tidepool iterm instead`; then `run_iterm()`; then `err`: `tidepool: restore: open
  iTerm2 and press the refresh key to open tabs for the restored sessions`.
- `failed` → `err`: `tidepool: restore: could not ask iTerm2 to refresh (WHY); running
  tidepool iterm instead`; `run_iterm()`; then the same "press the refresh key" line
  (wording: `tidepool: restore: press the refresh key to open tabs for the restored
  sessions`).
- `run_iterm()` returning neither 0 nor 1 adds `tidepool: restore: tidepool iterm exited
  with status N`.

### 4.7 Output

Plan (stdout), one block per host in config order:

```
Restore plan (sandy --restore-sessions --dry-run --json on each host):
host-a: 3 to restore (start 2, take over 1):
  failed: the record (unreadable record line 3)
  restore: web-1a2b3c4d /home/user/dev/web (restore)
  take over: api-5e6f7a8b /home/user/dev/api (take over)
  already running: docs-2c3d4e5f /home/user/dev/docs (already running)
  skip: old-3a4b5c6d /home/user/dev/old (workspace missing)
host-b: nothing to restore
host-c: skipped: does not support restore: sandy's --print-schema has no --restore-sessions command (it is new in sandy 2.16.0)
```
- Runnable host: `ALIAS: N to restore (start S, take over T):`. Not runnable, no problem,
  with entries: `ALIAS: nothing to restore:`; with none: `ALIAS: nothing to restore`.
- Entry: `  ACTION: WHO (REASON)`; ACTION is `PLANNED[result]`, or `failed (unknown plan
  "X")` for an unknown value, or `failed` for an unreadable entry; WHO is `SESSION
  WORKSPACE` when both are known, the one that is known otherwise, and `the record` when
  neither is. Every line through `printable`.
- Skipped-host header: `ALIAS: skipped: PROBLEM` with no entries after it, except for the
  unknown-value problem, whose header ends in `:` and is followed by the entries.

Warning (stdout, after the plan, only when `total > 0`): `Restoring starts each recorded
session again with the agents it was started with. A take-over stops a container that has
no supervisor and starts it again: anything outside its workspace and agent home (/tmp,
running processes, unsaved buffers) is lost, and tidepool does not check whether an agent
is busy. Approvals are never answered: a session waiting for one is skipped.`

Question: `Restore N sessions? [y/N] ` (`1 session`). `--yes`: `Restoring N sessions
(--yes).`

Run lines (stdout, each host's lines together when its command ends):
- start: `ALIAS: restoring N sessions...`
- per result: `ALIAS: LABEL: TEXT`, LABEL = session, else workspace, else `the record`
  (example `host-a: web-1a2b3c4d: restored (restored)`):
  `restored (REASON)`, `taken over (REASON)`, `already running (REASON)`, `skipped
  (REASON)`, `failed (REASON); check tidepool list`; a planned value or other unknown
  value → `failed: sandy reported the unknown result "X" (REASON); check tidepool list`;
  unreadable entry → `failed: an entry tidepool cannot read; check tidepool list`.
- `results: []` → `ALIAS: sandy found nothing to restore`.
- host failures (`failed_host`): transport → `ALIAS: PROBLEM; sessions may have been
  restored or taken over: check tidepool list`; unreadable document → `ALIAS: sandy's result
  could not be read (MSG; exit N); check tidepool list`; no document, exit 1 → `ALIAS: sandy
  refused the restore (exit 1), nothing was started or stopped: TAIL`; no document,
  other → `ALIAS: the restore printed no result (exit N): TAIL; check tidepool list`.

Summary (stdout): `Restore finished: R restored, T taken over, A already running, S
skipped, F failed.`, then, when any host report is `failed_host`, `H host(s) did not
report; see above.` (`1 host did not report; see above.`).

Interrupts (stderr): first `tidepool: restore: interrupted; waiting for the restore running
on each host to finish (Ctrl-C again to stop waiting: a session being taken over may then be
left stopped)`; second `tidepool: restore: stopped waiting; a session that was being started
or taken over may be left stopped: check tidepool list`.

### 4.8 Exit status (DESIGN 3.11)

As question 3: `0`, `1`, `2`, `130`. `exit_status` returns 1 when any plan has a problem;
or a host not run (no problem) has a planned `skip` or `failed` entry; or any report is
`failed_host` or has `skipped`/`failed` counts > 0 (unknown and unreadable count as
failed); else 0.

## 5. Behaviour and edge cases

1. **Nothing is run before the checks of 4.1**: no selector, `HOST:NAME`, `--all` with
   `--host`, unknown host, no terminal without `--yes` all exit 2 with an empty fake log.
2. **The plan is never read as an outcome, nor the outcome as a plan.** `PLANNED` holds
   only plan values (plus `failed`); the run reader knows only `ENDED_RUNNING`, `skipped`,
   `failed`. `restored` in a plan and `restore` in a run are unknown values.
3. **Exit 1 with a document is per-session.** In the run, the document decides; the exit
   status is only used when there is no document. Do not mark a host failed for exit 1.
4. **"Nothing to do"** is a plan with no `restore` and no `take_over`. That host is listed
   and not run again (no `--restore-sessions --yes` call). Its `skip`/`failed` entries still
   make the exit status 1.
5. **One host's failure never stops the rest**, in either phase: each probe and each run is
   its own thread; exceptions are caught per host.
6. **The refresh runs once, after `run_hosts` has joined every thread**, only when phase 2
   ran and was not interrupted. Declined, cancelled, nothing to restore: no refresh.
7. **Never launch iTerm2.** The AppleScript tests `application "iTerm2" is running` before
   the `tell`; do not use a bare `tell application "iTerm2"` (that would launch it).
8. **No shell strings from data.** Every remote command is built with `sandy_argv` from
   fixed arguments; restore passes no workspace or name to sandy. The AppleScript is fixed
   text; nothing from sandy or the config goes into it.
9. **README "Restore sessions after a reboot"** says: what it is for (after a reboot, or
   after `sandy --stop-all` on a host); the usage; that it works on whole hosts
   (`HOST:NAME` is refused); what restore, take over, already running and skip mean; that a
   take-over is a stop and loses what lives outside the workspace and agent home, with no
   busy check; that approvals are never answered (a session waiting for one is skipped; run
   `tidepool start` for it to answer on a terminal); that the record of stopped sessions is
   sandy's; that at the end iTerm2 is asked to refresh the tidepool window (it comes to the
   front, and tabs open for the restored sessions), or, when iTerm2 is not running or cannot
   be asked, `tidepool iterm` runs and you press the refresh key; that macOS may ask once
   whether your terminal may control iTerm2 (allow it); that a tab attached to a
   taken-over session shows "Session ended" (Enter reattaches); the exit table; Ctrl-C.
   Sandy's options appear only inside `sandy ...` spans (finding 9). Fenced `sh` examples:
   `tidepool restore --host host-a`, `tidepool restore --all --yes`.
10. **DESIGN 3.11** records: the synopsis; selector rules and their order; the two phases,
    their commands, ssh options and timeouts; the plan and run vocabularies and the unknown
    rule; the plan format; the question; nothing-to-do; the report lines; the refresh
    (AppleScript text, the 30 s bound, fallback, never launching iTerm2, finding 4's
    unknowns); Ctrl-C; the exit table.

## 6. Tests

### 6.1 Fakes and fixtures

**`tests/fakes/fake_osascript.py`** (new; standard library, 3.9 syntax). Reads its scenario
from `$FAKE_HOSTS/_osascript.json` (`{"stdout": "sent\n", "exit": 0, "sleep": 0}`), logs
`{"role": "osascript", "argv": sys.argv[1:], "t0": time.time()}` to `$FAKE_LOG`, sleeps,
writes stdout, exits. **`FakeHosts.add_osascript(stdout="sent\n", exit=0, sleep=0)`** writes
`bin/osascript` (a `/bin/sh` wrapper like `_wrapper`) and the scenario. Additive.

**Fixtures** `tests/fixtures/restore/`, one line each, placeholders only, spec-derived from
sandy `v2.16.0` (identical at `v2.17.0`), recorded in `tests/fixtures/README.md` under
`## restore/`:

| File | Content |
|---|---|
| `schema-no-yes.json`, `schema-no-dry-run.json`, `schema-no-json.json` | As `restart/schema-2.16.json` with `--restore-sessions` lacking that one sub-option. |
| `plan-mixed.json` | Dry run: `failed` record object (`unreadable record line 3`, nulls), `restore` web, `take_over` api, `already_running` docs, `skip` old (`workspace missing`). |
| `plan-two.json` | `restore` web, `restore` api. |
| `plan-empty.json` | `results: []`. |
| `plan-already.json` | One `already_running`. |
| `plan-skip-only.json` | One `skip`. |
| `plan-outcome-value.json` | One `restored` (an outcome value in a plan). |
| `plan-unknown.json` | `restore` web and one `migrate`. |
| `plan-bad-entry.json` | `results: [42]`. |
| `run-mixed.json` | Run: the `failed` record object, `restored` web, `taken_over` api, `already_running` docs, `skipped` old. |
| `run-two.json` | `restored` web, `restored` api. |
| `run-skipped.json` | `restored` web, `skipped` api (`approval pending: dockerfile`). |
| `run-planned-value.json` | One `restore` (a plan value in a run). |
| `run-unknown.json` | One `resurrected`. |
| `run-empty.json` | `results: []`. |

`restart/schema-2.16.json`, `schema-2.15.json`, `schema-label-new-no-subopts.json`,
`schema-v5.json` and `state-host-a.json` are reused unchanged (the last for the fallback
`tidepool iterm`'s `--print-state`).

Routes (step 20's `routes` key): `["--print-schema"]`, `["--restore-sessions", "--dry-run"]`,
`["--restore-sessions", "--yes"]`, `["--print-state"]`. CLI tests run `python -m tidepool
restore --config CONF` with `fh.env(TZ="UTC")`, `cwd` the repository, `timeout=60`, and
**`Base.setUp` always calls `fh.add_osascript()`** (finding 8).

### 6.2 Acceptance criteria and their proofs

All proofs run the real tidepool code. "Fake" means fake ssh, sandy and osascript
executables (`tests/fakes`); nothing real is touched.

| # | Criterion (brief, or added) | Tests | Against |
|---|---|---|---|
| A1 | No selector: exit 2, message names `--all` and `--host H`, nothing run | `test_restore_cli.UsageTest.test_no_selector_runs_nothing` (log `[]`, message text); `test_restore.SelectionTest.test_none_is_an_error` | fake, pure |
| A2 | `HOST:NAME`: exit 2, nothing run (also with `--host`, and alone) | `UsageTest.test_host_name_refused`, `test_host_name_with_host_refused` (log `[]`, "whole hosts" text, `--host host-a` suggested); `SelectionTest.test_names_refused_first` | fake, pure |
| A3 | (added) Unknown host, `--all` with `--host`, no terminal without `--yes`: exit 2, nothing run; restart's selection messages unchanged | `UsageTest.test_unknown_host`, `test_all_exclusive`, `test_no_terminal_without_yes`; existing `test_sandycmd.SelectionTest` unchanged | fake, pure |
| A4 | Support: `--restore-sessions` entry lacking `--dry-run`, `--json` or `--yes`, no entry, no `sub_options`, schema 5: host reported and skipped, others go on | `test_restore.ProbeTest.test_each_missing_piece` (the three new fixtures plus `schema-2.15`, `label-new-no-subopts`, `v5`); `RunTest.test_unsupported_host_skipped_others_go_on` (host-a `schema-no-yes`: no dry run on host-a; host-b restored; exit 1) | pure, fake |
| A5 | Dry run per host, `--restore-sessions` first; exact argv | `RunTest.test_plan_argv_exact` (remote: `["-n","-T","-o","BatchMode=yes","host-a","~/.local/bin/sandy --restore-sessions --dry-run --json"]`); `test_local_host_runs_sandy_directly` | fake |
| A6 | Combined plan shows restore, take over, already running, skip with reason, and `failed` objects; exact text | `test_restore.PlanTest.test_render_plan_exact` (4.7's example); `RunTest.test_plan_printed_before_question` | pure, fake |
| A7 | `[y/N]`; anything but `y`/`yes` runs nothing more; EOF 130; `--yes` skips it | `test_restore_pty.QuestionTest.test_no_runs_nothing`, `test_enter_runs_nothing`, `test_other_text_runs_nothing`, `test_eof_cancels_130`, `test_yes_restores` (ran: schema, dry run, then `--yes`); `RunTest.test_yes_without_terminal_runs` | pty, fake |
| A8 | A plan's values are never read as outcomes; unknown planned or outcome values are failed | `test_restore.PlanTest.test_outcome_value_in_plan_skips_host`, `test_unknown_plan_value_skips_host`, `test_bad_entry_skips_host`; `ReportTest.test_planned_value_in_run_is_failed`, `test_unknown_outcome_is_failed`; `RunTest.test_unknown_plan_value_host_not_run` (no `--yes` call on that host, exit 1) | pure, fake |
| A9 | Run on hosts in parallel, `--restore-sessions --yes --json`, exact argv | `RunTest.test_run_argv_exact` (`COMMAND_SSH_OPTIONS` then `~/.local/bin/sandy --restore-sessions --yes --json`); `test_hosts_run_in_parallel` (run routes sleep 0.5 s; `max(t0) < min(t1)` across host-a and host-b) | fake |
| A10 | One report line per session with reason, for each result | `test_restore.ReportTest.test_each_result_line` (exact lines for `run-mixed`); `RunTest.test_report_lines` | pure, fake |
| A11 | Exit 1 with a document is per-session, not a host failure; no document is a refusal with stderr tail | `ReportTest.test_exit_1_with_document_is_per_session` (`run-skipped` served with exit 1: two session lines, `failed_host` false); `test_no_document_exit_1_is_refusal` (stderr tail shown); `test_transport_problem`; `RunTest.test_refused_host_others_go_on` | pure, fake |
| A12 | One host's failure never stops the rest | `RunTest.test_one_host_fails_other_restored` (host-a run route exit 255, host-b `run-two`: host-b lines present, exit 1); `test_probe_exception_other_goes_on` (in-process `run_restore` with a `probe` that raises for one host) | fake |
| A13 | A host whose plan has nothing to do is reported and not run again | `RunTest.test_nothing_to_do_not_run` (host-a `plan-empty`, host-b `plan-already`, host-c `plan-two`: only host-c gets `--yes`); `test_all_nothing_to_do` (`Nothing to restore.`, no `--yes`, no osascript, exit 0); `test_skip_only_exit_1` | fake |
| A14 | The window is refreshed once at the end, after every host has finished | `RunTest.test_refresh_once_after_all_hosts` (run routes sleep 0.3 s and 0.8 s; exactly one osascript record, its `t0` ≥ both run end `t1`s; argv equals `ask_argv`); `test_no_refresh_when_declined` (pty: `n` → no osascript record); `test_no_refresh_when_interrupted` | fake |
| A15 | (added, question 1) Fallback: iTerm2 not running or osascript failing → `tidepool iterm` runs in-process and profiles are written under the test HOME; "press the refresh key" | `RunTest.test_fallback_when_not_running` (osascript prints `not running`: `--print-state` called on host-a after the run, `HOME/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json` holds host-a's profiles, stderr line); `test_fallback_when_osascript_fails` (exit 1); `test_iterm_refresh.AskTest` (each outcome with injected `which`/`run`, including timeout, OSError, no osascript, odd stdout); `RefreshWindowTest` (which lines, `run_iterm` called once or not at all) | fake, pure |
| A16 | Exit status as 4.8 | `test_restore.ExitStatusTest` (every row); the CLI tests assert statuses | pure, fake |
| A17 | (added) Ctrl-C: in the probes kills and runs nothing (130); in the run waits, no refresh, 130; second kills | `RunTest.test_ctrl_c_while_planning`, `test_ctrl_c_waits_then_stops`, `test_second_ctrl_c_kills` (as restart's A20/A21: `start_new_session=True`, SIGINT to tidepool's pid only, bounded waits, group killed in cleanup) | fake |
| A18 | (added) Restart is unchanged by the shared runners | every existing `tests.test_restart*` test, unedited | fake |
| A19 | (added) `tidepool iterm` unchanged by `run_iterm` | every existing `tests.test_iterm*` test, unedited | fake |
| A20 | Existing tests pass unchanged except `test_docs` as named; docs parse | the gate; `test_docs` (count 90, `REQUIRED`) | real gate |

### 6.3 What is faked

Every host, and `osascript`. The fakes return what sandy's spec and iTerm2's dictionary
say; whether the real ones behave so is Mac checks B2 to B7.

### 6.4 Mac checks (`docs/MAC-CHECKS.md`, section "tidepool restore")

Intro: B2-B4 stop and start sessions on a host; use scratch sessions (`tidepool start
--no-group -- ALIAS SCRATCH`), and stop them afterwards with `sandy --stop --workspace
SCRATCH` on the host.

- **B1. Refusals** (`22.M1`). `tidepool restore; echo $?` and `tidepool restore ALIAS:NAME;
  echo $?`. Expect the "say which hosts" line naming `--all` and `--host H`, then `2`; the
  "whole hosts" line suggesting `--host ALIAS`, then `2`. Nothing happens on any host.
- **B2. After stop-all, declined** (`22.M2`). On the host `sandy --stop-all --yes`; then
  `tidepool restore --host ALIAS`, answer `n`. Expect `Restore plan ...`, `ALIAS: N to
  restore (start N, take over 0):`, a `restore:` line per scratch session, the warning,
  `Restore N sessions? [y/N]`, `Nothing was restored.`, exit 0; `tidepool list` shows them
  still stopped.
- **B3. Restore and tabs appear** (`22.M3`). Same, answer `y`, with iTerm2 running and the
  tidepool window open. Expect `ALIAS: restoring N sessions...`, `restored (...)` per session,
  `Restore finished: N restored, ...`, `Asked iTerm2 to refresh ...`, exit 0; the tidepool
  window comes to the front and has a tab per restored session within about 15 seconds;
  `tidepool list` shows them.
- **B4. After a host reboot: take-overs** (`22.M4`). Reboot the host (or restart its
  Docker) with scratch sessions running; then `tidepool restore --host ALIAS`. Expect `take
  over:` lines; `y` gives `taken over (...)`, and the sessions attach.
- **B5. An older sandy** (`22.M5`). `tidepool restore --host OLD --yes; echo $?` on a host
  older than 2.16.0. Expect `OLD: skipped: does not support restore: ...`, `Nothing to
  restore.`, `1`. If none, `n/a`.
- **B6. iTerm2 not running** (`22.M6`). Quit iTerm2; in Terminal.app, after B2's
  `sandy --stop-all --yes`, run `tidepool restore --host ALIAS --yes`. Expect `iTerm2 is not
  running; updating the profiles ...`, `wrote N profiles ...`, the "open iTerm2 and press
  the refresh key" line, and **iTerm2 is not launched**. Open iTerm2 and press the key: the
  tabs appear.
- **B7. The script not loaded** (`22.M7`). With iTerm2 running but the tidepool script
  stopped (Scripts > Manage, or before it is started), run a restore that restores one
  session. Record exactly what happens: the osascript line (`could not ask iTerm2 ...` and
  its reason, or `Asked iTerm2 ...`), any iTerm2 alert, and how long it took. Expected:
  the fallback runs within 30 seconds; if instead `Asked iTerm2 ...` is printed and no tab
  appears, report it (the plan's question 1 then needs revisiting).

## 7. Verification

1. `make check` (timeout 600000 ms; one suite at a time). Expect `OK` and more than 1266
   tests.
2. Focused: `python3 -m unittest tests.test_restore tests.test_restore_cli
   tests.test_restore_pty tests.test_iterm_refresh tests.test_sandycmd tests.test_restart
   tests.test_restart_cli tests.test_restart_pty tests.test_restart_marker
   tests.test_iterm_cli tests.test_docs -v`.
3. `python3 -m tidepool restore --help` shows 4.1's usage and no `HOST:NAME`.
4. `git diff --stat build` touches only section 3's files; `git diff build --
   tests/test_docs.py tests/fakes/__init__.py` shows only the additive changes named at the
   top; no existing `tests/test_*.py` other than `test_docs.py` changed; `docs/DESIGN.md`
   section 2 unchanged (no diff line between `## 2.` and `## 3.`).
5. `grep -n "osascript" tests/test_restore_cli.py` shows `add_osascript` in `setUp`
   (finding 8).
6. Mutations worth trying (each should fail a named test):
   - accept `--restore-sessions` without `--yes` in `sub_options` (A4);
   - put `--dry-run` before `--restore-sessions` (A5);
   - add `restored` to `PLANNED`, or `restore` to the run's known values (A8);
   - run a host whose plan has an unknown value (A8), or one with nothing to do (A13);
   - treat exit 1 with a document as a host failure (A11);
   - run hosts one after another (A9);
   - refresh inside each host's job, or before `run_hosts` returns (A14);
   - refresh after a decline or an interrupt (A14, A17);
   - drop the `is running` guard from `SCRIPT` (`test_iterm_refresh.AskTest.test_script_never_launches`: asserts the exact argv);
   - skip the fallback when osascript says `not running` (A15);
   - let `allow_names=False` accept `HOST:NAME` (A2);
   - count `skip` on a host not run as ok (A16).
7. No process is left: the signal tests clean up their groups.

## 8. Deviations

- **The refresh** (question 1): the brief says "the refresh `tidepool iterm` performs";
  this plan asks iTerm2 to run the key's refresh (which runs `tidepool iterm` itself) and
  falls back to `tidepool iterm` alone, because `tidepool iterm` by itself opens no tab
  (finding 5).
- **The question** reads `Restore N sessions? [y/N]` (`1 session`); the brief says only
  "a `[y/N]` question".
- **Exit statuses** (question 3), the unknown-value rule (question 2) and the two-stage
  Ctrl-C are this plan's proposals.
- **Restart's runners move to `sandycmd`** (behaviour unchanged): the brief asks for shared
  code.
- **`tests/fakes/__init__.py` and a new fake** are added, additively.

## 9. Out of scope

- Restart markers for take-overs (question 4).
- Preparing a planned reboot, a busy check, notices to agents (tidepool#55).
- Restoring single sessions; `--group G`.
- An iTerm2 key or menu item for restore.
- Reading sandy's record of stopped sessions (never: it is sandy's).
- Updating rappdw/sandy#662 (the operator's).

## Operator answers (2026-12-28)

1. **How the tidepool window is refreshed at the end:** B, as recommended. When iTerm2 is
   already running, ask it to run `tidepool_refresh()` with `osascript` and
   `invoke API expression` (never launching iTerm2); fall back to running `tidepool iterm`
   and telling the operator to press the refresh key when `osascript` is missing, iTerm2 is
   not running, or the call fails or takes more than 30 s.
2. The other planned choices stand as written: an unrecognised plan value fails and skips
   that host; exit status 0/1/2/130 as planned; restore writes no restart marker for a
   take-over (left for a possible later step).

## Implementer notes (2026-12-28)

1. `tests/test_iterm_refresh.py` already existed and is unchanged. The new refresh tests are in
   `tests/test_iterm_ask.py`: read this plan's `test_iterm_refresh.AskTest` as
   `test_iterm_ask.AskTest`.
2. Section 4.7's sample count is corrected: its entries hold one `restore` and one `take over`,
   and the code follows the stated rule (`2 to restore (start 1, take over 1)`).
3. Small additions: `HostPlan.to_run`; a `to_err` flag on `Reporter.say`; one more sentence in
   the README introduction; extra tests (`--help`, an exception during a run, Ctrl-C before a
   host starts, a failing window refresh).
