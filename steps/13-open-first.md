# Step 13: Open the window first, refresh after

Planned 2026-12-11 against `build` at `4de9f4f` (branch `step-13-open-first`).

**Read this first.**

- **One existing test outside steps 07, 10 and 11 is edited, as in steps 10, 11 and 12,
  because the brief adds Mac checks.** `tests/test_docs.py`
  `MacChecksTest.test_every_check_is_complete` pins the number of checks at `51`. It
  becomes `53` (T17 and T18 here), and `REQUIRED` gains `["13.Q1", "13.Q2"]`. No other
  existing test changes. The fakes `tests/fakes/fake_iterm2.py` and
  `tests/fakes/fake_tidepool.py` gain behaviour additively (new methods, new opt-in
  environment variables); nothing they already do changes.
- **Section 2 of `docs/DESIGN.md` is not changed.** D21 and D26 stay as they are. This
  step changes the D21 refresh's order of work, not what it decides.
- **One Mac check is reworded.** The brief says "with the window behind another app, the
  key brings it to the front". An iTerm2 key binding fires only while iTerm2 is the
  active app, so the check sets up the tidepool window behind another app's window
  *while iTerm2 is active* (another iTerm2 window clicked). See Deviations.
- No sandy interface is used beyond what step 07 already uses. `docs/SANDY-CONTRACTS.md`
  needs no change.

## 1. Outcome

Pressing the key bound to `tidepool_refresh()` brings up the tidepool window at once:

- If the tidepool window exists, iTerm2 and that window are brought to the front, and
  nothing is opened or regrouped yet.
- If there is none, the script opens the window from the layout the last refresh wrote,
  with tabs only for the profiles iTerm2 has already loaded (it asks iTerm2 once and
  does not wait), makes the tab groups as `apply_layout` does, and brings the window to
  the front. The console says `tidepool: opened N tab(s) from the last layout`.

Then the refresh runs as today (`tidepool iterm` in the background, wait for profiles,
apply the new layout, summary line). If that apply opened the window, it is brought to
the front. Last, the tabs that this press's quick phase opened for sessions that are not
in the new layout are closed, and the console says
`tidepool: closed N tab(s) for sessions that have ended`. No other tab is ever closed.

A press while a refresh runs still runs the quick phase, then prints today's skip
message. The new-session key's refresh (step 10) has no quick phase. A missing or
unreadable layout skips the quick phase; the refresh then fails exactly as today.

## 2. Findings

### iTerm2 Python API (checked 2026-12-11)

The `iterm2` module is not installed in the sandbox. I downloaded wheels from PyPI with
`pip download iterm2==VERSION --no-deps` into the session scratchpad and read the source
as text (nothing was imported or run). Versions read: **2.33** (latest on PyPI today),
**1.1**, **2.0** and **0.26**.

| Call | What the source says (2.33) | Also present in |
|---|---|---|
| `App.async_activate(raise_all_windows=True, ignoring_other_apps=False)` | "Activate the app, giving it keyboard focus." `raise_all_windows`: "Raise all windows if True, or only the key window." `ignoring_other_apps`: "activate even if the user interacts with another app after the call." (`app.py` line 184) | 1.1 |
| `Window.async_activate()` | "Gives the window keyboard focus and orders it to the front. Note that this won't activate the app. Use the `async_activate` method on `App` to activate the app. You'll probably want to call both methods." (`window.py` line 564) | 1.1 |
| `Tab.async_close(force=False)` | "Closes the tab. `force`: If True, the user will not be prompted for a confirmation. Throws `RPCException` if something goes wrong." (`tab.py` line 427) | 1.1 |
| `PartialProfile.async_query(connection, guids=None, properties=["Guid", "Name"])` | Returns the profiles with `Guid` populated by default. Already used by step 07's `wait_for_profiles`. | — |
| `async_get_app(connection)` | Returns the singleton `App`; a second call runs `App.async_refresh()` on it. So calling it again in the refresh is cheap and current. | — |
| `App.terminal_windows` | "Deprecated in favor of `windows`" but still returns `self.windows`. The script keeps using it (unchanged code). | — |

