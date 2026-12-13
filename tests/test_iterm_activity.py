import asyncio
import contextlib
import json
import os
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

from tidepool.iterm import activity_suffix, render_iterm

from tests.fakes import FakeHosts, fixture_file
from tests.fakes.fake_iterm2 import RPCException
from tests.test_iterm_refresh import FAKE_TIDEPOOL, Base, default_dp
from tests.test_iterm_tabs import G1, G2, G3, G4, LAYOUT

ROOT = Path(__file__).resolve().parent.parent
HOSTSIDE = {G1: ("host-c", "alpha-1111aaaa"), G2: ("host-d", "alpha-1111aaaa"),
            G3: ("host-a", "zork-3dfda686"), G4: ("host-c", "beta-2222bbbb")}


def document(states, schema=1):
    """A `tidepool list --json` document: {guid: summary or None} (absent: no entry)."""
    sessions = []
    for guid, summary in states.items():
        host, sandbox = HOSTSIDE[guid]
        act = None if summary is None else {"summary": summary, "since": None,
                                            "sessions": None}
        sessions.append({"host": host, "sandbox": sandbox, "activity": act})
    return {"schema_version": schema, "generated_at": "2026-12-07T12:00:00Z",
            "hosts": [], "sessions": sessions, "groups": []}


class PollBase(Base):
    def setUp(self):
        super().setUp()
        self.stdout_file = os.path.join(self.home, "doc.json")
        self.layout = json.loads(json.dumps(LAYOUT))
        self.layout["activity_poll"] = 30
        self.layout["activity_argv"] = [sys.executable, FAKE_TIDEPOOL, "list", "--json"]
        self.write_layout(layout=self.layout)
        self.window = self.world.add_window(
            [(G1, None), (G2, None), (G3, None), (G4, None)])

    def serve(self, states, **kw):
        with open(self.stdout_file, "w") as f:
            json.dump(document(states, **kw) if isinstance(states, dict) else states, f)

    def env(self, **kw):
        e = {"FAKE_TIDEPOOL_LOG": self.log, "FAKE_TIDEPOOL_STDOUT_FILE": self.stdout_file}
        e.update(kw)
        return e

    def poll(self, **env):
        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, self.env(**env)), \
                contextlib.redirect_stdout(self.out):
            return asyncio.run(asyncio.wait_for(
                self.mod.poll_once(object(), home=self.home), 15))

    def titles(self):
        return [(c[1], c[2]) for c in self.world.calls if c[0] == "set_title"]


