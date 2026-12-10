"""The iTerm2 script's `tidepool_new()`: the new-session tab.

Fakes: the fake `iterm2` module (tests/fakes/fake_iterm2.py), which here really runs
the tab's Command and reports its session as terminated when the process ends; a
fake `tidepool` child (tests/fakes/fake_tidepool.py) for the start and the refresh;
for one test the real `tidepool start` with fake ssh. Real: the script's own code,
files in a temporary HOME, `/bin/sh`.
"""

import asyncio
import contextlib
import io
import json
import os
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

from tidepool.iterm_files import LAYOUT_FILE, default_state_dir

from tests.fakes import FakeHosts
from tests.test_iterm_refresh import FAKE_TIDEPOOL, ROOT, Base as RefreshBase
from tests.test_iterm_tabs import G1, LAYOUT

START = [sys.executable, FAKE_TIDEPOOL, "start"]


class Base(RefreshBase):
    def write_start_layout(self, start_argv="default", **extra):
        lay = json.loads(json.dumps(LAYOUT))
        if start_argv == "default":
            start_argv = START
        if start_argv is not None:
            lay["start_argv"] = start_argv
        lay.update(extra)
        return self.write_layout(layout=lay)

    def new(self, **env):
        env = dict(env, FAKE_TIDEPOOL_LOG=self.log)
        self.addCleanup(self.kill_children)
        self.world.run_commands = True
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            return asyncio.run(asyncio.wait_for(
                self.mod.new_session(object(), home=self.home), 20))

    def runs(self, first_arg):
        return [r for r in self.child_runs() if r["argv"][:1] == [first_arg]]

    def calls(self, name):
        return [c for c in self.world.calls if c[0] == name]

    def start_tabs(self):
        """create_tab / Window.async_create calls made for the start tab."""
        out = []
        for c in self.world.calls:
            kw = c[2] if c[0] == "create_tab" else c[1] if c[0] == "Window.async_create" else None
            if kw is not None and "customizations" in kw:
                out.append(kw)
        return out


class DecisionTest(unittest.TestCase):
    def setUp(self):
        from tests.test_iterm_tabs import load_script, make_world
        self.mod = load_script(make_world())

    def test_table(self):
        so = self.mod.start_outcome
        self.assertEqual(
            so(0, None),
            (True, "tidepool: new session: started; closing its tab and refreshing"))
        self.assertEqual(
            so(6, None),
            (False, "tidepool: new session: tidepool start exited with status 6; "
                    "its tab is left open"))
        self.assertEqual(
            so(255, None),
            (False, "tidepool: new session: tidepool start exited with status 255; "
                    "its tab is left open"))
        self.assertEqual(
            so(None, "no exit status was written (/x not found)"),
            (False, "tidepool: new session: no exit status was written (/x not "
                    "found); its tab is left open"))


class ExitFileTest(unittest.TestCase):
    def setUp(self):
        from tests.test_iterm_tabs import load_script, make_world
        self.mod = load_script(make_world())
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "start-1.exit")

    def read(self, data):
        with open(self.path, "wb") as f:
            f.write(data)
        got = self.mod.read_exit_file(self.path)
        self.assertFalse(os.path.exists(self.path), "the file is removed after reading")
        return got

    def test_statuses(self):
        self.assertEqual(self.read(b"0\n"), (0, None))
        self.assertEqual(self.read(b"  0  \n"), (0, None))
        self.assertEqual(self.read(b"6\n"), (6, None))
        self.assertEqual(self.read(b"255"), (255, None))

    def test_not_a_status(self):
        want = (None, "%s does not hold an exit status" % self.path)
        for data in (b"abc\n", b"300\n", b"-1\n", b"", b"\xff\xfe", b"1 2", b"+1",
                     b"\xd9\xa3"):
            with self.subTest(data=data):
                self.assertEqual(self.read(data), want)

    def test_missing(self):
        self.assertEqual(self.mod.read_exit_file(self.path),
                         (None, "no exit status was written (%s not found)" % self.path))

    def test_unreadable_directory_in_place_of_file(self):
        os.mkdir(self.path)
        status, problem = self.mod.read_exit_file(self.path)
        self.assertIsNone(status)
        self.assertTrue(problem.startswith("cannot read %s: " % self.path), problem)


