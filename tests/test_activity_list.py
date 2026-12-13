import json
import re
import unittest
from datetime import timedelta, timezone
from pathlib import Path

from tidepool.listing import activity_summary, format_activity, render_list
from tidepool.merge import HostResult, build_document

from tests.fakes import FakeHosts, fixture_file
from tests.test_activity_parse import RAW, T0
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
UTC = timezone.utc
UTC5 = timezone(timedelta(hours=-5))
ACTIVITY = fixture_file("print-state/light-activity.json")


def merged():
    return build_document([HostResult.from_output("host-a", RAW)], T0)


def sess(summary, since):
    return {"activity": {"summary": summary, "since": since, "sessions": None}}


class RenderTest(unittest.TestCase):
    def test_column_values(self):
        out, _ = render_list(merged(), tz=UTC)
        lines = out.splitlines()
        self.assertTrue(lines[0].endswith("STARTED           ACTIVITY"), lines[0])
        cells = {}
        for l in lines[1:]:
            parts = l.split(None, 1)
            m = re.search(r"2026-12-07 09:00\s*(.*)$", l)
            cells[parts[0]] = m.group(1)
        self.assertEqual(cells, {
            "absent": "", "badsub": "", "badtime": "waiting", "broken": "",
            "empty": "", "ender": "ended since 2026-12-05 11:00",
            "idler": "idle since 10:00", "nulled": "", "odd": "",
            "waiter": "waiting since 11:48", "worker": "working since 11:57",
        })
        self.assertNotRegex(out, r" +\n")

    def test_local_time_and_local_date(self):
        out, _ = render_list(merged(), tz=UTC5)
        self.assertIn("waiting since 06:48", out)
        self.assertIn("ended since 2026-12-05 06:00", out)
        # 03:00 UTC on the 8th is the 7th in UTC-5: the document day is the 7th.
        d = merged()
        d["generated_at"] = "2026-12-08T03:00:00Z"
        by = {x["sandbox"].split("-")[0]: x for x in d["sessions"]}
        by["waiter"]["activity"]["since"] = "2026-12-08T02:30:00Z"
        by["worker"]["activity"] = {"summary": "working", "since": "2026-12-07T23:00:00Z",
                                        "sessions": None}
        out, _ = render_list(d, tz=UTC5)
        self.assertIn("since 21:30", out)
        self.assertIn("working since 18:00", out)

    def test_no_known_activity_no_column(self):
        six = json.loads((FIX / "merge" / "document-six-hosts.json").read_text("utf-8"))
        out, _ = render_list(six, tz=timezone(timedelta(hours=-5)))
        self.assertEqual(out, (FIX / "list" / "six-hosts.stdout.txt").read_text("utf-8"))
        self.assertNotIn("ACTIVITY", out)
        d = merged()
        for s in d["sessions"]:
            s["activity"] = None
        self.assertNotIn("ACTIVITY", render_list(d, tz=UTC)[0])

    def test_grouped_blocks_with_column(self):
        d = merged()
        for s in d["sessions"]:
            s["group"] = ["work"] if s["sandbox"].startswith("waiter") else []
        d["groups"] = [{"path": ["work"]}]
        out, _ = render_list(d, tz=UTC)
        self.assertIn("[work]\nwaiter", out)
        self.assertIn("waiting since 11:48", out)
        self.assertIn("[no group]", out)


class FormatTest(unittest.TestCase):
    def test_format_activity(self):
        g = "2026-12-07T12:00:00Z"
        self.assertEqual(format_activity(sess("waiting", "2026-12-07T11:48:00Z"), g, UTC),
                         "waiting since 11:48")
        self.assertEqual(format_activity(sess("waiting", "2026-12-06T23:59:00Z"), g, UTC),
                         "waiting since 2026-12-06 23:59")
        self.assertEqual(format_activity(sess("waiting", None), g, UTC), "waiting")
        self.assertEqual(format_activity(sess("waiting", "yesterday"), g, UTC), "waiting")
        self.assertEqual(format_activity(sess(None, "2026-12-07T11:48:00Z"), g, UTC), "")
        self.assertEqual(format_activity({"activity": None}, g, UTC), "")
        self.assertEqual(format_activity({}, g, UTC), "")
        self.assertEqual(format_activity(sess("working", "2026-12-07T11:48:00Z"), None, UTC),
                         "working since 2026-12-07 11:48")

    def test_no_durations(self):
        for since in ("2026-12-07T11:57:00Z", "2026-12-01T00:00:00Z"):
            self.assertNotRegex(
                format_activity(sess("idle", since), "2026-12-07T12:00:00Z", UTC),
                r"\b\d+[mhd]\b")

    def test_activity_summary(self):
        self.assertEqual(activity_summary(sess("idle", None)), "idle")
        self.assertIsNone(activity_summary(sess("thinking", None)))
        self.assertIsNone(activity_summary({"activity": "x"}))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_remote("host-a", stdout_file=ACTIVITY)
        self.cfg = self.fh.write_config("[host host-a]\n")

    def test_json_carries_activity(self):
        r = run_tidepool(["list", "--json", "--config", self.cfg], self.fh.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        want = build_document([HostResult.from_output("host-a", RAW)], T0)
        self.assertEqual([s["activity"] for s in got["sessions"]],
                         [s["activity"] for s in want["sessions"]])
        by = {s["sandbox"].split("-")[0]: s["activity"] for s in got["sessions"]}
        for n in ("nulled", "absent", "broken"):
            self.assertIsNone(by[n])
        self.assertEqual(by["waiter"]["summary"], "waiting")

    def test_text_column_live(self):
        r = run_tidepool(["list", "--config", self.cfg], self.fh.env(TZ="UTC"))
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].endswith("ACTIVITY"))
        waiter = [l for l in lines if l.startswith("waiter")][0]
        self.assertRegex(waiter, r"waiting since 2026-12-07 11:48$")
        self.assertIn("broken-22222222: activity is not understood", r.stderr)


if __name__ == "__main__":
    unittest.main()
