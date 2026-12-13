"""The iTerm2 script: open tabs for new tidepool sessions and group them.

Install by hand as ``tidepool_tabs.py`` in iTerm2's Scripts/AutoLaunch folder.
It stays running and registers the script functions ``tidepool_refresh()`` and
``tidepool_new()``, which keys can invoke. A refresh first runs a quick phase: it
brings the tidepool window to the front, or opens it from the last layout, before the
slow ``tidepool iterm`` runs. Reads the layout file ``tidepool iterm`` writes
(docs/DESIGN.md 3.5) and imports nothing from tidepool, so it runs alone in
iTerm2's Python.
"""

import asyncio
import json
import os
import sys

import iterm2

LAYOUT_VERSION = 1
REFRESH_TIMEOUT = 600.0     # seconds before the child is killed
PROFILE_WAIT = 10.0         # seconds to wait for iTerm2 to load the profiles
PROFILE_POLL = 0.25         # seconds between profile queries
ALERT_TITLE = "tidepool refresh failed"
START_ALERT_TITLE = "tidepool new session failed"
START_TAB_TITLE = "tidepool: new session"
EXIT_PREFIX = "start-"
EXIT_SUFFIX = ".exit"
_SAFE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@%+=:,./-_"
_refresh = {"task": None}   # the running refresh task, if any (keeps a reference)
_starts = set()             # running new-session tasks (keeps references)
QUICK_LINE = "tidepool: opened %d tab(s) from the last layout"
CLOSED_LINE = "tidepool: closed %d tab(s) for sessions that have ended"
FRONT_FAIL = "tidepool: could not bring up the window: %s"
_window = {"lock": None, "loop": None}
_quicks = set()             # running quick-phase-only tasks of skipped presses
ACTIVITY_STATES = ("waiting", "working", "idle", "ended")   # as printstate's
ACTIVITY_SEP = " \u00b7 "     # as tidepool.iterm.ACTIVITY_SEPARATOR
POLL_FIRST_DELAY = 30.0     # seconds after the script starts before the loop looks
POLL_RECHECK = 30.0         # longest single sleep of the loop
POLL_MIN_GAP = 1.0          # shortest sleep between two polls
POLL_TIMEOUT = 330.0        # seconds before the poll's child is killed
POLL_ON = "tidepool: activity: polling every %d seconds while the tidepool window is open"
POLL_OFF = "tidepool: activity: polling is off ([iterm] activity_poll = 0)"
POLL_SET = "tidepool: activity: updated %d tab title(s)"
POLL_FAIL = "tidepool: activity poll failed: %s"
_poll = {"task": None, "running": False, "shown": {}, "guids": {},
         "failure": None, "announced": None}


class LayoutError(Exception):
    pass


