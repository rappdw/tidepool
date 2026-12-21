# Step 18: Attach on tab select

Planned 2026-12-17 against `build` at `6f6baad` (branch `step-18-attach-on-tab-select`).

**Read this first.**

- **The step can be built as briefed, with the preferred mechanism: focus reporting
  (DECSET 1004), handled entirely inside the placeholder.** The iTerm2 script, the layout
  and `layout_version` are not changed. Section 2 of `docs/DESIGN.md` is not changed.
- **One behaviour the operator should know (not a section 2 change, but it shapes D35 in
  practice):** iTerm2 sends a focus report only when a session's focus *changes* while
  reporting is on, and never when reporting is turned on. So the tab that is already
  shown when its placeholder starts (normally the last tab opened when the window opens)
  does **not** attach by itself. It attaches when it is selected again, when iTerm2 or its
  window becomes active again, or on Enter. Its last line says so. Conversely, a tab that
  *becomes* shown without a click (iTerm2 selects a neighbour when the shown tab is
  closed, including the step 13 close of ended quick-phase tabs) does attach, because to
  iTerm2 that is a selection. Both fit D35's own words ("the first time the tab is
  selected (shown in the tidepool window while iTerm2 is active)") and the brief's Mac
  check (1) ("at most the one tab shown"). Section 9 lists options if the operator wants
  the shown tab to attach on open.
- **One existing test file is edited, as in steps 10 to 17:** `tests/test_docs.py` (the
  Mac-check count `63` becomes `69`, `REQUIRED` gains `18.M1` to `18.M6`, the source
  comment gains `18.Mn: steps/18 section 6.4`). No other existing test, fake or fixture
  changes. `tests/fakes/pty_driver.py` is **not** edited; a new helper is added beside it.
