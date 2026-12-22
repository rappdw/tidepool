# Step 19: Tabs stay open when a session ends

Planned 2026-12-22 against `build` at `90c4b56` (branch `step-19-tabs-stay-open`).
Revised the same day for the operator's answers (option B for exit 4 after a returned
placeholder, and the amendment of D37); those answers are at the end of this file.

**Read this first.**

- **The step can be built as briefed, plus the operator's answer.** It needs nothing new
  from sandy and needs no patch to `.claude/`, `STEP-LOOP.md` or `.github/`.
- **This step edits one row of `docs/DESIGN.md` section 2, D37, with the operator's
  approval (2026-12-22, "Operator answers" below).** The exact new text is in section 8.
  No other row changes (D35's parenthetical "for a session that ends, amended by D37"
  stays true and is left as it is).
- **One existing test file is edited, as in steps 10 to 18:** `tests/test_docs.py` (the
  Mac-check count `69` becomes `75`, `REQUIRED` gains `19.M1` to `19.M6`, the source
  comment gains `19.Mn: steps/19 section 6.4`). No other existing test, fake or fixture
  changes. Every existing test passes unchanged (checked against the code: the only
  existing placeholder test whose fake exits 0, `test_attach_name.AttachNameCliTest.
  test_name_shown_in_placeholder`, still exits 0 with the same first line, because its
  stdin then ends at the returned placeholder).
- **Exit 4 (option B).** Once an attach in this command has ended with exit 0, an attach
  that ends with exit 4 (no session) returns to the placeholder too, saying there is no
  session yet, instead of ending the command. Exit 4 on a command's first attach (no
  earlier exit 0) still ends it, as today.
- **Added by this plan, not in the brief:** before showing a returned placeholder,
  tidepool discards any input queued on the terminal (keys typed, or terminal reports
  that arrived, while the session was ending). Without it an Enter typed just as the
  session ended would reattach at once. Section 5.3.

## Questions for the operator

None open. The question this plan first raised (exit 4 after a returned placeholder) was
answered by the operator: option B, with D37 amended (see "Operator answers" at the
end). Recorded here for the review: the options were A (exit 4 always ends the command,
as D37 first said), B (after a returned placeholder only, exit 4 returns to the
placeholder) and C (B for every exit 4 in placeholder mode). Reversing B later would
touch one condition in `run_attach`, two prompt constants, the tests of section 6.2 rows
4 to 6, the D37 text, DESIGN 3.3, README and MAC-CHECKS T29 and T33.

## 1. Outcome

- `tidepool attach --placeholder` (what every tidepool tab runs), on sandy's exit 0 (the
  session ended), no longer ends: it discards queued terminal input, shows the
  placeholder again (same session details, from the command line, nothing queried) with
  the last line `Session ended. Press Enter to reattach, or Ctrl-D to close.` and waits as
  the first placeholder did. Enter attaches again through the same retry loop; Ctrl-D or
  end of input leaves with exit 0; closing the tab ends tidepool (SIGHUP). This repeats
  after every later exit 0.
- After such a return, an attach that ends with exit 4 (the session has not been started
  again yet) also returns to the placeholder, with the last line `No session yet. Start
  it again, then press Enter to reattach, or Ctrl-D to close.` It too repeats. Exit 4 on
  the command's first attach still ends the command with exit 4.
- With `--on-select` the returned placeholders behave as the first one does (D35): their
  last lines are `Session ended. Reattaches when you switch to this tab; press Enter to
  reattach now, or Ctrl-D to close.` and `No session yet. Start it again; it reattaches
  when you switch to this tab, or press Enter to try now, or Ctrl-D to close.`, focus-in
  also attaches, and all of step 18's terminal handling applies again (focus reporting on
  while waiting, off plus the fence before each child runs and on every exit path,
  settings restored, SIGHUP re-raised).
- Exit 3 (detached), 127 (cannot start ssh/sandy) and 130 (Ctrl-C) end the command as
  today, at any attach. Plain `tidepool attach` (no `--placeholder`) is unchanged.