**A bug to know about, not to work around.** In 2.33 (`rpc.py` line 557) and in 0.26
(`rpc.py` line 280), `async_activate` tests `if ACTIVATE_IGNORING_OTHER_APPS:` (a
non-zero constant) instead of `in activate_app_opts`. So **any** call of
`App.async_activate` sends `ignoring_other_apps = True`, whatever the argument says. The
plan still passes the argument it means (`True` for the quick phase, `False` for the late
activation after a slow refresh), so the code reads right and a fixed module behaves
right; the late activation may take focus from another app on today's module. The Mac
check T18 records what Dan sees.

`Window.async_activate`, `App.async_activate` and `Tab.async_close` exist in 1.1, which
predates the tab-group API (not in 2.0; present in 2.33) that the script already needs,
so they add no new minimum version.

Step 06's plan and DESIGN 3.5 call the documented API "0.26"; the 0.26 wheel on PyPI is a
very early module with none of these calls (no `async_activate`, no `async_close`, no
tab groups). That label refers to the documentation, not to the PyPI version. No action.

### iTerm2 behaviour that the Mac checks must show

- An iTerm2 key binding (Settings > Keys > Key Bindings) acts only while iTerm2 is the
  active app. So "the window is behind another app" can only be tested with iTerm2
  active, for example by clicking a non-tidepool iTerm2 window that sits beside another
  app's window covering the tidepool window.
- Whether `Window.async_activate` brings back a minimised window is not documented.
  T18 records it; nothing is promised.
- At launch iTerm2 loads `DynamicProfiles/tidepool.json` by itself, so after "quit
  iTerm2, start it, press the key" the profiles from the last refresh are normally
  loaded, and the quick phase opens every tab.

### The code as it is

- `tidepool/iterm_tabs.py` (619 lines). `start_refresh(connection, home=None)` is called
  by the `tidepool_refresh()` RPC and by `new_session` (as `start_refresh(connection,
  home)`, and by `tests/test_iterm_new.py` line 364 as `start_refresh(object(),
  self.home)`). `refresh(connection, home=None)` returns
  `{"exit", "applied", "counts", "error"}`. `apply_layout(connection, layout)` returns a
  counts dict whose exact keys `tests/test_iterm_tabs.py` asserts with `assertEqual`, so
  **no key may be added to counts**.
- `tests/test_iterm_tabs.py` `StaticTest.test_script_imports` pins the script's imports
  to exactly `{"asyncio", "json", "os", "sys", "iterm2"}`. **No new import** (no `copy`,
  no `time`). Build a filtered layout with `dict(layout, tabs=[...])`.
- `tests/test_iterm_refresh.py` `FailTest.assert_failed` asserts no window call after a
  failed `refresh()`, including for a layout without `refresh_argv`. Those tests call
  `refresh()` directly. So the quick phase must live in the **press path**, not inside
  `refresh()`; `refresh()` called without the new argument must behave exactly as today.
- `tests/fakes/fake_tidepool.py` writes no layout today. Tests of "the new layout" need
  a child that writes one, so it gains an opt-in.
- `tests/fakes/fake_iterm2.py` has no `App.async_activate`, `Window.async_activate` or
  `Tab.async_close`; they are added.
- **Python 3.9 and `asyncio.Lock`.** In 3.9 a Lock binds to `get_event_loop()` when it
  is constructed. A Lock created at import time (no running loop) is bound to a
  different loop from `asyncio.run`'s and fails with "attached to a different loop" when
  contended. The window lock below is therefore created lazily, inside a coroutine, and
  re-created when the running loop changes (tests run many loops in one process).
- The gate passes today: `make check`, 837 tests, OK (2026-12-11).

### Dead ends

- **Running the child first and the quick phase alongside it** would save the quick
  phase's second or so, but the brief says the quick phase runs before the refresh
  command, and running them together lets the child rewrite the layout and profiles
  while the quick phase reads them. Not done.
- **Putting the quick phase inside `refresh()`** breaks step 07's `FailTest` (window
  calls after a failed refresh) and adds a quick phase to the new-session refresh.