class PollTest(PollBase):
    def test_only_changed_titles(self):
        self.serve({G1: "waiting", G2: "working"})
        r = self.poll()
        self.assertEqual(r["skipped"], None)
        self.assertEqual(self.titles(), [
            ("T1", "host-c:alpha · waiting"), ("T2", "host-d:alpha · working"),
            ("T3", "host-a:zork"), ("T4", "host-c:beta")])
        self.assertEqual(r["set"], self.titles())
        self.world.calls.clear()
        self.poll()
        self.assertEqual(self.titles(), [])
        self.serve({G1: "waiting", G2: "idle"})
        self.poll()
        self.assertEqual(self.titles(), [("T2", "host-d:alpha · idle")])
        self.assertIn("tidepool: activity: updated 4 tab title(s)", self.out.getvalue())

    def test_failed_host_clears_suffix(self):
        self.serve({G1: "waiting", G2: "working"})
        self.poll()
        self.world.calls.clear()
        self.serve({G1: "waiting"})        # host-d answered with no sessions
        self.poll()
        self.assertEqual(self.titles(), [("T2", "host-d:alpha")])

    def test_failed_poll_clears_all(self):
        self.serve({G1: "waiting", G2: "working"})
        self.poll()
        self.world.calls.clear()
        self.poll(FAKE_TIDEPOOL_EXIT="2", FAKE_TIDEPOOL_STDERR="bad config")
        self.assertEqual(self.titles(), [("T1", "host-c:alpha"), ("T2", "host-d:alpha")])
        msg = "tidepool: activity poll failed: tidepool list exited with status 2: bad config\n"
        self.assertEqual(self.out.getvalue().count(msg), 1)
        self.world.calls.clear()
        self.poll(FAKE_TIDEPOOL_EXIT="2", FAKE_TIDEPOOL_STDERR="bad config")
        self.assertEqual(self.out.getvalue().count(msg), 1)
        self.serve({G1: "idle"})
        self.poll()
        self.poll(FAKE_TIDEPOOL_EXIT="2", FAKE_TIDEPOOL_STDERR="bad config")
        self.assertEqual(self.out.getvalue().count(msg), 2)

    def test_exit_1_is_a_usable_answer(self):
        self.serve({G1: "waiting"})
        r = self.poll(FAKE_TIDEPOOL_EXIT="1")
        self.assertIsNone(r["error"])
        self.assertIn(("T1", "host-c:alpha · waiting"), self.titles())

    def test_not_json_is_failure(self):
        self.serve({G1: "waiting"})
        self.poll()
        self.world.calls.clear()
        with open(self.stdout_file, "w") as f:
            f.write("banner\n")
        r = self.poll()
        self.assertEqual(r["error"], "tidepool list did not print JSON")
        self.assertEqual(self.titles(), [("T1", "host-c:alpha")])

    def test_wrong_schema_is_failure(self):
        self.serve({G1: "waiting"}, schema=2)
        r = self.poll()
        self.assertIn("schema_version", r["error"])
        self.assertIn("poll failed", self.out.getvalue())

    def test_no_other_side_effects(self):
        def snapshot():
            out = {}
            for root, _, files in os.walk(os.path.join(self.home, "Library")):
                for f in files:
                    with open(os.path.join(root, f), "rb") as fh:
                        out[os.path.join(root, f)] = fh.read()
            return out
        before = snapshot()
        tabs = list(self.window.tabs)
        self.serve({G1: "waiting", G2: "working"})
        self.poll()
        self.serve({G1: "idle"})
        self.poll()
        names = set(c[0] for c in self.world.calls_without_reads())
        self.assertEqual(names, {"async_get_app", "set_title"})
        self.assertEqual(self.window.tabs, tabs)
        self.assertEqual(snapshot(), before)

    def test_set_title_error_tab_retried(self):
        self.serve({G1: "waiting"})
        self.world.set_title_error = RPCException("gone")
        r = self.poll()
        self.assertEqual(r["set"], [])
        self.assertEqual(self.mod._poll["shown"], {})
        self.world.set_title_error = None
        self.poll()
        self.assertEqual(len(self.titles()), 4)

    def test_gone_session_returns_to_base(self):
        self.serve({G1: "waiting"})
        self.poll()
        self.serve({})
        self.world.calls.clear()
        self.poll()
        self.assertEqual(self.titles(), [("T1", "host-c:alpha")])

    def test_child_gets_recorded_path_and_home(self):
        self.layout["path"] = "/recorded/bin"
        self.write_layout(layout=self.layout)
        self.serve({})
        self.poll(PYTHONPATH="/leak")
        run = self.child_runs()[0]
        self.assertEqual(run["argv"], ["list", "--json"])
        self.assertEqual(run["path"], "/recorded/bin")
        self.assertIsNone(run["pythonpath"])
        self.assertEqual(os.path.realpath(run["cwd"]), os.path.realpath(self.home))


