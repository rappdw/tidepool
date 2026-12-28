# Step 21: Tabs reattach after `tidepool restart`

Planned 2026-12-28 against `build` at `e548c11` (branch `step-21-tabs-reattach-restart`).
The gate was green before planning: `make check`, 1217 tests, OK (167 s).

**Read this first.**

- **The step can be built as briefed.** It needs nothing new from sandy: the marker is
  tidepool's own file on the Mac, and the only sandy commands used are the ones steps 04,
  19 and 20 already use (`--attach --workspace`, `--restart --workspace --json`). No patch
  to `.claude/`, `STEP-LOOP.md` or `.github/` is needed.
- **No row of `docs/DESIGN.md` section 2 changes.** D37 is followed as written ("seeing
  exit 0 with a marker present"). Question 2 below asks the operator whether D37 should
  also cover exit 4; the plan does **not** build that, because it would change D37.
- **Two existing test files change, both additively**, as in steps 10 to 20:
  - `tests/test_docs.py`: the Mac-check count `80` becomes `83`, `REQUIRED` gains
    `21.M1` to `21.M3`, and the source comment gains `21.Mn: steps/21 section 6.4`.
  - `tests/fakes/fake_host.py` gains one opt-in scenario key, `log_dir` (6.1). A
    scenario without it behaves byte for byte as today.
  No other existing test, fake or fixture changes.

## Questions for the operator

None blocks the step. Each is planned as recommended.

1. **Which placeholder shows when the wait runs out.** The brief's Decided bullet says
   "falls back to step 19's placeholder"; its acceptance line says "past it, the
   'Session ended' placeholder". When the wait runs out, the last attach returned 4 (no
   session), and step 19 (D37 as amended) shows `No session yet. ...` after exit 0 then 4.
   - A (recommended): `No session yet. Start it again, then press Enter to reattach, or
     Ctrl-D to close.` (the select-mode variant with `--on-select`). It is what step 19
     shows in exactly this state, and it is the right advice: a restart that has not come
     back in 3 minutes has usually left the session stopped.
   - B: `Session ended. ...`, as the acceptance line reads literally. Says less, and
     differs from what the same tab shows after a hand-made stop and a too-early Enter.
   Confidence: medium-high. Reversing: one argument in `run_attach` (`returned=0`
   instead of `4` after a timed-out wait) and two test expectations; README/DESIGN one
   sentence each.