- D37 (DESIGN section 2) is amended as the operator approved; README, DESIGN 3.3 and
  MAC-CHECKS (six new checks T28 to T33, and T7's expectation) describe the behaviour.

## 2. Findings

### 2.1 The code as it is (`90c4b56`)

- `tidepool/attach.py` `run_attach` (lines 389 to 447): resolves the executable once,
  then, with `placeholder`, writes `render_placeholder(...)`, waits once (`wait_for_enter`
  in enter mode; `wait_for_select` under a temporary SIGHUP handler in select mode, with
  the hang-up re-raised by `os.kill` and `return 129`), then returns
  `attach_loop(host, workspace, lambda: run_attempt(argv, exe, environ), err=err)`.
  `attach_loop` returns 0, 3, 4 (after writing `stop_message` to `err`) or 127; it handles
  retries itself. So the whole change is a loop around "show, wait, attach_loop" in
  `run_attach`; `attach_loop`, `decide`, `stop_message`, `run_attempt`, `wait_for_enter`,
  `wait_for_select` and `InputParser` need no change.
- `run_attempt` saves the terminal attributes before the child and restores them after,
  so when `attach_loop` returns the terminal is back in the mode it was in before the
  child (canonical with echo: `wait_for_select` had already restored it). A second
  `wait_for_select` therefore saves and restores the same original attributes.
- `render_placeholder(alias, workspace, started_at, attached_clients, tz=None, name=None,
  on_select=False)` ends with `ENTER_PROMPT` or `SELECT_PROMPT`; existing tests pin both
  constants and the exact text, so the new last lines are new constants behind a new
  keyword argument whose default leaves the output byte for byte as it is.
- `cli.main` turns `KeyboardInterrupt` into `tidepool: interrupted`, exit 130, so Ctrl-C
  at a returned placeholder needs nothing new.
- The fake ssh (`tests/fakes/fake_host.py`) already supports per-run behaviour:
  `add_remote(alias, sequence=[...])`, entries an exit status or a scenario dict
  (`ask`, `sleep`, `exit`, ...), with each run's index logged as `attempt`; the last
  entry repeats. A scenario without `ask`/`log_stdin` never reads stdin. No fake needs
  changing.
- `tests/fakes/pty_terminal.py` (`PtyTerminal`, `bound_test`, `masked`) and the `Base`
  class of `tests/test_attach_select_pty.py` (no test methods of its own, so importing it
  runs nothing twice) are what step 18's pty tests use; the new pty tests reuse them.
- The profile `tidepool iterm` writes is unchanged by this step (it already runs
  `tidepool attach --placeholder [--on-select] ...`). The iTerm2 profile does not set
  `Close Sessions On End`, so whether a tab closes when its command ends follows the
  operator's default profile (iTerm2's default is to close). The docs say "Ctrl-D ends
  the tab's command (iTerm2 closes the tab, unless your profile keeps ended sessions
  open)".

### 2.2 Terminal input queued while the session ends (checked in a scratch directory)

While the child runs, ssh (or the local sandy) reads the terminal. Between the child's
exit and the returned placeholder's first read, keys or terminal reports land in the
input queue. Checked on the local Python 3.13 with `pty.openpty()`: bytes written to the
master in canonical mode (`b"\r"`, `b"\x1b[I"`, `b"abc\r\x1b[I"`) are all discarded by
`termios.tcflush(slave, termios.TCIFLUSH)`, and the next `b"x\n"` is read intact. On a
pipe, `tcflush` raises `termios.error` (errno 25, ENOTTY), and `os.isatty` is False. So:
flush only when `os.isatty(fd)`, and ignore `OSError`/`termios.error`. `termios.tcflush`
and `TCIFLUSH` exist in 3.9 with the same signature. The pty tests in section 6 prove the
flush in both modes (a queued Enter, or a queued focus-in, does not reattach).

### 2.3 What sandy returns when a session is stopped while attached

`docs/SANDY-CONTRACTS.md` section 2: exit 0 is "The session ended while attached"; 4 is
"No such session". MAC-CHECKS T7 (written in step 06/09, not yet confirmed on a host)
expects `sandy --stop` of an attached session to print tidepool's "no session" line,
which is exit 4. These disagree; which one sandy returns for `--stop` cannot be checked
here (no sandy may be run). The plan does not depend on it: D37 covers exit 0, and an
exit 4 on the *first* attach still ends the command (as decided), so if `--stop` gives 4
to an attached tab, that tab ends as today. T7 and the new T28 are rewritten to record
which of the two appears (section 6.4). If it is 4, that is a finding for the operator,
not a tidepool bug.

### 2.4 Not checkable here

iTerm2, a real sandy session ending, a real ssh. Everything about them goes into the Mac
checks (section 6.4) and is carried as unverified. The baseline gate was run: `make
check`, 1116 tests, OK.

## 3. Files

| File | Change |
|---|---|
| `tidepool/attach.py` | Four prompt constants; `render_placeholder(..., returned=None)`; a helper that discards queued terminal input; a helper for one placeholder wait (the current enter/select branch, moved, unchanged in behaviour); `run_attach`'s placeholder path becomes a loop. |
| `tidepool/cli.py` | `--placeholder` help text: `show the session's details and wait for Enter before connecting, and again after the session ends`. Nothing else. |
| `tests/test_attach_ended.py` (new) | Render tests and CLI tests on a pipe stdin against the fake ssh / fake local sandy. |
| `tests/test_attach_ended_pty.py` (new) | Pty tests, enter and select mode: repeated returns after exit 0 and exit 4, focus reporting on/off counts and order, the queued-input flush, Ctrl-C, SIGHUP, settings restored. |
| `tests/test_docs.py` | Count `69` to `75`; `REQUIRED` += `["19.M%d" % i for i in range(1, 7)]`; comment line `19.Mn: steps/19 section 6.4`. Nothing else. |
| `README.md` | See section 8. |
| `docs/DESIGN.md` | D37's row in section 2 (operator-approved text, section 8) and section 3.3. No other row. |
| `docs/MAC-CHECKS.md` | T28 to T33 after T27, Results rows, the "Side effects" paragraph, T7's Expect (section 6.4). |
| `docs/SANDY-CONTRACTS.md` | No change: no new sandy interface is used. |

