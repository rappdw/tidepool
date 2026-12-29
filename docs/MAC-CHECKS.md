# Mac checks

These are the checks that only your Mac can do, because they need real hosts or iTerm2. Nothing here can run in the build sandbox. Each check has an ID, the earlier plan or decision it comes from (`Source`), the exact commands or clicks (`Run`), what you should see (`Expect`) and, where useful, what to do if not (`If not`). Write each result in the table at the end and bring it to the operator.

**Order.** Before `build` is promoted to `main`: I1 (or I2), then I8, then H1 onwards. After promotion: I6, I7 and I9.

**Prerequisites.** Each `ALIAS` works with `ssh -o BatchMode=yes ALIAS true` (exit 0, no prompt). Sandy is installed on every host and some `sandy --start` sessions are running. iTerm2 is installed and has been started once. `~/.sandy/tidepool.conf` is written as in the README.

**Side effects.** I8 and I9 reinstall tidepool on the Mac, as I1 and I6 do. The checks change nothing on the hosts except A2 (network off on the Mac), A3 (a second attach), T6 and T7 (`sandy --start` and `sandy --stop` of a scratch session), T28, T29, T31 and T33 (they end a scratch session; T29, T31 and T33 start it again with `tidepool start`), and S1 to S9 (`tidepool start` of scratch sessions, which you stop afterwards with `sandy --stop`; S6 edits only `/tmp/tp.conf`; S8 starts only a workspace that is already running, which sandy leaves as it is), and R3, R4, R6 and R8 (`tidepool restart` of scratch sessions on a host; R7 ends one), and B2 to B4, B6 and B7 (`sandy --stop-all` or a reboot of a host, then `tidepool restore`). They say so. They never edit `~/.sandy/tidepool.conf` in place, except: T12, which moves it away and back; S7, which adds one `match` line when you choose a group (remove that line afterwards); G3, which asks you to put the groups you accepted (or `/tmp/tp.conf`) into it; and G4, which adds `ungrouped_group` and then a `[group other]` section to it (undo both afterwards). G1 and G2 write only `/tmp/tp.conf` and `/tmp/tp.conf.bak`. F4 and F5 write copies only under `$TMPDIR/tidepool-open` on the Mac; they change nothing on the hosts. Commands use copies under `/tmp` where they need another config.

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

