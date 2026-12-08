import ast
import asyncio
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tidepool.iterm_files import LAYOUT_FILE, default_state_dir

from tests.fakes.fake_iterm2 import World, make_fake_iterm2

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tidepool" / "iterm_tabs.py"
LAYOUT = json.loads((ROOT / "tests/fixtures/iterm/layout-grouped.json").read_text("utf-8"))
G1, G2, G3, G4 = [t["guid"] for t in LAYOUT["tabs"]]   # work, work, work/foo, ungrouped
ENDED = "tidepool-00000000-0000-0000-0000-000000000000"
BLUE = (0, 122, 255)


def load_script(world):
    fake = make_fake_iterm2(world)
    with mock.patch.dict(sys.modules, {"iterm2": fake}):
        spec = importlib.util.spec_from_file_location("iterm_tabs_under_test", str(SCRIPT))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


def make_world(api_mode="new", layout=LAYOUT):
    w = World(api_mode)
    for t in layout["tabs"]:
        w.known_profiles[t["guid"]] = t["profile"]
    return w


def run(world, layout=LAYOUT):
    mod = load_script(world)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        counts = asyncio.run(mod.apply_layout(object(), layout))
    return counts, out.getvalue()


def layout_with(tabs, groups=None):
    lay = json.loads(json.dumps(LAYOUT))
    lay["tabs"] = tabs
    if groups is not None:
        lay["groups"] = groups
    return lay


def tab(guid, group, profile=None):
    return {"guid": guid, "profile": profile or guid, "group": group,
            "host": "h", "sandbox": "s"}


class BuildTest(unittest.TestCase):
    def test_first_build_order(self):
        w = make_world()
        counts, out = run(w)
        self.assertEqual(w.calls, [
            ("async_get_app",),
            ("Window.async_create", {"profile_guid": G1}),
            ("create_tab", "W1", {"profile_guid": G2}),
            ("create_tab", "W1", {"profile_guid": G3}),
            ("create_tab", "W1", {"profile_guid": G4}),
            ("create_tab_group", "W1", "work", ["T1", "T2"], BLUE),
            ("create_tab_group", "W1", "work/foo", ["T3"], BLUE),
        ])
        self.assertEqual(counts, {"opened": 4, "by_name": 0, "failed": 0,
                                  "groups_created": 2, "moved": 0, "ungrouped": 0,
                                  "window_created": 1})
        self.assertEqual(out, "")

    def test_app_fetched_first(self):
        w = make_world()
        run(w)    # would raise AssertionError("Window.delegate") otherwise
        self.assertEqual(w.calls[0], ("async_get_app",))

    def test_fake_refuses_calls_before_app(self):
        w = make_world()
        fake = make_fake_iterm2(w)
        with self.assertRaises(AssertionError):
            asyncio.run(fake.Window.async_create(object(), profile_guid=G1))

    def test_empty_layout_no_window(self):
        w = make_world()
        counts, _ = run(w, layout_with([], []))
        self.assertEqual(w.calls, [("async_get_app",)])
        self.assertEqual(counts["window_created"], 0)
        self.assertEqual(counts["opened"], 0)


