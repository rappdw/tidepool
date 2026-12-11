import asyncio
import contextlib
import io
import json
import os
import unittest
from unittest import mock

from tests.test_iterm_refresh import Base
from tests.test_iterm_tabs import ENDED, G1, G2, G3, G4, LAYOUT, tab

from tidepool.iterm_files import LAYOUT_FILE, default_state_dir

QUICK = "tidepool: opened %d tab(s) from the last layout"


def names(calls):
    return [c[0] for c in calls]


class QuickBase(Base):
    def layout_path(self):
        return os.path.join(default_state_dir({"HOME": self.home}), LAYOUT_FILE)

    def new_layout_file(self, guids):
        lay = json.loads(json.dumps(LAYOUT))
        lay["tabs"] = [t for t in lay["tabs"] if t["guid"] in guids]
        path = os.path.join(self.home, "new-layout.json")
        with open(path, "w") as f:
            json.dump(lay, f)
        return path

    def tab_guids(self, window):
        return [t.sessions[0].profile.guid for t in window.tabs]

    def press_and_hold(self, new_layout=None, presses=1, mid=None, via_rpc=False,
                       quick=True, **env):
        """Press, hold the child until the snapshot is taken, then release it.

        Returns (snapshot, result of the first press's task)."""
        release = os.path.join(self.home, "release")
        env = dict(env, FAKE_TIDEPOOL_LOG=self.log, FAKE_TIDEPOOL_WAIT_FOR=release)
        if new_layout is not None:
            env["FAKE_TIDEPOOL_WRITE_LAYOUT"] = new_layout
            env["FAKE_TIDEPOOL_LAYOUT_TO"] = self.layout_path()
        self.addCleanup(self.kill_children)
        snap = {}

        async def go():
            rets = []
            if via_rpc:
                await self.mod.daemon(object())
                rpc = self.world.rpcs["tidepool_refresh"]
                for _ in range(presses):
                    rets.append(await rpc())
            else:
                for _ in range(presses):
                    rets.append(self.mod.start_refresh(object(), self.home, quick=quick))
            task = self.mod._refresh["task"]
            for _ in range(1000):
                runs = self.child_runs()
                if runs:
                    break
                await asyncio.sleep(0.01)
            self.assertTrue(runs, "the child never started")
            os.kill(runs[0]["pid"], 0)
            if presses > 1:
                for _ in range(500):
                    if self.world.calls.count(("activate_window", "W1")) >= 2:
                        break
                    await asyncio.sleep(0.01)
            snap["calls"] = list(self.world.calls)
            snap["out"] = self.out.getvalue()
            snap["tabs"] = [self.tab_guids(w) for w in self.world.windows]
            snap["rets"] = rets
            snap["child_runs"] = len(self.child_runs())
            if mid is not None:
                mid()
            open(release, "w").close()
            return await asyncio.wait_for(task, 15)

        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            result = asyncio.run(asyncio.wait_for(go(), 15))
        return snap, result

    def press(self, **env):
        env = dict(env, FAKE_TIDEPOOL_LOG=self.log)
        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            return asyncio.run(asyncio.wait_for(
                self.mod.press(object(), self.home), 15))


class QuickOpenTest(QuickBase):
    def test_no_window_opens_last_layout_while_child_runs(self):
        self.write_layout()
        snap, result = self.press_and_hold()
        calls = snap["calls"]
        self.assertEqual(snap["tabs"], [[G1, G2, G3, G4]])
        self.assertIn(("create_tab_group", "W1", "work", ["T1", "T2"], (0, 122, 255)),
                      calls)
        self.assertIn(("create_tab_group", "W1", "work/foo", ["T3"], (0, 122, 255)),
                      calls)
        self.assertEqual(calls[-2:], [("activate_app", False, True),
                                      ("activate_window", "W1")])
        self.assertIn(QUICK % 4, snap["out"])
        self.assertTrue(result["applied"])
        self.assertIn("tidepool: opened 0 tab(s)", self.out.getvalue())
        self.assertEqual(len(self.world.windows), 1)
        self.assertEqual(result["closed"], 0)


