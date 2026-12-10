"""`tidepool groups --assist` on a real pseudo-terminal, with fake ssh hosts."""

import difflib
import json
import os
import sys
import time
import unittest
from pathlib import Path

from tests.fakes import FakeHosts, fixture_file
from tests.fakes.pty_driver import PtyRun
from tests.test_list_cli import run_tidepool

try:
    import pty  # noqa: F401
    HAVE_PTY = True
except ImportError:  # pragma: no cover
    HAVE_PTY = False

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "groups"
ORIGINAL = (FIX / "tidepool.conf").read_text("utf-8")
MENU = "or s[k]ip: "


@unittest.skipUnless(HAVE_PTY, "no pseudo-terminal support (pty.openpty)")
class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        for n in ("host-a", "host-b", "host-m"):
            self.fh.add_remote(n, stdout_file=fixture_file("groups/%s.json" % n))
        self.fh.add_remote("host-c", exit=255,
                           stderr="ssh: connect to host host-c: Connection refused\n")
        self.conf = self.fh.root / "tidepool.conf"
        self.conf.write_text(ORIGINAL)
        self.bak = self.fh.root / "tidepool.conf.bak"

    def start(self):
        run = PtyRun([sys.executable, "-m", "tidepool", "groups", "--assist",
                      "--config", str(self.conf)], self.fh.env(TZ="UTC"), str(ROOT))
        self.addCleanup(run.close)
        return run

    def nth(self, run, text, n=1, timeout=15):
        end = time.time() + timeout
        while run.output().count(text) < n:
            if time.time() > end:
                raise AssertionError("no %dth %r; output:\n%s" % (n, text, run.output()))
            run._read(0.2)

    def send_at(self, run, text, n, answer):
        self.nth(run, text, n)
        run.send(answer)

    def session_group(self):
        r = run_tidepool(["list", "--json", "--config", str(self.conf)],
                         self.fh.env(TZ="UTC"))
        return {s["sandbox"]: "/".join(s["group"])
                for s in json.loads(r.stdout)["sessions"]
                if s["host"] == "host-a"}["sandy-1a1a1a01"]

    def check_written(self, run, golden, sandy_group):
        rc = run.wait(60)
        out = run.output()
        self.assertEqual(rc, 0, out)
        want = (FIX / golden).read_text("utf-8")
        self.assertEqual(self.conf.read_text(), want)
        self.assertEqual(self.bak.read_text(), ORIGINAL)
        self.assertIn("tidepool: wrote ", out)
        diff = "".join(
            l.rstrip("\n") + "\n" for l in difflib.unified_diff(
                ORIGINAL.splitlines(True), want.splitlines(True),
                fromfile=str(self.conf), tofile=str(self.conf) + " (new)"))
        self.assertIn(diff + "Write this to %s? [y/N]: " % self.conf, out)
        removed = [l for l in difflib.ndiff(ORIGINAL.splitlines(True),
                                            want.splitlines(True))
                   if l.startswith("- ")]
        self.assertEqual(removed, [])
        self.assertEqual(self.session_group(), sandy_group)