No generated file (`regenerate` is empty). No fixture.

## 4. Interfaces

### 4.1 Command line (DESIGN 3.3)

Unchanged: `tidepool attach [--config PATH] [--placeholder [--on-select] [--name NAME]
[--started-at TIME] [--attached-clients N]] [--] HOST WORKSPACE`. No new option.

Exit status, `--placeholder`: `0` after leaving a placeholder (the first one without
connecting, or one returned to after exit 0 or a later exit 4); `3` as sandy's attach
returned it, at any attach; `4` when the command's first attach returned it; `127` when
ssh/sandy cannot be started (at the first or any later attach); `130` after Ctrl-C while
waiting or at a placeholder; death by SIGHUP when the tab is closed. Without
`--placeholder`: as today (`0`, `3`, `4` as sandy returned them).

### 4.2 `tidepool/attach.py`

```python
ENDED_PROMPT = "Session ended. Press Enter to reattach, or Ctrl-D to close.\n"
ENDED_SELECT_PROMPT = (
    "Session ended. Reattaches when you switch to this tab; press Enter to "
    "reattach now, or Ctrl-D to close.\n"
)
NO_SESSION_PROMPT = (
    "No session yet. Start it again, then press Enter to reattach, "
    "or Ctrl-D to close.\n"
)
NO_SESSION_SELECT_PROMPT = (
    "No session yet. Start it again; it reattaches when you switch to this tab, "
    "or press Enter to try now, or Ctrl-D to close.\n"
)

def render_placeholder(alias, workspace, started_at, attached_clients, tz=None,
                       name=None, on_select=False, returned=None) -> str
    # returned=None: byte for byte what it returns today (ENTER_PROMPT / SELECT_PROMPT).
    # returned=0: the same text except the last line: ENDED_SELECT_PROMPT if on_select
    #             else ENDED_PROMPT.
    # returned=4: likewise with NO_SESSION_SELECT_PROMPT / NO_SESSION_PROMPT.
    # Any other value: ValueError. The D24 legend is kept when clients > 0.

def discard_input(fd: int) -> None
    # If fd is a terminal: termios.tcflush(fd, termios.TCIFLUSH). Never raises
    # (OSError, termios.error ignored; no-op when termios is None or not a tty).
```

The wait helper's name is the implementer's (for example `_wait_at_placeholder(on_select,
stdin_fd, out) -> Optional[bool]`: True connect, False leave, None hung up after the
SIGHUP has been re-raised). `run_attach`'s signature is unchanged.

The placeholder path of `run_attach`, in outline:

```python
if not placeholder:
    return attach_loop(...)                 # unchanged
returned = None        # None, or the status (0 or 4) that brought us back
ended_once = False     # an attach in this command has ended with exit 0
while True:
    if returned is not None:
        discard_input(stdin_fd)
    out.write(("\n" if returned is not None else "")
              + render_placeholder(..., on_select=on_select, returned=returned))
    out.flush()
    go = wait (enter or select, as today)  # hang-up: re-raise SIGHUP, return 129
    if not go:
        return 0
    rc = attach_loop(...)                   # same argv, same exe, fresh streak
    if rc == 0:
        ended_once = True
    elif not (rc == 4 and ended_once):
        return rc                           # 3, 127, or 4 before any exit 0
    returned = rc
```

stdout is therefore exactly the first placeholder followed, for each return, by `"\n"`
and `render_placeholder(..., returned=rc)`; stderr carries `attach_loop`'s lines as
today (`tidepool: HOST: the session has ended` per exit 0, `tidepool: HOST: no session
for WORKSPACE: it has ended or was never started` per exit 4, plus any reconnect lines).

## 5. Behaviour and edge cases

### 5.1 What loops and what does not