def say(text):
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def default_layout_path(home):
    return os.path.join(
        home, "Library", "Application Support", "tidepool", "iterm-layout.json"
    )


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def load_layout(path):
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raise LayoutError("%s: not found; run `tidepool iterm` first" % path)
    except OSError as e:
        raise LayoutError("%s: %s" % (path, e.strerror or e))
    try:
        layout = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise LayoutError("%s: not valid JSON" % path)
    if not isinstance(layout, dict):
        raise LayoutError("%s: not a JSON object" % path)
    v = layout.get("layout_version")
    if v != LAYOUT_VERSION or isinstance(v, bool):
        raise LayoutError(
            "%s: layout_version %r; this script reads %d" % (path, v, LAYOUT_VERSION)
        )
    prefix = layout.get("guid_prefix")
    if not isinstance(prefix, str) or prefix == "":
        raise LayoutError("%s: guid_prefix is not a non-empty string" % path)
    groups = layout.get("groups")
    tabs = layout.get("tabs")
    if not isinstance(groups, list) or not isinstance(tabs, list):
        raise LayoutError("%s: groups and tabs must be lists" % path)
    names = set()
    for g in groups:
        ok = isinstance(g, dict) and isinstance(g.get("name"), str)
        c = g.get("color") if ok else None
        ok = ok and isinstance(c, dict) and all(
            _is_int(c.get(k)) and 0 <= c[k] <= 255 for k in ("r", "g", "b")
        )
        if not ok:
            raise LayoutError("%s: a group has no name or a bad color" % path)
        names.add(g["name"])
    argv = layout.get("refresh_argv")
    if "refresh_argv" in layout and not (
        isinstance(argv, list)
        and argv
        and all(isinstance(a, str) and a != "" for a in argv)
    ):
        raise LayoutError("%s: refresh_argv is not a list of strings" % path)
    sargv = layout.get("start_argv")
    if "start_argv" in layout and not (
        isinstance(sargv, list)
        and sargv
        and all(isinstance(a, str) and a != "" for a in sargv)
    ):
        raise LayoutError("%s: start_argv is not a list of strings" % path)
    if "parent_profile" in layout and not (
        isinstance(layout["parent_profile"], str) and layout["parent_profile"] != ""
    ):
        raise LayoutError("%s: parent_profile is not a non-empty string" % path)
    if "path" in layout and not (
        isinstance(layout["path"], str) and layout["path"] != ""
    ):
        raise LayoutError("%s: path is not a non-empty string" % path)
    if "activity_poll" in layout:
        n = layout["activity_poll"]
        if not (_is_int(n) and (n == 0 or 5 <= n <= 3600)):
            raise LayoutError("%s: activity_poll is not 0 or 5 to 3600" % path)
    aargv = layout.get("activity_argv")
    if "activity_argv" in layout and not (
        isinstance(aargv, list)
        and aargv
        and all(isinstance(a, str) and a != "" for a in aargv)
    ):
        raise LayoutError("%s: activity_argv is not a list of strings" % path)
    for t in tabs:
        ok = (
            isinstance(t, dict)
            and isinstance(t.get("guid"), str)
            and t["guid"].startswith(prefix)
            and isinstance(t.get("profile"), str)
            and (t.get("group") is None or t.get("group") in names)
            and (
                "title" not in t
                or (isinstance(t["title"], str) and t["title"] != "")
            )
        )
        if not ok:
            raise LayoutError("%s: a tab is malformed" % path)
    return layout


def _too_old(e):
    return type(e).__name__ == "AppVersionTooOld"


async def _create_tab(window, entry):
    try:
        return await window.async_create_tab(profile_guid=entry["guid"]), False
    except Exception as e:
        if not (isinstance(e, TypeError) or _too_old(e)):
            raise
    return await window.async_create_tab(profile=entry["profile"]), True


async def _create_window(connection, entry):
    try:
        w = await iterm2.Window.async_create(connection, profile_guid=entry["guid"])
        return w, False
    except Exception as e:
        if not (isinstance(e, TypeError) or _too_old(e)):
            raise
    w = await iterm2.Window.async_create(connection, profile=entry["profile"])
    return w, True


async def find_tidepool_window(app, prefix):
    """(tabs by profile GUID, the window with most tidepool tabs or None)."""
    # Index every tidepool tab by the GUID of its profile.
    tab_guid = {}
    by_guid = {}
    per_window = {}
    windows = list(app.terminal_windows)
    for window in windows:
        for tab in window.tabs:
            for session in tab.sessions:
                try:
                    profile = await session.async_get_profile()
                except Exception:
                    continue
                guid = profile.original_guid or profile.guid
                if isinstance(guid, str) and guid.startswith(prefix):
                    if tab.tab_id not in tab_guid:
                        tab_guid[tab.tab_id] = guid
                        per_window[window.window_id] = (
                            per_window.get(window.window_id, 0) + 1
                        )
                    by_guid.setdefault(guid, (window, tab))
    window = None
    best = 0
    for w in windows:
        n = per_window.get(w.window_id, 0)
        if n > best:
            window, best = w, n
    return by_guid, window


