# Step 07: Refresh key binding

Planned 2026-12-08 against `build` at `7f3a00c` (branch `step-07-refresh-key`).

**Read this first: one convention cannot be kept as written.** PLAN.md says no existing
test is edited unless the brief names it. `tests/test_iterm_tabs.py`
`StaticTest.test_script_imports` pins the iTerm2 script's imports to exactly
`{json, os, sys, iterm2}`. The refresh function has to run `tidepool iterm` as a child
process inside iTerm2's asyncio event loop and wait on a timer, which needs `asyncio`
(standard library). This plan widens that one expected set by exactly `"asyncio"`; the
test's intent (standard library plus `iterm2`, nothing from `tidepool`) is kept, and no
other existing test or golden is changed. **The operator must approve this edit before
implementation.** Other options, both worse:
(a) a second script file outside `tidepool/` that loads `iterm_tabs.py` by path at run time
(no test edit, but a two-file install and a path coupling between them);
(b) run the child with blocking calls from `os` only (`posix_spawn` and `waitpid`), which
would freeze the script's connection to iTerm2 for the length of a refresh.

No rule of `CLAUDE.md` is relaxed. Section 2 of `docs/DESIGN.md` is not changed.
Open question 3's remaining part (a launchd timer) is **not needed** by this step: the
brief's criteria cover only the key binding, and this plan ships no timer and leaves the
question open (recommendation in section 8).

The planner has **already written** the contracts in `docs/DESIGN.md`: in §3.5, the layout
key `refresh_argv`, the script's new home (`Scripts/AutoLaunch`) and its *Refresh*
behaviour, and *One refresh at a time* (the lock); in §5 item 3, how the binding works
(settled) and the timer (still open). The implementer codes to them and changes them only
to fix a disagreement with this plan, explained in the step report.

## 1. Outcome

`tidepool iterm` takes an exclusive file lock for the whole of a run, so two refreshes
(from the key, from a terminal, or both) never interleave; a second run says it is waiting
and then does its own full refresh. Its layout file gains `refresh_argv`, the command that
repeats the run. The iTerm2 script `tidepool/iterm_tabs.py` becomes a long-running script
installed in iTerm2's `Scripts/AutoLaunch` folder: on start it registers the script
function `tidepool_refresh()`; a key bound by hand to *Invoke Script Function*
`tidepool_refresh()` runs `refresh_argv`, waits for iTerm2 to load the new profiles, and
applies the layout exactly as step 06 does (new sessions get tabs in the tidepool window,
regrouped). A second press while one is running is skipped. Hard failures raise an iTerm2
alert. The README documents setup; the Mac checks for step 09 are listed in 7.2.

## 2. Findings

### Read

