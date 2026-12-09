# Mac checks

These are the checks that only your Mac can do, because they need real hosts or iTerm2. Nothing here can run in the build sandbox. Each check has an ID, the earlier plan or decision it comes from (`Source`), the exact commands or clicks (`Run`), what you should see (`Expect`) and, where useful, what to do if not (`If not`). Write each result in the table at the end and bring it to the operator.

**Order.** Before `build` is promoted to `main`: I1 (or I2), then H1 onwards. After promotion: I6 and I7.

**Prerequisites.** Each `ALIAS` works with `ssh -o BatchMode=yes ALIAS true` (exit 0, no prompt). Sandy is installed on every host and some `sandy --start` sessions are running. iTerm2 is installed and has been started once. `~/.sandy/tidepool.conf` is written as in the README.

**Side effects.** The checks change nothing on the hosts except A2 (network off on the Mac), A3 (a second attach), and T6 and T7 (`sandy --start` and `sandy --stop` of a scratch session). They say so. They never edit `~/.sandy/tidepool.conf` in place, except T12, which moves it away and back. Commands use copies under `/tmp` where they need another config.

**Placeholders.** `ALIAS` is a remote host's alias from the config. `LOCAL` is the local host's alias. `WORKSPACE` is a full `workspace_path` from `tidepool list --json`. `CLONE` is a clone of tidepool. `PID` and `BASENAME` are filled in where the check says. Expected output writes your home folder as `/Users/YOU`.

**Reporting.** Write the result in the table at the end. Before anything is committed or sent, replace real host, user and path names with placeholders such as `host-a` and `/Users/user`.

## Install

### I1. Install from build, before promotion

**Source:** 08.I1

**Run:**

```sh
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh | TIDEPOOL_REF=build bash
tidepool --version
```

