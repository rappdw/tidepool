# Step 09: User docs and Mac check list

Planned 2026-12-08 against `build` at `c251964` (branch `step-09-docs-mac-checks`).

The step can be planned as briefed. No rule of `CLAUDE.md` or convention of `PLAN.md` is
relaxed, no existing test is edited, and section 2 of `docs/DESIGN.md` is not changed.

The planner has **already edited** `docs/DESIGN.md` (pointers only, no contract change):
§4's first bullet names `docs/MAC-CHECKS.md`; §5 items 5, 6 and 9 name the checks that
gather evidence for them (F1, A7, T16). The implementer keeps those IDs.

**For the operator.** (1) The one-liner serves `main`, which you promote; the check list
says what to run before promotion (I1 or I2) and after (I6, I7). (2) A new risk is
listed as checks T13 and T14: the iTerm2 script and profile commands run with iTerm2's
environment, not your login shell's, so a *local* sandy started from them may not find
`docker` on `PATH`. If it shows up, it is a question for you (and maybe sandy, D2), not
something this step works around.

## 1. Outcome

`README.md` is a user's manual: install, the config file (one worked example), `tidepool
list`, `tidepool iterm` with the script and the refresh key, `tidepool attach`, a
prominent "the last attach wins" section, troubleshooting, update/remove, and a short
section for developers. Its examples are transcripts (`console` blocks) that a new test
runs against fake hosts built from new fixtures, comparing the output byte for byte; every
`tidepool` command line, inline command and option it shows is checked against the real
argument parser; every `ini` block loads with the real config loader. `docs/MAC-CHECKS.md`
lists every check only Dan's Mac can do (38 checks: I1–I7, H1–H4, L1–L3, A1–A7, T1–T16, F1), each with the
source it came from, the exact commands or clicks, what to expect, and what to report; a
test proves each check is complete in form and that every Mac check of steps 01–08, D23 and
open questions 6 and 9 is covered.

## 2. Findings

### Read

- `CLAUDE.md`, `PLAN.md` (conventions, brief 09), `docs/DESIGN.md` (all),
  `docs/SANDY-CONTRACTS.md`, `steps/01`–`08` (every Mac-check section and every "not
  checkable here" note), `README.md`, `install.sh`, and the code at `c251964`:
  `tidepool/{cli,attach,listing,gather,config,iterm_files,iterm_tabs}.py`,
  `tests/fakes/{__init__,fake_host}.py`, `tests/test_list_cli.py`, `tests/fixtures/README.md`,
  `.github/workflows/check.yml`. `make check`: 481 tests, OK (Python 3.13 here).
- No existing test reads `README.md` (grepped); the new test is the first.

### Where the Mac checks come from

| Source token | Plan section | Items |
|---|---|---|
| `01.7` | step 01 §7 "For Dan" | real `--print-state light` per host kind, compared with fixtures; sanitised samples |
| `02.7` | step 02 §7 | real `started_at` accepted (no host warning), UTC with `Z` |
| `03.7.1`–`03.7.5` | step 03 §7 checks 1–5 | `list`; `list --json` all ok; Docker on a remote Mac's non-interactive SSH `PATH`; a down host; shell noise |
| `04.7.1`–`04.7.6` | step 04 §7 checks 1–6 | detach exit 3; network drop; **displaced client's exit code**; placeholder; local host; killed ssh |
| `05.7` | step 05 §7 optional | a group heading and `--display-name slug` |
| `06.M1`–`06.M9` | step 06 §7.2 | profiles written; Profiles menu; **profile keys from iTerm2's source (M3)**; window and groups; refresh; ended session; failed host; hand nesting; version and GUID/name fallback |
| `07.K1`–`07.K8` | step 07 §7.2 | script ready; bind; new session; double press; **key and terminal together (BSD `flock`)**; failure alert; **ssh from the script's environment (SSH agent)**; restart |
| `08.I1`–`08.I7` | step 08 §7.1 | from `build`; from a clone; one-liner from `main`; working command; script picked up; config untouched; stock Python |
| `D23` | design D23, §5 item 5 | file-windows test |
| `Q6`, `Q9` | design §5 items 6 and 9 | a dead client in the count after a drop; tab titles |
| `new` | this plan | T13 local host from the key, T14 local-host tab |

Steps 01–03's plans have no Mac checks beyond the ones listed. The checks in the old
plans were written for a checkout (`python3 -m tidepool`); the installer now exists, so the
list installs first and uses `tidepool`. Step 06's M4 ran the script from the Scripts menu
to apply the layout; since step 07 that only registers the function (README, §3.5), so the
first window comes from the key (T5).

### BSD `flock`

CI already runs the whole suite on `macos-15` at Python 3.9 (`.github/workflows/check.yml`;
only 3.x is excluded on macOS), including `tests/test_refresh_lock.py`, so `fcntl.flock`'s
behaviour on macOS is proved there. T11 still exercises it with the real key and terminal.

### iTerm2 and VS Code documentation (fetched with `curl`, 2026-12-08)

- **Profiles > Advanced, Semantic History** (`iterm2.com/documentation-preferences-profiles-advanced.html`):
  Cmd-click opens a file. *Run command…* substitutes `\1` file name, `\2` line number,
  `\3`/`\4` text before/after the click, `\5` working directory. "*Always run command…* is
  like *Run command…*, but takes effect even if the object clicked on is not an existing
  filename." *Run command…*, *Run coprocess…* and *Send text…* "take effect only when the
  clicked text is the path of an existing file or directory." So a path inside a remote
  session (not on the Mac) needs **Always run command…**; the default (*Open with default
  app*) should do nothing for a remote path, and open the file for a local-host session
  (the workspace exists on the Mac). Planned into F1.
- **Dynamic Profiles** (`iterm2.com/documentation-dynamic-profiles.html`): "The only way to
  change a dynamic profile is to modify its parent profile or to modify the property list
  file"; a dynamic profile inherits unspecified attributes from the default profile; **Save
  Profile as JSON** is under Settings > Profiles > Other Actions (the export T3 uses).
  Therefore F1 uses an ordinary test profile, not a tidepool profile (editing one in
  Settings is not possible), and does not touch the default profile.
- **VS Code, "Connect to a remote host from the terminal"** (`microsoft/vscode-docs`,
  `docs/remote/troubleshooting.md`): `code --remote ssh-remote+remote_server /code/my_project`;
  "If it has a file extension, it is considered a file"; `--goto` forces a file. F1 clicks a
  path with an extension (`README.md`).
- Not documented anywhere found: what Cmd-click does when the remote tmux has mouse
  reporting on, and whether `\1` is shell-quoted. F1 records both.

### README errors found (fixed by this step)

- "`WORKSPACE` the absolute path shown by `tidepool list`": `list` shows a short path
  (`~/dev/sandy`), which a shell on the Mac would expand to the **Mac's** home. The full
  path is `workspace_path` in `tidepool list --json`. The rewrite says so.
- The status box still describes the project in build-step terms; it goes.

### The README examples run here (prototype, 2026-12-08)

A scratch run with the fakes (`tests/fakes.FakeHosts`), the config and print-state
documents of 4.2, config at `$HOME/.sandy/tidepool.conf`, `TZ=UTC`, stdin `/dev/null`,
printed exactly this (HOME replaced by `/Users/user`); every command exited 0 and no line
has trailing white space:

```
$ tidepool list
NAME            HOST    WORKSPACE       AGENTS        CLIENTS  STARTED
[sandy]
sandy @ host-a  host-a  ~/dev/sandy     claude        1 !      2026-12-08 09:30
sandy @ host-b  host-b  ~/dev/sandy     claude        0        2026-12-07 16:00
tidepool        mac     ~/dev/tidepool  claude,codex  0        2026-12-08 08:15
[sandy/ui]
sandy-ui        host-a  ~/dev/sandy-ui  claude        0        2026-12-08 10:05
[no group]
scratch         host-b  ~/scratch       unknown       0        2026-12-08 11:45