def plan_regroup(layout, current, existing):
    """Regroup actions, in the order to carry them out.

    layout: a loaded layout. current: {guid: group_id or None} for the layout's
    tabs that are in the tidepool window. existing: {name: group_id}, the first
    tab group of each name in that window. Returns a list of tuples:
      ("create", name, [guid, ...], (r, g, b))
      ("add", guid, name)
      ("remove", guid)
    """
    plan = []
    created = set()
    for g in layout["groups"]:
        name = g["name"]
        members = [
            t["guid"] for t in layout["tabs"]
            if t["group"] == name and t["guid"] in current
        ]
        if not members:
            continue
        if name not in existing and name not in created:
            c = g["color"]
            plan.append(("create", name, members, (c["r"], c["g"], c["b"])))
            created.add(name)
            continue
        for guid in members:
            if name in created or current[guid] != existing[name]:
                plan.append(("add", guid, name))
    for t in layout["tabs"]:
        guid = t["guid"]
        if t["group"] is None and guid in current and current[guid] is not None:
            plan.append(("remove", guid))
    return plan


def window_lock():
    """The lock that serialises quick phases and the refresh's apply.

    Call only inside a coroutine. On 3.9 a Lock binds to the loop current at its
    construction, so it is made lazily and again when the running loop changes."""
    loop = asyncio.get_event_loop()
    if _window["lock"] is None or _window["loop"] is not loop:
        _window["lock"] = asyncio.Lock()
        _window["loop"] = loop
    return _window["lock"]


async def loaded_guids(connection):
    """GUIDs of the profiles iTerm2 has loaded now, or None if it cannot say."""
    try:
        profiles = await iterm2.PartialProfile.async_query(connection)
        return set(p.guid for p in profiles)
    except Exception:
        return None


async def bring_to_front(app, window, ignoring_other_apps):
    await app.async_activate(
        raise_all_windows=False, ignoring_other_apps=ignoring_other_apps
    )
    await window.async_activate()


def ended_quick_tabs(opened, layout):
    """The tabs of ``opened`` [(guid, tab), ...] whose guid is not in the layout."""
    keep = set(t["guid"] for t in layout["tabs"])
    return [tab for guid, tab in opened if guid not in keep]


async def apply_layout(connection, layout, record=None):
    counts = {
        "opened": 0, "by_name": 0, "failed": 0, "groups_created": 0,
        "moved": 0, "ungrouped": 0, "window_created": 0,
    }
    prefix = layout["guid_prefix"]
    app = await iterm2.async_get_app(connection)
    if record is not None:
        record["app"] = app
        record.setdefault("opened", [])

    by_guid, window = await find_tidepool_window(app, prefix)
    if record is not None:
        record["window"] = window

    # Open tabs for sessions that have none anywhere.
    mine = {}
    for guid, (w, tab) in by_guid.items():
        if window is not None and w.window_id == window.window_id:
            mine[guid] = tab
    for entry in layout["tabs"]:
        guid = entry["guid"]
        if guid in by_guid:
            continue
        try:
            if window is None:
                created, named = await _create_window(connection, entry)
                if created is not None:
                    window = created
                    counts["window_created"] = 1
                    if record is not None:
                        record["window"] = window
                    tab = window.current_tab
                else:
                    tab = None
            else:
                tab, named = await _create_tab(window, entry)
        except Exception as e:
            say("tidepool: could not open %s: %s" % (entry["profile"], e))
            counts["failed"] += 1
            continue
        if tab is None:
            say("tidepool: could not open %s: the session ended at once" % entry["profile"])
            counts["failed"] += 1
            continue
        counts["opened"] += 1
        if record is not None:
            record["opened"].append((guid, tab))
        if named:
            counts["by_name"] += 1
        mine[guid] = tab

    if window is None:
        return counts

    # Regroup: only tabs in the layout, only in the tidepool window.
    current = {
        t["guid"]: (mine[t["guid"]].tab_group.group_id
                    if mine[t["guid"]].tab_group else None)
        for t in layout["tabs"] if t["guid"] in mine
    }
    existing = {}
    groups = {}
    for g in window.tab_groups:
        existing.setdefault(g.name, g.group_id)
        groups.setdefault(g.name, g)
    for action in plan_regroup(layout, current, existing):
        if action[0] == "create":
            _, name, guids, (r, g, b) = action
            groups[name] = await window.async_create_tab_group(
                name, [mine[x] for x in guids], iterm2.Color(r, g, b)
            )
            counts["groups_created"] += 1
        elif action[0] == "add":
            await mine[action[1]].async_add_to_tab_group(groups[action[2]])
            counts["moved"] += 1
        else:
            await mine[action[1]].async_remove_from_tab_group()
            counts["ungrouped"] += 1
    return counts


