"""The iTerm2 script: open tabs for new tidepool sessions and group them.

Install by hand as ``tidepool_tabs.py`` in iTerm2's Scripts folder. Reads the
layout file ``tidepool iterm`` writes (docs/DESIGN.md 3.5) and imports nothing
from tidepool, so it runs alone in iTerm2's Python.
"""

import json
import os
import sys

import iterm2

LAYOUT_VERSION = 1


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
    for t in tabs:
        ok = (
            isinstance(t, dict)
            and isinstance(t.get("guid"), str)
            and t["guid"].startswith(prefix)
            and isinstance(t.get("profile"), str)
            and (t.get("group") is None or t.get("group") in names)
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


async def apply_layout(connection, layout):
    counts = {
        "opened": 0, "by_name": 0, "failed": 0, "groups_created": 0,
        "moved": 0, "ungrouped": 0, "window_created": 0,
    }
    prefix = layout["guid_prefix"]
    app = await iterm2.async_get_app(connection)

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
        if named:
            counts["by_name"] += 1
        mine[guid] = tab

    if window is None:
        return counts

    # Regroup: only tabs in the layout, only in the tidepool window.
    groups = {}
    for g in window.tab_groups:
        groups.setdefault(g.name, g)
    for g in layout["groups"]:
        name = g["name"]
        members = [
            mine[t["guid"]]
            for t in layout["tabs"]
            if t["group"] == name and t["guid"] in mine
        ]
        if not members:
            continue
        group = groups.get(name)
        if group is None:
            c = g["color"]
            groups[name] = await window.async_create_tab_group(
                name, members, iterm2.Color(c["r"], c["g"], c["b"])
            )
            counts["groups_created"] += 1
            continue
        for tab in members:
            current = tab.tab_group
            if current is None or current.group_id != group.group_id:
                await tab.async_add_to_tab_group(group)
                counts["moved"] += 1
    for t in layout["tabs"]:
        tab = mine.get(t["guid"])
        if t["group"] is None and tab is not None and tab.tab_group is not None:
            await tab.async_remove_from_tab_group()
            counts["ungrouped"] += 1
    return counts


async def main(connection):
    path = default_layout_path(os.path.expanduser("~"))
    try:
        layout = load_layout(path)
    except LayoutError as e:
        say("tidepool: %s" % e)
        return
    c = await apply_layout(connection, layout)
    say(
        "tidepool: opened %d tab(s) (%d by profile name), created %d group(s), "
        "moved %d, ungrouped %d, failed %d"
        % (c["opened"], c["by_name"], c["groups_created"], c["moved"],
           c["ungrouped"], c["failed"])
    )


if __name__ == "__main__":
    iterm2.run_until_complete(main)