class CommandTest(unittest.TestCase):
    def setUp(self):
        from tests.test_iterm_tabs import load_script, make_world
        self.mod = load_script(make_world())

    def test_start_tab_command(self):
        got = self.mod.start_tab_command(
            ["/usr/bin/tp", "start", "--config=/c/a b.conf"], "/s/start-1.exit",
            "/usr/bin:/bin")
        self.assertEqual(
            got,
            "/usr/bin/env PATH=/usr/bin:/bin /bin/sh -c "
            "'/usr/bin/tp start '\"'\"'--config=/c/a b.conf'\"'\"'; "
            "echo $? > /s/start-1.exit'")

    def test_without_path(self):
        self.assertEqual(
            self.mod.start_tab_command(["tp", "start"], "/s/x.exit"),
            "/bin/sh -c 'tp start; echo $? > /s/x.exit'")

    def test_backslash_doubled(self):
        got = self.mod.start_tab_command(["tp", "a\\b"], "/s/x.exit")
        # iTerm2's Command is an interpolated string: one level of unescaping
        # gives back what the shell must see.
        self.assertEqual(shlex.split(got.replace("\\\\", "\\")),
                         ["/bin/sh", "-c", "tp 'a\\b'; echo $? > /s/x.exit"])

    def test_refused(self):
        for argv, path in ((["tp", "a$$b"], None), (["tp", "a\nb"], None),
                           (["tp", "a\x1bb"], None), (["tp", "a\x7f"], None),
                           (["tp"], "/p$$"), (["tp"], "/p\n")):
            with self.subTest(argv=argv, path=path):
                self.assertIsNone(self.mod.start_tab_command(argv, "/s/x.exit", path))
        self.assertIsNone(self.mod.start_tab_command(["tp"], "/s/$$.exit"))

    def test_sh_quote_matches_shlex(self):
        for s in ["", "abc", "/x/y-z_1.@%+=:,", "a b", "a'b c", 'a"b', "$x", "a\\b",
                  "café", "a\nb", "*", "a;b", "~", "--x=1", "`x`", " "]:
            with self.subTest(s=s):
                self.assertEqual(self.mod.sh_quote(s), shlex.quote(s))


class LayoutTest(Base):
    def test_bad_start_argv(self):
        for bad in ([], "tidepool start", ["a", 1], ["a", ""], {"a": 1}, 0):
            with self.subTest(bad=bad):
                path = self.write_start_layout(start_argv=bad)
                with self.assertRaises(self.mod.LayoutError) as cm:
                    self.mod.load_layout(path)
                self.assertEqual(str(cm.exception),
                                 "%s: start_argv is not a list of strings" % path)

    def test_null_start_argv(self):
        path = self.write_start_layout()
        with open(path) as f:
            lay = json.load(f)
        lay["start_argv"] = None
        with open(path, "w") as f:
            json.dump(lay, f)
        with self.assertRaises(self.mod.LayoutError):
            self.mod.load_layout(path)

    def test_bad_parent_profile(self):
        for bad in ("", 5, None, ["x"]):
            with self.subTest(bad=bad):
                path = self.write_start_layout(parent_profile=bad)
                with self.assertRaises(self.mod.LayoutError) as cm:
                    self.mod.load_layout(path)
                self.assertEqual(str(cm.exception),
                                 "%s: parent_profile is not a non-empty string" % path)

    def test_good_keys_load(self):
        path = self.write_start_layout(parent_profile="Base")
        lay = self.mod.load_layout(path)
        self.assertEqual(lay["parent_profile"], "Base")
        self.assertEqual(lay["start_argv"], START)