- **With `attach = enter` (and with no key) every byte `tidepool iterm` writes is what it
  writes today,** and `tidepool attach` without the new option behaves exactly as today
  (cooked terminal, nothing written to the terminal beyond the placeholder text,
  SIGHUP's default action).

## 1. Outcome

- `tidepool.conf` accepts `[iterm] attach = enter | select` (default `enter`). Anything
  else is a configuration error (exit 2) naming the key and the allowed values.
- `tidepool attach` gains `--on-select`, accepted only with `--placeholder`. With it, the
  placeholder puts the terminal in a non-canonical, no-echo mode, turns on focus
  reporting, and connects on the first focus-in report (`ESC [ I`) or Enter. It ignores
  focus-out, every other escape sequence (arrow keys, a partial or lone `ESC`) and other
  text. Before connecting it turns focus reporting off, waits (bounded) until the
  terminal has confirmed it processed that, discards every byte read meanwhile, and
  restores the terminal settings. Focus reporting is turned off and the settings are
  restored on every exit path: connect, Ctrl-D or end of input, Ctrl-C, SIGHUP, an error.
- With `attach = select`, `tidepool iterm` writes `--on-select` into each profile's
  `Command` directly after `--placeholder`. Nothing else in any profile, the layout or the
  state document changes. With `enter` or no key, output is byte for byte as today.
- In select mode the placeholder's last line is
  `Attaches when you switch to this tab; press Enter to attach now, or Ctrl-D to leave.`
  The D24 warning is printed as before, but does not stop the attach.
- README, DESIGN 3.2, 3.3 and 3.5, and six new Mac checks (T22 to T27) describe it.

## 2. Findings

### 2.1 iTerm2 focus reporting (read from iTerm2's source, 2026-12-17)

Source: `https://github.com/gnachman/iTerm2`, `master` at
`a3adabc47d1b85f174519bf555838421b7cd9072` (2026-12-16, `version.txt` `3.7.%(extra)s`),
sparse-cloned into the planner's scratch folder. iTerm2's user documentation does not
say when focus reports are sent; only the source does. Dan runs a 3.7.x release; the
code below is long-standing (the `windowDidBecomeKey` focus loop carries a 2013 bug
comment), but his exact build could not be checked here, so the Mac checks confirm it.

1. **Turning it on.** `VT100Terminal.m` (DECSET handling, `case 1004`):
   `self.reportFocus = mode && [_delegate terminalFocusReportingAllowed];`.
   `terminalFocusReportingAllowed` returns the advanced setting
   `focusReportingEnabled` (`iTermAdvancedSettingsModel.m`: default **YES**, "Apps may
   turn on Focus Reporting"). If the operator has turned that off, DECSET 1004 is
   ignored and select mode never fires; Enter still works. `setReportFocus:` only marks
   state dirty and dismisses an announcement: **no report is sent when reporting is
   turned on.**
2. **What is sent.** `VT100Output.m` `reportFocusGained:` writes `ESC [ I` (gained) or
   `ESC [ O` (lost), nothing else.
3. **When it is sent.** `PTYSession.m` `setFocused:` returns early if focus reporting is
   temporarily disabled, the password manager is open, **`focused == _focused` (no
   change)**, or the session is a tmux gateway; otherwise it records `_focused` and, only
   if `terminalReportFocus` is on, writes the report. `_focused` is tracked whether or not
   reporting is on. So a session that was already focused before its program turned
   reporting on gets nothing until its focus changes.
4. **Callers of `setFocused:`** (all in `sources/TerminalView/`):
   - `PseudoTerminal.m` `tabView:didSelectTabViewItem:` ends with
     `for (PTYSession *s in [self allSessions]) [s setFocused:(s == activeSession)];`,
     **not** conditional on the window being key. Selecting a tab gives its session
     focus-in and every other session in that window focus-out.
   - `PseudoTerminal.m` `windowDidBecomeKey:`: every session of the window,
     `setFocused:(aSession == [self currentSession])`. When iTerm2 becomes active again,
     or the operator moves from another iTerm2 window to this one, the shown tab of this
     window gets focus-in (its `_focused` was cleared when the window resigned key).
   - `PseudoTerminal.m` `windowDidResignKey:`: every session `setFocused:NO` (focus-out).
   - `PTYTab.m` (active session changes, split panes): only when the tab is current in
     the key window. tidepool tabs have one session each.
5. **Opening tabs through the API.** `iTermAPIHelper.m` `apiServerCreateTab:`: when
   `select_tab` is not given (tidepool's script never gives it), "preserve the historical
   behavior of selecting the new tab and ordering its window front". Each new tab is
   selected as it is created, before its placeholder has started (the profile's command
   is `/usr/bin/env ... tidepool attach ...`, a Python start of a tenth of a second or
   more, and iTerm2 parses its output asynchronously). Creating the next tab moves
   selection on, so the earlier one gets at most a focus-out, which is ignored.
6. **Grouping.** `create_tab_group` and `add_tab_to_group` (`PseudoTerminal.m`
   `apiCreateTabGroupWithCompletion:...`, `apiAddTabToGroupWithCompletion:...`) reorder
   tabs through `applyTabOrder:`/`moveTabAtIndex:toIndex:`, whose comment says "Moving the
   selected tab reselects it": the same tab, so `_focused` does not change and nothing is
   sent. No path found that selects another tab during regrouping.
7. **DA1 as a fence.** `VT100Terminal.m` `case VT100CSI_DA` answers `ESC [ c` with
   `ESC [ ? ... c` (`VT100Output.m` `reportDeviceAttribute:`), after a forced sync
   (`VT100ScreenMutableState+TerminalDelegate.m`: "All reports go through
   -terminalShouldSendReport: ... force a sync"). Output is executed in order, so once the
   reply arrives the DECRST 1004 written before it has been executed, and no further
   focus report can be generated. Every terminal answers DA1; few promise DECRQM, so DA1
   is the fence.
8. **Leaving reporting on.** `PTYSession.m` `maybeResetTerminalStateOnHostChange:` offers
   to turn off focus reporting left on when the remote host changes. Turning it off
   before connecting avoids that announcement and any stray reports to sandy's tmux.

**What this means for tidepool, recorded for Mac check T22:**

| Event | What the placeholder gets | Attaches? |
|---|---|---|
| Operator clicks a tab title (another tab was shown) | focus-in | yes, that tab |
| Clicking the tab already shown, or into its text | nothing (no change) | no; Enter |
| Window opens (quick phase or refresh) | each new tab is selected before its placeholder listens; then focus-out as the next tab opens | **none, normally**; a tab whose focus changes after it started (see next rows) would |
| `bring_to_front` after opening, window already key | nothing | no |
| iTerm2 becomes active again (Cmd-Tab back), or the tidepool window becomes key from another iTerm2 window | focus-in to the window's shown tab only | the shown tab, if still at its placeholder |
| The shown tab is closed (by the operator, or the step 13 close of ended tabs) | iTerm2 selects a neighbour: focus-in to it | yes, the newly shown tab |
| A refresh opens tabs while the operator is in another app | as "window opens"; then the return to iTerm2 is "becomes active" | the shown tab, on return |
| Tabs never shown | at most focus-out | never |

So **when the window opens, normally no tab attaches**; at most the one shown, when a
focus change reaches it after its placeholder started (a slow window activation, or the
operator switching apps meanwhile).

**Mechanism chosen: focus reporting in the placeholder.** Reasons: it needs no keystroke
sent from outside (so nothing can ever type Enter into an attached agent); it works
without the iTerm2 script running; it needs no layout change; it is testable on a
pseudo-terminal. The fallback (the script acting on `FocusMonitor` tab-selection events
and sending text) was not needed and is not built.

### 2.2 The code as it is (`6f6baad`)

- `tidepool/attach.py`: `run_attach(host, workspace, *, placeholder, started_at,
  attached_clients, name, env, out, err, stdin_fd)` prints `render_placeholder(...)`, then
  `wait_for_enter(stdin_fd)` reads one byte at a time in the terminal's existing
  (canonical) mode: `\n` connects, `b""` or `OSError` leaves. In canonical mode the line
  discipline holds `ESC [ I` until a newline and echoes it, so select mode **must** leave
  canonical mode. `_save_terminal`/`_restore_terminal` (TCSADRAIN) already exist for
  `run_attempt`.
- `tidepool/cli.py` `_attach`: `parser.error("--name, --started-at and --attached-clients
  need --placeholder")` (exit 2). Tests check it with `assertIn("--placeholder", ...)`.
  `main` turns `KeyboardInterrupt` into `tidepool: interrupted`, exit 130. SIGHUP has its
  default action; `tests/test_attach_cli.py` `test_hangup_at_placeholder_leaves` expects
  `-SIGHUP` and no ssh run.
- `tidepool/config.py` `parse_config`: `[iterm]` keys are `parent_profile`,
  `ungrouped_group`, `activity_poll`; unknown keys are an error. `display_name` is the
  precedent for an exact-match enumerated value. configparser strips surrounding
  white space from values; `attach =` gives `""`.
- `tidepool/iterm.py` `attach_argv(tidepool_command, session, config_path, path)` builds
  `[env PATH=..] tidepool attach [--config=..] --placeholder --name=.. [--started-at=..]
  [--attached-clients=..] -- HOST WORKSPACE`. `render_iterm` takes keyword settings;
  `cli._iterm` passes `config.*`. Golden files: `tests/fixtures/iterm/profiles-grouped.json`
  and `layout-grouped.json` (`tests/test_iterm.py` `GoldenTest`, rendered with no
  `path_env`, no `config_path`).
- `tests/fakes/pty_driver.py` closes the slave after spawning, so it cannot read the
  terminal settings afterwards; a new helper keeps it.
- `tests/fakes/fake_host.py`: the `ask` scenario prints text and reads one line from fd 0
  byte by byte, logging `{"role": "ssh", "answer": ...}`. That is how a test proves no
  focus byte reached the "session".

### 2.3 Python (checked on the local 3.13; the 3.9 API is the same)

- `tty.setcbreak` defaults to `TCSAFLUSH`; `tty.cfmakecbreak` exists only from 3.12, and
  its handling of `ICRNL` changed across 3.12 releases. **Do not use `tty`**: set the
  flags by hand with `termios` (clear `ECHO` and `ICANON` in `lflag`, `cc[VMIN] = 1`,
  `cc[VTIME] = 0`, keep every other flag, including `ISIG` and `ICRNL`).
- In non-canonical mode `VEOF` is not special: Ctrl-D arrives as byte `0x04`. `ISIG`
  stays on, so Ctrl-C still raises SIGINT (`KeyboardInterrupt`). With `ICRNL` on, Enter
  (CR) arrives as LF; treat both as Enter anyway.
- `signal.signal` works only in the main thread; the SIGHUP handler is installed by
  `run_attach` (main thread), not by the lower-level wait function, so that function can
  be driven from a test thread.

### 2.4 Not checkable here

iTerm2 itself (focus reports on Dan's build, the window-open race, app activation, the
advanced setting), and timing ("within a second"). These are Mac checks T22 to T27.

## 3. Files

| File | Change |
|---|---|
| `tidepool/config.py` | `ATTACH_MODES = ("enter", "select")`, `DEFAULT_ATTACH = "enter"`; `[iterm] attach` parsed; `Config.attach: str = DEFAULT_ATTACH` (last field). |
| `tidepool/attach.py` | Escape-sequence parser, `wait_for_select`, terminal handling for select mode, `render_placeholder(..., on_select=False)`, `run_attach(..., on_select=False)` with the SIGHUP handling. `wait_for_enter` unchanged. |
| `tidepool/cli.py` | `attach --on-select`; usage check; pass it to `run_attach`; `_iterm` passes `attach_mode=config.attach`. |
| `tidepool/iterm.py` | `attach_argv(..., on_select=False)`; `render_iterm(..., attach_mode=None)`. |
| `tests/fakes/pty_terminal.py` (new) | A pseudo-terminal helper that keeps the slave fd so tests can read the terminal settings, records raw bytes, sends bytes and signals. Not a test module. |
| `tests/test_attach_select.py` (new) | Parser, `wait_for_select` on pipes and on an in-process pty, placeholder text, CLI usage. |
| `tests/test_attach_select_pty.py` (new) | `tidepool attach --placeholder [--on-select]` end to end on a pty with the fake ssh. |
| `tests/test_iterm_attach_mode.py` (new) | Config key, `render_iterm` and `tidepool iterm` with each mode. |
| `tests/test_docs.py` | Count 63 → 69; `REQUIRED` += `18.M1`..`18.M6`; comment line. |
| `README.md` | See 8. |
| `docs/DESIGN.md` | 3.2, 3.3, 3.5 as in 8. Section 2 untouched. |
| `docs/MAC-CHECKS.md` | T22 to T27 after T21, and six Results rows after T21's. |

No change to `tidepool/iterm_tabs.py`, `install.sh`, the layout, fixtures, or any other
test.

## 4. Interfaces

### 4.1 Configuration (DESIGN 3.2)

```ini
[iterm]
# enter (default): a tab attaches when you press Enter in it
# select: a tab attaches the first time you switch to it
attach = select
```

`attach` must be exactly `enter` or `select` (case-sensitive; configparser has already
dropped surrounding spaces). Otherwise `ConfigError(path, "[iterm]: attach must be enter
or select, not " + repr(raw))`; every command reports it as `tidepool: PATH: [iterm]:
attach must be enter or select, not 'Select'`, exit 2. The `[iterm]` unknown-key check
gains `attach`.

### 4.2 `tidepool attach` (DESIGN 3.3)

```
tidepool attach [--config PATH] [--placeholder [--on-select] [--name NAME] [--started-at TIME] [--attached-clients N]] [--] HOST WORKSPACE
```

- `--on-select` (`store_true`, dest `on_select`), help: `with --placeholder: also attach
  when the terminal reports focus (the tab is selected)`.
- Without `--placeholder`, any of `--name`, `--started-at`, `--attached-clients`,
  `--on-select` gives `parser.error("--name, --started-at, --attached-clients and
  --on-select need --placeholder")`: exit 2, nothing gathered or run.
- Exit statuses unchanged: 0 after leaving (also Ctrl-D or end of input in select mode),
  130 after Ctrl-C at the placeholder, death by SIGHUP after a hang-up at the placeholder
  (in both modes), otherwise as 3.3.

### 4.3 `tidepool/attach.py`

```python
FOCUS_ON = "\x1b[?1004h"
FOCUS_OFF = "\x1b[?1004l"
DA_QUERY = "\x1b[c"            # primary device attributes: the fence
SYNC_TIMEOUT = 1.0             # seconds to wait for the DA reply
SEQ_MAX = 32                   # longest escape sequence kept before it is dropped

SELECT_PROMPT = ("Attaches when you switch to this tab; press Enter to attach now, "
                 "or Ctrl-D to leave.\n")

# Events of the input parser
ENTER, FOCUS_IN, LEAVE, DA_REPLY = "enter", "focus-in", "leave", "da-reply"

class InputParser:
    """Turns the bytes typed at (or reported to) the placeholder into events. Pure."""
    def feed(self, byte: int) -> Optional[str]: ...

def render_placeholder(alias, workspace, started_at, attached_clients, tz=None,
                       name=None, on_select: bool = False) -> str: ...

def wait_for_select(fd: int = 0, out: TextIO = sys.stdout,
                    sync_timeout: float = SYNC_TIMEOUT) -> bool:
    """True to connect (focus-in or Enter), False to leave (Ctrl-D, end of input,
    a read error). Restores the terminal before returning or raising."""

def run_attach(host, workspace, *, placeholder=False, on_select=False, started_at=None,
               attached_clients=None, name=None, env=None, out=sys.stdout,
               err=sys.stderr, stdin_fd=0) -> int: ...
```

Names other than the public ones above are the implementer's.

`render_placeholder(..., on_select=True)` is the same text as today except that the last
line `Press Enter to attach, or Ctrl-D to leave.\n` is replaced by `SELECT_PROMPT`. With
`on_select=False` it is byte for byte today's.

### 4.4 `tidepool/iterm.py` and `tidepool iterm` (DESIGN 3.5)

```python
def attach_argv(tidepool_command, session, config_path=None, path=None,
                on_select: bool = False) -> List[str]
def render_iterm(document, *, ..., attach_mode: Optional[str] = None) -> Rendered
```

- `attach_argv(on_select=True)` inserts `"--on-select"` directly after `"--placeholder"`.
- `render_iterm`: `attach_mode` `None` or `"enter"` writes today's profiles; `"select"`
  passes `on_select=True` for every session; anything else raises `ValueError`. The
  skip check (control characters, `$$`, `\1`) runs on the argv as built, unchanged. The
  layout is not affected by `attach_mode`.
- `cli._iterm` passes `attach_mode=config.attach`.

Profile `Command` in select mode, for example:
`/usr/local/bin/tidepool attach --placeholder --on-select --name=alpha -- host-c /w`.

## 5. Behaviour and edge cases

### 5.1 The parser (`InputParser.feed`)

State: idle, or inside an escape sequence (the bytes so far, starting with `ESC`).

Idle:
- `\n` (0x0A) or `\r` (0x0D): `ENTER`.
- `0x04` (Ctrl-D): `LEAVE`.
- `ESC` (0x1B): start a sequence; no event.
- Anything else (text, other control bytes, bytes ≥ 0x80): no event.

In a sequence (first byte after `ESC`):
- `[`: a CSI; keep collecting. `O`: an SS3; the next byte (0x20–0x7E) ends it.
- Any other byte 0x20–0x7E: a two-byte sequence (Alt+key); it ends, no event.

In a CSI: parameter bytes 0x30–0x3F and intermediate bytes 0x20–0x2F are collected; a
final byte 0x40–0x7E ends it. When it ends: exactly `ESC [ I` is `FOCUS_IN`; a CSI whose
first parameter byte is `?` and whose final byte is `c` is `DA_REPLY`; every other
(`ESC [ O` focus-out, `ESC [ A` and the other arrows, `ESC [ 1 ; 5 A`, ...) is no event.

In any sequence state, a byte 0x00–0x1F or 0x7F (including `ESC`, CR, LF, Ctrl-D) ends
the sequence unfinished (dropped, no event) and **is then handled again from idle**. So
`ESC` then Enter connects, `ESC` then Ctrl-D leaves, `ESC ESC [ I` is a focus-in. A byte
≥ 0x80 inside a sequence drops the sequence and itself. A sequence that reaches
`SEQ_MAX` bytes without ending is dropped and the parser returns to idle.

A lone `ESC`, `ESC [` or any unfinished sequence never produces `ENTER` or `FOCUS_IN` by
itself, however long the wait.

### 5.2 `wait_for_select(fd, out, sync_timeout)`

"Terminal" below means `os.isatty(fd)` and `termios.tcgetattr(fd)` succeeds.

1. If a terminal: save its attributes; set a copy with `ECHO` and `ICANON` cleared,
   `VMIN` 1, `VTIME` 0 (`TCSANOW`; input already typed is kept, so an early Enter still
   counts); then write `FOCUS_ON` to `out` and flush. Order matters: non-canonical and
   no echo first, so a report is never echoed or held in a line.
2. Loop: `os.read(fd, 1)`. `b""` or `OSError`: leave. Feed the byte; `ENTER` or `FOCUS_IN`:
   connect; `LEAVE`: leave; `DA_REPLY` or nothing: continue.
3. **Connect or leave (normal ends), on a terminal:** write `FOCUS_OFF + DA_QUERY`, flush,
   then read one byte at a time (with `select` and a deadline of `sync_timeout` seconds),
   feeding a fresh parser, until it yields `DA_REPLY`, or `b""`/`OSError`, or the
   deadline passes. Every byte read here is discarded. On the deadline, also
   `termios.tcflush(fd, termios.TCIFLUSH)` (the fence did not come back, so whatever is
   queued might be a report). Bytes after the reply are not read: they were typed after
   reporting stopped and go to the session, as type-ahead after Enter does today.
4. **Every path** (normal, `KeyboardInterrupt`, the SIGHUP exception, any other
   exception), in a `finally`, on a terminal: if `FOCUS_OFF` has not been written yet,
   write and flush it (errors ignored); on an abnormal path, `tcflush(TCIFLUSH)` (errors
   ignored); restore the saved attributes with `TCSADRAIN` (errors ignored). Each clean-up
   step is attempted even if an earlier one failed. On a dead terminal (the tab was
   closed) every step fails quietly.
5. Not a terminal (a pipe, a file): no attribute change, nothing written to `out` by this
   function, no fence; the parser still runs on the bytes, so `ESC [ I` from a pipe
   connects. This is what the unit tests with pipes use.

### 5.3 `run_attach` in select mode

- `placeholder and on_select`: print `render_placeholder(..., on_select=True)`; install a
  SIGHUP handler that raises a private exception; call `wait_for_select(stdin_fd, out)`;
  put the previous SIGHUP handler back (in a `finally`). If the private exception
  arrived: set SIGHUP to `SIG_DFL` and `os.kill(os.getpid(), SIGHUP)`, so the process dies
  of SIGHUP exactly as in enter mode (the terminal was already restored by step 4).
  `False`: return 0. `True`: the attach loop, as today.
- `placeholder` without `on_select`: today's code path, unchanged (no handler, no mode
  change, `wait_for_enter`).
- `on_select` is only reachable with `placeholder` (the CLI refuses it otherwise); if
  `run_attach` is called with `on_select=True, placeholder=False`, it ignores
  `on_select`.
- Connecting prints nothing extra: sandy's attach redraws the screen.

### 5.4 Things that are easy to get wrong

- Do not write `FOCUS_ON` before leaving canonical mode, and do not leave canonical mode
  in enter mode.
- Do not use `tty.setcbreak` (`TCSAFLUSH` drops input; 3.9 lacks `cfmakecbreak`).
- Do not read in chunks during the fence: bytes after the DA reply belong to the session.
- Do not search the input for `ESC [ I` as a substring: it must be a whole sequence from
  the parser, so `ESC [ 1 I` or `ESC [ ? I` never connects.
- A focus-in arriving while reading the fence (the operator clicked away and back) is
  discarded; the attach is already under way.
- The enter-mode SIGHUP test (`-SIGHUP`, nothing run) must keep passing: no handler in
  enter mode.
- `attach_argv` with `on_select=False` must return today's list exactly; the golden test
  is the proof.

## 6. Tests

`make check` runs everything. No test touches iTerm2, ssh, sandy, the network or a real
home. The pty tests skip only when no pty can be opened (as `tests/test_attach.py`
`TerminalTest` does).

### 6.1 Fakes

- **The fake `ssh`** (`tests/fakes/fake_host.py`, unchanged), with scenarios `exit=3`
  and `ask="ready\n", exit=3` (prints `ready`, reads one line from its stdin and logs it
  as `answer`).
- **`tests/fakes/pty_terminal.py` (new)**, `PtyTerminal(argv, env, cwd)`: opens a pty,
  starts the process with the slave as stdin, stdout and stderr and
  `start_new_session=True`, **keeps its own slave fd open** and records
  `termios.tcgetattr(slave)` before the start as `self.initial`. Methods: `send(bytes)`,
  `expect(bytes, timeout)` (on the raw byte stream, not decoded),
  `signal(sig)`, `wait(timeout) -> returncode`, `attrs()` (`tcgetattr` of the kept slave
  fd), `close()`. Because the slave stays open, end of file never arrives on the master;
  `wait` polls the process, as `PtyRun.wait` does.
- **Terminal answers** are written by the test itself: after `expect(FOCUS_OFF + DA_QUERY)`
  it sends `b"\x1b[?62;4c"`, playing iTerm2.
- Attribute comparison masks `PENDIN` in `lflag`, as `TerminalTest.test_attributes_restored`
  does.

### 6.2 Criteria and tests

| # | Criterion | Tests | Fake or real |
|---|---|---|---|
| 1 | `attach = enter`, `select` and no key load; `Select`, empty, other values are exit 2 naming the key and values | `test_iterm_attach_mode.ConfigTest.test_modes_load` (`enter`→`enter`, `select`→`select`, absent→`enter`); `.test_bad_values_refused` (`Select`, `SELECT`, `""`, `on`, `enter select`, `selected`: `ConfigError` whose message is exactly `[iterm]: attach must be enter or select, not '...'`); `CliTest.test_bad_value_exit_2` (`tidepool iterm` with `attach = Select`: exit 2, stderr contains `[iterm]: attach must be enter or select, not 'Select'`, no profiles file written) | real parser and CLI; fake hosts |
| 2 | With `enter` and with no key, profiles are identical to before | `test_iterm.GoldenTest` (unchanged, default); `test_iterm_attach_mode.RenderTest.test_enter_is_golden` (`attach_mode="enter"`: profiles and layout equal the two golden files byte for byte); `CliTest.test_enter_and_absent_identical` (`tidepool iterm` twice into two temp folders, config without the key and with `attach = enter`: the profiles files and layouts are byte-identical, and no `Command` contains `--on-select`) | real renderer and CLI |
| 3 | With `select`, each profile's command carries the option; nothing else changes | `RenderTest.test_select_only_adds_option` (for every profile of `grouped()`: `Command` contains ` --placeholder --on-select --name=`; replacing ` --on-select` with nothing gives the enter-mode `Command`; every other key equal; layouts equal); `RenderTest.test_select_command_parses` (un-escape `\\`, `shlex.split`, parse the words after `tidepool` with `build_parser()`: `on_select` true, `placeholder` true); `RenderTest.test_unknown_mode_raises`; `CliTest.test_select_written` (`tidepool iterm` with `attach = select`: every `Command` has `--on-select`; the layout equals the enter run's layout apart from `generated_at`) | real |
| 4 | Option refused without `--placeholder` | `test_attach_select.UsageTest.test_on_select_needs_placeholder` (exit 2, stderr names `--on-select` and `--placeholder`, fake log empty); existing `test_started_at_needs_placeholder`, `test_clients_needs_placeholder` still pass | real CLI, fake ssh |
| 5 | Parser: focus-in connects; focus-out, arrows, text, lone/partial ESC do not; Enter connects; Ctrl-D leaves | `test_attach_select.ParserTest.test_events` (table: `\x1b[I`→focus-in; `\n`,`\r`→enter; `\x04`→leave; `\x1b[O`, `\x1b[A`, `\x1bOA`, `\x1b[1;5A`, `\x1b[1I`, `\x1b[?I`, `abc`, `\x1b`, `\x1b[`, `\x1bx`, 40 bytes of `\x1b[1;1;1...` → no connect event; `\x1b[?62;4c`→da-reply; `\x1b\n`→enter; `\x1b\x04`→leave; `\x1b\x1b[I`→focus-in; `\x1b[I` split over three `feed` calls → focus-in on the last) | pure |
| 6 | `wait_for_select` on a fake stdin (pipe) | `WaitPipeTest`: `\x1b[I`→True, `\n`→True, `\x04`→False, `b""`→False, `\x1b[O`+EOF→False, `\x1b[A`+EOF→False, `abc`+EOF→False, `\x1b`+EOF→False, `\x1b[`+EOF→False; a closed fd → False; `out` (a `StringIO`) stays empty (not a terminal) | pure, pipes |
| 7 | Select mode on a pty: focus-in connects, the fake ssh runs once; focus is turned on before and off before the child; settings restored | `test_attach_select_pty.SelectTest.test_focus_in_connects`: spawn `attach --placeholder --on-select -- host-a /w` (`ask` scenario); expect `FOCUS_ON` after the prompt text; send `\x1b[I`; expect `FOCUS_OFF + DA_QUERY`; send the DA reply; expect `ready`; send `after\n`; exit 3; one ssh record; its `answer` is `after`; in the raw output `FOCUS_ON` precedes `FOCUS_OFF` which precedes `ready`; `attrs()` equals `initial` (PENDIN masked) | real attach CLI on a real pty; fake ssh |
| 8 | Enter connects in select mode | `SelectTest.test_enter_connects` (send `\r`; as 7) | as 7 |
| 9 | Focus-out, arrows, text, lone ESC do not connect; end of input leaves with exit 0, nothing run | `SelectTest.test_other_input_then_ctrl_d`: send `\x1b[O`, `\x1b[A`, `\x1bOB`, `hello`, `\x1b`, each followed by 0.3 s with no ssh record; then `\x04`: exit 0, no ssh record, `FOCUS_OFF` after `FOCUS_ON`, attrs restored. `SelectTest.test_partial_escape_then_ctrl_d` (`\x1b[`, 0.5 s, `\x04`: exit 0, nothing run) | as 7 |
| 10 | No unread focus bytes reach the session | `SelectTest.test_late_report_discarded` (after the query, send `\x1b[O` and the DA reply in one write; the fake's `answer` is exactly `after`); `SelectTest.test_no_reply_flushes` (no DA reply; send `\x1b[O` after the query; `ready` appears no sooner than 0.9 s after the query; `answer` is `after`) | as 7 |
| 11 | Ctrl-C at the placeholder: exit 130, focus off, settings restored | `SelectTest.test_ctrl_c` (after `FOCUS_ON`, `signal(SIGINT)`: exit 130, stderr `tidepool: interrupted`, `FOCUS_OFF` written after, attrs restored, nothing run) | as 7 |
| 12 | SIGHUP at the placeholder: dies of SIGHUP as in enter mode, focus off, settings restored | `SelectTest.test_hangup` (returncode `-SIGHUP`, `FOCUS_OFF` after `FOCUS_ON`, attrs restored, nothing run) | as 7 |
| 13 | An error restores the terminal | `test_attach_select.WaitPtyTest.test_error_restores` (in-process pty pair; `out` raises `RuntimeError` on its first write; `wait_for_select(slave, out)` raises it; slave attrs equal the saved ones) and `WaitPtyTest.test_focus_in_in_process` (a thread writes `\x1b[I`, then, after `out` has received the query, the DA reply: returns True; `out` text is `FOCUS_ON + FOCUS_OFF + DA_QUERY`; attrs restored; `ECHO` and `ICANON` were off while waiting, checked from the thread) | real pty, in process |
| 14 | Enter mode: focus-in does not connect; focus reporting never turned on; settings untouched | `EnterModeTest.test_focus_in_ignored` (spawn without `--on-select`; expect `Press Enter to attach`; send `\x1b[I`; 0.5 s, no ssh record; `signal(SIGHUP)`: `-SIGHUP`; raw output contains no `\x1b[?1004`; attrs equal `initial` throughout) | as 7 |
| 15 | Placeholder text | `PromptTest.test_select_last_line` (`render_placeholder(..., on_select=True)` ends with `SELECT_PROMPT` and equals the enter text with only the last line replaced, with and without the D24 warning); `test_select_warning_kept` (clients 1: `LEGEND` present); existing `test_attach.py` placeholder tests unchanged | pure |
| 16 | Existing tests pass unchanged except `test_docs.py` | `make check` | — |
| 17 (added) | Mac checks listed and complete | `test_docs` (count 69, sources `18.M1`..`18.M6`, Results rows) | docs |
| 18 (added) | README examples and option spans stay valid (`--on-select` is a real option; the new ini block loads) | existing `test_docs` tests | real parser |

### 6.3 Fake or real, summary

Real: the config parser, the renderer, the `tidepool attach` and `tidepool iterm`
commands, pseudo-terminals and terminal attributes. Fake: ssh (the fake host), the
terminal's answers (the test writes `ESC [ I`, `ESC [ O` and the DA reply as iTerm2
would). Not provable here: that iTerm2 sends those bytes at those moments (Mac checks).

### 6.4 Mac checks to add (`docs/MAC-CHECKS.md`, "iTerm2", after T21)

Each with **Source:**, **Run:**, **Expect:**, **If not:**, and a Results row. Common set-up
for T22 to T26: on a copy of the config, `TIDEPOOL_CONFIG=COPY`, add `attach = select`
under `[iterm]`, run `TIDEPOOL_CONFIG=COPY tidepool iterm` in a terminal, then close the
tidepool window and press the refresh key.

- **T22. Opening the window with attach = select.** Source: `18.M1`. Press the key with no
  tidepool window. Expect: the window opens; normally no tab attaches (every tab shows
  its placeholder, last line `Attaches when you switch to this tab; ...`); at most the
  tab shown attaches. `tidepool list` in a terminal shows no client count increased
  except, possibly, that tab's. If not: record which tabs attached and the iTerm2
  version.
- **T23. Selecting a tab attaches it.** Source: `18.M2`. Click another tab's title.
  Expect: it attaches within about a second, with no Enter. Then click the tab that was
  shown at open, after another: it attaches too. If not: check Settings > Advanced >
  "Apps may turn on Focus Reporting" is Yes; record it.
- **T24. Back to an attached tab.** Source: `18.M3`. In an attached tab, type a few
  characters at the agent's prompt without Enter, click another tab, click back. Expect:
  the prompt shows only what you typed; no `[I`, `[O` or blank line was added. If not:
  record what appeared.
- **T25. Switching apps.** Source: `18.M4`. With a placeholder tab shown, Cmd-Tab to
  another app and back; then with an attached tab shown, do the same. Expect: only the
  shown tab can attach (the placeholder one does, on return); no other tab attaches
  (`tidepool list` counts). If not: record which attached.
- **T26. Displacing a client.** Source: `18.M5`. Attach to a session in a separate
  terminal (`tidepool attach -- ALIAS WORKSPACE`), refresh, then click that session's
  tab. Expect: the placeholder shows `clients    1 !` and the warning, then attaches
  without Enter; the other terminal is detached (`tidepool attach` there exits 3 or
  reconnects, per A3). If not: record both terminals.
- **T27. attach = enter is unchanged.** Source: `18.M6`. Remove the key (or set
  `attach = enter`), run `tidepool iterm`, close the window, press the key, click tabs,
  switch apps. Expect: nothing attaches until Enter in a tab; `[I`/`[O` never appear in a
  placeholder; `grep -c on-select ~/Library/Application\ Support/iTerm2/DynamicProfiles/tidepool.json`
  prints `0`. If not: record it.

## 7. Verification

```sh
make check
python3 -m unittest -v tests.test_attach_select tests.test_attach_select_pty tests.test_iterm_attach_mode
python3 -m unittest -v tests.test_iterm tests.test_attach tests.test_attach_cli tests.test_docs
git diff --stat build -- tests/ | grep -v 'test_attach_select\|test_iterm_attach_mode\|pty_terminal'   # only tests/test_docs.py
git diff build -- tests/fixtures tidepool/iterm_tabs.py install.sh           # empty
git diff build -- docs/DESIGN.md | grep '^[-+]| D'                             # empty: section 2 untouched
grep -rn -- '--on-select' README.md docs/DESIGN.md docs/MAC-CHECKS.md          # documented
python3 -m tidepool attach --on-select -- host-a /w; echo $?                    # 2 (usage)
```

And by reading: `attach_argv` with `on_select=False` is unchanged; `wait_for_enter` is
unchanged; no `tty` import; every clean-up step in `wait_for_select` is in a `finally`
and tolerates errors; no committed file has a real name, host or path.

## 8. Documentation

- **README.**
  - *Configure*: a bullet for `attach` in `[iterm]`, with the ini block of 4.1, saying
    `enter` is the default and what `select` does, that it applies to tabs opened after
    the next refresh, and that the tab already shown when the window opens waits for
    Enter or for you to switch to it again.
  - *Open sessions in iTerm2* (the paragraph ending "attaches only when you press Enter")
    and *What a refresh does* ("nothing attaches until you press Enter"): add "or, with
    `attach = select`, until you switch to the tab".
  - *What `tidepool iterm` writes*: the profile runs `tidepool attach --placeholder`, with
    `--on-select` when `attach = select`.
  - *Attach from a terminal*: `--on-select` (focus reporting; Enter and Ctrl-D still
    work; the warning no longer stops the attach).
  - *The last attach wins*: with `attach = select`, switching to a tab is enough to
    displace another client; the placeholder still shows the warning, but there is no
    chance to back out. Keep "last attach wins" and "displace" in one paragraph.
  - *Troubleshooting*: select mode attaches nothing → iTerm2 Settings > Advanced > "Apps
    may turn on Focus Reporting" must be Yes; the tab shown at open needs Enter or a
    switch away and back.
- **DESIGN 3.2**: an `[iterm] attach` paragraph (values, exact match, error text, default,
  takes effect for tabs opened after the next refresh, D35).
- **DESIGN 3.3**: the synopsis of 4.2; a bullet for `--on-select` with 5.1 to 5.3 in
  brief (non-canonical mode, `FOCUS_ON`/`FOCUS_OFF`, focus-in or Enter connects, the DA1
  fence with its 1 s bound and flush, Ctrl-D as byte 0x04, restore on every path, SIGHUP
  re-raised), the select prompt, and the finding of 2.1 in two sentences (no report when
  reporting is turned on, so the shown tab waits; iTerm2 source read 2026-12-17).
- **DESIGN 3.5**: the `Command` row gains `[--on-select]` after `--placeholder`, written
  only for `attach = select`.
- **MAC-CHECKS**: 6.4.

## 9. Deviations

- **None from the brief.** The option is named `--on-select`, as the brief's example.
- **Behaviour the brief left to the planner, recorded here:** the tab shown when its
  placeholder starts does not attach until its focus changes (2.1). Options for the
  operator, none built: (a) accept it (the plan; the prompt says to press Enter or
  switch); (b) have the iTerm2 script, after opening the window, briefly select another
  tab and back, so the shown tab attaches on open (D35's "at most the one shown", but
  adds script work and a visible flicker); (c) ask iTerm2's maintainers for a report on
  enabling 1004 (outside this project).
- **Type-ahead in select mode:** bytes typed before the attach that were read while
  waiting for the fence are discarded (they may include focus reports). Enter mode keeps
  today's behaviour (`test_input_after_enter_reaches_session`).

## 10. Out of scope

- The iTerm2 script, the layout, and any tab-selection event handling (the fallback).
- Re-arming a placeholder after a session ends or is detached (D35: at most once).
- Changing open tabs when the setting changes (they keep their command until reopened).
- SIGTERM or other signals at the placeholder (unchanged default actions).
- A `tidepool attach` query of `--print-state` (open question 6).

## Operator answers (2026-12-17)

- The two behaviours in section 9 are accepted as planned (option (a)): the tab shown when the window opens does not attach by itself (it attaches on Enter, or when switched away from and back), and when the shown tab closes, the neighbour iTerm2 selects attaches as any selected tab does. No script-side tab switching, no suppression after a close.

## Orchestrator additions (2026-12-17)

- DESIGN 3.5, `Command` row: the `--on-select` sentence now follows the RUNPATH sentences (at the end of the cell), so "It is left out when `PATH` is unset ..." again refers to RUNPATH.
- `wait_for_select`'s flushes are now tested (`tests/test_attach_select.py`, `WaitPtyTest`): `test_deadline_flushes_queued_bytes` (bytes still queued when the fence times out are gone), `test_error_flushes_queued_bytes` (same on the abnormal path), and `test_reply_in_time_keeps_later_bytes` (no flush when the reply came). The first two fail with the `tcflush` calls removed. The deadline test replaces `_fence` with a stand-in that queues a byte and reports a timeout; the flush and the terminal are real.
- Round 2: `queued_after` in `tests/test_attach_select.py` was flaky (one `os.read` could return before the line discipline delivered the newline). It now reads, with `select` and a 5 s bound, until the newline arrives; the three flush tests share it. `WaitPtyTest` ran 100 times in isolation: 0 failures. `test_focus_in_in_process` now runs `wait_for_select` in a daemon thread with a 10 s join, so a regression fails instead of hanging the gate.

## Orchestrator additions (2026-12-21)

CI on macOS-15 / Python 3.9 hung after `WaitPipeTest.test_table`; the ubuntu jobs passed.

**Changes.**
- Every pty test now has a watchdog: `bound_test(case, seconds)` in `tests/fakes/pty_terminal.py` (SIGALRM in `setUp`; the handler raises `AssertionError` naming the test, which interrupts a blocked `os.read`, `select` or terminal call). `WaitPtyTest` uses 20 s, `tests/test_attach_select_pty.py` 25 s. `PtyTerminal.expect`/`wait` defaults are 10 s/15 s. Checked: a deliberate `os.read` on an idle pty fails after the bound instead of hanging.
- `WaitPtyTest` no longer writes input to the master before calling `wait_for_select`. A helper thread writes it after `FOCUS_ON` is in `out` (the function has by then left canonical mode), so no test depends on how a platform carries typed-ahead input across the canonical to non-canonical switch. `test_error_flushes_queued_bytes` now provokes the error from a patched `InputParser.feed` after four bytes are queued ("a" is read, "bcd" must be flushed). The deadline and error flush tests still fail with the `tcflush` calls removed. `WaitPtyTest` ran 100 times: 0 failures (Linux).
- Product code is unchanged. The only wait with no bound is the main read loop, which waits for the user (intended); the fence is a `select` with a deadline, and the cleanup steps are tolerant.

**Likely cause (not proven).** The log shows no `test_deadline_flushes_queued_bytes ... ` line, but unittest prints that line before the test body, so either the CI log lost it or the hang was in the first `WaitPtyTest` test. The first three flush tests wrote bytes to the master while the slave was still in canonical mode, then called `wait_for_select`, which switches to non-canonical mode and does an unbounded `os.read(fd, 1)`. On Linux the partly typed or complete canonical line is moved to the readable queue by that switch. BSD/macOS keeps canonical and raw input in separate queues and handles the switch through `PENDIN` and a re-scan of the queue (`ttioctl` TIOCSETA), and a write to the master is not guaranteed to be readable on the slave at that moment. If the bytes were not readable, the test's `os.read` waited forever, and nothing bounded it (the earlier 10 s join bound only covered `test_focus_in_in_process`). Other macOS pty differences considered and found not to apply here: `select` on the slave works on macOS (only `poll` on ptys is unreliable, and tidepool uses `select`), EIO versus EOF is handled by catching `OSError` as end of input, `tcflush` on the slave is supported, and PENDIN is masked in comparisons.

**Product consequence if the hypothesis holds.** On macOS, bytes typed before the placeholder switches modes (type-ahead, such as an early Enter) may not count. The placeholder still works: Enter or a focus-in typed after the switch connects, and it never hangs on its own account. The plan's "an early Enter still counts" is therefore Linux behaviour, not guaranteed on macOS.

**Unproven until CI runs on macOS.** That this was the hang (another test could be the one), that the rewritten tests pass on macOS, and the behaviour of `tcflush(TCIFLUSH)` with queued bytes there. If a flush test fails on macOS the watchdog reports it in 20 s with the test name.