! a client is attached: opening that session from tidepool will displace it (the last attach wins)
$ tidepool iterm
wrote 5 profiles to /Users/user/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json
wrote the tab layout to /Users/user/Library/Application Support/tidepool/iterm-layout.json
$ tidepool attach --placeholder --name 'sandy @ host-a' --started-at 2026-12-08T09:30:00Z --attached-clients 1 -- host-a /home/user/dev/sandy
session    sandy @ host-a
host       host-a
workspace  /home/user/dev/sandy
started    2026-12-08 09:30
clients    1 !

! a client is attached: opening that session from tidepool will displace it (the last attach wins)

Press Enter to attach, or Ctrl-D to leave.
$ tidepool --version
tidepool 0.1.0
```

`--display-name slug` gave `sandy-1a2b3c4d @ host-a`, `sandy-1a2b3c4d @ host-b`,
`tidepool-4c5d6e7f`, `sandy-ui-5e6f7a8b`, `scratch-9a8b7c6d`. The minimal print-state
documents (only the fields tidepool reads) parse. The H1 comparison script (5.3) was also
run here on two fixtures and printed one row per field.

### Dead ends

- **Comparing README output with a hand-kept golden file**: two copies drift. The README
  is the golden; the test reads it.
- **Concatenating the README's `ini` blocks into one config**: two blocks both have
  `[tidepool]`, and `configparser` (strict) rejects a duplicate section. One block is the
  worked example and equals a fixture file; every other block is loaded on its own.
- **`<alias>`-style placeholders in commands**: `shlex` with `punctuation_chars` reads `<`
  as a redirection, and a pasted command would too. Placeholders in commands are
  UPPERCASE words (`ALIAS`, `WORKSPACE`, `LOCAL`), as the README already does
  (`HOST WORKSPACE`).
- **Running the README's `sh` blocks**: they contain `curl | bash`, `mkdir`, `cp` into
  `~/Library`. Only `console` blocks are run, and only `tidepool` commands may appear in
  them.
- **Background waits**: nothing in this step waits on a background process; do not add
  one, and never a `pgrep -f` loop.
- **Never run `ssh`, `sandy`, `tmux`, `docker`, iTerm2 or `code` here**, not even for help.

### Not checkable here

Everything in `docs/MAC-CHECKS.md`, by definition. The expected texts in it are taken from
the code at `c251964` (messages quoted in 5.3), not from the old plans.

## 3. Files

| File | Change |
|---|---|
| `README.md` | Rewritten (4.1). |
| `docs/MAC-CHECKS.md` | New: the check list (4.3, 5.3). |
| `tests/test_docs.py` | New: README transcripts, commands, options, config blocks, content; MAC-CHECKS form and coverage (section 6). |
| `tests/fixtures/readme/tidepool.conf` | New: the README's worked-example config, byte-equal to one README `ini` block. |
| `tests/fixtures/readme/host-a.json`, `host-b.json`, `mac.json` | New: minimal schema-4 `--print-state light` documents behind the examples (4.2). |
| `tests/fixtures/README.md` | Add a `readme/` section: what the files are, that they are invented (not spec-derived, not real), and that changing them means updating the README's examples. |
| `docs/DESIGN.md` | Already edited by the planner (pointers, see top). The implementer changes it only if a check ID changes. |

Nothing in `tidepool/`, `install.sh`, `.github/` or `.claude/` changes. No existing test
changes.

## 4. Interfaces

### 4.1 README layout

Sections, in this order (headings are the implementer's wording; content is required):

1. **Intro** (keep the current two paragraphs).
2. **Install**: the one-liner; what it writes; the four `TIDEPOOL_*` settings; update;
   remove (moved here from the current text, kept accurate to §3.6).
3. **Configure**: the worked-example config (the one `ini` block equal to
   `tests/fixtures/readme/tidepool.conf`), then the rules for hosts, `local`, `sandy`,
   `timeout`, `display_name` and `[group PATH]`/`match` (current text, §3.2 and §3.4),
   comments, SSH must work without prompts (`BatchMode`). Further `ini` snippets are
   allowed; each must load on its own (6.2).
4. **List your sessions**: a `console` block with `$ tidepool list` and its output; a
   `console` block with `$ tidepool list --display-name slug` and its output; `--json`
   (in an `sh` block, no output shown); the columns, `unknown`, the `!` mark and legend;
   host problems on stderr; exit statuses 0/1/2/130.
5. **Open sessions in iTerm2**: one-time setup in order (Enable Python API; `tidepool
   iterm` once, shown as a `console` block with its output; the script in
   `Scripts/AutoLaunch`, put there by the installer, with the manual copy for when iTerm2
   had not run; bind the key to `tidepool_refresh()`); what a refresh does (current text:
   new tabs, groups, carried hosts, ended sessions, the lock, failures and the alert);
   the files `iterm` writes; its options; profile name vs tab title.
6. **Attach from a terminal**: a `console` block with the placeholder example of 2 and
   its output (stdin is not a terminal in the test, so the block shows exactly what is
   printed before Enter); how to get `WORKSPACE` (`workspace_path` from `tidepool list
   --json`, not the short path); reconnect policy and delays; when it stops; exit
   statuses; ssh options.
7. **The last attach wins** (its own section, linked from 4, 5 and 6): opening a session
   from tidepool, by pressing Enter in a tab or by `tidepool attach`, displaces any client
   already attached to it, such as a terminal you left open; there is no mirroring; the
   signs that a client is attached (`!` in `list`, ` (attached)` in the profile name,
   the badge line, the placeholder warning).
8. **Troubleshooting** (current four kinds, plus: `Docker is not reachable on this host`,
   `timeout`, the refresh alert, a host that answers in a terminal but not from the key:
   see `docs/MAC-CHECKS.md` T13).
9. **Not planned** (keep).
10. **Development**: run from a checkout with `python3 -m tidepool ...`; `make check`;
    `docs/DESIGN.md` (decisions), `docs/MAC-CHECKS.md` (checks for a real Mac).

The README uses `tidepool` (installed) everywhere except in Development. Host names are
`host-a`, `host-b`, `mac`; paths `/home/user/...`, `/Users/user/...`.

### 4.2 Example fixtures (`tests/fixtures/readme/`)

`tidepool.conf` (exactly; it is also the README's worked example, so comments may be added
to both as long as they stay byte-equal):

```ini
[tidepool]
# optional: seconds to wait for each host (default 10)
timeout = 10