def summary_line(c):
    return (
        "tidepool: opened %d tab(s) (%d by profile name), created %d group(s), "
        "moved %d, ungrouped %d, failed %d"
        % (c["opened"], c["by_name"], c["groups_created"], c["moved"],
           c["ungrouped"], c["failed"])
    )


async def main(connection):
    path = default_layout_path(os.path.expanduser("~"))
    try:
        layout = load_layout(path)
    except LayoutError as e:
        say("tidepool: %s" % e)
        return
    c = await apply_layout(connection, layout)
    say(summary_line(c))


def child_env(environ, path=None):
    """The refresh's environment. ``path`` is the PATH the last terminal run
    recorded: iTerm2's script environment has only the system PATH, with
    which a local sandy cannot find docker."""
    env = dict(environ)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env.pop("TIDEPOOL_PATH", None)
    if path:
        env["PATH"] = path
        # What the run records: PATH itself may have gained a launcher's
        # folders (pyenv's python3 prepends its own) by the time it records.
        env["TIDEPOOL_PATH"] = path
    return env


def read_refresh(path):
    """(refresh_argv, recorded PATH or None) from the layout."""
    layout = load_layout(path)
    argv = layout.get("refresh_argv")
    if argv is None:
        raise LayoutError(
            "%s: has no refresh command; run `tidepool iterm` once in a "
            "terminal first" % path
        )
    return argv, layout.get("path")


async def wait_for_profiles(connection, guids):
    """GUIDs iTerm2 still has not loaded after PROFILE_WAIT seconds."""
    if not guids:
        return set()
    loop = asyncio.get_event_loop()
    end = loop.time() + PROFILE_WAIT
    while True:
        try:
            profiles = await iterm2.PartialProfile.async_query(connection)
        except Exception:
            return set()
        missing = set(guids) - set(p.guid for p in profiles)
        if not missing or loop.time() >= end:
            return missing
        await asyncio.sleep(PROFILE_POLL)


async def _fail(connection, message, rc=None):
    say("tidepool: refresh failed: " + message)
    try:
        await iterm2.Alert(ALERT_TITLE, message).async_run(connection)
    except Exception:
        pass
    return {"exit": rc, "applied": False, "counts": None, "error": message,
            "closed": 0}


async def quick_phase(connection, home=None):
    """Bring the tidepool window up from the last layout. Never raises."""
    result = {"ran": False, "window_found": False, "opened": [], "activated": False}
    try:
        if home is None:
            home = os.path.expanduser("~")
        try:
            layout = load_layout(default_layout_path(home))
        except LayoutError:
            return result
        result["ran"] = True
        async with window_lock():
            app = await iterm2.async_get_app(connection)
            _, window = await find_tidepool_window(app, layout["guid_prefix"])
            if window is not None:
                result["window_found"] = True
            else:
                loaded = await loaded_guids(connection)
                tabs = [t for t in layout["tabs"]
                        if loaded is None or t["guid"] in loaded]
                if tabs:
                    rec = {"opened": result["opened"]}
                    try:
                        await apply_layout(connection, dict(layout, tabs=tabs), rec)
                    finally:
                        window = rec.get("window")
                if result["opened"]:
                    say(QUICK_LINE % len(result["opened"]))
            if window is not None:
                await bring_to_front(app, window, True)
                result["activated"] = True
    except Exception as e:
        say(FRONT_FAIL % e)
    return result


async def press(connection, home=None):
    q = await quick_phase(connection, home)
    r = await refresh(connection, home, quick=q)
    r["quick"] = q
    return r