class PollGuardTest(PollBase):
    def test_zero_is_off(self):
        self.layout["activity_poll"] = 0
        self.write_layout(layout=self.layout)
        self.world.calls.clear()
        r = self.poll()
        self.assertEqual(r["skipped"], "off")
        self.assertEqual(self.child_runs(), [])
        self.assertEqual(self.world.calls, [])
        self.assertEqual(self.out.getvalue(), "")

    def test_no_window_no_child(self):
        self.world.windows.clear()
        self.assertEqual(self.poll()["skipped"], "no-window")
        self.world.add_window([("other-guid", None)])
        self.assertEqual(self.poll()["skipped"], "no-window")
        self.assertEqual(self.child_runs(), [])

    def test_no_layout(self):
        os.remove(self.mod.default_layout_path(self.home))
        self.assertEqual(self.poll()["skipped"], "no-layout")

    def test_concurrent_polls_one_child(self):
        release = os.path.join(self.home, "release")
        self.serve({G1: "waiting"})

        async def go():
            first = asyncio.ensure_future(self.mod.poll_once(object(), home=self.home))
            for _ in range(300):
                if self.child_runs():
                    break
                await asyncio.sleep(0.02)
            second = await self.mod.poll_once(object(), home=self.home)
            open(release, "w").close()
            return second, await first

        self.addCleanup(self.kill_children)
        env = self.env(FAKE_TIDEPOOL_WAIT_FOR=release)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            second, first = asyncio.run(asyncio.wait_for(go(), 15))
        self.assertEqual(second["skipped"], "busy")
        self.assertIsNone(first["skipped"])
        self.assertEqual(len(self.child_runs()), 1)

    def test_refresh_running_skips(self):
        async def go():
            fut = asyncio.get_event_loop().create_future()
            self.mod._refresh["task"] = fut
            return await self.mod.poll_once(object(), home=self.home)
        with mock.patch.dict(os.environ, self.env()), contextlib.redirect_stdout(self.out):
            r = asyncio.run(asyncio.wait_for(go(), 15))
        self.assertEqual(r["skipped"], "refresh")
        self.assertEqual(self.child_runs(), [])
        self.assertEqual(self.titles(), [])

    def test_refresh_started_during_poll_discards(self):
        release = os.path.join(self.home, "release")
        self.serve({G1: "waiting"})

        async def go():
            task = asyncio.ensure_future(self.mod.poll_once(object(), home=self.home))
            for _ in range(300):
                if self.child_runs():
                    break
                await asyncio.sleep(0.02)
            self.mod._refresh["task"] = asyncio.get_event_loop().create_future()
            open(release, "w").close()
            return await task

        self.addCleanup(self.kill_children)
        env = self.env(FAKE_TIDEPOOL_WAIT_FOR=release)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            r = asyncio.run(asyncio.wait_for(go(), 15))
        self.assertEqual(r["skipped"], "refresh")
        self.assertEqual(self.titles(), [])


class PollLoopTest(PollBase):
    def run_loop(self, poll_once=None, rounds=3, clock=None, layout_changes=()):
        sleeps = []
        changes = list(layout_changes)
        self.now = now = [1000.0]

        async def sleep(d):
            sleeps.append(d)
            self.now[0] += d
            if changes and len(sleeps) > 1:
                self.layout["activity_poll"] = changes.pop(0)
                self.write_layout(layout=self.layout)
        if poll_once is not None:
            self.mod.poll_once = poll_once
        clk = clock or (lambda: now[0])
        with contextlib.redirect_stdout(self.out):
            asyncio.run(asyncio.wait_for(self.mod.poll_loop(
                object(), home=self.home, sleep=sleep, clock=clk, rounds=rounds), 15))
        return sleeps

    def test_zero_loop_never_polls(self):
        self.layout["activity_poll"] = 0
        self.write_layout(layout=self.layout)
        sleeps = self.run_loop(rounds=3)
        self.assertEqual(sleeps, [30.0, 30.0, 30.0, 30.0])
        self.assertEqual(self.child_runs(), [])
        self.assertEqual(self.out.getvalue().count(self.mod.POLL_OFF), 1)

    def test_old_layout_silent(self):
        del self.layout["activity_poll"], self.layout["activity_argv"]
        self.write_layout(layout=self.layout)
        self.world.calls.clear()
        self.run_loop(rounds=2)
        self.assertEqual((self.child_runs(), self.out.getvalue(), self.world.calls),
                         ([], "", []))

    def test_overrun_delays_next(self):
        calls = []

        async def slow(connection, home=None):
            calls.append(self.now[0])
            self.now[0] += 45
        sleeps = self.run_loop(poll_once=slow, rounds=2)
        self.assertEqual(sleeps, [30.0, 1.0, 1.0])
        self.assertEqual(len(calls), 2)

        async def quick(connection, home=None):
            self.now[0] += 10
        sleeps = self.run_loop(poll_once=quick, rounds=1)
        self.assertEqual(sleeps, [30.0, 20])

    def test_error_does_not_stop_loop(self):
        calls = []

        async def boom(connection, home=None):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("x")
        self.run_loop(poll_once=boom, rounds=3)
        self.assertIn("tidepool: activity poll failed: RuntimeError('x')",
                      self.out.getvalue())
        self.assertGreaterEqual(len(calls), 2)

    def test_announces_interval_changes(self):
        async def nothing(connection, home=None):
            pass
        self.run_loop(poll_once=nothing, rounds=3, layout_changes=(60, 0))
        out = self.out.getvalue()
        self.assertLess(out.index(self.mod.POLL_ON % 30), out.index(self.mod.POLL_ON % 60))
        self.assertLess(out.index(self.mod.POLL_ON % 60), out.index(self.mod.POLL_OFF))

    def test_start_polling_once(self):
        async def go():
            a = self.mod.start_polling(object(), self.home)
            task = self.mod._poll["task"]
            b = self.mod.start_polling(object(), self.home)
            same = self.mod._poll["task"] is task
            task.cancel()
            return a, b, same
        self.assertEqual(asyncio.run(go()), ("started", "running", True))


