import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tidepool.groups import GroupRule
from tidepool.merge import HostResult, build_document, dumps_document

ROOT = Path(__file__).resolve().parent
FIX = ROOT / "fixtures"
T0 = datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)
RULES = [GroupRule(("work",), ("alpha",)),
         GroupRule(("work", "foo"), ("/Users/*/dev/foo/*",))]


def res(alias, name):
    return HostResult.from_output(alias, (FIX / "print-state" / name).read_bytes())


def inputs():
    return [res("host-c", "light-two-sessions.json"),
            res("host-a", "light-spec-example.json"),
            res("host-d", "light-unattachable.json")]


def build(**kw):
    return build_document(inputs(), T0, **kw)


def by(doc, host, prefix):
    return [s for s in doc["sessions"]
            if s["host"] == host and s["sandbox"].startswith(prefix)][0]


class MergeGroupsTest(unittest.TestCase):
    def test_same_group_across_hosts(self):
        d = build(groups=RULES)
        self.assertEqual(by(d, "host-c", "alpha")["group"], ["work"])
        self.assertEqual(by(d, "host-d", "alpha")["group"], ["work"])

    def test_nested_group_and_parent(self):
        d = build(groups=RULES)
        self.assertEqual(by(d, "host-a", "zork")["group"], ["work", "foo"])
        self.assertEqual(d["groups"], [{"path": ["work"]}, {"path": ["work", "foo"]}])

    def test_unmatched_is_ungrouped_empty_list(self):
        self.assertEqual(by(build(groups=RULES), "host-c", "beta")["group"], [])

    def test_matches_grouped_golden(self):
        self.assertEqual(dumps_document(build(groups=RULES)),
                         (FIX / "merge" / "document-grouped.json").read_text("utf-8"))

    def test_golden_uses_placeholders(self):
        text = (FIX / "merge" / "document-grouped.json").read_text("utf-8")
        self.assertNotRegex(text, r"/(?:Users|home)/(?!user/)")

    def test_display_toggle_switches_every_name(self):
        names = lambda d: [s["display_name"] for s in d["sessions"]]
        self.assertEqual(names(build(groups=RULES, display_name="workspace")),
                         ["alpha @ host-c", "beta", "zork", "alpha @ host-d"])
        self.assertEqual(names(build(groups=RULES, display_name="slug")),
                         ["alpha-1111aaaa @ host-c", "beta-2222bbbb", "zork-3dfda686",
                          "alpha-1111aaaa @ host-d"])

    def test_default_display_is_workspace(self):
        self.assertEqual(build(), build(display_name="workspace"))

    def test_unknown_display_raises(self):
        with self.assertRaises(ValueError):
            build(display_name="nope")

    def test_new_keys_are_appended(self):
        d = build(groups=RULES)
        self.assertEqual(list(d), ["schema_version", "generated_at", "hosts",
                                   "sessions", "groups"])
        self.assertEqual(d["schema_version"], 1)
        self.assertEqual(list(d["sessions"][0])[-4:], ["activity", "container_workspace_path", "group", "display_name"])

    def test_groups_list_in_tree_order(self):
        d = build(groups=[GroupRule(("b", "x")), GroupRule(("a",)), GroupRule(("b",))])
        self.assertEqual([g["path"] for g in d["groups"]], [["b"], ["b", "x"], ["a"]])

    def test_no_groups_gives_empty_lists(self):
        d = build()
        self.assertEqual(d["groups"], [])
        self.assertTrue(all(s["group"] == [] for s in d["sessions"]))

    def test_error_hosts_unaffected(self):
        bad = HostResult.from_output("host-e", b"junk")
        d = build_document([bad] + inputs(), T0, groups=RULES)
        self.assertEqual(d["hosts"][0]["status"], "error")
        self.assertEqual(len(d["sessions"]), 4)

    def test_design_documents_new_fields(self):
        design = (ROOT.parent / "docs" / "DESIGN.md").read_text("utf-8")
        s31 = design.split("### 3.1", 1)[1].split("### 3.2", 1)[0]
        for word in ("`groups`", "`group`", "`display_name`"):
            self.assertIn(word, s31)
        self.assertIn("### 3.4 Groups and display names", design)