class RefreshTest(unittest.TestCase):
    def window_with_work(self, w):
        work = w.new_group("work", None)
        win = w.add_window([(G1, work), (G2, None), (ENDED, None)])
        return win, work

    def test_refresh_reuses_window(self):
        w = make_world()
        win, work = self.window_with_work(w)
        lay = layout_with([tab(G1, "work"), tab(G2, "work"), tab(G4, None),
                           tab("tidepool-new", "work")], LAYOUT["groups"][:1])
        w.known_profiles["tidepool-new"] = "new"
        counts, _ = run(w, lay)
        self.assertEqual(w.calls_without_reads(), [
            ("async_get_app",),
            ("create_tab", "W1", {"profile_guid": G4}),
            ("create_tab", "W1", {"profile_guid": "tidepool-new"}),
            ("add_to_tab_group", "T2", work.group_id),
            ("add_to_tab_group", "T5", work.group_id),
        ])
        self.assertEqual(len(w.windows), 1)
        self.assertEqual(counts["window_created"], 0)
        self.assertEqual(counts["opened"], 2)
        self.assertEqual(counts["moved"], 2)
        self.assertNotIn("T3", json.dumps(w.calls_without_reads()))

    def test_ended_tab_untouched(self):
        w = make_world()
        win, work = self.window_with_work(w)
        lay = layout_with([tab(G1, "work")], LAYOUT["groups"][:1])
        run(w, lay)
        ended = win.tabs[2]
        for c in w.calls_without_reads():
            self.assertNotIn(ended.tab_id, c)
        self.assertEqual(w.calls_without_reads(), [("async_get_app",)])

    def test_new_window_only_when_none(self):
        w = make_world()
        w.add_window([("user-profile", None)])
        counts, _ = run(w)
        self.assertEqual(counts["window_created"], 1)
        self.assertEqual(len(w.windows), 2)
        self.assertEqual(len(w.windows[0].tabs), 1)
        w2 = make_world()
        w2.add_window([(G1, None)])
        counts, _ = run(w2)
        self.assertEqual(counts["window_created"], 0)
        self.assertEqual(len(w2.windows), 1)

    def test_most_tidepool_tabs_wins(self):
        w = make_world()
        w.add_window([(G1, None)])
        w.add_window([(G2, None), (ENDED, None)])
        run(w, layout_with([tab(G1, None), tab(G2, None), tab(G4, None)], []))
        self.assertEqual(w.calls_without_reads()[1], ("create_tab", "W2", {"profile_guid": G4}))

    def test_tie_first_window(self):
        w = make_world()
        w.add_window([(G1, None)])
        w.add_window([(G2, None)])
        run(w, layout_with([tab(G1, None), tab(G2, None), tab(G4, None)], []))
        self.assertEqual(w.calls_without_reads()[1], ("create_tab", "W1", {"profile_guid": G4}))

    def test_no_duplicate_for_tab_in_other_window(self):
        w = make_world()
        w.add_window([(G1, None), (G2, None)])
        other = w.add_window([(G4, None), ("user", None)])
        lay = layout_with([tab(G1, None), tab(G2, None), tab(G4, None)], [])
        counts, _ = run(w, lay)
        self.assertEqual(w.calls_without_reads(), [("async_get_app",)])
        self.assertEqual(len(other.tabs), 2)
        self.assertEqual(counts["opened"], 0)

    def test_other_window_tab_not_grouped(self):
        w = make_world()
        w.add_window([(G1, None), (G2, None)])
        w.add_window([(G3, None)])
        run(w)
        # W2's tab (T3) must appear in no call at all, nested lists included.
        for c in w.calls_without_reads():
            self.assertNotIn("T3", json.dumps(c))
        self.assertIn(("create_tab_group", "W1", "work", ["T1", "T2"], BLUE), w.calls)
        self.assertFalse([c for c in w.calls if c[0] == "create_tab_group"
                          and c[2] == "work/foo" and "T3" in c[3]])


class RegroupTest(unittest.TestCase):
    def test_regroup_moves_and_removes(self):
        w = make_world()
        old = w.new_group("old", None)
        work = w.new_group("work", None)
        w.add_window([(G1, work), (G2, old), (G4, old)])
        counts, _ = run(w, layout_with(
            [tab(G1, "work"), tab(G2, "work"), tab(G4, None)], LAYOUT["groups"][:1]))
        self.assertEqual(w.calls_without_reads(), [
            ("async_get_app",),
            ("add_to_tab_group", "T2", work.group_id),
            ("remove_from_tab_group", "T3"),
        ])
        self.assertEqual((counts["moved"], counts["ungrouped"]), (1, 1))

    def test_existing_group_reused_not_recreated(self):
        w = make_world()
        work = w.new_group("work", None)
        w.add_window([(G1, work)])
        counts, _ = run(w, layout_with([tab(G1, "work"), tab(G2, "work")],
                                       LAYOUT["groups"][:1]))
        self.assertEqual(counts["groups_created"], 0)
        self.assertFalse([c for c in w.calls if c[0] == "create_tab_group"])
        self.assertIn(("add_to_tab_group", "T2", work.group_id), w.calls)

    def test_hand_nested_group_left_alone(self):
        w = make_world()
        parent = w.new_group("work", None)
        sub = w.new_group("work/foo", None, parent=parent)
        w.add_window([(G1, parent), (G3, sub)])
        lay = layout_with([tab(G1, "work"), tab(G3, "work/foo")], LAYOUT["groups"])
        run(w, lay)
        self.assertEqual(w.calls_without_reads(), [("async_get_app",)])

    def test_original_guid_preferred(self):
        w = make_world()
        w.add_window([(G1, None, G1)])    # profile.guid is random, original is ours
        self.assertNotEqual(w.windows[0].tabs[0].sessions[0].profile.guid, G1)
        run(w, layout_with([tab(G1, None)], []))
        self.assertEqual(w.calls_without_reads(), [("async_get_app",)])

    def test_profile_read_failure_skips_session(self):
        w = make_world()
        win = w.add_window([(G1, None)])
        win.tabs[0].sessions[0].profile = None
        counts, _ = run(w, layout_with([tab(G1, None)], []))
        self.assertEqual(counts["window_created"], 1)


