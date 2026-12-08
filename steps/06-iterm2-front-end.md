# Step 06: iTerm2 front end: profiles and tab groups

Planned 2026-12-08 against `build` at `bc3184f` (branch `step-06-iterm2-front-end`).
The step can be planned as briefed. No rule of `CLAUDE.md` is relaxed. Section 2 of
`docs/DESIGN.md` is not changed. Open question 3 was answered by the operator (below),
which changes one acceptance criterion of the brief as the brief itself allows (section 8).

The planner has **already written** the contracts in `docs/DESIGN.md`: §3.1 (the optional
host key `carried_at` and the matching sentence on `sessions`), §3.3 (`attach --name`),
the new §3.5 (the `iterm` command, profile keys, GUIDs, groups and colours, the layout
file, carrying forward, and the iTerm2 script's behaviour), and §5 item 3 (the operator's
answers). The implementer codes to them, and changes them only to fix a disagreement with
this plan, explained in the step report. `make check` passes with those edits (274 tests,
run 2026-12-08).

## Operator answers (2026-12-08)

Open question 3, answered by the operator on 2026-12-08 (recorded in `docs/DESIGN.md` §5
item 3; which key binding triggers refresh remains step 07's):

1. **Ended sessions:** on refresh the profile is removed from the profiles file. An open
   tab is left alone; if it is attached, `tidepool attach` already reports "gone" (exit 4)
   when sandy says so, and the operator closes it.
2. **Refresh reuses the window tidepool opened:** find it, add tabs for new sessions,
   regroup, and leave existing tabs and their connections untouched. Open a new window
   only if none is found.
3. **A host that fails during a refresh keeps its profiles from the last good refresh;**
   only hosts that answered are updated.

## 1. Outcome

`tidepool iterm` gathers every host, builds the document, carries forward the last known
sessions of any host that did not answer, and writes three files atomically: the Dynamic
Profiles file `tidepool.json` (one profile per session, stable GUID, name, tags with the
group path, badge, tab colour, and a command that runs `tidepool attach --placeholder`),
the tab layout `iterm-layout.json` (ordered groups and tabs), and the last rendered
document `iterm-document.json` (the state carried into the next run). A self-contained
iTerm2 script, `tidepool/iterm_tabs.py` (installed by hand for now as
`tidepool_tabs.py` in iTerm2's Scripts folder), reads the layout and finds or opens the
tidepool window, opens tabs only for new sessions, and puts tabs into top-level tab
groups. `tidepool attach` gains `--name` so the placeholder shows the session's name.

New modules: `tidepool/iterm.py` (pure renderer), `tidepool/iterm_files.py` (paths, atomic
writes, state reading, the default `tidepool` command), `tidepool/carry.py` (pure carrying
forward), `tidepool/iterm_tabs.py` (the iTerm2 script). Changes to `cli.py`, `attach.py`,
README, fixtures.

## 2. Findings

### What was read

- `CLAUDE.md`, `PLAN.md` (conventions, briefs 06 and 07), `docs/DESIGN.md` (all),
  `docs/SANDY-CONTRACTS.md` (nothing new is needed from sandy: profiles use only fields
  already in the document), `steps/04-attach-retry.md`, `steps/05-groups-display-names.md`.
- Code on `build` at `bc3184f`: `tidepool/{cli,attach,hosts,merge,listing,groups,config,utctime}.py`,
  `tests/fakes/{__init__,fake_host}.py`, `tests/test_list_groups_cli.py`,
  `tests/test_attach_cli.py`, `tests/fixtures/merge/document-grouped.json`.
- The spike `spikes/d18-groups/` (README with results, `profiles.py`, `tab_groups.py`).
  Local and gitignored: read only; nothing is copied from it wholesale. Its findings used
  here: profile keys `Name`, `Guid`, `Tags`, `Custom Command`, `Command`, `Badge Text`,
  `Use Tab Color`, `Tab Color` produced the menus, badge and tab colours Dan saw (results
  1–4); an open tab stays open, keeping its colour, when its profile is removed (result 6);
  `iterm2.async_get_app(connection)` must be called before `Window`/`Tab` calls (result 7,
  `assert Window.delegate`); the API created `ui` beside `sandy`, not inside it (result 8);
  Dan's iTerm2 is 3.7.9 with a Python 3.12 runtime (result 11). Results 9 and 10 (key
  binding, restart) are blank: not used here.

### iTerm2 documentation read on 2026-12-08 (fetched with `curl` from iterm2.com)

| Page | What it says that this plan relies on |
|---|---|
| Dynamic Profiles (`documentation-dynamic-profiles.html`) | Folder `~/Library/Application Support/iTerm2/DynamicProfiles`; iTerm2 reloads **all** files whenever the folder's contents change; "All files in the folder must be valid property lists. If any is malformed, then no changes will be processed." JSON is accepted; top level `{"Profiles": [...]}`; `Guid` and `Name` required; Guid "is used to track changes to the profile over time", and the page's own example uses a hostname as the Guid (any string works); `"Custom Command": "Yes"` and `"Command"` appear in its example; profiles load in filename order, then file order (matters only for parents). **Says nothing about what happens to an open tab when its profile is removed** (the spike answered it) and nothing about tags. |
| Profiles > General (`documentation-preferences-profiles-general.html`) | Name "serves as the default session name ..., which is an interpolated string"; Tags: "If a tag name contains a slash that defines a hierarchy of menu items in the Profiles menu"; Badge "is an interpolated string"; Title / "Applications in terminal may change the title" (not used: open question 9); Command field: "You can put special terms surrounded by $$ in this field ... you will be prompted to enter a value for each such term". |
| Scripting Fundamentals (`documentation-scripting-fundamentals.html`), "Escaping" and "Undefined Variables" | Interpolated strings: `\\` is a backslash, "To include a literal `\(` without starting an expression, write `\\(`." "Some interpolated strings are evaluated strictly ...: **the profile's command** and initial text". So `Command`, `Name` and `Badge Text` must have every `\` doubled. |
| Tab Groups (`documentation-tab-groups.html`) | Groups are named, coloured chips; members are kept contiguous; a group's name, colour, nesting and collapsed state persist across restarts and arrangements; nested groups are one level deep and made by hand (Move Group Into). |
| Badges (`documentation-badges.html`) | Badge text is an interpolated string; colour is a profile setting. |
| Python API 0.26: `App` (`python-api/app.html`) | `async_get_app(connection, create_if_needed=True)`; `App.terminal_windows` (documented, "deprecated in favor of windows"); `get_window_for_tab`. |
| Python API 0.26: `Window` | `Window.async_create(connection, profile=None, command=None, profile_customizations=None)`; `async_create_tab(profile=None, command=None, index=None, profile_customizations=None, select=True)`; `async_create_tab_group(name, tabs, color=None) -> TabGroup` (tabs must be in the window; "A tab already in another group is moved into the new one"); `tab_groups`; `tabs`; `current_tab`. **No `profile_guid` and no `parent` parameter in the published 0.26 docs.** |
| Python API 0.26: `Tab` | `async_add_to_tab_group(group)` (moves the tab out of any other group), `async_remove_from_tab_group()` (no-op when not in a group), `tab_group`, `tab_id`, `sessions`. |
| Python API 0.26: `TabGroup` | `group_id` (stable, travels with the tabs), `name`, `color`, `collapsed`, `async_set_name/color/collapsed`. |
| Python API 0.26: `Session`, `Profile` | `Session.async_get_profile() -> Profile`; `Profile.guid`; `Profile.original_guid` ("The GUID of the original profile from which this one was derived. Used for sessions whose profile has been modified ... Otherwise not set."). |
| Python API 0.26: `Color`, `run_until_complete` | `iterm2.Color(r, g, b, a=255, color_space=SRGB)` with 0–255 ints; `iterm2.run_until_complete(coro)`. |

### iTerm2 source checked (GitHub `gnachman/iTerm2`, `master`, 2026-12-08)

The documentation names the settings but not every JSON key, and tells the reader to copy
keys from an exported profile. The operator has not exported one, so the key names were
checked in iTerm2's own source instead:

- `sources/Settings/Profiles/ITAddressBookMgr.h`: `KEY_NAME @"Name"`, `KEY_GUID @"Guid"`,
  `KEY_CUSTOM_COMMAND @"Custom Command"`, `KEY_COMMAND_LINE @"Command"`,
  `KEY_BADGE_FORMAT @"Badge Text"`, `KEY_TAGS @"Tags"`, `KEY_TAB_COLOR @"Tab Color"`,
  `KEY_USE_TAB_COLOR @"Use Tab Color"`.
- `api/library/python/iterm2/iterm2/profile.py`: `USE_CUSTOM_COMMAND_ENABLED = "Yes"`.
- `api/library/python/iterm2/iterm2/color.py`, `Color.get_dict()`: `"Red Component"`,
  `"Green Component"`, `"Blue Component"`, `"Alpha Component"` (0–1 floats), `"Color
  Space": "sRGB"`.
- `api/library/python/iterm2/iterm2/window.py` on `master` is **newer than the published
  docs**: `async_create_tab(..., profile_guid=None)` and `Window.async_create(...,
  profile_guid=None)` ("Requires iTerm2 with API protocol 1.26 or later", raising
  `iterm2.capabilities.AppVersionTooOld` otherwise), and `async_create_tab_group(...,
  parent=None)` for one-level nesting (protocol 1.24). `AppVersionTooOld` is **not**
  exported at the package top level. Whether Dan's 3.7.9 and its installed `iterm2`
  module have these is unknown; the script therefore tries `profile_guid` and falls back
  to `profile` (name) on `TypeError` or `AppVersionTooOld` (section 5).
- **For the operator (not acted on):** the `parent=` parameter means a future iTerm2/API
  may nest groups by script. D25 records that the API cannot; this plan follows D25
  (top-level groups only). If the operator wants nesting by script later, D25 is his to
  revisit; it would be a change to the script only.

### Dead ends and traps for the implementer

- **Do not put the layout or any other non-profile file in `DynamicProfiles`.** Every file
  there is parsed as a property list; one bad file stops all updates.
- **Do not write the profiles file's temp copy inside `DynamicProfiles`** (a half-written
  file is "malformed"). Write it in the folder's parent and `os.replace` it in.
