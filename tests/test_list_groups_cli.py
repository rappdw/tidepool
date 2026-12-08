import json
import unittest
from pathlib import Path

from tests.fakes import FakeHosts, fixture_file
from tests.test_list_cli import run_tidepool

FIX = Path(__file__).resolve().parent / "fixtures"
TWO = fixture_file("print-state/light-two-sessions.json")
SPEC = fixture_file("print-state/light-spec-example.json")
UNATT = fixture_file("print-state/light-unattachable.json")
GROUPS = ("[group work]\nmatch = alpha\n"
          "[group work/foo]\nmatch = /Users/*/dev/foo/*\n")


class ListGroupsCliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_remote("host-c", stdout_file=TWO)
        self.fh.add_remote("host-a", stdout_file=SPEC)
        self.fh.add_remote("host-d", stdout_file=UNATT)

    def config(self, head="", groups=GROUPS):
        return self.fh.write_config(
            head + "[host host-c]\n[host host-a]\n[host host-d]\n" + groups)

    def run_list(self, cfg, *extra):
        return run_tidepool(["list", "--config", cfg] + list(extra), self.fh.env(TZ="EST5"))

    def test_grouped_list_end_to_end(self):
        r = self.run_list(self.config())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, (FIX / "list" / "grouped.stdout.txt").read_text("utf-8"))

    def test_json_carries_groups(self):
        r = self.run_list(self.config(), "--json")
        got = json.loads(r.stdout)
        want = json.loads((FIX / "merge" / "document-grouped.json").read_text("utf-8"))
        got.pop("generated_at")
        want.pop("generated_at")
        self.assertEqual(got["groups"], want["groups"])
        self.assertEqual([(s["group"], s["display_name"]) for s in got["sessions"]],
                         [(s["group"], s["display_name"]) for s in want["sessions"]])

    def test_display_name_flag_overrides_config(self):
        cfg = self.config("[tidepool]\ndisplay_name = workspace\n")
        r = self.run_list(cfg, "--display-name", "slug")
        self.assertIn("alpha-1111aaaa @ host-c", r.stdout)
        cfg = self.config("[tidepool]\ndisplay_name = slug\n")
        r = self.run_list(cfg, "--display-name", "workspace")
        self.assertIn("alpha @ host-c", r.stdout)
        self.assertNotIn("1111aaaa", r.stdout)

    def test_config_display_name_slug(self):
        r = self.run_list(self.config("[tidepool]\ndisplay_name = slug\n"))
        self.assertIn("zork-3dfda686", r.stdout)

    def test_bad_display_name_flag_exit_2(self):
        r = self.run_list(self.config(), "--display-name", "x")
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid choice", r.stderr)

    def test_bad_group_config_exit_2(self):
        cfg = self.config(groups="[group a]\nmatch = dev/x\n")
        r = self.run_list(cfg)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertEqual(
            r.stderr,
            "tidepool: %s: [group a]: pattern 'dev/x' contains / so it must start "
            "with / or * (it is matched against the whole workspace path)\n" % cfg)
