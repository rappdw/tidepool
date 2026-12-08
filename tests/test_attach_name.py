import unittest
from datetime import timezone
from pathlib import Path

from tidepool.attach import render_placeholder

from tests.fakes import FakeHosts
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent


class PlaceholderNameTest(unittest.TestCase):
    def test_name_line_first(self):
        out = render_placeholder("host-a", "/w", "2026-12-01T08:00:00Z", 0, name="proj")
        self.assertEqual(out.splitlines()[0], "session    proj")
        self.assertEqual(out.splitlines()[1], "host       host-a")

    def test_name_made_printable(self):
        out = render_placeholder("host-a", "/w", None, None, name="a\x1b[31mb")
        self.assertEqual(out.splitlines()[0], "session    a\\x1b[31mb")
        self.assertNotIn("\x1b", out)

    def test_without_name_unchanged(self):
        out = render_placeholder("host-a", "/w", "2026-12-01T08:00:00Z", 1,
                                 tz=timezone.utc)
        self.assertEqual(out, (
            "host       host-a\nworkspace  /w\nstarted    2026-12-01 08:00\n"
            "clients    1 !\n\n"
            "! a client is attached: opening that session from tidepool will "
            "displace it (the last attach wins)\n\n"
            "Press Enter to attach, or Ctrl-D to leave.\n"))


class AttachNameCliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_remote("host-a", exit=0)
        self.cfg = self.fh.write_config("[host host-a]\n")

    def run_attach(self, args, stdin=""):
        import subprocess, sys
        return subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", self.cfg] + args,
            cwd=str(ROOT), env=self.fh.env(), input=stdin, capture_output=True,
            text=True, timeout=60)

    def test_name_shown_in_placeholder(self):
        r = self.run_attach(["--placeholder", "--name=alpha @ host-a", "--", "host-a", "/w"],
                            stdin="\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[0], "session    alpha @ host-a")

    def test_name_needs_placeholder(self):
        r = self.run_attach(["--name=x", "--", "host-a", "/w"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("--placeholder", r.stderr)
        self.assertEqual(self.fh.log(), [])


if __name__ == "__main__":
    unittest.main()
