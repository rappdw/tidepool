# tidepool: build plan

The plan `/step` runs. The design is `docs/DESIGN.md`; read it first, and the sandy contracts in `docs/SANDY-CONTRACTS.md`. Each step below is a brief: what must be true when the step is done. How to build it is the planner's job, written to `steps/NN-<slug>.md`.

## Status

| Step | Title | Depends on | Status |
|---|---|---|---|
| 01 | Parse one host's print-state | — | done |
| 02 | Merge hosts into the tidepool document | 01 | done |
| 03 | Config, gather over SSH, and `tidepool list` | 02 | done |
| 04 | Attach wrapper with retry loop | 01 | done |
| 05 | Groups and display names | 03 | done |
| 06 | iTerm2 front end: profiles and tab groups | 04, 05 | done |
| 07 | Refresh key binding | 06 | done |
| 08 | One-line installer | 03, 04, 06 | done |
| 09 | User docs and Mac check list | 07, 08 | done |
| 10 | Start a session (`tidepool start`) | 09 | done |
| 11 | Group assistant and the misc tab group | 10 | done |
| 12 | Workspace picker for `tidepool start` | 11 | done |
| 13 | Open the window first, refresh after | 12 | done |
| 14 | Agent activity on tabs | 13 | done |
| 15 | Cmd-click maps container paths to the host | 14 | done |
| 16 | Remote documents open as read-only copies | 15 | done |
| 17 | `tidepool upgrade` | 16 | done |
| 18 | Attach on tab select | 17 | done |
| 19 | Tabs stay open when a session ends | 18 | done |
| 20 | `tidepool restart` | 19 | done |
| 21 | Tabs reattach after `tidepool restart` | 20 | done |
| 22 | `tidepool restore` | 20 | todo |

