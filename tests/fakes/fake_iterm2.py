"""A fake ``iterm2`` module for testing tidepool/iterm_tabs.py.

Encodes only behaviour the iTerm2 Python API documentation states (0.26), plus
the three ``api_mode`` variants of ``profile_guid`` support. Not a test module.
"""

import asyncio
import inspect
import json
import shlex
import subprocess
import types


class CreateTabException(Exception):
    pass


class RPCException(Exception):
    pass


class AppVersionTooOld(Exception):
    pass


class Color:
    def __init__(self, r, g, b, a=255):
        self.red, self.green, self.blue, self.alpha = r, g, b, a

    def rgb(self):
        return (self.red, self.green, self.blue)


class FakeProfile:
    def __init__(self, guid, original_guid=None):
        self.guid = guid
        self.original_guid = original_guid


class LocalWriteOnlyProfile:
    """Stores what the setters write, as {iTerm2 key: python value}."""

    def __init__(self):
        self.values = {}

    def set_use_custom_command(self, value):
        self.values["Custom Command"] = value

    def set_command(self, value):
        self.values["Command"] = value

    def set_close_sessions_on_end(self, value):
        self.values["Close Sessions On End"] = value

    def set_use_custom_tab_title(self, value):
        self.values["Use Custom Tab Title"] = value

    def set_custom_tab_title(self, value):
        self.values["Custom Tab Title"] = value


class FakeSession:
    def __init__(self, world, session_id, profile):
        self.world, self.session_id, self.profile = world, session_id, profile
        self.tab = None

    async def async_close(self, force=False):
        self.world.calls.append(("close_session", self.session_id, force))
        tab = self.tab
        if tab is not None and tab.window is not None:
            if tab in tab.window.tabs:
                tab.window.tabs.remove(tab)

    async def async_get_profile(self):
        self.world.calls.append(("get_profile", self.session_id))
        if self.profile is None:
            raise RPCException("no profile")
        return self.profile


class FakeGroup:
    def __init__(self, group_id, name, color=None, parent=None):
        self.group_id, self.name, self.color, self.parent = group_id, name, color, parent


class FakeTab:
    def __init__(self, world, tab_id, session):
        self.world, self.tab_id = world, tab_id
        self.sessions = [session]
        self.tab_group = None
        self.window = None
        self.title = None
        session.tab = self

    @property
    def current_session(self):
        return self.sessions[0]

    async def async_close(self, force=False):
        if self.window is None or self not in self.window.tabs:
            raise RPCException("NOT_FOUND")
        self.world.calls.append(("close_tab", self.tab_id, force))
        self.window.tabs.remove(self)

    async def async_set_title(self, title):
        if self.world.set_title_error is not None:
            raise self.world.set_title_error
        self.world.calls.append(("set_title", self.tab_id, title))
        self.title = title

    async def async_add_to_tab_group(self, group):
        self.world.calls.append(("add_to_tab_group", self.tab_id, group.group_id))
        self.tab_group = group

    async def async_remove_from_tab_group(self):
        self.world.calls.append(("remove_from_tab_group", self.tab_id))
        self.tab_group = None


