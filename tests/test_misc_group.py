import json
import unittest
from pathlib import Path

from tidepool.config import ConfigError, parse_config
from tidepool.iterm import PALETTE, UNGROUPED_COLOR, dumps_json

from tests import test_iterm_tabs as tabs
from tests.fakes import fixture_file
from tests.test_iterm import CMD, doc, grouped, render, session
from tests.test_iterm_cli import Base
from tests.test_list_cli import run_tidepool

FIX = Path(__file__).resolve().parent / "fixtures"
MISC = json.loads((FIX / "iterm" / "layout-misc.json").read_text("utf-8"))
HOSTS = "[host host-a]\n"


def cfg(extra):
    return parse_config(HOSTS + extra, "t.conf")


class LayoutTest(unittest.TestCase):
    def test_golden(self):
        r = render(grouped(), config_path=None, ungrouped_group="misc")
        want = (FIX / "iterm" / "layout-misc.json").read_text("utf-8")
        self.assertEqual(dumps_json(r.layout), want)
        self.assertEqual(
            dumps_json(r.profiles),
            (FIX / "iterm" / "profiles-grouped.json").read_text("utf-8"))

    def test_without_name_old_behaviour(self):
        r = render(grouped(), config_path=None)
        self.assertEqual(
            dumps_json(r.layout),
            (FIX / "iterm" / "layout-grouped.json").read_text("utf-8"))

    def test_configured_name(self):
        r = render(doc([session()]), ungrouped_group="other")
        self.assertEqual(r.layout["groups"],
                         [{"name": "other", "path": [],
                           "color": {"r": 142, "g": 142, "b": 147}}])
        self.assertEqual(r.layout["tabs"][0]["group"], "other")

    def test_no_ungrouped_no_entry(self):
        d = doc([session(group=("work",))], groups=[("work",)])
        r = render(d, ungrouped_group="misc")
        self.assertEqual([g["name"] for g in r.layout["groups"]], ["work"])

    def test_color_not_in_palette(self):
        self.assertEqual(UNGROUPED_COLOR, (142, 142, 147))
        self.assertNotIn(UNGROUPED_COLOR, PALETTE)

    def test_name_clash_raises(self):
        d = doc([session(group=("misc",)), session(sandbox="s-2")],
                groups=[("misc",)])
        with self.assertRaises(ValueError):
            render(d, ungrouped_group="misc")

    def test_ungrouped_tabs_stay_last(self):
        d = doc([session(sandbox="s-1"), session(sandbox="s-2", group=("w",))],
                groups=[("w",)])
        r = render(d, ungrouped_group="misc")
        self.assertEqual([t["group"] for t in r.layout["tabs"]], ["w", "misc"])
        self.assertEqual(r.layout["groups"][-1]["name"], "misc")


class ConfigTest(unittest.TestCase):
    def test_default_clash(self):
        with self.assertRaises(ConfigError) as cm:
            cfg("[group misc]\nmatch = x\n")
        self.assertEqual(
            cm.exception.problem,
            "[group misc]: misc is also the iTerm2 tab group for ungrouped "
            "sessions (the default of [iterm] ungrouped_group); rename the "
            "group, or set ungrouped_group to another name")

    def test_configured_clash(self):
        with self.assertRaises(ConfigError) as cm:
            cfg("[iterm]\nungrouped_group = other\n[group other]\nmatch = x\n")
        self.assertEqual(
            cm.exception.problem,
            "[group other]: other is also the iTerm2 tab group for ungrouped "
            "sessions ([iterm] ungrouped_group = other); rename one of them")

    def test_renamed_frees_misc(self):
        c = cfg("[iterm]\nungrouped_group = other\n[group misc]\nmatch = x\n")
        self.assertEqual((c.ungrouped_group, c.groups[0].path), ("other", ("misc",)))

    def test_nested_and_ancestor_allowed(self):
        c = cfg("[group misc/x]\nmatch = x\n")
        self.assertEqual(c.groups[0].path, ("misc", "x"))
        self.assertEqual(c.ungrouped_group, "misc")
        c = cfg("[iterm]\nungrouped_group = a/b\n[group a]\n[group a/b/c]\n")
        self.assertEqual(c.ungrouped_group, "a/b")

    def test_default_value(self):
        self.assertEqual(cfg("").ungrouped_group, "misc")

    def test_invalid_value(self):
        with self.assertRaises(ConfigError) as cm:
            cfg("[iterm]\nungrouped_group = x y\n")
        self.assertEqual(
            cm.exception.problem,
            "[iterm]: ungrouped_group must be a group name (parts of letters, "
            "digits and _ . + -, separated by /), not 'x y'")

    def test_value_stripped(self):
        self.assertEqual(cfg("[iterm]\nungrouped_group =   other  \n").ungrouped_group,
                         "other")

    def test_list_exit_2(self):
        fh = tabs_free_fakehosts()
        self.addCleanup(fh.__exit__, None, None, None)
        path = fh.write_config(HOSTS + "[group misc]\nmatch = x\n")
        r = run_tidepool(["list", "--config", path], fh.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("[group misc]: misc is also the iTerm2 tab group", r.stderr)


def tabs_free_fakehosts():
    from tests.fakes import FakeHosts
    return FakeHosts()


class CliTest(Base):
    def test_iterm_writes_misc(self):
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0, r.stderr)
        layout = json.loads((self.state / "iterm-layout.json").read_text())
        by = {t["profile"]: t["group"] for t in layout["tabs"]}
        self.assertEqual(by["zork (attached)"], "work/foo")
        self.assertEqual(by["beta (attached)"], "misc")
        self.assertEqual(layout["groups"][-1],
                         {"name": "misc", "path": [],
                          "color": {"r": 142, "g": 142, "b": 147}})

    def test_iterm_uses_configured_name(self):
        r = self.run_iterm(self.config(head="[iterm]\nungrouped_group = other\n"))
        self.assertEqual(r.returncode, 0, r.stderr)
        layout = json.loads((self.state / "iterm-layout.json").read_text())
        self.assertEqual(layout["groups"][-1]["name"], "other")

    def test_document_and_list_unchanged(self):
        r = run_tidepool(["list", "--json", "--config", self.config()], self.env())
        sessions = json.loads(r.stdout)["sessions"]
        self.assertTrue([s for s in sessions if s["group"] == []])


