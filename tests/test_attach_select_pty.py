import signal
import sys
import time
import unittest
from pathlib import Path

from tidepool.attach import DA_QUERY, FOCUS_OFF, FOCUS_ON

from tests.fakes import FakeHosts
from tests.fakes.pty_terminal import PtyTerminal, bound_test, can_pty, masked

ROOT = Path(__file__).resolve().parent.parent
QUERY = (FOCUS_OFF + DA_QUERY).encode()
ON = FOCUS_ON.encode()
OFF = FOCUS_OFF.encode()
DA = b"\x1b[?62;4c"


@unittest.skipUnless(can_pty(), "no pty available")
class Base(unittest.TestCase):
    ON_SELECT = True

    def setUp(self):
        bound_test(self, 25)
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_remote("host-a", ask="ready\n", exit=3)

    def start(self):
        cfg = self.fh.write_config("[host host-a]\n")
        argv = [sys.executable, "-m", "tidepool", "attach", "--config", cfg,
                "--placeholder"]
        if self.ON_SELECT:
            argv.append("--on-select")
        argv += ["--", "host-a", "/w"]
        t = PtyTerminal(argv, self.fh.env(), str(ROOT))
        self.addCleanup(t.close)
        return t

    def ssh(self):
        """One record per run of the fake ssh (the invocation record)."""
        return [r for r in self.fh.log() if r["role"] == "ssh" and "answer" not in r]

    def answers(self):
        return [r["answer"] for r in self.fh.log() if "answer" in r]

    def assertRestored(self, t):
        self.assertEqual(masked(t.attrs()), masked(t.initial))


class SelectTest(Base):
    def connect_with(self, t, trigger):
        t.expect(ON)
        t.send(trigger)
        q = t.expect(QUERY)
        t.send(DA)
        r = t.expect(b"ready", after=q)
        t.send(b"after\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(len(self.ssh()), 1)
        self.assertEqual(self.answers(), ["after"])
        self.assertLess(t.raw.index(ON), t.raw.index(OFF))
        self.assertLess(t.raw.index(OFF), t.raw.index(b"ready"))
        self.assertRestored(t)
        return r

    def test_focus_in_connects(self):
        t = self.start()
        t.expect(b"Attaches when you switch to this tab")
        self.connect_with(t, b"\x1b[I")

    def test_enter_connects(self):
        self.connect_with(self.start(), b"\r")

    def test_other_input_then_ctrl_d(self):
        t = self.start()
        t.expect(ON)
        for chunk in (b"\x1b[O", b"\x1b[A", b"\x1bOB", b"hello", b"\x1b"):
            t.send(chunk)
            t.pump(0.3)
            self.assertEqual(self.ssh(), [], chunk)
        t.send(b"\x04")
        q = t.expect(QUERY)
        t.send(DA)
        self.assertEqual(t.wait(), 0)
        self.assertEqual(self.ssh(), [])
        self.assertLess(t.raw.index(ON), t.raw.index(OFF))
        self.assertRestored(t)

    def test_partial_escape_then_ctrl_d(self):
        t = self.start()
        t.expect(ON)
        t.send(b"\x1b[")
        t.pump(0.5)
        self.assertEqual(self.ssh(), [])
        t.send(b"\x04")
        t.expect(QUERY)
        t.send(DA)
        self.assertEqual(t.wait(), 0)
        self.assertEqual(self.ssh(), [])
        self.assertRestored(t)

    def test_late_report_discarded(self):
        t = self.start()
        t.expect(ON)
        t.send(b"\r")
        q = t.expect(QUERY)
        t.send(b"\x1b[O" + DA)
        t.expect(b"ready", after=q)
        t.send(b"after\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(self.answers(), ["after"])

    def test_no_reply_flushes(self):
        t = self.start()
        t.expect(ON)
        t.send(b"\r")
        q = t.expect(QUERY)
        began = time.time()
        t.send(b"\x1b[O")
        t.expect(b"ready", after=q)
        self.assertGreaterEqual(time.time() - began, 0.9)
        t.send(b"after\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(self.answers(), ["after"])

    def test_ctrl_c(self):
        t = self.start()
        t.expect(ON)
        t.signal(signal.SIGINT)
        self.assertEqual(t.wait(), 130)
        self.assertIn(b"tidepool: interrupted", t.raw)
        self.assertLess(t.raw.index(ON), t.raw.index(OFF))
        self.assertEqual(self.ssh(), [])
        self.assertRestored(t)

    def test_hangup(self):
        t = self.start()
        t.expect(ON)
        t.signal(signal.SIGHUP)
        self.assertEqual(t.wait(), -signal.SIGHUP)
        self.assertLess(t.raw.index(ON), t.raw.index(OFF))
        self.assertEqual(self.ssh(), [])
        self.assertRestored(t)


class EnterModeTest(Base):
    ON_SELECT = False

    def test_focus_in_ignored(self):
        t = self.start()
        t.expect(b"Press Enter to attach")
        t.send(b"\x1b[I")
        t.pump(0.5)
        self.assertEqual(self.ssh(), [])
        self.assertRestored(t)
        t.signal(signal.SIGHUP)
        self.assertEqual(t.wait(), -signal.SIGHUP)
        self.assertNotIn(b"\x1b[?1004", t.raw)
        self.assertEqual(self.ssh(), [])


if __name__ == "__main__":
    unittest.main()