[host host-a]

[host host-b]
# optional: where sandy is on that host (default ~/.local/bin/sandy)
sandy = /opt/sandy/bin/sandy

# the Mac tidepool runs on: sandy is run directly, no SSH
[host mac]
local = yes

# the first group (in file order) with a matching pattern wins
[group sandy/ui]
match = sandy-ui

[group sandy]
match = sandy tidepool
```

Print-state documents: JSON, 2-space indent, each `{"schema_version": 4, "host_id": H,
"host_id_source": "hostname", "docker_reachable": true, "sandboxes": [...],
"running_containers": [...]}`. Sandbox entries have `name`, `workspace_path`,
`workspace_exists: true`, `agents`, `last_used_at: "2026-12-08T09:00:00Z"`; container
entries `name: "sandy-" + sandbox`, `sandbox`, `daemon: true`, `attached_clients`,
`started_at`, `updated_at: null`.

| File | `host_id` | Sandboxes (name, workspace, agents) | Running (sandbox, clients, started_at) |
|---|---|---|---|
| `host-a.json` | `host-a` | `sandy-1a2b3c4d` `/home/user/dev/sandy` `["claude"]`; `sandy-ui-5e6f7a8b` `/home/user/dev/sandy-ui` `["claude"]`; `notes-0f1e2d3c` `/home/user/dev/notes` `["claude"]` (not running) | `sandy-1a2b3c4d` 1 `2026-12-08T09:30:00Z`; `sandy-ui-5e6f7a8b` 0 `2026-12-08T10:05:00Z` |
| `host-b.json` | `host-b` | `sandy-1a2b3c4d` `/home/user/dev/sandy` `["claude"]`; `scratch-9a8b7c6d` `/home/user/scratch` `null` | `sandy-1a2b3c4d` 0 `2026-12-07T16:00:00Z`; `scratch-9a8b7c6d` 0 `2026-12-08T11:45:00Z` |
| `mac.json` | `mac` | `tidepool-4c5d6e7f` `/Users/user/dev/tidepool` `["claude", "codex"]` | `tidepool-4c5d6e7f` 0 `2026-12-08T08:15:00Z` |

The same slug on two hosts is deliberate (same path, same slug: CLAUDE.md), and shows the
` @ host` disambiguation.

### 4.3 `docs/MAC-CHECKS.md` format

```markdown
# Mac checks
(intro: what this is; when to run what — before promotion I1 or I2 then H1–F1, after
promotion I6 and I7; prerequisites; placeholders; how to report)

## Install
### I1. Install from build before promotion
**Source:** 08.I1
**Run:**
```sh
...
```
**Expect:** ...
**If not:** ...   (optional: what to report and where)

... one `### ID. Title` section per check ...

## Results
| Check | Result |
|---|---|
| I1 | |
...
```

Rules the test enforces (6.4):

- A check is a level-3 heading matching `^### ([A-Z][0-9]+)\. \S` ; IDs are unique.
- Its section (up to the next `##`/`###` heading) contains a line starting
  `**Source:**`, a line starting `**Run:**`, and a line starting `**Expect:**`. *Run* is
  followed by a fenced block or a numbered list of clicks (for UI-only steps), and every
  command in a fenced block is copy-pasteable for zsh.
