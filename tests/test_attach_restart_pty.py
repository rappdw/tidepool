"""A tab after `tidepool restart` (step 21): the real CLI on a pseudo-terminal."""

import json
import os
import signal
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tidepool.restartmark import marker_folder, marker_path, marker_text
from tidepool.utctime import format_utc

from tests.fakes import FakeHosts
from tests.fakes.pty_terminal import PtyTerminal, bound_test, can_pty, masked
from tests.test_attach_select_pty import DA, OFF, ON, QUERY

ROOT = Path(__file__).resolve().parent.parent
WAITING = b"waiting up to 3 minutes"
BOOT = ("import sys, tidepool.attach as a; a.RESTART_POLL = float(sys.argv[1]); "
        "from tidepool.cli import main; sys.exit(main(sys.argv[2:]))")


@unittest.skipUnless(can_pty(), "no pty available")
class Base(unittest.TestCase):
    ON_SELECT = False

    def setUp(self):
        bound_test(self, 25)
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def restarting(self):
        """An attach that answers, and during which the marker appears."""
        env = self.fh.env()
        os.makedirs(marker_folder(env))
        now = datetime.now(timezone.utc)
        doc = json.loads(marker_text("host-a", "/w", "w-1", now))
        # dated ahead, so it is not older than the attach that will run
        doc["written_at"] = format_utc(now + timedelta(seconds=60))
        return {"ask": "ready-1\n", "exit": 0, "write_file": {
            "path": marker_path(env, "host-a", "/w"), "text": json.dumps(doc)}}

    def start(self, seq, poll=None):
        self.fh.add_remote("host-a", sequence=seq)
        cfg = self.fh.write_config("[host host-a]\n")
        argv = [sys.executable, "-m", "tidepool"]
        if poll is not None:
            argv = [sys.executable, "-c", BOOT, str(poll)]
        argv += ["attach", "--config", cfg, "--placeholder"]
        if self.ON_SELECT:
            argv.append("--on-select")
        argv += ["--", "host-a", "/w"]
        t = PtyTerminal(argv, self.fh.env(), str(ROOT))
        self.addCleanup(t.close)
        return t

    def ssh(self):
        return [r for r in self.fh.log() if r["role"] == "ssh" and "answer" not in r]

    def answers(self):
        return [r["answer"] for r in self.fh.log() if "answer" in r]

    def assertRestored(self, t):
        self.assertEqual(masked(t.attrs()), masked(t.initial))

    def wait_runs(self, t, n):
        end = time.time() + 10
        while len(self.ssh()) < n:
            if time.time() > end:
                self.fail("ssh was not run %d times" % n)
            t.pump(0.05)


class EnterTest(Base):
    def test_reattaches_without_enter(self):
        t = self.start([self.restarting(), {"ask": "ready-2\n", "exit": 3}])
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        p = t.expect(WAITING)
        t.expect(b"ready-2", after=p)
        t.send(b"b\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertNotIn(b"Session ended", t.raw)
        self.assertRestored(t)

    def test_sigint_in_wait_exits_130(self):
        t = self.start([self.restarting(), 4], poll=30)
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        self.wait_runs(t, 2)
        t.pump(0.5)
        t.signal(signal.SIGINT)
        self.assertEqual(t.wait(), 130)
        self.assertIn(b"tidepool: interrupted", t.raw)
        self.assertEqual(len(self.ssh()), 2)
        self.assertRestored(t)

    def test_typed_during_wait_is_dropped(self):
        t = self.start(
            [self.restarting(), 4, {"ask": "ready-2\n", "exit": 3}], poll=1.5)
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        self.wait_runs(t, 2)
        t.send(b"zzz\r")
        t.expect(b"ready-2")
        t.send(b"b\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertRestored(t)


class SelectTest(Base):
    ON_SELECT = True

    def test_reattaches_without_focus(self):
        t = self.start([self.restarting(), {"ask": "ready-2\n", "exit": 3}])
        o = t.expect(ON)
        t.send(b"\x1b[I")
        q = t.expect(QUERY, after=o)
        t.send(DA)
        r = t.expect(b"ready-1", after=q)
        t.send(b"a\n")
        p = t.expect(WAITING, after=r)
        t.expect(b"ready-2", after=p)
        t.send(b"b\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertNotIn(b"Session ended", t.raw)
        self.assertEqual(t.raw.count(ON), 1)
        self.assertEqual(t.raw.count(OFF), 1)
        self.assertLess(t.raw.index(OFF), t.raw.index(b"ready-1"))
        self.assertRestored(t)


if __name__ == "__main__":
    unittest.main()