- **Adding `opened_guids` to the counts dict** breaks `tests/test_iterm_tabs.py`'s exact
  counts assertions. Use the `record` argument below.

## 3. Files

| File | Change |
|---|---|
| `tidepool/iterm_tabs.py` | The quick phase, the press path, the window lock, `apply_layout`'s optional `record`, `refresh`'s optional `quick`, closing ended quick tabs, bringing the window to the front. Module docstring gains one sentence on the quick phase. |
| `tests/fakes/fake_iterm2.py` | `App.async_activate`, `FakeWindow.async_activate`, `FakeTab.async_close`; `World.activate_error`. |
| `tests/fakes/fake_tidepool.py` | Opt-in `FAKE_TIDEPOOL_WRITE_LAYOUT` / `FAKE_TIDEPOOL_LAYOUT_TO`: after the wait, copy a layout into place atomically. Docstring updated. |
| `tests/test_iterm_quick.py` | New: every criterion below. |
| `tests/test_docs.py` | `51` becomes `53`; `REQUIRED` gains `["13.Q1", "13.Q2"]`. Nothing else. |
| `README.md` | "What a refresh does" and the key's description (below). |
| `docs/DESIGN.md` | Section 3.5 *Refresh*: the new invocation steps (below). Section 2 untouched. |
| `docs/MAC-CHECKS.md` | New checks T17 and T18 after T16, their rows in the results table after T16, and T15's expectation pointed at T17. |

## 4. Interfaces

All in `tidepool/iterm_tabs.py`. Existing signatures keep their behaviour when the new
optional arguments are left out.

```python
QUICK_LINE = "tidepool: opened %d tab(s) from the last layout"
CLOSED_LINE = "tidepool: closed %d tab(s) for sessions that have ended"
FRONT_FAIL = "tidepool: could not bring up the window: %s"
_window = {"lock": None, "loop": None}
_quicks = set()     # running quick-phase-only tasks of skipped presses (keeps references)

def window_lock() -> asyncio.Lock
    # Call only inside a coroutine. Returns _window["lock"], creating a new
    # asyncio.Lock() when there is none or when asyncio.get_event_loop() is not
    # _window["loop"] (then stores the loop too).

async def loaded_guids(connection) -> set | None
    # One PartialProfile.async_query(connection); the set of p.guid. None if the
    # query raises (then the caller does not filter).

async def bring_to_front(app, window, ignoring_other_apps: bool) -> None
    # await app.async_activate(raise_all_windows=False,
    #                          ignoring_other_apps=ignoring_other_apps)
    # await window.async_activate()
    # In this order. Raises what they raise; callers catch.

def ended_quick_tabs(opened, layout) -> list
    # Pure. opened: [(guid, tab), ...] in the order the quick phase opened them.
    # Returns the tabs (same order) whose guid is not any layout["tabs"][i]["guid"].

async def apply_layout(connection, layout, record=None) -> dict   # counts, unchanged keys
    # When record is a dict: record["app"] = the App as soon as it is fetched;
    # record.setdefault("opened", []) and append (guid, tab) after each tab or
    # window successfully opened, in order; record["window"] = the tidepool window
    # (or None) once found, updated when a window is created. Filled as it goes, so
    # what was opened survives an exception. record=None: behaviour and iTerm2 calls
    # exactly as today.

async def quick_phase(connection, home=None) -> dict
    # Never raises. Returns
    # {"ran": bool, "window_found": bool, "opened": [(guid, tab), ...], "activated": bool}

async def refresh(connection, home=None, quick=None) -> dict
    # quick=None: exactly today's behaviour. quick=a quick_phase result: after the
    # apply, late activation and closing (section 5). Every returned dict gains
    # "closed": int (0 unless tabs were closed), including _fail's.

async def press(connection, home=None) -> dict
    # q = await quick_phase(connection, home)
    # r = await refresh(connection, home, quick=q); r["quick"] = q; return r

def start_refresh(connection, home=None, quick=False) -> str     # "started" | "busy"
    # Busy (a refresh task is running): say the skip message as today; if quick,
    # also schedule quick_phase(connection, home) as a task kept in _quicks
    # (discarded when done); return "busy".
    # Otherwise: _refresh["task"] = ensure_future(press(...) if quick else
    # refresh(connection, home)); return "started".
```