class FlowTest(Base):
    def test_zero_closes_and_refreshes(self):
        self.write_start_layout()
        self.world.add_window([(G1, None)])
        r = self.new()
        self.assertEqual(r, {"exit": 0, "closed": True, "refreshed": True, "error": None})
        self.assertEqual([x["argv"][0] for x in self.child_runs()], ["start", "iterm"])
        (close,) = self.calls("close_session")
        self.assertTrue(close[2])
        self.assertIn("tidepool: new session: started; closing its tab and "
                      "refreshing", self.out.getvalue())
        self.assertIn("tidepool: opened", self.out.getvalue())  # the refresh ran
        titles = [os.path.basename(p) for p in os.listdir(
            os.path.dirname(os.path.join(default_state_dir({"HOME": self.home}), "x")))]
        self.assertEqual([t for t in titles if t.startswith("start-")], [])

    def test_nonzero_left_open(self):
        self.write_start_layout()
        self.world.add_window([(G1, None)])
        r = self.new(FAKE_TIDEPOOL_EXIT="6")
        self.assertEqual(r, {"exit": 6, "closed": False, "refreshed": False,
                             "error": None})
        self.assertEqual(self.calls("close_session"), [])
        self.assertEqual(self.runs("iterm"), [])
        self.assertIn("tidepool start exited with status 6; its tab is left open",
                      self.out.getvalue())
        self.assertEqual(self.alerts(), [])
        self.assertEqual(len(self.world.windows[0].tabs), 2)

    def test_no_exit_file_left_open(self):
        self.write_start_layout(start_argv=[
            sys.executable, "-c", "import os; os.kill(os.getppid(), 9)"])
        self.world.add_window([(G1, None)])
        r = self.new()
        self.assertEqual((r["exit"], r["closed"], r["refreshed"]), (None, False, False))
        self.assertIn("no exit status was written", self.out.getvalue())
        self.assertIn("its tab is left open", self.out.getvalue())
        self.assertEqual(self.calls("close_session"), [])

    def test_customizations(self):
        self.write_start_layout(parent_profile="Base")
        self.world.other_profiles = {"Base"}
        self.world.add_window([(G1, None)])
        self.new()
        (kw,) = self.start_tabs()
        self.assertEqual(kw["profile"], "Base")
        cust = kw["customizations"]
        self.assertEqual(sorted(cust), ["Close Sessions On End", "Command",
                                        "Custom Command", "Custom Tab Title",
                                        "Use Custom Tab Title"])
        state = default_state_dir({"HOME": self.home})
        inner = shlex.split(cust["Command"].replace("\\\\", "\\"))[2]
        exit_path = shlex.split(inner)[-1]
        self.assertEqual(os.path.dirname(exit_path), state)
        self.assertTrue(os.path.basename(exit_path).startswith("start-"))
        self.assertEqual(cust["Custom Command"], "Yes")
        self.assertIs(cust["Close Sessions On End"], False)
        self.assertIs(cust["Use Custom Tab Title"], True)
        self.assertEqual(cust["Custom Tab Title"], "tidepool: new session")
        self.assertTrue(cust["Command"].startswith("/bin/sh -c "), cust["Command"])
        self.assertIn(shlex.quote(FAKE_TIDEPOOL), cust["Command"].replace("'\"'\"'", "'"))

    def test_recorded_path_in_command(self):
        self.write_start_layout(path="/usr/bin:/bin")
        self.world.add_window([(G1, None)])
        self.new()
        cust = self.start_tabs()[0]["customizations"]
        self.assertTrue(cust["Command"].startswith("/usr/bin/env PATH=/usr/bin:/bin "))

    def test_monitor_before_create_and_matches_id(self):
        self.write_start_layout()
        self.world.add_window([(G1, None)])
        self.world.run_commands = False
        seen = {}

        async def go():
            task = asyncio.ensure_future(self.mod.new_session(object(), home=self.home))
            while not self.calls("create_tab"):
                await asyncio.sleep(0.01)
            sid = self.world.windows[0].tabs[-1].sessions[0].session_id
            self.world.terminate("other-session")
            await asyncio.sleep(0.2)
            seen["done_early"] = task.done()
            self.world.terminate(sid)
            return await asyncio.wait_for(task, 10)

        with mock.patch.dict(os.environ, {"FAKE_TIDEPOOL_LOG": self.log}), \
                contextlib.redirect_stdout(self.out):
            r = asyncio.run(go())
        self.assertFalse(seen["done_early"])
        names = [c[0] for c in self.world.calls]
        self.assertLess(names.index("monitor_enter"), names.index("create_tab"))
        self.assertEqual(names.count("monitor_exit"), 1)
        self.assertIsNone(r["exit"])  # nothing ran, so no exit status was written

    def test_new_window_when_none(self):
        self.write_start_layout()
        r = self.new()
        self.assertEqual(r["exit"], 0)
        (kw,) = self.start_tabs()
        self.assertEqual([c for c in self.world.calls if c[0] == "Window.async_create"
                          and "customizations" in c[1]], [("Window.async_create", kw)])
        self.assertEqual([c for c in self.calls("create_tab")
                          if "customizations" in c[2]], [])
        cust = kw["customizations"]
        self.assertEqual(cust["Custom Tab Title"], "tidepool: new session")
        self.assertTrue(r["closed"] and r["refreshed"])

    def test_unknown_parent_falls_back(self):
        self.write_start_layout(parent_profile="Nope")
        self.world.add_window([(G1, None)])
        r = self.new()
        self.assertEqual(r["exit"], 0)
        (kw,) = self.start_tabs()
        self.assertIsNone(kw["profile"])
        self.assertIn("tidepool: new session: profile Nope could not be used "
                      "(INVALID_PROFILE_NAME); using the default profile",
                      self.out.getvalue())

    def test_no_tab_possible_reported(self):
        self.write_start_layout(parent_profile="Nope")
        self.world.add_window([(G1, None)])
        self.world.other_profiles = set()

        async def boom(*a, **k):
            raise RuntimeError("no way")
        self.world.windows[0].async_create_tab = boom
        r = self.new()
        self.assertEqual(r["error"], "could not open a tab: no way")
        self.assertEqual([a[1] for a in self.alerts()], ["tidepool new session failed"])

    def test_layout_without_start_argv(self):
        self.write_start_layout(start_argv=None)
        self.world.add_window([(G1, None)])
        r = self.new()
        self.assertIn("has no start command; run `tidepool iterm` once in a terminal "
                      "first", r["error"])
        self.assertEqual(self.start_tabs(), [])
        (alert,) = self.alerts()
        self.assertEqual(alert[1], "tidepool new session failed")
        self.assertIn("tidepool: new session failed: ", self.out.getvalue())

    def test_unusable_command_reported(self):
        self.write_start_layout(start_argv=["tp", "a$$b"])
        self.world.add_window([(G1, None)])
        r = self.new()
        self.assertEqual(r["error"],
                         "the start command cannot be put in an iTerm2 command")
        self.assertEqual(self.start_tabs(), [])

    def test_waits_for_running_refresh(self):
        self.write_start_layout()
        self.world.add_window([(G1, None)])
        hold = os.path.join(self.home, "hold")
        self.world.run_commands = True
        seen = {}

        async def go():
            self.assertEqual(self.mod.start_refresh(object(), self.home), "started")
            task = asyncio.ensure_future(self.mod.new_session(object(), home=self.home))
            end = asyncio.get_event_loop().time() + 10
            while not self.calls("close_session"):
                if asyncio.get_event_loop().time() > end:
                    open(hold, "w").close()
                    task.cancel()
                    self.fail("the start tab was never closed")
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.2)
            seen["iterm_runs"] = len(self.runs("iterm"))
            seen["done"] = task.done()
            open(hold, "w").close()
            return await asyncio.wait_for(task, 15)

        env = {"FAKE_TIDEPOOL_LOG": self.log, "FAKE_TIDEPOOL_WAIT_FOR": hold,
               "FAKE_TIDEPOOL_WAIT_ONLY": "iterm"}
        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            r = asyncio.run(go())
        self.assertEqual(seen, {"iterm_runs": 1, "done": False})
        self.assertEqual(len(self.runs("iterm")), 2)
        self.assertTrue(r["refreshed"])

    def test_real_tidepool_start_in_tab(self):
        with FakeHosts() as fh:
            fh.add_remote("host-a")
            cfg = fh.write_config("[host host-a]\n[group g]\n")
            argv = ["/usr/bin/env", "PYTHONPATH=" + str(ROOT), sys.executable, "-m",
                    "tidepool", "start", "--config=" + cfg, "--no-group", "--",
                    "host-a", "/w"]
            self.write_start_layout(start_argv=argv)
            self.world.add_window([(G1, None)])
            env = fh.env()
            env["FAKE_TIDEPOOL_LOG"] = self.log
            self.world.run_commands = True
            self.addCleanup(self.kill_children)
            with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
                r = asyncio.run(asyncio.wait_for(
                    self.mod.new_session(object(), home=self.home), 30))
            self.assertEqual(r, {"exit": 0, "closed": True, "refreshed": True,
                                 "error": None})
            (rec,) = [x for x in fh.log() if x["role"] == "ssh"]
            self.assertEqual(rec["argv"][-1], "~/.local/bin/sandy --start --workspace /w")
            self.assertEqual(len(self.calls("close_session")), 1)
            self.assertEqual(len(self.runs("iterm")), 1)

    def test_failing_real_start_leaves_tab(self):
        with FakeHosts() as fh:
            fh.add_remote("host-a", exit=1)
            cfg = fh.write_config("[host host-a]\n")
            argv = ["/usr/bin/env", "PYTHONPATH=" + str(ROOT), sys.executable, "-m",
                    "tidepool", "start", "--config=" + cfg, "--no-group", "--",
                    "host-a", "/w"]
            self.write_start_layout(start_argv=argv)
            self.world.add_window([(G1, None)])
            env = fh.env()
            env["FAKE_TIDEPOOL_LOG"] = self.log
            self.world.run_commands = True
            with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
                r = asyncio.run(asyncio.wait_for(
                    self.mod.new_session(object(), home=self.home), 30))
            self.assertEqual((r["exit"], r["closed"]), (1, False))
            self.assertEqual(self.calls("close_session"), [])
            self.assertIn("tidepool start exited with status 1; its tab is left open",
                          self.out.getvalue())