**Expect:** Lines `tidepool: installing from https://github.com/rappdw/tidepool/archive/build.tar.gz`, `tidepool: using Python 3.x.y at /usr/bin/python3` (or Homebrew's), `tidepool: installed tidepool 0.1.0 at /Users/YOU/.local/bin/tidepool` (`updated` on a re-run), a line about the iTerm2 script (`installed the iTerm2 script at .../Scripts/AutoLaunch/tidepool_tabs.py; ...`, or `iTerm2 not found ...`), a line about the config, and `tidepool: next: run tidepool iterm once, ...`. Exit status 0. Then `tidepool 0.1.0`.

**If not:** Report the whole output (home folder and host names replaced).

### I2. Install from a clone (alternative to I1)

**Source:** 08.I2

**Run:**

```sh
cd CLONE && git checkout build && git pull && TIDEPOOL_LOCAL_INSTALL=. bash install.sh
tidepool --version
```

**Expect:** As I1, except the first line is `tidepool: installing from /path/to/CLONE`.

### I3. The command is on PATH in a new terminal

**Source:** 08.I4

**Run:**

```sh
command -v tidepool
tidepool --version
```

**Expect:** `/Users/YOU/.local/bin/tidepool`, then `tidepool 0.1.0`.

**If not:** If the installer printed a note about `PATH`, add the line it showed to your shell start-up file and open a new terminal first.

### I4. The installer leaves your config alone

**Source:** 08.I6

**Run:**

```sh
ls -lT ~/.sandy/tidepool.conf
# now run I1 or I2 again
ls -lT ~/.sandy/tidepool.conf
```

**Expect:** The two `ls` lines are identical: same size and modification time.

### I5. Stock Python 3.9

**Source:** 08.I7

**Run:**

```sh
/usr/bin/python3 --version
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh | TIDEPOOL_REF=build TIDEPOOL_PYTHON=/usr/bin/python3 bash
tidepool list; echo "exit=$?"
```

**Expect:** The installer prints `using Python 3.9.x at /usr/bin/python3` and `tidepool list` works as in L1. Record the Python version. (Use I2's clone command with `TIDEPOOL_PYTHON` set instead if you chose I2.)

### I6. Install from main, after promotion

**Source:** 08.I3

**Run:**

```sh
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash
```

**Expect:** The second run prints `tidepool: updated tidepool 0.1.0 at /Users/YOU/.local/bin/tidepool` and `tidepool: the iTerm2 script at ... is up to date`.

**If not:** Before `main` is promoted the same lines stop with `tidepool: error: ... is not a tidepool source (no tidepool/...)`; that only means `main` has not been promoted.

### I7. The layout records the installed command

**Source:** 08.I5

**Run:**

```sh
tidepool iterm
python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/Library/Application Support/tidepool/iterm-layout.json")))["refresh_argv"][0])'
```

**Expect:** `/Users/YOU/.local/bin/tidepool`. (A layout written from a checkout keeps the checkout's command until `tidepool iterm` runs again.)

## Hosts and sandy's output

### H1. Real print-state against the fixtures

**Source:** 01.7, 02.7

**Run:**

For one host of each kind (the Mac itself, a Linux host, another Linux host), from `CLONE`. In the comparison, `FIXTURE` is `tests/fixtures/print-state/light-two-sessions.json` for a Linux host and `tests/fixtures/print-state/light-spec-example.json` for the Mac; pass it as the first argument, so the script itself is never edited by hand.

```sh
cd CLONE
ssh ALIAS '~/.local/bin/sandy --print-state light' > /tmp/ps-ALIAS.json; echo $?
# for the Mac itself: ~/.local/bin/sandy --print-state light > /tmp/ps-ALIAS.json
```

```sh
python3 - FIXTURE /tmp/ps-ALIAS.json <<'EOF'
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

**Expect:** Exit 0; `schema_version 4`; every field's real column is a type the fixture column shows (or `NoneType`), none `absent`; `started_at` lines look like `2026-12-08T09:30:00Z`. A host with no running sessions shows `absent` for the container fields: run it where a session runs.

**If not:** Report any `absent` or new type: it is a fixture or sandy question (D2). Optional: send one sanitised sample per host kind for `tests/fixtures/print-state/light-real-KIND.json`.

### H2. Every host answers

**Source:** 02.7, 03.7.2

**Run:**

```sh
tidepool list --json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(h["alias"], h["status"], h["docker_reachable"], h["warnings"], (h["error"] or {}).get("message")) for h in d["hosts"]]; print(len(d["sessions"]), "sessions")'
```

**Expect:** One line per host, `ALIAS ok True [] None`, then the session count you expect.

**If not:** A warning such as `started_at ... is not a time tidepool can read` is a question for sandy (D2): report it.

### H3. Docker on a remote Mac's SSH PATH

**Source:** 03.7.3

**Run:**

```sh
tidepool list --json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(h["alias"], h["status"], h["docker_reachable"]) for h in d["hosts"]]'
```

**Expect:** Only for a remote host that is a Mac: `ALIAS ok True`.

**If not:** If it says `ALIAS ok False` while sessions run there, Docker is not on that host's non-interactive SSH `PATH`. Report it; do not change `PATH` in shell files for tidepool's sake (D2).

### H4. Host errors are readable

**Source:** 03.7.5

**Run:**

```sh
tidepool list; echo "exit=$?"
```

**Expect:** No host in error. If one is, the kind and message tell why: `not-json` with `starting: ...` (shell start-up output; keep `~/.bashrc` and `~/.zshenv` quiet when not interactive), `sandy-failed` with sandy's bash 5 advice on a Mac host, `sandy-not-found` (set `sandy = ...`). Record any message, with names replaced.

## tidepool list

### L1. The table against real hosts

**Source:** 03.7.1

**Run:**

```sh
tidepool list; echo "exit=$?"
```

**Expect:** One row per running `sandy --start` session on every host; times in the Mac's local time; `!` on sessions attached elsewhere, with the legend; no other stderr lines; `exit=0`.

### L2. A host that is down

**Source:** 03.7.4

**Run:**

```sh
cp ~/.sandy/tidepool.conf /tmp/tp-down.conf
printf '\n[host nowhere-x]\n' >> /tmp/tp-down.conf
time tidepool list --config /tmp/tp-down.conf; echo "exit=$?"
```

**Expect:** `tidepool: nowhere-x: unreachable: ssh could not reach the host (exit 255): ssh: Could not resolve hostname nowhere-x: ...`, every other host's rows, `exit=1`, and done within the timeout (10 s by default). Your real config is unchanged.

### L3. Groups and display names

**Source:** 05.7

**Run:**

```sh
cp ~/.sandy/tidepool.conf /tmp/tp-group.conf
printf '\n[group trial]\nmatch = BASENAME\n' >> /tmp/tp-group.conf
tidepool list --config /tmp/tp-group.conf
tidepool list --display-name slug
```

**Expect:** Replace `BASENAME` with the last path part of a running workspace. The first listing shows a `[trial]` heading above that session and `[no group]` above the rest. The second shows sandbox slugs in NAME.

## tidepool attach

### A1. Detach

**Source:** 04.7.1

**Run:**

```sh
tidepool attach -- ALIAS WORKSPACE
echo $?
```

**Expect:** Run from a plain terminal, not a tidepool tab. Detach with sandy's tmux detach key. `tidepool: ALIAS: detached; the session is still running`, then `3`.

### A2. A network drop

**Source:** 04.7.2

**Run:**

1. Run `tidepool attach -- ALIAS WORKSPACE`.
2. Turn Wi-Fi off for about a minute.
3. Within about 45 seconds expect `tidepool: ALIAS: ssh exited with status 255; reconnecting in 1 s (Ctrl-C to stop)`, then lines with 2, 4, 8 and 15 s.
4. Turn Wi-Fi on: it reattaches by itself within about 15 s, with the scrollback intact.
5. Repeat, and press Ctrl-C during a wait.

**Expect:** The last step prints `tidepool: interrupted`, exits with 130 and leaves the terminal usable.

### A3. Displacement and the exit code

**Source:** 04.7.3

**Run:**

```sh
tidepool attach -- ALIAS WORKSPACE
# in a second terminal:
ssh -t ALIAS '~/.local/bin/sandy --attach --workspace WORKSPACE'
```

**Expect:** The first terminal prints `tidepool: ALIAS: detached; the session is still running` and exits with 3. It does not reconnect.

**If not:** If it reconnects (the two would take the session from each other), record the status line it printed and report it: a question for sandy (D2).

### A4. The placeholder

**Source:** 04.7.4

**Run:**

```sh
tidepool attach --placeholder --name test --started-at 2026-12-01T08:00:00Z --attached-clients 1 -- ALIAS WORKSPACE
tidepool attach --placeholder --name test -- ALIAS WORKSPACE
echo $?
```

**Expect:** The first shows the placeholder as in the README, with `started    2026-12-01 HH:MM` in local time and the warning; Enter attaches. Run the second and press Ctrl-D: exit 0, nothing attached (`tidepool list` shows the client count unchanged).

### A5. The local host

**Source:** 04.7.5

**Run:**

```sh
tidepool attach -- LOCAL WORKSPACE
```

**Expect:** Use a session running on the Mac itself. It attaches without SSH.

### A6. A killed ssh

**Source:** 04.7.6

**Run:**

```sh
ps -axo pid,command | grep '[s]sh -t -o ServerAlive'
kill -9 PID
```

**Expect:** While attached, run these in another terminal, with `PID` from the first. The attached terminal prints `tidepool: ALIAS: ssh was killed by signal 9; reconnecting in 1 s (Ctrl-C to stop)` on one clean line (not staircased) and reattaches.

### A7. A dead client after a drop (record only)

**Source:** Q6

**Run:**

```sh
tidepool list
```

**Expect:** After A2's reattach, run it in another terminal at once, then every 30 s for 3 minutes. Note that session's CLIENTS: `1` means the dead client is gone, `2` means it lingers (and for how long). This informs open question 6 in `docs/DESIGN.md`.

**If not:** Report the numbers.

## iTerm2

### T1. Write the profiles

**Source:** 06.M1

**Run:**

```sh
tidepool iterm; echo "exit=$?"
```

**Expect:** `wrote N profiles to /Users/YOU/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json`, `wrote the tab layout to /Users/YOU/Library/Application Support/tidepool/iterm-layout.json`, `exit=0`, and no iTerm2 error alert. (Settings > General > Magic > Enable Python API must be on from T4 onwards.)

### T2. The Profiles menu

**Source:** 06.M2

**Run:**

1. Open iTerm2's Profiles menu.

**Expect:** A `tidepool` submenu with one submenu per group (`sandy` holding `ui` for `sandy/ui`) and `no group` for the rest. Profiles are named by workspace; those with an attached client end ` (attached)`.

### T3. Profile keys as iTerm2 reads them

**Source:** 06.M3

**Run:**

1. Settings > Profiles: select a grouped tidepool profile.
2. Other Actions > Save Profile as JSON, and save it.
3. Compare it with `python3 -m json.tool "$HOME/Library/Application Support/iTerm2/DynamicProfiles/tidepool.json"`.
4. Look at the profile's tab: its title, its colour, and the terminal's colours.

**Expect:** The saved JSON contains `"Tags"`, `"Badge Text"` (empty), `"Use Custom Tab Title"`, `"Custom Tab Title"`, and `"Use Tab Color"` and `"Tab Color"`, each also with ` (Light)` and ` (Dark)` (with `Red Component`, `Green Component`, `Blue Component`, `Alpha Component` and `Color Space`) with tidepool's values. The tab shows `HOST:NAME` as its title and the group's colour, there is no badge, and the terminal has your default profile's colours (dark, in dark mode).

**If not:** If export is not offered for dynamic profiles, record that. Report any key iTerm2 wrote differently.

### T4. The script is ready

**Source:** 07.K1, 08.I5

**Run:**

1. Restart iTerm2 (or Scripts > AutoLaunch > `tidepool_tabs.py`).
2. Open Scripts > Manage > Console.
3. In a terminal run `ls ~/Library/Application\ Support/iTerm2/Scripts/tidepool_tabs.py`.

**Expect:** The console shows `tidepool: ready; bind a key to the script function tidepool_refresh()` and no window opens. The `ls` says no such file (only the `AutoLaunch` copy exists).

### T5. Bind the key and open the window

**Source:** 07.K2, 06.M4, 06.M9

**Run:**

1. Settings > Keys > Key Bindings > `+`, an unused shortcut (for example Ctrl-Opt-Cmd-R), action *Invoke Script Function*, `tidepool_refresh()`.
2. Press the shortcut.
3. iTerm2 > About iTerm2: note the version.

**Expect:** Within the host timeout the console shows `wrote N profiles ...` and `tidepool: opened N tab(s) (M by profile name), created G group(s), moved ..., ungrouped ..., failed 0`. One window has tabs in the left bar under chips named by group path (`sandy`, with `sandy/ui` beside it), coloured, ungrouped last. Each tab shows the placeholder and attaches only on Enter. A workspace with a space in its path, if you have one, attaches.

**If not:** Record `M` (0 means tabs were opened by GUID, otherwise by name) and the iTerm2 version.

### T6. A new session appears

**Source:** 06.M5, 07.K3

**Run:**

1. On a host run `sandy --start` for a scratch workspace (this starts a session).
2. Press the key.
3. Stop the scratch session afterwards with `sandy --stop`, or keep it for T7.

**Expect:** Its tab appears in the same window, in its group, at the placeholder. A tab you had already attached stays attached (no reconnect line).

### T7. An ended session

**Source:** 06.M6

**Run:**

1. Attach the scratch session of T6 in its tab.
2. On the host run `sandy --stop` for it (this stops the session).
3. Press the key.

**Expect:** Its profile is gone from the Profiles menu. Its tab stays, showing `tidepool: ALIAS: no session for WORKSPACE: it has ended or was never started`. Close it.

### T8. A host that does not answer

**Source:** 06.M7

**Run:**

```sh
# Wi-Fi off, then:
tidepool iterm; echo "exit=$?"
# Wi-Fi on, then:
tidepool iterm; echo "exit=$?"
```

**Expect:** Run with no options, so the key's recorded command is unchanged. With Wi-Fi off, for each remote host: `tidepool: ALIAS: unreachable: ...` and `tidepool: ALIAS: did not answer; kept N sessions last seen YYYY-MM-DD HH:MM`, then `exit=1`, and their profiles are still in the menu. With Wi-Fi on: `exit=0`.

### T9. Hand-nested groups

**Source:** 06.M8

**Run:**

1. Drag the `sandy/ui` chip into `sandy` (Move Group Into).
2. Press the key.

**Expect:** The nesting stays.

### T10. Two presses

**Source:** 07.K4

**Run:**

1. Press the key twice quickly.
2. Read Scripts > Manage > Console.

**Expect:** `tidepool: a refresh is already running; this one is skipped` once, and one summary line.

### T11. The key and a terminal together

**Source:** 07.K5

**Run:**

1. Run `tidepool iterm` in a terminal.
2. While it runs, press the key.

**Expect:** One of them prints `tidepool: iterm: another refresh is running; waiting for it to finish`. Both finish, with no Dynamic Profiles error. (This exercises macOS `flock`; CI covers it too.)

### T12. A failing refresh

**Source:** 07.K6

**Run:**

```sh
mv ~/.sandy/tidepool.conf ~/.sandy/tidepool.conf.off
# press the key, read the alert, then:
mv ~/.sandy/tidepool.conf.off ~/.sandy/tidepool.conf
```

**Expect:** An alert titled `tidepool refresh failed` with `tidepool iterm exited with status 2` and the `no such file` line. Afterwards the config is back.

### T13. SSH and sandy from the script's environment

**Source:** 07.K7, new

**Run:**

1. Press the key.
2. Read the console for any line naming a host: `unreachable`, `Permission denied`, `did not answer`, `Docker is not reachable`.

**Expect:** No such line for any host that L1 lists from a terminal.

**If not:** If a remote host fails only from the key, iTerm2's script environment lacks your SSH agent: record the line. If the local host shows `Docker is not reachable` or `sandy-failed` only from the key, the script's `PATH` lacks `docker` (or Homebrew bash): record the line and report it. Do not work around it.

### T14. A local-host tab

**Source:** new

**Run:**

1. Open the tab of a session running on the Mac itself.
2. Press Enter at the placeholder.

**Expect:** It attaches. Before the fix of 2026-12-09 this printed `[sandy] Docker is not installed or not in PATH.` and retried; the profile now runs with the `PATH` of your last terminal `tidepool iterm`. If it still fails, run `tidepool iterm` again in a terminal, then reopen the tab, and report the error if it persists.

### T15. After restarting iTerm2

**Source:** 07.K8

**Run:**

1. Quit iTerm2 and reopen it.
2. Without starting anything by hand, press the key.
3. Note the iTerm2 version.

**Expect:** The refresh runs.

### T16. Tab titles

**Source:** Q9

**Run:**

1. Look at a tidepool tab's title at the placeholder.
2. Press Enter, and look at it again once attached.

**Expect:** Both show `HOST:NAME`, such as `host-a:project`, for a tab the refresh key opened after this version was installed. The shell and tmux do not change it.

**If not:** Report both titles, and whether the tab was open before the update (those keep their old title).

## File windows

### F1. Open a file from a remote session in VS Code

**Source:** D23

**Run:**

1. Run `command -v code`. If it prints nothing, install VS Code's shell command from its command palette ("Shell Command: Install 'code' command in PATH").
2. (a) In a tidepool tab attached to a remote session run `ls -d "$PWD"/README.md` (any file with an extension) and Cmd-click the printed path. Record what happens.
3. (b) Settings > Profiles > `+`: a new profile named `file-window test`. In Advanced > Semantic History choose *Always run command...* with `/usr/local/bin/code --remote ssh-remote+ALIAS \1` (use the path from step 1 instead of `/usr/local/bin/code`). Open a tab with this profile, run `tidepool attach -- ALIAS WORKSPACE`, print the path as in (a) and Cmd-click it. Delete the test profile afterwards.
4. (c) Optional: in a session on the Mac itself, with a default profile's settings, Cmd-click the same kind of path.

**Expect:** (a) Nothing happens: the profile's default Semantic History action, *Open with default app*, finds no such file on the Mac, because the path exists only on the remote host. (b) A VS Code window connected to `ALIAS` with that file open. (c) The file opens with its default app.

**If not:** Record whether (b) opened; if not, what happened: nothing, a wrong path, tmux took the click (mouse reporting), or a path with a space broke. Report it: it decides D23.

## Results

| Check | Result |
|---|---|
| I1 | |
| I2 | |
| I3 | |
| I4 | |
| I5 | |
| I6 | |
| I7 | |
| H1 | |
| H2 | |
| H3 | |
| H4 | |
| L1 | |
| L2 | |
| L3 | |
| A1 | |
| A2 | |
| A3 | |
| A4 | |
| A5 | |
| A6 | |
| A7 | |
| T1 | |
| T2 | |
| T3 | |
| T4 | |
| T5 | |
| T6 | |
| T7 | |
| T8 | |
| T9 | |
| T10 | |
| T11 | |
| T12 | |
| T13 | |
| T14 | |
| T15 | |
| T16 | |
| F1 | |