async def refresh(connection, home=None, quick=None):
    rc = None
    try:
        if home is None:
            home = os.path.expanduser("~")
        path = default_layout_path(home)
        try:
            argv, run_path = read_refresh(path)
        except LayoutError as e:
            return await _fail(connection, str(e))
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=home,
                env=child_env(os.environ, run_path)
            )
        except OSError as e:
            return await _fail(
                connection, "cannot run %s: %s" % (argv[0], e.strerror or e)
            )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), REFRESH_TIMEOUT)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
            return await _fail(
                connection,
                "tidepool iterm did not finish within %g seconds" % REFRESH_TIMEOUT,
            )
        out_lines = out.decode("utf-8", errors="replace").splitlines()
        err_lines = err.decode("utf-8", errors="replace").splitlines()
        for line in out_lines + err_lines:
            say(line)
        rc = proc.returncode
        if rc not in (0, 1):
            message = "tidepool iterm exited with status %d" % rc
            if err_lines:
                message += "\n" + "\n".join(err_lines[-10:])
            return await _fail(connection, message, rc)
        try:
            layout = load_layout(path)
        except LayoutError as e:
            return await _fail(connection, str(e), rc)
        missing = await wait_for_profiles(
            connection, [t["guid"] for t in layout["tabs"]]
        )
        if missing:
            say(
                "tidepool: iTerm2 has not loaded %d profile(s) after %g seconds; "
                "opening the rest" % (len(missing), PROFILE_WAIT)
            )
        closed = 0
        async with window_lock():
            rec = {}
            counts = await apply_layout(
                connection, layout, record=rec if quick is not None else None
            )
            say(summary_line(counts))
            if quick is not None:
                if counts["window_created"] and rec.get("window") is not None:
                    try:
                        await bring_to_front(rec["app"], rec["window"], False)
                    except Exception as e:
                        say(FRONT_FAIL % e)
                for tab in ended_quick_tabs(quick["opened"], layout):
                    try:
                        await tab.async_close(force=True)
                        closed += 1
                    except Exception:
                        pass
                if closed:
                    say(CLOSED_LINE % closed)
        return {"exit": rc, "applied": True, "counts": counts, "error": None,
                "closed": closed}
    except Exception as e:
        return await _fail(connection, repr(e), rc)


