import os
import subprocess
import sys
import unittest
from pathlib import Path

from tidepool.attach import (
    ENDED_PROMPT, ENDED_SELECT_PROMPT, ENTER_PROMPT, NO_SESSION_PROMPT,
    NO_SESSION_SELECT_PROMPT, SELECT_PROMPT, discard_input, render_placeholder,
)
from tidepool.listing import LEGEND

from tests.fakes import FakeHosts

ROOT = Path(__file__).resolve().parent.parent
ARGS = ["--placeholder", "--name", "n", "--attached-clients", "2"]


def render(returned=None, on_select=False):
    return render_placeholder("host-a", "/w", None, 2, name="n",
                              on_select=on_select, returned=returned)


class RenderTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(ENDED_PROMPT,
                         "Session ended. Press Enter to reattach, or Ctrl-D to close.\n")
        self.assertEqual(ENDED_SELECT_PROMPT,
                         "Session ended. Reattaches when you switch to this tab; press "
                         "Enter to reattach now, or Ctrl-D to close.\n")
        self.assertEqual(NO_SESSION_PROMPT,
                         "No session yet. Start it again, then press Enter to "
                         "reattach, or Ctrl-D to close.\n")
        self.assertEqual(NO_SESSION_SELECT_PROMPT,
                         "No session yet. Start it again; it reattaches when you "
                         "switch to this tab, or press Enter to try now, or Ctrl-D "
                         "to close.\n")
        for c in (ENDED_PROMPT, ENDED_SELECT_PROMPT, NO_SESSION_PROMPT,
                  NO_SESSION_SELECT_PROMPT):
            self.assertIn("Enter", c)
            self.assertIn("Ctrl-D", c)

    def test_last_line_only_changes(self):
        for clients in (0, 2):
            for sel, first in ((False, ENTER_PROMPT), (True, SELECT_PROMPT)):
                base = render_placeholder("host-a", "/w", None, clients,
                                          on_select=sel)
                self.assertTrue(base.endswith(first))
                for rc, ending in (
                        (0, ENDED_SELECT_PROMPT if sel else ENDED_PROMPT),
                        (4, NO_SESSION_SELECT_PROMPT if sel else NO_SESSION_PROMPT)):
                    got = render_placeholder("host-a", "/w", None, clients,
                                             on_select=sel, returned=rc)
                    self.assertEqual(got, base[:-len(first)] + ending)
        self.assertIn(LEGEND, render(0))

    def test_bad_returned(self):
        with self.assertRaises(ValueError):
            render_placeholder("host-a", "/w", None, 0, returned=3)

    def test_discard_input_pipe_and_closed(self):
        r, w = os.pipe()
        try:
            self.assertIsNone(discard_input(r))
        finally:
            os.close(r)
            os.close(w)
        self.assertIsNone(discard_input(r))


class EndedCliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def run_attach(self, args, stdin, local=False):
        text = "[host host-a]\nlocal = yes\n" if local else "[host host-a]\n"
        cfg = self.fh.write_config(text)
        env = self.fh.env(TZ="UTC")
        return subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", cfg] + args,
            cwd=str(ROOT), env=env, input=stdin, capture_output=True, text=True,
            timeout=60)

    def runs(self, role="ssh"):
        return [r for r in self.fh.log() if r["role"] == role and "answer" not in r]

    def go(self, seq, stdin, args=ARGS):
        self.fh.add_remote("host-a", sequence=seq)
        return self.run_attach(args + ["--", "host-a", "/w"], stdin)

    def test_returns_after_each_exit_0(self):
        r = self.go([0, 0, 0], "\n\n\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.runs()), 3)
        self.assertEqual(r.stdout, render() + ("\n" + render(0)) * 3)
        self.assertEqual(r.stderr.count("the session has ended"), 3)

    def test_two_runs_then_leave(self):
        r = self.go([0, 0, 0], "\n\n")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.runs()), 2)
        self.assertEqual(r.stdout, render() + ("\n" + render(0)) * 2)

    def test_detach_ends(self):
        r = self.go([3, 0], "\n\n")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.runs()), 1)
        self.assertNotIn("Session ended", r.stdout)
        self.assertNotIn("No session yet", r.stdout)

    def test_first_gone_ends(self):
        r = self.go([4, 0], "\n\n")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(len(self.runs()), 1)
        self.assertNotIn("Session ended", r.stdout)
        self.assertNotIn("No session yet", r.stdout)

    def test_detach_after_return_ends(self):
        r = self.go([0, 3, 0], "\n\n\n")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.runs()), 2)
        self.assertEqual(r.stdout, render() + "\n" + render(0))

    def test_gone_after_return_returns(self):
        r = self.go([0, 4, 4, 0], "\n\n\n\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.runs()), 4)
        self.assertEqual(r.stdout, render() + "\n" + render(0)
                         + ("\n" + render(4)) * 2 + "\n" + render(0))
        self.assertEqual(r.stderr.count("no session for /w"), 2)

    def test_gone_then_detach(self):
        r = self.go([0, 4, 3], "\n\n\n")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.runs()), 3)

    def test_gone_then_leave(self):
        r = self.go([0, 4], "\n\n")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.runs()), 2)
        self.assertTrue(r.stdout.endswith(render(4)))

    def test_first_gone_after_retry_ends(self):
        r = self.go([255, 4, 0], "\n\n")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(len(self.runs()), 2)
        self.assertEqual(r.stderr.count("reconnecting in 1 s"), 1)
        self.assertNotIn("No session yet", r.stdout)

    def test_no_placeholder_unchanged(self):
        r = self.go([0, 0], "\n\n", args=[])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "tidepool: host-a: the session has ended\n")

    def test_reattach_retries(self):
        r = self.go([0, 255, 3], "\n\n")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.runs()), 3)
        lines = r.stderr.splitlines()
        self.assertIn("the session has ended", lines[0])
        self.assertEqual(sum("reconnecting in 1 s" in x for x in lines), 1)
        self.assertLess(0, [i for i, x in enumerate(lines) if "reconnecting" in x][0])

    def test_local_host_returns(self):
        self.fh.add_local_sandy(sequence=[0, 4, 3])
        r = self.run_attach(ARGS + ["--", "host-a", "/w"], "\n\n\n", local=True)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertEqual(len(self.runs("sandy")), 3)
        self.assertEqual(r.stdout.count("Session ended."), 1)
        self.assertEqual(r.stdout.count("No session yet."), 1)


if __name__ == "__main__":
    unittest.main()
