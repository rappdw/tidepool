import signal
import sys
import unittest
from pathlib import Path

from tests.fakes import FakeHosts
from tests.fakes.pty_terminal import PtyTerminal, bound_test, can_pty, masked
from tests.test_attach_select_pty import DA, OFF, ON, QUERY

ROOT = Path(__file__).resolve().parent.parent
ASK1 = {"ask": "ready-1\n", "exit": 0}
ASK2 = {"ask": "ready-2\n", "exit": 0}


@unittest.skipUnless(can_pty(), "no pty available")
class Base(unittest.TestCase):
    ON_SELECT = False

    def setUp(self):
        bound_test(self, 25)
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def start(self, seq=None, scenario=None):
        if scenario is not None:
            self.fh.add_remote("host-a", **scenario)
        else:
            self.fh.add_remote("host-a", sequence=seq)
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
        return [r for r in self.fh.log() if r["role"] == "ssh" and "answer" not in r]

    def answers(self):
        return [r["answer"] for r in self.fh.log() if "answer" in r]

    def assertRestored(self, t):
        self.assertEqual(masked(t.attrs()), masked(t.initial))

    def leave_select(self, t, after=0):
        t.send(b"\x04")
        q = t.expect(QUERY, after=after)
        t.send(DA)
        return q

    def alternates(self, t, n):
        raw = t.raw
        self.assertEqual(raw.count(ON), n)
        self.assertEqual(raw.count(OFF), n)
        pos = 0
        for _ in range(n):
            on = raw.index(ON, pos)
            off = raw.index(OFF, on)
            pos = off + 1
            nxt = raw.find(ON, pos)
            self.assertTrue(nxt == -1 or nxt > off)