The RPC in `daemon` becomes `return start_refresh(connection, quick=True)`. `new_session`
keeps calling `start_refresh(connection, home)` (no quick phase).

**Fake additions** (`tests/fakes/fake_iterm2.py`; each records a call and honours
`world.activate_error` where noted):

| Fake | Records | Behaviour |
|---|---|---|
| `App.async_activate(raise_all_windows=True, ignoring_other_apps=False)` | `("activate_app", raise_all_windows, ignoring_other_apps)` | raises `world.activate_error` if set (before recording) |
| `FakeWindow.async_activate()` | `("activate_window", window_id)` | raises `world.activate_error` if set (before recording) |
| `FakeTab.async_close(force=False)` | `("close_tab", tab_id, force)` | removes the tab from its window; raises `RPCException("NOT_FOUND")` if the tab is not in its window's `tabs` (closed already) |
| `World.activate_error` | — | `None` by default |

**Fake child** (`tests/fakes/fake_tidepool.py`): when `FAKE_TIDEPOOL_WRITE_LAYOUT` (a
source file) and `FAKE_TIDEPOOL_LAYOUT_TO` (a destination) are both set, after the wait
and before writing stderr or exiting, read the source and write it to `DEST.tmp`, then
`os.replace` it onto `DEST`. Unset: unchanged.

## 5. Behaviour and edge cases

### The quick phase (`quick_phase`)

1. `home` defaults to `os.path.expanduser("~")`; the layout path is
   `default_layout_path(home)`. `load_layout` it. A `LayoutError` (missing, unreadable,
   bad JSON, bad version, malformed) returns `{"ran": False, ...}` at once, with **no
   iTerm2 call and no console line**: the refresh then fails as today with its own
   message and alert. A layout without `refresh_argv` is valid for the quick phase; the
   refresh then fails as today.
2. Under `window_lock()`:
   - `app = await iterm2.async_get_app(connection)`; `_, window = await
     find_tidepool_window(app, layout["guid_prefix"])`.
   - **Window found:** `window_found = True`. Nothing is opened, regrouped or queried.
   - **No window:** `loaded = await loaded_guids(connection)` (exactly one query, no
     wait, no retry). `tabs = [t for t in layout["tabs"] if loaded is None or t["guid"]
     in loaded]`, in layout order. If `tabs` is empty, open nothing. Otherwise `await
     apply_layout(connection, dict(layout, tabs=tabs), record=rec)` where `rec =
     {"opened": result["opened"]}` (the same list, so a partial open survives an
     exception), then `window = rec.get("window")`. Groups: the filtered layout keeps
     every group; `plan_regroup` makes only groups with members, so a group whose tabs
     were all skipped is not created. If `opened` is non-empty, say `QUICK_LINE %
     len(opened)`. Tabs that fail to open are reported by `apply_layout` as today
     (`could not open ...`) and are not in `opened`.
   - If `window` is not `None`: `await bring_to_front(app, window,
     ignoring_other_apps=True)`, `activated = True`.
3. Any exception inside step 2: say `FRONT_FAIL % e` and return what was recorded. The
   refresh still runs.
4. When the query fails (`loaded` is `None`), every layout tab is tried; iTerm2 refuses
   an unknown profile, which `apply_layout` reports per tab. This mirrors
   `wait_for_profiles`, which also goes on when the query fails.

### The press path

- `start_refresh(..., quick=True)`: the busy check and the assignment of
  `_refresh["task"]` happen synchronously at the press, as today, so two quick presses
  give "started" then "busy" exactly as step 07's `GuardTest` expects.
