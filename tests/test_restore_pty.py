"""`tidepool restore`'s question, on a real pseudo-terminal. The real CLI runs
with fake ssh, sandy and osascript (tests/fakes). Every wait is bounded."""

import sys
import unittest

from tests.fakes import FakeHosts
from tests.fakes.pty_driver import PtyRun
from tests.test_restore_cli import ROOT, routes

try:
    import pty  # noqa: F401
    HAVE_PTY = True
except ImportError:  # pragma: no cover
    HAVE_PTY = False

QUESTION = "Restore 2 sessions? [y/N] "
ASKED = ["--print-schema", "--restore-sessions --dry-run"]


@unittest.skipUnless(HAVE_PTY, "no pseudo-terminal support (pty.openpty)")
class QuestionTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_osascript()
        self.fh.add_remote("host-a", routes=routes())
        conf = self.fh.write_config("[host host-a]\n")
        self.run_ = PtyRun(
            [sys.executable, "-m", "tidepool", "restore", "--config", conf,
             "--host", "host-a"], self.fh.env(TZ="UTC"), str(ROOT))
        self.addCleanup(self.run_.close)
        self.run_.expect(QUESTION)
        self.assertEqual(self.ran(), ASKED)

    def ran(self):
        out = []
        for r in self.fh.log():
            if r["role"] == "ssh":
                words = r["argv"][-1].split(" ")[1:]
                out.append(" ".join(w for w in words[:2]))
        return out

    def refreshed(self):
        return len([r for r in self.fh.log() if r["role"] == "osascript"])

    def answer(self, data, status):
        self.run_.send(data)
        self.assertEqual(self.run_.wait(), status, self.run_.output())
        return self.run_.output()

    def nothing(self, data):
        out = self.answer(data, 0)
        self.assertIn("Nothing was restored.", out)
        self.assertEqual(self.ran(), ASKED)
        self.assertEqual(self.refreshed(), 0)

    def restored(self, data):
        out = self.answer(data, 0)
        self.assertIn("Restore finished: 2 restored", out)
        self.assertEqual(self.ran()[2:], ["--restore-sessions --yes"])
        self.assertEqual(self.refreshed(), 1)

    def test_no_runs_nothing(self):
        self.nothing(b"n\n")

    def test_enter_runs_nothing(self):
        self.nothing(b"\n")

    def test_other_text_runs_nothing(self):
        self.nothing(b"sure\n")

    def test_eof_cancels_130(self):
        out = self.answer(b"\x04", 130)
        self.assertIn("tidepool: restore: cancelled; nothing was restored", out)
        self.assertEqual(self.ran(), ASKED)
        self.assertEqual(self.refreshed(), 0)

    def test_yes_restores(self):
        self.restored(b"yes\n")

    def test_y_upper_restores(self):
        self.restored(b"Y\n")


if __name__ == "__main__":
    unittest.main()