class FakeWindow:
    def __init__(self, world, window_id):
        self.world, self.window_id = world, window_id
        self.tabs = []

    @property
    def current_tab(self):
        return self.tabs[-1] if self.tabs else None

    @property
    def tab_groups(self):
        out = []
        for t in self.tabs:
            g = t.tab_group
            for x in ([g.parent] if g is not None and g.parent else []) + [g]:
                if x is not None and x not in out:
                    out.append(x)
        return out

    def _resolve(self, kw):
        self.world.check_fetched()
        self.world.check_mode(kw)
        return self.world.resolve_profile(kw)

    async def async_create_tab(self, **kw):
        guid = self._resolve(kw)
        custom = kw.get("profile_customizations")
        if custom is not None:
            self.world.calls.append(
                ("create_tab", self.window_id,
                 {"profile": kw.get("profile"), "customizations": dict(custom.values)})
            )
        else:
            self.world.calls.append(("create_tab", self.window_id, dict(kw)))
        if guid in self.world.ended_guids:
            return None
        tab = self.world.new_tab(self, guid)
        self.world.maybe_run(tab, custom)
        return tab

    async def async_activate(self):
        if self.world.activate_error is not None:
            raise self.world.activate_error
        self.world.calls.append(("activate_window", self.window_id))

    async def async_create_tab_group(self, name, tabs, color=None):
        self.world.check_fetched()
        self.world.calls.append(
            ("create_tab_group", self.window_id, name, [t.tab_id for t in tabs],
             None if color is None else color.rgb())
        )
        group = self.world.new_group(name, color)
        for t in tabs:
            t.tab_group = group
        return group


