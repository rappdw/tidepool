# tidepool

<p align="center"><img src="images/Tidepool.png" alt="tidepool mascot: an octopus gathering three hermit-crab shells, each with a terminal prompt, in a tide pool" width="320"></p>

See every [sandy](https://github.com/rappdw/sandy) session on every machine you run it on, and get into any of them in one step.

Sandy runs each coding agent in its own container, with a tmux session inside. With `sandy --start` sessions running on several hosts, you end up with a terminal per session and no single view of them. tidepool asks each host which sessions are running and gives you one list. The first front end is iTerm2: one profile per session, shown in a left-hand tab bar. Opening a profile attaches to the session and reattaches by itself after a network drop, such as moving between home and work wifi.

tidepool runs on your Mac and uses your own SSH configuration and keys. It needs only SSH access and sandy on each host; nothing is installed on the hosts. It can start a session for you (`tidepool start`), restart sessions you name (`tidepool restart`) and restore them after a reboot (`tidepool restore`), but never stops one for good.

**Read [The last attach wins](#the-last-attach-wins) before you open a session you are using elsewhere.**

## Install

On the Mac you run tidepool on (it needs `curl`, `tar` and Python 3.9 or later, which a Mac has once the Command Line Tools are installed):

```sh
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash
```

It downloads tidepool, copies the package to `~/.local/share/tidepool/lib/`, writes the command `~/.local/bin/tidepool`, and, when iTerm2 has run on this Mac, copies the iTerm2 script to `~/Library/Application Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py`. It writes nothing else: it never creates or changes your `tidepool.conf` (it tells you where to put your hosts), and never edits shell start-up files (if `~/.local/bin` is not on your `PATH` it prints the line to add). Nothing is installed on your hosts.

Settings are environment variables, set on the `bash` side of the pipe, for example `curl ... | TIDEPOOL_REF=build bash`:

- `TIDEPOOL_INSTALL_DIR`: where the command goes (default `~/.local/bin`; an absolute path).
- `TIDEPOOL_PYTHON`: the Python to run with (default `python3` on `PATH`; it must be 3.9 or later).
- `TIDEPOOL_REF`: the branch, tag or commit to download (default `main`).
- `TIDEPOOL_LOCAL_INSTALL`: install from a clone instead of downloading: `TIDEPOOL_LOCAL_INSTALL=. bash install.sh`. Not together with `TIDEPOOL_REF`.

**Update** with `tidepool upgrade`. It downloads the installer from `main` and runs it with the Python and the command folder of the current install, so the package and the command are replaced in place, after all the installer's checks. `tidepool upgrade --ref build` (a branch, tag or commit) installs something else, and a later plain `tidepool upgrade` goes back to `main`: tidepool does not remember where it was installed from. `tidepool upgrade --check` says whether an upgrade would change anything and installs nothing: exit 0 is up to date, 10 is update available, 1 is cannot tell (for example when GitHub's lookup limit of 60 an hour is reached). An install made before `upgrade` existed updates once with the one-liner above, which still works and is still the way to install the first time. If the iTerm2 script changed, restart it (or iTerm2). To see what is installed:

```console
$ tidepool --version
tidepool 0.11.0
```

A version with a `+` and a commit after it, such as `tidepool 0.11.0+dbcd20c`, means you installed a commit past the release, for example from `main` after a release, or from `build`. A local install with uncommitted changes adds `.dirty`.

**Remove** by deleting `~/.local/bin/tidepool` and `~/.local/share/tidepool/` (and the `AutoLaunch` script, and, if you want, the profiles and state folder written by `tidepool iterm`).

## Configure

Hosts are the SSH aliases you already use, listed in `tidepool.conf`. tidepool reads `--config PATH`, else `$TIDEPOOL_CONFIG`, else `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`. A worked example, used by every example below:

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

- `[host ALIAS]`: one section per host. `ALIAS` is the name you use with `ssh`, so your `~/.ssh/config` applies. The ssh that asks each host for its sessions (`list` and `iterm`) uses `BatchMode` and never prompts, so keys must work without a password: check with `ssh -o BatchMode=yes ALIAS true`.
- `local = yes`: the host is the machine tidepool runs on; sandy is run directly, with no SSH. Only one host may be local.
- `sandy = PATH`: where sandy is on that host (default `~/.local/bin/sandy`, since a non-interactive SSH command may not have it on `PATH`). The path is absolute or starts with `~/`; a path that needs quoting assumes a POSIX-like login shell (sh, bash, zsh) on that host.
- `timeout`, in `[tidepool]`: seconds to wait for each host (default 10).
- `display_name`, in `[tidepool]`: `workspace` (default) or `slug`; see below.
- `parent_profile`, in `[iterm]`: the name of an iTerm2 profile (as listed in Settings > Profiles). tidepool's profiles take their colours, font and everything else they don't set from it, instead of from iTerm2's default profile. Use it when your usual profile is not the default, for example when tidepool tabs come up with a light background while your own terminal is dark:

  ```ini
  [iterm]
  parent_profile = My Dark Profile
  ```
- `activity_poll`, in `[iterm]`: how often, in seconds, the iTerm2 script refreshes the agent state shown on tab titles (see "Agent activity on tabs"). `0` turns it off; otherwise 5 to 3600. Default 30:

  ```ini
  [iterm]
  activity_poll = 60
  ```
- `attach`, in `[iterm]`: `enter` (the default) or `select`. With `enter` a tidepool tab attaches when you press Enter in it. With `select` it attaches the first time you switch to it (see "Open sessions in iTerm2"); Enter still works, and Ctrl-D still leaves. A tab whose session ended attaches again the same way (Enter, or with `select` when you switch to it). It applies to tabs opened after the next refresh. The tab that is already shown when the window opens does not attach by itself: press Enter in it, or switch away and back.

  ```ini
  [iterm]
  # enter (default): a tab attaches when you press Enter in it
  # select: a tab attaches the first time you switch to it
  attach = select
  ```
- `max_document_mb`, in `[open]`: the largest document (in MB) that a Cmd-click copies from a remote host (default 100; 1 to 1024):

  ```ini
  [open]
  max_document_mb = 200
  ```
- `ungrouped_group`, in `[iterm]`: the name of the iTerm2 tab group that holds sessions in no group (default `misc`; see "Open sessions in iTerm2"). It is a group name like those below. A `[group]` with the same path is an error:

  ```ini
  [iterm]
  ungrouped_group = other
  ```
- `[group PATH]` with `match`: names a group (`sandy`, or nested `sandy/ui`; a parent needs no section of its own). `match` lists patterns separated by white space or continuation lines. A pattern without `/` is matched against the workspace's last path part; one with `/` must start with `/` or `*` and is matched against the whole workspace path. Matching is shell-style (`*`, `?`, `[...]`), case-sensitive, and `*` also matches `/`; write a space inside a pattern as `?` or `[ ]`. The host is not considered, so the same project on two hosts lands in one group. The first matching group in file order wins, so put specific groups before general ones. A session matching no group is ungrouped.

```ini
[tidepool]
# workspace (default) or slug
display_name = workspace

[group sandy]
match = sandy tidepool
        /home/*/dev/sandy-*
```

Comments are whole lines starting with `#` or `;`; inline comments are not supported. Any other section or key is an error that names the file and the problem.

## List your sessions

```console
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
```

Times are shown in your Mac's local time; the examples in this document use UTC. Session names are workspace names; where two sessions would share one, ` @ host` is added (the same workspace path gives the same sandbox name on every host).

```console
$ tidepool list --display-name slug
NAME                     HOST    WORKSPACE       AGENTS        CLIENTS  STARTED
[sandy]
sandy-1a2b3c4d @ host-a  host-a  ~/dev/sandy     claude        1 !      2026-12-08 09:30
sandy-1a2b3c4d @ host-b  host-b  ~/dev/sandy     claude        0        2026-12-07 16:00
tidepool-4c5d6e7f        mac     ~/dev/tidepool  claude,codex  0        2026-12-08 08:15
[sandy/ui]
sandy-ui-5e6f7a8b        host-a  ~/dev/sandy-ui  claude        0        2026-12-08 10:05
[no group]
scratch-9a8b7c6d         host-b  ~/scratch       unknown       0        2026-12-08 11:45

! a client is attached: opening that session from tidepool will displace it (the last attach wins)
```

**Agent activity.** When sandy reports what a session's agents are doing (it does so from a release that publishes the `activity` field; before that nothing changes), `list` gains an `ACTIVITY` column, last: the state and when it began, in your Mac's local time, with the date added when that is not today. It is blank for a session whose state is unknown, and the column is left out when no session has one. There are no durations: the text does not refresh while it is shown, so it holds a time, not "12 minutes ago". The states are `waiting` (for you), `working`, `idle` and `ended`.

```text
NAME     HOST    WORKSPACE      AGENTS  CLIENTS  STARTED           ACTIVITY
project  host-a  ~/dev/project  claude  0        2026-12-08 09:30  waiting since 13:02
scratch  host-b  ~/scratch      claude  0        2026-12-07 16:00  idle since 08:40
other    host-b  ~/dev/other    codex   0        2026-12-08 11:45
```

For the merged JSON document instead of the table (it carries the full `workspace_path` of every session):

```sh
tidepool list --json
```

- A value sandy did not report is shown as `unknown`.
- A `!` in the CLIENTS column means a client is attached to that session (see [The last attach wins](#the-last-attach-wins)).
- When any session is in a group, rows are listed in blocks headed `[group]`, `[group/sub]`, then `[no group]`.
- A host that is down, slow, lacks sandy or prints noise is reported on stderr, one line each, and the other hosts are still listed.
- Exit status: 0 when every host answered, 1 when at least one did not, 2 when tidepool could not run (for example a bad config file), 130 after Ctrl-C.

## Set up groups

Writing `[group]` sections by hand means remembering every project. `tidepool groups` proposes them from the workspaces sandy already knows:

```sh
tidepool groups --suggest
tidepool groups --assist
```

Both ask every host in your config file (as `list` does) and survey **every sandbox whose workspace still exists**, running or not, once per distinct path (the same project on two hosts is one workspace). Workspaces that no longer exist, legacy sandboxes with no workspace path and workspaces your groups already match are left out. A host that does not answer is reported, and the patterns are then not checked against its workspaces.

Clusters come from the path alone: workspaces that share a parent folder (such as `dev/forge`), then, among the rest, workspaces whose names start with the same word (`sandy`, `sandy-ui`). A cluster needs at least two different names, and a folder holding most of your workspaces is not a cluster by itself. Each cluster gets the narrowest pattern that catches exactly its workspaces among everything surveyed: a folder pattern such as `*/dev/forge/*`, or one name per project. Where a pattern would also catch a workspace outside the cluster (on any host, grouped or not), tidepool uses exact paths instead and says why in a `note:` line.

`--suggest` prints the proposal as `[group NAME]` sections with comment lines, ready to paste at the end of `tidepool.conf`, and writes nothing:

```console
$ tidepool groups --suggest
# tidepool groups --suggest: 1 group proposed from 8 workspaces on 3 hosts
# 3 already in a group, 2 left ungrouped
# add the sections below at the end of tidepool.conf, or run tidepool groups --assist

# forge: 3 workspaces in folder dev/forge
#   /Users/user/dev/forge/cli  (mac)
#   /home/user/dev/forge/api  (host-b)
#   /home/user/dev/forge/web  (host-b)
[group forge]
match = */dev/forge/*

# left ungrouped (in iTerm2, the misc tab group):
#   /home/user/dev/notes  (host-a)
#   /home/user/scratch  (host-b)
```

It exits 0, or 1 when a host did not answer (the proposal is still printed), or 2 for a configuration error.

`--assist` needs a terminal. It walks the same proposal one cluster at a time: **accept**, **rename**, **split** (choose workspaces to take out; they become a new cluster, shown next), **merge** into a group already in your file, or **skip**. Then it shows the whole change as a diff of `tidepool.conf` and asks `Write this to ...? [y/N]`. Nothing is written without that `y`. When you confirm, tidepool locks the file, checks that it has not changed since it was read, keeps the previous text as `tidepool.conf.bak` beside it (replacing an older backup), and replaces the file atomically. Existing groups only gain patterns, and new groups are added at the end; everything else in the file stays byte for byte. It then reads the file again and checks that every accepted workspace lands in its group; if not, it puts the previous text back. Ctrl-D or Ctrl-C at any question leaves the file alone (exit 130). Without a terminal, `--assist` exits 2 and points at `--suggest`. Run `tidepool iterm`, or press the refresh key, to see the new groups in iTerm2.

## Open sessions in iTerm2

One-time setup, in order:

1. In iTerm2, turn on Settings > General > Magic > Enable Python API.
2. Run `tidepool iterm` once in a terminal. It writes the profiles and the tab layout (and records how to repeat itself).

   ```console
   $ tidepool iterm
   wrote 5 profiles to /Users/user/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json
   wrote the tab layout to /Users/user/Library/Application Support/tidepool/iterm-layout.json
   ```

3. The installer put the script in iTerm2's `AutoLaunch` folder, so it starts with iTerm2. If iTerm2 had not run yet when you installed, start iTerm2 once and run the installer again, or copy it by hand from a clone of this repository:

   ```sh
   mkdir -p ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch
   cp tidepool/iterm_tabs.py ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py
   ```

   Remove any earlier copy at `~/Library/Application Support/iTerm2/Scripts/tidepool_tabs.py` (two copies clash over the function name; the installer warns about one). Restart iTerm2 (or start the script from Scripts > AutoLaunch > `tidepool_tabs.py`). Scripts > Manage > Console then says `tidepool: ready; bind a key to the script function tidepool_refresh()`, and on a second line `tidepool: bind a key to the script function tidepool_new() to start a session`. Starting the script opens nothing.
4. Bind a key by hand (tidepool cannot write iTerm2's key bindings): Settings > Keys > Key Bindings > `+`, pick an unused shortcut, action *Invoke Script Function*, function call `tidepool_refresh()`. Optionally bind a second key the same way to `tidepool_new()`, which starts a session (see "Start a session" below).

Press the key. It opens one window with a tab for each session, in tab groups. Sessions in no group go in a grey tab group of their own, named `misc` and placed last; set `ungrouped_group` under `[iterm]` to name it differently. A `[group misc]` of your own is then an error, unless you change `ungrouped_group`. (`tidepool list` still shows those sessions as having no group.) Each tab shows the session's details and attaches only when you press Enter. Press the key again whenever sessions start or end.

### What `tidepool iterm` writes

`iterm` asks every host (as `list` does) and writes three files, each atomically:

- `~/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json`: one iTerm2 profile per session. iTerm2 loads it by itself and lists the profiles under Profiles > `tidepool`, one submenu per group, `no group` for the rest. Each profile sets the tab title to `HOST:NAME`, gives the tab a colour per group, and runs `tidepool attach --placeholder`, so opening it shows the session's details and attaches only when you press Enter (or, with `attach = select`, when you switch to the tab; the profile then runs `tidepool attach --placeholder --on-select`). Everything else (colours, font and so on) comes from your default iTerm2 profile. The command runs with the `PATH` you ran `tidepool iterm` with, since iTerm2 would otherwise give it only the system `PATH`, and a session on this Mac would not find `docker`; the refresh key keeps that `PATH`. After changing your `PATH`, or after updating tidepool, restart iTerm2 (so it loads the new script) and run `tidepool iterm` in a terminal again. A session with a client attached is named `... (attached)` (see [The last attach wins](#the-last-attach-wins)).
- `~/Library/Application Support/tidepool/iterm-layout.json`: the tabs and groups, in order, read by the script.
- `~/Library/Application Support/tidepool/iterm-document.json`: the last result, read by the next `iterm` run.

Options: `--config PATH`, `--display-name {workspace,slug}`, `--profiles-dir DIR`, `--state-dir DIR` (the defaults are the folders above) and `--tidepool-command CMD` (how a profile runs tidepool; default: the `tidepool` on `PATH`, else this checkout run with the current Python). Exit status is as for `list`: 0, or 1 when a host did not answer (the files are still written), 2 on a configuration or write error.

The profile name is the session's name from `list` (so it follows `display_name`), with ` (attached)` when a client is attached. The tab title is the host and that name, such as `host-a:project` (without the ` @ HOST` a name gets when it is on more than one host). It is set when the tab opens, and the shell and tmux cannot replace it; a tab opened before this version keeps its old title until you close it and open it again. You can still rename a tab by hand (Edit Tab Title).

### Agent activity on tabs

When sandy reports it, a session whose agent state is known gets ` · STATE` after its name in the profile and in its tab title: `host-a:project · waiting`, then `· working`, `· idle` or `· ended`. Nothing is added when the state is unknown. The profile names change when you refresh; the tab titles are kept current by the iTerm2 script, which every `activity_poll` seconds (30 by default) runs `tidepool list --json` and updates the title of each tidepool tab whose state changed. It only runs while the tidepool window is open, never while a refresh runs, and never opens, closes, moves or regroups a tab or rewrites a profile. A host that does not answer makes its sessions' state unknown, and their suffix is removed. The script's console (Scripts > Manage > Console) says when polling starts and how many titles it updated. Set `activity_poll = 0` to turn it off. After updating tidepool, restart iTerm2 so it loads the new script, and run `tidepool iterm` again.

### What a refresh does

Run `iterm` again, or press the key, whenever you like.

- *New sessions* get a profile and, from the key, a tab. *Ended sessions*: a session sandy no longer reports loses its profile. A tab that is already open is left alone; if it was attached it shows the `Session ended` placeholder (or, if sandy reports the session gone at once, the "no session" message and its command ends); a refresh leaves it alone, and Ctrl-D closes it.
- *A host that does not answer* (or whose Docker is not reachable) keeps its profiles from the last good refresh, and stderr says so (`kept N sessions last seen ...`). Only hosts that answered are updated. On a first run there is nothing to keep.
- *Names and groups* of kept sessions follow your current config.
- A session whose workspace path has a control character or `$$` gets no profile; stderr says so.

Each press of the key first brings the tidepool window to the front, or, if there is none, opens it at once from the last refresh's layout (with tabs for the profiles iTerm2 has already loaded), and the console says `tidepool: opened N tab(s) from the last layout`. Then it runs the same `tidepool iterm` command as the last terminal run (its `--config`, `--display-name`, `--tidepool-command` and so on, and its `PATH`; run `iterm` in a terminal once to change them), waits up to 10 seconds for iTerm2 to load the new profiles, then applies the layout: it finds the window tidepool opened (the one with the most tidepool tabs) or opens a new one if there is none, opens a tab for each session that has none, and puts tabs into tab groups named by the full group path (`sandy`, `sandy/ui`; nested groups sit beside their parent, since iTerm2's API cannot nest them). You can nest groups by hand and the script keeps that; a group you rename is treated as missing and recreated. Existing tabs are never reopened, closed or reconnected; the one exception is a tab that the same press opened from the last layout for a session that has since ended, which is closed (`tidepool: closed N tab(s) for sessions that have ended`). New tabs show the placeholder; nothing attaches until you press Enter (or, with `attach = select`, until you switch to the tab). The refresh output (`wrote N profiles ...`, `opened N tab(s) ...`) appears in Scripts > Manage > Console.

- A second press while a refresh is running is skipped (`a refresh is already running; this one is skipped`).
- Only one `tidepool iterm` writes at a time, whether from the key, a terminal or both: the later one says `another refresh is running; waiting for it to finish`, then does its own full refresh. The lock is the file `tidepool.lock` beside the state folder; it is released when the run ends, so delete nothing.
- A failure (no layout yet, the command could not run, it exited with a status other than 0 or 1, or it took longer than 600 seconds) shows an iTerm2 alert titled "tidepool refresh failed" with the reason, and nothing is applied. A host that did not answer (exit 1) is not a failure: its sessions are kept.
- The key works with the default state folder only; a run with `--state-dir` elsewhere writes a layout the script does not read.
- Running the script from the Scripts menu does not apply the layout; it only registers the function.

The script opens tabs by profile GUID where your iTerm2 supports it, and by profile name otherwise, in which case a personal profile with the same name could be opened instead. Its summary line (`opened N tab(s) (M by profile name) ...`) appears in the console.

## Open files in VS Code

In a tidepool tab, Cmd-click a path, such as `docs/DESIGN.md` or `tidepool/cli.py:42` in an agent's output, and it opens in VS Code: over Remote-SSH for a remote host (VS Code's Remote-SSH extension, using the same SSH alias), directly for this Mac. A path is taken relative to the session's workspace unless it is absolute; `:LINE` and `:LINE:COLUMN` go to that position. An absolute path an agent prints inside its container (such as `/home/sandy/dev/project/src/x.py`) opens the same file on the host, once the host runs sandy 2.14.0 or later and you have refreshed (`tidepool iterm`, or the refresh key): sandy mounts the workspace elsewhere in the container, and tidepool maps the path with the location sandy reports. Before that, such a path opens as clicked, which usually means an empty file. Paths outside the workspace (`/tmp/...`, `/home/sandy/.claude/...`) are not mapped. A link that an agent's terminal output marks as a hyperlink (such as a rendered markdown link) is opened by iTerm2 itself and never reaches tidepool. Quotes, backticks, brackets and trailing punctuation around the path are ignored. On this Mac (a `local = yes` host), a document opens in the app macOS uses for its type instead of VS Code: Word, PowerPoint and Excel files (`.docx`, `.pptx`, `.xlsx` and their older and macro forms), PDF, RTF, Pages, Numbers, Keynote and OpenDocument files, and web pages (`.html`, `.htm`), which open in your browser (or whatever app macOS uses for `.html`). Text and code files, `.md`, `.txt` and `.csv` included, still open in VS Code. A document on a remote host is copied from the host into `$TMPDIR/tidepool-open` on this Mac, as a read-only copy, and opened in the same app. Edits are not saved back, and the app warns because the copy is read-only. Copies older than a day are removed the next time you open a remote document. Documents larger than `max_document_mb` (100 MB by default) are refused. A web page's images and styles are not copied. A large file takes a moment, and nothing is shown meanwhile. To see what a click would do without copying anything, run `tidepool open --print -- host-a /home/user/dev/project docs/report.docx`. A Cmd-clicked `http://` or `https://` URL opens in your default browser instead; a click on anything that is neither does nothing. If a click cannot be opened (the file isn't there, it is too large, the host can't be reached, `code` isn't installed, VS Code fails), iTerm2 shows only an alert saying the command failed, so tidepool also shows a macOS notification, "tidepool open failed", with the reason. To see the same reason in a terminal, run the command from the alert with `--print` after `open`. macOS may ask once whether Script Editor (which shows notifications for `osascript`) may send notifications; allow it.

This needs VS Code's `code` command (VS Code's command palette: "Shell Command: Install 'code' command in PATH"), then `tidepool iterm` run once in a terminal so the profiles know where it is. To see what a click would do, run the command yourself:

```sh
tidepool open --print -- host-a /home/user/dev/project docs/DESIGN.md:10
```

To see the mapping of a container path, pass the session's `container_workspace_path` (from `tidepool list --json`):

```sh
tidepool open --print --container-path=/home/sandy/dev/project -- host-a /home/user/dev/project /home/sandy/dev/project/docs/DESIGN.md:10
```

If a Cmd-click does nothing in an attached tab, the session's tmux may be taking the click; hold Option as well (Cmd-Option-click).

## Attach from a terminal

The profiles run this for you. You can also run it by hand, in a terminal:

```sh
tidepool attach -- HOST WORKSPACE
tidepool attach --placeholder --name NAME --started-at 2026-12-01T08:00:00Z --attached-clients 1 -- HOST WORKSPACE
tidepool attach --placeholder --on-select --name NAME -- HOST WORKSPACE
```

`HOST` is an alias from your config file. `WORKSPACE` is the full workspace path, which is `workspace_path` in `tidepool list --json`; the short path `list` prints (`~/dev/sandy`) would be expanded to your Mac's home, not the host's. tidepool runs `ssh -t HOST sandy --attach --workspace WORKSPACE` (sandy by its full path, `~/.local/bin/sandy` unless the config says otherwise), or sandy directly for a `local = yes` host.