- `CLAUDE.md`, `PLAN.md` (conventions, briefs 06–09), `docs/DESIGN.md` (all),
  `docs/SANDY-CONTRACTS.md` (nothing new is needed from sandy), `steps/06-iterm2-front-end.md`
  (all, including the operator's answers 1–6).
- Code at `7f3a00c`: `tidepool/{cli,iterm,iterm_files,iterm_tabs,carry}.py`,
  `tests/fakes/{__init__,fake_host,fake_iterm2}.py`, `tests/test_iterm_tabs.py`,
  `tests/test_iterm_cli.py`, `tests/test_iterm_files.py`, `tests/test_iterm.py`
  (`test_iterm_imports_pure`), `tests/test_list_cli.py` (`run_tidepool`, `pid_gone`),
  `tests/test_python_floor.py`, `Makefile`, `README.md`. `make check`: 392 tests, OK
  (2026-12-08, Python 3.13 here; CI runs 3.9).
- The spike `spikes/d18-groups/` (local, gitignored; read only, nothing copied). Its
  `tab_groups.py` registers `tidepool_spike_regroup()` with `@iterm2.RPC` and
  `async_register(connection)` inside `iterm2.run_forever(main)`. **Result 9 (the key
  binding) and 10 (restart) are blank: Dan has not run them.** Nothing in this plan rests
  on a spike result for the binding; it rests on the documentation below, and the binding
  itself is Mac check K2.

### iTerm2 documentation read on 2026-12-08 (fetched with `curl` from iterm2.com)

| Page | What it says that this plan relies on |
|---|---|
| Python API 0.26, Registration (`python-api/registration.html`) | `RPC(func)` adds `async_register(connection, timeout=None)`; "An RPC is a function in a script that iTerm2 can invoke in response to some action, such a a keypress"; signature = name plus argument names; "When waiting for an RPC to return, iTerm2 will stop waiting for the RPC after the timeout elapses." |
| Tutorial, RPCs (`python-api/tutorial/rpcs.html`) | The daemon example: `@iterm2.RPC` inside `main`, `await f.async_register(connection)`, `iterm2.run_forever(main)`. **Invocation:** "Go to Preferences > Keys and click the + button. Select Invoke Script Function as the action and enter a function call", e.g. `name()`. RPC names "exist in a single global name space". **Timeouts:** "By default, iTerm2 stops waiting for a function's result after five seconds. The function continues to run until completion." Errors "are propagated up the call chain and shown in an alert with a traceback." |
| Tutorial, Daemons (`python-api/tutorial/daemons.html`) | Long-running scripts go in `~/Library/Application Support/iTerm2/Scripts/AutoLaunch` and are launched at startup; a new one "does not get launched until iTerm2 is restarted, but you can always run it by selecting it from the Scripts menu". `run_forever` keeps the script running after `main` returns. |
| Tutorial, Running a Script (`python-api/tutorial/running.html`) | Basic scripts are `.py` files in `Scripts`, run by iTerm2's own `python3`; "Make sure you don't have a PYTHONPATH environment variable set when you run your script." |
| Profiles > Keys (`documentation-preferences-profiles-keys.html`) | Action list includes "Invoke Script Function - Calls a function registered by a script." |
| Preferences > Keys (`documentation-preferences-keys.html`) | Global Key Bindings use the same actions; presets can be imported/exported. Says nothing about the stored format. |
| Python API 0.26, Preferences (`python-api/preferences.html`) | `async_set_preference(connection, key, value)`; the documented `PreferenceKey` list has no key-binding entry. |
| Python API 0.26, Profile (`python-api/profile.html`) | `PartialProfile.async_query(connection, guids=None, properties=['Guid', 'Name']) -> List[PartialProfile]`; `Profile.guid` "globally unique ID for this profile". Source: `class PartialProfile(Profile)`, so `.guid` is there. |
| Python API 0.26, Alert (`python-api/alert.html`) | `iterm2.Alert(title, subtitle, window_id=None)`; `await alert.async_run(connection)` shows it, adding an OK button when none is defined; raises `RPCException` on failure. |
| Python API 0.26, Keyboard (`python-api/keyboard.html`) | `KeystrokeMonitor`, `KeystrokeFilter`, `KeystrokePattern` exist (see "not chosen" below). |

iTerm2 source (`gnachman/iTerm2` `master`, `api/library/python/iterm2/iterm2/`): in
`registration.py`, `async_register(connection, timeout=None)` subscribes the handler; in
`connection.py`, each incoming message is dispatched with `ensure_future`, so **a second
invocation runs while the first is still awaiting**: the script needs its own guard
against overlapping refreshes.

### Answers to the brief's research questions

- **Mechanism.** A key bound to *Invoke Script Function* calling a function registered with
  `@iterm2.RPC` by a script that is running: confirmed by the RPC tutorial and the Keys
  pages. The script must be long-running, so it moves to `Scripts/AutoLaunch` (started
  with iTerm2) and uses `run_forever`.
- **Installed by tidepool or by hand?** The key binding is **by hand**. iTerm2 keeps key
  bindings in its preferences; the documentation offers only the Settings UI and preset
  import/export, documents neither format, and the API's preference keys include no key
  binding. Writing iTerm2's preferences from outside (for example `defaults write`) is
  undocumented and iTerm2 may overwrite it while running. The script file itself is a
  plain copy into `Scripts/AutoLaunch`; this step documents the copy, and step 08's
  installer may do it.
- **Open question 3, timers.** Still open; not needed here (section 8).

### Not chosen (for the implementer, and the operator's information)

- **A `KeystrokeMonitor` plus `KeystrokeFilter` in the script** would catch a fixed key with
  no Settings step, but only while a terminal session has focus, with the key hard-coded,
  and swallowing that key in every session. The brief's lead (Invoke Script Function) is
  simpler and user-configurable. Not planned; the operator may ask for it later.
- **Waiting on the RPC inline with a long `async_register` timeout.** The documentation
  does not say what iTerm2 shows when a function outlives its timeout. The function
  instead starts the refresh as a background task and returns at once, well inside the
  default 5 seconds.
- **An `O_EXCL` lock file or a PID file.** A crashed run would leave it behind. `fcntl.flock`
  is released by the kernel when the process ends. Checked here: two `os.open`s of the same
  file in one process conflict under `flock` (`BlockingIOError`, errno 11) and the second
  succeeds after the first fd is closed; `flock` on a regular file behaves the same on
  macOS (BSD `flock`).
- **A lock file inside the state folder.** `tests/test_iterm_cli.py`
  `test_unwritable_profiles_dir_exit_2` asserts the state folder does not exist after a
  failed profiles write; a lock there would create it first. The lock is the sibling file
  `STATE.lock` instead (§3.5).
- **A lock in `DynamicProfiles` or on the profiles file itself.** Any extra file there is
  parsed by iTerm2, and the atomic rename replaces the inode, so a lock on it locks nothing.
- **`pgrep -f PATTERN` in any wait loop** (tests or shipped code): it matches the waiting
  shell's own command line. Not used anywhere in this plan; waits are on a pipe (`select`
  with a timeout) or a file's existence.
- **Never run `tmux`, `docker`, `sandy`, `ssh` or iTerm2 here.** Everything is faked.

### Checked here

- `asyncio.create_subprocess_exec(..., stdin=DEVNULL, stdout=PIPE, stderr=PIPE)` with
  `asyncio.wait_for(proc.communicate(), t)` under `asyncio.run` returns the child's status
  and output (Python 3.13 here; the API is unchanged since 3.8, so 3.9 in CI).

### Not checkable here

That iTerm2 invokes the function on the key, that `run_forever` keeps the script alive in
`AutoLaunch` across restarts, that `PartialProfile.async_query` reflects a newly written
Dynamic Profiles file, whether the alert shows as documented, and whether `ssh` run by the
script (a child of iTerm2, not of a login shell) finds Dan's SSH agent. Planned from the
documentation above; these are Mac checks K1–K8 (7.2).

## 3. Files