- With `--placeholder`, exit 0 always returns to the placeholder. Exit 4 returns only if
  an earlier attach of this same command ended with exit 0 (`ended_once`); once set it
  stays set, so `0, 4, 4, ...` keeps returning, and `0, 3` or `0, 4, 3` ends with 3.
  Exit 4 on the first attach ends the command with 4, as today (a tab opened for a
  session that is already gone still says so and ends; T7's "gone" case is unchanged).
- `3` and `127` end the command at any attach. `attach_loop` itself is not changed, so
  retries (255, 127 from the remote shell, signals) behave as today inside each attach,
  and each new attach starts with a fresh streak (first delay 1 s).
- Without `--placeholder` nothing changes: 0 and 4 end the command.
- The returned placeholder queries nothing: the same `name`, `started_at`,
  `attached_clients` from the command line, so the client count and the D24 warning may
  be stale. That is as decided.
- The executable is resolved once, before the first placeholder, as today. If it
  vanishes later, `run_attempt` raises `OSError`, `attach_loop` returns 127, and the
  command ends.
- No retry by itself after exit 4: the placeholder waits for Enter or (select) a
  focus-in. iTerm2 sends a focus-in only when focus changes (step 18's finding), so a
  shown "No session yet" tab does not loop; each attempt is one the operator made.
- Do not add step 21's marker check or any `--print-state` call. Keep the exit-0 point a
  single place in the loop so step 21 can hook in there.

### 5.2 Terminal handling in select mode

Each returned placeholder calls `wait_for_select` afresh, under the same temporary SIGHUP
handler as the first: `ESC[?1004h` written once per placeholder; `ESC[?1004l` plus the DA
fence before each child runs and on Ctrl-D/EOF; `ESC[?1004l` and the flush on Ctrl-C,
SIGHUP or an error; settings restored. So over k placeholders the terminal receives k
`ESC[?1004h` and k `ESC[?1004l`, alternating, with each child's output after the
`ESC[?1004l` that preceded it. The SIGHUP handler must be restored before the child
runs (as today), so a tab closed while attached still kills tidepool by SIGHUP's default
action. In enter mode nothing new is written to the terminal (no `ESC[?1004`), as today.

Per step 18's finding, iTerm2 sends no focus report when reporting is turned on. So a
session that ends while its tab is shown waits for Enter, or for its focus to change
(switching away and back, or iTerm2 becoming active again); a session that ends while
its tab is in the background attaches when the tab is selected. If the session is not
running yet, that attach gets exit 4 and the tab shows "No session yet" (option B);
switching away and back tries again. Mac checks T31 and T33.

### 5.3 The input flush (added by this plan)

Before writing every returned placeholder (after exit 0 and after exit 4),
`discard_input(stdin_fd)`. Reasons: an Enter typed just after `/exit`, or a stray focus
report that arrived between the child's exit and the wait, would otherwise reattach at
once. Flush before writing the text, so anything typed after the text appears is kept.
Not done before the first placeholder (unchanged). On a pipe it is a no-op, so the pipe
tests can feed several Enters in advance.

### 5.4 Easy to get wrong

- `render_placeholder`'s default output must not change by a byte (existing tests pin
  it). `returned` is keyword, last, default None.
- `ended_once` must be "any earlier exit 0 in this command", not "the previous attach
  returned 0": after `0, 4` a further 4 still returns to the placeholder.
- The first attach's exit 4 must still end the command (existing behaviour; rows 3 and
  4b of 6.2).
- The blank line goes before a returned placeholder only, not before the first.
- `wait_for_enter` treats only end of input as leave; a `\x04` on a pipe is an ordinary
  byte (a real terminal in canonical mode turns Ctrl-D into end of input). Pipe tests use
  end of input; the pty tests send `\x04`.
- Do not catch `KeyboardInterrupt` in the loop; `cli.main` turns it into 130.
- Do not move the SIGHUP handler outside the wait: it must not be installed while a
  child runs.
- No Python newer than 3.9 (`Optional[int]`, not `int | None`, in runtime-evaluated
  positions; `attach.py` already has `from __future__ import annotations`).

## 6. Tests

Every test is against the real `tidepool` code (the CLI run as `python -m tidepool`, or
the real functions) with the fake ssh (or fake local sandy) from `tests/fakes`; no
iTerm2, no real sandy or ssh. The pty tests use a real pseudo-terminal (`PtyTerminal`),
each bounded with `bound_test(self, 25)` so a hang fails rather than stalls (STEP-LOOP
platform caveat), and are skipped when no pty is available (`can_pty()`). Pipe tests run
`subprocess.run(..., timeout=60)` as `tests/test_attach_cli.Base.run_attach` does.

### 6.1 Fakes

No new fake. Scenarios through `FakeHosts.add_remote("host-a", sequence=[...])` or
`add_local_sandy(sequence=[...])` (the last entry repeats):

- `[0, 0, 0]`, `[0, 4, 4, 0]`, `[0, 4, 3]` and the like: runs that end at once (pipe).
- `[{"ask": "ready-1\n", "exit": 0}, 4, {"ask": "ready-2\n", "exit": 3}]` and
  `[{"ask": "ready-1\n", "exit": 0}, {"ask": "ready-2\n", "exit": 0}]`: runs that print a
  marker, read one line from the terminal (logged as `answer`) and end; the bare `4`
  ends at once (pty).
- `{"sleep": 1, "exit": 0}` (not a sequence): every run waits 1 s without reading stdin
  and ends; used to queue input while the child runs (pty flush tests). The test sends
  the bytes only after the run's `ssh` record is in the log (it is logged before the
  sleep).

### 6.2 Criteria and tests