- Not busy: one task runs `press`: quick phase, then `refresh(..., quick=q)`. The child
  starts only after the quick phase returns (the brief's order).
- Busy: the skip line is printed synchronously (unchanged text), and a separate
  quick-phase task is scheduled. Tabs that this task opens are never closed by the
  running refresh (only "this press's" quick tabs are closed; a skipped press has no
  refresh). This only happens when a press finds no window while another refresh runs.
- **The window lock** serialises every quick phase and the refresh's apply-and-close
  block, so two presses can never both find "no window" and open two windows, and a
  quick phase can never interleave with the refresh's apply. `new_session` does not take
  it (unchanged; out of scope). The lock is never held across the child run or
  `wait_for_profiles`, and never nested, so it cannot deadlock.

### After the refresh's apply (`refresh(..., quick=q)`)

Today's steps 1–5 are unchanged. Step 6 becomes, under `window_lock()`:

1. `rec = {}`; `counts = await apply_layout(connection, layout, record=rec if quick is
   not None else None)`; `say(summary_line(counts))` (unchanged line).
2. Only when `quick is not None`:
   - **Late activation.** If `counts["window_created"]` and `rec.get("window")` is not
     `None`: `await bring_to_front(rec["app"], rec["window"], ignoring_other_apps=False)`.
     An exception: say `FRONT_FAIL % e`; the refresh still counts as applied.
   - **Closing.** For each tab in `ended_quick_tabs(quick["opened"], layout)`: `await
     tab.async_close(force=True)` (`force`: the operator is not asked; these tabs are a
     few seconds old and on the placeholder). An exception (the operator already closed
     it, or it is gone) is ignored and not counted. If at least one closed, say
     `CLOSED_LINE % n`. Set `result["closed"] = n`.
3. Nothing is closed when the refresh failed (any `_fail` return: no layout, the child
   could not run, exit other than 0 or 1, timeout, new layout unreadable). The quick
   tabs then stay. Exit `1` (a host did not answer) is not a failure: its sessions are
   carried into the new layout, so their quick tabs are not closed.
4. Tabs that were open before the press are never closed, whether or not their session
   is in the new layout (they are never in `quick["opened"]`: when a window exists the
   quick phase opens nothing). This keeps DESIGN 3.5 point 5 for every tab but the quick
   phase's own.
5. Console order for a press: [`opened N tab(s) from the last layout`], the child's
   output lines, [`has not loaded ...`], the summary line, [`closed N tab(s) ...`].

### Easy to get wrong

- `refresh(connection, home)` with no `quick` must make **no** new iTerm2 call
  (`async_activate`, `async_close`) and print no new line: step 07 and step 10 tests
  assert exact calls and output.
- `apply_layout(..., record=None)` must make exactly today's calls in today's order.
- Do not add keys to `apply_layout`'s counts.
- Do not import anything new in the script.
- `window_lock()` must be created inside the running loop (3.9).
- The quick phase's console line is printed only when it opened at least one tab; the
  closed line only when it closed at least one.
- A quick tab whose session **is** in the new layout is kept; the refresh's apply finds
  it by GUID and does not open a second one.
- The busy-path task must be referenced (`_quicks`) so it is not garbage-collected.

## 6. Tests

All proofs are against the faked `iterm2` module (`tests/fakes/fake_iterm2.py`) and a
real child process, the fake `tidepool` (`tests/fakes/fake_tidepool.py`), which blocks
on `FAKE_TIDEPOOL_WAIT_FOR` until the test creates the release file. "While the child is
running" means: after the child has written its log line (it logs before waiting) and
before the release file exists, with `os.kill(pid, 0)` succeeding. Nothing touches real
iTerm2; the real behaviour is Mac checks T17 and T18.

New file `tests/test_iterm_quick.py`. It imports `Base` from `tests.test_iterm_refresh`
(no test methods of its own, so nothing is run twice) and `G1`–`G4`, `LAYOUT`, `ENDED`
from `tests.test_iterm_tabs`. A helper `press_and_hold(world_setup, new_layout=None,
via_rpc=False)` writes the layout (with `refresh_argv` running the fake child), sets
`FAKE_TIDEPOOL_WAIT_FOR`, optionally `FAKE_TIDEPOOL_WRITE_LAYOUT`/`LAYOUT_TO` (a new
layout file in the temp dir, copied onto the real layout path), calls
`start_refresh(object(), home, quick=True)` (or the RPC), waits (bounded, 10 s) for the
child's log line, snapshots `world.calls`, windows, tabs and groups, creates the release
file, and returns `(snapshot, result)` with the whole run bounded by
`asyncio.wait_for(..., 15)`.

| # | Criterion (brief, or added) | Test | Proof against |
|---|---|---|---|
| 1 | No tidepool window: the window and the old layout's tabs, with their groups, exist while the child runs | `QuickOpenTest.test_no_window_opens_last_layout_while_child_runs`: no windows, all four profiles known. Snapshot: one window `W1` with tabs for G1–G4 in layout order, `create_tab_group` `work` [T1, T2] and `work/foo` [T3], then `("activate_app", False, True)` and `("activate_window", "W1")` after the last tab or group call; child alive; output has `tidepool: opened 4 tab(s) from the last layout`. After release: applied, refresh's summary says `opened 0 tab(s)`, still one window. | fake iterm2, real child |
| 2 | A window exists: it is activated while the child runs, no tab opened | `QuickFrontTest.test_window_exists_activated_no_tab_opened`: window with G1. Snapshot: `activate_app` then `activate_window W1`; no `create_tab`, `Window.async_create`, `create_tab_group`, `add_to_tab_group`, `remove_from_tab_group` or `query_profiles` call before release; no `from the last layout` line. | fake, real child |
| 3 | A quick tab for a session missing from the new layout is closed after the refresh | `QuickCloseTest.test_quick_tab_for_ended_session_closed`: no window; old layout G1–G4; child writes a new layout without G3. After: `("close_tab", <G3's tab>, True)` once, after the summary line's apply calls; window keeps G1, G2, G4; output has the summary line before `tidepool: closed 1 tab(s) for sessions that have ended`; `result["closed"] == 1`. | fake, real child |
| 4 | A tab for such a session already open before the press is not closed | `QuickCloseTest.test_already_open_tab_for_ended_session_kept`: window with tabs `ENDED` and G1; old layout has both plus G2; new layout G1, G2. After: no `close_tab` call; the `ENDED` tab is still in the window; no `closed` line; `result["closed"] == 0`; G2 opened by the refresh. | fake, real child |
| 5 | A layout entry whose profile is not loaded is skipped by the quick phase and opened by the refresh | `QuickLoadTest.test_unloaded_profile_skipped_then_opened`: known profiles G1–G3; a profiles file with all four and `load_after = 1`. Snapshot: tabs for G1–G3 only, exactly one `query_profiles`, no `could not open` line, `opened 3 tab(s) from the last layout`. After: a `create_tab` for G4 in `W1`; nothing closed. | fake, real child |
| 6 | (added) The quick phase asks once and does not wait | `QuickLoadTest.test_asks_once_nothing_loaded`: no profiles known, `load_after` huge. Snapshot: exactly one `query_profiles`, no window, no activate call, no quick line. | fake, real child |
| 7 | (added) Late activation when the refresh opened the window | `QuickLoadTest.test_refresh_opened_window_brought_to_front`: as 6, but the profiles file loads on the second query. After: `Window.async_create` then `("activate_app", False, False)` and `("activate_window", "W1")`. | fake, real child |
| 8 | Missing layout: no quick phase, the refresh fails as before | `QuickSkipTest.test_missing_layout`: no layout. `world.calls` is exactly the one `alert` call (`tidepool refresh failed`, `run \`tidepool iterm\` first`); no `async_get_app`; no child run; output has no quick line. `QuickSkipTest.test_unreadable_layout`: layout file `not json`; same, message `not valid JSON`. | fake |
| 9 | (added) A layout without `refresh_argv` still gets the quick phase, then fails as today | `QuickSkipTest.test_no_refresh_argv_quick_then_fail`: window opened from the layout, then the alert `run \`tidepool iterm\` once`; nothing closed. | fake |
| 10 | A press while a refresh runs: the quick phase runs, and the refresh is skipped with today's message | `QuickBusyTest.test_second_press_runs_quick_and_skips`: window with G1; first press, wait for the child; second press returns `"busy"`; wait until a second `activate_window` call appears (bounded); output has the skip line once; one child run until release. | fake, real child |
| 11 | (added) Two presses with no window open one window | `QuickBusyTest.test_two_presses_open_one_window`: no window; two presses back to back. After release: exactly one `Window.async_create`, four tabs in total, the second quick phase only activates. | fake, real child |
| 12 | (added) The key binding passes through the quick phase | `QuickRpcTest.test_key_runs_quick_phase`: via `daemon` and `world.rpcs["tidepool_refresh"]`, window with G1: `activate_window` before the child's log line exists. | fake, real child |
| 13 | Unchanged: the new-session key's refresh (step 10) | `QuickUnchangedTest.test_start_refresh_without_quick_has_no_quick_phase`: `start_refresh(object(), home)` with no window: no `activate_*` call, no quick line, the window is created only after the child ran (by the refresh's apply); `result["closed"] == 0`. | fake, real child |
| 14 | (added) A failed quick phase does not stop the refresh | `QuickFailTest.test_activate_error_reported_refresh_goes_on`: `world.activate_error = RuntimeError("x")`, window with G1: output has `tidepool: could not bring up the window: x`; the refresh is applied; no alert. | fake, real child |
| 15 | (added) A failed refresh closes nothing | `QuickFailTest.test_failed_refresh_closes_nothing`: no window; child exits 2. Quick tabs stay; no `close_tab`; the alert as today. | fake, real child |
| 16 | (added) A quick tab already closed by the operator is not counted | `QuickFailTest.test_close_of_gone_tab_ignored`: as 3, but the test removes G3's tab from the window before release. No exception, no `closed` line, `result["closed"] == 0`. | fake, real child |
| 17 | (added) Pure helper | `EndedTabsTest.test_ended_quick_tabs`: given `[(G1, a), (G3, b), (G4, c)]` and a layout with G1, G4, returns `[b]`; empty layout returns all in order; empty list returns `[]`. | pure |
| 18 | (added) `apply_layout` with no record is unchanged | Covered by the unchanged `tests/test_iterm_tabs.py` (exact call lists and counts). Plus `RecordTest.test_record_lists_opened_tabs_and_window`: `apply_layout(..., record=r)` on an empty world gives `r["opened"]` with four `(guid, tab)` pairs in layout order, `r["window"]` the new window, `r["app"]` set, and the same counts as without a record. | fake |
| 19 | (added) The window lock works on 3.9 across loops | `RecordTest.test_window_lock_new_per_loop`: two `asyncio.run` calls each get a usable lock (acquire, release) and the second is a different object. | real asyncio |
| 20 | The existing step 07, 10 and 11 tests pass unchanged | `make check`, and `git diff build -- tests/test_iterm_refresh.py tests/test_refresh_lock.py tests/test_refresh_argv.py tests/test_iterm_new.py tests/test_start*.py tests/test_misc_group.py tests/test_assist*.py tests/test_suggest.py tests/test_survey.py tests/test_groups_cli.py tests/test_iterm_tabs.py` is empty. | real suite |
| 21 | Mac checks | T17 (13.Q1) and T18 (13.Q2) in `docs/MAC-CHECKS.md`, held complete by `tests/test_docs.py` `MacChecksTest` (count 53, sources, results table). | docs test; the real behaviour on Dan's Mac |

