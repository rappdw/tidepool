# Step 14: Agent activity on tabs

Planned 2026-12-12 against `build` at `85369a8` (branch `step-14-agent-activity-tabs`).

**Read this first.**

- **The step can be built as briefed, and section 2 of `docs/DESIGN.md` is not changed.**
  D22 says tidepool shows activity "only once sandy publishes it"; D31 (the operator's,
  2026-12-12) has the step build against the agreed shape now and detect the field by its
  presence. So the code reads `activity` when sandy sends it and shows nothing otherwise;
  with every sandy released today, nothing changes on screen (no `ACTIVITY` column, no
  suffix). That keeps D2 and D22.
- **D15 and the `list` column (operator answer, 2026-12-12).** Absolute times, as D15 is
  written: the column shows the summary and when it began, in the Mac's local time
  (`waiting since 13:02`), with the local date added when that is not the document's day.
  No durations anywhere. Tab titles and profile names carry the state only. (The first
  draft of this plan used `waiting 12m`; that is superseded.)
- **Existing goldens change, additively, because the brief adds fields:**
  `tests/fixtures/merge/document-six-hosts.json` and `document-grouped.json` gain
  `"activity": null` on each session. `tests/fixtures/iterm/layout-grouped.json` and
  `layout-misc.json` gain `"title"` on each tab. No other line of them changes. The
  hand-written `tests/fixtures/list/*.txt` and `iterm/profiles-grouped.json` do **not**
  change. **One existing test is edited,** as in steps 10 to 13, because the brief adds
  Mac checks: `tests/test_docs.py` (count `53` becomes `57`; `REQUIRED` gains `14.M1` to
  `14.M4`). The fakes `tests/fakes/fake_iterm2.py` and `tests/fakes/fake_tidepool.py`
  gain behaviour additively.
- **No new sandy interface is used.** The field is recorded in
  `docs/SANDY-CONTRACTS.md` as *proposed, not yet published*. When sandy ships it, the
  operator should update tidepool's consumer registration, rappdw/sandy#662 (it says to
  update it "when tidepool starts reading anything new"). A step may not post there.

## 1. Outcome

When sandy reports `activity` on a running daemon session:

- `tidepool list` shows an `ACTIVITY` column, last, such as `waiting since 13:02`,
  `idle since 2026-12-05 11:00` (date only when not the document's day), blank for a
  session whose activity is unknown; the state alone when `since` is unknown. The column is
  shown only when at least one session has a known summary, so today's output is
  unchanged. `tidepool list --json` carries an `activity` object, or `null`, on every
  session.
- `tidepool iterm` names each profile `NAME[ (attached)] · STATE` and sets its tab title
  to `HOST:NAME · STATE` for a known state, and leaves both as today when the state is
  unknown. Profile GUIDs do not change.
- While a tidepool tab exists, the iTerm2 script polls every `[iterm] activity_poll`
  seconds (default 30; `0` turns it off). Each poll runs `tidepool list --json` with
  the refresh's environment and sets the title of each tidepool tab whose state
  changed. It writes no profile and opens, closes, moves or regroups no tab. A host that
  does not answer makes its sessions' state unknown, and their suffix is removed. Polls
  never overlap each other, and no poll runs while a refresh runs.

The parser accepts the agreed shape strictly but forgivingly: an unknown `summary` or
`state` value is unknown for that item only, and a malformed `activity` makes that
session's activity unknown with a host warning. The host still succeeds.

## 2. Findings

### The sandy field (read 2026-12-12)

`https://api.github.com/repos/rappdw/sandy/issues/685` and its comments, fetched with
`curl` (public, read only). Issue open, last updated 2026-12-12T15:28:45Z.

- **The shape is exactly the brief's.** `activity` on each `running_containers[]` entry:
  `null`, or `{"summary", "since", "sessions": [{"agent", "session_id",
  "session_name", "state", "since", "last_event_ts", "subagents_active", "detail"}]}`.
  Additive, with no `schema_version` bump.
- **Semantics from the issue:** states are `working`, `waiting`, `idle` and `ended`.
  `summary` is the most urgent session state (`waiting` > `working` > `idle` > `ended`),
  `null` when there are no entries. Its `since` is the earliest `since` among the
  sessions in that state. `sessions` holds only the current run of the container. `null`
  means unknown (an agent without a hook, the feature off, no record yet). Sandy applies
  no staleness threshold: it publishes `since` and `last_event_ts` and leaves that to
  consumers. Sandy re-validates the record: `agent` is `claude` or `codex`; `session_id`
  matches `[A-Za-z0-9._-]{1,128}`; times are UTC or `null`; `subagents_active` is a
  non-negative integer (at most 256); `detail` is from an allowlist of notification
  types, else `null`; `session_name` is a declared name, else `null`.
- **Light mode:** operator comment, 2026-12-12: option 1. `--print-state light` carries
  `activity` as full mode does. There is no not-computed marker, as the brief says.
- Related: rappdw/sandy#503 (broader, later). The consumer side is rappdw/tidepool#37.

Nothing on this machine can produce real output with the field: sandy has not shipped
it, and running sandy here is not allowed. The fixture is built from the brief and the
issue, and says so in `tests/fixtures/README.md`.

### iTerm2: changing a tab's title (read 2026-12-12)

The `iterm2` module is not installed here. `pip download iterm2` (2.33, sdist) and
`iterm2==1.1`, `iterm2==0.26` (wheels) went into the session scratchpad and were read as
text. iTerm2's own source was fetched raw from `gnachman/iTerm2` `master` with `curl`.
The tree API showed `PTYTab.m` now lives at `sources/TerminalView/PTYTab.m`; the old
`sources/PTYTab.m` path returns 404.

| Call or behaviour | Source | Finding |
|---|---|---|
| `Tab.async_set_title(title: str) -> None` | `iterm2/tab.py` 2.33 line 444; also in 1.1 (`tab.py` line 209); absent in 0.26, which has no `tab.py` at all | "Changes the tab's title. This is equivalent to editing the tab's title with the menu item Edit Tab Title. The title is an interpolated string. `title`: The new title. Set it to an empty string to use the default value." It invokes the method `iterm2.set_title(title: ...)` on the tab id. Raises `RPCException` on failure. The script already relies on tab groups, which only recent modules have, so 1.1 or later is a safe floor. |
| What `iterm2.set_title` does | `PTYTab.m`: `objectMethodRegistry` registers `set_title`, and `setTitleWithCompletion:title:` calls `[self setTitleOverride:title]` | It sets the same **title override** the profile's `Custom Tab Title` sets. So a title set by the poll beats escape-sequence titles, as the profile's does (DESIGN 3.5). |
| When the profile's `Custom Tab Title` is applied | `PseudoTerminal.m` `addSession:inTabAtIndex:`: when the profile has `Use Custom Tab Title`, `[tab setTitleOverride:...]` runs **only when the tab is added**. `PTYSession.m` `reloadProfile`/`sessionProfileDidChange` contain no `KEY_CUSTOM_TAB_TITLE` | A refresh that rewrites a profile does **not** change the title of a tab that is already open. Only the poll changes open tabs' titles, and a tab opened by a refresh starts with the state the refresh saw. |
| Title is an interpolated string | as above, and DESIGN 3.5 | The base title written to the layout is escaped like `Custom Tab Title` (`\` as `\\`). The suffix ` · STATE` holds no `\`, so nothing more is needed. |

### The code as it is (`85369a8`)

- `printstate.parse_print_state` builds `Session` (frozen dataclass, nine fields, built
  positionally in `tests/test_merge.py` and `tests/test_printstate.py`). New fields must
  go **last, with defaults**, so those tests still pass unchanged.
- `merge._host_entry` builds session dicts in a fixed key order and normalises times
  with `_time` (warning on an unreadable time). `carry._SESSION_KEYS` lists the same
  keys for carried sessions. `carry.check_previous` must keep accepting documents
  without `activity` (every `iterm-document.json` written before this step).
- `listing.render_list(document, tz)` is pure, with `_HEADER` of six columns. Rows are
  right-stripped, so an empty **last** column adds nothing to a row.
- `iterm.render_iterm` writes `Name` as `printable(display name) + " (attached)"` when
  clients > 0, `Custom Tab Title` as `tab_title(s)`, and layout tabs
  `{guid, profile, group, host, sandbox}`. Layout keys after `tabs`: `path`,
  `parent_profile`, `start_argv`, `refresh_argv` (last). `test_start_argv` asserts the
  last four keys when all are given; `test_refresh_argv` asserts `refresh_argv` is last.
- `iterm_tabs.py` (the script): `_refresh["task"]` is the running refresh (the key's
  `press` or the new-session refresh). `window_lock()` serialises quick phases and the
  apply. `child_env(environ, path)` builds the refresh's environment.
  `find_tidepool_window` reads every session's profile (one `get_profile` RPC each).
  `daemon()` registers the two functions and returns; `run_forever` keeps the loop.
  `DaemonTest.test_registers_function` asserts `world.calls` is exactly the two
  `register` calls, and other daemon tests run for up to 15 s. So the poll loop must
  make no iTerm2 call and print nothing in its first 30 s (see section 5).
- `config.parse_config` accepts `[iterm]` keys `parent_profile` and `ungrouped_group`
  only. Any other key is an error.
- `tidepool list --json` writes only stdout and no file. Its exit status is 0, 1 (a host
  did not answer) or 2 (configuration). This is the poll's command (below).
- The gate: `make check` ran **873 tests, OK** here (Python 3.13.5; CI runs 3.9).

### Decisions taken here (the brief left them to the planner)

- **The poll command is `tidepool list --json`**, not a new subcommand. It gathers every
  configured host in light mode and prints, per session (host plus sandbox), its
  `activity` in the versioned document that renderers already read (D9). The script
  reads only `schema_version`, `sessions[].host`, `.sandbox` and `.activity.summary`.
  `tidepool iterm` records the command in the layout as `activity_argv`, built like
  `start_argv`.
- **`activity_poll`:** `0` (off) or a whole number of seconds from 5 to 3600; default
  30. Under 5, a poll would mostly overlap the next one (the operator's local host takes
  about 8 s to answer).
- **The base title goes in the layout** (`tabs[].title`), since the script imports
  nothing from tidepool and the display name is not otherwise in the layout.
- **The script remembers the title it last set on each tab.** It cannot know what an
  untouched tab shows (a tab keeps the title its profile had when it opened), so the
  first poll that sees a tab sets its title once. After that, a tab's title is set only
  when its state changes.

### Dead ends (do not do these)

- **Reading the activity record under `~/.claude/activity` or anything inside the
  sandbox.** It is not a contract (D2).
- **Choosing by sandy's version.** Detect by presence only (D31).
- **Rewriting profiles from the poll** to change titles. It would not change open tabs
  (finding above), and the brief forbids it.
- **`Session.async_set_name`** or the session's `name` variable: the tab title is the
  tab's override, which `Tab.async_set_title` sets.
- **Putting the state into the attach command's `--name`** (the placeholder). It is in
  `Command`, which would then change with every state, and the placeholder is not
  refreshed while shown (D15).
- **Durations in tab titles or profile names** (D15; D31 shows the state only).
- **An iTerm2 alert when a poll fails.** It would repeat every 30 s. Use one console
  line, repeated only when the message changes.
- **Starting the poll loop's first poll at once in `daemon()`.** Existing daemon tests
  assert exact calls and output (section 5).
- **Sorting waiting sessions first.** D31: mark only.

## 3. Files

| File | Change |
|---|---|
| `tidepool/printstate.py` | `ACTIVITY_STATES`, dataclasses `AgentActivity` and `Activity`, `Session.activity` and `Session.activity_problem` (last, with defaults), and the strict parse of `running_containers[].activity`. |
| `tidepool/merge.py` | Each session dict gains `activity` after `container`. Times are normalised; a malformed activity or an unreadable time becomes a host warning. |
| `tidepool/carry.py` | `_SESSION_KEYS` gains `activity` after `container`. Carried sessions get `activity: None`. `check_previous` stays tolerant of a missing or any-valued `activity`. |
| `tidepool/listing.py` | `activity_summary(session)`, `format_activity(session, generated_at, tz=None)`, and the conditional `ACTIVITY` column in `render_list`. |
| `tidepool/config.py` | `[iterm] activity_poll`; `Config.activity_poll: int = 30` (last field). |
| `tidepool/iterm.py` | `ACTIVITY_SEPARATOR`, `activity_suffix(session)`, `activity_argv(...)`; `Name` and `Custom Tab Title` gain the suffix; layout tabs gain `title`; `render_iterm(..., activity_poll=None, activity_argv=None)` writes `activity_poll` and `activity_argv` after `start_argv`, before `refresh_argv`. |
| `tidepool/cli.py` | `_iterm` passes `activity_poll=config.activity_poll` and `activity_argv=activity_argv(command, cmd_config)`. Nothing else changes. |
| `tidepool/iterm_tabs.py` | `load_layout` validates the new keys. New pure functions `activity_states`, `compose_title`, `plan_titles`, `poll_decision`. New coroutines `scan_tabs`, `poll_once`, `poll_loop`; `start_polling`. The one new iTerm2 call is `Tab.async_set_title`. `daemon()` starts polling after its ready lines. |
| `tests/fakes/fake_iterm2.py` | `FakeTab.title` (initially `None`), `FakeTab.async_set_title(title)` recording `("set_title", tab_id, title)`; `World.set_title_error` (raised by it when set). Additive. |
| `tests/fakes/fake_tidepool.py` | Opt-in `FAKE_TIDEPOOL_STDOUT_FILE`: after the wait, copy that file to stdout. Additive; docstring updated. |
| `tests/fixtures/print-state/light-activity.json` | New fixture (section 6). |
| `tests/fixtures/merge/document-six-hosts.json`, `document-grouped.json` | Regenerated: `"activity": null` added after `"container"` in each session; nothing else. |
| `tests/fixtures/iterm/layout-grouped.json`, `layout-misc.json` | Regenerated: `"title"` added after `"sandbox"` in each tab; nothing else. |
| `tests/fixtures/README.md` | The new fixture and its provenance; the regenerations. |
| `tests/test_activity_parse.py` | New: parser and merge. |
| `tests/test_activity_list.py` | New: `list` text and `--json`. |
| `tests/test_activity_iterm.py` | New: config key, profiles, layout, `tidepool iterm` CLI. |
| `tests/test_iterm_activity.py` | New: the script's poll. |
| `tests/test_docs.py` | `53` becomes `57`; `REQUIRED` gains `["14.M1", "14.M2", "14.M3", "14.M4"]`. Nothing else. |
| `docs/SANDY-CONTRACTS.md` | New section "1a. Proposed, not yet published: `activity` (rappdw/sandy#685)". |
| `docs/DESIGN.md` | 3 (what a session entry shows), 3.1, 3.2, 3.5, section 5 items 3 and 4. **Not section 2.** |
| `README.md` | The list column, the tab suffix and polling, `activity_poll`. |
| `docs/MAC-CHECKS.md` | L4, T19, T20, T21, and their rows in the results table. |

## 4. Interfaces

### 4.1 `tidepool/printstate.py`

```python
ACTIVITY_STATES = ("waiting", "working", "idle", "ended")

@dataclass(frozen=True)
class AgentActivity:
    agent: Optional[str]
    session_id: Optional[str]
    session_name: Optional[str]
    state: Optional[str]            # one of ACTIVITY_STATES, else None
    since: Optional[str]            # as sandy sent it; normalised in merge
    last_event_ts: Optional[str]
    subagents_active: Optional[int]
    detail: Optional[str]

@dataclass(frozen=True)
class Activity:
    summary: Optional[str]          # one of ACTIVITY_STATES, else None
    since: Optional[str]
    sessions: Optional[Tuple[AgentActivity, ...]]   # None: absent or null

@dataclass(frozen=True)
class Session:
    ...the nine existing fields, unchanged and in order...
    activity: Optional[Activity] = None
    activity_problem: Optional[str] = None   # why a present activity was not understood
```

`parse_activity(container: Dict[str, Any], cpath: str) -> Tuple[Optional[Activity], Optional[str]]`
(module-level, used for daemon containers that become a `Session`). It returns
`(activity, None)` or `(None, problem)`, and never raises.

### 4.2 The document (DESIGN 3.1), session entry

A new key, always present, after `container` and before `group`:

| Field | Type | Meaning |
|---|---|---|
| `activity` | object or `null` | Added with step 14. What the session's agents are doing, as sandy reports it (`activity` on `running_containers[]`, `docs/SANDY-CONTRACTS.md` 1a). `null` is unknown: sandy did not report it (every sandy before the field ships), reported `null`, or reported something tidepool did not understand (then the host has a warning). Otherwise `{"summary", "since", "sessions"}`, below. |

`activity` object (every key always present, in this order):

| Field | Type | Meaning |
|---|---|---|
| `summary` | `"waiting"`, `"working"`, `"idle"`, `"ended"` or `null` | The most urgent state, by sandy's rule. `null` when sandy gave `null` or a value tidepool does not know. |
| `since` | time or `null` | When the summary's state began. |
| `sessions` | list or `null` | sandy's per-agent-session entries, in sandy's order; `null` when sandy gave none or `null`. Each entry has, in order: `agent` (string or `null`), `session_id` (string or `null`), `session_name` (string or `null`), `state` (as `summary`), `since` (time or `null`), `last_event_ts` (time or `null`), `subagents_active` (integer ≥ 0 or `null`), `detail` (string or `null`). |

Times as everywhere in 3.1 (UTC, `Z`, whole seconds; sandy's two forms accepted).
Unknown keys of sandy's are not carried. A consumer that meets a document without
`activity` (written before step 14) treats it as `null`. `schema_version` stays 1
(additive).

### 4.3 `tidepool/listing.py`

```python
def activity_summary(session: Mapping[str, Any]) -> Optional[str]
    # session["activity"]["summary"] if it is one of ACTIVITY_STATES, else None;
    # tolerant of a missing key or a non-dict activity.
def format_activity(session: Mapping[str, Any], generated_at: Optional[str],
                    tz: Optional[tzinfo] = None) -> str
    # "" when activity_summary is None; the summary alone when since is missing or not a
    # time; else f"{summary} since HH:MM" in tz, or f"{summary} since YYYY-MM-DD HH:MM"
    # when since's local date is not the local date of generated_at (always, when
    # generated_at is missing or not a time).
render_list(document, tz=None) -> Tuple[str, str]   # signature unchanged
```

`render_list` appends a seventh column, header `ACTIVITY`, after `STARTED`, **only when
at least one session has a known summary**. The cell is `format_activity(s,
document["generated_at"])`. Otherwise the output is byte-for-byte today's. The
`--json` output is the document, so it carries `activity` with no change in `cli._list`.

### 4.4 Configuration (DESIGN 3.2)

`[iterm]` gains `activity_poll`. The value, with surrounding spaces dropped, must match
`[0-9]+` and be `0` or from `5` to `3600`. Otherwise:

```
PATH: [iterm]: activity_poll must be 0 (off) or a whole number of seconds from 5 to 3600, not 'VALUE'
```

(`VALUE` as `repr` of the raw value, like the other `[iterm]` messages.) Default `30`.
`Config.activity_poll: int = 30` is added after `ungrouped_group`. The unknown-key check
of `[iterm]` accepts the new key.

### 4.5 `tidepool/iterm.py`

```python
ACTIVITY_SEPARATOR = " · "        # " · "

def activity_suffix(session: Mapping[str, Any]) -> str
    # ACTIVITY_SEPARATOR + summary when listing.activity_summary(session) is known, else ""
def activity_argv(tidepool_command: Sequence[str],
                  config_path: Optional[str] = None) -> List[str]
    # list(tidepool_command) + ["list", "--json"] + (["--config=" + config_path] if config_path else [])
def render_iterm(document, *, tidepool_command, config_path=None, refresh_argv=None,
                 path_env=None, parent_profile=None, start_argv=None,
                 ungrouped_group=None,
                 activity_poll: Optional[int] = None,
                 activity_argv: Optional[Sequence[str]] = None) -> Rendered
```

Per profile:

- `Name`: `interp_escape(printable(display name) + (" (attached)" if clients > 0) + activity_suffix(s))`.
  So it reads `zork (attached) · waiting`.
- `Custom Tab Title`: `interp_escape(tab_title(s) + activity_suffix(s))`, such as
  `host-a:zork · waiting`.
- `Guid`, `Command` (including `--name=`, which stays the display name), `Semantic
  History`, tags and colours do **not** depend on activity.

Per layout tab, a sixth key after `sandbox`: `"title": interp_escape(tab_title(s))`, the
tab title **without** the suffix, escaped as `Custom Tab Title` is. `profile` stays the
profile's `Name` exactly as written (so it now includes the suffix).

Layout keys: `activity_poll` (integer) and `activity_argv` (list of strings) are written
only when given (not `None`), in this order after `start_argv` and before
`refresh_argv`. So the full order is `..., tabs, path, parent_profile, start_argv,
activity_poll, activity_argv, refresh_argv`. `tidepool iterm` always gives both.

### 4.6 `tidepool/cli.py`

`_iterm` adds to its `render_iterm` call:

```python
activity_poll=config.activity_poll,
activity_argv=activity_argv(command, cmd_config),
```

No new subcommand or option. `tidepool list` is unchanged apart from `render_list`.

### 4.7 The layout as the script reads it (DESIGN 3.5)

`load_layout` additionally refuses, as a `LayoutError` with a message in the style of
the existing ones:

- a tab whose `title` is present and not a non-empty string (`a tab is malformed`);
- a present `activity_poll` that is not an integer (not a bool) equal to 0 or from 5 to
  3600 (`activity_poll is not 0 or 5 to 3600`);
- a present `activity_argv` that is not a non-empty list of non-empty strings
  (`activity_argv is not a list of strings`).

All three keys are optional, so layouts written before this step still load.

### 4.8 The script (`tidepool/iterm_tabs.py`)

Constants and state:

```python
ACTIVITY_STATES = ("waiting", "working", "idle", "ended")   # same as printstate's
ACTIVITY_SEP = " · "                                    # same as iterm.ACTIVITY_SEPARATOR
POLL_FIRST_DELAY = 30.0   # seconds after the script starts before the loop first looks
POLL_RECHECK = 30.0       # longest single sleep of the loop
POLL_MIN_GAP = 1.0        # shortest sleep between two polls
POLL_TIMEOUT = 330.0      # seconds before the poll's child is killed (config timeout max 300, + margin)
POLL_ON = "tidepool: activity: polling every %d seconds while the tidepool window is open"
POLL_OFF = "tidepool: activity: polling is off ([iterm] activity_poll = 0)"
POLL_SET = "tidepool: activity: updated %d tab title(s)"
POLL_FAIL = "tidepool: activity poll failed: %s"
_poll = {"task": None, "running": False, "shown": {}, "guids": {},
         "failure": None, "announced": None}
```

Pure functions:

```python
def activity_states(text):
    """{(host, sandbox): summary or None} from `tidepool list --json` output.
    Raises LayoutError-like ValueError(message) when the text is not one JSON object
    with integer (not bool) schema_version 1 and a list `sessions`. Entries that are not
    objects, or lack a string host or sandbox, are skipped. summary is kept only when it
    is in ACTIVITY_STATES and activity is an object; anything else is None."""

def compose_title(base, summary):
    """base + ACTIVITY_SEP + summary when summary is in ACTIVITY_STATES, else base."""

def plan_titles(layout, states, tabs, shown):
    """[(tab_id, title, base)] to set, in the order of `tabs`.
    tabs: [(tab_id, guid)], every tidepool tab now open. shown: {tab_id: (title, base)}.
    For a tab whose guid is a layout tab with a `title`: base = that title, title =
    compose_title(base, states.get((host, sandbox))). For any other tab that has an
    entry in `shown`: title = base = shown[tab_id][1] (its session is gone, so its state
    is unknown). Any other tab is skipped. A tab is listed only when
    shown.get(tab_id, (None,))[0] != title."""

def poll_decision(interval, last_start, now):
    """(due, delay). interval: the layout's activity_poll, or None/0 for off.
    Off: (False, POLL_RECHECK). last_start None: (True, 0). Otherwise
    due = now - last_start >= interval; when not due, delay =
    min(last_start + interval - now, POLL_RECHECK). After a poll the loop calls this
    again, so a poll that ran past its interval gives (True, 0); the loop then sleeps
    POLL_MIN_GAP first (below)."""
```

Coroutines:

```python
async def scan_tabs(app, prefix):
    """[(window, tab, guid)] for every tab, in every terminal window, that holds a
    session whose profile GUID (original_guid, else guid) starts with the layout's
    guid_prefix; the first such session of a tab decides its guid. Reads each session's
    profile once per session_id (cached in _poll["guids"], including non-tidepool GUIDs;
    a failed read is not cached), and drops cache entries for sessions no longer open."""

async def poll_once(connection, home=None):
    """One poll. Returns {"skipped": None or a reason, "set": [(tab_id, title)],
    "error": None or message}. Reasons: "busy", "no-layout", "off", "refresh",
    "no-window". Never raises."""

async def poll_loop(connection, home=None, sleep=None, clock=None, rounds=None):
    """Runs until cancelled. sleep defaults to asyncio.sleep and clock to the loop's
    time(); rounds (tests only) stops after that many wake-ups."""

def start_polling(connection, home=None):
    """Starts poll_loop once; a second call while it runs does nothing. Returns
    "started" or "running". Keeps the task in _poll["task"]."""
```

`daemon()` calls `start_polling(connection)` as its last statement, after the ready
lines. It does not start polling when registering `tidepool_refresh()` failed (it
returns early, as today).

## 5. Behaviour and edge cases

### Parsing (`printstate.parse_activity`)

Applied to each `running_containers[]` entry with `daemon: true` that becomes a
`Session`. Entries that become `Unattachable`, and non-daemon entries, are not read.
Errors never escape: a problem sets `activity_problem` and `activity = None`, and the
rest of the host is unaffected.

- Key absent, or `null`: `(None, None)`.
- Not an object: problem `running_containers[I].activity: expected an object or null, got a string`
  (the existing `_bad` wording through `ShapeError`, then `str(e)`).
- `summary`: `null` gives `None`; a string in `ACTIVITY_STATES` is kept; any other
  string gives `None` with **no** problem (an unknown value); any other type is a
  problem.
- `since`: string or `null`, else a problem. It is not checked as a time here (merge
  does that).
- `sessions`: absent or `null` gives `None`; otherwise a list, else a problem. Each item
  must be an object, else a problem (`...activity.sessions[K]: expected an object, got
  ...`). In each item: `agent`, `session_id`, `session_name`, `detail`, `since`,
  `last_event_ts` are each a string or `null`, else a problem; `state` is as `summary`;
  `subagents_active` is `null` or an integer (not a bool) ≥ 0, else a problem
  (`expected a non-negative integer or null`).
- Unknown keys at either level are ignored.
- The first problem found is the one reported. The whole `activity` is then unknown.
  One bad item does not keep the others.

### Merging (`merge._host_entry`)

- `activity` is `None` or the object of 4.2. `since`, and each item's `since` and
  `last_event_ts`, go through the existing `_time` with the field names
  `activity.since`, `activity.sessions[K].since` and `activity.sessions[K].last_event_ts`.
  So an unreadable time becomes `null` with today's warning (`SANDBOX: activity.since
  "yesterday" is not a time tidepool can read; shown as unknown`).
- `activity_problem` adds the warning `SANDBOX: activity is not understood (PROBLEM);
  shown as unknown`.
- Warnings keep today's order: the session's own time warnings first (`started_at`,
  `updated_at`, `last_used_at`), then the activity warnings. Sessions are still sorted
  by sandbox.
- `group` and `display_name` are added after `activity`, so the key order is
  `host, sandbox, workspace_path, workspace_exists, agents, attached_clients,
  started_at, updated_at, last_used_at, container, activity, group, display_name`.

### Carrying forward (`carry`)

- A carried session's `activity` is `None`. Its host did not answer, so its state is
  unknown (the brief's rule for polls, applied to refreshes too). It is never copied
  from the earlier document.
- `check_previous` does not look at `activity`. An earlier document without it, or with
  any value, stays usable.

### `tidepool list`

- The column appears only when at least one session in the document has a known
  summary. Unknown rows are then blank in that column. Because it is the last column
  and lines are right-stripped, a blank cell adds no trailing spaces.
- The cell is the summary and `since HH:MM` in the Mac's local time (`tz`), or `since
  YYYY-MM-DD HH:MM` when that local date is not the local date of the document's
  `generated_at` ("today" is the document's day, so `render_list` stays pure). A null or
  unreadable `since` shows the state alone (`waiting`). No durations (D15).
- Nothing about activity goes to stderr except the host warnings above, which `list`
  already prints.
- With group blocks, the column works the same way (it is part of each row).

### Profiles and the layout

- The suffix is added only for a known summary. An unknown summary (`null`, absent, not
  understood, or a carried session) gives exactly today's `Name` and `Custom Tab Title`.
- `Command` is unchanged by activity, so the GUIDs, the attach command and the
  placeholder's name do not change when the state changes.
- `title` in each layout tab has no suffix and no ` (attached)`; it is `tab_title(s)`,
  escaped.

### The poll (`poll_once`)

In order:

1. If `_poll["running"]` is true: return `skipped: "busy"`. Else set it, and clear it in
   a `finally`.
2. Load the layout (`default_layout_path(home)`). A `LayoutError` gives
   `skipped: "no-layout"`, with no line printed.
3. If `activity_poll` is absent or `0`, or `activity_argv` is absent: `skipped: "off"`.
   No iTerm2 call is made and nothing is printed.
4. If a refresh is running (`_refresh["task"]` exists and is not done): `skipped:
   "refresh"`. This covers the key's quick phase too, which runs inside that task.
5. `app = await iterm2.async_get_app(connection)`; `tabs = await scan_tabs(app,
   layout["guid_prefix"])`. None: `skipped: "no-window"`. ("The tidepool window
   exists" is the same as "some tab is a tidepool tab": `find_tidepool_window` returns a
   window exactly then.)
6. Run `activity_argv` with no shell, stdin `/dev/null`, stdout and stderr piped, the
   working folder `home`, and `env=child_env(os.environ, layout.get("path"))` (the
   refresh's environment). Wait up to `POLL_TIMEOUT`; on timeout, kill and reap it, and
   the poll has failed (`tidepool list did not finish within 330 seconds`). A failure to
   start is `cannot run ARGV0: STRERROR`. An exit status other than 0 or 1 is
   `tidepool list exited with status N`, plus `: LAST STDERR LINE` when there is one.
   Stderr is otherwise discarded: no per-poll console noise.
7. If a refresh started while the child ran (the check of step 4 again): discard the
   result and return `skipped: "refresh"`. No title is set.
8. `states = activity_states(stdout)`. A `ValueError` is a failure with its message. **A
   failed poll (steps 6 or 8) uses `states = {}`**, so every suffix the script set is
   removed. The state is unknown, never the last value kept.
9. Re-load the layout. A refresh may have rewritten it while the child ran. If it cannot
   be loaded now, stop here with `skipped: "no-layout"`.
10. `async with window_lock()`: check step 4 again (a refresh may have started); scan the
    tabs again; `plan = plan_titles(layout, states, [(tab.tab_id, guid) for _, tab,
    guid in tabs], _poll["shown"])`; for each `(tab_id, title, base)` call
    `tab.async_set_title(title)`. On success record `_poll["shown"][tab_id] = (title,
    base)`. An exception from one tab is swallowed and the next goes on; that tab is not
    recorded, so the next poll tries again. Drop `shown` entries for tabs no longer open.
11. Console: when at least one title was set, `POLL_SET % n`. On a failure, `POLL_FAIL %
    message` only when the message differs from `_poll["failure"]`; then remember it. A
    successful poll sets `_poll["failure"] = None`.

What the poll never does: write any file, call `async_create_tab`, `Window.async_create`,
`async_close`, `async_create_tab_group`, `async_add_to_tab_group`,
`async_remove_from_tab_group`, `App.async_activate`, `Window.async_activate` or
`iterm2.Alert`.

### The loop (`poll_loop`) and announcements

```
await sleep(POLL_FIRST_DELAY)
last_start = None
loop:
    interval = the layout's activity_poll (None if the layout cannot be loaded, the key
               is absent, or activity_argv is absent)
    announce(interval)
    due, delay = poll_decision(interval, last_start, clock())
    if due:
        last_start = clock()
        await poll_once(connection, home)
        due, delay = poll_decision(interval, last_start, clock())
        if due:                      # the poll overran its interval
            delay = POLL_MIN_GAP
    await sleep(delay)               # never 0 after a poll; capped at POLL_RECHECK
```

In words, the next poll starts `interval` seconds after the previous one **started**. A
poll that ran longer than the interval is followed by the next one `POLL_MIN_GAP` after
it ended, so the long poll delays it. The loop never sleeps more than `POLL_RECHECK`
seconds at a time, so a refresh that changes `activity_poll` (through the config and
`tidepool iterm`) takes effect within 30 s. Every round is wrapped in
`try/except Exception`: an unexpected error prints `POLL_FAIL % repr(e)` (deduplicated as
above) and the loop goes on. `asyncio.CancelledError` is not caught (it is a
`BaseException` from 3.8).

`announce(interval)`: when `interval` differs from `_poll["announced"]`, a positive
interval prints `POLL_ON % interval` and `0` prints `POLL_OFF`. `None` prints nothing.
Then `_poll["announced"] = interval`. So nothing is printed while no layout has the key,
and nothing is printed for a layout written before this step.

**Why `POLL_FIRST_DELAY`.** Existing daemon tests assert that `daemon()` makes exactly
the two `register` calls and prints only the ready lines, and they run for up to 15
seconds with no `HOME` patched. A loop that looked at once would read the real
`~/Library/...` layout on a Mac, and could call the fake iTerm2. With the delay, the
loop does nothing during those tests, and `asyncio.run` cancels it at the end.

### Easy to get wrong

- `Session` fields must be added **last with defaults**; `Config.activity_poll` likewise.
- The script must not import anything from tidepool or anything new. It needs only
  `asyncio`, `json`, `os`, `sys` and `iterm2`.
- `compose_title` in the script and `activity_suffix` in `iterm.py` must give the same
  text (a test holds them together).
- `plan_titles` compares with the **title** last set, not the state. So a refresh that
  changes a session's display name (and so its base title) also updates its tab at the
  next poll.
- A tab whose session ended keeps its last title only if the script never set it. If the
  script did set it, the next poll restores its base title (the suffix goes), since its
  state is now unknown.
- `window_lock()` is created inside the running loop (3.9), as today.
- `poll_once` must not hold `window_lock()` while the child runs: only around step 10.
- `child_env` already removes `PYTHONHOME`, `PYTHONPATH`; the poll relies on that and on
  the recorded `PATH`, exactly like the refresh.
- `activity_poll` in the layout is the config's value, so `0` is written (not left out)
  and turns polling off.
- `tidepool list` with no known activity must stay byte-for-byte as today:
  `tests/fixtures/list/*.txt` and the README console examples prove it.
- Profile `Name` in the layout's `profile` includes the suffix. Opening by name (an old
  `iterm2` module) still matches the profile file written in the same run.

## 6. Tests

### Fixture: `tests/fixtures/print-state/light-activity.json`

Built from the brief and rappdw/sandy#685, **not** from real output. A Linux host
(`host_id` `host-a`), `docker_reachable: true`, paths under `/home/user/dev/`, made-up
hex slugs. One sandbox per daemon container below, plus one non-daemon container that
carries an `activity` object (ignored). Times are chosen against a document
`generated_at` of `2026-12-07T12:00:00Z`.

| Sandbox (workspace basename) | `activity` | Parsed `summary` / problem |
|---|---|---|
| `waiter-1a1a1a1a` | `{"summary": "waiting", "since": "2026-12-07T11:48:00Z", "sessions": [claude `waiting` with `since`, `last_event_ts`, `subagents_active` 0, `detail` `"permission_prompt"`, an extra key `"future": 1`; codex `working`, `session_name` `"review"`]}`, plus an extra top-level key `"extra": true` | `waiting`; two sessions; extra keys ignored |
| `worker-2b2b2b2b` | `{"summary": "working", "since": "2026-12-07T11:57:00Z", "sessions": [claude working]}` | `working` |
| `idler-3c3c3c3c` | `{"summary": "idle", "since": "2026-12-07T10:00:00Z", "sessions": []}` | `idle`; `sessions` `[]` |
| `ender-4d4d4d4d` | `{"summary": "ended", "since": "2026-12-05T11:00:00Z", "sessions": [claude ended]}` | `ended` |
| `nulled-5e5e5e5e` | `null` | `activity` `None` |
| `absent-6f6f6f6f` | key absent | `activity` `None` |
| `empty-7a7a7a7a` | `{"summary": null, "since": null, "sessions": []}` | object with `summary` `None` |
| `odd-8b8b8b8b` | `{"summary": "thinking", "since": "2026-12-07T11:00:00Z", "sessions": [{"agent": "claude", "state": "pondering", ...}]}` | `summary` `None`, the item's `state` `None`, no problem |
| `broken-9c9c9c9c` | `"busy"` | `None`; problem `running_containers[8].activity: expected an object or null, got a string` (index as placed) |
| `badsub-0d0d0d0d` | `{"summary": "working", "since": "...", "sessions": [{"state": "working", "subagents_active": -1}]}` | `None`; problem names `activity.sessions[0].subagents_active` |
| `badtime-1e1e1e1e` | `{"summary": "waiting", "since": "yesterday", "sessions": null}` | `waiting`, `since` `None` after merge plus a warning; `sessions` `None` |

### Criteria and tests

All proofs run against fixtures, the real parser, merge, listing, renderer and CLI. Hosts
are faked by `tests/fakes` (`FakeHosts`, `fake_host.py`). The iTerm2 script runs against
the faked `iterm2` module (`tests/fakes/fake_iterm2.py`) with **real child processes**:
the fake `tidepool` (`fake_tidepool.py`, printing a prepared document via the new
`FAKE_TIDEPOOL_STDOUT_FILE`), or the real `python -m tidepool list --json` over
`FakeHosts`. Nothing touches real iTerm2, SSH or sandy; those are the Mac checks.

| # | Criterion (brief, or added) | Tests | Proof against |
|---|---|---|---|
| 1 | Fixtures with `activity` (each summary, `null`, absent, unknown state, malformed) give the expected parsed values | `tests/test_activity_parse.py` `ParseTest.test_each_summary` (the four known summaries, with `since` and item fields exactly as in the fixture), `test_null_and_absent_are_unknown`, `test_summary_null_object_kept`, `test_unknown_values_are_unknown_not_errors` (`odd`: `summary` and item `state` `None`, `activity_problem` `None`), `test_malformed_object_is_unknown_and_host_ok` (`broken`, `badsub`: `activity` `None`, `activity_problem` names the path; the host still parses, all other sessions intact), `test_extra_keys_ignored`, `test_non_daemon_activity_ignored` | real parser, fixture |
| 2 | (added) Each type rule of the parse | `ParseRulesTest.test_type_rules`: table-driven on in-memory documents. For `activity`, `summary`, `since`, `sessions`, an item, each item field: a good value and a wrong type; `subagents_active` `True`, `-1`, `1.5`, `0`, `256`. Asserts problem or value. | real parser |
| 3 | Existing fixtures without the field still parse unchanged | `ParseTest.test_existing_fixtures_unchanged`: every `tests/fixtures/print-state/light-*.json` other than `light-activity.json` gives sessions with `activity` `None` and `activity_problem` `None`. Plus the unchanged `tests/test_printstate.py` (its `Session(...)` equality with nine positional fields). | real parser |
| 4 | Expected merged values | `MergeTest.test_document_activity` (`build_document` of `light-activity.json` at `2026-12-07T12:00:00Z`: each session's `activity` exactly as 4.2, key order of the session and of `activity`, times normalised), `test_warnings` (exact warnings for `broken`, `badsub`, `badtime`, in order), `test_key_order` | real merge |
| 5 | (added) Goldens changed only additively | `tests/test_merge.py` and others compare against the regenerated goldens unchanged; verification command 4 shows the diff holds only `"activity": null` / `"title"` lines | real suite, git diff |
| 6 | (added) Carried sessions have unknown activity | `MergeTest.test_carried_activity_is_null`: an earlier document whose host had `waiting` and a new document where that host is down: after `carry_forward` the carried session's `activity` is `None`; `check_previous` accepts an earlier document without `activity` and one with an object | real carry |
| 7 | `tidepool list` text shows the activity, blank for unknown | `tests/test_activity_list.py` `RenderTest.test_column_values` (`render_list` of the merged fixture document, `tz=UTC`: header ends `STARTED           ACTIVITY`; rows `waiting since 11:48`, `working since 11:57`, `idle since 10:00`, `ended since 2026-12-05 11:00`, `waiting` for `badtime`, blank for the rest), `test_local_time_and_local_date` (another `tz`; the local date decides), `test_no_known_activity_no_column` (a document with only `null`s, and `document-six-hosts.json`: output equals `tests/fixtures/list/six-hosts.stdout.txt` exactly), `test_grouped_blocks_with_column`, `FormatTest.test_format_activity` (today, other day, null/unreadable `since`, unknown state, missing `generated_at`), `test_no_durations` | real listing |
| 8 | `tidepool list --json` carries the field, `null` for unknown | `CliTest.test_json_carries_activity`: `FakeHosts` serving `light-activity.json` for `host-a`; `tidepool list --json` (real CLI): each session's `activity` equals the in-process `build_document` value; `nulled`/`absent`/`broken` give `null`; exit 0. `CliTest.test_text_column_live`: `tidepool list`: header has `ACTIVITY`; the `waiter` row ends `waiting since 2026-12-07 11:48` (the clock is real, so the date is shown); stderr has the `broken` warning. | real CLI, fake host |
| 9 | Profiles: suffix in name and tab title for each known summary, none for unknown; GUIDs unchanged | `tests/test_activity_iterm.py` `RenderTest.test_suffix_per_state` (for each known summary: `Name` `waiter · waiting` etc., `Custom Tab Title` `host-a:waiter · waiting`), `test_unknown_has_no_suffix` (`nulled`, `absent`, `empty`, `odd`, `broken`, and a session dict with no `activity` key at all), `test_attached_then_state` (`zork (attached) · waiting`), `test_guids_and_commands_unchanged` (the same document with every `activity` set to `None` gives the same `Guid`, `Command`, `Semantic History`, `Tags` for every profile, and the same layout `guid`s) | real renderer |
| 10 | (added) Layout carries the base title and the poll settings | `RenderTest.test_layout_title_is_base` (`title` equals the unsuffixed, escaped title; `profile` equals `Name`), `test_layout_activity_keys_order` (with all keys given: the last six are `path, parent_profile, start_argv, activity_poll, activity_argv, refresh_argv`), `test_activity_argv_values` (with and without config), `test_without_activity_args_no_keys` | real renderer |
| 11 | (added) `activity_poll` config | `ConfigTest.test_values`: absent gives 30; `0`, `5`, `3600`, ` 30 ` accepted; `4`, `3601`, `-1`, `1.5`, `abc`, empty each give the exact message of 4.4 | real config |
| 12 | (added) `tidepool iterm` writes it all | `CliTest.test_iterm_writes_activity`: `FakeHosts` with `light-activity.json`; `tidepool iterm --config CFG --profiles-dir ... --state-dir ... --tidepool-command TOOL`: profile names and titles have the suffixes; layout `activity_poll` 30 and `activity_argv` `[TOOL words..., "list", "--json", "--config=CFG"]`; with `[iterm] activity_poll = 0`, the layout's `activity_poll` is `0`; stderr has the `broken` warning; exit 0 | real CLI, fake host |
| 13 | A poll changes only the titles of tabs whose summary changed | `tests/test_iterm_activity.py` `PollTest.test_only_changed_titles`: layout `layout-grouped.json` plus `activity_poll` 30 and `activity_argv` running the fake tidepool; a window with tabs G1–G4. Poll 1 (G1 waiting, G2 working, others unknown): four `set_title` calls, in tab order, with the composed titles. Poll 2 with the same document: no `set_title`. Poll 3 (G2 now idle): exactly one `("set_title", <G2's tab>, "host-d:alpha · idle")` (title as in the golden). Every non-read call of the polls is `async_get_app` or `set_title`. | fake iterm2, real child |
| 14 | A host that fails clears its tabs' suffixes | `PollTest.test_failed_host_clears_suffix`: after poll 1 as above, poll 2's document has host `host-d` as an error with no sessions: exactly one `set_title` for G2 with its base title; G1's suffix stays. `PollTest.test_failed_poll_clears_all`: poll 2's child exits 2 with stderr `bad config`: every suffixed tab goes back to its base title; the console has `tidepool: activity poll failed: tidepool list exited with status 2: bad config` once, and not again on poll 3 with the same failure; poll 4 succeeds and the next failure prints again. `test_not_json_is_failure`, `test_wrong_schema_is_failure`. | fake iterm2, real child |
| 15 | No poll starts while one is running | `PollGuardTest.test_concurrent_polls_one_child`: the child held (`FAKE_TIDEPOOL_WAIT_FOR`); a second `poll_once` returns `skipped: "busy"`; after release, one child run in the log. `PollLoopTest.test_start_polling_once`: `start_polling` twice gives `"started"` then `"running"`, and one task. | fake, real child |
| 16 | No poll starts while a refresh is running | `PollGuardTest.test_refresh_running_skips`: `start_refresh(object(), home)` with its child held (`FAKE_TIDEPOOL_WAIT_ONLY=iterm`); `poll_once` returns `skipped: "refresh"`; the log has no run whose argv contains `list`; no `set_title`. `test_refresh_started_during_poll_discards`: the poll's child held (`WAIT_ONLY=list`); a pending future put in `_refresh["task"]`; release; `skipped: "refresh"`, no `set_title`. | fake, real child |
| 17 | `activity_poll = 0` starts no polling | `PollGuardTest.test_zero_is_off`: `poll_once` gives `skipped: "off"`, no child, `world.calls` empty. `PollLoopTest.test_zero_loop_never_polls`: `poll_loop` with a recording `sleep`, a fake `clock` and `rounds=3`: no child run, every sleep `POLL_RECHECK` after the first `POLL_FIRST_DELAY`, the console has `POLL_OFF` once. `test_old_layout_silent`: a layout without the keys: no child, no output, no iTerm2 call. | fake |
| 18 | No poll runs when there is no tidepool window | `PollGuardTest.test_no_window_no_child`: no windows (and, a second case, only a window of non-tidepool tabs): `skipped: "no-window"`, no child run. | fake |
| 19 | (added) The poll never rewrites profiles or opens, closes, moves or regroups tabs | `PollTest.test_no_other_side_effects`: across the polls of 13 and 14, `world.calls_without_reads()` holds only `async_get_app` and `set_title`; the window's tabs, their order and their groups are unchanged; no file in the temporary `HOME` changed apart from the fake child's log | fake |
| 20 | (added) Titles the script composes equal the profile's | `CrossTest.test_compose_equals_render`: for each state, a session rendered by `tidepool.iterm.render_iterm`: `script.compose_title(layout_tab["title"], state) == profile["Custom Tab Title"]`; unknown gives the base | real renderer + script |
| 21 | (added) End to end with the real `list --json` | `CrossTest.test_real_list_json_drives_titles`: `FakeHosts` serving `light-activity.json`; the real `tidepool iterm` writes profiles and layout into the temporary `HOME`; the fake world gets a window with a tab per layout GUID; `os.environ` patched with `fh.env()`; `poll_once(object(), home)`: each tab's `title` equals that profile's `Custom Tab Title` | real CLI child, fake iterm2 |
| 22 | (added) Pure poll logic | `PureTest.test_activity_states` (good document; non-object entries skipped; unknown summary `None`; bool `schema_version` refused; `sessions` not a list refused), `test_plan_titles` (first sight sets all; unchanged none; a gone session's tab that the script set returns to its base; a tab never set and not in the layout is skipped; a layout tab without `title` is skipped), `test_poll_decision` (off; first; not yet due with delay capped at `POLL_RECHECK`; due) | pure |
| 23 | (added) A poll that overruns delays the next; the loop survives errors | `PollLoopTest.test_overrun_delays_next`: interval 30, a stub `poll_once` that advances the fake clock by 45 s: sleeps are `[POLL_FIRST_DELAY, POLL_MIN_GAP, ...]`, never two polls without a sleep between; with a 10 s poll, the next sleep is 20. `test_error_does_not_stop_loop`: a stub raising `RuntimeError("x")` once: `POLL_FAIL` with `RuntimeError('x')`, then the loop polls again. `test_announces_interval_changes`: `POLL_ON % 30`, then (layout changed to 60) `POLL_ON % 60`, then `POLL_OFF`. | pure loop, fakes |
| 24 | (added) `load_layout` validates the new keys | `LayoutTest.test_new_keys_validated`: a bad `title` (empty, number), `activity_poll` (`True`, `4`, `"30"`), `activity_argv` (`[]`, `[""]`, `"x"`) each raise `LayoutError`; the regenerated golden loads | fake |
| 25 | (added) The daemon starts polling, quietly | `DaemonPollTest.test_daemon_starts_one_poll_task`: after `daemon(object())`, `_poll["task"]` is a pending task; `world.calls` holds only the two `register` calls; output only the ready lines. Plus the unchanged `DaemonTest` tests in `tests/test_iterm_refresh.py`. | fake |
| 26 | (added) `set_title` failure on one tab | `PollTest.test_set_title_error_tab_retried`: `world.set_title_error` set for the first poll: no exception escapes and nothing is recorded; the next poll (error cleared) sets all titles. | fake, real child |
| 27 | A refresh still rewrites profiles, names included | Criterion 12 (`tidepool iterm` writes suffixed names), and the unchanged refresh tests | real CLI |
| 28 | The existing tests pass unchanged except where named | `make check`; verification command 3 shows that `tests/` changed only in `test_docs.py` (the count and `REQUIRED`), the two fakes, the four regenerated goldens, the README and the new files | real suite |
| 29 | Mac check (after sandy publishes the field) | T20 (`14.M2`) in `docs/MAC-CHECKS.md`; also L4 (`14.M4`), T19 (`14.M1`), T21 (`14.M3`). Held complete by `tests/test_docs.py` `MacChecksTest` (count 57, sources, results table). | docs test; the real behaviour on Dan's Mac |

Test helpers: the new script tests subclass `tests.test_iterm_refresh.Base` (as
`test_iterm_quick.py` does) for the temporary `HOME`, the fake world, `child_runs()` and
`kill_children()`. Every `asyncio.run` is bounded with `asyncio.wait_for(..., 15)`.
`poll_once` is always given `home=self.home`.

### Mac checks to write in `docs/MAC-CHECKS.md`

L4 goes after L3; T19, T20, T21 go after T18. Each gets a results-table row in the same
order. Placeholders are uppercase.

**L4. The activity column.** Source: `14.M4`. Run (after sandy publishes `activity`;
before that, run it and expect no column):

```sh
ssh HOST '~/.local/bin/sandy --print-state light' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps([[c.get("sandbox"), c.get("activity")] for c in d["running_containers"] or []], indent=1))'
tidepool list
tidepool list --json | python3 -c 'import json,sys; print([(s["host"], s["sandbox"], s["activity"]) for s in json.load(sys.stdin)["sessions"]])'
```

Expect: sandy's `activity` has the shape in `docs/SANDY-CONTRACTS.md` 1a (compare with
`tests/fixtures/print-state/light-activity.json`); `tidepool list` ends each row with
`waiting since 13:02`, `working since 12:55`, `idle since 2026-12-10 09:14` (the date only when not today), and so on, blank where sandy has none; the JSON
has the same summaries, with times ending `Z`. Before sandy publishes: no `ACTIVITY`
column, and every `activity` is `None`. If not: keep sandy's output (with names
replaced) for a new fixture, and the `tidepool list` output.

**T19. Polling, before sandy publishes.** Source: `14.M1`. Run: 1. Install this
version and restart iTerm2. 2. Run `tidepool iterm` in a terminal. 3. Press the refresh
key. 4. Wait one minute and read Scripts > Manage > Console. Expect: within about 30 s
of iTerm2 starting the script, once a layout exists, the console says `tidepool:
activity: polling every 30 seconds while the tidepool window is open`; tab titles are
`HOST:NAME` with no suffix; no `activity poll failed` line and no alert; tabs are not
reordered, opened or closed by the poll. If not: record the console lines.

**T20. Waiting and working on a tab.** Source: `14.M2`. Run (after sandy publishes
`activity`): 1. Press the refresh key. 2. In a session's tab, press Enter to attach and
ask the agent for something that needs a permission prompt. 3. Watch that tab's title
and another tab's. 4. Answer the prompt. 5. Let the agent finish. Expect: within 30
seconds of the prompt appearing the tab's title is `HOST:NAME · waiting`; within 30
seconds of answering it is `· working`, then `· idle` after the turn ends; other tabs'
titles change only when their own state does; the console shows `tidepool: activity:
updated N tab title(s)`. The Profiles menu names change only after the refresh key. If
not: record the titles, the times, and `tidepool list` output at that moment.

**T21. Polling off, and a host that stops answering.** Source: `14.M3`. Run: 1. On a
copy of the config (`TIDEPOOL_CONFIG=COPY`), add `activity_poll = 0` under `[iterm]`;
run `TIDEPOOL_CONFIG=COPY tidepool iterm`; wait 30 s. 2. Set it back to `30` and run
`tidepool iterm` again. 3. With a session on a remote host showing a state, disconnect
that host from the network (or stop its sshd) and wait one interval plus the host
timeout. Expect: (1) `tidepool: activity: polling is off ([iterm] activity_poll = 0)`
and no further title changes; (2) `polling every 30 seconds ...` again; (3) that host's
tabs lose their ` · STATE` suffix; the other hosts' keep theirs. If not: record the
console and the titles.

## 7. Verification

```sh
make check
python3 -m unittest tests.test_activity_parse tests.test_activity_list tests.test_activity_iterm tests.test_iterm_activity -v
git diff build --stat
git diff build -- tests/ ':!tests/test_activity_*.py' ':!tests/test_iterm_activity.py' ':!tests/fakes/' ':!tests/fixtures/'   # only tests/test_docs.py: 53->57 and REQUIRED
git diff build -- tests/fixtures/merge tests/fixtures/iterm | grep '^[-+] ' | grep -v '"activity": null' | grep -v '"title": '   # prints nothing
git diff build -- tests/fixtures/list tests/fixtures/iterm/profiles-grouped.json tests/fixtures/readme   # empty
python3 - <<'EOF'
import subprocess
old = subprocess.run(["git", "show", "build:docs/DESIGN.md"], capture_output=True, text=True).stdout
new = open("docs/DESIGN.md").read()
sec = lambda t: t.split("\n## 2. Decisions", 1)[1].split("\n## 3. Shape", 1)[0]
print("section 2 unchanged:", sec(old) == sec(new))
EOF
grep -n "^import\|^from" tidepool/iterm_tabs.py      # asyncio, json, os, sys, iterm2 only
grep -rn "async_set_title" tidepool/                 # only in iterm_tabs.py
```

The verifier should also check, by reading the code:

- `poll_once` does not hold `window_lock()` while its child runs, and checks for a
  running refresh before the child, after it, and under the lock.
- `daemon()` starts polling only after the ready lines, and the loop sleeps
  `POLL_FIRST_DELAY` before anything else.
- `Command` and `Guid` in `render_iterm` do not read `activity`.
- `carry._rebuild` sets `activity` to `None`.
- `docs/SANDY-CONTRACTS.md` marks the field as proposed, not published.
- README examples in `console` blocks are unchanged, and the new example is a `text`
  block.

## 8. Deviations

- **`tidepool list` shows `waiting since 13:02`, not a duration.** The operator's answer
  of 2026-12-12 (D15 as written). "Today" is the day of the document's `generated_at`.
- **The `ACTIVITY` column appears only when some session has a known state.** The brief
  says "blank when unknown". Rows with unknown state are blank whenever the column is
  shown. Hiding the empty column keeps today's output, and every existing `list` test
  and README example, byte-for-byte. It also follows D31's "nothing shows until sandy
  publishes it".
- **The poll command is `tidepool list --json`**, not a new subcommand (Findings).
- **The first poll that sees a tab sets its title once**, even when it may already be
  right. The script cannot know what an untouched tab shows. After that, only changed
  titles are set.
- **A failed poll** (the command failed, or its output was not understood) **removes
  every suffix**, by the brief's rule that unknown is shown as unknown. It prints one
  console line and no alert.
- **Carried sessions (a refresh with a host down) get `activity: null`**, the brief's
  poll rule applied to refreshes.
- **Goldens regenerated additively** (`document-six-hosts.json`, `document-grouped.json`,
  `layout-grouped.json`, `layout-misc.json`), and **`tests/test_docs.py` edited** (count
  and `REQUIRED`), as steps 10 to 13 did. The brief names the document and layout
  changes and the Mac checks, but not these files.
- **No edit to `docs/DESIGN.md` is made by this plan.** The implementer writes the doc
  changes with the code (the brief's "Docs"):
  - **section 3, "What a session entry shows"**: live status now comes from `activity`
    (D31) when sandy reports it.
  - **3.1**: the `activity` row and the `activity` object (4.2 here), and the "documents
    without" rule.
  - **3.2**: `activity_poll`.
  - **3.5**: `Name` and `Custom Tab Title` gain the suffix. Layout tabs gain `title`.
    The layout gains `activity_poll` and `activity_argv` (order as 4.5). Carried
    sessions get `activity: null`. "Tabs opened before it keep their title" becomes:
    the profile's title is set only when a tab opens, and after that only the activity
    poll changes it. A new paragraph, **Activity poll**, gives section 5's poll and loop
    rules, constants and console lines. Point 5 of applying the layout notes that the
    poll changes titles only.
  - **Section 5 item 3**: D31's poll is a timer for activity only; the refresh still has
    none.
  - **Section 5 item 4**: built in step 14 against rappdw/sandy#685; detected by
    presence.

  `docs/SANDY-CONTRACTS.md` section 1a gives the field as proposed, with the semantics
  in Findings and how tidepool treats unknown values and malformed objects. It also
  notes that #662 should be updated when sandy ships the field.

## 9. Out of scope

- Sorting or grouping waiting sessions first (D31: mark only); notifications.
- Durations in tab titles or profile names; a staleness threshold on `since` or
  `last_event_ts`.
- Showing per-agent detail (`sessions[]`, `subagents_active`, `detail`) anywhere but
  `--json`.
- Updating profile names between refreshes, and any new subcommand.
- Activity for unattachable or non-daemon containers.
- rappdw/sandy#503 (runtime signal, `waiting_on`), and posting to rappdw/sandy#662 (the
  operator's action once sandy ships the field).
- Bumping `tidepool.__version__`.

## Operator answers (2026-12-12)

- **D15 and the `list` ACTIVITY column.** The operator chose absolute times, as D15 is written: the column shows the summary and when it began, in the Mac's local time, e.g. `waiting since 13:02` (local date added when `since` is not today, in the same style `list` already uses for absolute times). No relative durations anywhere (`list`, profile names, tab titles). Tab titles and profile names still carry only the state. This replaces the plan's `waiting 12m` format and its "snapshot" reading of D15; D15 is unchanged.

## Orchestrator additions (2026-12-13)

Sandy fixed the `activity` shape (sandy 2.14.0, not yet released; `schema_version` stays
4). No names or enums change from this plan. Newly pinned, and handled by the parser,
the fixture and the docs:

- `activity` is `null` or an object with exactly `summary`, `since`, `sessions`; present
  on every `running_containers[]` entry in 2.14.0 and later (absent: older sandy,
  unknown, as planned).
- Top-level `since` may be `null` (when `summary` is `null`, or when all the matching
  sessions' `since` are `null`); `summary` is `null` when `sessions` is `[]`.
- Each session: `agent` (`claude`/`codex`), `session_id` (`^[A-Za-z0-9._-]{1,128}$`),
  `session_name` (`null` or `^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$`), `state`, `since`,
  `last_event_ts` (UTC or `null`), `subagents_active` (integer 0 to 256, or `null`),
  `detail` (`permission_prompt`, `idle_prompt` or `null`). UTC strings are exactly
  `YYYY-MM-DDTHH:MM:SSZ`. `sessions` is sorted by `agent` then `session_id`.
- The strict-but-tolerant rules stand: an unknown value is unknown for that item, a
  malformed object is unknown for the session with a host warning. The value sets and
  patterns above are not enforced beyond type (tidepool does not re-validate sandy).
- Display: a known summary with a `null` top-level `since` shows the state alone
  (`waiting`). `tests/test_activity_parse.py` `ParseRulesTest` covers `since: null`,
  `sessions: []`, the `idle_prompt` detail and 0 and 256 for `subagents_active`;
  `tests/test_activity_list.py` `FormatTest.test_format_activity` covers the display.
- `docs/SANDY-CONTRACTS.md` 1a says the shape is fixed for sandy 2.14.0 (not released).
- DESIGN 3.5, the `Custom Tab Title` row: "Tabs opened before it keep their title" is
  replaced by: a refresh does not change an open tab's title; only the activity poll
  does, and only the ` · STATE` suffix.
- README: the `text` example in "Agent activity" is the output of `render_list` for a
  small document (padded columns, as `tidepool list` prints), not hand-written.