class World:
    def __init__(self, api_mode="new"):
        self.windows = []
        self.known_profiles = {}
        self.ended_guids = set()
        self.api_mode = api_mode
        self.app_fetched = False
        self.calls = []
        self._n = {}
        self.rpcs = {}
        self.profiles_file = None
        self.load_after = 0
        self.queries = 0
        self.register_error = None
        self.register_error_for = None   # a function name; None means every one
        self.query_error = None
        self.alert_error = None
        self.monitors = []
        self.run_commands = False
        self.other_profiles = set()
        self.command_output = None
        self.processes = []
        self.activate_error = None
        self.set_title_error = None   # an exception for Tab.async_set_title to raise
        self.create_delay = 0   # seconds Window.async_create yields for (opt-in)

    def resolve_profile(self, kw):
        guid = kw.get("profile_guid")
        name = kw.get("profile")
        if guid is None and name is None:
            return "default-profile"
        if guid is None:
            if name in self.other_profiles:
                return "other-" + name
            guid = next((g for g, n in self.known_profiles.items() if n == name), None)
        if guid is None or guid not in self.known_profiles:
            raise CreateTabException("INVALID_PROFILE_NAME")
        return guid

    def terminate(self, session_id):
        for q in list(self.monitors):
            q.put_nowait(session_id)

    def maybe_run(self, tab, custom):
        """Really run the tab's Command, then report its session as terminated."""
        if not self.run_commands or custom is None or "Command" not in custom.values:
            return
        argv = shlex.split(custom.values["Command"].replace("\\\\", "\\"))
        out = self.command_output
        proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL if out is None else out,
            stderr=subprocess.DEVNULL if out is None else out,
        )
        self.processes.append(proc)
        sid = tab.sessions[0].session_id

        async def watch():
            while proc.poll() is None:
                await asyncio.sleep(0.01)
            self.terminate(sid)

        asyncio.ensure_future(watch())

    def sync_profiles(self):
        with open(self.profiles_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.known_profiles = {p["Guid"]: p["Name"] for p in data["Profiles"]}

    def _id(self, prefix):
        self._n[prefix] = self._n.get(prefix, 0) + 1
        return "%s%d" % (prefix, self._n[prefix])

    def check_fetched(self):
        if not self.app_fetched:
            raise AssertionError("Window.delegate")

    def check_mode(self, kw):
        if "profile_guid" in kw:
            if self.api_mode == "old":
                raise TypeError("unexpected keyword argument 'profile_guid'")
            if self.api_mode == "too-old":
                raise AppVersionTooOld("API protocol 1.26 required")

    def new_group(self, name, color=None, parent=None):
        return FakeGroup(self._id("G"), name, color, parent)

    def new_tab(self, window, guid, original_guid=None, group=None):
        session = FakeSession(
            self, self._id("S"),
            FakeProfile(original_guid and "random-" + guid or guid, original_guid),
        )
        tab = FakeTab(self, self._id("T"), session)
        tab.tab_group = group
        tab.window = window
        window.tabs.append(tab)
        return tab

    def add_window(self, tabs=()):
        """tabs: (guid, group or None) or (guid, group, original_guid)."""
        w = FakeWindow(self, self._id("W"))
        self.windows.append(w)
        for spec in tabs:
            guid, group = spec[0], spec[1]
            original = spec[2] if len(spec) > 2 else None
            self.new_tab(w, guid, original, group)
        return w

    def calls_without_reads(self):
        return [c for c in self.calls if c[0] != "get_profile"]


def make_fake_iterm2(world):
    mod = types.ModuleType("iterm2")

    class App:
        async def async_activate(self, raise_all_windows=True,
                                 ignoring_other_apps=False):
            if world.activate_error is not None:
                raise world.activate_error
            world.calls.append(
                ("activate_app", raise_all_windows, ignoring_other_apps))

        @property
        def terminal_windows(self):
            return list(world.windows)

    async def async_get_app(connection, create_if_needed=True):
        world.calls.append(("async_get_app",))
        world.app_fetched = True
        return App()

    class Window:
        @staticmethod
        async def async_create(connection, **kw):
            world.check_fetched()
            world.check_mode(kw)
            guid = world.resolve_profile(kw)
            if world.create_delay:
                await asyncio.sleep(world.create_delay)
            custom = kw.get("profile_customizations")
            if custom is not None:
                world.calls.append(
                    ("Window.async_create",
                     {"profile": kw.get("profile"),
                      "customizations": dict(custom.values)})
                )
            else:
                world.calls.append(("Window.async_create", dict(kw)))
            if guid in world.ended_guids:
                return None
            w = world.add_window()
            tab = world.new_tab(w, guid)
            world.maybe_run(tab, custom)
            return w

    def run_until_complete(coro):
        return asyncio.run(coro(object()))

    run_forever = run_until_complete

    def RPC(func):
        async def async_register(connection, timeout=None):
            if world.register_error is not None and world.register_error_for in (
                    None, func.__name__):
                raise world.register_error
            world.calls.append(
                ("register", func.__name__,
                 sorted(inspect.signature(func).parameters), timeout)
            )
            world.rpcs[func.__name__] = func

        func.async_register = async_register
        return func

    class _QueriedProfile:
        def __init__(self, guid):
            self.guid = guid

    class PartialProfile:
        @staticmethod
        async def async_query(connection, guids=None, properties=None):
            world.calls.append(("query_profiles",))
            world.queries += 1
            if world.query_error is not None:
                raise world.query_error
            if world.profiles_file is not None and world.queries > world.load_after:
                world.sync_profiles()
            return [_QueriedProfile(g) for g in world.known_profiles]

    class Alert:
        def __init__(self, title, subtitle, window_id=None):
            self.title, self.subtitle = title, subtitle

        async def async_run(self, connection):
            if world.alert_error is not None:
                raise world.alert_error
            world.calls.append(("alert", self.title, self.subtitle))
            return 1000

    class SessionTerminationMonitor:
        def __init__(self, connection):
            self.queue = None

        async def __aenter__(self):
            world.calls.append(("monitor_enter",))
            self.queue = asyncio.Queue()
            world.monitors.append(self.queue)
            return self

        async def async_get(self):
            return await self.queue.get()

        async def __aexit__(self, *exc):
            world.calls.append(("monitor_exit",))
            world.monitors.remove(self.queue)
            return False

    mod.SessionTerminationMonitor = SessionTerminationMonitor
    mod.LocalWriteOnlyProfile = LocalWriteOnlyProfile
    mod.async_get_app = async_get_app
    mod.Window = Window
    mod.RPC = RPC
    mod.run_forever = run_forever
    mod.PartialProfile = PartialProfile
    mod.Alert = Alert
    mod.Color = Color
    mod.TabGroup = FakeGroup
    mod.run_until_complete = run_until_complete
    mod.CreateTabException = CreateTabException
    mod.RPCException = RPCException
    mod.AppVersionTooOld = AppVersionTooOld
    return mod