class QuickFrontTest(QuickBase):
    def test_window_exists_activated_no_tab_opened(self):
        self.write_layout()
        self.world.add_window([(G1, None)])
        snap, _ = self.press_and_hold()
        tail = [c for c in snap["calls"] if c[0] != "get_profile"]
        self.assertEqual(tail[-2:], [("activate_app", False, True),
                                     ("activate_window", "W1")])
        for bad in ("create_tab", "Window.async_create", "create_tab_group",
                    "add_to_tab_group", "remove_from_tab_group", "query_profiles"):
            self.assertNotIn(bad, names(snap["calls"]))
        self.assertNotIn("from the last layout", snap["out"])


class QuickCloseTest(QuickBase):
    def test_quick_tab_for_ended_session_closed(self):
        self.write_layout()
        new = self.new_layout_file({G1, G2, G4})
        snap, result = self.press_and_hold(new_layout=new)
        self.assertEqual(snap["tabs"], [[G1, G2, G3, G4]])
        self.assertEqual(self.tab_guids(self.world.windows[0]), [G1, G2, G4])
        self.assertEqual([c for c in self.world.calls if c[0] == "close_tab"],
                         [("close_tab", "T3", True)])
        out = self.out.getvalue()
        self.assertLess(out.index("tidepool: opened 0 tab(s)"),
                        out.index("tidepool: closed 1 tab(s) for sessions that have ended"))
        self.assertEqual(result["closed"], 1)
        self.assertEqual(len(self.world.windows[0].tabs), 3)

    def test_already_open_tab_for_ended_session_kept(self):
        self.write_layout()
        self.world.add_window([(ENDED, None), (G1, None)])
        new = self.new_layout_file({G1, G2})
        _, result = self.press_and_hold(new_layout=new)
        self.assertNotIn("close_tab", names(self.world.calls))
        self.assertEqual(self.tab_guids(self.world.windows[0]), [ENDED, G1, G2])
        self.assertNotIn("closed", self.out.getvalue())
        self.assertEqual(result["closed"], 0)


class QuickLoadTest(QuickBase):
    def setUp(self):
        super().setUp()
        self.write_layout()
        self.profiles = os.path.join(self.home, "profiles.json")
        with open(self.profiles, "w") as f:
            json.dump({"Profiles": [{"Guid": t["guid"], "Name": t["profile"]}
                                    for t in LAYOUT["tabs"]]}, f)
        self.world.profiles_file = self.profiles

    def test_unloaded_profile_skipped_then_opened(self):
        self.world.known_profiles = {G1: "a", G2: "b", G3: "c"}
        self.world.load_after = 1
        snap, result = self.press_and_hold()
        self.assertEqual(snap["tabs"], [[G1, G2, G3]])
        self.assertEqual(names(snap["calls"]).count("query_profiles"), 1)
        self.assertNotIn("could not open", snap["out"])
        self.assertIn(QUICK % 3, snap["out"])
        self.assertEqual(self.tab_guids(self.world.windows[0]), [G1, G2, G3, G4])
        self.assertIn(("create_tab", "W1", {"profile_guid": G4}), self.world.calls)
        self.assertNotIn("close_tab", names(self.world.calls))

    def test_asks_once_nothing_loaded(self):
        self.world.known_profiles = {}
        self.world.load_after = 10 ** 9
        self.mod.PROFILE_WAIT = 0.1
        snap, _ = self.press_and_hold()
        self.assertEqual(names(snap["calls"]).count("query_profiles"), 1)
        self.assertEqual(snap["tabs"], [])
        self.assertNotIn("activate_app", names(snap["calls"]))
        self.assertNotIn("from the last layout", snap["out"])

    def test_refresh_opened_window_brought_to_front(self):
        self.world.known_profiles = {}
        self.world.load_after = 1
        self.press_and_hold()
        calls = self.world.calls
        i = names(calls).index("Window.async_create")
        self.assertEqual(calls[i + 1:][-2:], [("activate_app", False, False),
                                              ("activate_window", "W1")])
        self.assertNotIn("activate_app", names(calls[:i]))