class DaemonPollTest(Base):
    def test_daemon_starts_one_poll_task(self):
        async def go():
            await self.mod.daemon(object())
            return self.mod._poll["task"]
        with contextlib.redirect_stdout(self.out):
            task = asyncio.run(go())
        self.assertIsNotNone(task)
        self.assertEqual(self.world.calls, [("register", "tidepool_refresh", [], None),
                                            ("register", "tidepool_new", [], None)])
        self.assertEqual(len(self.out.getvalue().splitlines()), 2)

    def test_no_polling_when_register_fails(self):
        self.world.register_error = RuntimeError("clash")

        async def go():
            await self.mod.daemon(object())
        with contextlib.redirect_stdout(self.out):
            asyncio.run(go())
        self.assertIsNone(self.mod._poll["task"])


class PureTest(Base):
    def test_activity_states(self):
        good = json.dumps({"schema_version": 1, "sessions": [
            {"host": "h", "sandbox": "a", "activity": {"summary": "waiting"}},
            {"host": "h", "sandbox": "b", "activity": {"summary": "thinking"}},
            {"host": "h", "sandbox": "c", "activity": None},
            {"host": "h", "sandbox": "d"},
            "x", {"host": 1, "sandbox": "e"}]})
        self.assertEqual(self.mod.activity_states(good), {
            ("h", "a"): "waiting", ("h", "b"): None, ("h", "c"): None, ("h", "d"): None})
        for bad in ('{"schema_version": true, "sessions": []}', "[]", "x",
                    '{"schema_version": 2, "sessions": []}',
                    '{"schema_version": 1, "sessions": {}}'):
            with self.assertRaises(ValueError):
                self.mod.activity_states(bad)

    def test_plan_titles(self):
        lay = self.mod_layout()
        tabs = [("T1", G1), ("T2", G2)]
        states = {("host-c", "alpha-1111aaaa"): "idle"}
        plan = self.mod.plan_titles(lay, states, tabs, {})
        self.assertEqual(plan, [("T1", "host-c:alpha · idle", "host-c:alpha"),
                                ("T2", "host-d:alpha", "host-d:alpha")])
        shown = {"T1": ("host-c:alpha · idle", "host-c:alpha"),
                 "T2": ("host-d:alpha", "host-d:alpha")}
        self.assertEqual(self.mod.plan_titles(lay, states, tabs, shown), [])
        # A tab whose session is gone, which the script set, returns to its base.
        gone = [("T9", "tidepool-gone")]
        self.assertEqual(
            self.mod.plan_titles(lay, {}, gone, {"T9": ("x · idle", "x")}),
            [("T9", "x", "x")])
        self.assertEqual(self.mod.plan_titles(lay, {}, gone, {}), [])
        notitle = json.loads(json.dumps(lay))
        del notitle["tabs"][0]["title"]
        self.assertEqual(self.mod.plan_titles(notitle, states, [("T1", G1)], {}), [])

    def mod_layout(self):
        return json.loads(json.dumps(LAYOUT))

    def test_poll_decision(self):
        m = self.mod
        self.assertEqual(m.poll_decision(None, None, 5), (False, m.POLL_RECHECK))
        self.assertEqual(m.poll_decision(0, None, 5), (False, m.POLL_RECHECK))
        self.assertEqual(m.poll_decision(30, None, 5), (True, 0))
        self.assertEqual(m.poll_decision(30, 100, 110), (False, 20))
        self.assertEqual(m.poll_decision(300, 100, 110), (False, m.POLL_RECHECK))
        self.assertEqual(m.poll_decision(30, 100, 130), (True, 0))