| # | Criterion (brief, operator answer, or added) | Test | Proof against |
|---|---|---|---|
| 1 | Exit 0 returns to the placeholder with the "Session ended" line; Enter runs the fake again (two runs); a second exit 0 returns again (three runs after two more Enters); Ctrl-D / end of input then leaves with 0 and runs nothing more | `test_attach_ended.EndedCliTest.test_returns_after_each_exit_0`: sequence `[0, 0, 0]`, `--placeholder --name n --attached-clients 2`, stdin `"\n\n\n"`, `TZ=UTC` → exit 0; 3 ssh records with attempts `[0, 1, 2]`; stdout exactly `render(first) + ("\n" + render(returned=0)) * 3` (built with `render_placeholder`); stderr has 3 `the session has ended` lines. `test_two_runs_then_leave`: stdin `"\n\n"` → 2 runs, 2 returned placeholders, exit 0 | fake ssh, real CLI |
| 1b | Same, on a terminal, with real Ctrl-D | `test_attach_ended_pty.EndedEnterTest.test_enter_reattaches_then_ctrl_d`: two-ask sequence; `\r`, answer `a`; see `Session ended. Press Enter to reattach`; `\r`, answer `b`; see it a second time; `\x04` → exit 0; answers `["a", "b"]`, 2 runs; no `\x1b[?1004` in the raw stream; settings restored (`masked`) | fake ssh on a pty |
| 2 | With `--on-select`: focus-in after the first exit 0 attaches again; focus reporting turned on again for the returned placeholder, off before each child and on exit; settings restored | `EndedSelectTest.test_focus_in_reattaches`: two-ask sequence; ON, `\x1b[I`, QUERY, DA, `ready-1`, `a\n`; `Session ended. Reattaches when you switch`; ON₂ after it; `\x1b[I`, QUERY, DA, `ready-2`, `b\n`; ON₃; `\x04`, QUERY, DA → exit 0. Asserts: 2 runs, answers `["a","b"]`; `raw.count(ON) == raw.count(OFF) == 3`; ON/OFF alternate (ON₁ < OFF₁ < ON₂ < OFF₂ < ON₃ < OFF₃); OFF₁ < `ready-1` < ON₂ and OFF₂ < `ready-2`; restored. `test_enter_reattaches`: same with `\r` at the returned placeholder | fake ssh on a pty |
| 3 | Exit 3, and exit 4 on the first attach: the command ends with that status after one run, with no returned placeholder | `EndedCliTest.test_detach_ends` (`[3, 0]`, stdin `"\n\n"` → exit 3, 1 run, neither `Session ended` nor `No session yet` in stdout) and `test_first_gone_ends` (`[4, 0]` → exit 4, 1 run, neither in stdout). `test_detach_after_return_ends`: `[0, 3, 0]`, stdin `"\n\n\n"` → exit 3, 2 runs, 1 returned placeholder | fake ssh, real CLI |
| 4 | (Operator, option B) After a "Session ended" placeholder, exit 4 returns to the placeholder with the "No session yet" line, repeatedly; a later attach works | `EndedCliTest.test_gone_after_return_returns`: `[0, 4, 4, 0]`, stdin `"\n\n\n\n"` → exit 0; 4 runs; stdout exactly `render(first) + "\n" + render(returned=0) + ("\n" + render(returned=4)) * 2 + "\n" + render(returned=0)`; stderr has 2 `no session for /w` lines. `test_gone_then_detach`: `[0, 4, 3]`, stdin `"\n\n\n"` → exit 3, 3 runs. `test_gone_then_leave`: `[0, 4]`, stdin `"\n\n"` → exit 0 (end of input at "No session yet"), 2 runs | fake ssh, real CLI |
| 4b | (Operator) Exit 4 on a first attach still ends, also after a retry within that attach | `EndedCliTest.test_first_gone_after_retry_ends`: `[255, 4, 0]`, stdin `"\n\n"` → exit 4, 2 runs, one `reconnecting in 1 s` line, no returned placeholder | fake ssh |
| 5 | (Operator) Same on a terminal, enter mode | `EndedEnterTest.test_no_session_yet_then_reattach`: sequence `[{ask ready-1, exit 0}, 4, {ask ready-2, exit 3}]`; `\r`, `a\n`; see `Session ended`; `\r`; see `No session yet. Start it again, then press Enter`; `\r`; `ready-2`, `b\n` → exit 3; 3 runs; answers `["a","b"]`; restored. `test_no_session_yet_ctrl_d`: `[{ask ready-1, exit 0}, 4]`; to `No session yet`; `\x04` → exit 0, 2 runs | fake ssh on a pty |
| 6 | (Operator) Same, select mode: focus-in at "No session yet" tries again; focus reporting on/off per placeholder | `EndedSelectTest.test_no_session_yet_focus_in`: sequence as row 5; ON₁ `\x1b[I` QUERY DA `ready-1` `a\n`; `Session ended`, ON₂, `\x1b[I`, QUERY, DA; `No session yet. Start it again; it reattaches when you switch`; ON₃, `\x1b[I`, QUERY, DA, `ready-2`, `b\n` → exit 3. Asserts 3 runs; `count(ON) == count(OFF) == 3`, alternating; restored | fake ssh on a pty |
| 7 | Without `--placeholder`, exit 0 ends after one run (and exit 4 is unchanged) | `EndedCliTest.test_no_placeholder_unchanged`: `[0, 0]`, no `--placeholder`, stdin `"\n\n"` → exit 0, 1 run, stdout `""`, stderr exactly `tidepool: host-a: the session has ended\n`. The existing `test_attach_cli.ExitTest.test_gone_exits_4_with_message` covers 4 | fake ssh, real CLI |
| 8 (added) | Reattach goes through the same retry loop | `EndedCliTest.test_reattach_retries`: `[0, 255, 3]`, stdin `"\n\n"` → exit 3, 3 runs, one `reconnecting in 1 s` line after the first `the session has ended` line (one real 1 s wait) | fake ssh |
| 9 (added) | Local host too | `EndedCliTest.test_local_host_returns`: `local = yes`, `add_local_sandy(sequence=[0, 4, 3])`, stdin `"\n\n\n"` → exit 3, 3 sandy runs, one `Session ended` and one `No session yet` placeholder | fake sandy |
| 10 (added) | Input queued while the session ends does not reattach (the flush), enter mode | `EndedFlushTest.test_queued_enter_discarded`: scenario `{"sleep": 1, "exit": 0}`, enter mode; `\r`; once the ssh record is logged, send `\r`; see `Session ended`; pump 0.7 s; still 1 run; `\x04` → exit 0, 1 run | fake ssh on a pty |
| 11 (added) | Same, select mode (queued focus-in and Enter) | `EndedFlushTest.test_queued_focus_in_discarded`: `--on-select`; ON, `\r`, QUERY, DA; once logged, send `\x1b[I\r`; see `Session ended` and ON₂; pump 0.7 s; 1 run; `\x04`, QUERY, DA → exit 0, 1 run, restored | fake ssh on a pty |
| 12 (added) | Ctrl-C and SIGHUP at a returned placeholder | `EndedSignalTest.test_ctrl_c_at_returned_enter`: enter mode, two-ask sequence; first run ends; at `Session ended`, SIGINT → 130, `tidepool: interrupted`, 1 run, restored. `test_hangup_at_returned_select`: `--on-select`; first run ends; at ON₂, SIGHUP → `-SIGHUP`, `count(ON) == count(OFF) == 2`, 1 run, restored | fake ssh on a pty |
| 13 (added) | Returned placeholder texts | `test_attach_ended.RenderTest`: the four constants equal the exact strings of 4.2 (each names Enter and Ctrl-D); for clients 0 and 2, both modes and `returned` 0 and 4, the output ends with the right constant and equals `render(returned=None)` with only the last line replaced; the D24 `LEGEND` is kept at 2; without `returned` it still ends with `ENTER_PROMPT` / `SELECT_PROMPT`; `returned=3` raises `ValueError` | real function |
| 14 (added) | `discard_input` is safe on a non-terminal | `RenderTest.test_discard_input_pipe_and_closed`: on a pipe's read end and on a closed fd it returns None and does not raise | real function |
| 15 | D37 amended as approved, nothing else in section 2 | `git diff build -- docs/DESIGN.md` (section 7): only the D37 row changes in section 2 | review |
| 16 | Existing tests pass unchanged (except `test_docs.py` as named) | `make check`; `git diff build -- tests/` shows only the two new files and `test_docs.py` | — |
| 17 (added) | Mac checks listed and complete | `test_docs` (count 75, sources `19.M1`..`19.M6`, Results rows in order) | docs |

