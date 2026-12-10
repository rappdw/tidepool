import asyncio
import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tidepool.iterm import profile_guid
from tidepool.iterm_files import LAYOUT_FILE, default_state_dir

from tests.fakes import FakeHosts, fixture_file
from tests.fakes.fake_iterm2 import World
from tests.test_iterm_tabs import G1, G2, G3, G4, LAYOUT, load_script, make_world
from tests.test_list_cli import pid_gone, run_tidepool

ROOT = Path(__file__).resolve().parent.parent
FAKE_TIDEPOOL = str(ROOT / "tests" / "fakes" / "fake_tidepool.py")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = self.tmp.name
        self.log = os.path.join(self.home, "child.log")
        self.world = make_world()
        self.mod = load_script(self.world)
        self.mod.PROFILE_POLL = 0.01
        self.out = io.StringIO()

    def write_layout(self, argv="default", layout=None):
        lay = json.loads(json.dumps(layout or LAYOUT))
        if argv == "default":
            argv = [sys.executable, FAKE_TIDEPOOL, "iterm"]
        if argv is not None:
            lay["refresh_argv"] = argv
        path = os.path.join(default_state_dir({"HOME": self.home}), LAYOUT_FILE)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(lay, f)
        return path

    def run_refresh(self, **env):
        # Bounded, so a refresh that hangs fails the test instead of the gate.
        env = dict(env, FAKE_TIDEPOOL_LOG=self.log)
        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            return asyncio.run(asyncio.wait_for(
                self.mod.refresh(object(), home=self.home), 15))

    def kill_children(self):
        for run in self.child_runs():
            try:
                os.kill(run["pid"], 9)
            except OSError:
                pass

    def child_runs(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f if line.strip()]

    def alerts(self):
        return [c for c in self.world.calls if c[0] == "alert"]

    def window_calls(self):
        return [c for c in self.world.calls if c[0] in ("create_tab", "Window.async_create")]


class ChildTest(Base):
    def test_runs_refresh_argv_exactly(self):
        argv = [sys.executable, FAKE_TIDEPOOL, "iterm", "--config=/home/user/a b.conf",
                "--x=-y"]
        self.write_layout(argv)
        self.world.add_window([(G1, None)])
        result = self.run_refresh()
        self.assertEqual(self.child_runs()[0]["argv"], argv[2:])
        self.assertEqual(result["exit"], 0)
        self.assertTrue(result["applied"])

    def test_child_env_and_cwd(self):
        self.write_layout()
        self.world.add_window([(G1, None)])
        # An open pipe as the suite's stdin: a child that inherits it would block.
        r, w = os.pipe()
        saved = os.dup(0)
        os.dup2(r, 0)
        try:
            self.run_refresh(PYTHONPATH="/leak", PYTHONHOME="/leak2")
        finally:
            os.dup2(saved, 0)
            for fd in (r, w, saved):
                os.close(fd)
        run = self.child_runs()[0]
        self.assertIsNone(run["pythonpath"])
        self.assertIsNone(run["pythonhome"])
        self.assertEqual(os.path.realpath(run["cwd"]), os.path.realpath(self.home))
        self.assertEqual(run["stdin"], "")


class PathTest(Base):
    def test_recorded_path_used(self):
        lay = json.loads(json.dumps(LAYOUT))
        lay["path"] = os.pathsep.join(["/recorded/bin", os.environ.get("PATH", "/usr/bin")])
        self.write_layout(layout=lay)
        self.world.add_window([(G1, None)])
        result = self.run_refresh(PATH="/usr/bin:/bin")
        self.assertEqual(result["exit"], 0)
        self.assertEqual(self.child_runs()[0]["path"], lay["path"])
        self.assertEqual(self.child_runs()[0]["tidepool_path"], lay["path"])

    def test_no_recorded_path_inherits(self):
        self.write_layout()
        self.world.add_window([(G1, None)])
        inherited = os.environ.get("PATH", "")
        self.run_refresh(TIDEPOOL_PATH="/stale")
        self.assertEqual(self.child_runs()[0]["path"], inherited)
        self.assertIsNone(self.child_runs()[0]["tidepool_path"])

    def test_bad_path_is_a_layout_error(self):
        for bad in ("", 5, ["/usr/bin"]):
            with self.subTest(path=bad):
                lay = json.loads(json.dumps(LAYOUT))
                lay["path"] = bad
                self.write_layout(layout=lay)
                result = self.run_refresh()
                self.assertFalse(result["applied"])
                self.assertIn("path is not a non-empty string", result["error"])


class RefreshTest(Base):
    def test_exit_1_still_applies(self):
        self.write_layout()
        result = self.run_refresh(FAKE_TIDEPOOL_EXIT="1", FAKE_TIDEPOOL_STDERR="host-a down\n")
        self.assertEqual(result["exit"], 1)
        self.assertTrue(result["applied"])
        self.assertEqual(self.alerts(), [])
        self.assertIn("host-a down", self.out.getvalue())
        self.assertEqual(result["counts"]["opened"], 4)
        self.assertIn("tidepool: opened 4 tab(s)", self.out.getvalue())