Live status (D22, D31) is step 14. sandy has not published the field yet (rappdw/sandy#685); the step builds against its proposed shape, detected by presence.

Status is `todo`, `done` or `parked` (set when a step needs the operator; the operator sets it back to `todo`). A step inserted later takes a letter suffix (`07a`) so existing numbers never move. Only the operator adds a row.

## Loop settings

The loop's settings (integration branch, CI, gate, read-only paths and the rest) are in `STEP-LOOP.md`, read by the `step-loop` plugin's `/step-loop:step`. Its round cap is the plugin's: four failed verify rounds, then stop and ask.

## The count

The orchestrator appends one line to `COUNT.jsonl` in each step's commit:

    {"step": "01", "title": "<Title>", "rounds": 1, "verdicts": ["PASS"],
     "stops": [], "human_items": 0, "started": "<UTC time>", "finished": "<UTC time>",
     "tokens": {"planner": null, "implementer": null, "verifier": null}}

It is written on one line. `rounds` counts verify rounds. `stops` lists each stop with its reason. `human_items` counts what went to the operator. A token count the runtime does not report is `null`.

## Conventions for every step

- **The gate is `make check`** and it must pass with nothing loosened: no skipped, deleted or weakened test, and no existing test edited unless the brief names it.
- **Every acceptance criterion has a test that would fail if the behaviour were removed.** A test that only exercises a fake proves nothing.
- **Faked and real are stated.** Each step's plan says, for each criterion, whether its proof is against a fake or the real thing.
- **Stay inside the step.** Leave later steps' work alone even when it would be easy to do now.
- **Documentation moves with the code.** A step that changes what a user sees updates the document that describes it.
- **Python 3.9, standard library only.** No new dependency, runtime or development, without the operator.
- **No real host, SSH, `tmux`, `docker`, `sandy` or iTerm2 is touched**, by tests or by agents. They are faked with fixtures and fake executables on a test-local `PATH`. What only a real host can show becomes an item in the step's report for Dan to check on his Mac, with the exact command and the expected output.
- **No real names, hostnames, usernames, home paths, IPs or tokens** in any committed file, fixtures included.
- **Only sandy's published contracts** (`docs/SANDY-CONTRACTS.md`) are used. A need they do not cover stops the step and goes to the operator as a proposed generic sandy feature (D2), not worked around.
- **Configuration is `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`, INI, read with `configparser`** (D20). Tests point tidepool at a config in a temporary directory, never the real one.
- **Timestamps are stored and emitted in UTC; renderers convert them for display only** (D15).

---

## Step 01: Parse one host's print-state

**Goal.** A pure function turns the raw stdout bytes of one host's `sandy --print-state light` into either that host's attachable sessions or a precise error, without any I/O.

**Build.** The `tidepool` package skeleton (runnable as `python3 -m tidepool`, which for now prints usage), a parser module, and fixtures under `tests/fixtures/`.

**Research.** Read sandy's `SPEC_INTROSPECTION.md` at `https://github.com/rappdw/sandy` for the full `--print-state` example and the light mode's field list, and compare it with `docs/SANDY-CONTRACTS.md`. Record any difference. Fixtures are built from the spec until Dan supplies a real sample; say in the plan which fixtures are spec-derived.

**Acceptance.**
- Valid schema-4 output yields one session per `running_containers[]` entry with `daemon: true`, joined to its `sandboxes[]` entry for the workspace path; non-daemon containers are not sessions.
- Unknown fields are ignored; `null` values come through as unknown, not as defaults (for example `agents: null` is not `["claude"]`, `attached_clients: 0` is distinct from `null`).
- A `schema_version` other than 4 gives an error that names the version received and the version supported.
- Output that is not exactly one JSON document (a banner or an escape sequence before it, trailing text, empty output) gives a parse error carrying the first bytes received, printable-escaped and bounded in length; the parser never searches for JSON inside the noise.
- `docker_reachable: false` is reported as such, distinct from "no sessions running".
- A running daemon container whose sandbox has no `sandboxes[]` entry is reported, not dropped silently.

## Step 02: Merge hosts into the tidepool document

**Goal.** Per-host results (sessions or errors) merge into one versioned tidepool JSON document that every renderer reads.

**Build.** A merge module and a written description of the document's format (schema version 1) in `docs/DESIGN.md` section 3.

**Acceptance.**
- Sessions are keyed by (host alias, sandbox name); the same sandbox name on two hosts gives two distinct sessions.
- A failed host appears as a host entry with its error; the other hosts' sessions are all present.
- The document carries its own `schema_version` and a generation time in UTC ISO-8601 with a `Z` suffix.
- Output is deterministic for the same input apart from the generation time (stable ordering of hosts and sessions), proved by comparing against a golden file.
- `host_id` from sandy is carried as a label; the host's identity is the alias.

## Step 03: Config, gather over SSH, and `tidepool list`

**Goal.** `tidepool list` reads the hosts from `~/.sandy/tidepool.conf`, asks every host in parallel, and prints every session; `tidepool list --json` prints the merged document; a down host never stops the others.

**Build.** The config loader (D20), the SSH gather with a per-host timeout, error classification, and the `list` subcommand.

**Research.** The rest of open question 2 in `docs/DESIGN.md` (whether the local Mac is a host) must be answered before this step is planned; if it is still open, the planner stops and asks. Check how to run a remote command over SSH so that a login shell's start-up output is avoided where possible, and how `~/.local/bin/sandy` is reached on Linux and macOS hosts, from `ssh(1)` documentation rather than memory.

**Acceptance.**
- The config file's location defaults to `$SANDY_HOME/tidepool.conf`, or `~/.sandy/tidepool.conf` when `SANDY_HOME` is unset or empty, and can be overridden (option or environment variable) so tests never read the real one; a missing or malformed file gives a clear message naming the file and the problem.
- The remote command calls sandy in a way that works when `~/.local/bin` is not on the non-interactive `PATH`; the exact argv sent to `ssh` is asserted.
- With a fake `ssh` on `PATH`: a host whose sandy is missing is reported as "sandy not found"; a host whose sandy exits 1 with the bash-5 advice has that message surfaced; a host that sleeps past the timeout is reported as timed out while other hosts complete; SSH exit 255 is reported as unreachable.
- A host printing noise before the JSON is reported with the first bytes (from step 01), not guessed at.
- Hosts are queried in parallel: total time with several slow fake hosts is close to the slowest, not the sum.
- `list` shows host, short workspace, agents, attached clients and start time (in local time, per D15), with `null` shown as unknown; a session with `attached_clients` > 0 carries a visible warning that attaching will displace that client (D24); `list --json` output equals the step 02 document; the exit status distinguishes "all hosts answered" from "some hosts failed".

## Step 04: Attach wrapper with retry loop

**Goal.** `tidepool attach <host> <workspace>` runs `ssh -t <host> sandy --attach --workspace <path>` and reattaches or stops exactly as `docs/SANDY-CONTRACTS.md` section 2 prescribes.

**Build.** A pure decision function (exit status → stop, gone, or retry after a delay), the loop around it, and the `attach` subcommand.

**Research.** Whether `attach` warns before displacing an attached client is open question 6; if it is still open, plan without the warning and say so.

**Acceptance.**
- The decision for each row of the contract's exit-code table is asserted: 0 stops, 3 stops, 4 stops and says the session is gone, any other code (including 255) retries, and death by signal retries and never means "gone".
- Retries back off with a bounded delay and a message telling the user it is reconnecting; Ctrl-C during the wait exits cleanly.
- **Placeholder mode (D26):** with an option, `attach` first shows host, workspace, start time in local time and attached clients (with the D24 warning when greater than 0, from the information it is given on its command line, not a fresh query), and connects only when Enter is pressed; Ctrl-D or closing the tab leaves without connecting.
- The workspace path is quoted safely for the remote shell: a path with spaces or shell metacharacters reaches the fake `sandy` intact.
- The same "sandy by full path" approach as step 03 is used (shared, not duplicated).
- End-to-end with a fake `ssh` that returns a scripted sequence of exit codes, the loop makes the expected number of attempts and exits with the expected status.

## Step 05: Groups and display names

**Goal.** Configuration can place sessions into a hierarchy of labelled groups across hosts (D18) and choose whether a session is named by its slug or its workspace (D19); the result is carried in the core document so every front end can use it.

**Build.** Group and display-name settings in the config, their resolution onto each session in the merged document, and their use in `tidepool list`.

**Acceptance.**
- A config naming a group (for example `sandy`, with a nested `sandy/ui`) and rules matching workspaces places matching sessions from different hosts in the same group; a session matching no rule lands in a documented default (ungrouped).
- The matching rule is defined precisely (for example by workspace basename or path pattern) and its precedence when two rules match is deterministic and tested.
- The display-name setting switches every session's name between slug and workspace; the default is documented; two sessions that would share a display name are disambiguated (for example by host).
- The document's schema (step 02) gains the group path and display name additively, and its description in `docs/DESIGN.md` is updated.
- `list` groups its output by group path.

## Step 06: iTerm2 front end: profiles and tab groups

**Goal.** `tidepool iterm` writes one iTerm2 Dynamic Profile per session, and an iTerm2 Python API script opens the sessions as tabs grouped into tab groups in the left tab bar (D6, D25), each tab starting in placeholder mode (D26).

**Build.** Three parts, kept apart so most of it is testable here:
- a pure layout function (standard library): merged document → profiles, and the ordered list of groups and their tabs;
- the `iterm` subcommand, which writes the profiles file atomically;
- a thin iTerm2 script (`iterm2` module, the D12 exception) that reads the layout and applies it: creates the window, tabs and tab groups. It contains no decisions of its own.

**Research.** Read iTerm2's own documentation: Dynamic Profiles, Profiles > General (Tags, Title, Subtitle, "Applications in terminal may change the title"), Tab Groups, and the Python API pages for `Window`, `Tab`, `TabGroup` and `async_get_app`. Record what you read and its date. Start from the spike in `spikes/d18-groups/` and its results: the App object must be fetched before creating tabs; the API cannot nest groups; the shell or tmux replaces the profile name in the tab title, and the title settings tried in the spike did not stop it (open question 9, deferred): do not promise the session name in the tab title; the group, badge and colour carry identity. Open question 3 (how a tab whose session ended is shown, and whether refresh reuses the window or opens a new one) must be answered by the operator before this step is planned; if it is still open, the planner stops and asks.

**Acceptance.**
- Profile GUIDs are derived deterministically from (host alias, sandbox name): regenerating from the same input gives identical GUIDs, and the same sandbox name on two hosts gives two different GUIDs.
- The profile JSON for a given input document equals a golden file; every key in it is documented by iTerm2 or was confirmed by the operator from an exported profile.
- The layout for a given input equals a golden file: groups in a stable order, a nested group placed as its own top-level group directly after its parent (D25), ungrouped sessions last.
- Profile names follow the display-name setting (they show in the Profiles menu and the placeholder, not reliably in the tab title); tags carry the full group path for the Profiles menu; the badge shows group, host and local start time; a session with attached clients is marked (D24).
- Each profile's command starts `tidepool attach` in placeholder mode with the host and workspace correctly quoted.
- The profiles file is written atomically, with the temporary file outside the watched folder (iTerm2 stops processing changes when any file there is malformed); tests write only to a temporary directory.
- The iTerm2 script is exercised against a fake `iterm2` module in tests (calls made, in order, for a given layout); the real run is a Mac check with the exact steps and the expected window.
- Hosts that failed produce no profiles and do not remove the profiles of hosts that answered, unless the operator's answer to open question 3 says otherwise.

## Step 07: Refresh key binding

**Goal.** A key binding in iTerm2 regenerates the profiles (D21), and how to set it up is documented.

**Research.** iTerm2's Python API registers functions (`@iterm2.RPC`) that a key bound to *Invoke Script Function* calls; the spike registers `tidepool_spike_regroup()` this way. Confirm from the documentation, and from the spike's step 9 if Dan has run it. Whether this can be installed by tidepool or must be configured by hand. Open question 3's answer on timers.

**Acceptance.**
- What tidepool ships for the binding (a script, a command, or settings) is tested to run `tidepool iterm` with the right arguments, against fakes.
- A refresh while a previous refresh is still running does not corrupt the profiles file (a lock or equivalent, tested).
- The setup steps are documented, and the Mac check for the binding (press the key, see a new session appear) is recorded for step 09.

## Step 08: One-line installer

**Goal.** `curl -fsSL <url> | bash` installs tidepool on a Mac (D17), in the manner of sandy's installer.

**Research.** Read sandy's published installation instructions (its README) for the user-facing behaviour to match: where it installs, how it reports, how it updates. Do not copy sandy's code. Decide the hosted URL (a raw file in `rappdw/tidepool` on `main`) and confirm with the operator if it differs.

**Acceptance.**
- Run with `bash` against a local copy of the repository and a temporary `HOME`, the installer puts a working `tidepool` command in the documented location; `tidepool --version` runs afterwards.
- Running it twice updates in place without error; it never writes outside the documented locations, and it does not create or overwrite `~/.sandy/tidepool.conf` unless asked.
- With a `python3` older than 3.9 (faked) it stops with a clear message; it needs nothing that is not on a stock Mac.
- The script is safe to pipe from `curl`: the whole body is read before anything runs (for example, wrapped in a function called on the last line).

## Step 09: User docs and Mac check list

**Goal.** A user can install and use tidepool from the README, and Dan has a list of the checks only his Mac can do.

**Build.** `README.md` rewritten from "not built yet" to real usage (install, config, groups and display names, `list`, `iterm`, `attach`, the refresh binding, the "last attach wins" warning), and `docs/MAC-CHECKS.md` gathering every real-host item from the reports of steps 01–08, plus the file-windows test (D23).

**Acceptance.**
- Every command and option shown in the README exists, and its documented output matches the program's output on fixtures (a test runs the documented examples against fakes).
- The README states that opening a session displaces any other attached client.
- `docs/MAC-CHECKS.md` gives, for each check, the exact command to run on the Mac and what Dan should see, and covers at least: real `--print-state light` from each host kind compared against the fixtures, `tidepool list` against real hosts, a reconnect after a network drop, iTerm2 picking up and refreshing the profiles, the refresh key binding, the installer, and the file-windows test: in a session, print a path; Cmd-click it; it opens in VS Code via `code --remote ssh-remote+<host> <path>`, or record what happens instead.

## Step 10: Start a session (`tidepool start`)

**Goal.** From tidepool, Dan can start a new sandy session on any configured host, optionally placing it in an existing group, without leaving for a shell (D28, decided 2026-12-09).

**Build.**
- `tidepool start [--config PATH] [--group GROUP | --no-group] [HOST [WORKSPACE]]`.
  - Any value not given is asked for on the terminal, in this order:
    - the host, as a numbered list of the configured hosts;
    - the workspace, an absolute path (relative input is refused);
    - the group, as a numbered list of the configured groups plus "by the match rules" (the default) and "none".
  - Without a terminal it asks nothing; a missing value is then a usage error (exit 2).
- **Running the start.**
  - The command is `sandy --start --workspace WORKSPACE`, built with `tidepool.hosts` as `attach` builds its command: over `ssh -t` for a remote host, directly for the local host (D27).
  - Use only the contract in `docs/SANDY-CONTRACTS.md` 2a.
  - sandy's output and prompts pass through unchanged, since approvals and a first image build happen there. tidepool parses none of it.
- **Result.**
  - Map each exit code to one line telling the operator what happened and what to do: `0`, `1`, `6`, `7`, `8`, `9`, ssh's `255`, `127`, and a signal.
  - Exit with sandy's code, or ssh's for `255`.
- **Group placement (D28, option A),** only after exit `0` and only when a group was chosen.
  - Add the workspace's full path as a `match` pattern of that group's section in `tidepool.conf`:
    - when the section has a `match`, as one added continuation line after its last line;
    - when it has none, as an added `match = PATH` line.
  - Every other line of the file stays byte for byte, comments included. Write it atomically (a temporary file in the same folder, then rename).
  - A path that cannot be a pattern as it is (it contains `*`, `?`, `[`, white space or a control character) is written with `?` for white space, or, if it contains glob characters, refused with a message saying what to add by hand.
  - **Before writing, check the result with tidepool's own matcher.**
    - If an earlier group in file order would claim the workspace, say so and write nothing.
    - If the group already matches it, write nothing and say so.
  - With "none", write nothing, and say which group the match rules give it, if any.
- **iTerm2.**
  - A new script function `tidepool_new()` in `tidepool_tabs.py`, bound to a key like `tidepool_refresh()`. It opens a tab in tidepool's window running `tidepool start`, with the recorded `PATH` and the same `--config` the refresh uses.
  - It waits for that session to end: `iterm2.SessionTerminationMonitor`, matched by session id. Read the exit status from a file the tab's command writes (`...; echo $? > FILE`) in the state folder, not from iTerm2 variables.
  - On `0` it closes the tab and runs the refresh, so the new session gets its normal tab in its group.
  - On anything else it leaves the tab open showing the output.
  - Verify every iTerm2 API call against iTerm2's own documentation or source, recording what was read and when (CLAUDE.md), as step 07 did.
- **Docs.**
  - README: a "Start a session" section, the key binding, and what each exit means.
  - `docs/DESIGN.md`: a new section 3.8 for `tidepool start` and the config edit.
  - `docs/MAC-CHECKS.md`: new checks.
  - Do not edit section 2 (D28 is already there).

**Acceptance.**
- With fake `ssh` and fake `sandy` executables, each exit code (`0`, `1`, `6`, `7`, `8`, `9`, `255`) produces its documented message and exit status. The remote command is exactly `sandy --start --workspace WS`, run with `ssh -t` (remote) or directly (local), the workspace being quoted for the remote shell.
- The prompts, driven through a pseudo-terminal in a test, choose the host, workspace and group by number. A relative workspace is refused and asked again. Without a terminal, missing values give exit 2 and no prompt.
- **Config edit, each against a fixture `tidepool.conf` with comments and continuation lines:**
  - The output differs from the input by exactly the added line.
  - A group whose section has no `match` gets one.
  - Nothing is written when the start fails, when an earlier group would claim the path, or when the group already matches it.
  - The file is replaced atomically.
  - Afterwards `tidepool list` puts the session in the chosen group.
- The iTerm2 script's new function is tested like the refresh: its decision logic is a pure function tested without the `iterm2` module, for these cases:
  - exit file `0`: close and refresh;
  - non-zero: leave open;
  - missing or unreadable exit file: leave open and say so.
- **Mac checks** in `docs/MAC-CHECKS.md`:
  - start on a remote host and on the local host;
  - answer an approval prompt over `ssh -t`;
  - a workspace that does not exist (exit 1);
  - a refused workspace such as `$HOME` (exit 6);
  - the key binding: a tab opens, closes on success, and the new session's tab appears in its group.

## Step 11: Group assistant and the misc tab group

**Goal.** Dan can set up groups from every sandbox on every host, not only the running ones, by accepting or adjusting proposed groups (D29), and ungrouped sessions get their own tab group in iTerm2 (D30). Decided 2026-12-10 (`decisions/2026-12-10-group-assistant.md`, gitignored; the choices are restated here).

**Build.**
- **Survey.** Gather every configured host as `list` does (same timeouts, a failed host reported and skipped). Take `sandboxes[]`, keep those with `workspace_exists` `true` and a non-null `workspace_path`, normalise the path (3.4), and make one entry per distinct path, recording the hosts it is on and its newest `last_used_at`. Use only `docs/SANDY-CONTRACTS.md` 1; read nothing under `~/.sandy`.
- **Proposal engine** (pure, no terminal):
  - Leave out workspaces the existing configuration already groups.
  - Cluster the rest by path only: workspaces sharing a parent folder; then workspaces sharing a name stem (such as `sandy`, `sandy-ui`, `sandy-plugins`). A folder that holds most of all the workspaces (such as a flat `~/dev`) is not by itself a cluster. A single workspace on its own is not a cluster; it stays ungrouped.
  - Propose a group name per cluster (a valid group part, 3.2, not already configured) and patterns: for a folder cluster a folder pattern on the last one or two folder names with the home part wildcarded (`*/dev/forge/*`); for a stem cluster its basenames when they are unique among all surveyed workspaces; otherwise exact paths. Check each pattern against the whole survey with tidepool's own matcher and the existing groups in file order: a pattern that would catch a workspace outside its cluster, or whose workspaces an earlier group already claims, is replaced by exact paths, and the reason is given.
  - The output is a list of proposed clusters, each with name, patterns and exactly the workspaces they catch.
- **`tidepool groups --suggest [--config PATH]`** prints the proposal as `[group NAME]` sections, each preceded by comment lines listing the workspaces it catches, ready to paste. Writes nothing.
- **`tidepool groups --assist [--config PATH]`** walks the proposal one cluster at a time on the terminal: accept, rename, split (choose which workspaces leave), merge into an existing configured group (its `match` gains the patterns, re-checked), or skip. Then it shows the whole change as a unified diff of `tidepool.conf` and asks before writing. Without a terminal it refuses (exit 2) and points at `--suggest`. Ctrl-C or Ctrl-D before the write leaves the file untouched (exit 130).
- **Writing** reuses or extends `tidepool/confedit.py`: new `[group]` sections appended at the end of the file, added `match` lines in existing sections; every other line byte for byte; the file locked, re-read and replaced atomically; a copy of the previous file kept as `tidepool.conf.bak` beside it. After writing, re-load the file and confirm with the matcher that each accepted workspace lands in its chosen group; if not, restore the previous file and say why.
- **Misc tab group (D30).** In the iTerm2 layout, sessions whose `group` is `[]` go into a tab group named by `[iterm] ungrouped_group` (default `misc`), placed last, with a neutral colour not in the eight-colour palette. A configured `[group]` whose path equals that name is a configuration error naming both. The document and `tidepool list` are unchanged. The script's regroup puts those tabs into that tab group instead of removing them from any group.
- **Docs.** README: a "Set up groups" section (`--suggest`, `--assist`, what is skipped) and the misc tab group, with `ungrouped_group`. `docs/DESIGN.md`: a new section 3.9 for `tidepool groups`; 3.2 for `ungrouped_group` and the assistant as a second writer of the file; 3.5 for the misc tab group. `docs/MAC-CHECKS.md`: new checks. Do not edit section 2 (D29 and D30 are there).

**Acceptance.**
- From multi-host fixtures (including a host that fails, sandboxes not on disk, a legacy one with `workspace_path` `null`, the same path on two hosts, a flat folder of unrelated workspaces): the survey's entries, and the proposal's clusters, names, patterns and caught workspaces, exactly. A pattern that would over-catch falls back to exact paths with its reason. Workspaces already grouped are not proposed.
- `--suggest` output, pasted into the fixture configuration, makes `tidepool list` put each proposed workspace in its proposed group and changes no other session's group.
- `--assist`, driven through a pseudo-terminal: accept, rename, split, merge and skip each give the expected file; the diff shown matches what is written; declining writes nothing; the `.bak` holds the previous text; comments and continuation lines elsewhere survive byte for byte. No terminal gives exit 2 and no prompt.
- Layout: ungrouped sessions are in the `misc` tab group (or the configured name), last; a `[group misc]` with the default name is a configuration error; the regroup's pure decision logic is tested without the `iterm2` module.
- **Mac checks:** `--suggest` against Dan's real hosts; an `--assist` run that writes; a refresh afterwards shows the new tab groups and the misc group.

## Step 12: Workspace picker for `tidepool start`

**Goal.** When `tidepool start` (or the iTerm2 new-session key) asks for a workspace, Dan picks one of the host's known workspaces from a list instead of typing its path (D29's survey, D28).