class QuickSkipTest(QuickBase):
    def test_missing_layout(self):
        result = self.press()
        self.assertEqual(len(self.world.calls), 1)
        self.assertEqual(self.world.calls[0][:2], ("alert", "tidepool refresh failed"))
        self.assertIn("run `tidepool iterm` first", self.world.calls[0][2])
        self.assertEqual(self.child_runs(), [])
        self.assertNotIn("from the last layout", self.out.getvalue())
        self.assertFalse(result["applied"])

    def test_unreadable_layout(self):
        path = self.layout_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("not json")
        self.press()
        self.assertEqual(names(self.world.calls), ["alert"])
        self.assertIn("not valid JSON", self.world.calls[0][2])
        self.assertEqual(self.child_runs(), [])

    def test_no_refresh_argv_quick_then_fail(self):
        self.write_layout(argv=None)
        result = self.press()
        self.assertEqual(self.tab_guids(self.world.windows[0]), [G1, G2, G3, G4])
        self.assertIn(QUICK % 4, self.out.getvalue())
        self.assertEqual(len(self.alerts()), 1)
        self.assertIn("run `tidepool iterm` once", self.alerts()[0][2])
        self.assertNotIn("close_tab", names(self.world.calls))
        self.assertFalse(result["applied"])
        self.assertEqual(result["closed"], 0)


class QuickBusyTest(QuickBase):
    def test_second_press_runs_quick_and_skips(self):
        self.write_layout()
        self.world.add_window([(G1, None)])
        snap, _ = self.press_and_hold(presses=2)
        self.assertEqual(snap["rets"], ["started", "busy"])
        self.assertEqual(snap["calls"].count(("activate_window", "W1")), 2)
        self.assertEqual(snap["out"].count(
            "tidepool: a refresh is already running; this one is skipped"), 1)
        self.assertEqual(snap["child_runs"], 1)

    def test_two_presses_open_one_window(self):
        self.write_layout()
        self.world.create_delay = 0.05   # the window is not made in one step
        snap, _ = self.press_and_hold(presses=2)
        self.assertEqual(snap["rets"], ["started", "busy"])
        self.assertEqual(names(self.world.calls).count("Window.async_create"), 1)
        self.assertEqual(sum(len(t) for t in snap["tabs"]), 4)
        self.assertEqual(len(self.world.windows), 1)
        self.assertEqual(snap["calls"].count(("activate_window", "W1")), 2)


class QuickRpcTest(QuickBase):
    def test_key_runs_quick_phase(self):
        self.write_layout()
        self.world.add_window([(G1, None)])
        snap, _ = self.press_and_hold(via_rpc=True, HOME=self.home)
        self.assertEqual(snap["rets"], ["started"])
        self.assertIn(("activate_window", "W1"), snap["calls"])
        self.assertEqual(snap["child_runs"], 1)


class QuickUnchangedTest(QuickBase):
    def test_start_refresh_without_quick_has_no_quick_phase(self):
        self.write_layout()
        snap, result = self.press_and_hold(quick=False)
        self.assertEqual(snap["tabs"], [])
        self.assertNotIn("activate_app", names(snap["calls"]))
        self.assertNotIn("activate_window", names(self.world.calls))
        self.assertNotIn("from the last layout", self.out.getvalue())
        self.assertEqual(self.tab_guids(self.world.windows[0]), [G1, G2, G3, G4])
        self.assertEqual(result["closed"], 0)