def sh_quote(s):
    """Same output as shlex.quote, without importing it."""
    if s == "":
        return "''"
    if all(c in _SAFE for c in s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


def start_tab_command(start_argv, exit_path, path=None):
    """The iTerm2 ``Command`` of the start tab, or None if it cannot hold it.

    iTerm2 runs the words directly, with no shell, so the status is written by an
    explicit ``/bin/sh -c``."""
    inner = " ".join(sh_quote(a) for a in start_argv)
    inner += "; echo $? > " + sh_quote(exit_path)
    words = (["/usr/bin/env", "PATH=" + path] if path else []) + ["/bin/sh", "-c", inner]
    for w in words:
        if "$$" in w or any(ord(c) < 32 or ord(c) == 127 for c in w):
            return None
    return " ".join(sh_quote(w) for w in words).replace("\\", "\\\\")


def read_exit_file(path):
    """(status or None, problem or None); removes the file after reading."""
    try:
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            return None, "no exit status was written (%s not found)" % path
        except OSError as e:
            return None, "cannot read %s: %s" % (path, e.strerror or e)
        try:
            text = raw.decode("utf-8").strip()
            status = int(text)
        except ValueError:
            return None, "%s does not hold an exit status" % path
        if not (text.isascii() and text.isdigit()) or not 0 <= status <= 255:
            return None, "%s does not hold an exit status" % path
        return status, None
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def start_outcome(status, problem):
    """(close the tab?, console message)."""
    if status == 0:
        return True, "tidepool: new session: started; closing its tab and refreshing"
    if status is None:
        return False, "tidepool: new session: %s; its tab is left open" % problem
    return False, (
        "tidepool: new session: tidepool start exited with status %d; its tab "
        "is left open" % status
    )


async def _start_fail(connection, message):
    say("tidepool: new session failed: " + message)
    try:
        await iterm2.Alert(START_ALERT_TITLE, message).async_run(connection)
    except Exception:
        pass
    return {"exit": None, "closed": False, "refreshed": False, "error": message}


async def _open_start_tab(connection, window, parent, lwp):
    if window is None:
        created = await iterm2.Window.async_create(
            connection, profile=parent, profile_customizations=lwp
        )
        return None if created is None else created.current_tab
    return await window.async_create_tab(profile=parent, profile_customizations=lwp)


async def new_session(connection, home=None):
    try:
        if home is None:
            home = os.path.expanduser("~")
        path = default_layout_path(home)
        try:
            layout = load_layout(path)
        except LayoutError as e:
            return await _start_fail(connection, str(e))
        if "start_argv" not in layout:
            return await _start_fail(
                connection,
                "%s: has no start command; run `tidepool iterm` once in a "
                "terminal first" % path,
            )
        exit_path = os.path.join(
            os.path.dirname(path), EXIT_PREFIX + os.urandom(8).hex() + EXIT_SUFFIX
        )
        command = start_tab_command(layout["start_argv"], exit_path, layout.get("path"))
        if command is None:
            return await _start_fail(
                connection, "the start command cannot be put in an iTerm2 command"
            )
        lwp = iterm2.LocalWriteOnlyProfile()
        lwp.set_use_custom_command("Yes")
        lwp.set_command(command)
        lwp.set_close_sessions_on_end(False)
        lwp.set_use_custom_tab_title(True)
        lwp.set_custom_tab_title(START_TAB_TITLE)
        app = await iterm2.async_get_app(connection)
        _, window = await find_tidepool_window(app, layout["guid_prefix"])
        parent = layout.get("parent_profile")
        async with iterm2.SessionTerminationMonitor(connection) as mon:
            # Subscribed before the tab exists, so a start that ends at once is seen.
            try:
                tab = await _open_start_tab(connection, window, parent, lwp)
            except Exception as e:
                if parent is None:
                    return await _start_fail(connection, "could not open a tab: %s" % e)
                say(
                    "tidepool: new session: profile %s could not be used (%s); "
                    "using the default profile" % (parent, e)
                )
                try:
                    tab = await _open_start_tab(connection, window, None, lwp)
                except Exception as e2:
                    return await _start_fail(connection, "could not open a tab: %s" % e2)
            session = None
            if tab is not None:
                session = tab.sessions[0]
                while True:
                    # No time limit: a first start may build images for minutes.
                    if await mon.async_get() == session.session_id:
                        break
        status, problem = read_exit_file(exit_path)
        close, message = start_outcome(status, problem)
        say(message)
        closed = False
        refreshed = False
        if close:
            if session is not None:
                try:
                    await session.async_close(force=True)
                    closed = True
                except Exception as e:
                    say("tidepool: new session: could not close its tab: %s" % e)
            while _refresh["task"] is not None and not _refresh["task"].done():
                await asyncio.wait([_refresh["task"]])
            start_refresh(connection, home)
            await _refresh["task"]
            refreshed = True
        return {"exit": status, "closed": closed, "refreshed": refreshed, "error": None}
    except Exception as e:
        return await _start_fail(connection, repr(e))


def start_new(connection, home=None):
    task = asyncio.ensure_future(new_session(connection, home))
    _starts.add(task)
    task.add_done_callback(_starts.discard)
    return "started"


def start_refresh(connection, home=None, quick=False):
    task = _refresh["task"]
    if task is not None and not task.done():
        say("tidepool: a refresh is already running; this one is skipped")
        if quick:
            t = asyncio.ensure_future(quick_phase(connection, home))
            _quicks.add(t)
            t.add_done_callback(_quicks.discard)
        return "busy"
    run = press if quick else refresh
    _refresh["task"] = asyncio.ensure_future(run(connection, home))
    return "started"


async def daemon(connection):
    @iterm2.RPC
    async def tidepool_refresh():
        return start_refresh(connection, quick=True)

    try:
        await tidepool_refresh.async_register(connection)
    except Exception as e:
        say("tidepool: could not register tidepool_refresh(): %s" % e)
        return
    @iterm2.RPC
    async def tidepool_new():
        return start_new(connection)

    new_ok = True
    try:
        await tidepool_new.async_register(connection)
    except Exception as e:
        new_ok = False
        say("tidepool: could not register tidepool_new(): %s" % e)
    say("tidepool: ready; bind a key to the script function tidepool_refresh()")
    if new_ok:
        say("tidepool: bind a key to the script function tidepool_new() to "
            "start a session")
    start_polling(connection)


def activity_states(text):
    """{(host, sandbox): summary or None} from `tidepool list --json` output."""
    try:
        doc = json.loads(text)
    except ValueError:
        raise ValueError("tidepool list did not print JSON")
    if not isinstance(doc, dict):
        raise ValueError("tidepool list did not print a JSON object")
    v = doc.get("schema_version")
    if not _is_int(v) or v != 1:
        raise ValueError("tidepool list printed schema_version %r; expected 1" % (v,))
    sessions = doc.get("sessions")
    if not isinstance(sessions, list):
        raise ValueError("tidepool list printed no sessions list")
    out = {}
    for e in sessions:
        if not isinstance(e, dict):
            continue
        host, sandbox = e.get("host"), e.get("sandbox")
        if not isinstance(host, str) or not isinstance(sandbox, str):
            continue
        a = e.get("activity")
        summary = a.get("summary") if isinstance(a, dict) else None
        if not (isinstance(summary, str) and summary in ACTIVITY_STATES):
            summary = None
        out[(host, sandbox)] = summary
    return out


def compose_title(base, summary):
    """base + ACTIVITY_SEP + summary when summary is a known state, else base."""
    if isinstance(summary, str) and summary in ACTIVITY_STATES:
        return base + ACTIVITY_SEP + summary
    return base


def plan_titles(layout, states, tabs, shown):
    """[(tab_id, title, base)] to set, in the order of `tabs`."""
    by_guid = {}
    for t in layout["tabs"]:
        if isinstance(t.get("title"), str):
            by_guid[t["guid"]] = t
    plan = []
    for tab_id, guid in tabs:
        t = by_guid.get(guid)
        if t is not None:
            base = t["title"]
            title = compose_title(base, states.get((t.get("host"), t.get("sandbox"))))
        elif tab_id in shown:
            base = shown[tab_id][1]
            title = base
        else:
            continue
        if shown.get(tab_id, (None,))[0] != title:
            plan.append((tab_id, title, base))
    return plan


def poll_decision(interval, last_start, now):
    """(due, delay) for the poll loop."""
    if not interval:
        return False, POLL_RECHECK
    if last_start is None:
        return True, 0
    if now - last_start >= interval:
        return True, 0
    return False, min(last_start + interval - now, POLL_RECHECK)


async def scan_tabs(app, prefix):
    """[(window, tab, guid)] for every tidepool tab in every terminal window."""
    found = []
    open_ids = set()
    for window in list(app.terminal_windows):
        for tab in window.tabs:
            decided = None
            for session in tab.sessions:
                sid = session.session_id
                open_ids.add(sid)
                if decided is not None:
                    continue
                if sid not in _poll["guids"]:
                    try:
                        profile = await session.async_get_profile()
                    except Exception:
                        continue
                    _poll["guids"][sid] = profile.original_guid or profile.guid
                guid = _poll["guids"][sid]
                if isinstance(guid, str) and guid.startswith(prefix):
                    decided = guid
            if decided is not None:
                found.append((window, tab, decided))
    for sid in list(_poll["guids"]):
        if sid not in open_ids:
            del _poll["guids"][sid]
    return found


def _refresh_running():
    t = _refresh["task"]
    return t is not None and not t.done()


def _fail_poll(result, message):
    result["error"] = message
    if message != _poll["failure"]:
        say(POLL_FAIL % message)
    _poll["failure"] = message


async def poll_once(connection, home=None):
    """One poll. Never raises."""
    result = {"skipped": None, "set": [], "error": None}
    if _poll["running"]:
        result["skipped"] = "busy"
        return result
    _poll["running"] = True
    try:
        if home is None:
            home = os.path.expanduser("~")
        path = default_layout_path(home)
        try:
            layout = load_layout(path)
        except LayoutError:
            result["skipped"] = "no-layout"
            return result
        if not layout.get("activity_poll") or "activity_argv" not in layout:
            result["skipped"] = "off"
            return result
        if _refresh_running():
            result["skipped"] = "refresh"
            return result
        app = await iterm2.async_get_app(connection)
        tabs = await scan_tabs(app, layout["guid_prefix"])
        if not tabs:
            result["skipped"] = "no-window"
            return result
        argv = layout["activity_argv"]
        failure = None
        out = b""
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=home,
                env=child_env(os.environ, layout.get("path"))
            )
        except OSError as e:
            proc = None
            failure = "cannot run %s: %s" % (argv[0], e.strerror or e)
        if proc is not None:
            try:
                out, err = await asyncio.wait_for(proc.communicate(), POLL_TIMEOUT)
            except asyncio.TimeoutError:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                await proc.wait()
                failure = "tidepool list did not finish within %g seconds" % POLL_TIMEOUT
            else:
                if proc.returncode not in (0, 1):
                    failure = "tidepool list exited with status %d" % proc.returncode
                    lines = err.decode("utf-8", errors="replace").splitlines()
                    if lines:
                        failure += ": " + lines[-1]
        if _refresh_running():
            result["skipped"] = "refresh"
            return result
        states = {}
        if failure is None:
            try:
                states = activity_states(out.decode("utf-8", errors="replace"))
            except ValueError as e:
                failure = str(e)
        try:
            layout = load_layout(path)
        except LayoutError:
            result["skipped"] = "no-layout"
            return result
        async with window_lock():
            if _refresh_running():
                result["skipped"] = "refresh"
                return result
            tabs = await scan_tabs(app, layout["guid_prefix"])
            plan = plan_titles(
                layout, states, [(tab.tab_id, guid) for _, tab, guid in tabs],
                _poll["shown"],
            )
            by_id = dict((tab.tab_id, tab) for _, tab, _ in tabs)
            for tab_id, title, base in plan:
                try:
                    await by_id[tab_id].async_set_title(title)
                except Exception:
                    continue
                _poll["shown"][tab_id] = (title, base)
                result["set"].append((tab_id, title))
            for tab_id in list(_poll["shown"]):
                if tab_id not in by_id:
                    del _poll["shown"][tab_id]
        if result["set"]:
            say(POLL_SET % len(result["set"]))
        if failure is not None:
            _fail_poll(result, failure)
        else:
            _poll["failure"] = None
        return result
    except Exception as e:
        _fail_poll(result, repr(e))
        return result
    finally:
        _poll["running"] = False