**Build.**
- After the host is chosen and when no workspace was given, ask that host's sandy (`--print-state light`, as step 11's survey does) and show a numbered list of its sandboxes' workspaces that exist, newest `last_used_at` first, each marked when a session for it is already running there. Choice `0` (or typed text) is "another path", asked as today.
- If the host does not answer, say so and fall back to typing the path.
- Choosing a workspace with a running session is allowed (sandy treats a repeated start as safe, `docs/SANDY-CONTRACTS.md` 2a) but the list says it is running.
- Without a terminal nothing changes.
- The group question, placement and everything after it are as in step 10.
- **Docs.** README "Start a session"; DESIGN 3.8; MAC-CHECKS.

**Acceptance.**
- Through a pseudo-terminal with fake hosts: the list's order and marks from a fixture; choosing by number starts that workspace; `0` asks for a path; a failed host falls back to the path prompt with a message; a running session is marked.
- The existing step 10 tests still pass unchanged.
- **Mac check:** the new-session key shows the list for a real host and starts the chosen workspace.

## Step 13: Open the window first, refresh after

**Goal.** The refresh key brings up the tidepool window at once, not after the slowest host answers. On the operator's Mac the local host's `--print-state light` takes about 8 seconds (91 sandboxes), so today the window appears about 10 seconds after the key press.