2. **Exit 4 with a live marker (would change D37).** Whether sandy's attach returns 0 or
   4 to a client whose session is stopped by `--stop` is not known: step 19's finding 2.3
   records the disagreement (contract section 2 says 0 is "the session ended while
   attached"; old Mac check T7 expected 4), and T28 asks the operator to record which.
   `--restart` stops the session with `--stop`. If sandy returns 4, an attached tab's
   *first* attach ends with 4, which ends the command as today, and this step's feature
   never triggers.
   - A (planned, as D37 says): only exit 0 consults the marker.
   - B: exit 0 **or** 4 with a live marker waits and reattaches, also on a command's
     first attach. Robust to either sandy behaviour; a live marker means tidepool is
     restarting that very session, so waiting is right. Needs D37's "seeing exit 0" to
     read "seeing exit 0 or 4".
   Recommendation: build A now; Mac check R6 (21.M1) records which status the tab saw
   (`the session has ended` is 0, `no session for` is 4). If it is 4, amend D37 to B; the
   code change is one condition in `run_attach` (the marker check is a single place,
   5.2) plus three tests. Confidence: medium. I would pick B outright if D37 were mine to
   change.

3. **The marker is keyed by host and workspace path, not host and sandbox name.** The
   brief says "keyed by host and sandbox name". The tab's placeholder does not know the
   sandbox name: its command carries `HOST`, `WORKSPACE` and the display name only
   (DESIGN 3.5 `Command`).
   - A (recommended): key by (host alias, workspace path). Restart passes the session's
     `workspace_path` to `sandy --restart --workspace`, and the tab passes the same
     `workspace_path` to `sandy --attach --workspace`, so the key names exactly what both
     act on. Works for every tab already open. The marker still records the sandbox name
     (for a person reading it).
   - B: add a `--sandbox NAME` option to `tidepool attach --placeholder` and write it into
     every profile. Changes every profile's `Command`, which breaks step 18's
     "profiles byte-identical" test (an existing test this brief does not name), and tabs
     opened before the next refresh would never reattach.
   Confidence: high. Reversing: `restartmark.marker_path`'s key and the tests that build
   paths; B would also touch `iterm.py`, `cli.py` and step 18's tests.

4. **Also remove the marker when sandy refused before starting (no document, exit 1).**
   The Decided bullet removes it after `refused` or `no_session`, "where the session was
   never stopped". `--restart` with no document and exit 1 is, by contract 4.3, "refused
   before the command started", and step 20 reports it as "nothing was stopped". The
   same reason applies, so the plan removes the marker then too. A transport failure
   (ssh 255), an unreadable document, `failed`, `restarted` and an exception keep it.
   Confidence: high. Reversing: one branch of `never_stopped` and one test row.

## 1. Outcome

`tidepool restart` leaves a small marker file on the Mac for each session just before it
runs that session's `sandy --restart`, under tidepool's own state folder
(`$HOME/Library/Application Support/tidepool/restart-markers/`), and removes it again when
sandy's answer shows the session was never stopped. A tab running
`tidepool attach --placeholder` whose attach ends with exit 0 looks for a live marker for
its host and workspace that was written while that attach was running; if it finds one it
removes it, prints that it is waiting for the restart, and reattaches through the retry
loop by itself, treating "no session" (exit 4) as "not back yet" for at most 3 minutes.
Without such a marker, or after the 3 minutes, the tab shows step 19's placeholder as
before. A new module, `tidepool/restartmark.py`, holds the marker format and file handling
that both sides share.

## 2. Findings

### 2.1 Where tidepool's per-user state lives (checked in the code)

`tidepool/iterm_files.py` already defines `default_state_dir(environ)` =
`$HOME/Library/Application Support/tidepool` (HOME from the given environment, else
`os.path.expanduser("~")`), the folder `tidepool iterm` writes `iterm-layout.json` and
`iterm-document.json` into (DESIGN 3.5). That is tidepool's per-user state folder; it is
not under `~/.sandy` (D20). The markers go in a subfolder of it, `restart-markers/`.

`tidepool iterm --state-dir DIR` moves the layout and document, but neither `attach` nor
`restart` has such an option and nothing passes one to them. The markers always use the
default folder (from `HOME`), so a restart and a tab always agree. No new option is
added. Tests set `HOME` to a temporary folder (`FakeHosts.env()` already does:
`HOME = <tmp>/home`), so nothing is written under the real home.

**Every new in-process test must pass an `env` that contains `HOME`** (a temporary
folder): without it `default_state_dir` falls back to the real home.

### 2.2 What the tab knows (checked in `tidepool/iterm.py`, DESIGN 3.5, `cli._attach`)

The profile command is `tidepool attach [--config=PATH] --placeholder [--on-select]
--name=NAME [--started-at=TIME] [--attached-clients=N] -- HOST WORKSPACE`. `NAME` is the
display name, not the sandbox name. Hence Question 3: key by (host alias, workspace).
`tidepool restart` restarts `session["workspace_path"]` (restart.py `_restart_all.one`),
the same field `tidepool iterm` writes as `WORKSPACE`.

### 2.3 How the placeholder loop and the retry loop work now (`tidepool/attach.py`)

- `attach_loop(host, workspace, attempt, *, err, sleep, clock)` runs attempts; exit 0/3
  stop with a stderr line, 4 stops with "no session for ...", anything else retries with
  1, 2, 4, 8, 15 s delays; it returns the status (127 on a launch error).
- `run_attach` placeholder mode: shows the placeholder, waits (Enter, or focus-in with
  `--on-select`), runs `attach_loop`; on 0 sets `ended_once` and returns to the
  placeholder with `returned=0`; on 4 after `ended_once` returns with `returned=4`;
  anything else ends the command. Before a returned placeholder it calls
  `discard_input(stdin_fd)` (tcflush, only on a terminal).
- `run_attach` has no `sleep`/`clock` parameters; `attach_loop`'s defaults are bound at
  definition, so patching `time.sleep` does not reach them. This plan adds keyword
  parameters to `run_attach` (4.2) so in-process tests can drive time.
- Ctrl-C while waiting in `attach_loop`'s `sleep` raises `KeyboardInterrupt`, which
  `cli.main` turns into `tidepool: interrupted` and exit 130. Ctrl-C during an attempt is
  swallowed by `run_attempt` (the child decides). The wait in this step inherits both.

### 2.4 What happens during a `sandy --restart` (contract 4.3)

Before anything is stopped, sandy finds the container, checks the workspace, runs
`--build-only` and the approval report; then `--stop`, a wait of up to 30 s for the
supervisor, and `--start`, which returns once the session is attachable. So the tab sees
its attach end (0, or possibly 4: Question 2) seconds after tidepool writes the marker,
then `--attach` answers 4 until `--start` is done, then attaches. tidepool's build ran
first, so `--build-only` should be quick; the marker's 10-minute life (5.1) covers a slow
one, and the 3-minute wait starts only when the tab consumes the marker.

Whether sandy returns 0 or 4 to the attached client on `--stop` could not be checked:
no sandy may be run here and no sandy source is on this machine. Mac check R6 records it.

### 2.5 The fakes (checked in `tests/fakes/`)

- `FakeHosts.add_remote(alias, sequence=[...])`: each ssh run takes the next entry (the
  last repeats); an entry is an exit status or a dict (`ask`, `exit`, `write_file`,
  `sleep`, ...). `write_file` (`{"path", "text"}`) writes a file **before** the fake
  exits, which is how a test makes a marker appear while the tab's attach is running.
  The folder must already exist (the fake uses `open(path, "w")`).
- `routes` scenarios (step 20) let one fake host answer `--print-schema`,
  `--print-state`, `--update-sessions` and each `--restart --workspace W` differently.
- `PtyTerminal` (pty tests) starts the command in a new session; `t.signal(SIGINT)`
  signals tidepool only, not the fake child.
- Nothing yet lets a fake report which files exist while it runs; 6.1 adds `log_dir`.

### 2.6 Python facts checked here (Python 3.13 in a scratch run; all 3.9-safe APIs)

- `json.dumps` of a str with a lone surrogate writes `\udce9` and `json.loads` gives the
  same str back; `str.encode("utf-8", "surrogateescape")` encodes it, so a workspace path
  that came from `argv` hashes without error.
- `tidepool.utctime.format_utc` drops microseconds (`2026-12-28T12:00:00Z`);
  `parse_utc` reads it back as an aware UTC datetime.
- `default_state_dir({"HOME": "/h"})` is `/h/Library/Application Support/tidepool`.

### 2.7 Dead ends

- Do not add `--sandbox` to the profile command (Question 3).
- Do not patch `time.sleep` to speed up tests; pass `sleep`/`clock`/`now` to
  `run_attach` (in-process) or patch `tidepool.attach.RESTART_WAIT`/`RESTART_POLL`, read
  at call time (4.2). In a subprocess, set them with a `-c` boot line (6.1).
- Do not compare a marker's time with the placeholder's start: the relevant start is the
  start of the **attempt** that just ended (5.2).
- Do not put the marker code in `restart.py` and import it from `attach.py`: that pulls
  gather, merge and iterm into every tab's start-up. A small shared module is used.

### 2.8 Not checkable here

iTerm2, a real sandy restart, a real ssh, macOS's `Library` folder. They are Mac checks
R6 to R8 (6.4), and R3's expectation is updated.

## 3. Files

| File | Change |
|---|---|
| `tidepool/restartmark.py` (new) | The marker: folder, path, text, write, remove, the live test, consume (4.1). Standard library plus `tidepool.iterm_files.default_state_dir` and `tidepool.utctime`. |
| `tidepool/attach.py` | Placeholder mode consults the marker after exit 0 and waits for the restart (4.2, 5.2). `attach_loop` gains an opt-in wait for exit 4. Plain `attach` unchanged. |
| `tidepool/restart.py` | Writes the marker just before each `--restart`, removes it when sandy shows the session was never stopped (4.3, 5.3). Adds `never_stopped`. Output and exit status unchanged except one warning line when a marker cannot be written. |
| `tests/fakes/fake_host.py` | Opt-in `log_dir` scenario key (6.1). |
| `tests/test_restartmark.py` (new) | The marker module, pure and on files in a temporary HOME. |
| `tests/test_attach_restart.py` (new) | `run_attach` in-process with a fake ssh/sandy and fake time, and the real CLI in a subprocess. |
| `tests/test_attach_restart_pty.py` (new) | The real CLI on a pseudo-terminal, enter and select mode. |
| `tests/test_restart_marker.py` (new) | `tidepool restart` writing and removing markers: the real CLI with fake hosts, and `run_restart` in-process for the declined question. |
| `tests/test_docs.py` | Count 80 to 83, `REQUIRED` gains `21.M1`-`21.M3`, source comment line. |
| `README.md` | The attach section (placeholder paragraph, "When it stops"); the restart section's "What a restart does" (5.5). |
| `docs/DESIGN.md` | Section 3 code-layout paragraph (step 21 adds `restartmark.py`); 3.3 (the marker check, the wait, its lines); 3.10 (the marker: where, format, expiry, when written and removed, private to tidepool). Section 2 untouched. |
| `docs/MAC-CHECKS.md` | R3's Expect updated; new R6, R7, R8 (sources `21.M1`-`21.M3`); Results rows R6-R8 after R5. |
| `docs/SANDY-CONTRACTS.md` | No change: nothing new is read from sandy. |

Nothing is generated (`regenerate: []`). `tidepool/cli.py` does not change (no new
option); `run_attach`'s new parameters have defaults.

## 4. Interfaces

### 4.1 `tidepool/restartmark.py`

```python
MARKER_VERSION = 1
MARKER_FOLDER = "restart-markers"
MARKER_TTL = 600          # seconds from writing to expiry
MAX_MARKER_BYTES = 4096   # a bigger file is not a marker

def marker_folder(environ: Mapping[str, str]) -> str
    # os.path.join(default_state_dir(environ), MARKER_FOLDER)

def marker_path(environ: Mapping[str, str], alias: str, workspace: str) -> str
    # marker_folder(environ) / (sha256((alias + "\0" + workspace)
    #     .encode("utf-8", "surrogateescape")).hexdigest() + ".json")

def marker_text(alias: str, workspace: str, sandbox: Optional[str],
                now: datetime) -> str
    # json.dumps of the object below, sort_keys=False, + "\n"

def write_marker(environ, alias, workspace, sandbox,
                 now: Optional[datetime] = None) -> str
    # makedirs(marker_folder, mode=0o700, exist_ok=True), then
    # iterm_files.write_atomic(path, marker_text(...)); returns the path.
    # Raises OSError on failure (the caller warns).

def remove_marker(environ, alias, workspace) -> None
    # os.remove; FileNotFoundError and every other OSError ignored. Never raises.

def marker_live(raw: bytes, alias: str, workspace: str, now: datetime,
                since: Optional[datetime] = None) -> bool
    # Pure; never raises. Rules in 5.1.

def consume_marker(environ, alias, workspace, now: Optional[datetime] = None,
                   since: Optional[datetime] = None) -> bool
    # Reads at most MAX_MARKER_BYTES + 1 bytes of marker_path; if marker_live(...),
    # os.remove(path) and return True. False when there is no file, it cannot be
    # read (any OSError, including a directory at that path), it is not live, or the
    # remove fails (any OSError). A file that is not live is left in place.
    # Never raises.
```

`now` defaults to `datetime.now(timezone.utc)`. Marker file (one line of JSON):

```json
{"marker_version": 1, "host": "host-a", "workspace": "/home/user/dev/web",
 "sandbox": "web-1a2b3c4d", "written_at": "2026-12-28T12:00:00Z",
 "expires_at": "2026-12-28T12:10:00Z"}
```

`written_at` is `format_utc(now)`; `expires_at` is `format_utc(now + MARKER_TTL s)`. Both
UTC with `Z` (D15). `sandbox` is a string or `null`. The format is private to tidepool
(not a contract with anyone); DESIGN 3.10 says so.

### 4.2 `tidepool/attach.py`

New constants (module level, read at call time so tests can patch them):

```python
RESTART_WAIT = 180.0   # seconds a tab waits for a restarted session (about 3 minutes)
RESTART_POLL = 2.0     # seconds between attaches that found no session, while waiting
```

New message functions (exact text; `A` is `printable(host.alias)`, `D` is
`wait_text(seconds)`):

```python
def wait_text(seconds: float) -> str
    # "3 minutes" when seconds is a whole number of minutes >= 60 ("1 minute" for 60),
    # else f"{seconds:g} s"
def restart_wait_message(host: Host, seconds: float) -> str
    # f"tidepool: {A}: tidepool restart is restarting this session; waiting up to {D} "
    #  "for it to come back (Ctrl-C to stop)"
def restart_timeout_message(host: Host, seconds: float) -> str
    # f"tidepool: {A}: the session did not come back within {D}"
```

`attach_loop` gains keyword-only parameters (existing calls unchanged):

```python
def attach_loop(host, workspace, attempt, *, err, sleep=time.sleep,
                clock=time.monotonic,
                wait_for_session: float = 0.0,
                poll: Optional[float] = None,   # None: read RESTART_POLL at call time
                before_attempt: Optional[Callable[[], None]] = None) -> int
```

`poll=None` means "use `RESTART_POLL` as it is now", so a patched constant takes effect;
`run_attach` likewise reads `RESTART_WAIT` in its body, never as a default argument.

- `wait_for_session > 0`: `deadline = clock() + wait_for_session` at entry. An attempt
  that returns 4 while `clock() < deadline` prints nothing, sets the retry streak to 0,
  calls `sleep(poll)` and attempts again. An attempt that returns 4 at or after the
  deadline writes `restart_timeout_message(host, wait_for_session)` (instead of the
  "no session for" line) and returns 4. 0 and 3 stop as today (with today's lines);
  other statuses retry as today (lines, delays, no limit).
- `before_attempt`, when given, is called before every attempt.
- `wait_for_session == 0` (the default): behaviour byte for byte as today.

`run_attach` gains keyword-only parameters, with defaults that keep today's behaviour:

```python
def run_attach(host, workspace, *, placeholder=False, on_select=False,
               started_at=None, attached_clients=None, name=None, env=None,
               out=sys.stdout, err=sys.stderr, stdin_fd=0,
               sleep: Callable[[float], None] = time.sleep,
               clock: Callable[[], float] = time.monotonic,
               now: Optional[Callable[[], datetime]] = None) -> int
```

`now` defaults to `lambda: datetime.now(timezone.utc)`. `sleep` and `clock` are passed to
every `attach_loop` call (placeholder and plain). Exit statuses: unchanged (DESIGN 3.3).

### 4.3 `tidepool/restart.py`

```python
def never_stopped(host: Host, outcome: gather.Outcome) -> bool
    # True when sandy's answer shows the session was not stopped:
    #  - read_envelope(outcome.stdout, "--restart") gives one object whose "result" is
    #    "refused" or "no_session"; or
    #  - it gives no document (None, no EnvelopeError), transport_problem(host, outcome)
    #    is None, and outcome.returncode == 1.
    # False otherwise (restarted, failed, unknown result, unreadable document, ssh 255,
    # launch failure, other statuses). Never raises.
```

In `_restart_all.one`, for each session that is actually restarted (not "interrupted",
not after a failed build), in this order: `say("LABEL: restarting...")`; then
`write_marker(env, host.alias, workspace, session["sandbox"])`; then `run_sandy(...)`;
then, when `run_sandy` returned an outcome and `never_stopped(host, outcome)`,
`remove_marker(env, host.alias, workspace)`; then the report line as today. An exception
from `run_sandy` or `restart_line` leaves the marker (unknown state) and reports as today.

When `write_marker` raises `OSError`, the restart still runs and one line goes to
stderr (through `say(..., err)`):

```
tidepool: restart: LABEL: could not leave a note for its tab (WHY); an open tab shows "Session ended" instead of reattaching by itself
```

`WHY` is `e.strerror or str(e)`, made printable. It does not change the exit status.

## 5. Behaviour and edge cases

### 5.1 When a marker is live

`marker_live(raw, alias, workspace, now, since)` is true only when all hold:

1. `raw` is at most `MAX_MARKER_BYTES`, UTF-8, and JSON for an object.
2. `marker_version` is the int 1 (not `True`, not `1.0`). Unknown keys are ignored.
3. `host == alias` and `workspace == workspace`, exactly (strings).
4. `written_at` and `expires_at` are strings `parse_utc` accepts.
5. `now < expires_at` (a marker exactly at its expiry is dead) and
   `expires_at <= now + MARKER_TTL` (a marker that claims a longer life is malformed).
6. When `since` is given: `written_at >= since` truncated to whole seconds
   (`since.replace(microsecond=0)`). The marker must have been written while the attempt
   that just ended was running, i.e. by a restart that began after the tab attached.

Rule 6 is the planner's addition (no brief line asks for it). Without it, a marker left by
a restart of a session whose tab was not attached at the time (nobody consumed it) would
make that tab wait up to 3 minutes if the operator attached later and ended the session
by hand within the marker's 10 minutes. With it, only the attach the restart actually
ended counts. The cost: a tab that attaches in the few seconds between `tidepool restart`
writing the marker and sandy stopping the session shows "Session ended" (step 19) instead
of reattaching. Truncation to seconds can only widen the window by under a second, in the
safe direction (it is `format_utc`'s truncation of `written_at` that needs it).

Marker life is 10 minutes (`MARKER_TTL`): from writing to the tab seeing its attach end
must fit (sandy's pre-stop checks and its own `--build-only`). If it does not, the tab
falls back to "Session ended": safe.

### 5.2 The tab (placeholder mode only)

The attempt callable records the wall-clock time it starts (`now()`) in a holder before
calling `run_attempt`; the marker check uses the start of the last attempt as `since`.

```
rc = attach_loop(...)                         # as today
while rc == 0:
    ended_once = True
    if not consume_marker(environ, host.alias, workspace, now(), since=last_start):
        break
    discard_input(stdin_fd)
    err.write(restart_wait_message(host, RESTART_WAIT) + "\n")
    rc = attach_loop(..., wait_for_session=RESTART_WAIT,
                     before_attempt=lambda: discard_input(stdin_fd))
if not (rc == 0 or (rc == 4 and ended_once)):
    return rc
returned = rc          # 0: "Session ended" placeholder; 4: "No session yet" (Question 1)
```

- Consumed means removed: a marker is used once. A second exit 0 in the same tab finds
  none and shows "Session ended" (unless another `tidepool restart` wrote a new one while
  that attach ran, in which case it waits again: correct).
- During the wait no placeholder is shown and nothing is read from the terminal: there is
  no Enter, no focus parser, and with `--on-select` focus reporting is not turned on
  (it was turned off before the first attach and stays off). Queued terminal input is
  discarded once when the wait starts and before every attempt in it, so nothing typed
  while the tab says "waiting" reaches the agent (`discard_input` is a no-op off a
  terminal).
- The wait is bounded only for "no session" answers (exit 4): `RESTART_WAIT` after the
  wait began. A transport failure (ssh 255, a signal) retries with the normal delays and
  messages, without limit, as every attach does; a 4 after the deadline ends the wait.
- In the wait, 3 ends the command with 3; 0 means the new session ended again (back to
  the top of the `while`); 127 (launch failure) ends the command.
- Ctrl-C while sleeping between attempts: `KeyboardInterrupt`, exit 130 through
  `cli.main`, as while waiting to reconnect today. Ctrl-C during an attempt goes to the
  child, as today.
- SIGHUP (tab closed) during the wait: default action, as during any attach today.
- Exit 4 on the command's first attach still ends the command and does not look at
  markers (D37; Question 2). Exit 4 after `ended_once` without a wait is step 19's.
- An unreadable, malformed, expired, too-long-lived, early-written, other-host or
  other-workspace marker is ignored and left in place: step 19's placeholder, byte for
  byte, and the attach goes on normally.
- Plain `tidepool attach` (no `--placeholder`) never reads markers.
- Order of stderr lines in a successful wait: `tidepool: A: the session has ended`
  (today's line for the exit 0), then the wait line, then nothing until the attach (the
  4s are silent), then whatever the session prints.

### 5.3 `tidepool restart`

- The marker is written only for a session whose `--restart` is about to run: none for a
  host whose build failed, none for sessions reported "not restarted: interrupted", none
  when the question is declined or there is nothing to restart.
- Written before each restart, not all at once: on a host, session 2's marker is written
  after session 1's restart finished.
- Removed after `refused`, `no_session`, and no-document exit 1 (Question 4). Kept after
  `restarted` (the tab consumes it, or it expires), `failed` (the session may be stopped;
  the tab waits, then shows "No session yet", the right advice), unknown results,
  unreadable documents, transport failures and exceptions.
- A local host (D27) uses the same folder: markers are about the Mac's tabs.
- Hosts run in threads; markers for different sessions are different files, written
  atomically (`write_atomic`: temporary file in the same folder, then `os.replace`), so
  a tab never reads half a marker.
- Nothing about markers is printed on success; the plan text, report lines and exit
  status are as step 20 left them.
- Markers are never pruned: there is at most one per (host, workspace), each overwritten
  by the next restart of that session; an old one is dead by expiry.

### 5.4 Where files go

Only `$HOME/Library/Application Support/tidepool/restart-markers/<sha256>.json` (and
`write_atomic`'s temporary `.<name>.*.tmp` beside it, renamed or removed). Nothing under
`~/.sandy`, nothing in the layout or document files, nothing on any host.

### 5.5 Docs

- README, attach section: after the placeholder paragraph's step-19 sentences, add that a
  session restarted by `tidepool restart` brings its tab back by itself: the tab says
  `tidepool restart is restarting this session; waiting up to 3 minutes ...` and
  reattaches when the session is back; if it is not back in 3 minutes, the
  `No session yet` placeholder shows. "When it stops" gains the same in one clause.
- README, restart section, "What a restart does": replace "A tab attached to a restarted
  session shows "Session ended"; press Enter in it to reattach." with: a tab attached to
  a restarted session waits and reattaches by itself; tidepool leaves a note for it in
  `~/Library/Application Support/tidepool/restart-markers/` (its own folder, never
  `~/.sandy`), which lasts 10 minutes and is removed when sandy refuses the restart.
  Write sandy options only inside `sandy ...` spans and no new `--` option spans
  (`test_docs` checks them).
- DESIGN 3.3: in the `--placeholder` bullet, after the step-19 text: the marker check
  (5.1 rules 1-6 in short), the wait (`RESTART_WAIT` 180 s, `RESTART_POLL` 2 s, exit 4
  silent until the deadline, other statuses as the retry loop), its two lines, the input
  discard, the fallback to `No session yet`. Exit-status bullet: unchanged meaning;
  add that a wait that runs out returns to the placeholder (exit 0 after leaving it).
- DESIGN 3.10: a paragraph **The tab's marker**: folder, file name (SHA-256 of
  `HOST\0WORKSPACE`), the JSON object, private to tidepool and not a contract, written
  before each `--restart`, removed after `refused`, `no_session` or a no-document exit 1,
  10-minute expiry, the warning line when it cannot be written.
- DESIGN section 3 code-layout paragraph: "Step 21 adds `restartmark.py` (the restart
  marker `restart` writes and `attach` consumes)."
- MAC-CHECKS: 6.4.

## 6. Tests

### 6.1 Fakes, fixtures and helpers

- **`tests/fakes/fake_host.py`, `log_dir` (new, opt-in).** In `run_scenario`, when the
  entry has `"log_dir": PATH`, log before anything else
  `{"role": role, "log_dir": PATH, "files": {NAME: TEXT, ...}}` for every regular file
  in `PATH` (sorted by name; `{}` when `PATH` is missing). Works in routed and sequence
  scenarios, since both call `run_scenario`. A scenario without the key is unchanged.
- **Markers in tests** are built with `restartmark.marker_path`/`marker_text` from the
  test's `FakeHosts.env()` (so `HOME` is the fake home). A marker that must appear while
  the tab's attach runs is put there by the fake's first entry
  `{"write_file": {"path": P, "text": T}, "exit": 0}` (`ask` may be combined), with the
  folder created by the test first; `T` uses `now=datetime.now(timezone.utc)`.
- **Fake time (in-process).** A small clock object: `clock()` returns `t`; `sleep(d)`
  appends `d` to a list, adds `d` to `t`, and raises `AssertionError` after 1000 calls
  (so a broken deadline fails rather than hangs). `now()` returns `BASE + t seconds`,
  `BASE` a fixed aware UTC time with no microseconds. In-process tests write the marker
  themselves before calling `run_attach`, with `marker_text(..., now=BASE)`: its
  `written_at` equals the first attempt's start, so rule 6 holds, and it expires at
  `BASE + 600 s`. P1 writes it with `now=BASE - 5 s` instead; the expired case with
  `now=BASE - 700 s`.
- **In-process `run_attach`.** Host from `load_config` of a `FakeHosts` config;
  `env=fh.env()`; `stdin_fd` the read end of an `os.pipe()` holding the bytes the test
  types, write end closed; `out`/`err` `io.StringIO`. Fake exits only (no `ask`): the
  child inherits the test's fd 0 and must not read it.
- **Subprocess boot for constants.** A pty test that needs a different `RESTART_POLL`
  runs `[sys.executable, "-c", "import sys, tidepool.attach as a; a.RESTART_POLL = "
  "float(sys.argv[1]); from tidepool.cli import main; sys.exit(main(sys.argv[2:]))",
  "1.5", "attach", ...]` with `cwd=ROOT`.
- Fixtures: none new. `tests/fixtures/restart/` already has `restart-restarted.json`,
  `restart-refused.json`, `restart-no-session.json`, `restart-failed.json`.
- Every pty test is bounded with `bound_test(self, 25)` (STEP-LOOP platform caveat).

### 6.2 Acceptance criteria and their proofs

| # | Criterion | Tests | Proof against |
|---|---|---|---|
| A1 | Restart writes a marker for a session before its `--restart` runs | `test_restart_marker.MarkerCliTest.test_marker_exists_when_restart_runs`: host-a with WEB and API, each `--restart` route has `log_dir` = the marker folder; the log shows WEB's marker present during WEB's run and API's during API's, and API's absent during WEB's run | real CLI, fake ssh/sandy |
| A2 | Marker content | `test_marker_content`: after a `restarted` run, the file at `marker_path(env, "host-a", WEB)` is one JSON line with `marker_version` 1, host, workspace, the sandbox name from the fixture, `written_at`/`expires_at` UTC `Z`, 600 s apart, `written_at` within the run's wall-clock interval | real CLI, fake hosts |
| A3 | Removed after `refused` and `no_session`; kept after `restarted` and `failed` | `test_removed_after_refused_and_no_session`, `test_kept_after_restarted_and_failed` (four sessions over two hosts, or separate runs) | real CLI, fake hosts |
| A4 | Removed after no-document exit 1; kept after ssh 255 (Question 4) | `test_refused_before_start_removes`, `test_transport_failure_keeps`; and `test_restart.NeverStoppedTest` table over every `restart_line` row of step 20 | real CLI; pure function |
| A5 | No marker without a restart | `test_no_marker_when_build_fails`, `test_no_marker_when_declined` (in-process `run_restart`, `readline` returns `"n"`), `test_no_marker_when_nothing_to_restart` | real CLI / in-process with fakes |
| A6 | Markers live only under tidepool's state folder; nothing under `~/.sandy` | `test_only_the_marker_folder_is_written`: after `--yes` restarts on two hosts, walk `fh.home`: every file is under `Library/Application Support/tidepool/restart-markers/`, `.sandy` does not exist | real CLI, temp HOME |
| A7 | A marker that cannot be written does not stop the restart | `test_marker_write_failure_warns`: `Library/Application Support/tidepool` is a regular file; the restart runs (log shows `--restart`), stderr has the warning line, exit 0 | real CLI |
| A8 | Exit 0 with a live marker: consumed, a line says it is waiting, reattaches without Enter; then exit 3 ends with 3 | `test_attach_restart.WaitTest.test_reattaches_without_enter` (in-process, marker written by the test as in 6.1, seq `[0, 3]`, stdin `"\n"` only): rc 3, 2 runs, marker gone, `err` has the wait line after "the session has ended", `out` is the first placeholder only; `CliTest.test_cli_reattaches` (subprocess, same); `test_attach_restart_pty.EnterTest.test_reattaches_without_enter`, `SelectTest.test_reattaches_without_focus` (`ask` entries; no key sent after the first answer; "Session ended" never in `raw`; select: `ON` and `OFF` each exactly once, `OFF` before the first `ask`; terminal restored) | in-process and real CLI, fake ssh; pty |
| A9 | The wait survives "no session" answers silently | `test_waits_through_no_session`: marker, seq `[0, 4, 4, 3]`: rc 3, 4 runs, sleeps `[2.0, 2.0]`, no "no session for" line, no placeholder after the first | in-process, fake time |
| A10 | No marker, expired, other host, other workspace: step 19's placeholder unchanged | `test_no_marker`, `test_expired_marker`, `test_other_host_marker`, `test_other_workspace_marker`: seq `[0, 0]`, stdin `"\n\n"` then EOF: 2 runs, rc 0, `out == render() + ("\n" + render(0)) * 2` with a `render` helper like `test_attach_ended`'s for the same arguments, no wait line; the foreign or dead marker is still on disk | in-process and one subprocess (`test_cli_no_marker_unchanged`) |
| A11 | Wait bounded (constant shortened); past it, the fallback placeholder | `test_wait_is_bounded`: `RESTART_WAIT` patched to 10, poll 2, marker, seq `[0, 4]` (4 repeats), stdin `"\n"` then EOF: runs = 1 + 6 (4s at t=0,2,4,6,8,10), sleeps `[2.0]*5`, `err` ends with `the session did not come back within 10 s`, `out` ends with `render(4)` (Question 1), rc 0 | in-process, fake time |
| A12 | Ctrl-C during the wait as while waiting today | `test_ctrl_c_in_wait_raises` (in-process: `sleep` raises `KeyboardInterrupt` on its first call → propagates out of `run_attach`); `test_attach_restart_pty.EnterTest.test_sigint_in_wait_exits_130` (boot `RESTART_POLL=30`, seq `[ASK→0 writing marker, 4]`; after the log has two ssh records and 0.5 s, `t.signal(SIGINT)`: exit 130, `tidepool: interrupted`, terminal restored) | in-process; real CLI on a pty |
| A13 | A marker is used once | `test_used_once`: marker, seq `[0, 0]`, stdin `"\n"` then EOF: 2 runs, `out` is `render() + "\n" + render(0)`, rc 0, the wait line once | in-process |
| A14 | Unreadable or malformed marker ignored, attach goes on | `test_malformed_markers` (subTests: not JSON, not an object, version 2, version `true`, missing `expires_at`, bad time text, expiry more than 600 s ahead, over 4096 bytes, non-UTF-8, a directory at the path): each gives A10's output and runs; `test_restartmark` covers each rule directly | in-process; pure |
| A15 | Existing tests unchanged except as named | the gate; `git diff --stat tests/` shows only `test_docs.py` and `fakes/fake_host.py` changed among existing files | real gate |
| P1 (added) | A marker written before the attempt began is not used (5.1 rule 6) | `test_marker_from_before_the_attach_is_ignored`: marker written by the test before `run_attach` with `now()` earlier than the attempt start → A10 output, marker left | in-process, fake time |
| P2 (added) | Transport failure during the wait retries as usual | `test_transport_failure_in_wait`: marker, seq `[0, 255, 3]`: rc 3, 3 runs, one `reconnecting in 1 s` line | in-process |
| P3 (added) | Typed input during the wait does not reach the session | `test_discards_before_each_wait_attempt` (in-process: `attach.discard_input` patched to record; called with `stdin_fd` once at the wait start and once per attempt in the wait); pty `EnterTest.test_typed_during_wait_is_dropped` (boot `RESTART_POLL=1.5`; seq `[ASK1 writing marker, 4, {"ask": "ready-2\n", "exit": 3}]`; after the log shows the second ssh record, send `b"zzz\r"`; expect `ready-2`, send `b"b\n"`: answers `["a", "b"]`) | in-process fake; real CLI on a pty |
| P4 (added) | Plain attach never reads markers | `test_plain_attach_ignores_marker`: no `--placeholder`, live marker, seq `[0]`: rc 0, 1 run, marker still there | in-process |
| P5 (added) | First-attach exit 4 is unchanged with a live marker (D37 as decided) | `test_first_gone_with_marker_ends`: marker, seq `[4]`: rc 4, 1 run, marker still there | in-process |
| P6 (added) | Local host (D27) | `test_local_host_reattaches`: marker, `add_local_sandy(sequence=[0, 3])`, `local = yes`: rc 3, 2 sandy runs | in-process, fake local sandy |
| P7 (added) | Marker module | `test_restartmark`: path stable for the same key, different for another host or workspace (and for `"a\0b", "c"` vs `"a", "b\0c"`-style splits), under `HOME/Library/Application Support/tidepool/restart-markers/`; `marker_text` round-trips; each rule of 5.1 (exactly at expiry is dead; `since` truncation: `since` 12:00:00.9 with `written_at` 12:00:00 is live, with 11:59:59 is not); write then consume True then False; consume of a dead marker leaves it; remove of a missing one is silent; consume when the folder is read-only returns False and keeps the file (skipped when `os.geteuid() == 0`); a surrogate in the workspace writes and consumes | pure / temp files |
| P8 (added) | Docs | existing `test_docs` with the count and `REQUIRED` edits | real CLI parser |

Faked: every host, ssh and sandy (fake executables), time (in-process), the terminal
(pseudo-terminal). Real: tidepool's CLI, `run_attach`, `run_restart`, the file writes,
JSON, hashing, termios handling.

### 6.3 What the fakes cannot prove

That sandy's attach really returns 0 when `--restart` stops the session (Question 2),
that 3 minutes is enough for a real `--start`, that iTerm2 tabs keep running through the
wait, and the macOS `Library` folder path. Mac checks below.

### 6.4 Mac checks (`docs/MAC-CHECKS.md`, section "tidepool restart")

Update **R3**'s Expect: after `y`, the tab shows `tidepool: ALIAS: the session has
ended`, then `tidepool: ALIAS: tidepool restart is restarting this session; waiting up to
3 minutes for it to come back (Ctrl-C to stop)`, and reattaches by itself; the
conversation is the same. Step 3 of its Run no longer presses Enter.

New, after R5, each with **Source**, **Run**, **Expect**, **If not**:

- **R6. A tab reattaches by itself after a restart** (Source `21.M1`). Run: attach the
  scratch session in its tab (`attach = enter`); in another terminal
  `tidepool restart ALIAS:NAME --yes`. Expect: the two lines above, no placeholder, the
  tab attached again within about a minute without a key; `ls ~/Library/Application\
  Support/tidepool/restart-markers/` is empty afterwards. If not: record the tab's last
  lines, **including whether it printed `the session has ended` or `no session for`**
  (sandy's 0 or 4: Question 2).
- **R7. Ending a session by hand still shows "Session ended"** (Source `21.M2`). Run:
  right after R6, `/exit` in the agent. Expect: `Session ended. Press Enter to reattach,
  or Ctrl-D to close.`, no wait line.
- **R8. The same with attach = select** (Source `21.M3`). Run: with `attach = select` and
  a refresh, select the scratch tab (it attaches), then `tidepool restart ALIAS:NAME
  --yes` from another terminal, staying on the tab. Expect: as R6, the tab reattaches
  with no key and no click, and no `[I`/`[O` appears.

Add result rows `| R6 | |`, `| R7 | |`, `| R8 | |` after `| R5 | |` in Results.
`tests/test_docs.py`: count `83`, `REQUIRED` `+ ["21.M%d" % i for i in range(1, 4)]`,
comment `21.Mn: steps/21 section 6.4`. Commands in Run blocks must parse with the real
parser (`test_command_lines_parse`): `tidepool restart ALIAS:NAME --yes` does.

## 7. Verification

1. Gate: `make check` (timeout 600000 ms). Before planning: 1217 tests, OK.
2. Focused: `python3 -m unittest tests.test_restartmark tests.test_attach_restart
   tests.test_attach_restart_pty tests.test_restart_marker tests.test_attach
   tests.test_attach_ended tests.test_attach_ended_pty tests.test_attach_select_pty
   tests.test_restart tests.test_restart_cli tests.test_docs -v`.
3. `git diff --stat` against `e548c11`: only the files in section 3; among existing
   tests only `tests/test_docs.py` and `tests/fakes/fake_host.py`, and their diffs are
   additive as named.
4. Python 3.9: the gate's `test_python_floor` parses every file; check by eye that
   `restartmark.py` uses no 3.10+ API (no `datetime.UTC`, no `X | Y` at runtime).
5. Grep: no `.sandy` path in `restartmark.py`; `attach.py` imports `restartmark`, not
   `restart`.
6. Mutations worth trying (each should turn a named test red):
   - write the marker after `run_sandy` instead of before → A1;
   - skip `remove_marker` for `refused` → A3; remove it after `restarted` → A3;
   - drop the exit-1 branch of `never_stopped` → A4;
   - `consume_marker` reads but does not remove → A13 (the second 0 waits again);
   - ignore `expires_at` → A10 expired; ignore `host` → A10 other host;
   - drop rule 6 (`since`) → P1;
   - in `attach_loop`, ignore the deadline → A11 fails via the fake sleep's 1000-call
     guard, not a hang;
   - treat 4 as "wait" without a marker (`wait_for_session` always on) → existing
     `test_attach_ended.test_gone_after_return_returns` and A10;
   - consult the marker on a first exit 4 → P5;
   - drop the `discard_input` calls → P3;
   - after the deadline return to `render(0)` → A11 (Question 1's choice).
7. Look at the README and DESIGN text against 5.5, and that DESIGN section 2 is
   untouched (`git diff docs/DESIGN.md` shows no change in lines 13-56).

## 8. Deviations

- **Keyed by host and workspace path, not sandbox name** (Question 3). The marker still
  records the sandbox name.
- **Removed also after a no-document exit 1** (Question 4), by the Decided bullet's own
  reason.
- **The wait-out fallback is `No session yet`, not `Session ended`** (Question 1),
  following the Decided bullet ("step 19's placeholder") over the acceptance line's
  wording.
- **A marker counts only if written during the attempt that ended** (5.1 rule 6), an
  addition no brief line asks for; it prevents a stale marker from making a later,
  unrelated end of session wait.
- **The marker code is in a new module, `tidepool/restartmark.py`**, not in
  `tidepool/restart.py` as the Build line says, so `attach` (every tab) does not import
  the restart machinery. `restart.py` writes and removes markers through it, as built.
- **`tests/test_docs.py` and `tests/fakes/fake_host.py` are edited** (additively), which
  the brief does not name; every step that added Mac checks or fake features did the same.
- **The wait bounds only "no session" answers**; network failures during it retry
  without limit as every attach does (5.2). "At most about 3 minutes" is read as "waits
  for the session at most 3 minutes".

## 9. Out of scope

- Exit 4 with a live marker (Question 2): only if the operator amends D37.
- `tidepool restore` (step 22), and any marker for restored sessions.
- A busy check or a notice to agents before a restart (tidepool#55).
- Pruning old markers, a `--state-dir` for `attach`/`restart`, and showing the wait in
  the tab title or the iTerm2 script.
- Any change to the plan text, report lines or exit status of `tidepool restart`.

## Operator answers (2026-12-28)

1. **Placeholder after the wait runs out:** "No session yet" (step 19's placeholder for this state), as the plan recommends. This replaces the brief acceptance line's "Session ended" for the expired-wait case only; no marker, an expired marker, or one for another session still gives step 19's behaviour unchanged.

## Orchestrator note (2026-12-28)

The plan's decision 2 (exit 4 instead of 0) is built as D37 says, exit 0 only. D37 is unchanged; Mac check R6 records which code the tab saw.