| File | Change |
|---|---|
| `tidepool/iterm.py` | Add pure `refresh_argv(...)`; `render_iterm(..., refresh_argv=None)` adds the layout key when given. |
| `tidepool/iterm_files.py` | Add `LOCK_SUFFIX`, `lock_path(state_dir)`, `refresh_lock(path, on_wait)`. |
| `tidepool/cli.py` | `_iterm`: take the lock around gather-to-write; pass `refresh_argv` to `render_iterm`. |
| `tidepool/iterm_tabs.py` | Add `import asyncio`; constants; `summary_line`; `child_env`; `read_refresh_argv`; `wait_for_profiles`; `refresh`; `start_refresh`; `daemon`; `load_layout` validates the optional `refresh_argv`; `__main__` runs `iterm2.run_forever(daemon)`. `main` and `apply_layout` keep their behaviour and output. |
| `tests/fakes/fake_iterm2.py` | Additive: `RPC`, `run_forever`, `PartialProfile.async_query`, `Alert`; `World.rpcs`, `World.profiles_file`, `World.load_after`, `World.sync_profiles()`. Existing behaviour unchanged. |
| `tests/fakes/fake_tidepool.py` | New. A fake `tidepool` child for the script's refresh tests (6.3). Not a test module. |
| `tests/test_refresh_lock.py` | New. The lock, unit and through the CLI. |
| `tests/test_refresh_argv.py` | New. `refresh_argv` pure and via the CLI's layout. |
| `tests/test_iterm_refresh.py` | New. The script's refresh against the fake `iterm2` and fake or real `tidepool`. |
| `tests/test_iterm_tabs.py` | **One edit (operator approval needed, see top):** in `StaticTest.test_script_imports`, the expected set becomes `{"asyncio", "json", "os", "sys", "iterm2"}`. Nothing else in the file changes. |
| `README.md` | Status line; replace "Opening the tabs" install-by-hand text with the AutoLaunch install, key binding setup, what a refresh does, the lock, failures. |
| `docs/DESIGN.md` | Already changed by the planner (§3.5, §5 item 3). |

Not changed: every other existing test, fixture and golden (in particular
`tests/fixtures/iterm/layout-grouped.json`, which `render_iterm` still reproduces because
`refresh_argv` defaults to `None`), `tidepool/{attach,carry,config,gather,groups,hosts,listing,merge,printstate,utctime}.py`,
`.github/`, `.claude/`, `docs/SANDY-CONTRACTS.md`.

## 4. Interfaces

Python 3.9 syntax everywhere; `tidepool/` modules other than the script keep
`from __future__ import annotations`; standard library only (plus `iterm2` in the script).

### 4.1 `tidepool/iterm.py` (stays pure; no new imports)

```python
def refresh_argv(tidepool_command: Sequence[str], *,
                 config_path: Optional[str] = None,
                 display_name: Optional[str] = None,
                 profiles_dir: Optional[str] = None,
                 state_dir: Optional[str] = None,
                 tidepool_command_text: Optional[str] = None) -> List[str]:
    # list(tidepool_command) + ["iterm"]
    # + (["--config=" + config_path] if config_path else [])
    # + (["--display-name=" + display_name] if display_name else [])
    # + (["--profiles-dir=" + profiles_dir] if profiles_dir else [])
    # + (["--state-dir=" + state_dir] if state_dir else [])
    # + (["--tidepool-command=" + tidepool_command_text]
    #    if tidepool_command_text is not None else [])

def render_iterm(document, *, tidepool_command, config_path=None, tz=None,
                 refresh_argv: Optional[Sequence[str]] = None) -> Rendered
    # unchanged, except: when refresh_argv is not None, layout["refresh_argv"] =
    # list(refresh_argv), added as the layout's LAST key. None: key absent (goldens unchanged).
```

The caller makes paths absolute; this function does no I/O. The `=` forms keep a value
that starts with `-` from being read as an option.

### 4.2 `tidepool/iterm_files.py`

```python
LOCK_SUFFIX = ".lock"

def lock_path(state_dir: str) -> str:
    # os.path.abspath(state_dir) + LOCK_SUFFIX
    # e.g. "/Users/user/Library/Application Support/tidepool.lock"

@contextlib.contextmanager
def refresh_lock(path: str, on_wait: Callable[[], None]) -> Iterator[None]:
    # os.makedirs(os.path.dirname(path), exist_ok=True)
    # fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    # try:
    #     try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    #     except BlockingIOError:
    #         on_wait()
    #         fcntl.flock(fd, fcntl.LOCK_EX)      # blocks; Ctrl-C raises KeyboardInterrupt
    #     yield
    # finally:
    #     os.close(fd)                            # releases the lock; the file stays
```

New imports: `contextlib`, `fcntl`, and `Iterator` from `typing`. Errors from `makedirs`
or `os.open` propagate as `OSError`.

### 4.3 `tidepool/cli.py`: `_iterm`

The option surface of `tidepool iterm` is unchanged. Flow (changes in bold):

1. Config, folders, `--tidepool-command` parsing, `cmd_config`, `mode`: as today (errors
   exit 2 before any lock is taken; nothing is created).
2. **`lp = lock_path(state_dir)`. Enter `refresh_lock(lp, on_wait)`, where `on_wait` writes
   `tidepool: iterm: another refresh is running; waiting for it to finish\n` to stderr and
   flushes it.** An `OSError` from taking the lock: stderr `tidepool: cannot write
   {printable(lp)}: {e.strerror or e}`, exit 2.
3. Inside the lock: gather, `build_document`, `read_previous`, `carry_forward`, render,
   the three writes (unchanged order and error handling), **then leave the lock**. The
   stdout/stderr report and the exit status follow as today (they may be inside or after
   the `with`; the files are already written).