class WaitTest(Base):
    def setUp(self):
        super().setUp()
        self.write_layout()
        self.profiles = os.path.join(self.home, "profiles.json")
        with open(self.profiles, "w") as f:
            json.dump({"Profiles": [{"Guid": t["guid"], "Name": t["profile"]}
                                    for t in LAYOUT["tabs"]]}, f)
        self.world.known_profiles = {}
        self.world.profiles_file = self.profiles

    def test_waits_until_loaded(self):
        self.world.load_after = 3
        self.run_refresh()
        names = [c[0] for c in self.world.calls]
        self.assertEqual(names.count("query_profiles"), 4)
        self.assertLess(max(i for i, n in enumerate(names) if n == "query_profiles"),
                        names.index("create_tab") if "create_tab" in names
                        else names.index("Window.async_create"))
        self.assertNotIn("has not loaded", self.out.getvalue())

    def test_gives_up_and_goes_on(self):
        self.world.load_after = 10 ** 9
        self.world.known_profiles = {G1: "x", G2: "y", G3: "z"}
        self.mod.PROFILE_WAIT = 0.2
        result = self.run_refresh()
        self.assertIn("has not loaded 1 profile(s) after 0.2 seconds; opening the rest",
                      self.out.getvalue())
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertEqual(result["counts"]["opened"], 3)

    def test_query_error_no_wait(self):
        self.world.query_error = RuntimeError("old iterm2")
        self.run_refresh()
        self.assertEqual(self.world.queries, 1)
        self.assertNotIn("has not loaded", self.out.getvalue())

    def test_no_tabs_no_query(self):
        lay = json.loads(json.dumps(LAYOUT))
        lay["tabs"], lay["groups"] = [], []
        self.write_layout(layout=lay)
        result = self.run_refresh()
        self.assertTrue(result["applied"])
        self.assertEqual(self.world.queries, 0)


class FailTest(Base):
    def assert_failed(self, result, fragment):
        self.assertFalse(result["applied"])
        self.assertIn(fragment, result["error"])
        self.assertEqual(len(self.alerts()), 1)
        self.assertEqual(self.alerts()[0][1], "tidepool refresh failed")
        self.assertIn(fragment, self.alerts()[0][2])
        self.assertIn("tidepool: refresh failed: ", self.out.getvalue())
        self.assertEqual(self.window_calls(), [])

    def test_no_layout(self):
        result = self.run_refresh()
        self.assert_failed(result, "run `tidepool iterm` first")
        self.assertEqual(self.child_runs(), [])

    def test_layout_without_refresh_argv(self):
        self.write_layout(argv=None)
        result = self.run_refresh()
        self.assert_failed(result, "run `tidepool iterm` once")
        self.assertEqual(self.child_runs(), [])

    def test_exit_2_alerts_with_stderr_tail(self):
        self.write_layout()
        lines = ["line %d" % i for i in range(12)]
        result = self.run_refresh(FAKE_TIDEPOOL_EXIT="2",
                                  FAKE_TIDEPOOL_STDERR="\n".join(lines) + "\n")
        self.assert_failed(result, "tidepool iterm exited with status 2")
        self.assertEqual(self.alerts()[0][2],
                         "tidepool iterm exited with status 2\n" + "\n".join(lines[2:]))
        self.assertEqual(result["exit"], 2)

    def test_signal_exit_fails(self):
        self.write_layout()
        result = self.run_refresh(FAKE_TIDEPOOL_SIGNAL="15")
        self.assert_failed(result, "exited with status -15")

    def test_cannot_start(self):
        self.write_layout(argv=[os.path.join(self.home, "missing"), "iterm"])
        result = self.run_refresh()
        self.assert_failed(result, "cannot run %s" % os.path.join(self.home, "missing"))

    def test_timeout_kills_child(self):
        self.write_layout()
        self.mod.REFRESH_TIMEOUT = 0.5
        result = self.run_refresh(
            FAKE_TIDEPOOL_WAIT_FOR=os.path.join(self.home, "never"))
        self.assert_failed(result, "tidepool iterm did not finish within 0.5 seconds")
        self.assertTrue(pid_gone(self.child_runs()[0]["pid"]))

    def test_alert_failure_swallowed(self):
        self.world.alert_error = RuntimeError("no alert")
        result = self.run_refresh()
        self.assertFalse(result["applied"])
        self.assertIn("run `tidepool iterm` first", result["error"])
        self.assertEqual(self.alerts(), [])