### Mac checks to write (in `docs/MAC-CHECKS.md`, after T16)

**T17. The window first, after a restart.** Source: `13.Q1`. Run: 1. Press the refresh
key once so the layout is current. 2. Quit iTerm2 (Cmd-Q) and start it again. 3. If
iTerm2 restored the tidepool window, close it (Cmd-Shift-W). 4. Press the refresh key and
watch the clock. 5. Read Scripts > Manage > Console. Expect: the tidepool window with
the last layout's tabs, in their groups, appears within about 2 seconds, in front; the
console shows `tidepool: opened N tab(s) from the last layout` first, then, when the
refresh finishes, `wrote N profiles ...` and the summary line. A session started on a
host since the last refresh gets its tab only then. If a session ended since the last
refresh, its tab appears and then closes, and the console shows `tidepool: closed 1
tab(s) for sessions that have ended`. If not: record the seconds to the window, the
console, and the iTerm2 version.

**T18. The window to the front.** Source: `13.Q2`. Run: 1. Open a second, non-tidepool
iTerm2 window (Cmd-N) and put another app's window (for example Safari) over the
tidepool window. 2. Click the second iTerm2 window so iTerm2 is active and the tidepool
window stays covered. 3. Press the refresh key. 4. Minimise the tidepool window
(Cmd-M), click the second iTerm2 window, press the key again. Expect: (3) the tidepool
window comes to the front at once, before the refresh's lines appear, and nothing is
opened; the summary line later says `opened 0 tab(s)` unless a session is new. (4)
Record whether the minimised window comes back; nothing is promised. If not: record what
came to the front and the console.