4. **`render_iterm(..., refresh_argv=refresh_argv(command, config_path=cmd_config,
   display_name=args.display_name, profiles_dir=abspath(args.profiles_dir) if
   args.profiles_dir else None, state_dir=abspath(args.state_dir) if args.state_dir else
   None, tidepool_command_text=args.tidepool_command))`.** `command` is the same list the
   profiles use.

`KeyboardInterrupt` while waiting: caught by `main` as today (stderr `tidepool:
interrupted`, exit 130); nothing written.

### 4.4 `tidepool/iterm_tabs.py` (the iTerm2 script)

Imports exactly `asyncio`, `json`, `os`, `sys`, `iterm2` (plus `__future__` if wanted).
Imports nothing from `tidepool`. Must parse as 3.9.

```python
REFRESH_TIMEOUT = 600.0     # seconds before the child is killed
PROFILE_WAIT = 10.0         # seconds to wait for iTerm2 to load the profiles
PROFILE_POLL = 0.25         # seconds between profile queries
ALERT_TITLE = "tidepool refresh failed"
_refresh = {"task": None}   # the running refresh task, if any (keeps a reference)

def summary_line(counts: dict) -> str
    # exactly the line main() prints today (main is changed to use it; output identical)

def child_env(environ) -> dict
    # dict(environ) without "PYTHONHOME" and "PYTHONPATH"

def read_refresh_argv(path: str) -> list
    # layout = load_layout(path); argv = layout.get("refresh_argv")
    # None -> raise LayoutError(f"{path}: has no refresh command; run `tidepool iterm` "
    #                           "once in a terminal first")
    # (load_layout's own "not found; run `tidepool iterm` first" message is kept as is)

async def wait_for_profiles(connection, guids) -> set
    # returns the GUIDs still missing. No guids -> set() without querying.
    # Loop: found = {p.guid for p in await iterm2.PartialProfile.async_query(connection)};
    # missing = set(guids) - found; return when empty or PROFILE_WAIT has passed
    # (loop.time()); else await asyncio.sleep(PROFILE_POLL).
    # Any exception from async_query: return set() (cannot ask; go on).

async def refresh(connection, home=None) -> dict
    # result: {"exit": int or None, "applied": bool, "counts": dict or None,
    #          "error": str or None}

def start_refresh(connection, home=None) -> str
    # "busy" if _refresh["task"] exists and not done (prints the skipped line);
    # else _refresh["task"] = asyncio.ensure_future(refresh(connection, home)); "started"

async def daemon(connection) -> None
    # @iterm2.RPC
    # async def tidepool_refresh():
    #     return start_refresh(connection)
    # await tidepool_refresh.async_register(connection)     (default timeout)
    #   exception -> say("tidepool: could not register tidepool_refresh(): {e}"); return
    # say("tidepool: ready; bind a key to the script function tidepool_refresh()")

if __name__ == "__main__":
    iterm2.run_forever(daemon)
```

**Module constants are read at call time** (as globals inside the functions, never bound
as default argument values), so tests can set `mod.PROFILE_WAIT = 0.2` and the like.

`load_layout` additionally checks: if `"refresh_argv"` is present it must be a non-empty
list of strings, each non-empty, else `LayoutError(f"{path}: refresh_argv is not a list of
strings")`. Absent is fine (step 06 layouts).

**`refresh(connection, home=None)`**, in order (`home` defaults to
`os.path.expanduser("~")`; `path = default_layout_path(home)`):

1. `argv = read_refresh_argv(path)`; `LayoutError` → fail with `str(e)`.
2. Start: `proc = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.DEVNULL,
   stdout=PIPE, stderr=PIPE, cwd=home, env=child_env(os.environ))`. `OSError` → fail with
   `f"cannot run {argv[0]}: {e.strerror or e}"`.
3. `out, err = await asyncio.wait_for(proc.communicate(), REFRESH_TIMEOUT)`. On
   `asyncio.TimeoutError`: `proc.kill()` (ignore `ProcessLookupError`), `await proc.wait()`,
   fail with `f"tidepool iterm did not finish within {REFRESH_TIMEOUT:g} seconds"` (`600 seconds` by default).
4. Decode both as UTF-8 with `errors="replace"`; `say` each stdout line, then each stderr
   line, unchanged.
5. `rc = proc.returncode`. Not 0 and not 1 → fail with `f"tidepool iterm exited with
   status {rc}"` plus, if stderr has lines, `"\n"` + its last 10 lines joined by `"\n"`.
6. `layout = load_layout(path)` (`LayoutError` → fail).
7. `missing = await wait_for_profiles(connection, [t["guid"] for t in layout["tabs"]])`;
   if any: `say(f"tidepool: iTerm2 has not loaded {len(missing)} profile(s) after
   {PROFILE_WAIT:g} seconds; opening the rest")`.
8. `counts = await apply_layout(connection, layout)`; `say(summary_line(counts))`.
9. Return `{"exit": rc, "applied": True, "counts": counts, "error": None}`.

*fail(message)*: `say("tidepool: refresh failed: " + message)`; then
`await iterm2.Alert(ALERT_TITLE, message).async_run(connection)` inside `try/except
Exception: pass` (an alert that cannot be shown must not raise out of the task); return
`{"exit": rc-or-None, "applied": False, "counts": None, "error": message}`. The whole body
of `refresh` is wrapped so that **no exception escapes the task**: an unexpected one is
reported through *fail* with `repr(e)`.

**`main(connection)`** keeps its behaviour and output (apply the current layout once,
print the summary line); it is no longer what `__main__` runs. Running the file from the
Scripts menu now starts the daemon (registers the function) rather than applying once;
README says so.