`--placeholder` first shows the session name, host, workspace, start time (your local time) and attached clients, taken only from `--name`, `--started-at` and `--attached-clients` (nothing is queried), with a warning when a client is attached. Press Enter to connect; Ctrl-D, or closing the tab, leaves without connecting. With `--on-select` the placeholder also connects when the terminal reports that it gained focus (iTerm2 does when the tab is selected), and its last line says `Attaches when you switch to this tab; press Enter to attach now, or Ctrl-D to leave.` The warning is shown but does not stop the attach. Ctrl-C and closing the tab still leave. When the session ends (sandy's exit 0) the placeholder comes back with `Session ended. Press Enter to reattach, or Ctrl-D to close.` (with `--on-select`, `Session ended. Reattaches when you switch to this tab; press Enter to reattach now, or Ctrl-D to close.`), showing the details the tab was opened with; Enter reattaches once the session is running again. Pressing it (or, with `attach = select`, switching back to the tab) before then shows `No session yet. ...` and the tab stays, so you can try again after starting the session. A session you end on purpose leaves its tab open until Ctrl-D (iTerm2 then closes the tab, unless your profile keeps ended sessions open). Detaching (exit 3) still ends the command. A session restarted by `tidepool restart` brings its tab back by itself: the tab says `tidepool: HOST: tidepool restart is restarting this session; waiting up to 3 minutes for it to come back (Ctrl-C to stop)` and reattaches when the session is back, with no Enter and nothing typed meanwhile reaching it; if it is not back in 3 minutes, the `No session yet. ...` placeholder shows. This is what an iTerm2 profile shows when you open it:

```console
$ tidepool attach --placeholder --name 'sandy @ host-a' --started-at 2026-12-08T09:30:00Z --attached-clients 1 -- host-a /home/user/dev/sandy
session    sandy @ host-a
host       host-a
workspace  /home/user/dev/sandy
started    2026-12-08 09:30
clients    1 !

! a client is attached: opening that session from tidepool will displace it (the last attach wins)

Press Enter to attach, or Ctrl-D to leave.
```

- **Reconnecting.** If the connection drops, ssh ends (within about 45 seconds, thanks to keepalives) and tidepool says so on stderr and attaches again after 1, 2, 4, 8 and then 15 seconds between consecutive failures; a connection that held for a minute or more starts again at 1 second. There is no limit on attempts. Ctrl-C while it waits stops tidepool (exit 130). Ctrl-C while attached goes to the session.
- **When it stops.** sandy's exit 0 (the session ended) and 3 (you detached; the session is still running) stop it, and 4 (no such session) stops it with a message that the session is gone. With `--placeholder`, exit 0 returns to the placeholder instead (or, after a `tidepool restart`, waits and reattaches), and so does exit 4 after that; 3 and a first exit 4 still stop it. With `--placeholder` the exit status is 0 after leaving a placeholder. Anything else, including ssh's 255, retries. tidepool exits with sandy's status; 2 for a usage or configuration error, an unknown host or a relative workspace; 127 when ssh (or the local sandy) cannot be started.
- **ssh options.** tidepool passes `ServerAliveInterval=15`, `ServerAliveCountMax=3` and `ConnectTimeout=15` on the command line, which take precedence over the same settings in `~/.ssh/config`.

## Start a session

`tidepool start` starts a sandy session on one of your hosts, so you do not have to leave tidepool for a shell on that host:

```sh
tidepool start
tidepool start --group sandy -- host-a /home/user/dev/tidepool
tidepool start --no-group -- mac /Users/user/dev/scratch
```

The usage is `tidepool start [--config PATH] [--group GROUP | --no-group] [--] [HOST [WORKSPACE]]`. Anything you do not give, tidepool asks for on the terminal, in this order:

1. **The host**, from a numbered list of the hosts in your config file (answer with the number or the alias).
2. **The workspace.** tidepool asks that host's sandy (the same `--print-state light` as `list`) and shows the workspaces it knows there, in alphabetical order of their paths (case ignored), with the time each was last used. Workspaces with a session running now are marked `running`. Answer with a number. Choosing a running one is allowed: sandy leaves that session as it is. `0` asks for another path. You can also type an absolute path straight away. A relative path, or one with a `.` or `..` part, is refused and asked again. If the host does not answer in time (or needs a password: the question runs with ssh's `BatchMode`), or knows no workspace, tidepool says so and asks for the path. tidepool does not check that a typed folder exists; sandy does (see below).
3. **The group**, from a numbered list: 1 is "by the match rules" (the default; the list shows the group they give for this workspace), 2 is "none", and then each group in your config. It is asked only when you have groups in your config and gave neither `--group` nor `--no-group`.