Also point T15's **Expect** at T17 ("The refresh runs; T17 checks how fast the window
appears").

## 7. Verification

```sh
make check
python3 -m unittest tests.test_iterm_quick -v
python3 -m unittest tests.test_iterm_refresh tests.test_iterm_new tests.test_iterm_tabs tests.test_misc_group tests.test_docs -v
git diff build --stat
git diff build -- tests/ ':!tests/test_iterm_quick.py' ':!tests/fakes/'   # only test_docs.py: 51->53 and REQUIRED
git diff build -- docs/DESIGN.md                                             # section 2 untouched; 3.5 Refresh changed
python3 -c "import ast,sys; ast.parse(open('tidepool/iterm_tabs.py').read(), feature_version=(3,9))"
grep -n "^import\|^from" tidepool/iterm_tabs.py                               # asyncio, json, os, sys, iterm2 only
```

The verifier should also check by reading `tidepool/iterm_tabs.py`: `refresh()` with
`quick=None` adds no iTerm2 call; `apply_layout` with `record=None` is unchanged;
`new_session` still calls `start_refresh` without `quick`; the lock is created lazily.

## 8. Deviations

- **`tests/test_docs.py` is edited** (count `51` to `53`, `REQUIRED` gains `13.Q1`,
  `13.Q2`), as steps 10 to 12 did for their Mac checks. The brief names Mac checks but
  not this test.