### 4.5 The fake `iterm2` additions (`tests/fakes/fake_iterm2.py`)

All additive; existing tests' behaviour is unchanged.

- `World.rpcs = {}`; `World.profiles_file = None`; `World.load_after = 0`;
  `World.queries = 0`; `World.sync_profiles()` reads `profiles_file` (`{"Profiles": [...]}`)
  into `known_profiles` (`Guid` → `Name`, replacing it).
- `mod.RPC(func)`: sets `func.async_register = async (connection, timeout=None)` that
  appends `("register", func.__name__, sorted(inspect.signature(func).parameters), timeout)`
  to `world.calls` and stores `world.rpcs[func.__name__] = func`; returns `func`. A
  `World.register_error` (default `None`), when set, is raised instead.
- `mod.PartialProfile.async_query(connection, guids=None, properties=None)` (static,
  async): appends `("query_profiles",)`, increments `queries`; when `profiles_file` is set
  and `queries > load_after`, calls `sync_profiles()`; returns objects with `.guid` for
  every key of `known_profiles`. `World.query_error`, when set, is raised instead.
- `mod.Alert(title, subtitle, window_id=None)` with `async_run(connection)` appending
  `("alert", title, subtitle)` and returning `1000`.
- `mod.run_forever(coro)`: like `run_until_complete` (tests do not rely on it blocking).

## 5. Behaviour and edge cases

- **Lock scope.** From just before gathering to just after the third write. Usage and
  configuration errors exit before it, so they never wait and never create the lock file.
  The waiting run does its **own full gather** after it gets the lock: it never reuses the
  first run's result, so the second refresh reflects the later state.
