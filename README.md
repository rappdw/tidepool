# tidepool

See every [sandy](https://github.com/rappdw/sandy) session on every machine you run it on, and get into any of them in one step.

Sandy runs each coding agent in its own container, with a tmux session inside. With `sandy --start` sessions running on several hosts, you end up with a terminal per session and no single view of them. tidepool asks each host which sessions are running and gives you one list. The first front end is iTerm2: one profile per session, shown in a left-hand tab bar. Opening a profile attaches to the session and reattaches by itself after a network drop, such as moving between home and work wifi.

> **Status:** `list`, `attach` and `iterm` work today, and an installer puts a `tidepool` command on your `PATH`: `list` gathers every configured host over SSH and prints one table (or the merged JSON); `attach` opens a session and reconnects after a network drop. `list` also groups sessions and names them by workspace (see Config file). `iterm` writes the iTerm2 profiles and a tab layout, and a script (put in place by the installer) opens the tabs and refreshes them from a key you bind. See `docs/DESIGN.md`.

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

**Update** by running the same line again; it replaces the package and the command in place. If the iTerm2 script changed, restart it (or iTerm2). Run `tidepool --version` to see what is installed.

**Remove** by deleting `~/.local/bin/tidepool` and `~/.local/share/tidepool/` (and the `AutoLaunch` script, and, if you want, the profiles and state folder written by `tidepool iterm`).

## Use

```sh
tidepool list          # every sandy session on every configured host
tidepool list --json   # the same, as the merged JSON document
tidepool list --display-name slug   # name sessions by sandbox slug for this run
```

From a checkout of this repository, without installing, `python3 -m tidepool list` does the same. `tidepool iterm` is described below.

`tidepool list` asks every host in parallel (over `ssh`) and prints one row per session: name, host, workspace, agents, attached clients and start time in your local time. The NAME column is the workspace's name (the sandbox slug with `--display-name slug` or `display_name = slug`); where two sessions would share a name, ` @ host` is added. When any session is in a group (below), rows are listed in blocks headed `[group]`, `[group/sub]`, then `[no group]`. A value sandy did not report is shown as `unknown`. A `!` in the CLIENTS column means a client is attached to that session. **The last attach wins:** opening that session from tidepool will displace the client already attached, such as a terminal you have open.

A host that is down, slow, lacks sandy or prints noise is reported on stderr, one line each, and the other hosts are still listed. Exit status: 0 when every host answered, 1 when at least one did not, 2 when tidepool could not run (for example a bad config file), 130 after Ctrl-C.

### Attach

```sh
python3 -m tidepool attach -- HOST WORKSPACE
python3 -m tidepool attach --placeholder --name NAME --started-at 2026-12-01T08:00:00Z --attached-clients 1 -- HOST WORKSPACE
```

`HOST` is an alias from your config file and `WORKSPACE` the absolute path shown by `tidepool list`. Run it in a terminal. It runs `ssh -t HOST sandy --attach --workspace WORKSPACE` (sandy by its full path, `~/.local/bin/sandy` unless the config says otherwise), or sandy directly for a `local = yes` host. **The last attach wins:** it displaces any client already attached to that session.

- **Reconnecting.** If the connection drops, ssh ends (within about 45 seconds, thanks to keepalives) and tidepool says so on stderr and attaches again after 1, 2, 4, 8 and then 15 seconds between consecutive failures; a connection that held for a minute or more starts again at 1 second. There is no limit on attempts. Ctrl-C while it waits stops tidepool (exit 130). Ctrl-C while attached goes to the session.
- **When it stops.** sandy's exit 0 (the session ended) and 3 (you detached; the session is still running) stop it, and 4 (no such session) stops it with a message that the session is gone. Anything else, including ssh's 255, retries. tidepool exits with sandy's status; 2 for a usage or configuration error, an unknown host or a relative workspace; 127 when ssh (or the local sandy) cannot be started.
- **ssh options.** tidepool passes `ServerAliveInterval=15`, `ServerAliveCountMax=3` and `ConnectTimeout=15` on the command line, which take precedence over the same settings in `~/.ssh/config`.
- **`--placeholder`** first shows the session name, host, workspace, start time (your local time) and attached clients, taken only from `--name`, `--started-at` and `--attached-clients` (nothing is queried), with a warning when a client is attached. Press Enter to connect; Ctrl-D, or closing the tab, leaves without connecting.

### iTerm2

```sh
python3 -m tidepool iterm
```

`iterm` asks every host (as `list` does) and writes three files, each atomically:

- `~/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json`: one iTerm2 profile per session. iTerm2 loads it by itself and lists the profiles under Profiles > `tidepool`, one submenu per group, `no group` for the rest. Each profile has a badge (group, host, start time in your local time), a tab colour per group, and runs `tidepool attach --placeholder`, so opening it shows the session's details and attaches only when you press Enter. A session with a client attached is named `... (attached)`. **The last attach wins:** opening it displaces that client.
- `~/Library/Application Support/tidepool/iterm-layout.json`: the tabs and groups, in order, read by the script.
- `~/Library/Application Support/tidepool/iterm-document.json`: the last result, read by the next `iterm` run.

Options: `--config PATH`, `--display-name {workspace,slug}`, `--profiles-dir DIR`, `--state-dir DIR` (the defaults are the folders above) and `--tidepool-command CMD` (how a profile runs tidepool; default: the `tidepool` on `PATH`, else this checkout run with the current Python). Exit status is as for `list`: 0, or 1 when a host did not answer (the files are still written), 2 on a configuration or write error.

**Refresh.** Run `iterm` again whenever you like.

- *Ended sessions:* a session sandy no longer reports loses its profile. A tab that is already open is left alone; if it was attached, tidepool says the session is gone (exit 4) and you close the tab.
- *A host that does not answer* (or whose Docker is not reachable) keeps its profiles from the last good refresh, and stderr says so (`kept N sessions last seen ...`). Only hosts that answered are updated. On a first run there is nothing to keep.
- *Names and groups* of kept sessions follow your current config.
- A session whose workspace path has a control character or `$$` gets no profile; stderr says so.

**Opening the tabs, and the refresh key.** Turn on Settings > General > Magic > Enable Python API in iTerm2. Run `tidepool iterm` once in a terminal (it records how to repeat itself in the layout file). The installer put the script in iTerm2's `AutoLaunch` folder, so it starts with iTerm2. If iTerm2 had not run yet when you installed, start iTerm2 once and run the installer again, or copy it by hand:

```sh
mkdir -p ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch
cp tidepool/iterm_tabs.py ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py
```

Remove any earlier copy at `~/Library/Application Support/iTerm2/Scripts/tidepool_tabs.py` (two copies clash over the function name; the installer warns about one). Start the script once from Scripts > AutoLaunch > `tidepool_tabs.py`, or restart iTerm2. Scripts > Manage > Console then says `tidepool: ready; bind a key to the script function tidepool_refresh()`. Starting it opens nothing.

Bind the key by hand (tidepool cannot write iTerm2's key bindings): Settings > Keys > Key Bindings > `+`, pick an unused shortcut, action *Invoke Script Function*, function call `tidepool_refresh()`.

Each press runs the same `tidepool iterm` command as the last terminal run (its `--config`, `--display-name`, `--tidepool-command` and so on; run `iterm` in a terminal with new options once to change them), waits up to 10 seconds for iTerm2 to load the new profiles, then applies the layout: it finds the window tidepool opened (the one with the most tidepool tabs) or opens a new one if there is none, opens a tab for each session that has none, and puts tabs into tab groups named by the full group path (`sandy`, `sandy/ui`; nested groups sit beside their parent, since iTerm2's API cannot nest them). You can nest groups by hand and the script keeps that; a group you rename is treated as missing and recreated. Existing tabs are never reopened, closed or reconnected. New tabs show the placeholder; nothing attaches until you press Enter. The tab title is not controlled by tidepool: the group chip, badge and colour identify a session. The refresh output (`wrote N profiles ...`, `opened N tab(s) ...`) appears in the console.

- A second press while a refresh is running is skipped (`a refresh is already running; this one is skipped`).
- Only one `tidepool iterm` writes at a time, whether from the key, a terminal or both: the later one says `another refresh is running; waiting for it to finish`, then does its own full refresh. The lock is the file `tidepool.lock` beside the state folder; delete nothing, it is released when the run ends.
- A failure (no layout yet, the command could not run, it exited with a status other than 0 or 1, or it took longer than 600 seconds) shows an iTerm2 alert `tidepool refresh failed` with the reason, and nothing is applied. A host that did not answer (exit 1) is not a failure: its sessions are kept.
- The key works with the default state folder only; a run with `--state-dir` elsewhere writes a layout the script does not read.
- Running the script from the Scripts menu does not apply the layout; it only registers the function.

The script opens tabs by profile GUID where your iTerm2 supports it, and by profile name otherwise, in which case a personal profile with the same name could be opened instead. Its summary line (`opened N tab(s) (M by profile name) ...`) appears in Scripts > Manage > Console.

### Config file

Hosts are the SSH aliases you already use, listed in `tidepool.conf`. tidepool reads `--config PATH`, else `$TIDEPOOL_CONFIG`, else `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`.

```ini
[tidepool]
# optional: seconds to wait for each host (default 10)
timeout = 10

[host host-a]

[host host-b]
# optional: where sandy is on that host (default ~/.local/bin/sandy)
sandy = /opt/sandy/bin/sandy

# the machine tidepool runs on: sandy is run directly, no SSH
[host mac]
local = yes
```

Groups and names, optional:

```ini
[tidepool]
# workspace (default) or slug
display_name = workspace

# the first group (in file order) with a matching pattern wins:
# put specific groups before general ones
[group sandy/ui]
match = sandy-ui

[group sandy]
match = sandy tidepool
        /home/*/dev/sandy-*
```

A `[group PATH]` section names a group (`sandy`, or nested `sandy/ui`; a parent needs no section of its own). `match` lists patterns separated by white space or continuation lines. A pattern without `/` is matched against the workspace's last path part; one with `/` must start with `/` or `*` and is matched against the whole workspace path. Matching is shell-style (`*`, `?`, `[...]`), case-sensitive, and `*` also matches `/`; write a space inside a pattern as `?` or `[ ]`. The host is not considered, so the same project on two hosts lands in one group. A session matching no group is ungrouped. `display_name` is `workspace` (default) or `slug`.

Comments are whole lines starting with `#` or `;`; inline comments are not supported. A `sandy` path is absolute or starts with `~/`; a path that needs quoting assumes a POSIX-like login shell (sh, bash, zsh) on that host. Only one host may be `local`. Any other section or key is an error that names the file and the problem. tidepool needs only SSH access and sandy on each host. Nothing extra runs on the hosts, and SSH never prompts (`BatchMode`), so keys must work without a password.

### Troubleshooting

- `not-json` with `starting: ...` text: the host's shell printed something before sandy's output. Keep `~/.bashrc` (Linux) and `~/.zshenv` (macOS) quiet when the shell is not interactive.
- `unreachable`: ssh itself failed (exit 255); the message carries ssh's own error.
- `sandy-not-found`: no sandy at the configured path; set `sandy = ...` for that host.
- `sandy-failed`: sandy exited non-zero; its error output (such as the bash 5 advice on a Mac) is in the message.

## Not planned

- Starting or stopping sessions. Use `sandy --start` and `sandy --stop` on the host.
- Moving a session between hosts. A session stays on the host that started it.