**Build.**
- When `tidepool_refresh()` is invoked, before the refresh command runs (and also when a refresh is already running and this one is skipped), a quick phase runs in the script:
  - **If the tidepool window exists,** bring it to the front (activate iTerm2 and that window). Nothing is opened or regrouped in the quick phase.
  - **If there is none,** apply the current layout file, the one the last refresh wrote, right away: open the window and the tabs and make the groups, as `apply_layout` does. Only tabs whose profiles iTerm2 has already loaded are opened; ask iTerm2 once and don't wait. Then bring the window to the front.
  - **A missing or unreadable layout** skips the quick phase. The refresh then fails as it does today.
- Then the refresh runs as today (3.5 *Refresh*) and applies the new layout. If that opened the window, bring it to the front.
- After the new layout is applied, close the tabs that this press's quick phase opened for sessions no longer in the new layout. They ended, and their tabs are a few seconds old and still on the placeholder (D26). No other tab is ever closed: tabs for ended sessions that were already open are left alone, as today.
- **Console lines.**
  - For the quick phase: `tidepool: opened N tab(s) from the last layout` when it opened any.
  - For the closes: `tidepool: closed N tab(s) for sessions that have ended` when it closed any.
  - The existing summary line is unchanged.
- **Unchanged.** The new-session key's refresh (step 10), D21, D26 and every `tidepool iterm` behaviour. No change to DESIGN section 2.
- **Docs.** README (the refresh key); DESIGN 3.5 *Refresh*; MAC-CHECKS.

**Acceptance.**
- With the faked `iterm2` module and a refresh child that does not finish until the test lets it:
  - With no tidepool window, the window and the tabs from the old layout (with their groups) exist while the child is still running.
  - With a window, it is activated while the child is still running, and no tab is opened.
- A tab the quick phase opened, for a session missing from the new layout, is closed after the refresh. A tab for such a session that was already open before the press is not closed.
- A layout entry whose profile iTerm2 has not loaded is skipped by the quick phase and opened by the refresh.
- A missing layout: no quick phase, and the refresh fails as before.
- A press while a refresh is running: the quick phase runs, and the refresh is skipped with today's message.
- The existing step 07, 10 and 11 tests pass unchanged.
- **Mac check:**
  - Quit iTerm2, start it and press the key: the window with the last layout's tabs appears within about 2 seconds, and tabs for new sessions appear when the refresh finishes.
  - With the window behind another app, the key brings it to the front at once.

## Step 14: Agent activity on tabs

**Goal.** Each session's tab, profile name and `tidepool list` row shows what its agent is doing (`waiting`, `working`, `idle`, `ended`), and the tabs stay current without pressing the refresh key (D22, D31).

**The sandy field.** Proposed in rappdw/sandy#685 and agreed with sandy's maintainers, not yet published. Build against this shape, on each `running_containers[]` entry, in both `light` and full mode:

```json
"activity": null | {
  "summary": "waiting" | "working" | "idle" | "ended" | null,
  "since": "<UTC>",
  "sessions": [{"agent": "claude" | "codex", "session_id": "...", "session_name": null,
                "state": "working", "since": "<UTC>", "last_event_ts": "<UTC>",
                "subagents_active": 0, "detail": null}]
}
```

`null` (or the field absent, as from every sandy today) means unknown. There is no not-computed marker. Detect by presence, never by sandy's version. If sandy's maintainers report a change to this shape before the step runs, the operator updates this brief first.