- **Lock location.** `STATE.lock` beside the state folder (default
  `~/Library/Application Support/tidepool.lock`). Never inside `DynamicProfiles` (iTerm2
  parses every file there) and never inside the state folder (a run that fails at the
  profiles write must leave the state folder untouched, as step 06's test asserts). The
  file is never deleted (deleting a lock file races with a waiter that has it open).
- **Why the files cannot be corrupted.** Each file was already written atomically
  (step 06), so no reader sees half a file. The lock adds that the three files of one run
  (profiles, layout, document) are never interleaved with another run's, and that one
  run's carry-forward reads the document the previous run wrote, not one being replaced.
- **Second key press while a refresh runs:** skipped with one console line; no child is
  started; the running refresh is unaffected. A key press while a refresh runs from a
  terminal: the script starts its child, which waits on the lock (its "waiting" line
  appears in the console), then refreshes.
- **Background task.** The script function returns `"started"` or `"busy"` immediately,
  so iTerm2's 5-second default never expires. The task object is kept in `_refresh` so it
  is not garbage-collected mid-run.
- **The child.** No shell (`refresh_argv` is exec'd as a list). stdin `/dev/null` (it must
  never read the script's stdin). Working folder `$HOME` (iTerm2 does not document the
  script's working folder). `PYTHONHOME`/`PYTHONPATH` removed: iTerm2's own Python
  environment must not leak into tidepool's interpreter; the checkout fallback command
  (`/usr/bin/env PYTHONPATH=CHECKOUT ...`) sets its own `PYTHONPATH`, which still works.
- **Exit statuses.** `0`, and `1` (some host did not answer; its profiles were kept by
  carry-forward) apply the layout. `2` (config or write error), `130`, a signal (negative
  `returncode`), or anything else: fail, alert, nothing applied.
- **First use.** No layout, or a step-06 layout without `refresh_argv`: the refresh fails
  with an alert telling the operator to run `tidepool iterm` in a terminal once. After
  that every refresh rewrites `refresh_argv`, so a changed `--config`, `--display-name` or
  `--tidepool-command` is picked up by running `tidepool iterm` with the new options once.
- **`--state-dir`.** The script reads only the default state folder. A run with another
  `--state-dir` writes `refresh_argv` into a layout the script never reads; README says the
  key works only with the default state folder. (Kept uniform rather than special-cased.)
- **Profiles not yet loaded.** iTerm2 reloads Dynamic Profiles asynchronously after the
  file changes. The refresh waits up to 10 s for every layout GUID to be known, then
  proceeds anyway; tabs whose profile is still unknown fail individually as in step 06
  (logged, counted), and the next refresh opens them.
- **`async_query` unavailable or failing** (an older `iterm2` module): no wait; apply at
  once.
- **Daemon start opens nothing.** Starting iTerm2 (AutoLaunch) neither refreshes nor
  opens a window: no SSH at startup and no uninvited window. The key does both.
- **Two copies of the script** (one in `Scripts`, one in `AutoLaunch`, both started): the
  second registration of the same function signature may be refused by iTerm2; the
  script prints `could not register` and stays idle. README tells the operator to remove
  the step-06 copy in `Scripts`.
- **D26 / D24.** A refresh never attaches: every new tab opens to the placeholder.
- **D2.** Nothing new is asked of sandy; the refresh is `tidepool iterm` as before.

## 6. Tests

### 6.1 Acceptance criteria → tests

| # | Criterion | Tests | Fake or real |
|---|---|---|---|
| 1 | What tidepool ships for the binding is tested to run `tidepool iterm` with the right arguments, against fakes | `test_refresh_argv.RefreshArgvTest.test_minimal` (`(["/usr/local/bin/tidepool"])` → `["/usr/local/bin/tidepool", "iterm"]`), `.test_all_options_in_order` (every option set, exact list), `.test_values_starting_with_dash_kept_whole`; `.test_render_adds_last_key` (`render_iterm(..., refresh_argv=[...])`: `list(layout)[-1] == "refresh_argv"`), `.test_render_without_is_unchanged` (equals `layout-grouped.json`); `test_refresh_argv.CliTest.test_layout_carries_refresh_argv` (CLI with `--config`, `--profiles-dir`, `--state-dir`, `--tidepool-command`, `--display-name slug`: exact list, paths absolute), `.test_config_from_env_made_absolute` (`TIDEPOOL_CONFIG` relative path, cwd = repo → absolute `--config=`), `.test_default_run_minimal` (no options except a temp `HOME` config at the default path and `--tidepool-command`: `[..., "iterm", "--tidepool-command=..."]`, no `--config`); `test_iterm_refresh.ChildTest.test_runs_refresh_argv_exactly` (fake child logs its argv: equals the layout's `refresh_argv`, including an argument with a space and one starting `--x=`), `.test_child_env_and_cwd` (child logs `PYTHONPATH`/`PYTHONHOME` absent, `cwd == home`, stdin at EOF), `EndToEndTest.test_key_refresh_opens_new_session` | argv: real code; child: fake `tidepool` (`tests/fakes/fake_tidepool.py`) under the script with fake `iterm2`; end to end: real `tidepool iterm` with fake `ssh` and fake `iterm2` |
| 2 | A refresh while a previous one is still running does not corrupt the profiles file (lock or equivalent, tested) | `test_refresh_lock.LockUnitTest.test_second_waits_until_first_releases` (test holds `flock` on the path; a thread enters `refresh_lock`; `on_wait` fires; the thread is still blocked after 0.3 s; release; thread finishes within 5 s), `.test_free_lock_does_not_call_on_wait`, `.test_released_after_exception` (raise inside the `with`; a `LOCK_NB` attempt then succeeds), `.test_lock_path_beside_state_dir`; `test_refresh_lock.CliLockTest.test_waits_while_locked_then_refreshes` (6.2), `.test_lock_not_in_state_or_profiles_dir`, `.test_lock_released_after_run` (after a run, `LOCK_NB` succeeds), `.test_concurrent_runs_leave_valid_files` (6.2); `test_iterm_refresh.GuardTest.test_second_press_skipped` (6.2), `.test_after_done_starts_again` | lock: real `fcntl` on temp files; CLI: real `tidepool iterm` with fake `ssh`; guard: fake `iterm2`, fake child |
| 3 | Setup steps documented; the Mac check for the binding recorded for step 09 | README section (verifier reads it against §3.5); Mac checks K1–K8 in 7.2, carried into the step report | docs; the binding itself is real only on the Mac |
| 4 (added) | A refresh applies the layout as step 06 does: new sessions get tabs in the existing tidepool window, no new window | `EndToEndTest.test_key_refresh_opens_new_session` (6.2); `RefreshTest.test_exit_1_still_applies` | real `tidepool iterm` + fake `ssh` + fake `iterm2` |
| 5 (added) | The script waits for iTerm2 to load new profiles, bounded | `WaitTest.test_waits_until_loaded` (`load_after = 3`: four `query_profiles` calls precede the first `create_tab`; no "has not loaded" line), `.test_gives_up_and_goes_on` (never loaded, `PROFILE_WAIT = 0.2`: the "has not loaded 1 profile(s)" line, `failed == 1`, other tabs opened), `.test_query_error_no_wait`, `.test_no_tabs_no_query` | fake `iterm2` |
| 6 (added) | Hard failures are reported, by console line and alert, and nothing is applied | `FailTest.test_no_layout` (alert subtitle names "run `tidepool iterm`"; no child started; no window call), `.test_layout_without_refresh_argv`, `.test_exit_2_alerts_with_stderr_tail` (fake child prints 12 stderr lines, exits 2: alert subtitle is the status line plus exactly the last 10), `.test_signal_exit_fails`, `.test_cannot_start` (`argv[0]` a missing path), `.test_timeout_kills_child` (`REFRESH_TIMEOUT = 0.5`, child logs its pid and waits on a file that never appears: alert subtitle `tidepool iterm did not finish within 0.5 seconds`; the child pid is gone, checked with `tests/test_list_cli.pid_gone`), `.test_alert_failure_swallowed` (`Alert.async_run` raises: `refresh` still returns the failed result) | fake `iterm2`, fake child |
| 7 (added) | The daemon registers `tidepool_refresh()` with no arguments and opens nothing at start | `DaemonTest.test_registers_function` (`("register", "tidepool_refresh", [], None)` is the only call; "ready" line printed), `.test_register_failure_reported`, `.test_invocation_starts_refresh` (call `world.rpcs["tidepool_refresh"]()` → `"started"`, await the task, child ran once) | fake `iterm2` |
| 8 (added) | `main` (apply once) is unchanged; the layout's optional `refresh_argv` is validated | existing `MainTest.*` unchanged and passing; `test_iterm_refresh.LayoutTest.test_refresh_argv_validated` (subTests: `[]`, `"x"`, `[1]`, `[""]` → `LayoutError` naming the path), `.test_layout_with_refresh_argv_loads` | fake `iterm2` |

### 6.2 Tests in detail

`tests/test_refresh_lock.py`

- `CliLockTest.test_waits_while_locked_then_refreshes`: `FakeHosts` with one host
  answering `light-two-sessions.json`; temp `--profiles-dir`, `--state-dir`;
  `fd = os.open(lock_path(state), O_RDWR|O_CREAT)`; `fcntl.flock(fd, LOCK_EX)`; start
  `subprocess.Popen([sys.executable, "-m", "tidepool", "iterm", ...], cwd=ROOT, env=...,
  stdout=PIPE, stderr=PIPE, text=True)`. Read one stderr line with a helper
  `read_line(stream, timeout=10)` using `select.select` (fail the test on timeout, never
  block forever). Assert it equals the waiting message. Wait 1.0 s; assert
  `proc.poll() is None` and the profiles file does not exist and the fake `ssh` log is
  empty (it has not gathered while waiting). `os.close(fd)`. `communicate(timeout=30)`:
  exit 0, profiles file is valid JSON with 2 profiles. Kill the child in a cleanup if
  still running.
- `CliLockTest.test_concurrent_runs_leave_valid_files`: hosts whose fake `ssh` sleeps
  0.5 s; start two `Popen` runs together; both exit 0 within 60 s; the profiles, layout and
  document files each parse and equal the content of a single later run's files apart
  from `generated_at`; no temp files remain in the profiles folder, its parent, or the
  state folder. (Timing-independent: asserts outcomes only, not which run waited.)
- `CliLockTest.test_lock_not_in_state_or_profiles_dir`: after a run, `lock_path(state)`
  exists, `os.listdir(profiles) == ["tidepool.json"]`, and the state folder holds exactly
  the layout and document.

`tests/test_iterm_refresh.py` (loads the script as `test_iterm_tabs.load_script` does;
import that helper or repeat it; runs coroutines with `asyncio.run`; each test sets
`mod.PROFILE_POLL = 0.01` and small `PROFILE_WAIT`/`REFRESH_TIMEOUT` where it needs them;
`HOME` is a temp folder passed as `home=`, and `os.environ` is patched with
`mock.patch.dict` where the child needs `FAKE_*` variables):

- A helper writes a layout (from `layout-grouped.json` plus `refresh_argv`) into
  `default_state_dir({"HOME": home})`.
- `ChildTest.test_runs_refresh_argv_exactly`: `refresh_argv = [sys.executable,
  FAKE_TIDEPOOL, "iterm", "--config=/home/user/a b.conf", "--x=-y"]`; the fake child logs
  `sys.argv[1:]`; assert equal to `refresh_argv[2:]`, `result["exit"] == 0`,
  `result["applied"]`.
- `GuardTest.test_second_press_skipped`: inside one `asyncio.run`: `daemon(conn)`, then
  call `world.rpcs["tidepool_refresh"]()` twice back to back → `"started"`, `"busy"`; the
  console has the skipped line once; the fake child (told by env to wait until a release
  file exists, polling every 0.02 s) is released by creating that file; await
  `mod._refresh["task"]`; the child's log has exactly one run.
- `EndToEndTest.test_key_refresh_opens_new_session`: `FakeHosts`; config `[host host-c]`;
  host-c first answers `light-no-sessions.json`. Run the real CLI once:
  `run_tidepool(["iterm", "--config", cfg, "--tidepool-command", CMD], env)` with
  `env = fh.env(TZ="UTC")`, `CMD = "/usr/bin/env PYTHONPATH=" + quote(ROOT) + " " +
  quote(sys.executable) + " -m tidepool"` (so the child needs no particular cwd), default
  folders under `fh.home`. World: one existing window with one non-tidepool tab and one
  tab whose GUID is `profile_guid("host-c", "old-0000")` (an ended tidepool session, so
  that window is the tidepool window); `world.profiles_file` = the written profiles file.
  Switch host-c to `light-two-sessions.json`. With `os.environ` patched to `env`:
  `await mod.refresh(conn, home=str(fh.home))`. Assert: `result["exit"] == 0`; the fake
  `ssh` log shows host-c asked twice in total; the calls include `create_tab` in `W1` for
  `profile_guid("host-c", "alpha-1111aaaa")` and `profile_guid("host-c", "beta-2222bbbb")`;
  no `Window.async_create`; the console shows `wrote 2 profiles to` and the summary line
  `opened 2 tab(s)`.
- `RefreshTest.test_exit_1_still_applies`: fake child exits 1 with a stderr line: no
  alert, the line echoed, the layout applied.

### 6.3 `tests/fakes/fake_tidepool.py`

Run as `python fake_tidepool.py ARGS...`. Standard library, 3.9 syntax. Behaviour from
environment variables:

- `FAKE_TIDEPOOL_LOG` (required): append one JSON line `{"argv": sys.argv[1:], "cwd":
  os.getcwd(), "pid": os.getpid(), "pythonpath": os.environ.get("PYTHONPATH"),
  "pythonhome": os.environ.get("PYTHONHOME"), "stdin": sys.stdin.read()}`.
- `FAKE_TIDEPOOL_WAIT_FOR`: if set, poll every 0.02 s until that path exists.
- `FAKE_TIDEPOOL_STDERR`: text written to stderr; `FAKE_TIDEPOOL_SIGNAL`: kill itself with
  that signal number; `FAKE_TIDEPOOL_EXIT`: exit status (default 0).

It writes no layout; tests that need the layout applied write it beforehand (the script
re-reads it after the child exits).

## 7. Verification

### 7.1 Here

```sh
make check                                   # all tests; 392 existing plus the new ones
git diff --name-status build -- tests/ | grep -v '^A'
#   expected: "M tests/fakes/fake_iterm2.py" and "M tests/test_iterm_tabs.py" only
git diff build -- tests/test_iterm_tabs.py   # exactly one changed line: "asyncio" added to the expected set
git diff build -- tests/fixtures/            # empty: no golden changed
grep -rln 'import iterm2' tidepool/          # only tidepool/iterm_tabs.py
grep -rn 'pgrep' tidepool/ tests/            # nothing
python3 -m tidepool iterm --help             # options unchanged
git diff --name-only build | grep -v '^\(tidepool/\|tests/\|README.md\|docs/DESIGN.md\|steps/\|COUNT.jsonl\)'   # nothing
```

The verifier also reads the README's refresh section against §3.5, and checks that every
new CLI test uses temporary folders and a temporary `HOME`.

### 7.2 Mac checks for Dan (in the step report; gathered into `docs/MAC-CHECKS.md` by step 09)

From a checkout on the Mac, with a working `~/.sandy/tidepool.conf` and Settings >
General > Magic > Enable Python API on.

- **K1 Install.** `python3 -m tidepool iterm` once. Then
  `mkdir -p ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch && cp tidepool/iterm_tabs.py ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py`;
  remove any step-06 copy at `~/Library/Application Support/iTerm2/Scripts/tidepool_tabs.py`.
  Start it with Scripts > AutoLaunch > `tidepool_tabs.py`. Scripts > Manage > Console shows
  `tidepool: ready; bind a key to the script function tidepool_refresh()` and no window
  opens.
- **K2 Bind.** Settings > Keys > Key Bindings > `+`; pick an unused shortcut (for example
  ⌃⌥⌘R); action *Invoke Script Function*; function call `tidepool_refresh()`. Press it:
  within the host timeout the console shows `wrote N profiles to ...` and
  `tidepool: opened ...`; the tidepool window appears (or is reused) with every session.
- **K3 New session appears (the brief's check).** On a host, `sandy --start` a new
  session. Press the key. A tab for it appears in the same tidepool window, in its group,
  showing the placeholder; tabs you had attached stay attached.
- **K4 Double press.** Press the key twice quickly: the console shows `a refresh is
  already running; this one is skipped` once and one summary line.
- **K5 Key and terminal together.** Run `python3 -m tidepool iterm` in a terminal and press
  the key while it runs: one of them prints `another refresh is running; waiting for it to
  finish`; both finish; iTerm2 shows no Dynamic Profiles error.
- **K6 Failure alert.** Temporarily move `~/.sandy/tidepool.conf` away; press the key: an
  alert `tidepool refresh failed` with `exited with status 2` and the "no such file" line.
  Move it back.
- **K7 SSH from the script.** Every host that answers in a terminal also answers from the
  key (console has no `unreachable` / `Permission denied` for it). If one fails only from
  the key, record the console line: iTerm2's script environment may lack your SSH agent.
- **K8 Restart.** Quit and reopen iTerm2; without starting anything by hand, press the
  key: it refreshes (AutoLaunch started the script). Record the iTerm2 version.

## 8. Deviations

- **Edit to one existing test not named by the brief** (`test_script_imports`, adding
  `asyncio`): see the top. Needs operator approval.
- **The script's `__main__` changes from "apply once" to the daemon.** Step 06 documented
  running `tidepool_tabs.py` from the Scripts menu to apply the layout once; a key binding
  needs a script that stays running and registers a function, and two copies registering
  the same function would clash. `main` (apply once) is kept, unchanged and tested, and is
  what each refresh runs after `tidepool iterm`. README and §3.5 updated.
- **The script moves to `Scripts/AutoLaunch`** (§3.5), so the function exists whenever
  iTerm2 runs.
- **Layout gains `refresh_argv`** (additive, `layout_version` stays 1, §3.5): the script must
  know how to run tidepool from iTerm2's environment, where `PATH` and `TIDEPOOL_CONFIG`
  are not the terminal's.
- **New file `STATE.lock`** beside the state folder (§3.5).
- **Open question 3, timer: not decided.** This step ships no timer, which needs no
  decision. Recommendation to the operator: no launchd timer for now (it would SSH to every
  host on a schedule and need a LaunchAgent installed and removed by step 08, while the key
  covers D21); close the question as "no timer" or schedule a later step.
- **For the operator (not acted on):** the key binding cannot be installed by tidepool
  (section 2). A `KeystrokeMonitor`-based key in the script would avoid the manual step at
  the cost of a hard-coded key; ask if wanted.

## 9. Out of scope

- Copying the script into `Scripts/AutoLaunch` and a `tidepool` command on `PATH` (step 08;
  its installer should install the script there, not in `Scripts`).
- `docs/MAC-CHECKS.md` and the README rewrite (step 09); this step updates only the README
  sections it changes.
- A launchd timer (open question 3), refreshing at iTerm2 start, a `KeystrokeMonitor` key,
  tab titles (open question 9), live status (D22), `attach` warning by itself (open
  question 6), nesting groups by script (D25).

## Operator answers (2026-12-08)

1. **Test edit approved:** `StaticTest.test_script_imports` in `tests/test_iterm_tabs.py` gains `"asyncio"` in its expected import set. Nothing else in existing tests or goldens changes.
2. **No launchd timer for now.** Record open question 3's timer part as settled in `docs/DESIGN.md` §5 item 3: no timer; the key covers D21; revisit only if the operator adds a step.

## Orchestrator additions

- **Placeholder path in `docs/SANDY-CONTRACTS.md`** (operator-approved): line 54's example `workspace_path` uses a real username. Replace that username with `user` (`/Users/user/dev/foo/zork`) and change nothing else in the file. Check the file for any other real username and replace it the same way.
- **Placeholder path in `steps/01-parse-print-state.md`** (operator-approved): line 149's sanitisation note names a real username; replaced with `<user>`.