class DaemonTest(Base):
    def run_daemon(self, coro_fn):
        async def go():
            await self.mod.daemon(object())
            return await coro_fn()
        with contextlib.redirect_stdout(self.out):
            return asyncio.run(go())

    def test_registers_function(self):
        self.run_daemon(self.noop)
        self.assertEqual(self.world.calls, [("register", "tidepool_refresh", [], None),
                                            ("register", "tidepool_new", [], None)])
        self.assertIn("tidepool: ready; bind a key to the script function "
                      "tidepool_refresh()", self.out.getvalue())
        self.assertEqual(self.window_calls(), [])

    async def noop(self):
        return None

    def test_register_failure_reported(self):
        self.world.register_error = RuntimeError("clash")
        self.run_daemon(self.noop)
        self.assertIn("tidepool: could not register tidepool_refresh(): clash",
                      self.out.getvalue())
        self.assertNotIn("ready", self.out.getvalue())

    def test_invocation_starts_refresh(self):
        self.write_layout()
        self.world.add_window([(G1, None)])

        async def press():
            r = await self.world.rpcs["tidepool_refresh"]()
            await self.mod._refresh["task"]
            return r
        with mock.patch.dict(os.environ, {"FAKE_TIDEPOOL_LOG": self.log,
                                          "HOME": self.home}):
            self.assertEqual(self.run_daemon(press), "started")
        self.assertEqual(len(self.child_runs()), 1)


class GuardTest(Base):
    def presses(self, release_after_second=True):
        release = os.path.join(self.home, "release")

        async def go():
            await self.mod.daemon(object())
            fn = self.world.rpcs["tidepool_refresh"]
            first = await fn()
            second = await fn()
            open(release, "w").close()
            await self.mod._refresh["task"]
            third = await fn()
            await self.mod._refresh["task"]
            return first, second, third

        env = {"FAKE_TIDEPOOL_LOG": self.log, "FAKE_TIDEPOOL_WAIT_FOR": release,
               "HOME": self.home}
        self.write_layout()
        self.world.add_window([(G1, None)])
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            return asyncio.run(go())

    def test_second_press_skipped_and_after_done_starts_again(self):
        first, second, third = self.presses()
        self.assertEqual((first, second, third), ("started", "busy", "started"))
        self.assertEqual(self.out.getvalue().count(
            "tidepool: a refresh is already running; this one is skipped"), 1)
        self.assertEqual(len(self.child_runs()), 2)


class LayoutTest(Base):
    def test_refresh_argv_validated(self):
        path = self.write_layout()
        for bad in ([], "x", [1], [""]):
            with self.subTest(bad=bad):
                self.write_layout(argv=bad)
                with self.assertRaises(self.mod.LayoutError) as cm:
                    self.mod.load_layout(path)
                self.assertIn(path, str(cm.exception))

    def test_layout_with_refresh_argv_loads(self):
        path = self.write_layout(argv=["a", "iterm"])
        self.assertEqual(self.mod.load_layout(path)["refresh_argv"], ["a", "iterm"])


class EndToEndTest(unittest.TestCase):
    def test_key_refresh_opens_new_session(self):
        fh = FakeHosts()
        self.addCleanup(fh.__exit__, None, None, None)
        cfg = fh.write_config("[host host-c]\n")
        fh.add_remote("host-c", stdout_file=fixture_file("print-state/light-no-sessions.json"))
        env = fh.env(TZ="UTC")
        cmd = ("/usr/bin/env PYTHONPATH=" + shlex.quote(str(ROOT)) + " "
               + shlex.quote(sys.executable) + " -m tidepool")
        r = run_tidepool(["iterm", "--config", cfg, "--tidepool-command", cmd], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        profiles = os.path.join(default_dp(fh.home), "tidepool.json")

        world = World()
        world.profiles_file = profiles
        old = profile_guid("host-c", "old-0000")
        w = world.add_window([("other-guid", None), (old, None)])
        mod = load_script(world)
        mod.PROFILE_POLL = 0.01
        fh.add_remote("host-c", stdout_file=fixture_file("print-state/light-two-sessions.json"))
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out):
            result = asyncio.run(mod.refresh(object(), home=str(fh.home)))
        self.assertEqual(result["exit"], 0, out.getvalue())
        self.assertEqual(
            len([e for e in fh.log() if e["role"] == "ssh" and e["alias"] == "host-c"]),
            2, fh.log())
        created = [c for c in world.calls if c[0] == "create_tab"]
        self.assertEqual(
            sorted((c[1], c[2]["profile_guid"]) for c in created),
            sorted([(w.window_id, profile_guid("host-c", "alpha-1111aaaa")),
                    (w.window_id, profile_guid("host-c", "beta-2222bbbb"))]))
        self.assertFalse([c for c in world.calls if c[0] == "Window.async_create"])
        self.assertIn("wrote 2 profiles to", out.getvalue())
        self.assertIn("opened 2 tab(s)", out.getvalue())


def default_dp(home):
    return os.path.join(str(home), "Library", "Application Support", "iTerm2",
                        "DynamicProfiles")


if __name__ == "__main__":
    unittest.main()