class DaemonTest(Base):
    def run_daemon(self, coro_fn):
        async def go():
            await self.mod.daemon(object())
            return await coro_fn()
        with contextlib.redirect_stdout(self.out):
            return asyncio.run(go())

    async def noop(self):
        return None

    def test_new_registered_and_started(self):
        self.write_start_layout()
        self.world.add_window([(G1, None)])
        self.world.run_commands = True
        seen = {}

        async def press():
            seen["r"] = await self.world.rpcs["tidepool_new"]()
            seen["pending"] = len(self.mod._starts)
            await asyncio.gather(*list(self.mod._starts))
            seen["after"] = len(self.mod._starts)

        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, {"FAKE_TIDEPOOL_LOG": self.log,
                                          "HOME": self.home}):
            self.run_daemon(press)
        self.assertEqual(seen, {"r": "started", "pending": 1, "after": 0})
        self.assertEqual(len(self.runs("start")), 1)
        self.assertEqual(
            [c[1] for c in self.world.calls if c[0] == "register"],
            ["tidepool_refresh", "tidepool_new"])
        text = self.out.getvalue()
        self.assertLess(
            text.index("tidepool: ready; bind a key to the script function "
                       "tidepool_refresh()"),
            text.index("tidepool: bind a key to the script function tidepool_new() "
                       "to start a session"))

    def test_new_register_failure(self):
        self.world.register_error = RuntimeError("clash")
        self.world.register_error_for = "tidepool_new"
        self.run_daemon(self.noop)
        text = self.out.getvalue()
        self.assertIn("tidepool: could not register tidepool_new(): clash", text)
        self.assertIn("tidepool: ready; bind a key to the script function "
                      "tidepool_refresh()", text)
        self.assertNotIn("bind a key to the script function tidepool_new()", text)
        self.assertIn("tidepool_refresh", self.world.rpcs)

    def test_refresh_register_failure_still_stops(self):
        self.world.register_error = RuntimeError("clash")
        self.run_daemon(self.noop)
        self.assertNotIn("tidepool_new", self.world.rpcs)
        self.assertNotIn("ready", self.out.getvalue())


if __name__ == "__main__":
    unittest.main()
