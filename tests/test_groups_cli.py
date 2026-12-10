import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tidepool import cli
from tidepool.config import parse_config
from tidepool.groups import match_group
from tidepool.suggest import propose
from tidepool.survey import survey

from tests.fakes import FakeHosts, fixture_file
from tests.test_list_cli import run_tidepool
from tests.test_survey import fixture_results

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "groups"
CONF_TEXT = (FIX / "tidepool.conf").read_text("utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        for n in ("host-a", "host-b", "host-m"):
            self.fh.add_remote(n, stdout_file=fixture_file("groups/%s.json" % n))
        self.fh.add_remote("host-c", exit=255,
                           stderr="ssh: connect to host host-c: Connection refused\n")
        self.conf = self.fh.root / "tidepool.conf"
        self.conf.write_text(CONF_TEXT)

    def run_groups(self, *args, conf=None):
        return run_tidepool(["groups", "--config", str(conf or self.conf)]
                            + list(args), self.fh.env(TZ="UTC"))


class SuggestTest(Base):
    def test_stdout_golden(self):
        before = (self.conf.read_bytes(), self.conf.stat().st_mtime_ns)
        r = self.run_groups("--suggest")
        self.assertEqual(r.stdout, (FIX / "suggest.stdout.txt").read_text("utf-8"))
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.startswith("tidepool: host-c: unreachable: "),
                        r.stderr)
        self.assertEqual((self.conf.read_bytes(), self.conf.stat().st_mtime_ns),
                         before)
        self.assertEqual(os.listdir(str(self.conf.parent)).count("tidepool.conf.bak"), 0)

    def test_all_answer_exit_0(self):
        self.conf.write_text(CONF_TEXT.replace("[host host-c]\n", ""))
        r = self.run_groups("--suggest")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        self.assertNotIn("not surveyed", r.stdout)
        self.assertTrue(r.stdout.startswith(
            "# tidepool groups --suggest: 3 groups proposed from 17 workspaces on "
            "3 hosts\n"))

    def test_bad_config_exit_2(self):
        self.conf.write_text("[host a]\n[group misc]\nmatch = x\n")
        r = self.run_groups("--suggest")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("tidepool: ", r.stderr)
        self.assertIn("[group misc]: misc is also", r.stderr)
        r = self.run_groups("--suggest", conf=self.fh.root / "nope.conf")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no such file", r.stderr)

    def test_nothing_to_propose(self):
        self.conf.write_text("[host host-a]\n")
        self.fh.add_remote("host-a", stdout_file=fixture_file(
            "print-state/light-no-sessions.json"))
        r = self.run_groups("--suggest")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("# nothing to propose\n", r.stdout)
        self.assertIn("# tidepool groups --suggest: 0 groups proposed from", r.stdout)

    def test_one_of_suggest_assist_required(self):
        r = self.run_groups()
        self.assertEqual(r.returncode, 2)
        r = self.run_groups("--suggest", "--assist")
        self.assertEqual(r.returncode, 2)

    def test_paste_then_list(self):
        def groups_of(conf):
            r = run_tidepool(["list", "--json", "--config", str(conf)],
                             self.fh.env(TZ="UTC"))
            return {(s["host"], s["sandbox"]): "/".join(s["group"])
                    for s in json.loads(r.stdout)["sessions"]}
        before = groups_of(self.conf)
        r = self.run_groups("--suggest")
        pasted = self.fh.root / "pasted.conf"
        pasted.write_text(CONF_TEXT + r.stdout)
        old = parse_config(CONF_TEXT, "o")
        new = parse_config(pasted.read_text(), "n")
        results = fixture_results()
        paths = [w.path for w in survey(results).workspaces]
        proposal = propose(paths, old.groups, "misc")
        member = {w: c.name for c in proposal.clusters for w in c.workspaces}
        for p in paths:
            want = tuple(member[p].split("/")) if p in member else match_group(old.groups, p)
            self.assertEqual(match_group(new.groups, p), want, p)
        after = groups_of(pasted)
        self.assertEqual(before[("host-a", "tidepool-1a1a1a08")], "tools")
        moved = {k: v for k, v in after.items() if before[k] != v}
        self.assertEqual(moved, {
            ("host-a", "sandy-1a1a1a01"): "sandy",
            ("host-a", "sandy-ui-1a1a1a02"): "sandy",
            ("host-m", "cli-3c3c3c01"): "forge",
            ("host-m", "sandy-3c3c3c03"): "sandy",
        })
        self.assertEqual(after[("host-a", "tidepool-1a1a1a08")], "tools")
        for k in (("host-a", "notes-1a1a1a04"), ("host-m", "old-3c3c3c02"),
                  ("host-m", "scratch-3c3c3c04")):
            self.assertEqual(after[k], "")


class AssistTest(Base):
    def test_no_terminal(self):
        r = subprocess.run(
            [sys.executable, "-m", "tidepool", "groups", "--assist", "--config",
             str(self.conf)], cwd=str(ROOT), env=self.fh.env(),
            stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertEqual(
            r.stderr,
            "tidepool: groups: --assist asks questions on a terminal; without "
            "one, use tidepool groups --suggest\n")
        self.assertEqual(self.fh.log(), [])

    def test_interrupt_exit_130(self):
        before = self.conf.read_bytes()
        with mock.patch("tidepool.cli.gather", return_value=fixture_results()), \
                mock.patch("os.isatty", return_value=True), \
                mock.patch("tidepool.cli.walk", side_effect=KeyboardInterrupt), \
                mock.patch("sys.stderr"):
            rc = cli.main(["groups", "--assist", "--config", str(self.conf)])
        self.assertEqual(rc, 130)
        self.assertEqual(self.conf.read_bytes(), before)
        self.assertFalse((self.conf.parent / "tidepool.conf.bak").exists())


if __name__ == "__main__":
    unittest.main()