- **The "behind another app" Mac check (T18) is set up with iTerm2 active**, because an
  iTerm2 key binding fires only while iTerm2 is the active app. The call still asks
  iTerm2 to activate ignoring other apps, so a system-wide way of invoking the function
  would also work.
- **Late activation may take focus from another app** on today's `iterm2` module, which
  always sends `ignoring_other_apps` (Findings). The code asks for `False`; nothing
  works around the module.
- **A skipped press's own quick tabs are never closed**: only a press that runs the
  refresh closes the quick tabs it opened. The brief says "this press's quick phase".
- **DESIGN 3.5 *Refresh* changes** (written by the implementer with the code; brief's
  "Docs"): each invocation first runs the quick phase (points 1–4 of section 5 of this
  plan, including the console lines and that a missing or unreadable layout skips it);
  the "already running" case runs the quick phase and then skips; step 6 gains the late
  activation and the closing of the press's own quick tabs for sessions not in the new
  layout; point 5 of "Applying the layout" gains "except tabs the same press's quick
  phase opened for sessions no longer in the layout" ; the new-session refresh is noted
  as having no quick phase. README "What a refresh does": the key brings the window up
  first from the last layout, then refreshes; "Existing tabs are never reopened, closed
  or reconnected" gains the same exception; the two console lines are quoted.

## 9. Out of scope

- Any change to `tidepool iterm`, the layout format, the profiles, D21, D26 or section 2.
- The new-session key (`tidepool_new()`): no quick phase, and it does not take the window
  lock (its own find-or-create race with a refresh is as before).
- Closing any other tab for an ended session, reordering tabs, or reconnecting.
- Making the local host's `--print-state light` faster (sandy's side).
- Live status (D22).