```text
Asking host-a for its workspaces...
Workspaces on host-a (by path, with when each was last used):
  1  /home/user/dev/forge/web  2026-12-03 10:00
  2  /home/user/dev/notes      unknown
  3  /home/user/dev/tidepool   2026-12-04 10:00  running
  0  another path
Workspace [0-3, or a path]: 
```

Without a terminal tidepool asks nothing (the host is not asked for its workspaces either): a missing host or workspace is an error (exit 2), and a missing group choice means "by the match rules". Ctrl-D at a prompt (or Ctrl-C) cancels with nothing started (exit 130). Put a lone double dash before `HOST` and `WORKSPACE`, as in `tidepool start -- HOST WORKSPACE`, so neither can be read as an option.

tidepool then runs `sandy --start --workspace WORKSPACE` on the host: over `ssh -t` for a remote host, or directly for a `local = yes` host. **sandy's own output and questions appear in your terminal as they are**: a first start may build an image for several minutes and may ask you to approve a Dockerfile or other workspace settings; answer there. tidepool prints one line before it starts and one after, and exits with sandy's status.

| Exit | Meaning and what to do |
|---|---|
| `0` | Started; the session is ready to attach. |
| `1` | sandy could not start it. Read its message: check that the folder exists on the host and that Docker is running there. |
| `6` | sandy refused to start it and left nothing running: an approval you did not give, a refused workspace (a home folder), or an agent login that is missing (run `sandy --login AGENT` on the host). |
| `7` | The session is crash-looping; see sandy's message. |
| `8` | sandy timed out. The session may still be running: check with `tidepool list` before starting it again. |
| `9` | The named Claude session did not come up. Its container is left running: attach to it to see why. |
| `255` | ssh could not connect or authenticate (remote hosts). Check that `ssh HOST` works in a terminal. |
| `127` | ssh, or the local sandy, could not be run. For a remote host this is also what ssh reports when sandy is not at the configured path: set `sandy = PATH` in the `[host]` section. |
| `128 + N` | ssh or sandy was killed by signal N. Anything already started keeps running, and starting again is safe. |
| `2` | A usage or configuration error, an unknown host or group, an unusable workspace, or a group that cannot take the workspace. Nothing was started. |
| `130` | Cancelled at a prompt. Nothing was started. |