**Expect:** Lines `tidepool: installing from https://github.com/rappdw/tidepool/archive/build.tar.gz`, `tidepool: using Python 3.x.y at /usr/bin/python3` (or Homebrew's), `tidepool: installed tidepool 0.10.0 at /Users/YOU/.local/bin/tidepool` (`updated` on a re-run), a line about the iTerm2 script (`installed the iTerm2 script at .../Scripts/AutoLaunch/tidepool_tabs.py; ...`, or `iTerm2 not found ...`), a line about the config, and `tidepool: next: run tidepool iterm once, ...`. Exit status 0. Then `tidepool 0.10.0`.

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

**Expect:** `/Users/YOU/.local/bin/tidepool`, then `tidepool 0.10.0`.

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

**Expect:** The second run prints `tidepool: updated tidepool 0.10.0 at /Users/YOU/.local/bin/tidepool` and `tidepool: the iTerm2 script at ... is up to date`.

**If not:** Before `main` is promoted the same lines stop with `tidepool: error: ... is not a tidepool source (no tidepool/...)`; that only means `main` has not been promoted.

### I7. The layout records the installed command

**Source:** 08.I5

**Run:**

```sh
tidepool iterm
python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/Library/Application Support/tidepool/iterm-layout.json")))["refresh_argv"][0])'
```

**Expect:** `/Users/YOU/.local/bin/tidepool`. (A layout written from a checkout keeps the checkout's command until `tidepool iterm` runs again.)

### I8. Upgrade from build, before promotion

**Source:** 17.M1

**Run:** After I1 (installed from `build`; the build installed by I1 is the one that has `upgrade`).

```sh
tidepool upgrade --check --ref build; echo "exit $?"
sed -n 3p ~/.local/bin/tidepool
tidepool upgrade --ref build; echo "exit $?"
sed -n 3p ~/.local/bin/tidepool
tidepool upgrade --check --ref build; echo "exit $?"
```

**Expect:** The first check prints `installed: tidepool 0.10.0+XXXXXXX` (the version I1 showed), `available: tidepool ... at build (commit XXXXXXX)`, `up to date` and `exit 0`. If `build` moved since I1, it prints `update available; run: tidepool upgrade --ref build` and `exit 10` instead. The upgrade prints `tidepool: upgrade: installing build with https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh`, then the installer's lines as in I1 with `updated` instead of `installed`, and `exit 0`. Both `sed` lines are identical: the same Python path and library folder. The last check says `up to date`, `exit 0`.

**If not:** Report the whole output (home folder replaced).

### I9. Upgrade to main, after promotion

**Source:** 17.M2

**Run:**

```sh
tidepool upgrade --check; echo "exit $?"
tidepool upgrade; echo "exit $?"
tidepool --version
tidepool upgrade --check; echo "exit $?"
```

**Expect:** The first check shows `available: tidepool VERSION... at main (commit ...)` and `up to date` (exit 0) or `update available; run: tidepool upgrade` (exit 10). The upgrade starts with `tidepool: upgrade: installing main with https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh` and ends with exit 0. `tidepool --version` shows the version the first check named as available (with the commit when `main` is past the release). The last check says `up to date`, exit 0.

**If not:** Report the whole output (home folder replaced).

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

### L4. The activity column

**Source:** 14.M4

**Run:** (after sandy publishes `activity`; before that, run it and expect no column)

```sh
ssh HOST '~/.local/bin/sandy --print-state light' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps([[c.get("sandbox"), c.get("activity")] for c in d["running_containers"] or []], indent=1))'
tidepool list
tidepool list --json | python3 -c 'import json,sys; print([(s["host"], s["sandbox"], s["activity"]) for s in json.load(sys.stdin)["sessions"]])'
```

**Expect:** Sandy's `activity` has the shape in `docs/SANDY-CONTRACTS.md` 1a (compare with `tests/fixtures/print-state/light-activity.json`). `tidepool list` ends each row with the state and when it began, in your Mac's local time: `waiting since 13:02`, `working since 12:55`, with the date added when that is not today (`idle since 2026-12-10 09:14`), and blank where sandy has none. The JSON has the same summaries, with times ending `Z`. Before sandy publishes: no `ACTIVITY` column, and every `activity` is `None`.

**If not:** Keep sandy's output (with names replaced) for a new fixture, and the `tidepool list` output.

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

**Expect:** Its profile is gone from the Profiles menu. Its tab stays, showing either the `Session ended` placeholder (sandy returned 0; Ctrl-D closes it) or `tidepool: ALIAS: no session for WORKSPACE: it has ended or was never started` (returned 4 on the tab's first attach, so its command ends). Record which, then close it.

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

**Expect:** The refresh runs; T17 checks how fast the window appears.

### T16. Tab titles

**Source:** Q9

**Run:**

1. Look at a tidepool tab's title at the placeholder.
2. Press Enter, and look at it again once attached.

**Expect:** Both show `HOST:NAME`, such as `host-a:project`, for a tab the refresh key opened after this version was installed. The shell and tmux do not change it.

**If not:** Report both titles, and whether the tab was open before the update (those keep their old title).

### T17. The window first, after a restart

**Source:** 13.Q1

**Run:**

1. Press the refresh key once so the layout is current.
2. Quit iTerm2 (Cmd-Q) and start it again.
3. If iTerm2 restored the tidepool window, close it (Cmd-Shift-W).
4. Press the refresh key and watch the clock.
5. Read Scripts > Manage > Console.

**Expect:** The tidepool window with the last layout's tabs, in their groups, appears within about 2 seconds, in front. The console shows `tidepool: opened N tab(s) from the last layout` first, then, when the refresh finishes, `wrote N profiles ...` and the summary line. A session started on a host since the last refresh gets its tab only then. If a session ended since the last refresh, its tab appears and then closes, and the console shows `tidepool: closed 1 tab(s) for sessions that have ended`.

**If not:** Record the seconds to the window, the console, and the iTerm2 version.

### T18. The window to the front

**Source:** 13.Q2

**Run:**

1. Open a second, non-tidepool iTerm2 window (Cmd-N) and put another app's window (for example Safari) over the tidepool window.
2. Click the second iTerm2 window so iTerm2 is active and the tidepool window stays covered.
3. Press the refresh key.
4. Minimise the tidepool window (Cmd-M), click the second iTerm2 window, and press the key again.

**Expect:** (3) The tidepool window comes to the front at once, before the refresh's lines appear, and nothing is opened; the summary line later says `opened 0 tab(s)` unless a session is new. (4) Record whether the minimised window comes back; nothing is promised.

**If not:** Record what came to the front, and the console.

### T19. Polling, before sandy publishes

**Source:** 14.M1

**Run:**

1. Install this version and restart iTerm2.
2. Run `tidepool iterm` in a terminal.
3. Press the refresh key.
4. Wait one minute and read Scripts > Manage > Console.

**Expect:** Within about 30 s of iTerm2 starting the script, once a layout exists, the console says `tidepool: activity: polling every 30 seconds while the tidepool window is open`. Tab titles are `HOST:NAME` with no suffix. There is no `activity poll failed` line and no alert. Tabs are not reordered, opened or closed by the poll.

**If not:** Record the console lines.

### T20. Waiting and working on a tab

**Source:** 14.M2

**Run:** (after sandy publishes `activity`)

1. Press the refresh key.
2. In a session's tab, press Enter to attach and ask the agent for something that needs a permission prompt.
3. Watch that tab's title and another tab's.
4. Answer the prompt.
5. Let the agent finish.

**Expect:** Within 30 seconds of the prompt appearing the tab's title is `HOST:NAME · waiting`; within 30 seconds of answering it is `· working`, then `· idle` after the turn ends. Other tabs' titles change only when their own state does. The console shows `tidepool: activity: updated N tab title(s)`. The Profiles menu names change only after the refresh key.

**If not:** Record the titles, the times, and `tidepool list` output at that moment.

### T21. Polling off, and a host that stops answering

**Source:** 14.M3

**Run:**

1. On a copy of the config (`TIDEPOOL_CONFIG=COPY`), add `activity_poll = 0` under `[iterm]`; run `TIDEPOOL_CONFIG=COPY tidepool iterm`; wait 30 s.
2. Set it back to `30` and run `tidepool iterm` again.
3. With a session on a remote host showing a state, disconnect that host from the network (or stop its sshd) and wait one interval plus the host timeout.

**Expect:** (1) `tidepool: activity: polling is off ([iterm] activity_poll = 0)` and no further title changes. (2) `polling every 30 seconds ...` again. (3) That host's tabs lose their ` · STATE` suffix; the other hosts' keep theirs.

**If not:** Record the console and the titles.

### T22. Opening the window with attach = select

**Source:** 18.M1

**Run:**

1. On a copy of the config (`TIDEPOOL_CONFIG=COPY`), add `attach = select` under `[iterm]`; run `TIDEPOOL_CONFIG=COPY tidepool iterm` in a terminal.
2. Close the tidepool window, then press the refresh key, so the tabs open anew.

**Expect:** The window opens. Normally no tab attaches: every tab shows its placeholder, whose last line is `Attaches when you switch to this tab; press Enter to attach now, or Ctrl-D to leave.` At most the one tab that is shown attaches. `tidepool list` in a terminal shows no client count increased, except, possibly, that tab's.

**If not:** Record which tabs attached, and your iTerm2 version.

### T23. Selecting a tab attaches it

**Source:** 18.M2

**Run:**

1. With the setup of T22, click another tab's title.
2. Click a different tab, then click the tab that was shown when the window opened.

**Expect:** The tab you click attaches within about a second, with no Enter. The tab that was shown at open attaches too when you switch back to it.

**If not:** Check that Settings > Advanced > "Apps may turn on Focus Reporting" is Yes, and record it.

### T24. Back to an attached tab

**Source:** 18.M3

**Run:**

1. In an attached tab, type a few characters at the agent's prompt without pressing Enter.
2. Click another tab, then click back.

**Expect:** The prompt shows only what you typed. No `[I`, `[O` or blank line was added.

**If not:** Record what appeared.

### T25. Switching apps

**Source:** 18.M4

**Run:**

1. With a placeholder tab shown, Cmd-Tab to another app and back.
2. With an attached tab shown, do the same.

**Expect:** Only the tab that is shown can attach (the placeholder one does, on return). No other tab attaches (check the counts with `tidepool list`).

**If not:** Record which tabs attached.

### T26. Displacing a client

**Source:** 18.M5

**Run:**

1. Attach to a session in a separate terminal: `tidepool attach -- ALIAS WORKSPACE`.
2. Press the refresh key.
3. Click that session's tab.

**Expect:** The placeholder shows `clients    1 !` and the warning, then attaches without Enter. The other terminal is detached (`tidepool attach` there exits 3 or reconnects, as in A3).

**If not:** Record both terminals.

### T27. attach = enter is unchanged

**Source:** 18.M6

**Run:**

1. Remove the `attach` key (or set `attach = enter`), run `tidepool iterm`, close the tidepool window and press the refresh key.
2. Click tabs and switch apps.
3. Run `grep -c on-select ~/Library/Application\ Support/iTerm2/DynamicProfiles/tidepool.json`.

**Expect:** Nothing attaches until you press Enter in a tab. `[I` and `[O` never appear in a placeholder. The `grep` prints `0`.

**If not:** Record what attached and what appeared.

### T28. A tab stays open when its session ends

**Source:** 19.M1

**Run:**

1. Attach a scratch session in its tidepool tab (start it with `tidepool start -- ALIAS WORKSPACE`).
2. End it from inside, with `/exit` at the agent's prompt.
3. Start it again (`tidepool start -- ALIAS WORKSPACE` in another terminal), attach, and this time end it with `sandy --stop` on the host.

**Expect:** After (2), the tab stays open and shows `tidepool: ALIAS: the session has ended`, a blank line, the session's details and `Session ended. Press Enter to reattach, or Ctrl-D to close.` After (3), either the same, or `tidepool: ALIAS: no session for WORKSPACE: it has ended or was never started` and the tab's command ends; record which (sandy's attach returned 0 or 4).

**If not:** Record the tab's last lines.

### T29. Enter reattaches, also after a too-early Enter

**Source:** 19.M2

**Run:**

1. With a tab at `Session ended`, press Enter before starting the session again.
2. Press Enter again.
3. Start the session (`tidepool start -- ALIAS WORKSPACE` in another terminal).
4. Press Enter.

**Expect:** (1) and (2) each show `tidepool: ALIAS: no session for WORKSPACE: ...`, a blank line, the details and `No session yet. Start it again, then press Enter to reattach, or Ctrl-D to close.`; the tab stays open. (4) attaches.

**If not:** Record the tab's last lines.

### T30. Ctrl-D closes the tab

**Source:** 19.M3

**Run:**

1. At a `Session ended` placeholder, press Ctrl-D.
2. In another ended tab at `No session yet`, press Ctrl-D.

**Expect:** Each tab's command ends with nothing attached; iTerm2 closes the tab (unless your default profile keeps ended sessions open). `tidepool list` shows no client added.

### T31. attach = select after a session ends

**Source:** 19.M4

**Run:**

1. With `attach = select` as in T22, attach the scratch session by selecting its tab.
2. End it with `/exit`.
3. Start it again from another terminal.
4. Click another tab, then back.

**Expect:** After (2) the last line is `Session ended. Reattaches when you switch to this tab; press Enter to reattach now, or Ctrl-D to close.` and nothing attaches while you stay on the tab. (4) attaches with no Enter. No `[I` or `[O` appears in the tab.

### T32. Detaching still ends the tab's command

**Source:** 19.M5

**Run:**

1. Attach a session in its tidepool tab.
2. Detach with sandy's tmux detach key.

**Expect:** `tidepool: ALIAS: detached; the session is still running`, and the tab's command ends (no `Session ended` placeholder).

### T33. Clicking an ended tab before the session is started again

**Source:** 19.M6

**Run:**

1. With `attach = select`, attach the scratch session and end it with `/exit`.
2. Click another tab, then click the ended tab.
3. Do it once more.
4. Start the session again from another terminal.
5. Click another tab, then the ended tab.

**Expect:** (2) and (3) each show `tidepool: ALIAS: no session for WORKSPACE: ...` and `No session yet. Start it again; it reattaches when you switch to this tab, or press Enter to try now, or Ctrl-D to close.`, and the tab stays open (it does not close and does not retry by itself while you stay on it). (5) attaches with no Enter.

**If not:** Record the tab's last lines and whether it closed.

## File windows

### F1. Open a file from a session in VS Code

**Source:** D23

**Run:**

1. Run `command -v code`. If it prints nothing, install VS Code's shell command from its command palette ("Shell Command: Install 'code' command in PATH"), then run `tidepool iterm` in a terminal and reopen the tidepool window with the refresh key.
2. In a tidepool tab attached to a session on a remote host, make a relative path appear (for example ask the agent to name a file, or run `ls docs/*.md`) and Cmd-click it.
3. Cmd-click a path with a line number, such as `README.md:5`.
4. Do the same in a tab for a session on this Mac.
5. Cmd-click a plain word.
6. Cmd-click a URL, such as `https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh`, including one in backticks.

**Expect:** (2) A VS Code window connected to the host over Remote-SSH, with that file open. (3) The file opens at line 5. (4) The file opens in a local VS Code window. (5) Nothing happens. (6) The URL opens in your default browser, not VS Code.

**If not:** Run `tidepool open --print -- HOST WORKSPACE PATH` with the tab's host, workspace and the clicked path, and report its output. Report whether a plain Cmd-click did nothing but Cmd-Option-click worked (tmux taking the click), and whether a path with a space or in backticks broke.

### F2. Absolute container paths open on the host

**Source:** 15.M1

**Run:**

1. On a host with sandy 2.14.0 or later, with a session running, run `tidepool list --json` and find that session's `container_workspace_path` (for example `/home/sandy/dev/proj`). Before 2.14.0 it is `null` and the rest of this check does not apply.
2. Press the refresh key, or run `tidepool iterm`.
3. In that session's tab on a remote host, attach and ask the agent to print an absolute path of a file in the workspace (or run `realpath README.md`). Cmd-click it, then the same path with `:5`.
4. Cmd-click a relative path, such as `README.md`.
5. Do steps 3 and 4 in a tab for a session on this Mac.
6. Cmd-click `/tmp` or a path under `/home/sandy/.claude`.
7. In a terminal: `tidepool open --print --container-path=/home/sandy/dev/proj -- ALIAS WORKSPACE /home/sandy/dev/proj/README.md:5`, with that session's value and `WORKSPACE`.

**Expect:** (3) VS Code opens the host's file (not an empty, unsaved one), then at line 5. (4) The file opens as before. (5) The local file opens. A `.docx` opens in Word. (6) Not mapped: the path is passed as clicked. (7) `.../code --remote ssh-remote+ALIAS -g WORKSPACE/README.md:5`.

**If not:** Report the profile's Semantic History text (Settings > Profiles > that profile > Advanced) and the output of step 7.

### F3. A tab open before the refresh picks up the new command

**Source:** 15.M2

**Run:**

1. With a tab open from before sandy 2.14.0 was installed on its host, or from before this version of tidepool, press the refresh key without closing the tab.
2. Cmd-click an absolute container path in it.

**Expect:** It opens the host file, as in F2, without reopening the tab.

**If not:** Close and reopen the tab, try again, and record which one worked. That tells whether iTerm2 3.x applies a changed dynamic profile's Semantic History to open tabs.

### F4. A remote document opens as a read-only copy

**Source:** 16.M1

**Run:**

1. In a tidepool tab for a session on a remote host, have the agent write a Word file (or copy one into the workspace) and print its name, such as `report.docx`. Attach and Cmd-click it.
2. In Word, type a character and press Cmd-S.
3. Cmd-click a `.pdf` in the same way, and an `.html` page.
4. Have the agent change `report.docx`, then Cmd-click it again.
5. In a terminal: `ls -l "$TMPDIR/tidepool-open/ALIAS"/*/` and `tidepool open --print -- ALIAS WORKSPACE report.docx`.

**Expect:**

- (1) Word opens `report.docx` within a few seconds.
- (2) Word says the file is read-only or asks for a new name. Nothing changes on the host.
- (3) The PDF opens in Preview and the page in the browser. The page's images and styles may be missing; that is a known limit.
- (4) Record what Word does with the second click: it shows the new contents, or keeps the old window.
- (5) Each copy is listed as `-r--r--r--` under a 16-hex folder. `--print` prints three lines: an `ssh ... ALIAS '/bin/sh -c ...'` line, `copy to /var/folders/.../tidepool-open/ALIAS/.../report.docx` and `/usr/bin/open ...`.

**If not:** Report the notification's text and the output of step 5.

### F5. Failures are reported and open nothing

**Source:** 16.M2

**Run:**

1. Cmd-click a document name that does not exist on the host (have the agent print `missing.docx`).
2. In a terminal, put `[open]` with `max_document_mb = 1` in a copy of the config: `cp ~/.sandy/tidepool.conf /tmp/tp.conf && printf '\n[open]\nmax_document_mb = 1\n' >> /tmp/tp.conf`. Then run `tidepool open --config /tmp/tp.conf -- ALIAS WORKSPACE BIG.pdf` for a PDF over 1 MB on that host.
3. With Wi-Fi off, Cmd-click a document in a remote tab.
4. If one of your remote hosts is a Mac, repeat F4 step 1 in a tab for that host.

**Expect:**

- (1) A notification "tidepool open failed" with `ALIAS:.../missing.docx: no such file`. No app opens.
- (2) Exit status 1 and `tidepool: open: ALIAS:...BIG.pdf is larger than 1 MB, the limit ([open] max_document_mb in tidepool.conf)`. Nothing opens.
- (3) Within about 20 seconds, a notification that ssh could not reach the host.
- (4) The document opens, which shows that the script works with macOS's `sh`, `wc` and `tr`.

**If not:** Report the notification text, or run the clicked command with `--print` and report it.

## tidepool start

`SCRATCH` is a new, empty folder on the host, such as `/home/YOU/dev/tp-scratch` (on a Mac host, `/Users/YOU/dev/tp-scratch`), made with `mkdir` first. After each check that starts a session, stop it on the host with `sandy --stop --workspace SCRATCH`.

### S1. Start on a remote host

**Source:** 10.S1

**Run:**

```sh
ssh ALIAS mkdir -p /home/YOU/dev/tp-scratch
tidepool start --no-group -- ALIAS /home/YOU/dev/tp-scratch
echo $?
tidepool list
```

**Expect:** `tidepool: ALIAS: starting /home/YOU/dev/tp-scratch; sandy's output follows`, then sandy's own output, then `tidepool: ALIAS: started /home/YOU/dev/tp-scratch; the session is ready to attach`, and `0` from `echo $?`. `tidepool list` shows the session.

**If not:** Report the whole output, with the exit status and which line was the last one.

### S2. Start on the local host

**Source:** 10.S2

**Run:**

```sh
mkdir -p /Users/YOU/dev/tp-scratch
tidepool start --no-group -- LOCAL /Users/YOU/dev/tp-scratch
echo $?
```

**Expect:** The same lines as S1 with `LOCAL`, and `0`. No ssh is involved: it also works with Remote Login switched off.

**If not:** Report the whole output.

### S3. An approval prompt over `ssh -t`

**Source:** 10.S3

**Run:**

```sh
ssh ALIAS 'mkdir -p /home/YOU/dev/tp-scratch2/.sandy'
```

Put a `Dockerfile` that starts with `FROM` sandy's base image (as sandy's documentation describes) in `/home/YOU/dev/tp-scratch2/.sandy/` on the host, then:

```sh
tidepool start --no-group -- ALIAS /home/YOU/dev/tp-scratch2
```

**Expect:** sandy's approval question appears in the terminal. Answer it; the start goes on (a build may take minutes) and ends with the `started` line and exit status 0.

**If not:** Report what appeared instead of the question, and whether typing an answer had any effect.

### S4. A workspace that does not exist

**Source:** 10.S4

**Run:**

```sh
tidepool start --no-group -- ALIAS /home/YOU/dev/does-not-exist
echo $?
ssh ALIAS ls -d /home/YOU/dev/does-not-exist
```

**Expect:** sandy's message, then `tidepool: ALIAS: sandy could not start /home/YOU/dev/does-not-exist (exit 1); ...`, and `1` from `echo $?`. The `ls` fails: nothing was created on the host.

**If not:** Report the exit status and whether the folder exists.

### S5. A refused workspace

**Source:** 10.S5

**Run:**

```sh
tidepool start --no-group -- ALIAS /home/YOU
echo $?
```

**Expect:** sandy's refusal of the home folder, then `tidepool: ALIAS: sandy refused to start /home/YOU (exit 6) and left nothing running; ...`, and `6`.

**If not:** Report the output and the exit status.

### S6. Prompts and a group, on a copy of the config

**Source:** 10.S6

**Run:**

```sh
cp ~/.sandy/tidepool.conf /tmp/tp.conf
tidepool start --config /tmp/tp.conf
```

Choose a host by number. At the workspace list type a relative path such as `dev/x` once (or, if the host did not answer, at the path prompt), then `/home/YOU/dev/tp-scratch`, then choose a group by number. Afterwards:

```sh
echo $?
diff ~/.sandy/tidepool.conf /tmp/tp.conf
tidepool list --config /tmp/tp.conf
```

**Expect:** The relative path is refused (`not an absolute path: it must start with /`) and asked again. Exit status 0 and `tidepool: added /home/YOU/dev/tp-scratch to the match of [group G] in /tmp/tp.conf`. `diff` shows exactly one added line. `tidepool list` shows the session under `G`.

**If not:** Report the diff and where `list` put the session. If the host is a Mac and the workspace is under `/tmp`, say so: sandy reports `/private/tmp/...`, so the added pattern does not match.

### S7. The key

**Source:** 10.S7

**Run:**

1. Settings > Keys > Key Bindings > `+`, pick an unused shortcut, action *Invoke Script Function*, function call `tidepool_new()`.
2. Install the new `tidepool_tabs.py` as in I1 or I2, restart iTerm2, and run `tidepool iterm` once in a terminal (it records the start command).
3. Press the key. In the tab titled `tidepool: new session` answer for a scratch workspace and a group. Choosing a group adds a `match` line to your real `~/.sandy/tidepool.conf`; remove it afterwards (or choose "none" to avoid it).
4. Press the key again and give a folder that does not exist.

**Expect:** (3) A tab titled `tidepool: new session` appears in tidepool's window and asks for the host. On success the tab closes by itself; the script console says `tidepool: new session: started; closing its tab and refreshing`, then the refresh lines, and the session's own tab appears in its group. (4) The tab stays open showing sandy's message and the exit-1 line, and the console says `tidepool start exited with status 1; its tab is left open`.

**If not:** Record whether the tab closed by itself on the failure (`Close Sessions On End` not honoured), what the console says, and the iTerm2 version.

### S8. The workspace list in a terminal

**Source:** 12.W1

**Run:**

```sh
tidepool list
tidepool start --no-group
echo $?
```

Choose `ALIAS` by number. At the list, choose a workspace marked `running`. Then, with the Mac's network off, run `tidepool start --no-group` again and choose `ALIAS`.

**Expect:** `Asking ALIAS for its workspaces...`, then `Workspaces on ALIAS (by path, with when each was last used):`, the host's existing workspaces in alphabetical order of their paths with times in local time, exactly the sessions `tidepool list` shows for `ALIAS` marked `running`, and `0  another path` last. After the choice: the `already has a running session` line, sandy's output, the `started` line and `0`. With the network off: `could not list the workspaces on ALIAS: ...`, then the path prompt; Ctrl-D leaves with 130.

**If not:** Report the list (paths replaced), which sessions were or were not marked, and the output of `ssh -o BatchMode=yes ALIAS true`.

### S9. The workspace list from the key

**Source:** 12.W2

**Run:**

1. Make sure the scratch workspace from S1 exists on `ALIAS` and is stopped (`sandy --stop --workspace SCRATCH`).
2. Press the `tidepool_new()` key and choose `ALIAS`.
3. Choose the scratch workspace by its number, and "none" for the group.

**Expect:** The list appears in the `tidepool: new session` tab, with the scratch workspace not marked `running`. The start succeeds, the tab closes, and the session's own tab appears after the refresh.

**If not:** Report the tab's text and the script console.

## tidepool groups

### G1. Suggestions from your real hosts

**Source:** 11.G1

**Run:**

```sh
tidepool groups --suggest
cp ~/.sandy/tidepool.conf /tmp/tp.conf
tidepool groups --suggest >> /tmp/tp.conf
tidepool list --config /tmp/tp.conf
```

**Expect:** The header line counts your workspaces and hosts, and no host is reported unless it is really down. Every proposal lists real workspaces under a plausible name, with notes where a pattern was replaced by exact paths. No sandbox whose folder you deleted appears. `list` loads `/tmp/tp.conf` without an error and shows the proposed groups for running sessions in them.

**If not:** Record which workspace was clustered or named wrongly, and the line.

### G2. An assisted write, on a copy

**Source:** 11.G2

**Run:**

```sh
cp ~/.sandy/tidepool.conf /tmp/tp.conf
tidepool groups --assist --config /tmp/tp.conf
```

Accept one group, rename one, split one, merge one into an existing group if offered, skip the rest. Read the diff and answer `y`. Then:

```sh
cmp /tmp/tp.conf.bak ~/.sandy/tidepool.conf
diff ~/.sandy/tidepool.conf /tmp/tp.conf
tidepool list --config /tmp/tp.conf
tidepool groups --assist --config /tmp/tp.conf
```

At the first question of the last command press Ctrl-D.

**Expect:** After the write, `tidepool: wrote /tmp/tp.conf (the previous text is in /tmp/tp.conf.bak) ...`. `cmp` prints nothing. `diff` shows only added lines, the same as the diff shown. `list` shows the sessions in their new groups. After Ctrl-D: `tidepool: groups: cancelled; /tmp/tp.conf not changed`, exit status 130, and the file as before.

**If not:** Report the diff shown, the diff from the shell, and the message.

### G3. The new tab groups and misc after a refresh

**Source:** 11.G3

**Run:**

1. After accepting groups into your real `~/.sandy/tidepool.conf` (or copying `/tmp/tp.conf` over it), install this version's `tidepool_tabs.py` as in I1 or I2 and restart iTerm2.
2. Run `tidepool iterm` once in a terminal, then press the refresh key.
3. Close tidepool's window, run `tidepool iterm` again and press the refresh key once more.

**Expect:** The new groups appear as tab groups with their colours. Ungrouped sessions are in a grey tab group named `misc`, which collapses like the others. In the fresh window (3) `misc` is last.

**If not:** Record, for the existing window (2), where a tab group created after `misc` appears (before or after it); the script does not reorder tabs.

### G4. Renaming the misc group

**Source:** 11.G4

**Run:**

1. Add `ungrouped_group = other` to the `[iterm]` section of your config (add the section if you have none) and press the refresh key.
2. Then add a `[group other]` section with any `match` and run `tidepool list`. Undo both edits afterwards.

**Expect:** (1) A grey `other` tab group holds the ungrouped tabs. The old `misc` group is left empty or closes, since the script never renames groups; record which. (2) Exit status 2 and `[group other]: other is also the iTerm2 tab group for ungrouped sessions ([iterm] ungrouped_group = other); rename one of them`.

**If not:** Report the iTerm2 tab bar and the output.

## tidepool restart

`SCRATCH` is as in "tidepool start"; `NAME` is what the session's tab title shows after `ALIAS:`. Before R2, start a scratch session: `tidepool start --no-group -- ALIAS SCRATCH`. R3, R4, R6 and R8 restart sessions on the host; stop the scratch sessions afterwards with `sandy --stop --workspace SCRATCH`.

### R1. No selector

**Source:** 20.M1

**Run:**

```sh
tidepool restart; echo $?
```

**Expect:** `tidepool: restart: say which sessions to restart: ...` naming `--all`, `--host H` and `HOST:NAME`, then `2`. Nothing happens on any host.

**If not:** Report the output.

### R2. The plan, declined

**Source:** 20.M2

**Run:**

```sh
tidepool list
tidepool restart ALIAS:NAME
tidepool list
```

At the question answer `n`.

**Expect:** `Restart plan:`, the line about building the images on `ALIAS`, the session with its activity (or `activity unknown`), the warning paragraph, `Restart 1 session? [y/N]`, then `Nothing was restarted.` and exit status 0. The second list shows the same STARTED time as the first.

**If not:** Report the whole output (names and paths replaced).

### R3. Restart one

**Source:** 20.M3

**Run:**

1. Open the scratch session's tab and say something to the agent.
2. Run `tidepool restart ALIAS:NAME` in another terminal and answer `y`.
3. Run `tidepool list`, and watch the tab without pressing anything.

**Expect:** `ALIAS: building images...`, an `ALIAS: build:` line, `ALIAS:NAME: restarting...`, `ALIAS:NAME: restarted`, `Restarted 1 of 1 sessions.`, exit status 0. The list shows a later STARTED time. The tab shows `tidepool: ALIAS: the session has ended`, then `tidepool: ALIAS: tidepool restart is restarting this session; waiting up to 3 minutes for it to come back (Ctrl-C to stop)`, and reattaches by itself; the conversation is the same.

**If not:** Report the whole output and what the tab shows.

### R4. A whole host after one build

**Source:** 20.M4

**Run:**

With two scratch sessions running on `ALIAS` (and no session there that you mind restarting):

```sh
tidepool restart --host ALIAS --yes; echo $?
```

**Expect:** One `ALIAS: building images...` line, then each session restarting and restarted in turn, and `0`.

**If not:** Report the whole output.

### R5. An older sandy

**Source:** 20.M5

**Run:**

On a host `OLD` whose `sandy --version` is older than 2.16.0:

```sh
tidepool restart --host OLD --yes; echo $?
```

**Expect:** `OLD: skipped: does not support restart: ...`, `Nothing to restart.` and `1`. If no host has an older sandy, write `n/a`.

**If not:** Report the whole output.

### R6. A tab reattaches by itself after a restart

**Source:** 21.M1

**Run:**

1. With `attach = enter`, open the scratch session's tab and press Enter.
2. In another terminal run `tidepool restart ALIAS:NAME --yes` and leave the tab alone.
3. When the tab is attached again, run `ls ~/Library/Application\ Support/tidepool/restart-markers/`.

**Expect:** The tab shows `tidepool: ALIAS: the session has ended`, then `tidepool: ALIAS: tidepool restart is restarting this session; waiting up to 3 minutes for it to come back (Ctrl-C to stop)`, no placeholder, and it is attached again within about a minute without a key. The folder is empty afterwards.

**If not:** Record the tab's last lines, **including whether it printed `the session has ended` or `no session for`** (sandy's exit 0 or 4).

### R7. Ending a session by hand still shows "Session ended"

**Source:** 21.M2

**Run:**

1. Right after R6, type `/exit` in the agent in that tab.

**Expect:** `Session ended. Press Enter to reattach, or Ctrl-D to close.`, and no line about waiting for a restart.

**If not:** Report what the tab shows.

### R8. The same with attach = select

**Source:** 21.M3

**Run:**

1. Set `attach = select`, start the scratch session again, refresh, and select the scratch tab (it attaches).
2. Staying on that tab, run `tidepool restart ALIAS:NAME --yes` from another terminal.

**Expect:** As R6: the tab reattaches with no key and no click, and no `[I` or `[O` appears.

**If not:** Report what the tab shows.

## tidepool restore

`SCRATCH` is as in "tidepool start". B2 to B4, B6 and B7 stop and start sessions on a host: `sandy --stop-all --yes` stops **every** session there, so run them when that is fine. Use scratch sessions (`tidepool start --no-group -- ALIAS SCRATCH`), and stop them afterwards with `sandy --stop --workspace SCRATCH` on the host.

### B1. Refusals

**Source:** 22.M1

**Run:**

```sh
tidepool restore; echo $?
tidepool restore ALIAS:NAME; echo $?
```

**Expect:** `tidepool: restore: say which hosts to restore: ...` naming `--all` and `--host H`, then `2`; then the `whole hosts` line suggesting `--host ALIAS`, then `2`. Nothing happens on any host.

**If not:** Report the output.

### B2. After stopping every session, declined

**Source:** 22.M2

**Run:**

1. On the host, run `sandy --stop-all --yes`.
2. On the Mac, run the commands below and answer `n` at the question.

```sh
tidepool restore --host ALIAS; echo $?
tidepool list
```

**Expect:** `Restore plan ...`, `ALIAS: N to restore (start N, take over 0):`, a `restore:` line for each stopped session, the warning, `Restore N sessions? [y/N]`, `Nothing was restored.` and `0`. The list does not show the sessions.

**If not:** Report the whole output (names and paths replaced).

### B3. Restore, and the tabs appear

**Source:** 22.M3

**Run:**

With iTerm2 running and the tidepool window open, after B2, run this and answer `y`:

```sh
tidepool restore --host ALIAS; echo $?
tidepool list
```

**Expect:** `ALIAS: restoring N sessions...`, a `restored (...)` line per session, `Restore finished: N restored, ...`, `Asked iTerm2 to refresh ...` and `0`. The tidepool window comes to the front and has a tab per restored session within about 15 seconds. The list shows them. On the first run, macOS asks whether your terminal may control iTerm2 (from an iTerm2 tab: “iTerm” wants access to control “iTerm”) and iTerm2 asks “An application in iTerm2 wants to use AppleScript”: allow both within 30 seconds, or the restore falls back to `tidepool iterm` (then run B2 and B3 again).

**If not:** Report the whole output, any other macOS or iTerm2 prompt, and the script's console (Scripts > Manage > Console).

### B4. After a host reboot: take-overs

**Source:** 22.M4

**Run:**

1. With scratch sessions running on `ALIAS`, reboot the host (or restart its Docker).
2. Run the command below and answer `y`.

```sh
tidepool restore --host ALIAS
```

**Expect:** `take over:` lines in the plan, then `taken over (...)` lines; each session's tab attaches.

**If not:** Report the whole output.

### B5. An older sandy

**Source:** 22.M5

**Run:**

On a host `OLD` whose `sandy --version` is older than 2.16.0:

```sh
tidepool restore --host OLD --yes; echo $?
```

**Expect:** `OLD: skipped: does not support restore: ...`, `Nothing to restore.` and `1`. If no host has an older sandy, write `n/a`.

**If not:** Report the whole output.

### B6. iTerm2 not running

**Source:** 22.M6

**Run:**

1. After `sandy --stop-all --yes` on the host, quit iTerm2.
2. In Terminal.app run the command below.
3. Open iTerm2 and press the refresh key.

```sh
tidepool restore --host ALIAS --yes
```

**Expect:** `iTerm2 is not running; updating the profiles with tidepool iterm instead`, `wrote N profiles ...`, the `open iTerm2 and press the refresh key` line, and **iTerm2 is not launched**. After step 3 the tabs appear.

**If not:** Report the whole output and whether iTerm2 started.

### B7. The script not loaded

**Source:** 22.M7

**Run:**

1. With iTerm2 running, make sure the tidepool script is not: stop it under Scripts > Manage (or act before it has started).
2. After `sandy --stop-all --yes` on a host with one scratch session, run the command below in another terminal.

```sh
time tidepool restore --host ALIAS --yes
```

**Expect:** Within 30 seconds of the restore finishing, `could not ask iTerm2 to refresh (...)` followed by the `tidepool iterm` output and the `press the refresh key` line. Record exactly what happens: that line and its reason, or `Asked iTerm2 ...`, any iTerm2 alert, and how long it took.

**If not:** If `Asked iTerm2 ...` is printed and no tab appears, report it (the step 22 plan's question 1 then needs revisiting).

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
| I8 | |
| I9 | |
| H1 | |
| H2 | |
| H3 | |
| H4 | |
| L1 | |
| L2 | |
| L3 | |
| L4 | |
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
| T17 | |
| T18 | |
| T19 | |
| T20 | |
| T21 | |
| T22 | |
| T23 | |
| T24 | |
| T25 | |
| T26 | |
| T27 | |
| T28 | |
| T29 | |
| T30 | |
| T31 | |
| T32 | |
| T33 | |
| F1 | |
| F2 | |
| F3 | |
| F4 | |
| F5 | |
| S1 | |
| S2 | |
| S3 | |
| S4 | |
| S5 | |
| S6 | |
| S7 | |
| S8 | |
| S9 | |
| G1 | |
| G2 | |
| G3 | |
| G4 | |
| R1 | |
| R2 | |
| R3 | |
| R4 | |
| R5 | |
| R6 | |
| R7 | |
| R8 | |
| B1 | |
| B2 | |
| B3 | |
| B4 | |
| B5 | |
| B6 | |
| B7 | |