- **Do not use `select=False`** on `async_create_tab`: documented in 0.26, but Dan's
  installed module may be older; the default is harmless.
- **Do not use `App.windows`**: only `terminal_windows` is documented in 0.26.
- **Profile tags are not readable through the documented API** (the spike's note:
  `PartialProfile` has no tags property). Tabs are recognised by GUID prefix instead.
- **Keys not in this plan's table (section 4.2) must not be added** (for example `Title
  Components`, `Allow Title Setting`, `Close Sessions On End`): the brief requires every
  key to be documented or confirmed, and title behaviour is deferred (open question 9).
- **`$$` in `Command`** makes iTerm2 prompt for a value; a workspace containing `$$` gets
  no profile (section 5).
- **Never run `tmux`, `docker`, `sandy`, `ssh` or iTerm2 here.** Everything is faked.

### Not checkable here

Everything that needs iTerm2: that the keys take effect as documented, that iTerm2's
command splitting honours `shlex.quote`'s quoting (the spike's `/bin/sh -c '...'` worked,
which is evidence for single quotes only), that GUID-prefixed profiles are accepted, how
the script behaves against the real API, and whether `profile_guid` is available. These
are the Mac checks in section 7.2. The plan was made from the documentation and source
above, and the fake `iterm2` module encodes only documented behaviour.

## 3. Files

| File | Change |
|---|---|
| `tidepool/iterm.py` | New, **pure** (no I/O, no clock). Renders a document into the profiles object and the layout object (4.2). |
| `tidepool/iterm_files.py` | New. Default folders, file names, atomic write, reading the previous document, the default `tidepool` command (4.3). |
| `tidepool/carry.py` | New, **pure**. `check_previous`, `carry_forward` (4.4). |
| `tidepool/iterm_tabs.py` | New. The iTerm2 script: standard library plus `iterm2` only; imports nothing from `tidepool` (4.5). |
| `tidepool/cli.py` | Change. `iterm` subcommand (4.6); `attach --name`. |
| `tidepool/attach.py` | Change. `render_placeholder(..., name=None)` and `run_attach(..., name=None)` (4.7). |
| `tests/fakes/fake_iterm2.py` | New. Fake `iterm2` module and world (6.3). |
| `tests/test_iterm.py` | New. Renderer (6.2). |
| `tests/test_iterm_files.py` | New. Paths, atomic writes, state reading, default command. |
| `tests/test_carry.py` | New. Carrying forward. |
| `tests/test_iterm_cli.py` | New. `tidepool iterm` end to end with fake `ssh`. |
| `tests/test_iterm_tabs.py` | New. The script against the fake `iterm2`. |
| `tests/test_attach_name.py` | New. `--name` in the placeholder. |
| `tests/fixtures/iterm/profiles-grouped.json`, `tests/fixtures/iterm/layout-grouped.json` | New goldens (6.4). |
| `tests/fixtures/README.md` | Describe `iterm/`. |
| `README.md` | Status line; `iterm` usage; installing and running the script by hand; refresh behaviour (ended sessions, failed hosts, window reuse); `attach --name`; "the last attach wins" stays. |
| `docs/DESIGN.md` | Already changed by the planner (§3.1, §3.3, §3.5, §5 item 3). |

Not changed: `tidepool/{printstate,utctime,hosts,gather,merge,listing,groups,config}.py`,
`docs/SANDY-CONTRACTS.md`, `.github/`, `.claude/`, every existing test and fixture.

## 4. Interfaces

All `tidepool/` modules keep `from __future__ import annotations` (except where noted),
standard library only, Python 3.9.

### 4.1 Constants (in `tidepool/iterm.py`)

```python
GUID_PREFIX = "tidepool-"
GUID_NAMESPACE = uuid.UUID("e5b72144-44c6-4314-9d14-97598ec97db8")
LAYOUT_VERSION = 1
TAG_ROOT = "tidepool"
UNGROUPED_TAG = "tidepool/no group"
ATTACHED_SUFFIX = " (attached)"
PALETTE = (            # (r, g, b), 0..255
    (0, 122, 255), (175, 82, 222), (52, 199, 89), (255, 149, 0),
    (255, 45, 85), (90, 200, 250), (255, 204, 0), (88, 86, 214),
)
```

### 4.2 `tidepool/iterm.py` (pure)

Allowed imports: `__future__`, `dataclasses`, `datetime`, `json`, `re`, `shlex`, `typing`,
`uuid`, `tidepool.listing` (`printable`, `format_started`), `tidepool.utctime`. Not
`tidepool.groups`, `config`, `merge`, `gather` (D9: the renderer reads only the document).

```python
def profile_guid(host: str, sandbox: str) -> str:
    # GUID_PREFIX + str(uuid.uuid5(GUID_NAMESPACE, host + "\0" + sandbox))