class EndedEnterTest(Base):
    def test_enter_reattaches_then_ctrl_d(self):
        t = self.start([ASK1, ASK2])
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        p = t.expect(b"Session ended. Press Enter to reattach")
        t.send(b"\r")
        t.expect(b"ready-2", after=p)
        t.send(b"b\n")
        t.expect(b"Session ended. Press Enter to reattach", after=p)
        self.assertEqual(t.raw.count(b"Session ended. Press Enter to reattach"), 2)
        t.send(b"\x04")
        self.assertEqual(t.wait(), 0)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertEqual(len(self.ssh()), 2)
        self.assertNotIn(b"\x1b[?1004", t.raw)
        self.assertRestored(t)

    def test_no_session_yet_then_reattach(self):
        t = self.start([ASK1, 4, {"ask": "ready-2\n", "exit": 3}])
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        p = t.expect(b"Session ended")
        t.send(b"\r")
        p = t.expect(b"No session yet. Start it again, then press Enter", after=p)
        t.send(b"\r")
        t.expect(b"ready-2", after=p)
        t.send(b"b\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(len(self.ssh()), 3)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertRestored(t)

    def test_no_session_yet_ctrl_d(self):
        t = self.start([ASK1, 4])
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        p = t.expect(b"Session ended")
        t.send(b"\r")
        t.expect(b"No session yet", after=p)
        t.send(b"\x04")
        self.assertEqual(t.wait(), 0)
        self.assertEqual(len(self.ssh()), 2)


class EndedSelectTest(Base):
    ON_SELECT = True

    def attach_via(self, t, trigger, ready, answer, start=0):
        o = t.expect(ON, after=start)
        t.send(trigger)
        q = t.expect(QUERY, after=o)
        t.send(DA)
        r = t.expect(ready, after=q)
        t.send(answer)
        return o, q, r

    def test_focus_in_reattaches(self):
        t = self.start([ASK1, ASK2])
        o1, q1, r1 = self.attach_via(t, b"\x1b[I", b"ready-1", b"a\n")
        p = t.expect(b"Session ended. Reattaches when you switch", after=r1)
        o2, q2, r2 = self.attach_via(t, b"\x1b[I", b"ready-2", b"b\n", start=p)
        o3 = t.expect(ON, after=r2)
        self.leave_select(t, after=o3)
        self.assertEqual(t.wait(), 0)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertEqual(len(self.ssh()), 2)
        raw = t.raw
        self.assertEqual(raw.count(ON), 3)
        self.assertEqual(raw.count(OFF), 3)
        self.assertLess(raw.index(b"ready-1"), raw.index(ON, raw.index(b"ready-1")))
        # ON/OFF alternate, each child's output follows an OFF
        offs = []
        pos = 0
        for _ in range(3):
            on = raw.index(ON, pos)
            off = raw.index(OFF, on)
            offs.append((on, off))
            pos = off + 1
        self.assertLess(offs[0][1], raw.index(b"ready-1"))
        self.assertLess(raw.index(b"ready-1"), offs[1][0])
        self.assertLess(offs[1][1], raw.index(b"ready-2"))
        self.assertLess(raw.index(b"ready-2"), offs[2][0])
        self.assertRestored(t)

    def test_enter_reattaches(self):
        t = self.start([ASK1, ASK2])
        o1, q1, r1 = self.attach_via(t, b"\r", b"ready-1", b"a\n")
        p = t.expect(b"Session ended. Reattaches", after=r1)
        o2, q2, r2 = self.attach_via(t, b"\r", b"ready-2", b"b\n", start=p)
        o3 = t.expect(ON, after=r2)
        self.leave_select(t, after=o3)
        self.assertEqual(t.wait(), 0)
        self.assertEqual(self.answers(), ["a", "b"])
        self.assertRestored(t)

    def test_no_session_yet_focus_in(self):
        t = self.start([ASK1, 4, {"ask": "ready-2\n", "exit": 3}])
        o1, q1, r1 = self.attach_via(t, b"\x1b[I", b"ready-1", b"a\n")
        p = t.expect(b"Session ended", after=r1)
        o2 = t.expect(ON, after=p)
        t.send(b"\x1b[I")
        q2 = t.expect(QUERY, after=o2)
        t.send(DA)
        p2 = t.expect(b"No session yet. Start it again; it reattaches when you switch",
                      after=q2)
        o3 = t.expect(ON, after=p2)
        t.send(b"\x1b[I")
        q3 = t.expect(QUERY, after=o3)
        t.send(DA)
        r3 = t.expect(b"ready-2", after=q3)
        t.send(b"b\n")
        self.assertEqual(t.wait(), 3)
        self.assertEqual(len(self.ssh()), 3)
        self.assertEqual(self.answers(), ["a", "b"])
        self.alternates(t, 3)
        self.assertRestored(t)


class EndedFlushTest(Base):
    def queue_while_running(self, t, data, ended):
        t.send(b"\r")
        self.wait_logged(t)
        t.send(data)
        return t.expect(ended)

    def wait_logged(self, t):
        import time
        end = time.time() + 10
        while not self.ssh():
            if time.time() > end:
                self.fail("ssh was not run")
            t.pump(0.05)

    def test_queued_enter_discarded(self):
        t = self.start(scenario={"sleep": 1, "exit": 0})
        p = self.queue_while_running(t, b"\r", b"Session ended")
        t.pump(0.7)
        self.assertEqual(len(self.ssh()), 1)
        t.send(b"\x04")
        self.assertEqual(t.wait(), 0)
        self.assertEqual(len(self.ssh()), 1)

    def test_queued_focus_in_discarded(self):
        self.ON_SELECT = True
        t = self.start(scenario={"sleep": 1, "exit": 0})
        o = t.expect(ON)
        t.send(b"\r")
        q = t.expect(QUERY, after=o)
        t.send(DA)
        self.wait_logged(t)
        t.send(b"\x1b[I\r")
        p = t.expect(b"Session ended", after=q)
        o2 = t.expect(ON, after=p)
        t.pump(0.7)
        self.assertEqual(len(self.ssh()), 1)
        self.leave_select(t, after=o2)
        self.assertEqual(t.wait(), 0)
        self.assertEqual(len(self.ssh()), 1)
        self.assertRestored(t)


class EndedSignalTest(Base):
    def test_ctrl_c_at_returned_enter(self):
        t = self.start([ASK1, ASK2])
        t.send(b"\r")
        t.expect(b"ready-1")
        t.send(b"a\n")
        t.expect(b"Session ended")
        t.signal(signal.SIGINT)
        self.assertEqual(t.wait(), 130)
        self.assertIn(b"tidepool: interrupted", t.raw)
        self.assertEqual(len(self.ssh()), 1)
        self.assertRestored(t)

    def test_hangup_at_returned_select(self):
        self.ON_SELECT = True
        t = self.start([ASK1, ASK2])
        o = t.expect(ON)
        t.send(b"\r")
        q = t.expect(QUERY, after=o)
        t.send(DA)
        r = t.expect(b"ready-1", after=q)
        t.send(b"a\n")
        p = t.expect(b"Session ended", after=r)
        t.expect(ON, after=p)
        t.signal(signal.SIGHUP)
        self.assertEqual(t.wait(), -signal.SIGHUP)
        self.assertEqual(t.raw.count(ON), 2)
        self.assertEqual(t.raw.count(OFF), 2)
        self.assertEqual(len(self.ssh()), 1)
        self.assertRestored(t)


if __name__ == "__main__":
    unittest.main()