class LayoutTest(Base):
    def test_new_keys_validated(self):
        path = self.write_layout()
        for key, bad in [("activity_poll", True), ("activity_poll", 4),
                         ("activity_poll", "30"), ("activity_poll", 3601),
                         ("activity_argv", []), ("activity_argv", [""]),
                         ("activity_argv", "x")]:
            lay = json.loads(json.dumps(LAYOUT))
            lay[key] = bad
            self.write_layout(layout=lay)
            with self.assertRaises(self.mod.LayoutError, msg=(key, bad)):
                self.mod.load_layout(path)
        for bad in ("", 3):
            lay = json.loads(json.dumps(LAYOUT))
            lay["tabs"][0]["title"] = bad
            self.write_layout(layout=lay)
            with self.assertRaises(self.mod.LayoutError):
                self.mod.load_layout(path)
        lay = json.loads(json.dumps(LAYOUT))
        lay["activity_poll"] = 0
        lay["activity_argv"] = ["x"]
        self.write_layout(layout=lay)
        self.assertEqual(self.mod.load_layout(path)["activity_poll"], 0)
        self.write_layout()
        self.assertIn("title", self.mod.load_layout(path)["tabs"][0])


class CrossTest(Base):
    def test_compose_equals_render(self):
        for state in (None, "waiting", "working", "idle", "ended"):
            s = {"host": "host-a", "sandbox": "zork-1", "workspace_path": "/home/user/p",
                 "workspace_exists": True, "agents": None, "attached_clients": 0,
                 "started_at": None, "updated_at": None, "last_used_at": None,
                 "container": None, "group": [], "display_name": "zork",
                 "activity": None if state is None else
                 {"summary": state, "since": None, "sessions": None}}
            d = {"schema_version": 1, "generated_at": "2026-12-07T12:00:00Z",
                 "hosts": [], "sessions": [s], "groups": []}
            r = render_iterm(d, tidepool_command=["t"])
            self.assertEqual(
                self.mod.compose_title(r.layout["tabs"][0]["title"], state),
                r.profiles["Profiles"][0]["Custom Tab Title"])
            self.assertEqual(self.mod.compose_title("b", state), "b" + activity_suffix(s))

    def test_real_list_json_drives_titles(self):
        fh = FakeHosts()
        self.addCleanup(fh.__exit__, None, None, None)
        fh.add_remote("host-a", stdout_file=fixture_file("print-state/light-activity.json"))
        cfg = fh.write_config("[host host-a]\n")
        env = fh.env(TZ="UTC")
        cmd = ("/usr/bin/env PYTHONPATH=" + shlex.quote(str(ROOT)) + " "
               + shlex.quote(sys.executable) + " -m tidepool")
        from tests.test_list_cli import run_tidepool
        r = run_tidepool(["iterm", "--config", cfg, "--tidepool-command", cmd], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        profiles = json.loads(Path(default_dp(fh.home), "tidepool.json").read_text("utf-8"))
        layout_path = self.mod.default_layout_path(str(fh.home))
        layout = json.loads(Path(layout_path).read_text("utf-8"))
        by_guid = {p["Guid"]: p for p in profiles["Profiles"]}
        self.world.add_window([(t["guid"], None) for t in layout["tabs"]])
        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, env, clear=True), \
                contextlib.redirect_stdout(self.out):
            result = asyncio.run(asyncio.wait_for(
                self.mod.poll_once(object(), home=str(fh.home)), 30))
        self.assertIsNone(result["error"], self.out.getvalue())
        tabs = [t for w in self.world.windows for t in w.tabs]
        self.assertEqual(len(tabs), 11)
        for tab, entry in zip(tabs, layout["tabs"]):
            self.assertEqual(tab.title, by_guid[entry["guid"]]["Custom Tab Title"])
        self.assertIn("host-a:waiter · waiting", [t.title for t in tabs])


if __name__ == "__main__":
    unittest.main()