def interp_escape(text: str) -> str:            # text.replace("\\", "\\\\")

def attach_argv(tidepool_command: Sequence[str], session: Mapping[str, Any],
                config_path: Optional[str] = None) -> List[str]

def command_line(argv: Sequence[str]) -> str:   # interp_escape(" ".join(shlex.quote(a) for a in argv))

@dataclass(frozen=True)
class Rendered:
    profiles: Dict[str, Any]    # {"Profiles": [profile, ...]} in layout order
    layout: Dict[str, Any]      # §3.5 layout file object
    skipped: List[str]          # one message per session given no profile

def render_iterm(document: Mapping[str, Any], *, tidepool_command: Sequence[str],
                 config_path: Optional[str] = None,
                 tz: Optional[tzinfo] = None) -> Rendered

def dumps_json(obj: Any) -> str:
    # json.dumps(obj, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
```

Spot values (checked here with Python): `profile_guid("host-c", "alpha-1111aaaa") ==
"tidepool-44dac37e-c41b-5247-a3dd-4773bffa7772"`; `("host-d", "alpha-1111aaaa")` →
`"tidepool-52c3ba15-fbb7-5d34-835b-5f0a96c0bd9a"`; `("host-a", "zork-3dfda686")` →
`"tidepool-c36e569c-0cc3-5e04-8274-7db59fb2c193"`; `("host-c", "beta-2222bbbb")` →
`"tidepool-576546b3-e683-5dee-ac43-b319110896e9"`.

**`attach_argv`**, exactly in this order:

```
list(tidepool_command) + ["attach"]
+ (["--config=" + config_path] if config_path else [])
+ ["--placeholder", "--name=" + NAME]
+ (["--started-at=" + s["started_at"]] if s["started_at"] is not None else [])
+ (["--attached-clients=" + str(n)] if n is not None else [])
+ ["--", s["host"], s["workspace_path"]]
```

`NAME` is `s.get("display_name")` if it is a string, else `s["sandbox"]` (raw, not made
printable; `attach` makes it printable when it shows it). Example (no config):
`/usr/local/bin/tidepool attach --placeholder '--name=alpha @ host-c'
--started-at=2026-12-01T08:00:00Z --attached-clients=0 -- host-c /home/user/dev/alpha`.

**`render_iterm`**:

1. `schema_version` must be `1` (an `int`, not `bool`), else `ValueError(f"tidepool
   document schema_version {v!r}; this tidepool reads 1")`, as `render_list` does.
2. A session's group is `tuple(s["group"])` when `s.get("group")` is a list, else `()`.
   Document group order: `[tuple(e["path"]) for e in document.get("groups") or []]`,
   skipping malformed entries (as `listing._block_order` does; reimplement, do not import
   a private name).
3. **Group order**: document group paths that some session has (first occurrence only),
   then other non-empty session group paths sorted by `"/".join(path)`; then ungrouped.
4. **Colour of a group**: `tops` = distinct first parts, in order, over the document group
   paths, then over the extra (sorted) paths; colour = `PALETTE[tops.index(path[0]) % 8]`.
5. For each group in order, its sessions in document order; then ungrouped sessions in
   document order. For each session:
   - `argv = attach_argv(...)`. If any element contains a character matching
     `[\x00-\x1f\x7f]`, or `"$$"` is in `command_line(argv)`: append to `skipped`
     `f"{printable(host)}: {printable(sandbox)}: workspace {printable(path)} cannot be put in an iTerm2 command; no profile written"`
     and continue (no profile, no layout tab).
   - `name = printable(NAME) + (ATTACHED_SUFFIX if (attached_clients or 0) > 0 else "")`.
   - Profile, keys in exactly this order:
     ```
     "Name": interp_escape(name),
     "Guid": profile_guid(host, sandbox),
     "Tags": [TAG_ROOT + "/" + "/".join(group)] if group else [UNGROUPED_TAG],
     "Badge Text": interp_escape("\n".join(printable(l) for l in lines)),
     "Custom Command": "Yes",
     "Command": command_line(argv),
     # grouped sessions only:
     "Use Tab Color": True,
     "Tab Color": {"Red Component": round(r/255, 4), "Green Component": round(g/255, 4),
                   "Blue Component": round(b/255, 4), "Alpha Component": 1,
                   "Color Space": "sRGB"},
     ```
     Badge `lines`: `"/".join(group)` or `"no group"`; `f"{host}, started
     {format_started(started_at, tz)}"`; and, when `attached_clients > 0`, `f"!
     {attached_clients} attached: opening displaces it"`.
   - Layout tab: `{"guid": ..., "profile": <the Name value as written>, "group":
     "/".join(group) or None, "host": host, "sandbox": sandbox}`.
6. Layout: `{"layout_version": 1, "generated_at": document["generated_at"],
   "guid_prefix": GUID_PREFIX, "groups": [...], "tabs": [...]}` where `groups` holds
   `{"name": "/".join(path), "path": list(path), "color": {"r": r, "g": g, "b": b}}` for
   each group in order **that has at least one tab** (after skipping).

### 4.3 `tidepool/iterm_files.py`

```python
PROFILES_FILE = "tidepool.json"
LAYOUT_FILE = "iterm-layout.json"
DOCUMENT_FILE = "iterm-document.json"

def default_profiles_dir(environ: Mapping[str, str]) -> str
    # HOME (else os.path.expanduser("~")) / "Library/Application Support/iTerm2/DynamicProfiles"
def default_state_dir(environ: Mapping[str, str]) -> str
    # HOME / "Library/Application Support/tidepool"
def default_tidepool_command(which=shutil.which, executable: str = sys.executable,
                             checkout: Optional[str] = None) -> List[str]
    # which("tidepool") -> [os.path.abspath(found)]
    # else ["/usr/bin/env", "PYTHONPATH=" + checkout, executable, "-m", "tidepool"],
    # checkout defaulting to the folder that contains the tidepool package
def parse_tidepool_command(text: str) -> List[str]
    # shlex.split; ValueError("...") when empty or unbalanced quotes
def write_atomic(path: str, text: str, temp_dir: Optional[str] = None) -> None
def write_profiles(profiles_dir: str, text: str) -> str      # returns the file path
def read_previous(path: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]
```

- `write_atomic`: `os.makedirs` of `dirname(path)` and of `temp_dir` (default
  `dirname(path)`); `tempfile.mkstemp(dir=temp_dir, prefix="." + basename(path) + ".",
  suffix=".tmp")`; write UTF-8, flush, `os.fsync`, `os.chmod(tmp, 0o644)`, close,
  `os.replace(tmp, path)` (call it as `os.replace` so a test can patch it). On any
  exception: remove the temp file if it exists, re-raise.
- `write_profiles`: `path = join(profiles_dir, PROFILES_FILE)`, `temp_dir =
  dirname(abspath(profiles_dir))` (the parent: outside the watched folder, same file
  system).
- `read_previous`: missing file → `(None, None)` (first run, no warning). Unreadable, not
  UTF-8, not JSON, or `carry.check_previous` gives a reason → `(None, f"{path}: ignored
  ({reason}); nothing carried forward")`. Otherwise `(doc, None)`.

### 4.4 `tidepool/carry.py` (pure)

Allowed imports: `__future__`, `copy`, `typing`, `tidepool.groups`, `tidepool.utctime`.

```python
def check_previous(obj: Any) -> Optional[str]      # None if usable, else a short reason
def carry_forward(document: Mapping[str, Any], previous: Optional[Mapping[str, Any]], *,
                  groups: Sequence[GroupRule], display_name: str) -> Dict[str, Any]
def carried_hosts(document: Mapping[str, Any]) -> List[Tuple[str, int, str]]
    # (alias, number of sessions carried, carried_at) for hosts with carried_at
```

`check_previous` requires (reason strings are the implementer's, short and specific): a
dict; `schema_version == 1` (int, not bool); `generated_at` a string `parse_utc` accepts;
`hosts` a list of dicts with `alias` (str), `status` in `("ok", "error")`,
`docker_reachable` bool or None, optional `carried_at` accepted by `parse_utc`; `sessions`
a list of dicts with `host` (str, an alias in `hosts`), `sandbox` (str), `workspace_path`
(str starting `/`), `workspace_exists` (bool/None), `agents` (list of str, or None),
`attached_clients` (int, not bool, ≥ 0, or None), `started_at`/`updated_at`/
`last_used_at` (str accepted by `parse_utc`, or None), `container` (str/None). Unknown
keys are ignored.

`carry_forward`:

```
out = copy.deepcopy(document)          # never mutate the input
if previous is None: return out
prev = {h["alias"]: h for h in previous["hosts"]}
carried = []
for h in out["hosts"]:
    if not (h["status"] == "error" or h["docker_reachable"] is False): continue
    p = prev.get(h["alias"])
    if p is None: continue
    if "carried_at" in p: as_of = p["carried_at"]
    elif p["status"] == "ok" and p["docker_reachable"] is not False:
        as_of = previous["generated_at"]
    else: continue
    ss = [s for s in previous["sessions"] if s["host"] == h["alias"]]
    if not ss: continue
    h["carried_at"] = as_of            # added as the entry's last key
    carried += [rebuild(s) for s in ss]
if not carried: return out
```

`rebuild(s)` makes a new dict with exactly the §3.1 session keys in order (`host`,
`sandbox`, `workspace_path`, `workspace_exists`, `agents` (copied list), `attached_clients`,
`started_at`, `updated_at`, `last_used_at`, `container`, `group`, `display_name`), values
copied, `group = list(match_group(groups, workspace_path))`. Then all sessions (fresh plus
carried) are sorted by (position of `host` in `out["hosts"]`, `sandbox`), and every
`display_name` is recomputed with `display_names([(host, sandbox, workspace_path), ...],
display_name)` over the combined list. `out["sessions"]` is that list.

### 4.5 `tidepool/iterm_tabs.py` (the iTerm2 script)

Runs in iTerm2's Python runtime (3.12 on Dan's Mac) but must parse as 3.9 (the gate
checks). Imports: `json`, `os`, `sys`, `iterm2` (top level), nothing from `tidepool`.
`from __future__ import annotations` is allowed. No group names, colours or orderings are
computed here: they come from the layout.

```python
LAYOUT_VERSION = 1
class LayoutError(Exception): ...
def default_layout_path(home: str) -> str
    # os.path.join(home, "Library", "Application Support", "tidepool", "iterm-layout.json")
def load_layout(path: str) -> dict
    # LayoutError messages: missing file -> f"{path}: not found; run `tidepool iterm` first";
    # not JSON; layout_version != 1 -> f"{path}: layout_version {v!r}; this script reads 1";
    # bad shape (guid_prefix non-empty str; groups: name str, color {r,g,b} ints 0..255;
    # tabs: guid str starting with guid_prefix, profile str, group None or a group name)
async def apply_layout(connection, layout: dict) -> dict
    # returns counts: {"opened", "by_name", "failed", "groups_created", "moved",
    #                  "ungrouped", "window_created"} (ints; window_created 0 or 1;
    #                  by_name = tabs/windows opened through the name fallback)
async def main(connection) -> None
    # load_layout(default_layout_path(os.path.expanduser("~"))); on LayoutError print
    # "tidepool: " + message and return; else apply_layout and print one summary line:
    # f"tidepool: opened {opened} tab(s) ({by_name} by profile name), created
    #   {groups_created} group(s), moved {moved}, ungrouped {ungrouped}, failed {failed}"
if __name__ == "__main__":
    iterm2.run_until_complete(main)
```

`apply_layout`, in this order (§3.5 steps 1–5):

1. `app = await iterm2.async_get_app(connection)`. First call, always.
2. **Index.** For each `window` in `app.terminal_windows`, each `tab` in `window.tabs`,
   each `session` in `tab.sessions`: `profile = await session.async_get_profile()` (an
   exception skips that session); `guid = profile.original_guid or profile.guid`; if it
   is a str starting with `layout["guid_prefix"]`, record `tab → guid` (first match per
   tab) and `guid → (window, tab)` (first tab per guid). Count tidepool tabs per window.
3. **Window.** The window with the highest count > 0; ties → first in
   `terminal_windows` order. None → `window = None`.
4. **New tabs.** For each layout tab in order whose `guid` has no tab in any window:
   if `window is None`, `window = await create_window(entry)` (`window_created = 1`) and
   its `current_tab` is that entry's tab; else `tab = await create_tab(window, entry)`.
   A `None` result (session ended at once) or an exception other than the fallback cases
   → print `f"tidepool: could not open {entry['profile']}: {e}"`, `failed += 1`, go on.
   Created tabs join the chosen window's `guid → tab` map with no group.
   - `create_tab(window, entry)`: `await window.async_create_tab(profile_guid=guid)`; on
     `TypeError`, or an exception whose class name is `"AppVersionTooOld"`, `await
     window.async_create_tab(profile=entry["profile"])`. `create_window` likewise with
     `iterm2.Window.async_create(connection, profile_guid=...)` / `profile=...`.
5. **Regroup** (only if a window exists). `by_name` = first `TabGroup` per `name` in
   `window.tab_groups`, read once now. For each layout group in order: `members` = the
   window's tabs for layout tabs with `group == name`, in layout order. None → skip. If
   `by_name` has no such group: `g = await window.async_create_tab_group(name, members,
   iterm2.Color(r, g, b))`, store in `by_name`, `groups_created += 1`. Else for each
   member whose `tab.tab_group` is `None` or has a different `group_id`: `await
   tab.async_add_to_tab_group(group)`, `moved += 1`. Then for each layout tab with
   `group is None` whose tab is in the window and has a `tab_group`: `await
   tab.async_remove_from_tab_group()`, `ungrouped += 1`.
6. Tabs not in the layout, and tidepool tabs in other windows, get **no calls at all**.
   Nothing is closed, reordered or reactivated, and no colour or name of an existing
   group is changed.

### 4.6 `tidepool/cli.py`: `iterm`

```
tidepool iterm [--config PATH] [--display-name {workspace,slug}]
               [--profiles-dir DIR] [--state-dir DIR] [--tidepool-command CMD]
```

Help strings name the defaults. Flow of `_iterm(args)`:

1. `path = config_path(args.config, os.environ)`; `load_config` (`ConfigError` → stderr
   `tidepool: {e}`, exit 2).
2. Folders: `args.profiles_dir or default_profiles_dir(os.environ)`, `args.state_dir or
   default_state_dir(os.environ)`. Command: `parse_tidepool_command(args.tidepool_command)`
   if given (`ValueError` → `tidepool: iterm: --tidepool-command: {why}`, exit 2), else
   `default_tidepool_command()`.
3. `cmd_config = os.path.abspath(path) if (args.config or os.environ.get("TIDEPOOL_CONFIG")) else None`.
4. `mode = args.display_name or config.display_name`; `results = gather(config.hosts,
   config.timeout)`; `doc = build_document(results, datetime.now(timezone.utc),
   groups=config.groups, display_name=mode)`.
5. `previous, warning = read_previous(join(state_dir, DOCUMENT_FILE))`; warning → stderr
   `tidepool: warning: {warning}`.
6. `doc = carry_forward(doc, previous, groups=config.groups, display_name=mode)`;
   `rendered = render_iterm(doc, tidepool_command=cmd, config_path=cmd_config)`.
7. Write, in this order, stopping at the first `OSError` (stderr `tidepool: cannot write
   {path}: {e.strerror or e}`, exit 2): profiles (`write_profiles`), layout
   (`write_atomic(join(state_dir, LAYOUT_FILE), dumps_json(rendered.layout))`), document
   (`write_atomic(join(state_dir, DOCUMENT_FILE), dumps_document(doc))`).
8. stdout: `wrote {n} profiles to {profiles path}` (`1 profile` when n == 1) and
   `wrote the tab layout to {layout path}`. stderr, each line made printable:
   `render_list(doc)[1]` (host errors, Docker, unattachable, warnings, as `list` prints
   them); then for each of `carried_hosts(doc)`: `tidepool: {alias}: did not answer; kept
   {n} session(s) last seen {format_started(carried_at, None)}` (exact wording:
   `kept 1 session` / `kept 2 sessions`); then each `rendered.skipped` as `tidepool:
   {message}`.
9. Exit `exit_status(doc)` (`1` if any host has status `"error"`, else `0`).

`main` dispatches `"iterm"`; `KeyboardInterrupt` → 130 as today.

### 4.7 `attach --name`

- `cli.py`: `a.add_argument("--name", metavar="NAME", help="session name to show (needs
  --placeholder)")`. The check becomes: any of `--name`, `--started-at`,
  `--attached-clients` without `--placeholder` → `parser.error("--name, --started-at and
  --attached-clients need --placeholder")`.
- `attach.render_placeholder(alias, workspace, started_at, attached_clients, tz=None,
  name=None)`: when `name` is not `None`, the first row is `("session",
  printable(name))`; otherwise output is byte-for-byte unchanged.
- `run_attach(..., name: Optional[str] = None)` passes it through.

## 5. Behaviour and edge cases

- **Keys are (host, sandbox)** everywhere: GUIDs, layout tabs, carrying forward. The same
  sandbox on two hosts gives two GUIDs, two profiles, two tabs.
- **GUID prefix.** Guids are any string per the Dynamic Profiles page (its example uses a
  hostname). The `tidepool-` prefix is how the script recognises tidepool tabs whose
  profile has gone (ended sessions), which keeps "find the window tidepool opened"
  working when every live tab has been replaced. It is a §3.5 contract.
- **Interpolation.** `Name`, `Badge Text`, `Command` double every backslash. Tags and
  `Guid` are not interpolated and are written as is. A test proves that un-escaping
  (`\\` → `\`) then `shlex.split` returns the original argv for awkward paths.
- **Control characters and `$$`.** A session whose argv would contain a control character
  (from its workspace path or display name) or whose command line contains `$$` is
  skipped with a stderr line; other sessions are unaffected. Names and badges pass through
  `printable` so a control character can never reach iTerm2.
- **Attached marker.** `attached_clients > 0` adds ` (attached)` to `Name` and the `!`
  badge line; `0` and `None` add nothing. The count is a snapshot from the refresh, as is
  the placeholder's (D26).
- **Carrying forward** (operator answer 3): a host with `status: "error"`, or with
  `docker_reachable: false` (its sessions are unknown, not none), keeps its previous
  sessions. A host that answered gets exactly its fresh sessions, so an ended session's
  profile disappears (operator answer 1). A host removed from the config is not carried.
  `carried_at` keeps the first failure's last good time across repeated failures. A host
  that answered with zero sessions last time carries nothing.
- **Carried names and groups follow the current config** (recomputed), so a config
  change is not undone by a failed host, and names stay unique across fresh and carried
  sessions.
- **First run** (no state file): nothing is carried; failed hosts produce no profiles.
- **Malformed state file**: warning, nothing carried, files still written (and the state
  file is replaced with a good one).
- **Write order**: profiles, layout, document. If the profiles write fails, nothing else is
  written (the previous files stay consistent with each other). A failure after the
  profiles write leaves the old layout, which the script tolerates (it only adds tabs it
  can open and logs the rest).
- **Exit status** counts only `status: "error"` hosts, the same rule as `list`
  (`docker_reachable: false` is reported on stderr but is exit 0), so step 07 can reuse
  it.
- **Empty document** (no sessions): `{"Profiles": []}` is written (valid; removes all
  tidepool profiles), the layout has no groups or tabs, and the script opens nothing.
- **Window choice**: the most tidepool tabs wins; ties go to iTerm2's first window. A
  session whose tab the operator dragged to another window is not opened again and that
  tab is not touched.
- **Regroup and the operator's hand edits**: groups are matched by name. A group the
  operator nested by hand (D25) keeps its nesting (its tabs' group IDs already match). A
  group the operator renamed is no longer matched: its tabs move to a new group with the
  layout's name. Recolouring is kept. Documented in README.
- **New tabs appear at the end**, then joining their group moves them next to it (iTerm2
  keeps a group's members contiguous). A new group is created where its tabs are (at the
  end). Existing tabs are never reordered otherwise.
- **Placeholder (D26)**: every tab, new or existing, runs `tidepool attach --placeholder`,
  so opening a window attaches to nothing until Enter.
- **Profile not yet loaded**: if iTerm2 has not reloaded the profiles file when the script
  runs, creating a tab fails; it is logged and counted, the rest proceed. Running the
  script after `tidepool iterm` (by hand in this step) avoids it; step 07 owns sequencing.
- **Name fallback**: with an `iterm2` module or iTerm2 too old for `profile_guid`, tabs
  are opened by profile name; a user profile with the same name could be picked instead.
  README says so.
- **The tab title is not promised** (open question 9); README says the chip, badge and
  colour identify a session.

## 6. Tests

### 6.1 Acceptance criteria → tests

| # | Criterion | Tests | Fake or real |
|---|---|---|---|
| 1 | GUIDs derived deterministically from (host alias, sandbox name); regenerating gives identical GUIDs; the same sandbox on two hosts gives two GUIDs | `test_iterm.GuidTest.test_spot_values` (the four values in 4.2), `.test_stable_across_calls_and_documents` (render twice, and render a document with the sessions reordered and other display names: GUID per (host, sandbox) unchanged), `.test_same_sandbox_two_hosts_differs`, `.test_prefix`; `test_iterm_cli.test_guids_stable_across_runs` | real code; CLI uses fake `ssh` |
| 2 | Profile JSON for a given document equals a golden; every key is documented by iTerm2 or confirmed | `test_iterm.GoldenTest.test_profiles_golden` (`document-grouped.json` → `profiles-grouped.json`); `.test_only_documented_keys` (every profile key, and every `Tab Color` key, in a `DOCUMENTED` set written in the test with the source of each per section 2); `.test_ungrouped_has_no_tab_colour` | real code; key provenance is documentation and source, plus Mac check M3 |
| 3 | Layout equals a golden: stable group order, nested group as its own top-level group directly after its parent (D25), ungrouped last | `test_iterm.GoldenTest.test_layout_golden`; `LayoutTest.test_nested_after_parent` (groups `a`, `a/b`, `c` with sessions → names `a`, `a/b`, `c`, each a separate entry), `.test_ungrouped_last`, `.test_empty_groups_left_out`, `.test_unknown_group_paths_sorted_after`, `.test_document_order_within_group`, `.test_colours_by_top_level` (nested shares parent's colour; ninth top-level wraps to `PALETTE[0]`) | real |
| 4 | Profile names follow the display-name setting; tags carry the full group path; the badge shows group, host and local start time; attached sessions are marked (D24) | `test_iterm.ProfileTest.test_name_is_display_name` (render slug and workspace documents built with `build_document(..., display_name=...)`: names differ accordingly), `.test_name_falls_back_to_sandbox`, `.test_tags_full_path`, `.test_ungrouped_tag`, `.test_badge_local_time` (tz `EST5`-like fixed offset: `2026-12-01T08:00:00Z` → `2026-12-01 03:00`), `.test_badge_unknown_time`, `.test_attached_marked_in_name_and_badge`, `.test_zero_and_unknown_not_marked`; `test_attach_name.*` (the name appears in the placeholder) | real; attach CLI test uses fake `ssh` |
| 5 | Each profile's command starts `tidepool attach` in placeholder mode with host and workspace correctly quoted | `test_iterm.CommandTest.test_argv_exact` (4.2's example), `.test_config_passed_as_equals_form`, `.test_optional_fields_omitted`, `.test_round_trip_awkward_paths` (subTests: space, `'`, `"`, `$x`, `\`, `(`, leading `-` in the basename, non-ASCII: un-escape `\\`→`\`, `shlex.split`, equals `attach_argv`), `.test_control_char_and_double_dollar_skipped`; `test_iterm_cli.test_profile_command_attaches_intact` (render via CLI, take a profile's `Command`, un-escape, `shlex.split`, run it with `cwd` at the repo, stdin `"\n"`, fake remote home: fake `sandy` logs `["--attach", "--workspace", <exact path>]` and the placeholder printed `session    <name>`) | real code; the run is against fake `ssh` and fake `sandy`; iTerm2's own command splitting is Mac check M4 |
| 6 | Profiles file written atomically, temp file outside the watched folder; tests write only to temporary directories | `test_iterm_files.AtomicTest.test_temp_outside_profiles_dir` (patch `tidepool.iterm_files.os.replace` with a wrapper that records `src` and `os.listdir(profiles_dir)` at that moment, then calls the real one: `src`'s folder is the parent, and the listing has no temp file), `.test_failure_keeps_old_file_and_removes_temp` (patch `os.replace` to raise: old content intact, no `.tmp` left in either folder), `.test_creates_missing_folders`, `.test_layout_and_document_atomic_in_state_dir`; `PathTest.test_defaults_under_home` (pure: `{"HOME": "/Users/user"}` → the two §3.5 paths); every CLI test passes temp `--profiles-dir`/`--state-dir` and a temp `HOME` | real; no real folder touched |
| 7 | The iTerm2 script is exercised against a fake `iterm2` (calls in order for a given layout); the real run is a Mac check | `test_iterm_tabs.*` (6.2); Mac checks M5–M8 | fake `iterm2` (`tests/fakes/fake_iterm2.py`); real iTerm2 only on the Mac |
| 8 | (Changed by operator answer 3) Failed hosts keep their profiles from the last good refresh; hosts that answered are updated | `test_carry.*` (6.2); `test_iterm_cli.test_failed_host_keeps_profiles` (run 1: three hosts answer; run 2: `host-a` exits 255 and `host-c` loses a session: `host-a`'s GUIDs and names still in the profiles file, `host-c`'s ended session gone, exit 1, stderr has the `kept` line); `.test_first_run_failed_host_has_no_profiles`; `.test_docker_unreachable_keeps_profiles` | real code; CLI uses fake `ssh` |
| 9 (added, operator answer 1) | An ended session's profile is removed on refresh; its open tab is left alone | `test_iterm_cli.test_ended_session_profile_removed`; `test_iterm_tabs.test_ended_tab_untouched` | CLI: fake `ssh`; script: fake `iterm2` |
| 10 (added, operator answer 2) | Refresh reuses the tidepool window: adds tabs only for new sessions, regroups, touches no existing tab; new window only if none | `test_iterm_tabs.test_refresh_reuses_window`, `.test_new_window_only_when_none`, `.test_no_duplicate_for_tab_in_other_window` | fake `iterm2` |
| 11 (added) | Only `iterm_tabs.py` imports `iterm2`; it imports nothing from `tidepool`; `iterm.py` and `carry.py` do no I/O; the renderer does not import config/groups (D9) | `test_iterm.test_iterm_imports_pure`, `test_carry.test_carry_imports_pure`, `test_iterm_tabs.test_only_script_imports_iterm2` (AST over `tidepool/*.py`), `.test_script_imports` (exactly `json`, `os`, `sys`, `iterm2`, optionally `__future__`), `.test_default_layout_path_matches` (`default_layout_path(h) == join(default_state_dir({"HOME": h}), LAYOUT_FILE)`) | real (static) |
| 12 (added) | `iterm` reports and exits like `list`; bad state file is a warning; write failure is exit 2 naming the path | `test_iterm_cli.test_stdout_and_exit_0`, `.test_some_failed_exit_1_files_written`, `.test_bad_config_exit_2`, `.test_unwritable_profiles_dir_exit_2` (a regular file where the folder should be), `.test_bad_state_file_warns_and_recovers`, `.test_config_flag_reaches_command`, `.test_display_name_flag`, `.test_bad_tidepool_command_exit_2` | real; fake `ssh` |
| 13 (added) | `attach --name` is placeholder-only and shown | `test_attach_name.test_name_line_first`, `.test_name_made_printable`, `.test_name_needs_placeholder` (exit 2, `--placeholder` in stderr), `.test_without_name_unchanged` (equals the step 04 text) | real; fake `ssh` for the CLI ones |

### 6.2 Tests in detail

`tests/test_carry.py` (documents built with `build_document` from the `print-state`
fixtures and `HostResult(alias, error=HostError("unreachable", "..."))`; times fixed):

- `test_no_previous_is_identity` (equal to input, input not mutated).
- `test_error_host_keeps_previous_sessions`: previous has host-a ok with 2 sessions; now
  host-a error → those 2 sessions present, `hosts[i]["carried_at"] == previous
  generated_at`, `carried_at` is the entry's last key, `status` still `"error"`.
- `test_answered_host_updated`: host-c answered with one fewer session → only fresh ones.
- `test_carried_at_kept_across_failures` (three documents in a row).
- `test_docker_unreachable_carries`; `test_host_removed_from_config_not_carried`;
  `test_previous_error_without_carried_not_carried`; `test_zero_sessions_previous_carries_nothing`
  (no `carried_at` key).
- `test_groups_recomputed_with_current_rules` (previous grouped `work`, rules now empty →
  `[]`).
- `test_display_names_unique_across_fresh_and_carried` (`alpha` fresh on host-c, carried
  on host-d → `alpha @ host-c`, `alpha @ host-d`).
- `test_order_by_host_then_sandbox`; `test_carried_session_keys_exact` (unknown extra key
  in previous dropped).
- `CheckPreviousTest`: subTests for each rule in 4.4 (wrong version, bool version, missing
  hosts, bad time, session host not in hosts, relative workspace, negative clients) each
  give a non-`None` reason; a real document gives `None`.
- `test_carry_imports_pure` (AST: imports within 4.4's list; no `open`, `print`, `now`).

`tests/test_iterm_tabs.py` (script loaded fresh per test with
`importlib.util.spec_from_file_location` under `unittest.mock.patch.dict(sys.modules,
{"iterm2": fake})`; run with `asyncio.run`). Expected call logs are exact lists:

- `test_first_build_order`: no windows; layout from `layout-grouped.json` → calls
  `async_get_app`; `Window.async_create(profile_guid=G1)`; `create_tab(W1,
  profile_guid=G2)`, …; `create_tab_group(W1, "work", [t1, t2], (0,122,255))`,
  `create_tab_group(W1, "work/foo", [t3], (0,122,255))`; nothing for the ungrouped tab.
- `test_app_fetched_first` (the fake raises like the real one if a Window/Tab call
  precedes `async_get_app`; the script passes).
- `test_refresh_reuses_window`: window W1 holds tabs for G1 (in group `work`), G2, and
  an ended `tidepool-…` GUID; layout has G1, G2, G4 (new, group `work`) → calls exactly:
  `async_get_app`, profile reads, `create_tab(W1, profile_guid=G4)`,
  `add_to_tab_group(t4, work)`, and `add_to_tab_group` for G2 only if it was not in
  `work`. No call names the ended tab, no `Window.async_create`.
- `test_new_window_only_when_none` (a window with only non-tidepool tabs is ignored → a
  new window); `test_most_tidepool_tabs_wins`; `test_tie_first_window`.
- `test_no_duplicate_for_tab_in_other_window`; `test_ended_tab_untouched`.
- `test_regroup_moves_and_removes` (tab in `old` group → added to `work`; ungrouped
  layout tab in a group → `remove_from_tab_group`).
- `test_existing_group_reused_not_recreated`, `test_hand_nested_group_left_alone` (tab's
  `tab_group` is a sub-group named `work/foo` with a parent: no call).
- `test_original_guid_preferred` (divorced session: `guid` random, `original_guid` ours).
- `test_fallback_to_name_on_old_module` (fake in "old" mode: `profile_guid` raises
  `TypeError` → second call with `profile=name`); `test_fallback_on_app_version_too_old`
  (fake raises a class named `AppVersionTooOld`).
- `test_failed_tab_logged_and_rest_continue` (one GUID unknown to the fake: exception;
  `None` return for another; counts `failed == 2`, others opened and grouped).
- `test_empty_layout_no_window`.
- `LoadLayoutTest`: missing file message, bad JSON, `layout_version` 2, bad colour, a
  tab's group not in groups, GUID without the prefix: each a `LayoutError` with the path.
- `test_main_prints_summary` (patch `default_layout_path`/`HOME` to a temp layout; capture
  stdout).
- static tests from criterion 11.

`tests/test_iterm_cli.py` uses `FakeHosts` (step 03), `run_tidepool` from
`tests/test_list_cli.py`, env `TZ=UTC`, and temp `--profiles-dir`, `--state-dir`,
`--tidepool-command "<sys.executable> -m tidepool"` (quoted with `shlex.quote`). For a
second run with a different outcome per host, rewrite that host's scenario with
`add_remote` between runs.

### 6.3 The fake `iterm2` (`tests/fakes/fake_iterm2.py`)

`make_fake_iterm2(world) -> types.ModuleType` with attributes `async_get_app`, `Window`
(with static `async_create`), `Color`, `TabGroup`, `run_until_complete` (runs the
coroutine with `asyncio.run` and a dummy connection), and exception classes
`CreateTabException`, `RPCException`, and a class named `AppVersionTooOld`. `World` holds
windows (`FakeWindow` with `window_id`, `tabs`, `tab_groups` (derived, in tab order,
parent before child as documented), `current_tab`, `async_create_tab`,
`async_create_tab_group`), tabs (`FakeTab`: `tab_id`, `sessions`, `tab_group`,
`async_add_to_tab_group`, `async_remove_from_tab_group`), sessions with a `FakeProfile`
(`guid`, `original_guid`), `known_profiles` (guid → name; creating a tab for anything else
raises `CreateTabException`), `ended_guids` (create returns `None`), `api_mode` (`"new"`:
accepts `profile_guid`; `"old"`: signature without it → `TypeError`; `"too-old"`: accepts
it but raises `AppVersionTooOld`), `app_fetched` flag (Window/Tab creation before
`async_get_app` raises `AssertionError("Window.delegate")`), and `calls`: a list of tuples
in call order, e.g. `("async_get_app",)`, `("Window.async_create", {"profile_guid": g})`,
`("create_tab", "W1", {"profile_guid": g})`, `("create_tab_group", "W1", name, [tab_ids],
(r, g, b))`, `("add_to_tab_group", tab_id, group_id)`, `("remove_from_tab_group",
tab_id)`, `("get_profile", session_id)`. Behaviour encoded is only what section 2's
documentation says (members kept contiguous is not simulated; ordering is not asserted
beyond calls).

### 6.4 Goldens

- `tests/fixtures/iterm/profiles-grouped.json` and `layout-grouped.json`:
  `dumps_json(render_iterm(json.load(document-grouped.json), tidepool_command=
  ["/usr/local/bin/tidepool"], config_path=None, tz=timezone.utc))`. Generated once by
  the implementer and **reviewed by hand** against 4.2 before committing; the expected
  order is: groups `work` (tabs `alpha @ host-c`, `alpha @ host-d (attached)`), `work/foo`
  (`zork (attached)`), then ungrouped `beta (attached)`; both groups coloured `(0, 122,
  255)` (`0.0`, `0.4784`, `1.0`); `beta` has no tab colour and tag `tidepool/no group`.
- `tests/fixtures/README.md` gains an `iterm/` section saying how they were made.

## 7. Verification

### 7.1 Here

```sh
make check                                    # all tests, including the 274 existing ones unchanged
git diff --name-status build -- tests/ | grep -v '^A'   # only "M tests/fixtures/README.md": no existing test changed
grep -rln '^import iterm2\|^from iterm2\|import iterm2' tidepool/    # only tidepool/iterm_tabs.py
python3 -m tidepool iterm --help              # shows the five options
python3 -m tidepool attach --help             # shows --name
python3 - <<'EOF'
import ast, pathlib
for p in pathlib.Path("tidepool").glob("*.py"):
    ast.parse(p.read_text(), feature_version=(3, 9))
print("3.9 parse ok")
EOF
git diff --name-only build | grep -v '^\(tidepool/\|tests/\|README.md\|docs/DESIGN.md\|steps/\|COUNT.jsonl\)'   # nothing outside the step
```

The verifier also reads `tests/fixtures/iterm/*.json` against 4.2 and §3.5 by eye, and
checks that every `tidepool iterm` CLI test passes temporary folders and a temporary
`HOME`.

### 7.2 Mac checks for Dan (step report; gathered into `docs/MAC-CHECKS.md` by step 09)

Run from a checkout on the Mac, with a working `~/.sandy/tidepool.conf`. Python API on:
Settings > General > Magic > Enable Python API.

- **M1** `python3 -m tidepool iterm` → stdout `wrote N profiles to
  ~/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json` and `wrote the tab
  layout to ...`; no iTerm2 error alert.
- **M2** Profiles menu: a `tidepool` submenu with one submenu per group (nested groups
  nested), `no group` for the rest; each profile named by its workspace; attached ones
  end `(attached)`.
- **M3** Key check: Settings > Profiles, select a tidepool profile, Other Actions > Save
  Profile as JSON (if offered for dynamic profiles); the saved file uses the keys `Name`,
  `Guid`, `Tags`, `Badge Text`, `Custom Command`, `Command`, `Use Tab Color`, `Tab Color`
  with the values tidepool wrote. If export is not offered, record that.
- **M4** `cp tidepool/iterm_tabs.py ~/Library/Application\ Support/iTerm2/Scripts/tidepool_tabs.py`,
  then Scripts > tidepool_tabs.py → one new window, tabs in the left bar under chips named
  by group (`sandy`, `sandy/ui` beside it), coloured, ungrouped last; every tab shows the
  placeholder (`session`, `host`, `workspace`, `started` in local time, `clients`) and
  attaches only on Enter. Pick a session whose workspace has a space, if any: it attaches.
  Scripts > Manage > Console shows one summary line and no `could not open`.
- **M5** Refresh, new session: `sandy --start` a new session on a host; run `python3 -m
  tidepool iterm`, then the script again → the new session's tab appears in the **same**
  window, in its group; a tab you had attached stays attached (no reconnect message).
- **M6** Ended session: `sandy --stop` one session; refresh as in M5 → its profile is gone
  from the Profiles menu; its tab is still there; if it was attached, it shows tidepool's
  "gone" message (exit 4) and you close it.
- **M7** Failed host: make one host unreachable (for example take its network down) and
  run `python3 -m tidepool iterm` → stderr `tidepool: HOST: unreachable: ...` and
  `tidepool: HOST: did not answer; kept N sessions last seen ...`; exit 1; that host's
  profiles remain in the Profiles menu.
- **M8** Hand nesting: drag `sandy/ui` into `sandy` (Move Group Into), refresh (M5 steps)
  → the nesting stays.
- **M9** Record: iTerm2 version, and the console's summary line: `(0 by profile name)`
  means tabs were opened by GUID; anything else means the name fallback was used.

## 8. Deviations

- **Brief criterion 8 changed by the operator's answer** (the brief allows it): failed
  hosts keep their profiles from the last good refresh, instead of "produce no profiles".
  On a first run (nothing to carry) they produce none.
- **`attach --name`** (§3.3, additive): the brief says profile names show in the
  placeholder; the placeholder only showed what its options gave, so it needs the name.
  Existing behaviour without `--name` is byte-for-byte unchanged.
- **§3.1 gains an optional host key `carried_at`**, an exception to "every key is always
  present": an always-present key would have changed the step 02/05 goldens and existing
  tests, which this brief does not name. `list` never produces it.
- **Key provenance**: `Tags`, `Badge Text`, `Use Tab Color`, `Tab Color` (and the colour
  dictionary's keys) are confirmed from iTerm2's source and the operator's spike
  observations, not from an exported profile; Mac check M3 closes that.
- **GUIDs carry a `tidepool-` prefix** (not a bare UUID) so the script can recognise
  tidepool tabs whose profile is gone. Allowed by the Dynamic Profiles page.
- **New state location** `~/Library/Application Support/tidepool/` for the layout and
  the last rendered document. Not under `~/.sandy` (only `tidepool.conf` may live there),
  not in `DynamicProfiles` (iTerm2 parses every file there).
- **Tab-group chips are named by the full group path** (`sandy/ui`), not the last part as
  in the spike, so names are unique in a window and the script can match groups by name.
- **For the operator (no change made):** iTerm2's unreleased API source has `parent=` for
  nested groups; D25 is kept.

## 9. Out of scope

- The refresh key binding, an `@iterm2.RPC` function, running the script automatically
  after `tidepool iterm`, waiting for iTerm2 to load the profiles, and a lock against
  concurrent refreshes (step 07).
- Copying the script into iTerm2's Scripts folder and a `tidepool` command on `PATH`
  (step 08; until then the default command runs from the checkout).
- `docs/MAC-CHECKS.md` and the README rewrite (step 09); this step updates only the README
  sections it changes.
- Tab titles (open question 9), live status (D22), a launchd timer (open question 3,
  still open), whether `attach` warns by itself (open question 6), nesting groups by
  script (D25).

## Operator answers (2026-12-08, after planning)

4. **Docker unreachable counts as a failed host.** A host that answers with `docker_reachable: false` keeps its profiles from the last good refresh, as planned.
5. **Opening tabs falls back to the profile name** when opening by GUID isn't supported, as planned; the README says a same-named personal profile could open instead, and Mac check M9 records which way tabs opened.
6. **D25 stands** (no nested groups by script). The four profile keys taken from iTerm2's source are accepted pending Mac check M3.
