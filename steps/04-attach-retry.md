# Step 04: Attach wrapper with retry loop

Planned 2026-12-08 against `build` at `7c9b3fb` (branch `step-04-attach-retry`).
The step can be planned as briefed. No rule of `CLAUDE.md` or convention of `PLAN.md`
is relaxed, and section 2 of `docs/DESIGN.md` is not changed.

- **Open question 6 is still open** (whether `attach` warns before displacing a
  client). As the brief says, this plan has **no warning of `attach`'s own**: it never
  queries `--print-state`. The only D24 warning in this step is the placeholder's,
  built from the count given on the command line (D26, in the brief).
- The planner has **already written** `docs/DESIGN.md` §3.3 (`tidepool attach`: its
  command line, what it runs, the retry policy, exit statuses) and extended the §3
  "attach" bullet. The implementer codes to §3.3; any disagreement found while coding
  is fixed in both places and explained in the step report.

## 1. Outcome

`tidepool attach [--config PATH] [--placeholder [--started-at TIME]
[--attached-clients N]] [--] HOST WORKSPACE` looks `HOST` up in `tidepool.conf`, then
runs `sandy --attach --workspace WORKSPACE` on that host: over
`ssh -t -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=15` for a
remote host, directly for the local host (D27), sandy always by full path through the
shared `tidepool.hosts.sandy_argv`. A pure decision function maps each attempt's exit
status to stop / gone / retry exactly as `docs/SANDY-CONTRACTS.md` §2 says; the loop
around it waits 1, 2, 4, 8, then 15 s between consecutive failures, tells the user on
stderr that it is reconnecting, and exits cleanly on Ctrl-C while waiting. With
`--placeholder` it first prints host, workspace, start time (local) and attached
clients (with the D24 warning) from its own arguments, and connects only on Enter.
New module `tidepool/attach.py`; `cli.py` gains the subcommand; the README documents
it.

## 2. Findings

### What was read

- `CLAUDE.md`, `PLAN.md` (conventions; briefs 04 and 06), `docs/DESIGN.md`,
  `docs/SANDY-CONTRACTS.md`, `steps/01..03`, and the code at `7c9b3fb`: all of
  `tidepool/`, `tests/`, `tests/fakes/`, `tests/fixtures/README.md`, `Makefile`,
  `.github/workflows/check.yml` (ubuntu-24.04 at 3.9 and 3.x; macos-15 at 3.9).
- Step 04 depends on step 01 only in PLAN.md, but step 03 left what it needs:
  `tidepool/hosts.py` has `Host(alias, local, sandy)`, `remote_command`,
  `local_sandy_path`, and `sandy_argv(host, args, *, ssh_options, env)`; its docstring
  says it is shared with step 04, and `tests/test_hosts.py::test_step_04_attach_shape`
  already pins `sandy_argv(Host("h"), ["--attach", "--workspace", "/w/a b"],
  ssh_options=("-t",))` → `["ssh", "-t", "h", "~/.local/bin/sandy --attach
  --workspace '/w/a b'"]`. That test stays as it is (it passes options explicitly).
  `Config.host(alias)` exists "for step 04". `load_config`/`config_path` give the same
  config resolution as `list`.
- `cli.main` today always calls `_list`; `KeyboardInterrupt` → `tidepool: interrupted`
  on stderr, 130. It must dispatch on `args.command` now.
- `listing.py` has private `_printable`, `_clients`, `_started` (local time,
  `%Y-%m-%d %H:%M`, `unknown` for null/unparseable) and the public `LEGEND` and
  `ATTACHED_MARK`. No test imports the private names (checked with grep), so they can
  be made public for reuse by the placeholder.
- `tests/fakes/fake_host.py`: the fake `ssh` takes `args[-2]` as alias and `args[-1]`
  as command, so extra `-t`/`-o` options before the alias already work. It has a
  `scripted` mode (fixed exit/stdout/stderr/sleep/signal) and an `exec` mode (runs the
  remote command with `/bin/sh -c` in a fake home, where a fake `sandy` logs its
  argv). It has **no way to give a different result per invocation**: this step adds
  one (section 6.1).

### sandy's attach contract (sandy `SPECIFICATION.md` on `main`, fetched 2026-12-08)

- The `--attach` row, verbatim: "Attach an interactive client (last attach wins; a
  second one displaces the first). Exit `0` the session ended while attached; `3`
  clean detach, session still running; `4` no such session". Matches
  `docs/SANDY-CONTRACTS.md` §2; nothing to record as a difference.
- **What a displaced client gets is not stated.** The spec's bounded-probe table has
  "`--attach` post-detach probe | 5 s | `3` (the session still exists), with a
  warning": after tmux's client returns, sandy probes whether the session still
  exists and returns `3` if it does. A client displaced by another attach is
  detached by tmux the same way, so it should get `3`, and tidepool then **stops**.
  This matters: if a displaced client got a retryable status, two retrying clients
  would steal the session from each other forever. It cannot be checked here; it is
  Mac check 3 (section 7). If Dan sees tidepool reconnect after being displaced, that
  is a question for sandy (D2) brought to the operator, not something to work around.