In the pty tests, ON is `FOCUS_ON.encode()`, OFF `FOCUS_OFF.encode()`, QUERY
`(FOCUS_OFF + DA_QUERY).encode()`, DA `b"\x1b[?62;4c"`, as in
`tests/test_attach_select_pty.py`. Use `t.expect(x, after=offset)` to find the *n*th
occurrence; the ON/OFF order assertions use offsets found with `bytes.find` from the
previous one.

### 6.3 Fake or real, summary

Every criterion is proved against the real tidepool code with a fake ssh or a fake
local sandy; the pty criteria use a real pseudo-terminal (Linux here, macOS in CI). That
sandy really returns 0 when a session ends while attached and 4 before it is started
again, and how iTerm2 shows and selects the tab, are proved only by the Mac checks below.

### 6.4 Mac checks to add (`docs/MAC-CHECKS.md`, "iTerm2", after T27)

Each in the existing form (`**Source:**`, `**Run:**` with numbered steps or a fenced
block, `**Expect:**`, `**If not:**`). Use a scratch session (one you can end), started
with `tidepool start -- ALIAS WORKSPACE`. Add T28 to T33 to the "Side effects" paragraph
(T28, T29, T31 and T33 end a scratch session; T29, T31 and T33 start it again) and add
Results rows T28 to T33 after T27.

- **T28. A tab stays open when its session ends** (`19.M1`). Run: (1) attach the scratch
  session in its tidepool tab; (2) end it from inside, with `/exit` at the agent's
  prompt; (3) start it again (`tidepool start -- ALIAS WORKSPACE` in another terminal),
  attach, and this time end it with `sandy --stop` on the host. Expect: after (2), the tab
  stays open and shows `tidepool: ALIAS: the session has ended`, a blank line, the
  session's details and `Session ended. Press Enter to reattach, or Ctrl-D to close.`
  After (3), either the same, or `tidepool: ALIAS: no session for WORKSPACE: it has
  ended or was never started` and the tab's command ends; record which (sandy's attach
  returned 0 or 4). If not: record the tab's last lines.