class FallbackTest(unittest.TestCase):
    def test_fallback_to_name_on_old_module(self):
        w = make_world("old")
        counts, _ = run(w)
        self.assertEqual(w.calls[1], ("Window.async_create", {"profile": "alpha @ host-c"}))
        self.assertEqual(w.calls[2], ("create_tab", "W1", {"profile": "alpha @ host-d (attached)"}))
        self.assertEqual(counts["by_name"], 4)
        self.assertEqual(counts["opened"], 4)

    def test_fallback_on_app_version_too_old(self):
        w = make_world("too-old")
        counts, _ = run(w)
        self.assertEqual(counts["by_name"], 4)
        self.assertEqual(counts["failed"], 0)
        self.assertEqual(w.calls[1], ("Window.async_create", {"profile": "alpha @ host-c"}))

    def test_failed_tab_logged_and_rest_continue(self):
        w = make_world()
        w.add_window([(G1, None)])
        del w.known_profiles[G2]
        w.ended_guids.add(G3)
        counts, out = run(w, layout_with(
            [tab(G1, "work"), tab(G2, "work", "gone profile"), tab(G3, "work/foo"),
             tab(G4, None)], LAYOUT["groups"]))
        self.assertEqual(counts["failed"], 2)
        self.assertEqual(counts["opened"], 1)
        self.assertIn("tidepool: could not open gone profile: ", out)
        self.assertEqual(len(out.splitlines()), 2)
        self.assertIn(("create_tab", "W1", {"profile_guid": G4}), w.calls)
        self.assertTrue([c for c in w.calls if c[0] == "create_tab_group"])


class LoadLayoutTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_script(make_world())
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "iterm-layout.json")

    def write(self, obj):
        Path(self.path).write_text(obj if isinstance(obj, str) else json.dumps(obj))

    def broken(self, f):
        lay = json.loads(json.dumps(LAYOUT))
        f(lay)
        return lay

    def test_good_layout_loads(self):
        self.write(LAYOUT)
        self.assertEqual(self.mod.load_layout(self.path), LAYOUT)

    def test_missing_file(self):
        with self.assertRaises(self.mod.LayoutError) as cm:
            self.mod.load_layout(self.path)
        self.assertEqual(str(cm.exception),
                         "%s: not found; run `tidepool iterm` first" % self.path)

    def test_bad_layouts(self):
        cases = {
            "bad json": "{",
            "not object": [],
            "version 2": self.broken(lambda d: d.update(layout_version=2)),
            "bool version": self.broken(lambda d: d.update(layout_version=True)),
            "empty prefix": self.broken(lambda d: d.update(guid_prefix="")),
            "bad colour": self.broken(lambda d: d["groups"][0]["color"].update(r=256)),
            "colour missing": self.broken(lambda d: d["groups"][0].pop("color")),
            "group not in groups": self.broken(lambda d: d["tabs"][0].update(group="nope")),
            "guid without prefix": self.broken(lambda d: d["tabs"][0].update(guid="x-1")),
            "tab profile not str": self.broken(lambda d: d["tabs"][0].update(profile=1)),
        }
        for name, obj in cases.items():
            with self.subTest(name):
                self.write(obj)
                with self.assertRaises(self.mod.LayoutError) as cm:
                    self.mod.load_layout(self.path)
                self.assertIn(self.path, str(cm.exception))

    def test_version_message(self):
        self.write(self.broken(lambda d: d.update(layout_version=2)))
        with self.assertRaises(self.mod.LayoutError) as cm:
            self.mod.load_layout(self.path)
        self.assertEqual(str(cm.exception),
                         "%s: layout_version 2; this script reads 1" % self.path)


class MainTest(unittest.TestCase):
    def test_main_prints_summary(self):
        w = make_world()
        mod = load_script(w)
        with tempfile.TemporaryDirectory() as home:
            state = default_state_dir({"HOME": home})
            os.makedirs(state)
            Path(state, LAYOUT_FILE).write_text(json.dumps(LAYOUT))
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"HOME": home}), \
                    contextlib.redirect_stdout(out):
                asyncio.run(mod.main(object()))
        self.assertEqual(out.getvalue(), "tidepool: opened 4 tab(s) (0 by profile name), "
                         "created 2 group(s), moved 0, ungrouped 0, failed 0\n")

    def test_main_reports_missing_layout(self):
        w = make_world()
        mod = load_script(w)
        with tempfile.TemporaryDirectory() as home:
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"HOME": home}), \
                    contextlib.redirect_stdout(out):
                asyncio.run(mod.main(object()))
        self.assertTrue(out.getvalue().startswith("tidepool: "))
        self.assertIn("not found; run `tidepool iterm` first", out.getvalue())
        self.assertEqual(w.calls, [])


class StaticTest(unittest.TestCase):
    def imports(self, path):
        mods = []
        for n in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(n, ast.Import):
                mods += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                mods.append(n.module)
        return mods

    def test_only_script_imports_iterm2(self):
        for p in sorted((ROOT / "tidepool").glob("*.py")):
            has = any(m.split(".")[0] == "iterm2" for m in self.imports(p))
            self.assertEqual(has, p.name == "iterm_tabs.py", p.name)

    def test_script_imports(self):
        mods = set(self.imports(SCRIPT)) - {"__future__"}
        self.assertEqual(mods, {"asyncio", "json", "os", "sys", "iterm2"})

    def test_default_layout_path_matches(self):
        mod = load_script(make_world())
        self.assertEqual(mod.default_layout_path("/Users/user"),
                         os.path.join(default_state_dir({"HOME": "/Users/user"}),
                                      LAYOUT_FILE))


if __name__ == "__main__":
    unittest.main()
