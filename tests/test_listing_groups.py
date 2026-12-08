import json
import unittest
from datetime import timedelta, timezone
from pathlib import Path

from tidepool.listing import render_list

from tests.test_listing import doc, host, session

FIX = Path(__file__).resolve().parent / "fixtures"
UTC5 = timezone(timedelta(hours=-5))


def names(out):
    return [l.split()[0] for l in out.splitlines()[1:] if l.strip()]


class GroupedListingTest(unittest.TestCase):
    def test_grouped_golden(self):
        d = json.loads((FIX / "merge" / "document-grouped.json").read_text("utf-8"))
        self.assertEqual(render_list(d, tz=UTC5)[0],
                         (FIX / "list" / "grouped.stdout.txt").read_text("utf-8"))

    def test_block_order_follows_document_groups(self):
        d = doc([host()], [session(sandbox="a", group=["x"], display_name="a"),
                           session(sandbox="b", group=["y"], display_name="b")])
        d["groups"] = [{"path": ["y"]}, {"path": ["x"]}]
        out, _ = render_list(d, tz=timezone.utc)
        self.assertEqual(names(out), ["[y]", "b", "[x]", "a"])

    def test_unknown_group_paths_after_sorted(self):
        d = doc([host()], [session(sandbox="a", group=["z"], display_name="a"),
                           session(sandbox="b", group=["k"], display_name="b"),
                           session(sandbox="c", group=["x"], display_name="c"),
                           session(sandbox="d", group=[], display_name="d")])
        d["groups"] = [{"path": ["x"]}]
        out, _ = render_list(d, tz=timezone.utc)
        heads = [l for l in out.splitlines() if l.startswith("[")]
        self.assertEqual(heads, ["[x]", "[k]", "[z]", "[no group]"])

    def test_flat_when_nothing_grouped(self):
        d = doc([host()], [session(sandbox="a", group=[], display_name="a")])
        d["groups"] = [{"path": ["x"]}]
        out, _ = render_list(d, tz=timezone.utc)
        self.assertFalse(any(l.startswith("[") for l in out.splitlines()))
        self.assertEqual(len(out.splitlines()), 2)

    def test_empty_groups_not_printed(self):
        d = doc([host()], [session(sandbox="a", group=["y"], display_name="a")])
        d["groups"] = [{"path": ["x"]}, {"path": ["y"]}]
        out, _ = render_list(d, tz=timezone.utc)
        heads = [l for l in out.splitlines() if l.startswith("[")]
        self.assertEqual(heads, ["[y]"])

    def test_document_without_new_fields_renders_flat_with_sandbox_names(self):
        d = doc([host()], [session(sandbox="x-1")])
        out, _ = render_list(d, tz=timezone.utc)
        lines = out.splitlines()
        self.assertEqual(lines[0].split()[0], "NAME")
        self.assertEqual(lines[1].split()[:2], ["x-1", "host-a"])
        self.assertEqual(len(lines), 2)