- **T29. Enter reattaches, also after a too-early Enter** (`19.M2`). Run: (1) with a tab
  at `Session ended`, press Enter before starting the session again; (2) press Enter
  again; (3) start the session (`tidepool start -- ALIAS WORKSPACE` in another terminal);
  (4) press Enter. Expect: (1) and (2) each show `tidepool: ALIAS: no session for
  WORKSPACE: ...`, a blank line, the details and `No session yet. Start it again, then
  press Enter to reattach, or Ctrl-D to close.`; the tab stays open. (4) attaches. If
  not: record the tab's last lines.
- **T30. Ctrl-D closes the tab** (`19.M3`). Run: (1) at a `Session ended` placeholder,
  press Ctrl-D; (2) in another ended tab at `No session yet`, press Ctrl-D. Expect: each
  tab's command ends with nothing attached; iTerm2 closes the tab (unless your default
  profile keeps ended sessions open). `tidepool list` shows no client added.
- **T31. attach = select after a session ends** (`19.M4`). Run: (1) with `attach =
  select` as in T22, attach the scratch session by selecting its tab; (2) end it with
  `/exit`; (3) start it again from another terminal; (4) click another tab, then back.
  Expect: after (2) the last line is `Session ended. Reattaches when you switch to this
  tab; press Enter to reattach now, or Ctrl-D to close.` and nothing attaches while you
  stay on the tab; (4) attaches with no Enter. No `[I` or `[O` appears in the tab.
- **T32. Detaching still ends the tab's command** (`19.M5`). Run: in an attached tidepool
  tab, detach with sandy's tmux detach key. Expect: `tidepool: ALIAS: detached; the
  session is still running`, and the tab's command ends (no `Session ended`
  placeholder).
- **T33. Clicking an ended tab before the session is started again** (`19.M6`). Run:
  (1) with `attach = select`, attach the scratch session and end it with `/exit`;
  (2) click another tab, then click the ended tab; (3) do it once more; (4) start the
  session again from another terminal; (5) click another tab, then the ended tab.
  Expect: (2) and (3) each show `tidepool: ALIAS: no session for WORKSPACE: ...` and
  `No session yet. Start it again; it reattaches when you switch to this tab, or press
  Enter to try now, or Ctrl-D to close.`, and the tab stays open (it does not close and
  does not retry by itself while you stay on it). (5) attaches with no Enter. If not:
  record the tab's last lines and whether it closed.

T7's **Expect** is rewritten: its profile is gone from the Profiles menu; its tab stays,
showing either the `Session ended` placeholder (sandy returned 0; Ctrl-D closes it) or
`tidepool: ALIAS: no session for WORKSPACE: it has ended or was never started` (returned
4, the tab's first attach, so its command ends); record which, then close it. Its Source
stays `06.M6`.

## 7. Verification

```sh
make check                                   # timeout 600000 ms; ends "Ran N tests in" / "OK"
python3 -m unittest -v tests.test_attach_ended tests.test_attach_ended_pty \
    tests.test_attach tests.test_attach_cli tests.test_attach_name \
    tests.test_attach_select tests.test_attach_select_pty tests.test_docs