A workspace folder that does not exist is refused by sandy (exit 1); tidepool never creates it. Interrupting with Ctrl-C reaches sandy, and whatever it had already started keeps running; running `tidepool start` again is safe.

**Groups.** When the start succeeds (exit 0) and you chose a group, tidepool adds the workspace's full path as one more line of that group's `match` in `tidepool.conf`, so `tidepool list` and the iTerm2 tabs put the session there. The rest of the file stays byte for byte as it was: the new line goes after the group's last `match` line, indented like a continuation line, or, for a group with no `match`, a `match = PATH` line directly under its `[group]` line. The file is read again after the start (you may have edited it during a long build), the edit is checked with tidepool's own parser and matcher before it is written, and it is replaced atomically; a symbolic link is followed and stays a link. Choosing "by the match rules" or "none" writes nothing, and tidepool says which group the rules give. Two cases are refused, **before** sandy runs (with `--group`, exit 2; at the prompt, the group is asked again), because the session would not end up where you chose:

- An earlier group's patterns already match the path, so the session would stay in that group. Move your group above it in the file, or choose the earlier group.
- The path contains `*`, `?` or `[`, which a match pattern would read as wildcards. Add a pattern for it to the group by hand.

If the group already matches the path, the file is not changed. Placing a session in a group is a write to your config file. The only other writer is `tidepool groups --assist` (see "Set up groups"), which also keeps `tidepool.conf.bak` beside it.