- Terminal restore (sandy #493): sandy writes mouse/paste-mode reset sequences when
  its attach client returns. It cannot do so when ssh itself is killed; tidepool's own
  termios restore (section 5.6) covers the tty modes ssh leaves behind.
- Whether `--attach` needs a TTY is not stated in the spec; the contracts doc says it
  does, hence `ssh -t`. tidepool does not check `isatty` itself (section 5.9).

### ssh_config(5) (man.openbsd.org, read 2026-12-08)

- `ServerAliveInterval`: after that many seconds without data, ssh "will send a
  message through the encrypted channel to request a response from the server"; default
  0 (off). `ServerAliveCountMax` (default 3): "If this threshold is reached while
  server alive messages are being sent, ssh will disconnect from the server,
  terminating the session." So 15 × 3 ends a dead connection in about 45 s, ssh exiting
  255 (ssh(1): "255 if an error occurred"). **Without these, a network drop can leave
  ssh hanging for a long time, and the retry loop would never run**; `TCPKeepAlive`
  (default on) relies on the OS's much longer TCP timers. CLAUDE.md's "keeps
  reattaching across network drops" and the contracts doc's "SSH keepalives plus
  retry" both need them.
- `ConnectTimeout`: "the timeout (in seconds) used when connecting to the SSH server,
  instead of using the default system TCP timeout", covering the handshake too. 15 s
  keeps a reconnect attempt against an unreachable host from hanging on the system TCP
  timeout. (Step 03 avoided it only because it raced gather's own timeout; attach has
  no such timer.)
- Precedence: "command-line options" come first and "the first obtained value will be
  used", so these `-o` values override `~/.ssh/config`. Stated in the README.
- `BatchMode` is **not** used for attach: it has a terminal, so a passphrase or
  host-key prompt is legitimate and should be shown.
- `--` before the destination is still not used (step 03 finding: not in ssh(1)); the
  alias comes from the validated config, which rejects a leading `-`.

### Python behaviour checked here (Python 3.13; only 3.9 features planned)

Scratch script, 2026-12-08:

- A child started by `subprocess` while the parent has Python's default SIGINT handler
  does **not** inherit an ignored SIGINT (`/proc/self/status` of the child: `SigIgn`
  only bits for signals 32/33, `SigCgt` none for SIGINT): a caught signal is reset to
  default on exec. **Dead end:** setting SIGINT to `SIG_IGN` in the parent around the
  child (the `os.system` approach) would be inherited by a local `sandy` (bash),
  which then could not be interrupted. Instead, keep Python's handler and swallow
  `KeyboardInterrupt` around `proc.wait()`, waiting again: checked, a SIGINT during
  `wait()` raised once, the second `wait()` returned the child's real status (3).
- **Dead end:** `subprocess.run`/`Popen.__exit__` on `KeyboardInterrupt` waits 0.25 s
  then kills the child and re-raises; not usable for the attempt.
- `Popen.wait()` for a child killed by SIGKILL returns `-9`.
- `sys.stdin.readline()` on piped input: `b"\n"` → `"\n"`, `b""` → `""`, `b"abc"` →
  `"abc"`. The placeholder reads raw bytes from fd 0 instead (section 5.4), with the same
  three cases.
- `pty.openpty()` + `tty.setraw(slave)` + `termios.tcsetattr(slave, TCSADRAIN, saved)`
  restores the saved attributes exactly (compared with `tcgetattr`). `termios`, `tty`
  and `pty` are POSIX-only standard modules, present on both CI OSes.
- `TZ=EST5` in a child's environment changes `datetime.astimezone()` with no argument
  (step 03's `test_list_human_end_to_end` relies on the same).

### Not checkable here

No `ssh`, `sandy`, `tmux` or iTerm2 was run (CLAUDE.md). Real ssh's exit status after
keepalive failure, displaced-client behaviour, and terminal state after a killed ssh
are Mac checks (section 7).

## 3. Files

| File | Change |
|---|---|
| `tidepool/attach.py` | New. Decision function, delay policy, messages, one attempt (spawn and wait), the loop, the placeholder (render and wait for Enter), terminal save/restore, and `run_attach` used by the CLI. |
| `tidepool/hosts.py` | Change. Add `ATTACH_SSH_OPTIONS` and `attach_args(workspace)` next to the gather constants, so the attach invocation is defined where the gather one is. No other change. |
| `tidepool/listing.py` | Change. Rename `_printable` → `printable`, `_clients` → `format_clients`, `_started` → `format_started` (same behaviour), update call sites. The placeholder imports them and `LEGEND`. |
| `tidepool/cli.py` | Change. Add the `attach` subparser and dispatch on `args.command`. |
| `tests/fakes/fake_host.py` | Change, additive. `sequence` scenarios (one result per invocation) and `log_stdin`. |
| `tests/test_attach.py` | New. Pure and in-process tests (decision, delays, messages, loop with an injected sleep and a fake clock, loop against the fake `ssh`, placeholder rendering, terminal restore). |
| `tests/test_attach_cli.py` | New. `python -m tidepool attach` end to end against the fake `ssh`/`sandy`: argv and quoting, exit statuses, placeholder input, signals. |
| `tests/fixtures/README.md` | Change. Note that attach tests use no fixture files (scenarios are inline). Only if the implementer adds a fixture; otherwise unchanged. |
| `README.md` | Change. Status line; an "Attach" section (command, placeholder, reconnect behaviour, keepalive options, exit statuses, last attach wins). |
| `docs/DESIGN.md` | Already changed by the planner (§3 bullet, §3.3). |
| `steps/04-attach-retry.md` | This plan. |

## 4. Interfaces

### 4.1 `tidepool/hosts.py` (additions)

```python
ATTACH_SSH_OPTIONS = ("-t", "-o", "ServerAliveInterval=15",
                      "-o", "ServerAliveCountMax=3", "-o", "ConnectTimeout=15")

def attach_args(workspace: str) -> List[str]:
    return ["--attach", "--workspace", workspace]
```

The attach argv is `sandy_argv(host, attach_args(ws), ssh_options=ATTACH_SSH_OPTIONS,
env=env)`. For `Host("host-a")` and `/w/a b`:

```
["ssh", "-t", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
 "-o", "ConnectTimeout=15", "host-a",
 "~/.local/bin/sandy --attach --workspace '/w/a b'"]
```

For `Host("mac", local=True)` with `HOME=/x/h`:
`["/x/h/.local/bin/sandy", "--attach", "--workspace", "/w/a b"]`.

### 4.2 `tidepool/attach.py`

```python
STOP = "stop"; GONE = "gone"; RETRY = "retry"
FIRST_DELAY = 1.0      # seconds
MAX_DELAY = 15.0
RESET_AFTER = 60.0     # an attempt at least this long resets the failure streak
LAUNCH_FAILED = 127    # tidepool's exit status when ssh / local sandy cannot start

@dataclass(frozen=True)
class Decision:
    action: str                  # STOP, GONE or RETRY
    exit_status: Optional[int]   # tidepool's exit status for STOP/GONE; None for RETRY

def decide(returncode: int) -> Decision
    # 0 -> Decision(STOP, 0); 3 -> Decision(STOP, 3); 4 -> Decision(GONE, 4);
    # anything else, including 255, 127, 1, and every negative (signal) value -> RETRY.

def retry_delay(streak: int) -> float
    # streak >= 1 consecutive failures: min(MAX_DELAY, FIRST_DELAY * 2 ** (streak - 1))
    # -> 1, 2, 4, 8, 15, 15, ...; streak < 1 raises ValueError.

def next_streak(streak: int, attempt_seconds: float) -> int
    # 1 if attempt_seconds >= RESET_AFTER else streak + 1

def describe_failure(host: Host, returncode: int) -> str
def stop_message(host: Host, workspace: str, decision: Decision) -> str
def retry_message(host: Host, returncode: int, delay: float) -> str
def launch_failure_message(host: Host, executable: str, error: OSError) -> str

def run_attempt(argv: Sequence[str], executable: str, env: Mapping[str, str],
                terminal_fd: Optional[int] = 0) -> int
    # Spawn with inherited stdio, wait (swallowing KeyboardInterrupt), restore the
    # terminal; return Popen's returncode. OSError from Popen propagates.

def attach_loop(host: Host, workspace: str, attempt: Callable[[], int], *,
                err: TextIO,
                sleep: Callable[[float], None] = time.sleep,
                clock: Callable[[], float] = time.monotonic) -> int
    # Returns tidepool's exit status. KeyboardInterrupt from sleep propagates.

def render_placeholder(alias: str, workspace: str, started_at: Optional[str],
                       attached_clients: Optional[int],
                       tz: Optional[tzinfo] = None) -> str

def wait_for_enter(fd: int = 0) -> bool
    # True when a newline is read; False on end of input before one.

def resolve_executable(host: Host, argv: Sequence[str],
                       env: Mapping[str, str]) -> Tuple[Optional[str], Optional[str]]
    # (executable, None) or (None, error message). Remote: shutil.which("ssh",
    # path=env.get("PATH", os.defpath)). Local: argv[0] if it is a regular file
    # with execute permission (os.access X_OK).

def run_attach(host: Host, workspace: str, *, placeholder: bool = False,
               started_at: Optional[str] = None,
               attached_clients: Optional[int] = None,
               env: Optional[Mapping[str, str]] = None,
               out: TextIO = sys.stdout, err: TextIO = sys.stderr,
               stdin_fd: int = 0) -> int
```

`sleep` and `clock` must be looked up at call time from the parameters (defaults bound
at definition are fine because tests pass their own).

### 4.3 Messages (exact; `{alias}` is the host alias, `{ws}` the workspace through `listing.printable`)

Stop and gone (stderr, one line each):

| Status | Line |
|---|---|
| 0 | `tidepool: {alias}: the session has ended` |
| 3 | `tidepool: {alias}: detached; the session is still running` |
| 4 | `tidepool: {alias}: no session for {ws}: it has ended or was never started` |

`describe_failure(host, rc)`:

| Case | Text |
|---|---|
| remote, `rc == 127` | `ssh exited with status 127 (is sandy at {host.sandy} on {alias}?)` |
| remote, other `rc > 0` | `ssh exited with status {rc}` |
| local, `rc > 0` | `sandy exited with status {rc}` |
| `rc < 0` | `ssh was killed by signal {-rc}` (remote) / `sandy was killed by signal {-rc}` (local) |

`retry_message`: `tidepool: {alias}: {describe_failure}; reconnecting in {delay:g} s
(Ctrl-C to stop)`. Delays print as `1`, `2`, `4`, `8`, `15`.

`launch_failure_message` (and `resolve_executable`'s error), all prefixed
`tidepool: {alias}: `:
- remote, ssh not on PATH: `ssh was not found on PATH`
- local, `FileNotFoundError` or missing file: `sandy not found at {path} on this machine`
- local, `PermissionError` or not executable: `sandy at {path} on this machine is not executable`
- anything else: `could not run {executable}: {strerror or str(error)}`

Ctrl-C while waiting or at the placeholder: `cli.main`'s existing handler prints
`tidepool: interrupted` and returns 130. No traceback ever.

### 4.4 Placeholder text (stdout, exact)

`render_placeholder("host-a", "/home/user/dev/project", "2026-12-01T08:00:00Z", 2,
tz=UTC-5)` returns:

```
host       host-a
workspace  /home/user/dev/project
started    2026-12-01 03:00
clients    2 !

! a client is attached: opening that session from tidepool will displace it (the last attach wins)

Press Enter to attach, or Ctrl-D to leave.
```

- Labels are padded to 11 columns (`"host".ljust(11)` etc.); every line ends `\n`;
  the last line is the prompt with its newline.
- `started` uses `listing.format_started` (so `None` or an unparseable value is
  `unknown`); `clients` uses `listing.format_clients` (`None` → `unknown`, `0` → `0`,
  `2` → `2 !`).
- The blank line plus the `LEGEND` line appear only when `attached_clients` is an
  integer > 0. Without it, the `clients` line is followed directly by one blank line
  and the prompt.
- Host and workspace go through `listing.printable` (control characters escaped); the
  workspace is shown in full, not shortened.

### 4.5 Command line

```
tidepool attach [-h] [--config PATH] [--placeholder] [--started-at TIME]
                [--attached-clients N] HOST WORKSPACE
```

- `--config`: as for `list` (`add_config_option`).
- `--started-at TIME`: argparse `type` that accepts what `utctime.parse_utc` accepts and
  rejects anything else (`argparse.ArgumentTypeError` → exit 2 with `tidepool attach:
  error: argument --started-at: ...`). The value is kept as given; rendering converts.
- `--attached-clients N`: integer ≥ 0 (`int()`; negative or non-integer rejected the
  same way).
- `--started-at` or `--attached-clients` without `--placeholder`: `parser.error(...)`
  (exit 2), message saying they need `--placeholder`.
- `HOST`: must be `Config.host(HOST)`; otherwise `tidepool: {path}: no host {HOST};
  configured hosts: a, b` on stderr, exit 2. Config errors: as `list` (`tidepool:
  {ConfigError}`, exit 2).
- `WORKSPACE`: must start with `/`; otherwise `tidepool: attach: WORKSPACE must be an
  absolute path, not {printable repr}` on stderr, exit 2.
- `--` before the positionals is accepted (argparse) and is what step 06 should write.

## 5. Behaviour and edge cases

1. **Order in `run_attach`**: resolve the argv (`sandy_argv` with `attach_args`,
   `ATTACH_SSH_OPTIONS`) and the executable first; if that fails, print the launch
   message and return 127 **before** any placeholder is shown. Then, in placeholder
   mode, write the placeholder to `out`, `flush()`, and `wait_for_enter`; `False` →
   return 0 with no further output and no attempt. Then `attach_loop`.
2. **The decision is by exact value.** `-3` and `-4` (SIGQUIT, SIGILL) are signals and
   retry; they are not "detached"/"gone". A signal death never means gone (contract).
   `127` from a remote host retries (the contract says anything else retries); the
   message hints that sandy may be missing, and the user stops with Ctrl-C.
3. **Backoff**: `streak` starts at 0. After each RETRY: `streak = next_streak(streak,
   elapsed)`, `delay = retry_delay(streak)`, write `retry_message`, `sleep(delay)`,
   attempt again. `elapsed` is `clock()` after the attempt minus `clock()` before it.
   So the first failure always waits 1 s; a session that was attached for an hour and
   dropped reconnects after 1 s, not 15. No attempt limit.
4. **Waiting for Enter** reads **one byte at a time with `os.read(fd, 1)`** until
   `b"\n"` (→ True) or `b""` (→ False). Not `sys.stdin.readline()`: a buffered read can
   swallow input typed after Enter that belongs to the session. Typed text before Enter
   is ignored (any complete line connects). Text then end of input (no newline) leaves.
   An `OSError` from `os.read` (stdin closed) is treated as end of input.
5. **Ctrl-C**:
   - During an attempt: `run_attempt` catches `KeyboardInterrupt` around `proc.wait()`
     and waits again; the child, in the same foreground process group, got the same
     SIGINT and decides for itself (with ssh in raw mode, Ctrl-C is a byte sent to the
     session, not a signal at all). The attempt's status then drives the decision.
     **No** `SIG_IGN` in the parent (section 2, dead end), **no**
     `start_new_session` (ssh -t needs the foreground terminal).
   - While waiting to reconnect, or at the placeholder: the `KeyboardInterrupt`
     propagates to `cli.main`, which prints `tidepool: interrupted` and returns 130.
     Nothing is left running (no child exists at those moments).
6. **Terminal restore**: in `run_attempt`, if `terminal_fd` is not `None` and
   `os.isatty(terminal_fd)`, save `termios.tcgetattr(terminal_fd)` before spawning and
   `termios.tcsetattr(terminal_fd, termios.TCSADRAIN, saved)` after the child is
   reaped (in `finally`). `termios.error`/`OSError` from either is ignored. This keeps
   the reconnect message readable after ssh is killed while the tty is raw. CLI passes
   `0`; in-process tests pass `None`.
7. **Signals not handled**: no handler for SIGHUP or SIGTERM is installed. Closing an
   iTerm2 tab hangs up the terminal; tidepool (and its child) end by default action,
   which at the placeholder means "leave without connecting".
8. **Child spawning**: `subprocess.Popen(list(argv), executable=exe, env=dict(env))`,
   stdio inherited, `close_fds` default. `argv[0]` stays `"ssh"` for remote hosts
   (as gather does). `env` is `os.environ` in the CLI.
9. **No `isatty` check on stdin**: running attach without a terminal makes ssh say so
   and sandy fail, and the loop retries visibly; a check would make the subprocess
   tests need a pty. Documented as "run it in a terminal".
10. **Stop messages are printed for 0 and 3 too**: harmless when the tab closes, useful
    in a shell. Messages go to `err`; the placeholder to `out`.
11. **Exit statuses**: 0/3/4 passed through from sandy; 0 after leaving the
    placeholder; 2 usage/config/unknown host/relative workspace; 127 launch failure
    (also if a local sandy disappears between attempts: `OSError` from `attempt` in
    `attach_loop` → `launch_failure_message`, return 127); 130 Ctrl-C.
12. **Config is read once** at start; not re-read between attempts.
13. **Placeholder state is not refreshed**: after a stop, tidepool exits; it does not
    return to the placeholder (open question 3, step 06).

## 6. Tests

`make check` runs everything. No test touches a real host, `ssh`, `sandy`, `tmux`, or
a real config; every config is written by `FakeHosts.write_config` in a temporary
directory, and every run uses `FakeHosts.env()` (fake `ssh` first on `PATH`, `HOME` a
temp dir).

### 6.1 Fakes (in `tests/fakes/`)

Additive changes to `fake_host.py`; existing scenarios behave exactly as before:

- **`sequence`**: a scenario `{"sequence": [entry, ...]}` gives entry *i* to the *i*-th
  invocation of that role for that alias (counting from 0); past the end, the last
  entry repeats. An entry is either an integer (shorthand for `{"exit": n}`) or a
  scenario dict handled by `scripted` (`exit`, `sleep`, `signal`, `stdout`, `stderr`,
  ...). The count lives in `FAKE_HOSTS/<role>-<alias or _local>.count`, read and
  rewritten by the fake (invocations are sequential in these tests). The log record
  for that invocation gains `"attempt": i`. Works for the `ssh` role in scripted mode
  and for the `sandy` role (remote exec mode via `add_remote_home(...,
  sandy_scenario={"sequence": [...]})`, and local via `add_local_sandy(sequence=[...])`).
- **`log_stdin`**: when a scenario has `"log_stdin": true`, the fake reads its stdin to
  end and logs `{"role": ..., "stdin": <text>}`.

`FakeHosts` itself needs no change (`add_remote(alias, **scenario)` already passes
`sequence` through).

### 6.2 Acceptance criteria → tests

| # | Criterion (brief, then planner's) | Tests | Against |
|---|---|---|---|
| 1 | Decision per exit-code row: 0 stops, 3 stops, 4 stops and says gone, any other (incl. 255) retries, signal death retries and never means gone | `test_attach.DecideTest.test_zero_stops_with_0`, `test_three_stops_with_3`, `test_four_is_gone_with_4`, `test_other_codes_retry` (1, 2, 5, 126, 127, 130, 255), `test_signals_retry_never_gone` (-1, -2, -3, -4, -9, -15) | pure |
| 1 | Same, end to end through the CLI | `test_attach_cli.ExitTest.test_session_ended_exits_0`, `test_detached_exits_3`, `test_gone_exits_4_with_message`, each a one-entry sequence; exact stderr line from 4.3 asserted | fake ssh |
| 2 | Bounded backoff | `test_attach.DelayTest.test_delays_1_2_4_8_then_15` (streaks 1..8), `test_streak_below_1_rejected`, `test_long_attempt_resets_streak` (`next_streak(5, 60.0) == 1`, `next_streak(5, 59.9) == 6`) | pure |
| 2 | Reconnect message | `test_attach.MessageTest.test_retry_message_remote` (exact line for 255, delay 2), `test_retry_message_signal`, `test_retry_message_127_names_sandy_path`, `test_retry_message_local` | pure |
| 2 | Ctrl-C during the wait exits cleanly | `test_attach.LoopTest.test_interrupt_during_wait_propagates` (sleep raises `KeyboardInterrupt`; exactly one attempt made); `test_attach_cli.SignalTest.test_ctrl_c_while_waiting_exits_130`: sequence `[255, 3]`; read stderr lines until the `reconnecting in 1 s` line, send SIGINT; exit 130, stderr ends `tidepool: interrupted\n`, no `Traceback`, the log has exactly one ssh attempt | fake ssh, real signal |
| 2+ | Ctrl-C during an attempt does not abandon it (planner) | `test_attach_cli.SignalTest.test_ctrl_c_during_attempt_waits_for_child`: scenario `sleep 2, exit 3`; once the ssh log line appears, SIGINT to tidepool's pid only; exit 3 (not 130), stderr has the `detached` line and not `interrupted` | fake ssh, real signal |
| 3 | Placeholder shows host, workspace, local start time, clients, D24 warning; nothing queried | `test_attach.PlaceholderTest.test_exact_text_with_warning` (4.4 text verbatim), `test_no_warning_at_zero`, `test_unknowns` (both `None` → `unknown`, no legend), `test_control_chars_escaped`; `test_attach_cli.PlaceholderCliTest.test_placeholder_text_in_local_time` (`TZ=EST5`, `--started-at 2026-12-01T08:00:00Z --attached-clients 2`, stdin `""`: stdout equals the 4.4 text, exit 0, **no log record at all**, i.e. neither ssh nor sandy ran) | pure / fake |
| 3 | Connects only on Enter | `test_enter_connects`: stdin `"\n"`, sequence `[3]` → one attempt, exit 3; `test_text_then_enter_connects`: `"xyz\n"` | fake ssh |
| 3 | Ctrl-D leaves without connecting | `test_eof_leaves` (stdin `""`), `test_text_without_newline_leaves` (`"abc"`): exit 0, no log | fake ssh |
| 3 | Closing the tab leaves without connecting | `test_attach_cli.SignalTest.test_hangup_at_placeholder_leaves`: stdin a pipe kept open; wait for the prompt on stdout; SIGHUP; process ends with `-SIGHUP`, no log record | fake, real signal |
| 3+ | Ctrl-C at the placeholder (planner) | `test_ctrl_c_at_placeholder_exits_130`: as above with SIGINT; 130, `tidepool: interrupted`, no log record | fake, real signal |
| 3+ | Input after Enter goes to the session (planner) | `test_input_after_enter_reaches_session`: stdin `"\nTYPED"`, scenario `{"log_stdin": true, "exit": 3}`; the ssh log has `stdin == "TYPED"` | fake ssh |
| 3+ | Placeholder options validated (planner) | `test_attach_cli.UsageTest.test_started_at_needs_placeholder`, `test_bad_started_at_exit_2`, `test_negative_clients_exit_2` | real argparse |
| 4 | Workspace quoted safely for the remote shell | `test_attach_cli.QuotingTest.test_awkward_paths_reach_sandy_intact`: for each of `/home/user/dev/my project`, `/home/user/dev/it's`, `/home/user/a;b&c|d`, ``/home/user/$HOME `id` $(id)``, `/home/user/x"y*?[z]`, `/home/user/tab\tand\nnewline`, `/home/user/~x`, `/home/user/dév`: exec-mode remote home with a fake sandy (sequence `[3]`); the sandy log's argv equals `["--attach", "--workspace", path]`; exit 3 | fake ssh + real `/bin/sh` |
| 4+ | Local host: no ssh, argv intact (planner, D27) | `test_attach_cli.LocalTest.test_local_host_runs_sandy_directly`: `[host mac] local = yes`, `add_local_sandy(sequence=[3])`, path with a space; no ssh log record; sandy argv exact; exit 3. `test_local_sandy_missing_exits_127` (message 4.3) | fake sandy |
| 5 | Same "sandy by full path" approach, shared | `test_attach.ArgvTest.test_remote_attach_argv_is_exact` (4.1 list); `test_local_attach_argv`; `test_attach_uses_shared_sandy_argv`: patch `tidepool.attach.sandy_argv` with a recording wrapper, call `run_attach` with a stub attempt; assert it was called with `attach_args(ws)` and `ATTACH_SSH_OPTIONS`; `test_attach_cli.QuotingTest` above also proves `~/.local/bin/sandy` is reached with `~/.local/bin` off the remote `PATH` (fake exec mode uses `PATH=/usr/bin:/bin`); `test_custom_sandy_path_used` (`sandy = ~/opt/sandy` in the config, fake sandy at that relative path) | pure / fake |
| 6 | End to end, scripted sequence → expected attempts and exit status | `test_attach_cli.ExitTest.test_retry_then_detach`: sequence `[255, 3]` → 2 ssh records (attempts 0, 1), one `reconnecting in 1 s` line, exit 3 (one real 1 s wait). `test_attach.LoopTest.test_sequence_against_fake_ssh`: `attach_loop` with `attempt` = `run_attempt` on the fake ssh argv (`terminal_fd=None`), sequence `[255, 1, {"signal": 9}, 127, 4]`, injected `sleep` recording → 5 attempts, sleeps `[1, 2, 4, 8]`, exit 4, stderr has 4 reconnect lines then the gone line, in order | fake ssh |
| 6+ | Loop logic exact (planner) | `test_attach.LoopTest.test_stops_immediately_on_first_stop` (attempt stub returns 0 → no sleep), `test_reset_after_long_attempt` (fake clock: attempts lasting 1, 1, 120, 1 s, all 255 then 3 → sleeps `[1, 2, 1, 2]`), `test_launch_error_mid_loop_exits_127` (stub raises `FileNotFoundError` on attempt 2) | pure |
| 6+ | Launch failures (planner) | `test_attach_cli.LaunchTest.test_no_ssh_on_path_exits_127` (`PATH` with neither the fake nor a real ssh: a temp dir only; run via `sys.executable` so no PATH lookup is needed; message exact; with `--placeholder` the placeholder is **not** printed) | real |
| 6+ | Unknown host / bad config / relative workspace (planner) | `test_attach_cli.UsageTest.test_unknown_host_exit_2` (message names the file and lists hosts), `test_missing_config_exit_2`, `test_relative_workspace_exit_2`; none produce a log record | fake |
| 6+ | Terminal restored after an attempt (planner) | `test_attach.TerminalTest.test_attributes_restored`: `master, slave = pty.openpty()`; `saved = tcgetattr(slave)`; the child is `[sys.executable, "-c", CHILD, os.ttyname(slave)]` where CHILD opens the named tty and calls `tty.setraw` on it; first run it with `terminal_fd=None` and assert the attributes **changed** (sanity: the child works), reset them to `saved`; then run it with `terminal_fd=slave` and assert `tcgetattr(slave) == saved`. Skipped (`unittest.skipUnless`) only if `pty.openpty` raises `OSError` | real pty |
| 6+ | `list` unchanged by the renames | existing `test_listing`, `test_list_cli` pass unedited | — |

Notes for the implementer:

- In-process tests that spawn the fake pass `env=FakeHosts.env()` and
  `terminal_fd=None`. The fake writes nothing to stdout/stderr unless a scenario says so.
- Signal tests follow `test_list_cli.test_ctrl_c_exits_130_and_leaves_no_children`:
  `subprocess.Popen` with pipes, poll the fake log (or read stderr/stdout lines) with a
  5 s deadline, then `send_signal`, `communicate(timeout=5)`, and `addCleanup` to kill
  a leftover process. For the placeholder signal tests read stdout until the prompt
  line, which `run_attach` flushes.
- No existing test is edited. `tests/test_hosts.py::test_step_04_attach_shape` stays.

## 7. Verification

```sh
make check
python3 -m tidepool attach --help
python3 -m tidepool --help                  # lists list and attach
git diff --stat build...HEAD                # only section 3's files
grep -rnE '/Users/[a-z]|/home/[a-z]' tests tidepool README.md | grep -vE '/(Users|home)/user(/|\b)'   # no output
grep -rn "SIG_IGN\|start_new_session" tidepool/attach.py   # no output
```

Mutations to try in a scratch copy, each turning a named test red: map `-4` to gone
(`test_signals_retry_never_gone`); retry on 3 (`test_detached_exits_3`); fixed 1 s delay
(`test_delays_1_2_4_8_then_15`); never reset the streak (`test_reset_after_long_attempt`);
drop `ATTACH_SSH_OPTIONS` keepalives (`test_remote_attach_argv_is_exact`); build the
remote command with `" ".join` instead of `remote_command` (`test_awkward_paths_reach_sandy_intact`);
use `sys.stdin.readline()` (`test_input_after_enter_reaches_session`); let
`KeyboardInterrupt` escape `proc.wait()` (`test_ctrl_c_during_attempt_waits_for_child`);
connect on EOF (`test_eof_leaves`); skip the termios restore (`test_attributes_restored`).

**For Dan (Mac checks, for step 09's list).** In a checkout of this branch, with his
`tidepool.conf`, and a session from `python3 -m tidepool list`:

1. `python3 -m tidepool attach -- <alias> <workspace>`: the session appears. Detach with
   sandy's tmux detach key: expect `tidepool: <alias>: detached; the session is still
   running`, then `echo $?` → `3`.
2. Network drop: attach, turn Wi-Fi off for about a minute. Within about 45 s ssh ends
   and tidepool prints `tidepool: <alias>: ssh exited with status 255; reconnecting in
   1 s (Ctrl-C to stop)`, then 2, 4, 8, 15 s lines. Turn Wi-Fi on: it reattaches by
   itself within about 15 s, scrollback intact. Ctrl-C during a wait: `tidepool:
   interrupted`, exit 130, terminal usable.
3. **Displacement (important):** attach with tidepool in one tab, then run `sandy
   --attach --workspace <workspace>` on that host in another. The tidepool tab must say
   `detached` and exit 3, **not** reconnect. If it reconnects, note the status it
   printed and report it: it is a question for sandy (D2), not a tidepool fix.
4. Placeholder: `python3 -m tidepool attach --placeholder --started-at
   2026-12-01T08:00:00Z --attached-clients 1 -- <alias> <workspace>`: the 4.4 layout
   with the time in Mac local time and the warning; Enter attaches; run again and press
   Ctrl-D: it exits 0 without connecting (`list` shows the client count unchanged).
5. Local host: `python3 -m tidepool attach -- mac <workspace>` attaches without SSH.
6. Kill ssh from another terminal (`pkill -9 -f 'ssh -t -o ServerAlive'`): the attach
   terminal shows a readable `killed by signal 9` line (not staircased) and reconnects.

## 8. Deviations

- **ssh options beyond `-t`**: `ServerAliveInterval=15`, `ServerAliveCountMax=3`,
  `ConnectTimeout=15`. The brief writes `ssh -t`; without keepalives a network drop may
  never end ssh and the loop would never retry (section 2). They override the user's
  `~/.ssh/config` values for these three keys; stated in the README and §3.3.
- **Exit statuses** 2, 127 and 130, and passing 0/3/4 through, are the planner's choice;
  the brief asks only for "the expected status". Recorded in `docs/DESIGN.md` §3.3.
- **Placeholder input is read byte by byte from fd 0**, and any complete line (not
  only an empty one) connects.
- **Terminal attributes are saved and restored around each attempt** (not in the
  brief), so messages stay readable after a killed ssh.
- **`attach` reads the config** to learn whether the host is local and where sandy is;
  an alias not in the config is an error. The brief's `tidepool attach <host>
  <workspace>` is kept as the positional shape.
- **`listing.py` private helpers become public** (renamed) for reuse; behaviour unchanged.
- **`docs/DESIGN.md` edited by the planner** (not section 2): the §3 attach bullet and
  new §3.3.
- **Orchestrator additions:** macOS CI fix: PENDIN masked in `test_attributes_restored`
  (operator-approved). The kernel on macOS/BSD sets PENDIN (0x20000000) in lflag on
  `tcsetattr`; the test masks only that bit via `getattr(termios, "PENDIN", 0)` and
  compares every other field and lflag bit exactly. `tidepool/attach.py` is unchanged.

## 9. Out of scope

- A D24 warning from `attach` itself, or any `--print-state` query before attaching
  (open question 6, still open).
- Returning to the placeholder after a detach, a refreshed placeholder, a display name
  (`--name`) on the placeholder: step 06 may add options additively, with open
  question 3's answer.
- Generating the attach command into profiles, quoting it for iTerm2 (step 06).
- `tidepool --version`, an installed `tidepool` command (step 08).
- Making the delays or ssh options configurable.
- `docs/MAC-CHECKS.md` (step 09 gathers section 7's checks).