git diff --stat build -- tests/              # only test_attach_ended*.py (new) and test_docs.py
git diff build -- tests/test_docs.py         # count, REQUIRED, comment only
git diff build -- docs/DESIGN.md | grep '^[-+]| D'   # exactly one - and one + line, both D37
```

Mutations worth trying (each should turn at least one named test red; revert after):

1. `run_attach` returns `attach_loop(...)` directly after the first wait (no loop): rows
   1, 1b, 2, 4, 5, 6, 8, 9 fail.
2. Loop on any status, not only 0 and the later 4: rows 3 fail.
3. Loop on exit 4 even on the first attach (drop `ended_once`): rows 3 (`test_first_gone_ends`) and 4b fail.
4. Return on exit 4 always (option A): rows 4, 5, 6, 9 fail.
5. Set `ended_once` from the previous status only (`rc == 0` last time): row 4
   (`[0, 4, 4, 0]`) fails.
6. Loop also without `--placeholder`: row 7 fails.
7. Remove `discard_input` from the loop: rows 10 and 11 fail.
8. Use `wait_for_enter` for returned placeholders in select mode: rows 2 and 6 fail (the
   focus-in never attaches; the expect times out within the bound).
9. Show `ENDED_*` after exit 4, or drop the leading `"\n"`: rows 4 and 13 fail.
10. Write `FOCUS_ON` only for the first placeholder: rows 2 and 6 fail.
11. Install the SIGHUP handler once around the whole loop (active while a child runs):
    check by reading that the handler is restored before `attach_loop` is called.

Process hygiene: one suite at a time, in the foreground; nothing left running.

## 8. Documentation

- **docs/DESIGN.md section 2, D37 (operator-approved, 2026-12-22).** In the Decision
  cell, replace the sentence `Exits 3 (detached) and 4 (gone) are unchanged.` with:
  `Exit 3 (detached) is unchanged, and so is exit 4 (gone) on a command's first attach.
  Once an attach in the command has ended with exit 0, an attach that ends with exit 4
  (the session has not been started again) also returns to the placeholder:
  `No session yet. Start it again, then press Enter to reattach, or Ctrl-D to close.`,
  so the tab stays until the session is back or Ctrl-D.` In the Why cell, append:
  `Amended 2026-12-22 (operator, step 19 plan): a click on an ended tab before the
  session was started again ended the tab, which defeats the placeholder.` Status stays
  `CONFIRMED`. Nothing else in section 2.
- **docs/DESIGN.md 3.3**: the retry-loop bullet ("Exit `0`: the session ended; stop" →
  plus "with `--placeholder`, return to the placeholder (D37)"; for `4`, "with
  `--placeholder` after an earlier exit 0, return to the placeholder (D37)"); the
  `--placeholder` bullet (the returned placeholders and their last lines, the input
  flush, repeats, nothing queried, exit 3 and a first exit 4 unchanged, step 19); the
  `--on-select` bullet (the returned placeholders' last lines, and that each returned
  placeholder repeats all of the terminal handling); the exit-status line as in 4.1.
- **README.md**
  - "Attach from a terminal", the `--placeholder` paragraph: when the session ends
    (sandy's exit 0) the placeholder comes back with `Session ended. Press Enter to
    reattach, or Ctrl-D to close.` (with `--on-select`, the select wording), showing the
    details the tab was opened with; Enter reattaches once the session is running again;
    pressing it (or, with `attach = select`, switching back to the tab) before then shows
    `No session yet. ...` and the tab stays, so you can try again after starting the
    session. A session you end on purpose leaves its tab open until Ctrl-D.
  - "When it stops" bullet: exit 0 stops plain `tidepool attach`; with `--placeholder` it
    returns to the placeholder, and so does exit 4 after that. Exit status with
    `--placeholder` is 0 after leaving a placeholder.
  - "What a refresh does", the *Ended sessions* sentence: an attached tab whose session
    ended shows the `Session ended` placeholder (or, if sandy reports the session gone at
    once, the "no session" message and its command ends); a refresh leaves it alone;
    Ctrl-D closes it.
  - "Open sessions in iTerm2" (`attach` key paragraph, line 85 today): one clause that a
    tab whose session ended attaches again the same way (Enter, or with `select` when you
    switch to it).
- **docs/MAC-CHECKS.md**: section 6.4.
- **docs/SANDY-CONTRACTS.md**: unchanged.

Keep every inline `tidepool ...` span and `sh`/`console` line in README valid for
`test_docs` (no invented options). Do not add a `console` example for a returned
placeholder (the README examples are run with stdin closed, which never reaches it).

## 9. Deviations

- **D37 is edited** (DESIGN section 2), with the operator's approval recorded in
  "Operator answers" below; the brief said exit 4 was unchanged.
- **The input flush before a returned placeholder** is not in the brief or D37. It only
  removes input that arrived before the placeholder was shown; it changes no decided
  behaviour. Reason: section 5.3.
- **A blank line before a returned placeholder**, and the select-mode wordings (the
  brief allows refinement and requires both keys; these say switching, Enter and
  Ctrl-D).
- **T7 of MAC-CHECKS is rewritten** to allow either sandy exit for `sandy --stop`
  (section 2.3); its old expectation was never confirmed on a host and conflicts with the
  contract's meaning of 0.
- `tests/test_docs.py` is edited (count, `REQUIRED`, comment), as in every step that adds
  Mac checks. The sixth Mac check (T33, `19.M6`) is added for the operator's answer.

## 10. Out of scope

- Step 21's marker and automatic reattach after `tidepool restart`; steps 20 and 22.
- Any `--print-state` query from the placeholder (open question 6), including refreshing
  the details or the client count on a returned placeholder.
- Returning to the placeholder on a first attach's exit 4 (option C, not chosen).
- Any automatic retry from a "No session yet" placeholder.
- Changing what a refresh does with open tabs, the iTerm2 script, the profiles or the
  layout.

## Operator answers (2026-12-22)

- **Exit 4 after a returned placeholder: option B.** Only after a "Session ended" placeholder (one shown because an earlier attach in this command ended with exit 0): an attach that ends with exit 4 (no session) shows the placeholder again, saying there is no session yet, instead of ending the command. The tab stays until the session is back (Enter or, with `--on-select`, a focus-in attaches again) or the operator presses Ctrl-D. Exit 4 on the first attach of a command (no earlier exit 0) still ends the command, as today.
- **D37 is amended accordingly (operator-approved, 2026-12-22).** The step edits D37's text in DESIGN section 2 to say this, and records the amendment with its reason ("a click on an ended tab before the session was started again ended the tab, which defeats the placeholder"). No other row changes.