**In iTerm2**, the key bound to `tidepool_new()` opens a tab in the tidepool window that runs `tidepool start` and asks the same questions, including the workspace list. Run `tidepool iterm` once after updating (it records the start command in the tab layout) and copy the script again, as in step 3 above. When the start succeeds, the tab closes by itself and a refresh gives the new session its own tab, in its group. When it fails, the tab stays open with the output so you can read it, and the script console says why.

## Restart sessions

`tidepool restart` restarts sessions on your hosts, for example to pick up a new agent release, after building each host's images once:

```sh
tidepool restart host-a:web
tidepool restart --host host-a
tidepool restart --all --yes
```

The usage is `tidepool restart [--config PATH] [--yes] [--all] [--host H]... [--] [HOST:NAME ...]`; put the sessions last. You must say which sessions:

- `HOST:NAME` is one session. `NAME` is its sandbox name, or what its tab title shows after `HOST:` (with the default names, the workspace folder: `host-a:web`). It may repeat.
- `--host H` is every running session on that host. It may repeat, and may be combined with `HOST:NAME`.
- `--all` is every running session on every configured host. It cannot be combined with the others.

tidepool asks each host what it supports and which sessions are running, and prints a plan: per host the build, then each session with its workspace, its activity (`activity unknown` when sandy does not say) and whether a client is attached; and each host that cannot take part, with the reason. Then it asks `Restart N sessions? [y/N]`; only `y` or `yes` goes on. `--yes` skips the question. Without a terminal and without `--yes`, nothing is run.