class WalkTest(Base):
    def test_accept_all(self):
        run = self.start()
        for n, name in enumerate(("forge", "acme", "sandy"), 1):
            self.send_at(run, MENU, n, b"a\n")
        self.send_at(run, "Write this to", 1, b"y\n")
        self.check_written(run, "assist-accept.conf", "sandy")

    def test_rename(self):
        run = self.start()
        self.send_at(run, MENU, 1, b"r\n")
        self.send_at(run, "New name (Enter keeps forge): ", 1, b"forge-tools\n")
        self.send_at(run, "Group 1 of 3: forge-tools", 1, b"")
        self.send_at(run, MENU, 2, b"a\n")
        self.send_at(run, MENU, 3, b"k\n")
        self.send_at(run, MENU, 4, b"k\n")
        self.send_at(run, "Write this to", 1, b"y\n")
        self.check_written(run, "assist-rename.conf", "")

    def test_split(self):
        run = self.start()
        self.send_at(run, MENU, 1, b"k\n")
        self.send_at(run, MENU, 2, b"k\n")
        self.send_at(run, MENU, 3, b"s\n")
        self.send_at(run, "Numbers of the workspaces to take out", 1, b"3 4\n")
        self.send_at(run, MENU, 4, b"a\n")
        self.send_at(run, "Group 4 of 4: sandy-2", 1, b"")
        self.send_at(run, MENU, 5, b"r\n")
        self.send_at(run, "New name (Enter keeps sandy-2): ", 1, b"sandy/extras\n")
        self.send_at(run, MENU, 6, b"a\n")
        self.send_at(run, "Write this to", 1, b"y\n")
        self.check_written(run, "assist-split.conf", "sandy")

    def test_merge(self):
        run = self.start()
        self.send_at(run, MENU, 1, b"m\n")
        self.send_at(run, "Merge into [1-2, Enter to go back]: ", 1, b"1\n")
        self.send_at(run, MENU, 2, b"m\n")
        self.send_at(run, "Merge into [1-2, Enter to go back]: ", 2, b"research\n")
        self.send_at(run, MENU, 3, b"k\n")
        self.send_at(run, "Write this to", 1, b"y\n")
        self.check_written(run, "assist-merge.conf", "")

    def test_skip_all_nothing_to_change(self):
        ino = self.conf.stat().st_ino
        run = self.start()
        for n in (1, 2, 3):
            self.send_at(run, MENU, n, b"k\n")
        rc = run.wait(60)
        self.assertEqual(rc, 0, run.output())
        self.assertNotIn("Write this to", run.output())
        self.assertIn("tidepool: nothing to change; %s not changed" % self.conf,
                      run.output())
        self.assertEqual((self.conf.read_text(), self.conf.stat().st_ino),
                         (ORIGINAL, ino))
        self.assertFalse(self.bak.exists())

    def test_decline(self):
        before = self.conf.stat()
        run = self.start()
        self.send_at(run, MENU, 1, b"a\n")
        self.send_at(run, MENU, 2, b"k\n")
        self.send_at(run, MENU, 3, b"k\n")
        self.send_at(run, "Write this to", 1, b"n\n")
        rc = run.wait(60)
        self.assertEqual(rc, 0, run.output())
        self.assertIn("tidepool: %s not changed" % self.conf, run.output())
        after = self.conf.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns),
                         (after.st_ino, after.st_mtime_ns))
        self.assertEqual(self.conf.read_text(), ORIGINAL)
        self.assertFalse(self.bak.exists())

    def test_ctrl_d_at_menu(self):
        run = self.start()
        self.send_at(run, MENU, 1, b"a\n")
        self.send_at(run, MENU, 2, b"\x04")
        rc = run.wait(60)
        self.assertEqual(rc, 130, run.output())
        self.assertIn("tidepool: groups: cancelled; %s not changed" % self.conf,
                      run.output())
        self.assertEqual(self.conf.read_text(), ORIGINAL)
        self.assertFalse(self.bak.exists())

    def test_ctrl_d_at_write_prompt(self):
        run = self.start()
        self.send_at(run, MENU, 1, b"a\n")
        self.send_at(run, MENU, 2, b"k\n")
        self.send_at(run, MENU, 3, b"k\n")
        self.send_at(run, "Write this to", 1, b"\x04")
        rc = run.wait(60)
        self.assertEqual(rc, 130, run.output())
        self.assertIn("cancelled; %s not changed" % self.conf, run.output())
        self.assertEqual(self.conf.read_text(), ORIGINAL)
        self.assertFalse(self.bak.exists())

    def test_host_failures_shown_before_the_walk(self):
        run = self.start()
        self.nth(run, MENU, 1)
        out = run.output()
        self.assertIn("tidepool: host-c: unreachable: ", out)
        self.assertLess(out.index("host-c: unreachable"), out.index("Group 1 of 3"))
        run.send(b"\x04")
        run.wait(60)


if __name__ == "__main__":
    unittest.main()