- `**Source:**` is followed by comma-separated tokens from the vocabulary in 6.4.
- The `## Results` table has exactly one row per check ID, in document order.
- Placeholders in commands are UPPERCASE words: `ALIAS` (a remote host alias), `LOCAL`
  (the local host's alias), `WORKSPACE` (a full `workspace_path` from `tidepool list
  --json`), `CLONE` (a clone of tidepool). Expected output writes the home folder as
  `/Users/YOU`.
- Each `tidepool` command in a fenced block starts its own line (not after `&&` or `;`),
  so the command-line test (5.2) checks it. L2's chain, for example, is written as two
  lines: the `cp`/`printf` line, then `time tidepool list --config /tmp/tp-down.conf; echo "exit=$?"`.

## 5. Behaviour and edge cases

### 5.1 Transcript rules (README `console` blocks)

- A `console` block is a fenced block whose info string is exactly `console`. Lines
  starting `$ ` are commands; the lines after one, up to the next `$ ` line or the end of
  the block, are its expected output. Every command must start `tidepool ` (or be
  `tidepool --version`); anything else in a `console` block fails the test, so nothing
  unrun can pose as verified.
- Each command is split with `shlex.split`, the leading `tidepool` replaced by
  `[sys.executable, "-m", "tidepool"]`, run with `cwd` = repository root, stdin
  `/dev/null`, a 60 s timeout, in one shared environment for the whole README (blocks run
  in document order):
  `FakeHosts` with `host-a` and `host-b` as `scripted` remotes whose `stdout_file` is the
  fixture, the local sandy (`add_local_sandy(stdout_file=...)`) serving `mac.json`, the
  config copied to `$HOME/.sandy/tidepool.conf` (the default location; neither
  `TIDEPOOL_CONFIG` nor `SANDY_HOME` is set), and `TZ=UTC`.
- Actual output is stdout followed by stderr, with every occurrence of the temporary
  `HOME` replaced by `/Users/user`. Expected output is the block lines joined with `\n`
  plus a final `\n` (empty if there are no lines). They must be equal, and the exit status
  must be 0. A failure message shows both texts.
- The README says once, beside the first example, that the times are shown in the Mac's
  local time and the examples use UTC.
- Required coverage: the console blocks together contain `tidepool list`, `tidepool list
  --display-name slug`, `tidepool iterm`, a `tidepool attach --placeholder ...` and
  `tidepool --version`; the `list` example includes a session with an attached client, so
  the legend (the displacement warning) is in a verified example.
- Markdown parsing: a fence is a line whose left-stripped text starts with three
  backticks; the info string is the rest of that line, stripped; the block ends at the
  next line whose stripped text is three backticks; content lines lose the opening fence's
  indentation. Inline code spans are `` `...` `` on one line, outside fences.

### 5.2 Commands and options shown

- **Command lines** are lines of `sh` and `console` fenced blocks, in README.md and
  docs/MAC-CHECKS.md, that after dropping a leading `$ `, leading `NAME=value` words and a
  leading `time`, start with `tidepool` or `python3 -m tidepool`. Each is tokenised with
  `shlex.shlex(line, posix=True, punctuation_chars=True)` (`whitespace_split = True`,
  comments on), cut at the first token made only of `|&;<>()`, and the words after the
  program are passed to `build_parser().parse_args(...)`. It must not raise
  `SystemExit`, except with code 0 for `--help`/`--version`. Redirect stderr during the
  call so argparse's messages are captured into the failure message.
- **Inline commands** are inline code spans starting `tidepool ` (synopses may contain
  `[`, `{`, `...`): the first word after `tidepool` not starting with `-` or `[` must be a
  subcommand (if there is one), and every `--word` in the span must be an option string of
  that subcommand, or of the top-level parser when there is no subcommand.
- **Option spans** are inline code spans that start with `--` (`--display-name slug`,
  `--config PATH`, `--name=X`): the option name must be an option of some tidepool parser
  (top level or any subcommand), or one of the sandy options the docs mention:
  `--attach`, `--workspace`, `--print-state`, `--print-version`, `--start`, `--stop`,
  `--update-sessions`. Nothing else.
- Option strings are read from the parsers: the top-level `build_parser()` and each
  `choices` value of its `argparse._SubParsersAction`, via `_option_string_actions` keys.
  These are private argparse names, stable from 3.9 to 3.13; acceptable in a test.
- **Environment names**: every `TIDEPOOL_[A-Z_]+` in README.md must occur in `install.sh`
  or in a file under `tidepool/`.

### 5.3 The check list (content of `docs/MAC-CHECKS.md`)

The implementer writes each check from the summary below, with exact commands and
expected texts. Expected messages are copied from the code (file noted), not from older
plans. "Report" means: write it under Results and bring it to the operator; with real
host, user and path names replaced before anything is committed.

**Intro.** Prerequisites: each `ALIAS` works with `ssh -o BatchMode=yes ALIAS true` (exit
0, no prompt); sandy on every host; some `sandy --start` sessions running; iTerm2 installed
and started once; `~/.sandy/tidepool.conf` written as in the README. Order: before
promotion of `build` to `main`, I1 (or I2), then H1 onwards; after promotion, I6 and I7.
The checks change nothing on the hosts except A2 (network off on the Mac), A3 (a second
attach), T6/T7 (`sandy --start`/`--stop` of a scratch session), which say so.

**Install**

- **I1** (`08.I1`) Before promotion: `curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh | TIDEPOOL_REF=build bash`, then `tidepool --version`. Expect lines `tidepool: installing from https://github.com/rappdw/tidepool/archive/build.tar.gz`, `tidepool: using Python 3.x.y at /usr/bin/python3` (or Homebrew's), `tidepool: installed tidepool 0.1.0 at /Users/YOU/.local/bin/tidepool` (`updated` on a re-run), the iTerm2 script line (`installed the iTerm2 script at .../Scripts/AutoLaunch/tidepool_tabs.py; ...`, or `iTerm2 not found ...`), the config line, `tidepool: next: run tidepool iterm once, ...`; exit 0; then `tidepool 0.1.0` (`install.sh`).
- **I2** (`08.I2`) Alternative to I1, from a clone: `cd CLONE && git checkout build && git pull && TIDEPOOL_LOCAL_INSTALL=. bash install.sh`. Same, first line `tidepool: installing from /path/to/CLONE`.
- **I3** (`08.I4`) New terminal: `command -v tidepool` → `/Users/YOU/.local/bin/tidepool`; `tidepool --version`; if the installer printed the `PATH` note, add the line first.
- **I4** (`08.I6`) Config untouched: `ls -lT ~/.sandy/tidepool.conf` before and after re-running I1/I2 (or I6): same size and time.
- **I5** (`08.I7`) Stock Python: `TIDEPOOL_PYTHON=/usr/bin/python3` with I1's or I2's command; `using Python 3.9.x at /usr/bin/python3`; `tidepool list` works (L1). Record the version.
- **I6** (`08.I3`) After promotion: `curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash`, twice. Second run: `tidepool: updated tidepool 0.1.0 at ...` and `tidepool: the iTerm2 script at ... is up to date`. Before promotion the same line stops with `tidepool: error: ... is not a tidepool source (no tidepool/...)`: that only means `main` has not been promoted.
- **I7** (`08.I5`) After any install: `tidepool iterm` once, then `python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/Library/Application Support/tidepool/iterm-layout.json")))["refresh_argv"][0])'` → `/Users/YOU/.local/bin/tidepool`. (A layout written from a checkout keeps the checkout command until `iterm` runs again.)

**Hosts and sandy's output**

- **H1** (`01.7`) For one host of each kind (the Mac itself, the Spark, the Proxmox VM): `ssh ALIAS '~/.local/bin/sandy --print-state light' > /tmp/ps-ALIAS.json; echo $?` (for the Mac: `~/.local/bin/sandy --print-state light > /tmp/ps-LOCAL.json`), then from `CLONE` the field comparison below with the Linux fixture `light-two-sessions.json` or the macOS fixture `light-spec-example.json`. Expect exit 0, `schema_version 4`, every field's *real* column a type the fixture shows (or `NoneType`), none `absent`, `started_at` values like `2026-12-08T09:30:00Z`. Report any `absent` or new type (a fixture or sandy question, D2). Optional: send one sanitised sample per kind for `tests/fixtures/print-state/light-real-KIND.json`. The comparison (checked here, Python 3.9 syntax):

  ```sh
  python3 - tests/fixtures/print-state/light-two-sessions.json /tmp/ps-ALIAS.json <<'EOF'
  import json, sys
  NEED = {"": ["schema_version", "host_id", "host_id_source", "docker_reachable",
               "sandboxes", "running_containers"],
          "sandboxes": ["name", "workspace_path", "workspace_exists", "agents", "last_used_at"],
          "running_containers": ["name", "sandbox", "daemon", "attached_clients",
                                 "started_at", "updated_at"]}
  def kinds(doc):
      out = {}
      for where, keys in NEED.items():
          items = [doc] if not where else (doc.get(where) or [])
          for k in keys:
              out[(where + "." + k).lstrip(".")] = sorted(
                  {type(i[k]).__name__ for i in items if k in i}) or ["absent"]
      return out
  fixture, real = (kinds(json.load(open(f))) for f in sys.argv[1:])
  doc = json.load(open(sys.argv[2]))
  print("schema_version", doc.get("schema_version"))
  for k in fixture:
      print("%-36s fixture %-16s real %s" % (k, ",".join(fixture[k]), ",".join(real[k])))
  for c in doc.get("running_containers") or []:
      print("started_at", c.get("started_at"))
  EOF
  ```
  (A host with no running sessions shows `absent` for the container fields; run it where a session runs.)
- **H2** (`02.7`, `03.7.2`) `tidepool list --json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(h["alias"], h["status"], h["docker_reachable"], h["warnings"], (h["error"] or {}).get("message")) for h in d["hosts"]]; print(len(d["sessions"]), "sessions")'`. Expect one line per host `ALIAS ok True [] None`, and the session count you expect. A warning `started_at ... is not an ISO-8601 time` → report (D2).
- **H3** (`03.7.3`) Only for a **remote** host that is a Mac: if H2 shows `ALIAS ok False` while sessions run there, Docker is not on that host's non-interactive SSH `PATH`. Report; do not change `PATH` in shell files for tidepool's sake (D2). Expect `True`.
- **H4** (`03.7.5`) For any host H2 shows as `error`: the kind and message tell what happened (README Troubleshooting): `not-json` with `starting: ...` (shell start-up output: keep `~/.bashrc`/`~/.zshenv` quiet when not interactive), `sandy-failed` with sandy's bash-5 advice on a Mac host, `sandy-not-found` (set `sandy = ...`). Expect no host in error; record any message (sanitised).

**`tidepool list`**

- **L1** (`03.7.1`) `tidepool list; echo "exit=$?"`. Expect one row per running `sandy --start` session on every host, times in the Mac's local time, `!` on sessions attached elsewhere (and the legend), no other stderr lines, `exit=0`.
- **L2** (`03.7.4`) `cp ~/.sandy/tidepool.conf /tmp/tp-down.conf && printf '\n[host nowhere-x]\n' >> /tmp/tp-down.conf && time tidepool list --config /tmp/tp-down.conf; echo "exit=$?"`. Expect `tidepool: nowhere-x: unreachable: ssh could not reach the host (exit 255): ssh: Could not resolve hostname nowhere-x: ...` (`tidepool/gather.py`, `tidepool/listing.py`), every other host's rows, `exit=1`, finished within the timeout (10 s by default). The real config is not changed.
- **L3** (`05.7`) Copy the config as in L2, append `[group trial]` and `match = BASENAME` (a running workspace's last path part), run `tidepool list --config /tmp/tp-group.conf`: a `[trial]` heading above that session, `[no group]` above the rest; `tidepool list --display-name slug` shows sandbox slugs.

**`tidepool attach`** (from a plain terminal, not a tidepool tab; `WORKSPACE` from H2's JSON: `tidepool list --json | grep workspace_path`)

- **A1** (`04.7.1`) `tidepool attach -- ALIAS WORKSPACE`; detach with sandy's tmux detach key. Expect `tidepool: ALIAS: detached; the session is still running`, `echo $?` → `3`.
- **A2** (`04.7.2`) Attach; turn Wi-Fi off for about a minute. Within about 45 s: `tidepool: ALIAS: ssh exited with status 255; reconnecting in 1 s (Ctrl-C to stop)`, then 2, 4, 8, 15 s lines. Wi-Fi on: it reattaches by itself within about 15 s, scrollback intact. Then once more, and press Ctrl-C during a wait: `tidepool: interrupted`, exit 130, terminal usable.
- **A3** (`04.7.3`) **Displacement.** Attach with tidepool in one terminal; in another, `ssh -t ALIAS '~/.local/bin/sandy --attach --workspace WORKSPACE'`. Expect the first to print `tidepool: ALIAS: detached; the session is still running` and exit 3, **not** reconnect. If it reconnects (the two would take the session from each other), record the status line it printed and report it: a question for sandy (D2).
- **A4** (`04.7.4`) `tidepool attach --placeholder --name test --started-at 2026-12-01T08:00:00Z --attached-clients 1 -- ALIAS WORKSPACE`: the placeholder (as in the README) with `started    2026-12-01 HH:MM` in local time and the warning; Enter attaches. Run again, press Ctrl-D: exit 0, nothing attached (`tidepool list` shows the count unchanged).
- **A5** (`04.7.5`) `tidepool attach -- LOCAL WORKSPACE` for a session on the Mac: attaches without SSH.
- **A6** (`04.7.6`) While attached, from another terminal: `ps -axo pid,command | grep '[s]sh -t -o ServerAlive'`, then `kill -9 PID` with the PID it shows. Expect a readable `tidepool: ALIAS: ssh was killed by signal 9; reconnecting in 1 s (Ctrl-C to stop)` (not staircased) and a reattach.
- **A7** (`Q6`) Record only. After A2's reattach, run `tidepool list` in another terminal at once, then every 30 s for 3 minutes: note that session's CLIENTS. `1` means the dead client is gone; `2` means it lingers (and for how long). This informs open question 6.

**iTerm2** (Settings > General > Magic > Enable Python API on)

- **T1** (`06.M1`) `tidepool iterm; echo "exit=$?"`. Expect `wrote N profiles to /Users/YOU/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json`, `wrote the tab layout to /Users/YOU/Library/Application Support/tidepool/iterm-layout.json`, `exit=0`, no iTerm2 error alert.
- **T2** (`06.M2`) Profiles menu: a `tidepool` submenu, one submenu per group (`sandy` holding `ui` for `sandy/ui`), `no group` for the rest; profiles named by workspace; attached ones end ` (attached)`.
- **T3** (`06.M3`) Settings > Profiles, select a grouped tidepool profile, Other Actions > Save Profile as JSON. Expect the saved JSON to contain `"Tags"`, `"Badge Text"`, `"Use Tab Color"`, `"Tab Color"` (with `Red/Green/Blue/Alpha Component`, `Color Space`) with tidepool's values (compare `python3 -m json.tool "$HOME/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json"`), and the tab shows the badge and colour. If export is not offered for dynamic profiles, record that. Report any key iTerm2 wrote differently.
- **T4** (`07.K1`, `08.I5`) Restart iTerm2 (or Scripts > AutoLaunch > `tidepool_tabs.py`). Scripts > Manage > Console shows `tidepool: ready; bind a key to the script function tidepool_refresh()`; no window opens. No copy at `~/Library/Application Support/iTerm2/Scripts/tidepool_tabs.py` (`ls` it: no such file).
- **T5** (`07.K2`, `06.M4`, `06.M9`) Settings > Keys > Key Bindings > `+`, an unused shortcut (e.g. Ctrl-Opt-Cmd-R), action *Invoke Script Function*, `tidepool_refresh()`. Press it. Expect within the host timeout: console `wrote N profiles ...` and `tidepool: opened N tab(s) (M by profile name), created G group(s), moved ..., ungrouped ..., failed 0`; one window with tabs in the left bar under chips named by group path (`sandy`, `sandy/ui` beside it), coloured, ungrouped last; each tab shows the placeholder and attaches only on Enter; a workspace with a space (if any) attaches. Record `M` (0: tabs opened by GUID; otherwise by name) and the iTerm2 version (iTerm2 > About).
- **T6** (`06.M5`, `07.K3`) On a host, `sandy --start` a scratch session; press the key. Its tab appears in the **same** window, in its group, at the placeholder; a tab you had attached stays attached (no reconnect line). Stop the scratch session afterwards with `sandy --stop` (or keep it for T7).
- **T7** (`06.M6`) `sandy --stop` that session (attached in its tab first); press the key. Its profile is gone from the Profiles menu, its tab stays, showing `tidepool: ALIAS: no session for WORKSPACE: it has ended or was never started`; close it.
- **T8** (`06.M7`) Wi-Fi off; in a terminal `tidepool iterm; echo "exit=$?"` (no options, so the key's command is unchanged). Expect for each remote host `tidepool: ALIAS: unreachable: ...` and `tidepool: ALIAS: did not answer; kept N sessions last seen YYYY-MM-DD HH:MM`, `exit=1`, their profiles still in the menu. Wi-Fi on, run it again: `exit=0`.
- **T9** (`06.M8`) Drag the `sandy/ui` chip into `sandy` (Move Group Into); press the key. The nesting stays.
- **T10** (`07.K4`) Press the key twice quickly. Console: `tidepool: a refresh is already running; this one is skipped` once, one summary line.
- **T11** (`07.K5`) `tidepool iterm` in a terminal and press the key while it runs. One prints `tidepool: iterm: another refresh is running; waiting for it to finish`; both finish; no Dynamic Profiles error. (macOS `flock`; CI covers it too.)
- **T12** (`07.K6`) `mv ~/.sandy/tidepool.conf ~/.sandy/tidepool.conf.off`; press the key. Alert `tidepool refresh failed` with `tidepool iterm exited with status 2` and the `no such file` line. `mv ~/.sandy/tidepool.conf.off ~/.sandy/tidepool.conf`.
- **T13** (`07.K7`, `new`) After a key press, the console shows no line naming a host (no `unreachable`, `Permission denied`, `did not answer`, `Docker is not reachable`) for any host that L1 lists from a terminal. If a remote host fails only from the key: iTerm2's script environment lacks your SSH agent; record the line. If **the local host** shows `Docker is not reachable` or `sandy-failed` only from the key: the script's `PATH` lacks `docker` (or Homebrew bash); record the line and report; do not work around it.
- **T14** (`new`) Open the tab of a session on the Mac itself and press Enter: it attaches. If it prints a sandy or Docker error instead, record it and report (same cause as T13).
- **T15** (`07.K8`) Quit iTerm2 and reopen it; without starting anything by hand, press the key: it refreshes. Record the iTerm2 version.
- **T16** (`Q9`) Record only: what a tidepool tab's title shows at the placeholder and once attached.

**File windows (D23)**

- **F1** (`D23`) `command -v code` (VS Code's shell command; install it from VS Code's command palette, "Shell Command: Install 'code' command in PATH", if missing). (a) In a tidepool tab attached to a **remote** session: `ls -d "$PWD"/README.md` (any file with an extension), Cmd-click the printed path; record what happens (expected: nothing, because the path is not on the Mac). (b) Settings > Profiles > `+` a profile named `file-window test`; Advanced > Semantic History > *Always run command…*, command `/usr/local/bin/code --remote ssh-remote+ALIAS \1` (use the path `command -v code` gave). Open a tab with that profile, run `tidepool attach -- ALIAS WORKSPACE`, print the path as in (a), Cmd-click it. Expect a VS Code window connected to `ALIAS` with that file open. Record: whether it opened; if not, what happened (nothing, wrong path, tmux took the click, a path with a space broke). Delete the test profile afterwards. (c) Optional: the same in a session on the Mac itself with the default profile settings: the file opens with its default app.

**Results**: a table with one empty row per check ID.

### 5.4 Other decisions

- The README keeps the D24 and "last attach wins" text accurate to the code: `list`
  legend, ` (attached)` names, the badge line `! N attached: opening displaces it`, the
  placeholder warning.
- The README must not promise anything §3 does not say (tab titles, nested groups by
  script, a timer).
- MAC-CHECKS commands never edit `~/.sandy/tidepool.conf` in place, except T12's
  move-and-restore; they use `--config /tmp/...` copies (L2, L3). They never pass options
  to `tidepool iterm` (that would change the key's recorded command, §3.5 `refresh_argv`).

## 6. Tests

All in `tests/test_docs.py` (new). Fakes: the existing `tests/fakes.FakeHosts` (fake `ssh`
and local sandy on a test-local `PATH`, temporary `HOME`); fixtures in
`tests/fixtures/readme/`. Nothing touches the network or a real home.

### 6.1 Brief criterion 1: commands, options and output in the README

| Test | Proves | Against |
|---|---|---|
| `ReadmeExamplesTest.test_console_examples_match_output` | Every `console` command (5.1) prints exactly the README's text and exits 0. One `subTest` per command. | real `tidepool` CLI; fake hosts |
| `ReadmeExamplesTest.test_console_commands_are_tidepool` | A `console` block holds only `tidepool` commands. | README text |
| `ReadmeExamplesTest.test_examples_cover_every_command` | The console commands include `list`, `list --display-name slug`, `iterm`, `attach --placeholder`, `--version` (5.1). | README text |
| `ReadmeExamplesTest.test_example_config_is_the_fixture` | Exactly one README `ini` block equals `tests/fixtures/readme/tidepool.conf`. | README text, fixture |
| `ReadmeCommandsTest.test_command_lines_parse` | Every command line in README.md and docs/MAC-CHECKS.md parses with `build_parser()` (5.2). Failure names the file, line and argparse's message. | real parser |
| `ReadmeCommandsTest.test_inline_commands_name_real_options` | Inline `tidepool ...` spans name real subcommands and options. | real parser |
| `ReadmeCommandsTest.test_option_spans_are_real` | Inline `--option` spans are tidepool options or the listed sandy options. | real parser |
| `ReadmeCommandsTest.test_ini_blocks_load` | Every `ini` block in the README loads with `tidepool.config.load_config` (written to a temp file; a block with no `[host ` section gets `\n[host host-x]\n` appended first). | real loader |
| `ReadmeCommandsTest.test_environment_names_exist` | Every `TIDEPOOL_*` name in the README occurs in `install.sh` or `tidepool/`. | source text |

### 6.2 Brief criterion 2: displacement is stated

| Test | Proves | Against |
|---|---|---|
| `ReadmeContentTest.test_last_attach_wins_stated` | Some paragraph of README prose (text between blank lines, outside fences) contains "last attach wins" (case-insensitive) and "displace", and a heading contains "last attach wins". | README text |
| (also) `test_console_examples_match_output` | The verified `list` and placeholder examples print the legend `... will displace it (the last attach wins)`. | real CLI |

### 6.3 Brief criterion 3: the Mac check list

| Test | Proves | Against |
|---|---|---|
| `MacChecksTest.test_every_check_is_complete` | Each `### ID. Title` section has `**Source:**`, `**Run:**`, `**Expect:**` lines (4.3); IDs unique. | doc text |
| `MacChecksTest.test_sources_cover_every_earlier_check` | The union of Source tokens includes every token in `REQUIRED` (below). | doc text |
| `MacChecksTest.test_source_tokens_known` | Every Source token is in `REQUIRED ∪ {"new"}`. | doc text |
| `MacChecksTest.test_results_table_matches_checks` | The Results table's first column equals the check IDs, in order. | doc text |
| `MacChecksTest.test_placeholders_are_uppercase` | No line of any fenced block in MAC-CHECKS matches `re.search(r"<[a-z][a-z _-]*>", line)` (an angle-bracket placeholder); the H1 script contains none. | doc text |

`REQUIRED` (in the test, with a comment naming its source): `01.7`, `02.7`, `03.7.1` … `03.7.5`,
`04.7.1` … `04.7.6`, `05.7`, `06.M1` … `06.M9`, `07.K1` … `07.K8`, `08.I1` … `08.I7`, `D23`,
`Q6`, `Q9`. The brief's named topics map onto it: print-state per host kind `01.7`; `list`
against real hosts `03.7.1`; reconnect after a drop `04.7.2`; iTerm2 picking up and
refreshing profiles `06.M1`, `06.M5`; the refresh binding `07.K2`, `07.K3`; the installer
`08.I1`, `08.I3`; file windows `D23`. The extra items named by the orchestrator map as:
Docker on the non-interactive SSH `PATH` `03.7.3`; a displaced client's exit code `04.7.3`;
BSD `flock` `07.K5`; ssh from the script reaching the agent `07.K7`; the profile keys
`06.M3`.

The Mac checks themselves are proved only on the Mac; this step proves the list is
complete and well formed, not that the checks pass.

### 6.4 Planner's additional criteria

- The examples run at the documented default config location (`~/.sandy/tidepool.conf`),
  proving the README's location claim (`test_console_examples_match_output`'s
  environment).
- Every documented example exits 0 (same test).
- Every `ini` snippet is a valid config (`test_ini_blocks_load`).

### Mutations the verifier should try (each turns a named test red)

- Change `LEGEND` in `tidepool/listing.py` → `test_console_examples_match_output`.
- Rename `--display-name` to `--name-mode` in `cli.py` → `test_command_lines_parse`,
  `test_option_spans_are_real`.
- Add `` `--frobnicate` `` to README prose → `test_option_spans_are_real`.
- Add `timeout = 0` to a README `ini` block → `test_ini_blocks_load`.
- Delete check A3 from MAC-CHECKS → `test_sources_cover_every_earlier_check` and
  `test_results_table_matches_checks`.
- Remove `**Expect:**` from one check → `test_every_check_is_complete`.
- Delete the README's last-attach section → `test_last_attach_wins_stated`.

## 7. Verification

```sh
make check
python3 -m unittest -v tests.test_docs
git diff --name-status build | grep -v '^A'    # only M README.md, M docs/DESIGN.md, M tests/fixtures/README.md (and the orchestrator's PLAN.md/COUNT.jsonl)
git diff build -- 'tests/test_*.py' | grep '^-' | grep -v '^---'   # nothing: no existing test changed
grep -nE '/(Users|home)/[a-z]' README.md docs/MAC-CHECKS.md tests/fixtures/readme/* | grep -vE '/(Users|home)/user(/|\b)'   # no output
python3 -c "import ast; ast.parse(open('tests/test_docs.py').read(), feature_version=(3, 9))"
```

The verifier also reads `README.md` against `docs/DESIGN.md` §3 (no promise beyond it; the
README's prose claims that are not in a verified example, such as delays and file paths,
match §3.3, §3.5, §3.6), reads `docs/MAC-CHECKS.md` against 5.3 and the code's messages,
and runs the H1 comparison script from 5.3 on two fixtures to see it print.

**For Dan.** `docs/MAC-CHECKS.md` is the deliverable: run I1 (or I2) now, the rest after,
and I6–I7 after promoting `build` to `main`.

## 8. Deviations

- **`docs/DESIGN.md` edited by the planner** (§4 first bullet, §5 items 5, 6, 9): pointers
  to the checks and the Semantic History finding. No section 2 row, no contract changes.
- **Two checks not from any earlier plan** (T13's local-host half, T14): the iTerm2 script
  and profile commands run in iTerm2's environment, where a local sandy may not find
  `docker`. They record and report; nothing is worked around.
- **A6's command differs from step 04's** (`pkill -9 -f 'ssh -t -o ServerAlive'`): `pkill
  -f` matches any process whose command line contains the pattern, including the shell
  running it; the check finds the PID with `ps` and a bracketed `grep` pattern instead.
- **Old M4 is replaced by T5**: since step 07 the Scripts menu only registers the
  function; the first window comes from the key.
- **README examples use new, invented fixtures** (`tests/fixtures/readme/`) rather than the
  spec-derived ones, so the examples read like real use (`sandy`, `sandy-ui`, `tidepool`).

## 9. Out of scope

- Any change to tidepool's behaviour, including making `list` show full paths or `attach`
  accept a short one.
- Semantic History settings in tidepool's profiles (decided after F1, D23), tab titles
  (open question 9), `attach` warning by itself (open question 6).
- Running the Mac checks, committing real print-state samples, promoting `main`,
  registering tidepool as a consumer of sandy (operator).
- A CI change.