**What a restart does.** Each session is stopped and started again with the agents it was started with, and the conversation resumes. Its workspace and agent home are kept; anything else in the container (`/tmp`, running processes, unsaved buffers) is lost. **tidepool does not check whether an agent is busy.** A tab attached to a restarted session waits and reattaches by itself; tidepool leaves a note for it in `~/Library/Application Support/tidepool/restart-markers/` (its own folder, never `~/.sandy`), which lasts 10 minutes and is removed when sandy refuses the restart.

**The build.** Each host is asked once to build its images (`sandy --update-sessions --dry-run --json`), which refreshes the images of every daemon session on that host, not only the ones you named, and stops or starts nothing. If a required build fails, no session on that host is restarted. Then the sessions on a host are restarted one at a time (`sandy --restart --workspace PATH --json`), hosts in parallel, with one line for each result. One failure does not stop the rest. A first build can take many minutes; tidepool waits.

A host needs sandy 2.16.0 or later, which tidepool reads from `sandy --print-schema`; an older one is reported and skipped.

**Ctrl-C** while the hosts are being asked, or at the question, leaves with nothing restarted. After the restarts have begun, the first Ctrl-C starts no further build or restart and waits for those running; a second one stops waiting, and a session that was being restarted may be left stopped (check with `tidepool list`).

| Exit | Meaning |
|---|---|
| `0` | Every named session was restarted (or there was nothing to restart), or you answered no. |
| `1` | A host could not take part, a build failed, or a session was not restarted. The lines above say which. |
| `2` | Usage or configuration error, an unknown host or `HOST:NAME`, or no terminal without `--yes`. Nothing was restarted. |
| `130` | Ctrl-C, or end of input at the question. |

## Restore sessions after a reboot

`tidepool restore` puts sessions back on the hosts you name, after a host has rebooted (or Docker was restarted), or after you stopped every session on it with `sandy --stop-all`:

```sh
tidepool restore --host host-a
tidepool restore --all --yes
```

The usage is `tidepool restore [--config PATH] [--yes] [--all] [--host H]...`. You must say which hosts: `--host H` (it may repeat) or `--all` (every configured host). It works on whole hosts, so `HOST:NAME` is refused.

tidepool asks each host what it supports, then what it would restore (`sandy --restore-sessions --dry-run --json`), and prints one plan. Per session it says:

- **restore**: a session `sandy --stop-all` recorded, with no container now. It is started with the agents it had.
- **take over**: a session whose container has no supervisor (what Docker leaves after a reboot). It is stopped and started again.
- **already running**: nothing is done.
- **skip**: sandy will not start it, with sandy's reason (for example the workspace is missing).
- **failed**: an entry sandy could not read in its record of stopped sessions. The record is sandy's; tidepool never reads it.

A host that cannot take part is listed with the reason, and so is one whose plan has a value tidepool does not know: nothing is run there. Then it asks `Restore N sessions? [y/N]`; only `y` or `yes` goes on. `--yes` skips the question. Without a terminal and without `--yes`, nothing is run. Each host with something to restore then runs `sandy --restore-sessions --yes --json`, hosts in parallel, with no time limit (images may have to be built), and tidepool prints one line per session and a summary. A session the plan said to restore can still be skipped by the run, for example when its image does not build.

**A take-over is a stop.** Anything outside the session's workspace and agent home (`/tmp`, running processes, unsaved buffers) is lost, and **tidepool does not check whether an agent is busy.** **Approvals are never answered:** a session waiting for one is skipped; run `tidepool start` for it to answer on a terminal. A tab attached to a session that was taken over shows "Session ended"; press Enter to reattach.