**Build.**
- **Parse** (step 01's parser): `activity` read strictly. An unknown `summary` or per-session `state` value is treated as unknown (`null`) for that item, never an error for the host; a malformed `activity` object makes that session's activity unknown and the host still succeeds. Unknown fields ignored. Times normalised to UTC (D15).
- **Contracts doc:** `docs/SANDY-CONTRACTS.md` gains the field in a clearly marked "proposed, not yet published (rappdw/sandy#685)" section, to be moved into the contract table when sandy ships it.
- **Document** (DESIGN 3.1): each session entry carries `activity` as `null` or `{"summary", "since", "sessions"}` (sessions as parsed). Additive; the tidepool document's `schema_version` stays 1 unless DESIGN says otherwise.
- **`tidepool list`:** an `ACTIVITY` column: the summary and when it began, in local time (`waiting since 13:02`; D15, operator answer 2026-12-12), blank when unknown. `--json` carries the field.
- **Profiles and tabs** (`tidepool iterm`): the profile name and tab title get the suffix ` · STATE` for a known summary, nothing when unknown, after any existing ` (attached)` handling as DESIGN 3.5 orders it. Profile GUIDs do not change with the state.
- **Polling** in the iTerm2 script, only while the tidepool window exists:
  - every `activity_poll` seconds (new `[iterm]` key, integer, default 30, `0` turns polling off; minimum and validation as the planner decides), run a command that gathers every configured host in light mode and prints, per session (host plus sandbox), its summary;
  - update the title of each tidepool tab whose session's summary changed. No profile rewrite, no tab opened, closed or moved, no group change;
  - never two polls at once, and no poll while a refresh runs; a poll that runs longer than the interval delays the next one;
  - a host that does not answer makes its sessions' state unknown (suffix removed), not the last value kept;
  - a refresh still rewrites profiles, names included, as today.
- **Docs.** README (list column, tab suffix, `activity_poll`), DESIGN 3.1, 3.2, 3.5, MAC-CHECKS.

**Acceptance.**
- Fixtures with `activity` (each summary value, `null`, absent, an unknown state value, a malformed object) give the expected parsed and merged values; existing fixtures without the field still parse unchanged.
- `tidepool list` text and `--json` show the activity for those fixtures; blank and `null` for unknown.
- Generated profiles for those fixtures have the suffix in name and tab title for each known summary and none for unknown; GUIDs equal those generated without activity.
- With the faked `iterm2` module and fake hosts: a poll changes only the titles of tabs whose summary changed; a host that fails clears its tabs' suffixes; no poll starts while one or a refresh is running; `activity_poll = 0` starts no polling; no poll runs when there is no tidepool window.
- The existing tests pass unchanged except where this brief names a change.
- **Mac check** (after sandy publishes the field): a session whose agent asks a permission question shows `· waiting` on its tab within one poll interval, and `· working` again after it is answered.

## Step 15: Cmd-click maps container paths to the host

**Goal.** Cmd-clicking an absolute path that an agent printed inside its container (`/home/sandy/dev/proj/src/x.py`) opens the same file on the host, as a relative path already does (D23, D32, tidepool#41). Today the container path is passed to the host unchanged, and VS Code opens an empty, unsaved file, because sandy mounts a workspace under `$HOME` at `/home/sandy/<path relative to $HOME>`, not at its host path.

**The sandy field.** `running_containers[].container_workspace_path`, rappdw/sandy#689, merged to sandy's `build` as `dd72a4c` and shipping in sandy 2.14.0, not yet released. Build against `SPEC_INTROSPECTION.md` at `dd72a4c` (the `container_workspace_path` paragraph, "Joining a path an agent printed to the host" and its two caveats; the example output near its line 392). In short: on every `running_containers[]` entry in both modes, right after `activity`, a string or `null`; `null` means unknown (older sandy, proxy sidecar, invalid marker), and the field absent, as from every released sandy today, means the same. Detect by presence, never by sandy's version; `schema_version` stays 4. The value is never derived by tidepool from sandy's mount rule (D2).

**Build.**
- **Parse** (step 01's parser): `container_workspace_path` read strictly: a string that is absolute, has no control character, and has no empty, `.` or `..` component and no trailing `/` (except `/` itself), else unknown for that session only, never an error for the host. Unknown fields ignored.
- **Contracts doc:** `docs/SANDY-CONTRACTS.md` gains the field beside `activity` in the "proposed, shape fixed for sandy 2.14.0" section, quoting the join rule and both caveats.
- **Document** (DESIGN 3.1): each session entry carries `container_workspace_path` (string or `null`), after `activity`. A session carried forward from a host that did not answer gets `null`, as `activity` does. Additive; `schema_version` stays 1 unless DESIGN says otherwise.
- **Profiles** (D32, DESIGN 3.5): when a session's value is a string, its Semantic History command passes it to `tidepool open` as `--container-path=VALUE`; when it is `null` the option is left out and the command is exactly as today. A value that cannot be put in an iTerm2 command safely (the same tests the workspace path gets) leaves the option out rather than skipping the profile. Profile GUIDs do not change.
- **`tidepool open`** (DESIGN 3.7): a new `--container-path PATH` option. After the existing clean-up and before anything else, a clicked absolute path P is mapped to `WORKSPACE + REST` only when P is `PATH + REST` and REST is empty or starts with `/` (when PATH is `/`, every absolute path matches). Every other path is left as today: relative paths still join `WORKSPACE`, paths outside the container workspace (`/tmp/...`, `/home/sandy/.claude/...`) are not mapped. The mapping applies to local and remote hosts alike, and before the local document check, so a mapped local `.docx` opens in its default app. `--print` shows the mapped command. Without the option, behaviour is unchanged.
- **Docs.** README (Cmd-click section: absolute container paths, needs sandy 2.14.0; markdown links rendered as terminal hyperlinks never reach tidepool), DESIGN 3.1, 3.5, 3.7, and section 5 item 5 (correct "sandy mounts the workspace at the same path"), MAC-CHECKS.

**Acceptance.**
- Fixtures with `container_workspace_path` (a path, `/`, `null`, absent, and invalid values: relative, `..`, trailing `/`, a control character, a non-string) give the expected parsed and merged values; existing fixtures without the field still parse unchanged; a carried session has `null`.
- Generated profiles: with a value, the Semantic History command has `--container-path=VALUE`, correctly quoted; with `null`, the command equals today's byte for byte; GUIDs unchanged either way.
- `tidepool open --print`, local and remote host: a path equal to the container path, one under it (with and without `:LINE:COLUMN`), a sibling with the same prefix (`/home/sandy/dev/p` vs `/home/sandy/dev/proj/x`), a path outside it, a relative path, and the `/` case each give the expected command; without `--container-path` every existing test result is unchanged.
- The existing tests pass unchanged except where this brief names a change.
- **Mac check** (after sandy 2.14.0 is on the host): in a remote session's tab, Cmd-click an absolute path the agent printed (`/home/sandy/...`); VS Code opens that file on the host, not an empty one. A relative path still works.

## Step 16: Remote documents open as read-only copies

**Goal.** Cmd-clicking a document in a **remote** session's tab (a Word, PowerPoint, Excel, PDF, HTML or other file in `DOCUMENT_EXTENSIONS`) opens it in the Mac's default app for its type, as a click on a local document already does (D33, tidepool#42). Today it goes to VS Code Remote, which cannot display it.

**Decided (operator, 2026-12-13): view only.** `tidepool open` copies the file from the host to the Mac and opens the copy. The copy is made read-only so the app warns before an edit that would not reach the host. Nothing is synced back.

**Build.**
- **Where:** `tidepool open`, after the existing clean-up, the container-path mapping (step 15) and `resolve`, for a non-local host and a target that `is_document`. Local hosts and non-documents behave exactly as today.
- **Copy:** over the host's SSH alias with the user's own SSH config, run the way tidepool already runs SSH (`ssh` found on PATH, as gather does), with a time limit and without a terminal or a password prompt (`BatchMode`). The planner picks the transfer (for example `ssh ALIAS cat -- PATH` into the file, or `scp`) and records why. The remote path is clicked text, so it is quoted for the remote shell with no way to run anything but the copy. Only a regular file is copied; a missing file, a directory or a copy failure is an error.
- **Size limit:** a new `[open] max_document_mb` key (or a name the planner proposes in that spirit), integer, default chosen by the planner (around 100), validated; a file over it is refused with a clear message, checked before copying where the host can say, and enforced during the copy regardless.
- **Destination:** under a per-user temporary directory on the Mac (`$TMPDIR` or the platform default), for example `tidepool-open/<host>/<hash of the path>/<basename>`, so the copy keeps its name and extension and same-named files from different paths do not collide. Written to a temporary name and renamed into place when complete, so a failed copy never leaves a partial file that looks whole. Reopening the same path replaces the previous copy. Copies older than a day (or as the planner proposes) are removed on later opens, best effort.
- **Read-only:** mode `0444` on the copy before it is opened.
- **Open:** `/usr/bin/open COPY`, as for a local document.
- **Errors:** every failure (no `ssh`, unreachable host, missing file, too large, timeout, write failure) exits non-zero with a clear message and raises the existing failure notification; nothing is opened.
- **`--print`:** shows the copy and open commands (and the destination) without running or writing anything.
- **Docs.** README ("Open files in VS Code": remote documents now open as read-only copies; where the copies live; the size key), DESIGN 3.7 and the config section, MAC-CHECKS.

**Acceptance.**
- With a fake `ssh` on a test-local PATH: a remote `.docx` (relative path, absolute host path, and a container path mapped by step 15) is copied to the expected destination, made `0444`, and opened with `/usr/bin/open`; the fake `ssh` received the expected argv, including the quoted remote path, for paths with spaces, quotes and shell metacharacters.
- Local documents, remote non-documents and URLs give exactly today's commands.
- Missing file, directory, non-zero `ssh`, a timeout, a file over the limit, and an unwritable destination each exit non-zero, open nothing, leave no file at the final destination, and raise the notification.
- Reopening replaces the copy; an old copy is cleaned up; a fresh one is not.
- `--print` writes nothing and runs nothing.
- The new config key: default, valid values, invalid values rejected with a clear message.
- The existing tests pass unchanged except where this brief names a change.
- **Mac check:** in a remote session's tab, Cmd-click a `.docx` the agent produced; Word opens it, and an attempt to save warns that it is read-only (or asks for a new name). A `.pdf` opens in Preview.

## Step 17: `tidepool upgrade`

**Goal.** `tidepool upgrade` updates the installed tidepool in place, so the operator no longer pastes the `curl ... | bash` line to update (D34). `tidepool upgrade --check` says whether an update is available without installing anything.

**Decided (operator, 2026-12-17).**
- A subcommand, `tidepool upgrade`, like the other commands; not a flag.
- It installs `main` by default; `--ref REF` (a branch, tag or commit, with the installer's own rules for `TIDEPOOL_REF`) installs another. The installer does **not** start recording what it installed from, so an install from `build` is upgraded to `main` unless `--ref build` is given. Say which ref is being installed before installing.
- It runs the installer: it downloads `install.sh` from that ref and runs it, so there is one install path and every installer check still comes before anything is replaced. No second implementation of the install in Python.
- `--check` is included.

**Build.**
- **Keeps the current installation's interpreter and folder.** The upgrade runs the installer with `TIDEPOOL_PYTHON` and `TIDEPOOL_INSTALL_DIR` set to what the running installation uses, worked out from the installed launcher (the `tidepool` the installer wrote, recognised by its marker line, whose library folder is the one this code runs from), not from `sys.executable` (which may be a resolved path that a Command Line Tools update moves; DESIGN 3.6). The planner works out how the running code finds its launcher and records it. When tidepool is not running from an installed copy (a clone run with `python3 -m tidepool`, or the launcher cannot be found or is not the installer's), `upgrade` refuses with a message that says how to install, and changes nothing.
- **Download:** with `curl -fsSL` (as the installer does, and with a time limit), from the same host the one-liner uses (`raw.githubusercontent.com/rappdw/tidepool/REF/install.sh`), into a temporary file, then `/bin/bash FILE` with `TIDEPOOL_REF=REF`, the two settings above, and the rest of the environment; stdin from `/dev/null`; the installer's output passed through. No shell string is built from `REF`: it is validated as the installer validates `TIDEPOOL_REF`, and passed in argv and the environment only. The installer's exit status is `upgrade`'s.
- **`--check`:** reads the version available at REF (for example `tidepool/__init__.py` at that ref, parsed for `__version__` without running it) and the commit REF points to, where it can (the GitHub API call the installer already makes for `vVERSION`, applied to REF), and prints the installed version (`tidepool --version`'s text) and the available one, then whether an upgrade would change anything: "up to date", "update available", or, when it cannot tell (no commit, a lookup that failed), says so. Exit status: the planner proposes one (for example 0 up to date, 10 update available, 1 could not tell) and documents it. Nothing is written.
- **Errors:** no `curl`, a failed or empty download, a non-installed copy, an invalid `--ref`: non-zero with a clear message; nothing installed is touched.
- **After an upgrade** the installer already reports when the iTerm2 script changed and needs a restart; `upgrade` adds nothing to that, except, if the planner finds it useful, a reminder to run `tidepool iterm` when the profiles' command may have changed (as README "What `tidepool iterm` writes" asks after updating).
- **Docs.** README (Install: **Update** now says `tidepool upgrade`, with `--ref` and `--check`; the one-liner stays for a first install), DESIGN 3.6 (a subsection for `upgrade`), MAC-CHECKS (a check, below).

**Acceptance.**
- With a fake `curl` on a test-local PATH that serves a test `install.sh` (one that records its argv and environment and exits with a chosen status): `tidepool upgrade` from an installed copy (made in a temporary `HOME` by the real `install.sh` with `TIDEPOOL_LOCAL_INSTALL`) downloads from the URL for `main`, runs the script with `TIDEPOOL_REF=main` and that installation's `TIDEPOOL_PYTHON` and `TIDEPOOL_INSTALL_DIR`, passes its output through, and exits with its status. `--ref build` gives the `build` URL and `TIDEPOOL_REF=build`.
- An invalid `--ref` (starting with `-` or `/`, or containing `..`, or as the installer otherwise refuses) is refused before anything is downloaded.
- Run from a source tree rather than an installed copy, `upgrade` refuses and runs no `curl`.
- A failed download (fake `curl` exits non-zero, or serves an empty file) exits non-zero, runs no installer, and leaves the installation unchanged.
- `--check` with the fake `curl` serving a version file (and a commit, where the planner's design asks for one): prints both versions and the right one of "up to date", "update available" or "cannot tell", with the documented exit status, and writes nothing.
- The existing tests pass unchanged except where this brief names a change.
- **Mac check:** `tidepool upgrade --check` prints the installed and available versions; `tidepool upgrade` updates in place, `tidepool --version` afterwards shows what `main` holds; `tidepool upgrade --ref build` installs `build`.

## Step 18: Attach on tab select

**Goal.** With `[iterm] attach = select`, selecting a tidepool tab attaches it; Enter is no longer needed (D35). The default, `enter`, keeps today's behaviour exactly (D26).

**Decided (operator, 2026-12-17).**
- A setting, not a change of default: `[iterm] attach`, `enter` (default) or `select`, exactly as written; anything else is a configuration error, exit 2, as the other `[iterm]` keys are.
- With `select`, a placeholder attaches by itself the first time its tab is selected. Opening the window, or a refresh opening tabs, attaches nothing that is not selected.
- The D24 warning is still printed by the placeholder, but with `select` it does not stop the attach.
- Enter still connects in either mode, and Ctrl-D still leaves without connecting.

**Build.**
- **How selection reaches the placeholder.** The planner works this out from iTerm2's own source and documentation, not from memory, and records what it found. The preferred mechanism needs no keystrokes from outside: the placeholder turns on the terminal's focus reporting (DECSET 1004), treats a focus-in report (`ESC [ I`) as Enter, turns focus reporting off again before connecting (and on every exit path, so nothing is left on for the attached session or the shell), and ignores focus-out (`ESC [ O`). The planner confirms that iTerm2 sends focus-in when a session's tab becomes selected in an active window, and what it sends when a window opens or iTerm2 becomes active, and records which tab, if any, attaches when the window opens. If focus reporting does not work for this, the fallback is the iTerm2 script (`tidepool_tabs.py`) acting on the tab-selection event; it must never send a keystroke to a session that is not provably at the placeholder (for example a user variable the placeholder sets and clears, checked immediately before sending), because a stray Enter in an attached session goes to the agent. Either way the planner says which, and why.
- **Reading input.** Focus reports arrive on the placeholder's stdin with whatever the operator types. The placeholder must still treat a plain Enter as connect and end of input as leave, must not connect on any other bytes (including a partial escape sequence, or another escape sequence such as an arrow key), and must not leave unread focus bytes that the attached session would receive. Raw or cbreak terminal mode, if used, is restored on every path (connect, Ctrl-D, Ctrl-C, SIGHUP, an error).
- **Where the setting goes.** `[iterm] attach` (3.2). `tidepool iterm` writes the mode into each profile's placeholder command (for example `tidepool attach --placeholder --on-select ...`; the option name is the planner's, accepted only with `--placeholder`), so the profiles carry it and the placeholder needs no config read. With `enter` the command is exactly what it is today, so existing profiles are unchanged byte for byte. Changing the setting takes effect for tabs opened after the next refresh; open tabs are unchanged. If the fallback is chosen, the layout carries the mode instead, additively (`layout_version` stays 1).
- **Placeholder text.** With `select`, the last line says the tab attaches when selected (and that Enter also works), instead of "Press Enter to attach".
- **Docs.** README (the `[iterm]` key, what selecting a tab does, the D24 note that with `select` the warning does not stop the attach), DESIGN 3.2, 3.3 (`--placeholder` and the new option), 3.5 (the profile's `Command`), MAC-CHECKS (below).

**Acceptance.**
- Config: `attach = enter`, `attach = select`, and no key load; `attach = Select`, `attach =`, or another value is exit 2 with a message naming the key and the allowed values.
- With `enter` (and with no key), the profiles `tidepool iterm` writes are identical to those written before this step (a test compares them with the existing expected output).
- With `select`, each session profile's command carries the new option; nothing else in the profile changes.
- The placeholder, driven on a pseudo-terminal or a fake stdin (whichever the planner's design needs; no iTerm2): in select mode, a focus-in report connects (the fake sandy or ssh is run once); a focus-out report, an arrow key, other text, or a lone `ESC` does not; Enter connects; end of input leaves with exit 0 and runs nothing. In enter mode, a focus-in report does not connect. Focus reporting is turned on only in select mode, and is turned off before the child runs and on every exit path (the bytes written to the terminal show both). Terminal settings are restored on every exit path.
- The option is refused without `--placeholder`.
- The existing tests pass unchanged except where this brief names a change.
- **Mac checks:** with `attach = select` and a refresh: (1) opening the tidepool window attaches at most the one tab shown, and the planner's finding says which; (2) clicking another tab's title attaches it within a second, with no Enter; (3) clicking back to an attached tab sends nothing to the session (the agent's prompt is unchanged); (4) switching to another app and back does not attach any tab other than the one shown; (5) a session with another client attached shows the warning and attaches anyway; (6) with `attach = enter`, nothing attaches until Enter, as before.

## Step 19: Tabs stay open when a session ends

**Goal.** A tab whose session ends returns to a placeholder from which Enter reattaches, instead of closing (D37, first half). Needs nothing new from sandy.

**Decided (operator, 2026-12-22).**
- Only in placeholder mode (`tidepool attach --placeholder`, what every tab runs). Plain `tidepool attach` is unchanged.
- On sandy's exit 0 (the session ended), the placeholder shows again with the line `Session ended. Press Enter to reattach, or Ctrl-D to close.` (the wording may be refined; it must say both keys). Enter attaches again through the same retry loop; Ctrl-D or end of input leaves with exit 0; closing the tab still ends tidepool (SIGHUP).
- With `--on-select`, the returned placeholder behaves as in D35 (focus-in also attaches), with all of step 18's terminal handling: focus reporting off before the child runs and on every exit path, the fence, settings restored.
- It repeats: every later exit 0 returns to the placeholder again.
- Exit 3 (detached) and 4 (gone) are unchanged: the tab's command ends, as today.
- The returned placeholder does not query sandy; the session details it shows are the ones from the command line, as before.

**Build.** `tidepool/attach.py` (the placeholder and loop), tests on a pseudo-terminal or fake stdin as step 18's, docs.

**Docs.** README (what a tab does when its session ends; that a session ended on purpose leaves its tab open until Ctrl-D), DESIGN 3.3 (`--placeholder` and the exit-status line: `0` after leaving the placeholder), MAC-CHECKS.

**Acceptance.**
- Placeholder mode, fake sandy or ssh exiting 0: the placeholder text appears again with the "Session ended" line; Enter runs the fake again (two runs in all); a second exit 0 returns again (three runs after two Enters); Ctrl-D then leaves with exit 0 and runs nothing more.
- The same with `--on-select`: a focus-in report after the first exit 0 attaches again; focus reporting is turned on again for the returned placeholder and off before each child runs and on exit; terminal settings are restored on every path.
- Fake exiting 3, then 4: the command ends with that status after one run, with no returned placeholder.
- Without `--placeholder`, exit 0 ends the command after one run, as before.
- The existing tests pass unchanged except where this brief names a change.
- **Mac checks:** (1) in an attached tab, end the session (`/exit` in the agent, or sandy `--stop` on the host): the tab shows "Session ended" and stays open; (2) start the session again on the host, press Enter: it attaches; (3) Ctrl-D closes the tab; (4) with `attach = select`, after the session ends and is started again, switching away and back attaches; (5) detaching (exit 3) still ends the tab's command.

## Step 20: `tidepool restart`

**Unparked 2026-12-27.** Sandy 2.16.0 published the contracts, recorded in `docs/SANDY-CONTRACTS.md` section 4 (read at `v2.16.0`, unchanged at `v2.17.0`) and in CLAUDE.md's contract list (#60).

**Goal.** `tidepool restart` restarts the sessions the operator names, across hosts, as D36 says.

**Decided (operator, 2026-12-22; tidepool#53 decisions 2-6).**
- Selectors: `--all`, `--host H` (repeatable), `HOST:NAME` sessions; with none, exit 2 with a message saying how to choose, and nothing is run.
- The plan (per host: the build, then each session with its current activity from `--print-state light`) is printed, then `Restart N sessions? [y/N]`; anything but `y`/`yes` restarts nothing. `--yes` skips the question.
- Per host: support check from `cli_flags` (a host without it: reported and skipped), then the build-only command once, then `--restart` per session, one at a time. Hosts in parallel.
- A failed required build (exit 1) skips that host's restarts, with the failing image named; `held_back` proceeds.
- Every named session is restarted whatever its activity; there is no busy check and no `--force` (decision 4 revised 2026-12-22; a busy check is future work, tidepool#55).
- One report line per session from `--restart --json`'s result (`refused` means the session is still running); one failure never stops the rest. `tidepool restart`'s own exit status is the planner's to propose (2 for usage, as elsewhere) and goes into DESIGN section 3.
- No notice is sent to agents (tidepool#55).

**Decided (operator, 2026-12-27).** Without a terminal and without `--yes`, `tidepool restart` runs nothing and exits 2, saying to pass `--yes` (as `tidepool start` refuses without a terminal).

**Contracts.** `docs/SANDY-CONTRACTS.md` section 4: 4.1 support, 4.2 the build, 4.3 `--restart`. Nothing else from sandy; the activity in the plan comes from `--print-state light`, as today.

**Build.** A `tidepool restart` subcommand (`tidepool/cli.py`) and a module for the work (`tidepool/restart.py`). Remote calls are built through `hosts.py` (`sandy_argv`, `remote_command`) as `start` and `gather` build theirs: a local host runs sandy directly, a remote one over plain `ssh` (no `-t`; section 4 says none of these commands asks a question). Code step 22 can share (selectors, the support check, the confirmation, per-host parallel runs, a strict reader for the `{"schema_version":4,"results":[...]}` envelope) goes where step 22 can reuse it. Tests use fake ssh and sandy executables and recorded documents under `tests/fixtures/restart/`.

**Docs.** README (what `tidepool restart` does; that a stop loses whatever lives outside the bind mounts; that there is no busy check), DESIGN section 3 (the command, its output and its exit status), MAC-CHECKS.

**Acceptance.**
- No selector: exit 2, with a message naming `--all`, `--host H` and `HOST:NAME`, and no host is contacted. An unknown host, or a `HOST:NAME` that names no running daemon session: exit 2, nothing run.
- The plan lists, per host, the build and then each session with its activity (unknown shown as unknown), and asks `Restart N sessions? [y/N]`. Any answer but `y`/`yes`, or end of input, runs nothing (no `--update-sessions`, no `--restart`). `--yes` runs without asking. Without a terminal and without `--yes`: nothing run, exit 2.
- Support is read from `--print-schema` by membership (4.1). A host whose `cli_flags` lacks `--update-sessions` with `--dry-run` and `--json`, or `--restart` with `--json` and `--workspace`, or whose entries have no `sub_options`, is reported as not supporting restart and skipped; the other hosts go on. An unknown `schema_version` is refused for that host with a clear message.
- Per host the build runs exactly once (`--update-sessions --dry-run --json`), before any `--restart`, however many of its sessions are named. A `failed` entry skips that host's restarts, naming the image and its reason; `held_back`, `current`, `built` and `skipped` do not. A build that prints no document is a host failure (its stderr tail shown), and that host's restarts are skipped.
- `--restart --workspace PATH --json` runs once per named session, one at a time on a host, with the session's absolute workspace path; two hosts' sessions run concurrently (shown with fakes that record start and end times).
- One report line per session from the document's `result`: `restarted`, `no_session`, `refused` (said to be still running), `failed` with sandy's exit status. `reason` is shown, never parsed. An unknown `result` is reported as failed. Exit `1` with no document is reported as refused before starting. One session's failure never stops the rest.
- Exit status as the plan proposes for DESIGN section 3: `2` for usage, and a distinct status when any host or session did not restart.
- No test runs real ssh, sandy or Docker. The existing tests pass unchanged except where this brief names a change.
- **Mac checks:** (1) `tidepool restart` with no selector refuses; (2) `tidepool restart HOST:NAME` on a running session shows the plan with its activity and asks, and `n` changes nothing; (3) `y` restarts it: the report says restarted and the session is back in `tidepool list`; (4) `--host H --yes` restarts every session on H after one build; (5) a host on a sandy older than 2.16.0 is reported as not supporting restart.

## Step 21: Tabs reattach after `tidepool restart`

**Unparked 2026-12-27** with step 20.

**Goal.** After `tidepool restart` restarts a session, its open tab reattaches by itself (D37, second half).

**Decided (operator, 2026-12-22; tidepool#53 decision 7).**
- `tidepool restart` leaves a short-lived marker on the Mac for each session it restarts (keyed by host and name, with an expiry). It lives in tidepool's own per-user state, never under `~/.sandy` (only `tidepool.conf` is there, D20).
- `tidepool attach --placeholder`, getting exit 0 with a live marker for its session, consumes the marker, says it is waiting for the restart, and reattaches through the retry loop for at most about 3 minutes; after that, or without a marker, it falls back to step 19's placeholder.

**Decided (operator, 2026-12-27).** `tidepool restart` writes the marker before each `--restart` (the tab sees exit 0 during the restart, before the result is known) and removes it when the result is `refused` or `no_session`, where the session was never stopped, so a session ended by hand soon after does not wait for a restart that is not coming.

**Build.** In `tidepool/restart.py`, the marker for each session (keyed by host and sandbox name, with an expiry) in tidepool's own per-user state directory, never under `~/.sandy`. In `tidepool/attach.py`, placeholder mode reads and consumes it. Tests as step 19's (fake stdin and a pseudo-terminal), with the state directory in a temporary folder.

**Docs.** README (a tab reattaches by itself after `tidepool restart`), DESIGN 3.3 and the `tidepool restart` section (where the marker lives, its expiry, that it is private to tidepool), MAC-CHECKS.

**Acceptance.**
- `tidepool restart` writes a marker for a session before its `--restart` runs and removes it after a `refused` or `no_session` result; markers live only under tidepool's state directory (a test with `HOME` pointed at a temporary folder finds nothing written elsewhere, `~/.sandy` included).
- Placeholder mode, a fake exiting 0 with a live marker for its host and name: the marker is consumed, a line says it is waiting for the restart, and the retry loop reattaches without Enter; a fake that then exits 3 ends the command with 3.
- No marker, an expired one, or one for another host or name: step 19's "Session ended" placeholder, unchanged.
- The wait is bounded (about 3 minutes, a constant the tests can shorten); past it, the "Session ended" placeholder. Ctrl-C during the wait behaves as Ctrl-C while waiting does today.
- A marker is used once: a second exit 0 in the same tab returns to the placeholder.
- An unreadable or malformed marker is ignored (step 19's behaviour) and never stops the attach.
- The existing tests pass unchanged except where this brief names a change.
- **Mac checks:** (1) with a session open in a tab, `tidepool restart HOST:NAME --yes` from another terminal: the tab says it is waiting and reattaches by itself; (2) ending the session another way (`/exit`) still shows "Session ended"; (3) the same with `attach = select`.

## Step 22: `tidepool restore`

**Unparked 2026-12-27.** `--restore-sessions` is recorded in `docs/SANDY-CONTRACTS.md` section 4.4 (#60).

**Goal.** `tidepool restore` puts sessions back on the hosts the operator names, after a reboot, as D38 says.

**Decided (operator, 2026-12-22; tidepool#53 decision 9).**
- Selectors `--all` or `--host H` (repeatable); with none, exit 2 with a message saying how to choose, and nothing is run.
- Per named host, `--restore-sessions --dry-run --json`; the combined plan (per host: restore, take over, already running, skipped with reason) is printed, then a `[y/N]` question; `--yes` skips it.
- Then `--restore-sessions --yes --json` on the hosts in parallel; one report line per session from its result; one host's failure never stops the rest; a refresh of the tidepool window at the end.
- Support from `cli_flags`; a host without it is reported and skipped. Built the same way as step 20 (shared code where it fits).
- No preparation of a planned reboot (tidepool#55).

**Decided (operator, 2026-12-27).** `HOST:NAME` is refused (exit 2): sandy's restore works per host.

**Contracts.** `docs/SANDY-CONTRACTS.md` 4.1 support and 4.4 `--restore-sessions`. `--restore-sessions` is the first argument; the record it reads is sandy's and is never read by tidepool.

**Build.** A `tidepool restore` subcommand, sharing step 20's selectors (hosts only), support check, confirmation, parallel runs and envelope reader. At the end, the refresh `tidepool iterm` performs, so tabs appear for restored sessions. Tests with fakes and recorded documents under `tests/fixtures/restore/`.

**Docs.** README (what restore does after a reboot; a take-over is a stop; approvals are never answered), DESIGN section 3 (the command, output, exit status), MAC-CHECKS.

**Acceptance.**
- No selector: exit 2, with a message naming `--all` and `--host H`, nothing run. `HOST:NAME`: exit 2, nothing run.
- Support: a host whose `--restore-sessions` entry lacks `--dry-run`, `--json` or `--yes` in `sub_options` is reported and skipped.
- Per host `--restore-sessions --dry-run --json` (first argument); the combined plan shows each session as restore, take over, already running or skip, with sandy's reason, and `failed` objects (an unreadable record) as such; then `[y/N]`, and anything but yes runs nothing more. `--yes` skips the question. Without a terminal and without `--yes`: nothing run, exit 2.
- A plan's values are never read as outcomes, and an unknown planned or outcome value is reported as failed.
- Then `--restore-sessions --yes --json` on the hosts in parallel; one report line per session (`restored`, `taken_over`, `already_running`, `skipped`, `failed`, with `reason`). Exit `1` with a document is a per-session report, not a host failure; no document is a refusal, shown with its stderr tail. One host's failure never stops the rest.
- A host whose plan has nothing to do is reported as such and not run again.
- The tidepool window is refreshed once at the end, after every host has finished.
- Exit status as the plan proposes for DESIGN section 3, in line with step 20's.
- The existing tests pass unchanged except where this brief names a change.
- **Mac checks:** (1) on a host, `sandy --stop-all --yes`, then `tidepool restore --host H`: the plan lists the sessions as restore and asks; `y` brings them back and their tabs appear; (2) after a host reboot, `tidepool restore --host H` shows take-overs; (3) a host on a sandy older than 2.16.0 is reported as not supporting restore.