def _interval(home):
    try:
        layout = load_layout(default_layout_path(home))
    except LayoutError:
        return None
    if "activity_argv" not in layout:
        return None
    return layout.get("activity_poll")


def _announce(interval):
    if interval != _poll["announced"]:
        if interval:
            say(POLL_ON % interval)
        elif interval == 0:
            say(POLL_OFF)
    _poll["announced"] = interval


async def poll_loop(connection, home=None, sleep=None, clock=None, rounds=None):
    """Runs until cancelled; `rounds` (tests only) stops after that many wake-ups."""
    if home is None:
        home = os.path.expanduser("~")
    if sleep is None:
        sleep = asyncio.sleep
    if clock is None:
        clock = asyncio.get_event_loop().time
    await sleep(POLL_FIRST_DELAY)
    last_start = None
    n = 0
    while rounds is None or n < rounds:
        n += 1
        delay = POLL_RECHECK
        try:
            interval = _interval(home)
            _announce(interval)
            due, delay = poll_decision(interval, last_start, clock())
            if due:
                last_start = clock()
                await poll_once(connection, home)
                due, delay = poll_decision(interval, last_start, clock())
                if due:
                    delay = POLL_MIN_GAP
        except Exception as e:
            message = repr(e)
            if message != _poll["failure"]:
                say(POLL_FAIL % message)
            _poll["failure"] = message
            delay = POLL_RECHECK
        await sleep(delay)


def start_polling(connection, home=None):
    """Starts poll_loop once; a second call while it runs does nothing."""
    task = _poll["task"]
    if task is not None and not task.done():
        return "running"
    _poll["task"] = asyncio.ensure_future(poll_loop(connection, home))
    return "started"


if __name__ == "__main__":
    iterm2.run_forever(daemon)