**The window.** At the end iTerm2, if it is already running, is asked to refresh the tidepool window: it comes to the front and tabs open for the restored sessions. tidepool never launches iTerm2. When iTerm2 is not running or cannot be asked, `tidepool iterm` runs instead, so the profiles are current, and you press the refresh key to open the tabs. The first time, two questions may appear; allow both. macOS asks whether your terminal may control iTerm2 (run from an iTerm2 tab, it reads “iTerm” wants access to control “iTerm”), and iTerm2 asks whether to let an application use AppleScript (“An application in iTerm2 wants to use AppleScript”). If you take longer than 30 seconds to answer, this restore falls back to `tidepool iterm` and you press the refresh key; the next restore asks no questions.

A host needs sandy 2.16.0 or later, which tidepool reads from `sandy --print-schema`; an older one is reported and skipped.

**Ctrl-C** while the hosts are being asked, or at the question, leaves with nothing restored. After the restores have begun, the first Ctrl-C waits for those running and does not refresh the window; a second one stops waiting, and a session being started or taken over may be left stopped (check with `tidepool list`).

| Exit | Meaning |
|---|---|
| `0` | Every host took part and every session ended running (or there was nothing to restore), or you answered no. |
| `1` | A host could not take part or did not report, or a session was skipped or failed. The lines above say which. A window refresh that fails does not change the status. |
| `2` | Usage or configuration error, an unknown host, `HOST:NAME`, or no terminal without `--yes`. Nothing was restored. |
| `130` | Ctrl-C, or end of input at the question. |

## The last attach wins

Sandy allows one attached client per session, and the last attach wins. So **opening a session from tidepool displaces any client already attached to it**, such as a terminal you left open: pressing Enter in a tidepool tab, or running `tidepool attach`, does it. There is no mirroring and no confirmation beyond the Enter at the placeholder. With `attach = select` there is not even that: switching to a tab is enough to displace another client. The placeholder still shows the warning, but there is no chance to back out. The displaced client is detached; the session keeps running.

tidepool shows when a client is attached, from the last time it asked:

- `list` marks the session with `!` in CLIENTS and prints the legend under the table.
- The iTerm2 profile is named `... (attached)`.
- The placeholder warns before you press Enter.

The count can lag: after a network drop it may still include your own dead client for a while.

## Troubleshooting

Each host problem is one stderr line that starts with the host alias and a kind.

- `not-json` (`tidepool: host-a: not-json: output is not a single JSON document (...); received N bytes, starting: ...`): the host's shell printed something before sandy's output. The text after `starting:` shows the first bytes received. Keep `~/.bashrc` (Linux) and `~/.zshenv` (macOS) quiet when the shell is not interactive.
- `unsupported-schema` (`sandy --print-state reported schema_version N; tidepool supports schema_version 4`): sandy on that host is newer or older than tidepool understands. Update tidepool or sandy.
- `unreachable` (`ssh could not reach the host (exit 255): ...`): ssh itself failed; the message carries ssh's own error. Check `ssh -o BatchMode=yes ALIAS true`.
- `timeout` (`tidepool: host-a: timeout: no answer within 10 seconds`): the host was too slow. Raise `timeout` in `[tidepool]`, or check the connection.
- `sandy-not-found` (`sandy not found at PATH (exit 127): ...`): no sandy at the configured path; set `sandy = ...` for that host.
- `sandy-failed` (`sandy exited with status N: ...`): sandy exited non-zero; its error output (such as the bash 5 advice on a Mac) is in the message.
- `Docker is not reachable on this host; its sessions are unknown`: sandy answered but cannot reach Docker, so the host lists no sessions. For a remote Mac, Docker's command may not be on the `PATH` of a non-interactive SSH command; for the local host, start Docker.
- `attach = select` attaches nothing: in iTerm2, Settings > Advanced > "Apps may turn on Focus Reporting" must be Yes. The tab shown when the window opens does not attach by itself; press Enter in it, or switch away and back.
- The iTerm2 alert titled "tidepool refresh failed" gives the reason. Run `tidepool iterm` in a terminal to see the same message.
- tidepool tabs have a light background (or another font or colours) unlike your usual terminal: tidepool's profiles are built on iTerm2's default profile, the one starred in Settings > Profiles. Make your usual profile the default (Other Actions > Set as Default) and restart iTerm2, or name it as `parent_profile` in `[iterm]` and run `tidepool iterm` again.
- A host that answers in a terminal but not from the key, or `[sandy] Docker is not installed or not in PATH.` in a tab for this Mac: iTerm2 runs the script and the profiles with its own environment. tidepool gives them the `PATH` of your last terminal `tidepool iterm`, so run that again in a terminal. Your SSH agent is not carried; see checks T13 and T14 in `docs/MAC-CHECKS.md`.

## Not planned

- Stopping sessions for good. Use `sandy --stop` on the host.
- Moving a session between hosts. A session stays on the host that started it.

## Development

From a checkout, without installing, run `python3 -m tidepool list` (and the other commands). `make check` is the gate: it runs the tests and a Python 3.9 syntax check. The standard library only is used. The README's examples are run by `tests/test_docs.py` against fake hosts built from `tests/fixtures/readme/`, so keep them in step with the code.

- `docs/DESIGN.md`: the decisions and the contract.
- `docs/SANDY-CONTRACTS.md`: the only sandy interfaces tidepool uses.
- `docs/MAC-CHECKS.md`: the checks that need a real Mac and real hosts.