class RegroupPlanTest(unittest.TestCase):
    def mod(self):
        return tabs.load_script(tabs.World())

    def test_misc_created_not_removed(self):
        m = self.mod()
        g1, g2, g3, g4 = [t["guid"] for t in MISC["tabs"]]
        plan = m.plan_regroup(MISC, {g1: None, g2: None, g3: None, g4: None}, {})
        self.assertEqual(plan, [
            ("create", "work", [g1, g2], (0, 122, 255)),
            ("create", "work/foo", [g3], (0, 122, 255)),
            ("create", "misc", [g4], (142, 142, 147)),
        ])

    def test_misc_existing_joined(self):
        m = self.mod()
        g1, g2, g3, g4 = [t["guid"] for t in MISC["tabs"]]
        plan = m.plan_regroup(MISC, {g1: "w", g2: "w", g3: "f", g4: None},
                              {"work": "w", "work/foo": "f", "misc": "m"})
        self.assertEqual(plan, [("add", g4, "misc")])
        plan = m.plan_regroup(MISC, {g1: "w", g2: "w", g3: "f", g4: "m"},
                              {"work": "w", "work/foo": "f", "misc": "m"})
        self.assertEqual(plan, [])

    def test_null_group_removed(self):
        m = self.mod()
        old = json.loads(json.dumps(tabs.LAYOUT))     # layout-grouped: beta is null
        g1, g2, g3, g4 = [t["guid"] for t in old["tabs"]]
        plan = m.plan_regroup(old, {g1: "w", g2: "w", g3: "f", g4: "x"},
                              {"work": "w", "work/foo": "f"})
        self.assertEqual(plan, [("remove", g4)])
        plan = m.plan_regroup(old, {g1: "w", g2: "w", g3: "f", g4: None},
                              {"work": "w", "work/foo": "f"})
        self.assertEqual(plan, [])

    def test_absent_tabs_skipped(self):
        m = self.mod()
        g1 = MISC["tabs"][0]["guid"]
        plan = m.plan_regroup(MISC, {g1: None}, {})
        self.assertEqual(plan, [("create", "work", [g1], (0, 122, 255))])

    def test_order_matches_apply(self):
        # The plan for the layout-grouped cases, in the order test_iterm_tabs asserts.
        m = self.mod()
        old = tabs.LAYOUT
        g1, g2, g3, g4 = [t["guid"] for t in old["tabs"]]
        plan = m.plan_regroup(old, {g1: "o", g2: "o2", g3: None, g4: "o2"},
                              {"old": "o", "work": "w"})
        self.assertEqual([a[0] for a in plan],
                         ["add", "add", "create", "remove"])
        self.assertEqual([a[1] for a in plan[:2]], [g1, g2])


class ApplyTest(unittest.TestCase):
    def test_misc_layout_with_fake(self):
        w = tabs.make_world(layout=MISC)
        counts, _ = tabs.run(w, MISC)
        calls = w.calls_without_reads()
        self.assertEqual(calls[-1], ("create_tab_group", "W1", "misc", ["T4"],
                                     (142, 142, 147)))
        self.assertFalse([c for c in calls if c[0] == "remove_from_tab_group"])
        self.assertEqual(counts["groups_created"], 3)
        self.assertEqual(counts["ungrouped"], 0)


if __name__ == "__main__":
    unittest.main()
