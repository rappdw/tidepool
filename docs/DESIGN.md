# tidepool: design

Written 2026-12-07 from a working session with Dan in the sandy repo, and restructured the same day for the `/step` build loop. The sandy interfaces tidepool may use are in `docs/SANDY-CONTRACTS.md`; this document does not repeat them.

## 1. What this is

Dan runs sandy in daemon mode (`sandy --start`) on several hosts: a Mac laptop, a DGX Spark and a Proxmox VM. Each session is a container with a tmux session inside, and he reaches each one with its own terminal running `sandy --attach`. With many sessions open, there is no single view of what is running where, and switching means finding the right terminal.

tidepool gives him one window with every session listed down the left side, so he can pick one and be in it. tmux stays inside each sandy session, unchanged. It runs on Dan's Mac and needs only SSH access and sandy on each host.

It starts sessions (D28) but does not stop or move them, and it installs nothing on the hosts.

## 2. Decisions

The operator's decisions. No agent changes a row. A row marked `ASSUMED` was proposed by an agent and is not yet confirmed; no step starts while one remains. Dan confirms a row by changing `ASSUMED` to `CONFIRMED`.

| Id | Decision | Why | Status |
|---|---|---|---|
| D1 | **A separate project, not part of sandy.** | Sandy's rules keep consumer-specific code out of sandy and keep sandy single-host. sandy-ui and lore are separate consumers of `--print-state` in the same way. | CONFIRMED |
| D2 | **tidepool uses only sandy's published contracts** (`--print-state light`, `--print-version`, `--attach --workspace PATH` and its exit codes, as recorded in `docs/SANDY-CONTRACTS.md`). Nothing of sandy's under `~/.sandy` is read, and no sandy code is copied. **When tidepool needs a capability sandy does not publish, tidepool negotiates it with sandy**: it proposes a generic addition to sandy's contracts (one an unrelated second consumer would also want) and uses it only once sandy publishes it. It never scrapes around a gap. | Sandy guarantees only its published contracts, and sandy decides what it publishes. | CONFIRMED |
| D3 | **Sandy stays single-host.** Host lists, SSH, merging and reconnecting all live in tidepool. | Same as D1. | CONFIRMED |
| D4 | **Do not use herder** (herder.sh, a multi-machine agent dashboard). | It only shows agent sessions it launched itself and cannot adopt an existing tmux session. Adding that means a fork touching its wire protocol and every client, against a fast-moving pre-1.0 upstream whose rules reject this kind of change. | CONFIRMED |
| D5 | **Do not use mosh. Reconnect with plain SSH in a retry loop** driven by sandy's attach exit codes. | Mosh syncs only the visible screen, so scrollback is lost, and it filters OSC 52 clipboard and passthrough sequences. Plain SSH is zero-install and byte-exact. Eternal Terminal (`et`) is the alternative if invisible reconnects are wanted later. | CONFIRMED |
| D6 | **iTerm2 is the first front end.** Dynamic Profiles describe each session (name, tab title, colour, command; the badge was dropped at Dan's request, 2026-12-09), and a script using iTerm2's Python API opens the sessions as tabs in the left tab bar, grouped into tab groups (D25). | Dan already uses iTerm2. Dynamic Profiles let a generator create and refresh profiles; the D18 spike (2026-12-07) showed tab groups give the left-bar "directory" Dan wants. | CONFIRMED |
| D7 | **Do not build on sandy-ui first.** | Over VS Code Remote-SSH it is laggy for Dan (suspected, unverified: unbatched terminal output to its webview in sandy-ui 0.8.3). That is a sandy-ui fix, separate from this project. | CONFIRMED |
| D8 | **Keep VS Code for file windows** (`code --remote ssh-remote+<host> <path>`). | Dan likes viewing files in their own windows. | CONFIRMED |
| D9 | **Core and renderers are separate.** The core gathers and merges into tidepool's own versioned JSON document; renderers read only that document. Nothing front-end-specific is in the core. | A tmux picker or a sandy-ui tree may follow. | CONFIRMED |
| D10 | **A session's key is (host as tidepool knows it, i.e. the SSH alias, sandbox name).** `host_id` from sandy is a display label only. | Sandbox names repeat across hosts; hostnames are neither unique nor fixed. | CONFIRMED |
| D11 | **iTerm2 profile IDs are stable**, derived from host alias plus sandbox name. | A regenerated profile keeps its place instead of appearing as a duplicate. | CONFIRMED |
| D12 | **Python ≥ 3.9, standard library only. No runtime or development dependencies** without asking Dan. **One exception, decided 2026-12-07:** the iTerm2 front end's script may use iTerm2's own `iterm2` Python module, running in iTerm2's Python runtime with the Python API enabled (D25). Nothing else in tidepool imports it. | 3.9 is what macOS's Command Line Tools ship as `/usr/bin/python3`, so tidepool runs on the Mac without Homebrew Python. Tab groups can only be made through the Python API. | CONFIRMED |
| D13 | **The gate is `make check`**, which runs `python3 -m unittest` over `tests/` (no pytest). | Zero dependencies, consistent with D12. | CONFIRMED |
| D14 | **Branches and CI:** steps merge into `build` through pull requests on green GitHub Actions CI; only Dan moves `main`. CI runs the gate on `ubuntu-24.04` and `macos-15`, at Python 3.9 and the latest 3.x. | tidepool runs on macOS but parses output from Linux and macOS hosts. | CONFIRMED |
| D15 | **Timestamps are captured and stored in UTC; display is in the Mac's local timezone**, the operator's frame of reference. tidepool's JSON document and every stored value are UTC ISO-8601 with `Z`; renderers and messages convert at display time. Text that is not refreshed while shown (such as iTerm2 profile names) uses absolute times, never relative ones that go stale. | Hosts are in different places; sandy's own timestamps are UTC; one stored form keeps merging and sorting simple; the operator reads times in his own zone. | CONFIRMED |
| D16 | **Name: tidepool.** | It fits sandy's hermit-crab mascot: the place you look down and see all the crabs at once. | CONFIRMED |
| D17 | **One-line installer**: `curl -fsSL <url> \| bash`, in the manner of sandy's own installer. | Same install experience as sandy; nothing to set up by hand. | CONFIRMED |
| D18 | **Sessions can be grouped into a hierarchy** of labels (for example `sandy` holding the sessions for sandy, sandy-ui and tidepool), regardless of which host each runs on. Groups come from configuration first; grouping from the UI is a later follow-on. | Related work spans hosts; the list should follow the work, not the machine. | CONFIRMED |
| D19 | **The display name can be toggled between the sandbox slug and the workspace.** | Slugs are unique per host but cryptic; workspace paths are readable. | CONFIRMED |
| D20 | **tidepool's configuration lives in `~/.sandy/tidepool.conf`** on the machine running tidepool, resolved as `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf` because sandy's home can be moved with `SANDY_HOME`. It is tidepool's own file; this does not license reading anything of sandy's there (D2). Format is INI (`configparser`), since `tomllib` is not in Python 3.9 (D12). | Keeps sandy-related configuration in one place for the operator. Kept on 2026-12-07 after sandy's maintainers confirmed no sandy command removes or rewrites top-level files it didn't create; that is true today but not promised, since `$SANDY_HOME` is private to sandy. | CONFIRMED |
| D21 | **There is a refresh key binding** that regenerates the session list in the front end. | Refreshing should not need a trip to a shell. | CONFIRMED |
| D22 | **Live status (agent working / waiting / idle) becomes a published sandy contract**, through a feature request to sandy for a generic per-session activity field in `--print-state light`. tidepool shows it only once sandy publishes it (D2). | It is the part of a session list that matters most; the data exists in sandy but is not a contract. | CONFIRMED |
| D23 | **File windows: tidepool ships a quick operator test** that shows whether iTerm2 Semantic History can open a clicked path from a remote session in VS Code (`code --remote ssh-remote+<host> <path>`). | Whether it works can only be seen on the Mac; decide on building more after the test. **Built ahead of the test, at Dan's request (2026-12-09):** each profile's Semantic History runs `tidepool open` (3.7), so Cmd-clicking a path in a tab opens it in VS Code; check F1 tests it. | CONFIRMED |
| D24 | **Warn when a session has `attached_clients` > 0**, since attaching from tidepool displaces that client. | The last attach wins (sandy's behaviour); the warning stops surprises. | CONFIRMED |
| D25 | **Groups appear as iTerm2 tab groups in the left tab bar**, built through iTerm2's Python API. The API makes top-level groups only: a nested group (for example `sandy/ui`) comes out beside its parent, and nesting is left to the operator by hand. Profile tags with `/` also give the full hierarchy in the Profiles menu. | Spike, 2026-12-07, iTerm2 3.7.9: tab groups were "the directory I wanted"; the API created `ui` beside `sandy`, not inside it, and the documented API has no call that moves a group into another. | CONFIRMED |
| D26 | **A session's tab opens to a placeholder and attaches only when the operator presses Enter.** The placeholder shows host, workspace, start time and attached clients (with the D24 warning). | Filling a window with every session must not attach to all of them at once: that would displace other clients on every session (D24) and open one SSH connection each. | CONFIRMED |
| D27 | **The Mac tidepool runs on is a host without SSH**: a configured local host runs `sandy --print-state light` and `sandy --attach` on the Mac itself rather than through `ssh localhost`. | Faster, works offline, and needs no Remote Login or localhost key on the Mac. Decided 2026-12-07 (open question 2). | CONFIRMED |
| D28 | **tidepool can start a session**: `tidepool start` asks for a host, a workspace and optionally a group, then runs `sandy --start` for that workspace on that host in a terminal (over `ssh -t`, or directly for the local host, D27), so sandy's approval prompts can be answered. It reads only `--start`'s published exit codes. A chosen group is recorded by adding the workspace's full path to that group's `match` in `tidepool.conf`, as one added line that leaves the rest of the file as it was; if an earlier group would still claim the path, or the path cannot be written as a pattern (it contains `*`, `?` or `[`), tidepool says so before the start and starts nothing (clarified 2026-12-10: in iTerm2 the tab closes on success, so a message after the start would be lost). A workspace that does not exist on the host is refused, not created. In iTerm2 a key opens a tab for it, and when the start succeeds the tab closes and a refresh opens the new session's own tab. Stopping sessions stays out of scope. | Starting an agent meant leaving tidepool for a shell. Decided 2026-12-09 with Dan; the config stays the one place groups are defined (D18's "grouping from the UI" follow-on). | CONFIRMED |
| D29 | **A group assistant proposes groups from every sandbox**, running or not: `tidepool groups --suggest` prints a proposed set of `[group]` sections and `tidepool groups --assist` walks through them one cluster at a time (accept, rename, split, merge into an existing group, skip), then shows the change as a diff and writes it to `tidepool.conf` after confirmation, keeping a backup. It reads only `sandboxes[]` from `sandy --print-state light` (D2); sandboxes whose workspace does not exist are skipped. Clusters come from the path alone (shared parent folder, shared name stem). Each cluster gets the narrowest pattern that works on every host (a folder pattern such as `*/dev/forge/*`, or basenames that are unique among the surveyed workspaces), checked against the survey; where a pattern would catch a workspace meant elsewhere, or an earlier group claims it, exact paths are used instead. Existing groups and patterns are only added to, never rewritten or reordered. Workspaces left over stay ungrouped (D30). | Dan's groups were hand-written from memory, and `--print-state` already lists every sandbox. Decided 2026-12-10 with Dan (`decisions/2026-12-10-group-assistant.md`). A generic git-remote field may later be proposed to sandy as a stronger hint. | CONFIRMED |
| D30 | **Ungrouped sessions get a tab group in iTerm2**, named `misc` unless `[iterm] ungrouped_group` names another, last in the window. The configuration and the document are unchanged: those sessions are still ungrouped (`group` is `[]`), and `tidepool list` shows them so. A configured group with the same path as that name is an error. | Gives the rest a heading, a colour and collapse, without a catch-all `match = *` group, which would silently swallow every group placed after it. Decided 2026-12-10 with Dan. Replaces "ungrouped tabs are in no tab group" (3.5). | CONFIRMED |
| D31 | **Agent activity on tabs, kept fresh by polling** (builds on D22). Each session's agent state, as sandy publishes it (`activity` on `running_containers[]`, rappdw/sandy#685, phase 1 of #503), is shown as a suffix on every known state: `HOST:NAME · waiting`, `· working`, `· idle`, `· ended`; nothing when unknown. It appears in the tab title, the profile name and `tidepool list`. While the tidepool window exists, the iTerm2 script polls on a timer and updates tab titles only: no profile rewrite, no tab opened, closed or moved. Waiting sessions are marked, not reordered. The field is detected by its presence, not by sandy's version, so nothing shows until sandy publishes it. | The state is what the operator most wants from the list (D22); a refresh-only state would be stale within minutes. Decided 2026-12-12 with Dan (display: suffix for all states; freshness: poll in the same step; sorting: mark only). Settles open question 3's timer for this purpose only. | CONFIRMED |
| D32 | **Cmd-click maps a container path to the host using the value sandy publishes, carried in the profile.** When sandy publishes a session's in-container workspace path (`container_workspace_path`, rappdw/sandy#689, sandy 2.14.0), `tidepool iterm` writes it into that profile's Semantic History command (`tidepool open --container-path=PATH`), and `tidepool open` maps a clicked absolute path under it to the host workspace path. Unknown (`null`, an older sandy, a carried session): the option is left out and a click behaves as before. | Sandy mounts a workspace under `$HOME` at `/home/sandy/<relative path>`, so absolute paths agents print do not exist on the host (tidepool#41); the mount rule is not a contract, so the value comes from sandy (D2). Carrying it in the profile keeps a click instant and offline, as the host path already is; it can be stale only after a sandy mount-rule change and a relaunch with no refresh. Decided 2026-12-13 with Dan. | CONFIRMED |

## 3. Shape

```
hosts config ──► gather (ssh host sandy --print-state light, per host, in parallel, with a timeout)
                   │
                   ▼
              merged JSON: one entry per (host, sandbox), plus per-host errors
                   │
        ┌──────────┴───────────┐
        ▼                      ▼
  tidepool list          tidepool iterm ──► Dynamic Profiles file(s)
  (human/--json)                             each profile runs: tidepool attach <host> <workspace>
                                                                └► ssh -t retry loop around sandy --attach
```

`tidepool start` (3.8) is outside this flow: it asks one host for its workspaces (gather, for that host only) when it needs to ask for one, runs `sandy --start` on that host and, for a chosen group, adds one line to the configuration file. `tidepool groups` (3.9) uses the first half of the flow (gather), reads every `sandboxes[]` entry rather than the merged document, and proposes or writes `[group]` sections.

- **gather**: runs one SSH command per host (for the local host, D27, sandy itself with no SSH). A host that times out, can't be reached, lacks sandy, or returns unparseable output becomes an error entry with the reason; the other hosts still report.
- **merge**: joins each host's `running_containers[]` (where `daemon` is true) to its `sandboxes[]` by sandbox name, which yields the workspace path to attach to. The key is (host alias, sandbox name). The output is tidepool's own JSON format, versioned from day one, since later front ends will read it.
- **renderers**: read only the merged document. iTerm2 is first; a tmux picker pane and a sandy-ui tree view are possible later.
- **attach**: the retry loop described in `docs/SANDY-CONTRACTS.md` section 2, over `ssh -t` for a remote host and with sandy run directly for the local host (D27). It lives in tidepool, not in each profile, so the policy is in one place and testable. Its command line is a contract with the renderers (3.3).

**Code layout (proposal; the step plans make it precise).** One Python package, `tidepool/`, runnable as `python3 -m tidepool <subcommand>`, with a thin `tidepool` entry script. Subcommands: `list`, `iterm`, `attach`, `open`, `start`, `groups`. Step 11 adds `survey.py` (the workspaces sandy knows, pure), `suggest.py` (the proposal engine, pure) and `assist.py` (the terminal walk and the confirmed write). Tests live in `tests/`, fixtures in `tests/fixtures/`.

**What a session entry shows.** At least: host, workspace (short and full path), agents, whether anyone is attached (`attached_clients`), and when it started. `null` from sandy means unknown and is shown as unknown. Live status (agent working versus waiting on you) is the part of herder's list Dan liked. Since step 14 it comes from sandy's `activity` field (D31, `docs/SANDY-CONTRACTS.md` 1a) when sandy reports it, and is shown as unknown otherwise (open question 4).

### 3.1 The tidepool document (`schema_version` 1)

The core's output, and the only thing renderers read (D9). `tidepool/merge.py` builds it from one result per configured host; `tidepool list --json` (step 03) prints it. Written with step 02, 2026-12-07.

**Encoding.** One JSON object, UTF-8, written by tidepool as 2-space-indented JSON with non-ASCII characters escaped (`\uXXXX`) and a final newline. Key order is as listed below; consumers must not depend on it.

**Versioning.** `schema_version` is an integer, `1` here. Adding a field (top level, host entry, session entry, error object) does not change it; removing or renaming a field, or changing a field's type or meaning, raises it. Consumers ignore fields they do not know and refuse, with a message naming both versions, a `schema_version` they were not written for. Throughout, `null` means unknown, as in sandy's output; it never means "no" or a default.

**Times.** Every time is a string `YYYY-MM-DDTHH:MM:SSZ`: UTC, whole seconds (a fraction is dropped, not rounded), with a literal `Z` (D15). Times from sandy are accepted in two forms and converted to UTC: ISO-8601, `YYYY-MM-DDTHH:MM:SS[.fraction](Z|±HH:MM)`, and Docker's form, `YYYY-MM-DD HH:MM:SS[.fraction] ±HHMM[ ZONE]` (the numeric offset decides the time; the zone abbreviation is ignored). Anything else becomes `null` and the host gets a warning naming the field and value. The Docker form was added on 2026-12-09, by the operator's decision: sandy's spec shows `started_at` as ISO-8601, but sandy emits Docker's form on real hosts (and in its own test fixtures), so every session's start time was showing as unknown. The mismatch is reported as rappdw/sandy#660.

**Top level.**

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | integer | `1`. |
| `generated_at` | time | When tidepool built the document. |
| `hosts` | list of host entries | One per configured host, in the order tidepool was given them (the config file's order). Every configured host appears, whether it answered or not. |
| `sessions` | list of session entries | Every attachable session on every host that answered. Ordered by the host's position in `hosts`, then by `sandbox` (code-point order). A document that carries sessions forward (`tidepool iterm`, 3.5) also holds the last known sessions of a host that did not answer; that host's entry then has `carried_at`. |
| `groups` | list of group entries | Added with step 05. Every group the configuration names (3.2), plus every ancestor of one (`sandy` for `sandy/ui`, even if not configured itself), each once, in tree order (3.4): the order front ends show groups in. Each entry is `{"path": [string, ...]}`, the group's path as its parts (`["sandy", "ui"]`). Present whether or not any session is in the group. `[]` when no group is configured. |

**Host entry.** Every key is always present, except `carried_at`.

| Field | Type | Meaning |
|---|---|---|
| `alias` | string | The host as tidepool knows it: the SSH alias from the config. **The host's identity** (D10). Unique within `hosts`. |
| `status` | `"ok"` or `"error"` | `"ok"`: sandy answered with a document tidepool understood. `"error"`: it did not; see `error`. |
| `error` | object or `null` | `null` when `status` is `"ok"`. Otherwise `{"kind": string, "message": string}`. `message` is one human sentence (for unparseable output it includes the first bytes received, escaped). `kind` is a short machine label; the set is open and grows additively, and consumers treat a kind they do not know as a generic failure and show `message`. Kinds today: `not-json` (output was not exactly one JSON document), `unsupported-schema` (sandy's `schema_version` is not one tidepool reads), `bad-shape` (the document broke sandy's schema), and from gathering (step 03): `timeout` (no answer within the configured time), `unreachable` (ssh exited 255: it could not connect or authenticate), `sandy-not-found` (no sandy at the configured path), `sandy-failed` (sandy, or the remote command, exited non-zero; the message carries its error output, such as sandy's bash-5 advice), `killed` (ssh or sandy died on a signal tidepool did not send), `ssh-not-found` (no `ssh` on this machine's `PATH`), `launch-failed` (the command could not be started for another reason). |
| `host_id` | string or `null` | sandy's advisory `host_id`: **a label only**, never a key. Two hosts may carry the same label. `null` when sandy gave none or `status` is `"error"`. |
| `host_id_source` | string or `null` | sandy's `host_id_source`, carried as is. |
| `docker_reachable` | boolean or `null` | sandy's `docker_reachable`. `false` means sandy could not ask Docker, so the host's sessions are unknown, which is not the same as "no sessions". `null` when `status` is `"error"`. |
| `unattachable` | list | Running daemon sessions on this host that cannot be attached, ordered by `sandbox` (entries for the same sandbox keep sandy's order). Each: `sandbox` (string), `container` (string or `null`), `reason` (`no-sandbox-entry`, `workspace-unknown` or `duplicate-session`; open set, as for error kinds), `message` (string), `attached_clients` (integer or `null`), `started_at` and `updated_at` (time or `null`). Empty when `status` is `"error"`. |
| `warnings` | list of strings | Problems that did not stop the host, such as a time sandy reported in a form tidepool does not accept. Empty when there are none. |
| `carried_at` | time | Added with step 06; **present only** in a document that carries sessions forward (3.5), on a host that did not answer (`status` `"error"`, or `docker_reachable` `false`) and whose sessions in `sessions` were carried from an earlier document. The time those sessions were last gathered. Absent everywhere else, including every document `tidepool list` prints. A consumer that meets it shows those sessions as last known, not current. |

**Session entry.** Every key is always present. A session's key is the pair (`host`, `sandbox`) (D10); the pair is unique in `sessions`, and the same `sandbox` on two hosts is two sessions.

| Field | Type | Meaning |
|---|---|---|
| `host` | string | The `alias` of the host entry it belongs to. |
| `sandbox` | string | sandy's sandbox name (slug). |
| `workspace_path` | string | The path to pass to `sandy --attach --workspace`. Never `null`. |
| `workspace_exists` | boolean or `null` | sandy's `workspace_exists`. |
| `agents` | list of strings or `null` | sandy's `agents`, in sandy's order; `null` is unknown, `[]` is none. |
| `attached_clients` | integer or `null` | Clients attached now. `0` is a real value; greater than `0` means attaching will displace someone (D24). |
| `started_at` | time or `null` | When the session's container started. |
| `updated_at` | time or `null` | When `sandy --update-sessions` last restarted it; `null` if never or unknown. |
| `last_used_at` | time or `null` | sandy's `last_used_at` for the sandbox. |
| `container` | string or `null` | sandy's container name, for diagnostics only; not a contract of sandy's and not a key. |
| `activity` | object or `null` | Added with step 14. What the session's agents are doing, as sandy reports it (`activity` on `running_containers[]`, `docs/SANDY-CONTRACTS.md` 1a). `null` is unknown: sandy did not report it (every sandy before the field ships), reported `null`, or reported something tidepool did not understand (the host then has a warning); a carried session (3.5) has `null` too. Otherwise `{"summary", "since", "sessions"}`, below. |
| `group` | list of strings | Added with step 05. The path of the group the session is in, as its parts (`["sandy", "ui"]`), chosen by the configuration's rules (3.4); `[]` when no rule matches (ungrouped). Never `null`. Every non-empty `group` is a `path` in the top-level `groups`. |
| `display_name` | string | Added with step 05. The session's name for people, by the configured display-name setting (`workspace` or `slug`, 3.4), made unique within the document where needed by adding the host. A label only, never a key (D10): the key stays (`host`, `sandbox`). |

`activity` object (every key always present, in this order): `summary` (`"waiting"`, `"working"`, `"idle"`, `"ended"` or `null`: the most urgent state, by sandy's rule; `null` when sandy gave `null`, `sessions` is empty, or the value is one tidepool does not know), `since` (time or `null`: when the summary's state began), `sessions` (list or `null`: sandy's per-agent entries in sandy's order, `null` when sandy gave none). Each entry has, in order: `agent`, `session_id`, `session_name` (strings or `null`), `state` (as `summary`), `since`, `last_event_ts` (times or `null`), `subagents_active` (integer 0 or more, or `null`), `detail` (string or `null`). Times as above. Unknown keys of sandy's are not carried. `schema_version` stays 1 (additive). **Documents without `activity`** (written before step 14): a consumer treats a missing `activity` as `null`.

**Documents without the step 05 fields.** They are additive, so a schema-1 document written before step 05 is still valid. A consumer that meets one treats a missing `groups` as `[]`, a missing `group` as `[]` and a missing `display_name` as the session's `sandbox`.

### 3.2 The configuration file (`tidepool.conf`)

Written with step 03, 2026-12-07. Location: `--config PATH` if given; else the environment variable `TIDEPOOL_CONFIG` if set and non-empty; else, per D20, `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf` (an empty `SANDY_HOME` counts as unset). INI, read with `configparser` (no interpolation; full-line comments start with `#` or `;`; no inline comments). tidepool writes the file in two places only: `tidepool start` adds one `match` line to a group (3.8), and `tidepool groups --assist` adds patterns and new `[group]` sections after confirmation (3.9), keeping the previous text as `tidepool.conf.bak` beside it (D29). Later steps add sections and keys additively; step 05 added `display_name` and the `[group PATH]` sections (second example below, rules in 3.4).

```ini
[tidepool]
# optional: seconds to wait for each host (default 10)
timeout = 10

# an SSH alias, as in ~/.ssh/config
[host host-a]

[host host-b]
# optional: where sandy is on that host (default ~/.local/bin/sandy)
sandy = /opt/sandy/bin/sandy

# D27: this machine; sandy is run directly, no SSH
[host mac]
local = yes
```

- **Hosts** are the sections named `host ALIAS`, in file order, which is the order of `hosts` in the document (3.1). At least one is required. `ALIAS` matches `[A-Za-z0-9_][A-Za-z0-9_.@-]*` (at most 253 characters) and is unique; it is the host's identity (D10). For a remote host it is the destination given to `ssh`; for a local host it is only a name.
- **`local`** (boolean, default `no`): `yes` makes this the machine tidepool runs on (D27). At most one host may be local.
- **`sandy`** (default `~/.local/bin/sandy`): the full path of sandy on that host, absolute or starting `~/` (the home directory of the user on that host). Sandy's installer honours `INSTALL_DIR`, so a host may have it elsewhere.
- **`[tidepool]`** holds settings for tidepool as a whole: `timeout` (seconds, a number greater than 0 and at most 300) and `display_name` (`workspace`, the default, or `slug`, exactly as written: 3.4).
- **`[iterm]`** (added 2026-12-09) holds settings for the iTerm2 front end: `parent_profile`, the name of an iTerm2 profile (non-empty, no control characters, surrounding spaces dropped). Every tidepool profile then takes the keys it does not set (colours, font) from that profile instead of iTerm2's default profile (3.5). For a Mac whose default profile is not the one the operator uses (found on Dan's second Mac, 2026-12-09: light tidepool tabs). `[iterm]` also takes `ungrouped_group` (step 11, D30): the name of the iTerm2 tab group that holds ungrouped sessions, default `misc`, surrounding spaces dropped, otherwise a group path as in `[group PATH]` (parts of letters, digits and `_ . + -`, separated by `/`). A configured `[group]` with exactly that path is an error naming both (`[group misc]: misc is also the iTerm2 tab group for ungrouped sessions (the default of [iterm] ungrouped_group); rename the group, or set ungrouped_group to another name`, or, when it is set, `... ([iterm] ungrouped_group = NAME); rename one of them`). Only equality counts: `misc/x`, or `misc` as the ancestor of a configured group, is allowed.

Groups and display names (step 05):

```ini
[tidepool]
# optional: name sessions by workspace (default) or by sandbox slug
display_name = workspace

# the first group whose patterns match a session's workspace wins,
# so put specific groups before general ones
[group sandy/ui]
match = sandy-ui

[group sandy]
match = sandy tidepool
        /home/*/dev/sandy-*

# a group with no match key holds no session itself (a parent, or a placeholder)
[group research]
```

- **Groups** are the sections named `group PATH`, in file order, which is also the order in which their rules are tried. `PATH` is one or more parts separated by `/` (`sandy`, `sandy/ui`); each part matches `[A-Za-z0-9_][A-Za-z0-9_.+-]*` and is at most 64 characters. A path is configured at most once. A parent need not have its own section.
- **`match`** (optional): one or more patterns separated by white space (spaces or continuation lines, which configparser joins). A pattern without `/` is matched against the workspace's last part (its basename); a pattern with `/` must start with `/` or `*` and is matched against the whole workspace path. Matching is shell-style (`*`, `?`, `[...]`) with Python's `fnmatch.fnmatchcase`: case-sensitive, and `*` also matches `/`. A space inside a pattern is written `?` or `[ ]`. `match =` with no pattern is an error; leave the key out instead.
- Any other section, any other key, a `[DEFAULT]` section with keys, or a value of the wrong form is an error naming the file and the problem; tidepool does not guess.

`[iterm]` also accepts `activity_poll` (step 14, D31): `0` (off) or a whole number of seconds from 5 to 3600; default 30. Anything else is a configuration error, exit 2.

### 3.3 `tidepool attach`

Written with step 04, 2026-12-08. The command every front end runs to open a session; step 06's profiles generate it.

```
tidepool attach [--config PATH] [--placeholder [--name NAME] [--started-at TIME] [--attached-clients N]] [--] HOST WORKSPACE
```

- **`HOST`** is a host alias from the configuration file (3.2), which says whether the host is local (D27) and where sandy is. An alias not in the file is an error (exit 2). **`WORKSPACE`** is a session's `workspace_path` (3.1) and must be absolute (start with `/`). Front ends should write `--` before `HOST` so neither argument can be read as an option.
- **What runs.** Remote host: `ssh -t -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=15 HOST 'SANDY --attach --workspace WORKSPACE'`, the remote command built as for gathering (sandy by full path, a leading `~/` left for the remote shell to expand, everything else quoted with `shlex.quote`). The keepalive options make a dropped network end ssh (exit 255) within about 45 seconds instead of hanging; on the command line they take precedence over `~/.ssh/config`. Local host: sandy's full path with `--attach --workspace WORKSPACE`, no shell. The child inherits tidepool's terminal.
- **Retry loop** (`docs/SANDY-CONTRACTS.md` section 2). Exit `0`: the session ended; stop. `3`: detached, the session is still running; stop. `4`: no such session; stop and say it is gone. Any other status, including ssh's `255` and the shell's `127`, and death by any signal: say so on stderr with the delay, wait, attach again. Delays are 1, 2, 4, 8, then 15 seconds for every further consecutive failure; an attempt that lasted at least 60 seconds (it was attached) starts the count again at 1 second. There is no limit on the number of attempts. Ctrl-C during an attempt goes to the attached session (tidepool keeps waiting for the child); Ctrl-C while waiting to reconnect, or at the placeholder, stops tidepool.
- **`--placeholder`** (D26): before connecting, print the session's name (`--name`, added with step 06; the line is left out when the option is absent), the host, workspace, start time (`--started-at`, an ISO-8601 time, shown in local time) and attached clients (`--attached-clients`, an integer of at least 0), each `unknown` when its option is absent, with the D24 warning when the count is greater than 0. These come only from the command line; nothing is queried. Then wait: Enter connects; end of input (Ctrl-D) leaves without connecting; closing the tab ends tidepool (SIGHUP) without connecting. `--name`, `--started-at` and `--attached-clients` are only accepted with `--placeholder`.
- **Exit status.** `0`, `3` or `4` as sandy's attach returned them (so `0` also after leaving the placeholder without connecting); `2` for a usage or configuration error or an unknown host; `127` when ssh (remote host) or sandy (local host) cannot be started; `130` after Ctrl-C while waiting or at the placeholder.
- **Not done (open question 6):** `attach` does not query `--print-state` before connecting, so outside placeholder mode it gives no D24 warning of its own.

### 3.4 Groups and display names

Written with step 05, 2026-12-08 (D18, D19). `tidepool/groups.py` holds the rules; `tidepool/merge.py` applies them when it builds the document (3.1), so every front end gets the same groups and names.

**Which group a session is in.** Take the session's `workspace_path` and normalise it: split on `/`, drop empty parts, join again with a leading `/` (so `/home/user/dev/x/` is `/home/user/dev/x`, and `/` stays `/`). Its basename is the last part (`/` for the root). Try the `[group PATH]` sections in file order and, within one, its patterns in any order (they are alternatives): a pattern without `/` is tried against the basename, a pattern with `/` against the normalised path, both with `fnmatch.fnmatchcase`. The **first section** with a matching pattern gives the session's `group`. No match: `group` is `[]` (ungrouped). The host plays no part, so sessions on different hosts land in the same group. Precedence is file order only: a nested group does not outrank its parent by being nested, so a specific group goes before a general one in the file.

**Tree order** (the top-level `groups` list). Walk the sections in file order; for each `PATH`, add each of its prefixes (`a`, then `a/b`, then `a/b/c`) to a tree if not already there, a new child going after its existing siblings. Then list the tree depth-first, each group before its children: `[group b/x]`, `[group a]`, `[group b]` gives `b`, `b/x`, `a`.

**Display names.** `display_name = workspace` (the default) or `slug`, from `[tidepool]` or `tidepool list --display-name`.

1. *Base name.* `slug`: the `sandbox`. `workspace`: the shortest tail of the normalised path that tells it apart from the other workspaces **on the same host**: the last 1 part, else the last 2 joined by `/`, and so on, where a tail that would take every part is the whole normalised path with its leading `/`. A session's tail of length k is distinct when no other session on that host with a *different* normalised path has the same tail of length k. (`/home/user/a/proj` and `/home/user/b/proj` on one host give `a/proj` and `b/proj`; `/a/proj` beside `/x/a/proj` gives `/a/proj` and `a/proj`.)
2. *Unique across hosts.* Each session's name starts at level 0, the base name. Level 1 is `BASE @ HOST`; level 2 is `BASE @ HOST [SANDBOX]`. Repeat: find every name shared by two or more sessions in the document, and raise each of those sessions below level 2 by one level; stop when no name is shared or no session was raised. The same project on two hosts gives `sandy @ host-a` and `sandy @ host-b`; a name no other session has stays bare. Level 2 is reached only when one host has two sandboxes for the same workspace, or a workspace's own name looks like a raised one.

Names may contain any character a workspace path can; renderers make them printable. A display name is never a key.

### 3.5 The iTerm2 front end (`tidepool iterm`)

Written with step 06, 2026-12-08 (D6, D11, D25, D26, and the operator's answers to open question 3). `tidepool/iterm.py` is the renderer (pure, plus atomic file writing); `tidepool/carry.py` carries a failed host's sessions forward; `tidepool/iterm_tabs.py` is the iTerm2 script, the only file that imports `iterm2` (D12).

```
tidepool iterm [--config PATH] [--display-name {workspace,slug}] [--profiles-dir DIR] [--state-dir DIR] [--tidepool-command CMD]
```

**What it does.** Gathers every host (as `list` does), builds the document (3.1), carries sessions forward for hosts that did not answer (below), then writes three files, each atomically:

| File | Default | Read by |
|---|---|---|
| Dynamic Profiles file `tidepool.json` | `$HOME/Library/Application Support/iTerm2/DynamicProfiles/` (`--profiles-dir`) | iTerm2, which reloads it as soon as it changes |
| Tab layout `iterm-layout.json` | `$HOME/Library/Application Support/tidepool/` (`--state-dir`) | the iTerm2 script |
| Last rendered document `iterm-document.json` | the same state folder | the next `tidepool iterm`, to carry sessions forward |

iTerm2 stops processing changes in its folder while any file there is malformed, so the profiles file's temporary copy is written in the folder's parent (the same file system) and renamed into place. Exit status: `0` when every host answered, `1` when at least one did not (the files are still written), `2` for a configuration error or a file that cannot be written, `130` after Ctrl-C.

**Carrying forward** (operator, 2026-12-08). A host that did not answer (`status` `"error"`, or `docker_reachable` `false`, since then its sessions are unknown) keeps the sessions it had in the last rendered document, so its profiles stay. Only hosts that answered are updated. A host gone from the configuration is dropped. The carried sessions take the current configuration's groups and display names, and their host entry gets `carried_at` (3.1): the time they were last gathered, kept unchanged across further failed refreshes. A missing, unreadable or malformed state document is ignored with a warning (nothing is carried).

**Profiles.** One per session, in layout order (below), with exactly these keys (key names from iTerm2's Dynamic Profiles documentation, its Profiles > General documentation and its source, `ITAddressBookMgr.h`; read 2026-12-08):

| Key | Value |
|---|---|
| `Name` | The session's `display_name`, made printable, with ` (attached)` added when `attached_clients` > 0 (D24), then, since step 14 and only for a known `activity.summary`, ` · STATE` (`zork (attached) · waiting`; D31). Unknown activity adds nothing. |
| `Guid` | `tidepool-` followed by the UUID-5 of `HOST + "\0" + SANDBOX` in tidepool's namespace `e5b72144-44c6-4314-9d14-97598ec97db8` (D10, D11). Stable across refreshes; the same sandbox on two hosts gives two GUIDs. The prefix lets the iTerm2 script recognise tidepool's sessions, including those whose profile has since been removed. |
| `Tags` | `["tidepool/" + group path joined by "/"]`, or `["tidepool/no group"]` when ungrouped (a space cannot occur in a group part, so this cannot clash). The slash gives submenus in the Profiles menu. |
| `Badge Text` | `""`: no badge. Written empty rather than left out, because a missing key inherits the parent profile's badge. (Until 2026-12-09 the badge showed group, host and start time; Dan found the watermark intrusive, and the placeholder shows the same details.) |
| `Use Custom Tab Title`, `Custom Tab Title` | `true`, and `HOST:NAME` (then ` · STATE` for a known activity summary, D31; no durations or times, D15): the host alias, `:`, and the session's `display_name` without the ` @ HOST` the host's own alias adds to it (3.2), made printable. iTerm2 sets this as the tab's title override when the tab opens (`PseudoTerminal.m`, `addSessionInNewTab`, read 2026-12-09), and an override beats titles set by escape sequences, so the shell and tmux cannot replace it. A refresh does not change the title of a tab that is already open (iTerm2 applies the custom tab title only when the tab opens); only the activity poll retitles open tabs, and only by the ` · STATE` suffix (see "Activity poll" below). |
| `Custom Command` | `"Yes"`. |
| `Command` | `[/usr/bin/env PATH=RUNPATH] tidepool attach [--config=PATH] --placeholder --name=NAME [--started-at=TIME] [--attached-clients=N] -- HOST WORKSPACE` (3.3), each word quoted with `shlex.quote` and joined by spaces (the `=` forms keep a value that starts with `-` from being read as an option). `--config` is written when `tidepool iterm` was given `--config` or `TIDEPOOL_CONFIG` (as an absolute path), so the profile reads the same file. `RUNPATH` is the `PATH` that `tidepool iterm` ran with, so the attach, and a local host's sandy, find what they would in a terminal (`docker`, Homebrew bash): iTerm2 starts a profile's command with only the system `PATH` (`/usr/bin:/bin:/usr/sbin:/sbin`), and a local sandy then reports Docker missing (found on Dan's Mac, 2026-12-09; Mac check T14). It is left out when `PATH` is unset or empty, or has a control character or `$$`. iTerm2's own `Run Command In Login Shell` profile key would also fix this, but only from iTerm2 3.7, and it runs the user's interactive shell start-up before every attach. |
| `Semantic History` | `{"action": "raw command", "text": OPEN + " \\1"}`, where `OPEN` is `[/usr/bin/env PATH=RUNPATH] tidepool open [--config=PATH] -- HOST WORKSPACE`, quoted as `Command` is. On Cmd-click iTerm2 substitutes the clicked text, shell-escaped, for `\1` and runs the result with `/bin/sh -c`. `raw command` runs for any clicked text and does not first look for the file on the Mac, which a path on a remote host would fail (iTerm2's `iTermSemanticHistoryController.m`, `openPath:`, and `iTermSemanticHistoryPrefsController.m` for the key and action names, read 2026-12-09). A session whose `OPEN` would contain `\1` gets no profile, like one with a control character or `$$`. |
| `Dynamic Profile Parent Name` | Only when `[iterm]` `parent_profile` is set (3.2): that name. Without it, iTerm2 builds a dynamic profile on its default profile; with it, on the named profile (iTerm2's Dynamic Profiles documentation, "Parent profiles"; a name that matches no profile falls back to the default). |
| `Use Tab Color`, `Tab Color`, and each with ` (Light)` and ` (Dark)` | Only for a grouped session: `true`, and the colour of its top-level group (below) as `{"Red Component", "Green Component", "Blue Component"` (0 to 1, 4 decimals)`, "Alpha Component": 1, "Color Space": "sRGB"}`, the same in all three forms. All three are needed: when the parent profile uses separate colours for light and dark mode and a dynamic profile sets only a mode-less colour key, iTerm2 turns separate colours off for it (`iTermDynamicProfileManager.m`, `shouldDisableSeparateColorsForDynamicProfile`, read 2026-12-09), and the profile shows the parent's mode-less colours, typically light, instead of its dark ones. Found on Dan's Mac, 2026-12-09. |

`Name`, `Custom Tab Title` and `Command` are iTerm2 interpolated strings (iTerm2's Scripting Fundamentals, "Escaping"): every `\` in them is written `\\`, so `\(` can never start an expression. A session whose command (or `tidepool open` command) would contain a control character or `$$` (iTerm2 prompts for `$$NAME$$` terms) gets no profile and no tab; `tidepool iterm` says so on stderr.

The `tidepool` at the head of `Command` is `--tidepool-command CMD` (split with `shlex.split`) if given; else the `tidepool` found on `PATH`, by absolute path; else `/usr/bin/env PYTHONPATH=CHECKOUT PYTHON -m tidepool`, where `CHECKOUT` is the folder holding the running `tidepool` package and `PYTHON` the running interpreter (for running from a checkout before the installer exists).

**Groups and colours.** The layout's groups are the document's `groups` in order (tree order, 3.4) that hold at least one session, then any other group path found on a session, sorted by its `/`-joined text. Each becomes one **top-level** tab group (D25: a nested group sits directly after its parent, beside it, not inside it), named by its full path (`sandy/ui`), so names are unique in a window. Ungrouped sessions come last, in the `ungrouped_group` tab group (D30, step 11; `misc` by default) with the neutral grey `(142, 142, 147)`, which is not in the palette. The profiles of ungrouped sessions do not change (no tab colour; tag `tidepool/no group`): only the tab group is grey. `render_iterm` with no `ungrouped_group` keeps the older behaviour (no tab group); the command always passes the configured name. Within a group, sessions keep the document's order. Colours come from a fixed palette of eight, by the position of the group's top-level part among the top-level parts of the document's `groups` (cycling after eight); a nested group shares its parent's colour.

**The layout file** (`layout_version` 1), the only input of the iTerm2 script:

```json
{
  "layout_version": 1,
  "generated_at": "2026-12-07T12:00:00Z",
  "guid_prefix": "tidepool-",
  "groups": [{"name": "work", "path": ["work"], "color": {"r": 0, "g": 122, "b": 255}}],
  "tabs": [{"guid": "tidepool-...", "profile": "alpha @ host-c", "group": "work",
            "host": "host-c", "sandbox": "alpha-1111aaaa", "title": "host-c:alpha"}]
}
```

`tabs` is in layout order (the groups' order, then ungrouped); `group` is a group's `name` or `null` (`null` only in a layout written before step 11); an entry for the ungrouped group is `{"name": "misc", "path": [], "color": {"r": 142, "g": 142, "b": 147}}`, present only when an ungrouped tab exists, and `path` is `[]` because that is what "ungrouped" means in the document; its tabs have `"group": "misc"`; `profile` is the profile's `Name` exactly as written.

`path` (added 2026-12-09; additive): the `RUNPATH` of the profiles' `Command` (above), when there is one; a non-empty string. The script runs the refresh with it as `PATH` and as `TIDEPOOL_PATH`, so a refresh from the key finds what the terminal run found. `tidepool iterm` records `TIDEPOOL_PATH` when it is set and not empty, else `PATH`: by the time it runs, `PATH` may have gained a launcher's folders (pyenv's `python3` puts its own first), and recording that would let `PATH` grow with every refresh. Found on Dan's Mac, 2026-12-09: a refresh from the key by the script loaded before the update recorded iTerm2's bare `PATH`.

`parent_profile` and `start_argv` (added with step 10; additive, `layout_version` stays 1), written after `path` and before `refresh_argv`, which stays the last key. `parent_profile`: a non-empty string, the `[iterm]` `parent_profile` (3.2), present only when it is configured; the new-session tab (below) is built on it. `start_argv`: a non-empty list of non-empty strings, the `tidepool` command the profiles use, then `start`, then `--config=PATH` when `refresh_argv` has one. It is absent from layouts written before step 10, and `tidepool_new()` then fails with "run `tidepool iterm` once in a terminal first". The script refuses a present `start_argv` that is not such a list, or a present `parent_profile` that is not a non-empty string.

Step 14 (additive, `layout_version` stays 1): each tab gains `title`, the tab title **without** the activity suffix and without ` (attached)` (escaped as `Custom Tab Title` is), and `profile` is the profile's `Name` exactly as written (so it includes the suffix). The layout gains `activity_poll` (integer: the `[iterm]` `activity_poll`, 3.2; `0` is written and means off) and `activity_argv` (a non-empty list of strings: `tidepool list --json [--config=PATH]`, built like `start_argv`), in that order after `start_argv` and before `refresh_argv`. The script refuses a `title` that is not a non-empty string, an `activity_poll` that is not 0 or 5 to 3600, and an `activity_argv` that is not a list of strings; all three are optional, so older layouts load.

`refresh_argv` (added with step 07; additive, so `layout_version` stays 1): a non-empty list of strings, the command the iTerm2 script runs to refresh (below). `tidepool iterm` writes it as the last key; it is absent from layouts written before step 07, and a consumer that meets such a layout treats the refresh command as unknown. It is the `tidepool` command the profiles use (`--tidepool-command`, else the default above), then `iterm`, then, in this order and only when they applied to the run that wrote it: `--config=PATH` (as for profiles: given by `--config` or `TIDEPOOL_CONFIG`, made absolute), `--display-name=MODE` (given on the command line), `--profiles-dir=DIR`, `--state-dir=DIR` (each given on the command line, made absolute) and `--tidepool-command=CMD` (given on the command line, as written). So a refresh repeats the run that wrote the layout. The script runs it without a shell.

**The iTerm2 script** (`tidepool_tabs.py` in iTerm2's `Scripts/AutoLaunch` folder since step 07, copied there by the installer since step 08, 3.6; see *Refresh* below). Applying the layout means: read `$HOME/Library/Application Support/tidepool/iterm-layout.json`, refuse a `layout_version` other than 1, and (operator, 2026-12-08):

1. Get the App object first (the spike found Window and Tab calls fail without it).
2. A tab is tidepool's when one of its sessions' profile GUID (`original_guid`, else `guid`) starts with `guid_prefix`. The **tidepool window** is the window with the most such tabs (the first in iTerm2's order on a tie). If there is none, a new window is opened with the first tab's profile; if the layout has no tabs either, nothing is opened.
3. **New sessions** (a layout GUID with no tab in any window) get a tab in the tidepool window, in layout order. A session whose tab is in another window is not opened again.
4. **Regroup** the tidepool window's tabs that are in the layout: for each layout group in order, its tabs join the window's tab group of that name, which is created (with the layout's colour) if the window has none. A tab whose layout group is `null` (a layout written before step 11) is taken out of any group. The decision is the pure function `plan_regroup(layout, current, existing)`, which returns the `create`, `add` and `remove` actions in the order they are carried out; `apply_layout` builds its two dicts from the window and carries the plan out. A group's colour and name are set only when the script creates it; the operator's changes to them, and groups nested by hand (D25), are left alone.
5. **Existing tabs are not reopened, closed, reconnected or reordered** (the activity poll below changes titles only) beyond what joining a group does. A tab whose session has ended, or whose profile was removed because its session ended, is left alone: if it is attached, `tidepool attach` reports the session gone (exit 4) and the operator closes it. The one exception is a tab that the same press's quick phase opened for a session no longer in the layout; the refresh closes it (see *Refresh*).

Tabs are created by profile GUID where the `iterm2` module and iTerm2 support it, and by profile name otherwise; a name shared with another iTerm2 profile can then open the wrong profile. The tab title comes from the profile's custom tab title (above; open question 9).

**Activity poll** (step 14, D31). The script also keeps a poll loop, started after the ready lines (not when registering `tidepool_refresh()` failed). A profile's `Custom Tab Title` is applied only when a tab opens (`PseudoTerminal.m`), so a refresh does not change an open tab's title; only the poll does, with `Tab.async_set_title` (the same title override), and it writes no profile and opens, closes, moves or regroups no tab. The loop sleeps `POLL_FIRST_DELAY` (30 s) first, then each round reads the layout's `activity_poll` and, when it is positive, runs a poll when `activity_poll` seconds have passed since the previous poll *started* (a poll that overruns is followed `POLL_MIN_GAP`, 1 s, after it ends); it never sleeps more than `POLL_RECHECK` (30 s) at a time, so a changed `activity_poll` takes effect within 30 s. A poll: skips when another poll runs, when the layout lacks the keys or `activity_poll` is `0`, when a refresh runs (checked before the command, after it, and under `window_lock()`), or when no tab is a tidepool tab. Otherwise it runs `activity_argv` (no shell, stdin `/dev/null`, working folder `$HOME`, the refresh's environment, killed after 330 s), reads `schema_version`, `sessions[].host`, `.sandbox` and `.activity.summary` from its output, and sets the title of each tidepool tab whose title differs from the one the script last set (`base + " · " + state`, or `base` when unknown). The first poll that sees a tab sets its title once, since the script cannot know what an untouched tab shows. A failed poll (exit status other than 0 or 1, no output it understands, a timeout) makes every state unknown, so every suffix the script set is removed. Console lines: `tidepool: activity: polling every N seconds while the tidepool window is open` (when the interval is first seen or changes), `tidepool: activity: polling is off ([iterm] activity_poll = 0)`, `tidepool: activity: updated N tab title(s)`, and `tidepool: activity poll failed: MESSAGE` (only when the message differs from the last one). No alert.

**Refresh** (step 07, D21). The script is a long-running iTerm2 script (`iterm2.run_forever`), started by iTerm2 from `Scripts/AutoLaunch` (or once from the Scripts menu). On start it only registers the script function `tidepool_refresh()` (`@iterm2.RPC`, no arguments) and prints `tidepool: ready; bind a key to the script function tidepool_refresh()`; it opens and changes nothing. The operator binds a key to it by hand: Settings > Keys > Key Bindings > `+`, action *Invoke Script Function*, function call `tidepool_refresh()` (iTerm2 stores key bindings in its own preferences, in a format it does not document, so tidepool does not write them). Each invocation:

0. **Quick phase** (step 13; the key binding only, not the new-session refresh). Reads the layout the last refresh wrote; a missing or unreadable layout skips the phase (the refresh then fails as below). If the tidepool window exists, brings iTerm2 and that window to the front (`App.async_activate`, `Window.async_activate`) and opens nothing. If there is none, asks iTerm2 once which profiles are loaded (no waiting), opens the window with tabs for those layout entries, makes the tab groups as in applying the layout, brings the window to the front, and prints `tidepool: opened N tab(s) from the last layout`. A failure prints `tidepool: could not bring up the window: E` and the refresh goes on. A lock serialises quick phases and the apply below, so two presses never open two windows.
1. If a refresh started by this script is still running, prints `tidepool: a refresh is already running; this one is skipped` and does nothing else (the quick phase has already run). Otherwise it starts the refresh in the background and returns at once (iTerm2 stops waiting for a script function after 5 seconds by default).
2. Reads `refresh_argv` from the current layout. A missing or unreadable layout, or one without `refresh_argv`, fails the refresh: run `tidepool iterm` once in a terminal first.
3. Runs `refresh_argv` with no shell, stdin from `/dev/null`, the working folder `$HOME`, and the script's environment less `PYTHONHOME` and `PYTHONPATH`, with `PATH` and `TIDEPOOL_PATH` set to the layout's `path` when it has one (and `TIDEPOOL_PATH` removed when it has not); prints each line of its output to the script console. It is killed if it has not finished after 600 seconds, which fails the refresh.
4. Exit `0` or `1` (`1`: some host did not answer; its profiles are kept, as above): goes on. Any other status, or a failure to start it, fails the refresh.
5. Re-reads the layout, then waits up to 10 seconds, asking iTerm2 every quarter second (`PartialProfile.async_query`), until iTerm2 has loaded a profile for every layout tab; it goes on regardless when the time is up, saying how many are missing.
6. Applies the layout (steps 1–5 above) and prints the same summary line as applying it once. If this apply opened the window, brings it to the front. Last, closes the tabs that this press's quick phase opened for sessions that are not in the new layout (forced, errors ignored) and prints `tidepool: closed N tab(s) for sessions that have ended`; nothing is closed after a failed refresh, and no other tab is ever closed (this is the one exception to "existing tabs are never closed" in applying the layout).

A failed refresh prints `tidepool: refresh failed: MESSAGE` to the console and shows an iTerm2 alert titled `tidepool refresh failed` with the message (for a non-zero exit, the status and the last 10 lines of its error output). Hosts that did not answer are not a failure and show no alert.

**New session** (step 10, D28). The script also registers `tidepool_new()` (`@iterm2.RPC`, no arguments) after `tidepool_refresh()`, and after its ready line prints `tidepool: bind a key to the script function tidepool_new() to start a session`. If registering it fails, the script prints `tidepool: could not register tidepool_new(): E` and goes on with the refresh. Each invocation returns at once and runs in the background; several may run together, each with its own tab:

1. Reads `start_argv` from the layout (a layout without it fails: see above) and chooses an exit-status file `start-RANDOM.exit` in the layout's folder.
2. Opens a tab in the tidepool window (a new window if there is none), built on the layout's `parent_profile` (the default profile if it is absent, or if iTerm2 will not use it, which the console says), with customizations: `Custom Command` `Yes`; `Command` `[/usr/bin/env PATH=RUNPATH] /bin/sh -c 'START_ARGV; echo $? > FILE'` (iTerm2 runs the words directly with no shell, found in `PTYSession.m` `computeArgvForCommand:`, so the status needs an explicit `sh -c`; quoted and escaped as in the profiles' `Command`, and refused if it would hold a control character or `$$`); `Close Sessions On End` `false`, because the operator's default profile may close the tab when its program ends (`PTYSession.m` `brokenPipeWithError:`, `KEY_SESSION_END_ACTION`); and the tab title `tidepool: new session`. The API calls are `Window.async_create_tab(profile=..., profile_customizations=...)` and `iterm2.LocalWriteOnlyProfile` (iTerm2 Python API 0.26, read 2026-12-09).
3. Subscribes to session terminations (`iterm2.SessionTerminationMonitor`) **before** creating the tab, so a start that ends at once is not missed, and waits for the termination of that tab's session id, ignoring others. There is no time limit: a first start may build images for many minutes.
4. Reads and removes the status file. `0` closes the tab (`Session.async_close`, forced), waits for a refresh still running, and runs a fresh one, so the new session gets its own tab in its group; the console says `tidepool: new session: started; closing its tab and refreshing`. Any other status, or no status written (the file missing, unreadable or not a number from 0 to 255), leaves the tab open with its output, and the console says why (`tidepool start exited with status N; its tab is left open`, or the reason the status is missing).
5. A failure before the tab exists (no `start_argv`, an unusable command, no tab could be opened) prints `tidepool: new session failed: MESSAGE` and shows an iTerm2 alert titled `tidepool new session failed`.

**One refresh at a time.** `tidepool iterm`, however it is started, holds an exclusive lock (`fcntl.flock`) on the file `STATE.lock` beside the state folder (default `$HOME/Library/Application Support/tidepool.lock`: outside the state folder so a run that fails before writing leaves that folder untouched, and outside iTerm2's folders) from after its options and configuration are checked until it has written its files. A second run that finds the lock held prints `tidepool: iterm: another refresh is running; waiting for it to finish` on stderr once, waits, then does a full refresh of its own. The lock is released when the process ends, however it ends; the file is never removed. Ctrl-C while waiting exits 130.

### 3.6 The installer (`install.sh`) and `tidepool --version`

Written with step 08, 2026-12-08 (D17). `install.sh`, at the repository's root, installs tidepool for the user running it on the Mac tidepool runs on. Nothing is installed on the hosts.

```sh
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash
```

The URL serves `install.sh` from `main`, and the installer downloads `main` too, so the one-liner installs what the operator last promoted from `build` to `main`.

**Settings** are environment variables only (the script takes no arguments, so `curl ... | VAR=value bash` works); each is optional:

| Variable | Default | Meaning |
|---|---|---|
| `TIDEPOOL_INSTALL_DIR` | `$HOME/.local/bin` | Folder for the `tidepool` command; an absolute path. |
| `TIDEPOOL_PYTHON` | `python3` | The interpreter tidepool runs with: a command name (looked up on `PATH`) or a path. It must be Python 3.9 or later. |
| `TIDEPOOL_REF` | `main` | The branch, tag or commit of `rappdw/tidepool` to download, from `https://github.com/rappdw/tidepool/archive/REF.tar.gz`. |
| `TIDEPOOL_LOCAL_INSTALL` | unset | A folder holding a tidepool source tree (a clone); install from it and download nothing. Not allowed together with `TIDEPOOL_REF`. |

The names are prefixed so a setting meant for sandy's installer (`INSTALL_DIR`, `LOCAL_INSTALL`) never redirects tidepool's.

**What it writes**, and nothing else (apart from a temporary folder under `${TMPDIR:-/tmp}`, removed when it ends):

| Path | What |
|---|---|
| `$TIDEPOOL_INSTALL_DIR/tidepool` | The command: a `/bin/sh` launcher whose second line marks it as tidepool's. It runs `PYTHON -I -c '...' LIB "$@"`, where `PYTHON` is the interpreter's absolute path as found at install time (not its resolved real path, so a Homebrew or Command Line Tools update does not break it) and `LIB` is the folder below. `-I` keeps `PYTHONPATH`, user site-packages and the current folder out, so a checkout in the current folder never shadows the installed copy. |
| `$HOME/.local/share/tidepool/lib/tidepool/` | The `tidepool` package, copied from the source without `__pycache__`, replaced as a whole on every install (a file removed upstream disappears). It also holds `_build` when the installed commit is not the release (`tidepool --version`, below). |
| `$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py` | A byte-for-byte copy of `tidepool/iterm_tabs.py` (3.5), only when `$HOME/Library/Application Support/iTerm2` already exists. Otherwise it is skipped with a message: run the installer again after starting iTerm2 once. |

It never creates, changes or removes `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf` (there is no option to ask it to): it says whether the file exists and, if not, that the hosts go there. It never edits shell start-up files: when `$TIDEPOOL_INSTALL_DIR` is not on `PATH` it prints the line to add. It never removes the step 06 copy of the script (`Scripts/tidepool_tabs.py`); it warns about it.

**Order.** Every check comes before the first write: arguments, `HOME`, the settings, the interpreter (found, runs, reports 3.9 or later), the target `tidepool` (absent, or a launcher this installer wrote: anything else, a symbolic link included, is refused), then the source (downloaded with `curl -fsSL` and unpacked with `tar` into the temporary folder, or the local folder), which must hold `tidepool/cli.py`, `tidepool/__init__.py` and `tidepool/iterm_tabs.py`. The package is staged in the temporary folder and must answer `--version` under the chosen interpreter before anything installed is replaced. The installed commit is then recorded in the staged package (`tidepool --version` below); a failure leaves an earlier installation as it was. Then the package folder is swapped in, the launcher written (temporary file and rename), the iTerm2 script copied (the same way, only when it differs), and the installed command run once with `--version`.

**Update.** Running the installer again replaces the package and the launcher in place and reports `updated` instead of `installed`; the iTerm2 script is reported as up to date, or as updated with a reminder to restart it (iTerm2 does not restart a running script).

**Safe to pipe.** The script's top level holds only comments, function definitions and, as its last line, the call of its main function, so a download cut short runs nothing.

**Needs** only what a stock Mac has: `/bin/bash` 3.2 (no bash 4 features), `curl`, `tar`, `gzip`, `mktemp`, `mkdir`, `cp`, `mv`, `rm`, `chmod`, `cmp`, `find`, `sed`, `cat` (to pass the interpreter's own error text through), and `python3` 3.9 or later (the Command Line Tools' `/usr/bin/python3`, D12).

**Exit status.** `0` installed or updated; `1` it stopped (the message says why); `2` it was given arguments.

**`tidepool --version`** prints `tidepool VERSION` (VERSION is `tidepool.__version__`, `MAJOR.MINOR.PATCH`) on stdout and exits 0. When the installed code is not the release (added 2026-12-11 at Dan's request), it prints `tidepool VERSION+COMMIT` instead, where COMMIT is the first 7 hex digits of the installed commit, followed by `.dirty` for a local install with uncommitted changes. For example, `tidepool 0.10.0+dbcd20c` is a `main` or `build` past 0.10.0.

**How the installer knows the commit.** After the staged package answers `--version`, the installer (`find_build`) works out the commit and, when it should be shown, writes it to `tidepool/_build` in the package (mode 644). `--version` reads that file and ignores it unless it matches `[0-9a-f]{7,40}(\.dirty)?`. A source tree, such as a clone run with `python3 -m tidepool`, has no such file and shows the plain version.
- **A download.** The commit is the `comment` of the archive's pax global header, which `git archive`, and so GitHub's archive, writes. It is read with the chosen Python's `tarfile`.
  - If `TIDEPOOL_REF` is the release tag `vVERSION`, nothing is recorded, and nothing more is fetched.
  - Otherwise the installer asks GitHub which commit `vVERSION` is: `curl -fsS --max-time 10 -H 'Accept: application/vnd.github.sha' https://api.github.com/repos/rappdw/tidepool/commits/vVERSION`. The same commit records nothing. A different commit, or a failed lookup, records the commit.
  - An archive without a valid 40-hex comment records nothing.
- **A local install.** Only when `git` is on `PATH` and the folder is the top of a git work tree. COMMIT is `HEAD`, recorded unless it is the commit of the tag `vVERSION` with no uncommitted changes to tracked files. Untracked files don't count.

**Removing tidepool** is deleting the three paths above (and, if wanted, the state folder and profiles file of 3.5).

### 3.7 `tidepool open`

`tidepool open [--config PATH] [--print] -- HOST WORKSPACE TEXT` opens, in VS Code, a path clicked in the tab of the session at `HOST` and `WORKSPACE` (D8, D23), or a clicked URL in the browser. iTerm2 runs it (3.5, `Semantic History`); it can be run by hand to see what a click would do.

- **URLs:** iTerm2 tries Semantic History's `raw command` before its own URL handling (`iTermURLActionFactory.m`: the any-string phase comes before the URL-like phase, read 2026-12-09), so a clicked URL reaches `tidepool open` too. After the clean-up below, TEXT that is an `http://` or `https://` URL with no white space is opened with `/usr/bin/open URL`, macOS's default browser, whatever the host. Other schemes are not opened. (A link the program marked as a hyperlink, OSC 8, is opened by iTerm2 before Semantic History and never reaches tidepool.)
- **TEXT** is what iTerm2 took as the clicked word (its smart selection match). Surrounding quotes, backticks and brackets (`"'`([{<`) and trailing `.,;:!?` are removed, repeatedly. A `:LINE` or `:LINE:COLUMN` suffix is kept as the position. What is left is a path if it has a `/`, or a `.` after its first character, and no `://`; otherwise (`the`, a URL, a control character) nothing is opened and the exit status is 1.
- **The path** is taken relative to `WORKSPACE` unless it is absolute, then normalised (`..` resolved). An agent's paths are relative to the workspace, and the container sees the workspace at the same path as the host (sandy mounts it there). A path relative to a folder the agent has moved into opens the wrong file or none. `~/` is expanded only for the local host; on a remote host it is refused, since its home is not known here.
- **Documents** (added 2026-12-09, at Dan's request): on the local host, after checking the file exists (exit 1 if not), a path whose extension (any case) is a Word, PowerPoint or Excel one (`.doc`, `.docx`, `.docm`, `.dot`, `.dotx`, `.dotm`, `.rtf`, `.ppt`, `.pptx`, `.pptm`, `.pps`, `.ppsx`, `.pot`, `.potx`, `.xls`, `.xlsx`, `.xlsm`, `.xlsb`, `.xlt`, `.xltx`), or `.pdf`, `.pages`, `.numbers`, `.key`, `.odt`, `.ods`, `.odp`, or `.html`, `.htm` (added 2026-12-10, at Dan's request: a page opens in the browser), is opened with `/usr/bin/open PATH`, the app macOS uses for that type; the position is ignored, and `code` is not needed. Every other file goes to VS Code. A document on a remote host also goes to VS Code, since the file is not on the Mac.
- **VS Code:** `code -g PATH[:LINE[:COLUMN]]` for the local host, after checking the file exists (exit 1 if not); for a remote host `code --remote ssh-remote+HOST -g PATH[:LINE[:COLUMN]]`, which uses the same SSH alias, so VS Code's Remote-SSH reads the same `~/.ssh/config`. The file is not checked on a remote host. `code` is looked up on `PATH` (the profile carries `RUNPATH`), then at `/usr/local/bin/code`, `/opt/homebrew/bin/code` and inside `/Applications/Visual Studio Code.app`; if none is there, exit 1 with how to install it. `--print` prints the command instead of running it.
- Exit status: `code`'s, or 1 as above, or 2 for a configuration error, an unknown host or a relative `WORKSPACE`. Messages go to stderr, which iTerm2 does not show: on a failed click it shows only an alert with the command.
- **Failure notification** (added 2026-12-10, at Dan's request): when `tidepool open` fails (exit status not 0: any message above, `cannot run` the opener, or the opener exiting non-zero, `open: NAME exited with status N`), and it was not given `--print` and its stderr is not a terminal (so a click, not a run by hand), it also shows the message as a macOS notification titled `tidepool open failed`: `osascript -e 'on run argv' -e 'display notification (item 1 of argv) with title "tidepool open failed"' -e 'end run' MESSAGE`. The message is the script's argument, never part of the script, so nothing in it needs quoting; control characters become spaces and it is cut to 240 characters. `osascript` is looked up on `PATH` only (the profile's `RUNPATH`, or iTerm2's system `PATH`; both hold `/usr/bin`); if it is not there, as on Linux, nothing is shown. The notification is best effort: its own failure, or 10 seconds without finishing, is ignored and does not change the exit status.

### 3.8 `tidepool start`

Written with step 10, 2026-12-09 (D27, D28, `docs/SANDY-CONTRACTS.md` section 2a). `tidepool/start.py` asks and runs; `tidepool/confedit.py` places a workspace in a group.

```
tidepool start [--config PATH] [--group GROUP | --no-group] [--] [HOST [WORKSPACE]]
```

**Arguments, in order, before anything runs.** The configuration must load (else exit 2). `--group` must name a configured group. `HOST` must be a configured alias. `WORKSPACE` must be absolute, with no control character and no `.` or `..` part (the pattern added for a group must match the path sandy reports, and a path with `..` would not); it is then normalised (trailing and repeated `/` dropped), and the normalised path is what sandy receives and what the configuration gets. "A terminal" means standard input is a terminal. Without one, a missing `HOST` or `WORKSPACE` is exit 2 with nothing written to standard output; a missing group choice means the match rules. With one, tidepool asks for what is missing: the host, the workspace (from a list, below), then the group (last, because its first item shows the group the rules give for that workspace). Prompts are read one byte at a time up to the newline, never past it, so what you type ahead stays in the terminal for sandy's own prompt. A chosen group is checked by `plan_placement` (below) and, when it is `earlier` or `glob`, refused before sandy runs: exit 2 with `--group`, asked again at the prompt. (Operator, 2026-12-10: a group that cannot take the workspace is refused before the start, because in iTerm2 the tab closes on success and a message printed afterwards would never be seen.)

**The workspace list.** Written with step 12, 2026-12-10. It is shown only when tidepool asks for the workspace: a terminal and no `WORKSPACE`. Without a terminal, or with a `WORKSPACE`, the host is not asked anything. tidepool prints `Asking A for its workspaces...` and then runs `gather` for that one host (the same `sandy --print-state light` as `list`, over `ssh -n -T -o BatchMode=yes` or directly for the local host, with `config.timeout`). It lists each `sandboxes[]` entry that has no `problem`, has `workspace_exists: true` and a `workspace_path` that passes the workspace rules above. The raw path is checked before it is normalised, so a relative path or one with a `..` part is never offered; entries with the same normalised path are one item, with the newest `last_used_at`. The order is newest `last_used_at` first (an unknown time last), ties by path. Each line is the number, the path, the last-use time in local time (D15, `unknown` when absent or unreadable) and `running` when `running_containers[]` has a daemon session for that path. When `docker_reachable` is `false` running is unknown, so nothing is marked and a line says so; it is not shown as "not running". A foreground container does not count. The answers are a number, `0` (the path prompt of before), or an absolute path typed straight in (checked by the same rules; a refused one is asked again). An empty answer or a number out of range is asked again, and there is no default, so Enter alone starts nothing. If the host does not answer, or knows no existing workspace, tidepool says so and asks for the path as before. Choosing a running workspace is allowed; tidepool notes that the start leaves that session as it is (SANDY-CONTRACTS 2a: a second `--start` of a running session is a no-op). These messages go to stdout with the prompts. Ctrl-C while the host is asked is the usual `tidepool: interrupted`, exit 130.

**Running.** `ssh -t -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=15 ALIAS '~/.local/bin/sandy --start --workspace WS'` (WS quoted for the remote shell; the sandy path as configured), or sandy directly for the local host. The terminal is inherited, so sandy's output and prompts reach it untouched and tidepool reads none of it; Ctrl-C reaches the child, and tidepool waits for its real status. tidepool prints `tidepool: A: starting W; sandy's output follows` before and one line after. Only the exit codes `0`, `1`, `6`, `7`, `8` and `9` of `--start` are used (SANDY-CONTRACTS 2a), plus ssh's `255` and `127`.

| Status | Line (stderr) |
|---|---|
| `0` | `started W; the session is ready to attach` |
| `1` | `sandy could not start W (exit 1); see its message above: check that the folder exists on A and that Docker is running there` |
| `6` | `sandy refused to start W (exit 6) and left nothing running; its message above names the cause, ...` |
| `7` | `the session for W is crash-looping (exit 7); see sandy's message above` |
| `8` | `sandy timed out starting W (exit 8); the session may still be running: check with tidepool list before starting it again` |
| `9` | `the named Claude session for W did not come up (exit 9); its container is left running: attach to it to see why` |
| `255`, remote | `ssh could not connect or authenticate (exit 255); check that ssh A works in a terminal` |
| `127`, remote | `ssh exited with status 127: is sandy at SANDY on A? (set sandy = PATH in [host A])` |
| `-N` | `ssh (sandy, for the local host) was killed by signal N; anything already started on A keeps running, and starting again is safe` |
| other | `the start exited with status RC; see the message above` |

**Exit status.** sandy's status (ssh's 255 for a failed connection) once a start has run; `128 + N` if the child died on signal N; `2` for a usage or configuration error, an unknown host or group, an unusable workspace, a missing host or workspace without a terminal, or a group that cannot take the workspace (nothing started in any of these); `127` when ssh, or the local sandy, cannot be run; `130` when cancelled at a prompt (end of input or Ctrl-C), or by Ctrl-C while the host is asked for its workspaces, nothing started. A workspace that does not exist is refused by sandy itself (`--start` exit 1, contract 2a); tidepool neither checks nor creates it.

**Placing the workspace in a group.** After exit 0 only, and only for a chosen group (the rules and "none" write nothing; tidepool prints which group the rules give). The configuration is read again, since it may have changed during a long build. `plan_placement` finds the first group whose patterns match the workspace (the matcher of 3.4): an earlier group than the chosen one means `earlier` (written nothing; the message names both groups); the chosen group itself means `already` (nothing to add); otherwise a path with `*`, `?` or `[` means `glob` (a pattern would read them as wildcards), and any other means `add`. `add` is one new line:

- the group has a `match`: directly after its last line (the key line or its last continuation line; blank and comment lines after it are not part of the value), indented like that continuation line, or, if only the key line exists, by the key line's indentation plus eight spaces;
- the group has none: `match = PATH` directly under its `[group]` line;
- the pattern is the normalised path with every white-space character written `?` (a `match` value is split on white space).

The rest of the file is the same bytes (line endings, comments, order), except that a final newline is added first if the file had none. The edit is checked before it is written: both texts are parsed with tidepool's own parser, and it is refused unless the only difference is the pattern appended to that group and the matcher then puts the workspace in it. The file is locked (`flock` on the file itself; no lock file, since D20 allows tidepool only this one path under sandy's home), re-read under the lock, and replaced by a rename of a temporary file in its folder, keeping its mode; a symbolic link is followed and stays a link. A failure prints `C not changed` and the start still exits `0`.

**Known limits.** A workspace that sandy reaches through a symbolic link (on a Mac, `/tmp` is `/private/tmp`) is reported by sandy at its resolved path, so the added pattern does not match it; the Mac check S6 shows this. Fixing it would need sandy to report the resolved path at `--start` (D2), which is not planned.

### 3.9 `tidepool groups`

Written with step 11, 2026-12-10 (D29, D30). `survey.py` and `suggest.py` are pure; `assist.py` asks and writes; `confedit.py` holds the text edit and its checks.

```
tidepool groups (--suggest | --assist) [--config PATH]
```

**The survey** (`survey.py`). `gather` runs as for `list`. Every `sandboxes[]` entry of every host that answered is read, running or not, including those of a host with `docker_reachable: false` (the contract does not say `sandboxes[]` is then empty). An entry is kept when `workspace_exists` is `true` and `workspace_path` is not `null`; `false`, `null` (a legacy sandbox) and a `null` path are skipped silently. Paths are normalised (3.4) and each distinct path is one workspace, with the hosts that have it (config order) and the newest `last_used_at` (UTC). `printstate.py` records every entry as a `Sandbox` with a `problem` instead of raising, so an unused entry with a badly typed field never turns a host into an error (step 01 stays true); the survey leaves that sandbox out and warns. `HostState.sandboxes` is excluded from equality.

**The engine** (`suggest.py`). The candidates are the surveyed paths no configured group matches (a path with a control character is `unplaceable`). Clusters come from the path alone.

1. *Folder clusters.* The key is the last two parent folders below the home folder (`/home/NAME`, `/Users/NAME` or `/root`), so `/home/user/dev/forge/api` has key `dev/forge`. A key is used when it has no white space or `*?[`, is not *flat* (more than half of all surveyed paths share it), and its candidates have at least two **distinct basenames** (the same project on two hosts is one workspace). Pattern `*/KEY/*`.
2. *Stem clusters*, among the rest: the leading run of letters and digits of the basename, at least three long (`sandy-ui` gives `sandy`), shared by at least two distinct basenames. One pattern per distinct basename (a basename that cannot be written as a pattern, or that starts with `#` or `;` which configparser would drop on a continuation line, gets exact paths).
3. *The literal check.* A pattern is kept only if every surveyed path it matches (by the matcher of 3.4) is one of its cluster's workspaces, grouped paths included, and in particular deeper paths, since `*` matches `/`. Otherwise it is replaced by the exact paths of its members, with a note (`PATTERN would also catch PATH[ (in group G)][ and K more], so exact paths are used`). A path containing `*?[` cannot be named by any pattern and is dropped as unplaceable. A final check confirms the cluster's rule is the first to match each member.
4. *Names.* The last folder part, or the stem, cleaned to `[A-Za-z0-9_.+-]`, at most 64 characters, made unique against configured groups (and their ancestors), `ungrouped_group` and earlier proposals (`NAME-2`, `NAME-3`).

Folder clusters come first, sorted by pattern, then stem clusters, sorted by stem.

**`--suggest`** prints, on stdout only, comment lines (counts, what is not surveyed, one `# NAME: ...` block per cluster with its notes and members, then `# left ungrouped ...`) and each cluster as `[group NAME]` with `match = ...` (continuation lines indented eight spaces), ready to append to the file. Failed hosts and survey warnings go to stderr. Exit 0, 1 (a host did not answer; the proposal is still printed) or 2 (configuration error).

**`--assist`** needs a terminal on standard input (else exit 2, nothing gathered). It walks the clusters in order: accept, rename (a valid name that is neither taken nor `ungrouped_group`), split (the chosen workspaces become a new `NAME-2` cluster, shown next; patterns of both are recomputed, so a folder pattern usually falls back to exact paths), merge into a configured group (its patterns are added to that group in place after a final check) or skip. It then shows the change as a unified diff and asks `Write this to C? [y/N]`. End of input at any prompt is exit 130, nothing written.

**The write** (`confedit.write_change`). The config is read once at the start and the walk is planned from those bytes. At the write: lock the file (as 3.8), read it again, and refuse if the bytes differ from those the walk was planned from (the assistant never re-plans silently). Build the new text with `apply_change`: the `new=False` edits first (`add_match_line`, successive patterns of one group stacking), then new sections appended at the end with the file's own line terminator. `change_problem` then parses both texts with tidepool's parser and refuses unless: nothing else in the configuration changed, old groups are a prefix of the new ones, each old group's patterns are its old ones plus exactly those added, the new groups are exactly the accepted ones, every accepted workspace matches its group, and no other surveyed path changes group. The previous text is written to `PATH.bak` first (beside the path given, not beside a link's target; mode kept; an older `.bak` is replaced), and the config only if that succeeded, atomically, a link staying a link. The file is then loaded again and every accepted workspace is checked; on failure the previous text is restored. Exit 0 (written, declined, or nothing to do) or 1 (the write failed or was refused).

**Known limits.** Clusters come from paths only (no git or remote hints; a generic sandy field for that is a later proposal under D2). Merge offers only groups configured in the file, not ones accepted earlier in the same walk. In an existing iTerm2 window a tab group created after `misc` is not moved before it: the script never reorders tabs (Mac check G3).

## 4. Known limits

- **The build machine has no real hosts.** Development happens inside a sandy sandbox, where SSH to Dan's hosts, iTerm2, and running `tmux`, `docker` or `sandy --start|--stop|--attach` are unavailable or unsafe. Everything is tested against recorded `--print-state` fixtures and fake `ssh` executables. Anything needing a real host or iTerm2 is a check Dan runs on his Mac, with the exact command and the expected result. Those checks are gathered in `docs/MAC-CHECKS.md` (step 09), each with an ID, the earlier plan it comes from, the command and what to expect.
- **Python 3.9 compatibility is proved in CI, not locally.** The sandbox has a newer Python; the gate parses every source file with `ast.parse(..., feature_version=(3, 9))` as a best-effort local guard.
- **The last attach wins.** Opening a session in tidepool displaces any other attached client. This is sandy's behaviour; tidepool documents it.
- **Fixtures come from sandy's spec until Dan supplies real output.** They must be compared with a real `sandy --print-state light` from one of his hosts, with real hostnames, users and paths replaced.

## 5. Open questions

1. ~~Language.~~ Settled as D12.
2. ~~Hosts config.~~ Location settled as D20; the local Mac settled as D27 (sandy run directly, no SSH).
3. **Refresh.** A key binding exists (D21). **Settled by the operator on 2026-12-08** (step 06; behaviour in 3.5):
   - *Ended sessions:* on refresh the profile is removed from the profiles file. An open tab is left alone; if it is attached, `tidepool attach` already reports "gone" (exit 4) when sandy says so, and the operator closes it. (iTerm2's documentation does not say what happens to an open tab whose dynamic profile disappears; the spike saw it stay open with its colour.)
   - *Window:* refresh reuses the window tidepool opened: find it, add tabs for new sessions, regroup, and leave existing tabs and their connections untouched. A new window is opened only if none is found.
   - *Failed hosts:* a host that fails during a refresh keeps its profiles from the last good refresh; only hosts that answered are updated.

   How the binding runs a refresh: settled with step 07 (2026-12-08): a key bound by hand to *Invoke Script Function* `tidepool_refresh()`, registered by the iTerm2 script running from `Scripts/AutoLaunch` (3.5, *Refresh*). No launchd timer (operator, 2026-12-08): the key covers D21; revisit only if the operator adds a step.
4. ~~Live status.~~ Settled as D22. Sandy tracks it as `rappdw/sandy#503` (accepted in principle, not yet scheduled; field names not final). tidepool's need is recorded there (2026-12-09 comment: the state must be cheap enough for `light` polling, sit on `running_containers[]` keyed by `sandbox`, and say unknown rather than keep a stale value). Built in step 14 against rappdw/sandy#685 (shape fixed for sandy 2.14.0, not yet released); detected by presence, not by sandy's version, so nothing shows until sandy publishes it. `tidepool list` shows the state and when it began, in local time (`waiting since 13:02`, with the date when it is not the document's day; D15), never a duration; D31's poll is a timer for activity only, and the refresh still has none. Background: with `SANDY_CLAUDE_ACTIVITY=1` (the default), sandy records each Claude session's turn state (`working`, `waiting` on a permission prompt, `idle`, `ended`) in `~/.claude/activity/activity-latest.json` inside the sandbox, and `SANDY_CODEX_ACTIVITY` does the same for Codex. That file is not a published contract, so tidepool does not read it.
5. ~~File windows.~~ Settled as D23: an operator test comes first; built ahead of it on 2026-12-09 (3.7). The path seen inside the container is the workspace path, because sandy mounts the workspace at the same path. The test is check F1 in `docs/MAC-CHECKS.md` (step 09). iTerm2's Semantic History runs its *Run command…* action only for a path that exists on the Mac; *Always run command…* runs for any clicked text (iTerm2's Profiles > Advanced documentation, read 2026-12-08), so the test uses the latter.
6. ~~Displacing other clients.~~ Settled as D24. Still open: whether `attach` itself warns (it would need a `--print-state` call before attaching, and after a network drop the count may still include tidepool's own dead client), or only `list` and the profile names do. Mac check A7 (`docs/MAC-CHECKS.md`) records whether a dead client lingers in the count after a drop.
7. ~~Which local time.~~ Settled as D15: the Mac's timezone.
8. ~~Where the hierarchy appears.~~ Settled as D25 and D26 from the spike in `spikes/d18-groups/` (results in its README).
9. ~~**Tab titles.**~~ Settled 2026-12-09: the profile sets `Use Custom Tab Title` and `Custom Tab Title` to `HOST:NAME` (3.5), a title override the shell and tmux cannot replace. Before, the shell and sandy's tmux replaced the profile name in the title, and setting the profile's Title components and turning off "Applications in terminal may change the title" did not help (2026-12-07). Dan asked for host and workspace in the title. Mac check T16 confirms it.