class QuickNewSessionTest(QuickBase):
    def test_new_session_refresh_has_no_quick_phase(self):
        from tests.test_iterm_new import START
        lay = json.loads(json.dumps(LAYOUT))
        lay["start_argv"] = START
        self.write_layout(layout=lay)
        self.world.add_window([(G1, None)])
        self.world.run_commands = True
        env = dict(FAKE_TIDEPOOL_LOG=self.log)
        self.addCleanup(self.kill_children)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(self.out):
            r = asyncio.run(asyncio.wait_for(
                self.mod.new_session(object(), home=self.home), 20))
        self.assertEqual(r["refreshed"], True)
        self.assertEqual([x["argv"][0] for x in self.child_runs()], ["start", "iterm"])
        self.assertIn("tidepool: opened", self.out.getvalue())
        for bad in ("activate_app", "activate_window", "close_tab"):
            self.assertNotIn(bad, names(self.world.calls))
        self.assertNotIn("from the last layout", self.out.getvalue())
        self.assertNotIn("closed", self.out.getvalue().replace("closing", ""))


class QuickFailTest(QuickBase):
    def test_activate_error_reported_refresh_goes_on(self):
        self.write_layout()
        self.world.add_window([(G1, None)])
        self.world.activate_error = RuntimeError("x")
        result = self.press()
        self.assertIn("tidepool: could not bring up the window: x", self.out.getvalue())
        self.assertTrue(result["applied"])
        self.assertEqual(self.alerts(), [])

    def test_failed_refresh_closes_nothing(self):
        self.write_layout()
        result = self.press(FAKE_TIDEPOOL_EXIT="2")
        self.assertFalse(result["applied"])
        self.assertEqual(self.tab_guids(self.world.windows[0]), [G1, G2, G3, G4])
        self.assertNotIn("close_tab", names(self.world.calls))
        self.assertEqual(len(self.alerts()), 1)
        self.assertEqual(result["closed"], 0)

    def test_close_of_gone_tab_ignored(self):
        self.write_layout()
        new = self.new_layout_file({G1, G2, G4})

        def operator_closes():
            w = self.world.windows[0]
            w.tabs.remove(next(t for t in w.tabs
                               if t.sessions[0].profile.guid == G3))

        _, result = self.press_and_hold(new_layout=new, mid=operator_closes)
        self.assertNotIn("closed", self.out.getvalue())
        self.assertNotIn("close_tab", names(self.world.calls))
        self.assertEqual(result["closed"], 0)
        self.assertTrue(result["applied"])


class EndedTabsTest(unittest.TestCase):
    def test_ended_quick_tabs(self):
        from tests.test_iterm_tabs import load_script, make_world
        mod = load_script(make_world())
        opened = [(G1, "a"), (G3, "b"), (G4, "c")]
        lay = {"tabs": [tab(G1, None), tab(G4, None)]}
        self.assertEqual(mod.ended_quick_tabs(opened, lay), ["b"])
        self.assertEqual(mod.ended_quick_tabs(opened, {"tabs": []}), ["a", "b", "c"])
        self.assertEqual(mod.ended_quick_tabs([], lay), [])


class RecordTest(unittest.TestCase):
    def test_record_lists_opened_tabs_and_window(self):
        from tests.test_iterm_tabs import load_script, make_world
        w1, w2 = make_world(), make_world()
        m1, m2 = load_script(w1), load_script(w2)
        rec = {}
        with contextlib.redirect_stdout(io.StringIO()):
            with_rec = asyncio.run(m1.apply_layout(object(), LAYOUT, record=rec))
            without = asyncio.run(m2.apply_layout(object(), LAYOUT))
        self.assertEqual(with_rec, without)
        self.assertEqual([g for g, _ in rec["opened"]], [G1, G2, G3, G4])
        self.assertIs(rec["window"], w1.windows[0])
        self.assertIsNotNone(rec["app"])
        self.assertEqual(w1.calls, w2.calls)

    def test_window_lock_new_per_loop(self):
        from tests.test_iterm_tabs import load_script, make_world
        mod = load_script(make_world())
        seen = []

        async def use():
            lock = mod.window_lock()
            async with lock:
                pass
            self.assertIs(mod.window_lock(), lock)
            seen.append(lock)

        asyncio.run(use())
        asyncio.run(use())
        self.assertIsNot(seen[0], seen[1])


if __name__ == "__main__":
    unittest.main()
