"""`tidepool start` on a real pseudo-terminal: the prompts and the pass-through of
sandy's own prompt. The real CLI runs with fake ssh and sandy (tests/fakes).
"""

import sys
import unittest
from pathlib import Path

from tests.fakes import FakeHosts
from tests.fakes.pty_driver import PtyRun

try:
    import pty  # noqa: F401
    HAVE_PTY = True
except ImportError:  # pragma: no cover
    HAVE_PTY = False

ROOT = Path(__file__).resolve().parent.parent
WS = "/home/user/dev/project"
CFG = ("[host host-a]\n[host host-b]\n[host mac]\nlocal = yes\n"
       "[group first]\nmatch = beta\n[group second]\n[group third]\n")


@unittest.skipUnless(HAVE_PTY, "no pseudo-terminal support (pty.openpty)")
class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.conf = self.fh.root / "tidepool.conf"

    def run_start(self, args, config=CFG):
        self.fh.write_config(config)
        env = self.fh.env(TZ="UTC")
        run = PtyRun([sys.executable, "-m", "tidepool", "start", "--config",
                      str(self.conf)] + args, env, str(ROOT))
        self.addCleanup(run.close)
        return run


class PromptTest(Base):
    def test_choose_all_by_number(self):
        self.fh.add_remote("host-b")
        run = self.run_start([])
        run.expect("Host [1-3]: ")
        run.send(b"2\n")
        run.expect("Workspace on host-b (absolute path): ")
        run.send((WS + "\n").encode())
        out = run.expect("Group [1-5, Enter for 1]: ")
        self.assertIn("  1  by the match rules (default): no group\n", out)
        run.send(b"4\n")
        self.assertEqual(run.wait(), 0, run.output())
        (rec,) = [r for r in self.fh.log()
                  if r["role"] == "ssh" and "--start" in r["argv"][-1]]
        self.assertEqual(rec["alias"], "host-b")
        self.assertEqual(rec["argv"][-1], "~/.local/bin/sandy --start --workspace " + WS)
        self.assertEqual(self.conf.read_text(),
                         CFG.replace("[group second]\n",
                                     "[group second]\nmatch = %s\n" % WS))
        self.assertIn("added %s to the match of [group second]" % WS, run.output())

    def test_host_by_name_and_default_group(self):
        self.fh.add_remote("host-a")
        run = self.run_start([])
        run.expect("Host [1-3]: ")
        run.send(b"host-a\n")
        run.expect("(absolute path): ")
        run.send((WS + "\n").encode())
        run.expect("Group [1-5, Enter for 1]: ")
        run.send(b"\n")
        self.assertEqual(run.wait(), 0)
        self.assertEqual(self.conf.read_text(), CFG)
        self.assertIn("%s matches no group's rules, so it is ungrouped" % WS,
                      run.output())

    def test_relative_workspace_asked_again(self):
        self.fh.add_remote("host-a")
        run = self.run_start(["host-a"])
        run.expect("Workspace on host-a (absolute path): ")
        run.send(b"dev/project\n")
        run.expect("  not an absolute path: it must start with /\n")
        run.send((WS + "\n").encode())
        run.expect("Group [1-5, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 0)
        self.assertEqual(run.output().count("Workspace on host-a (absolute path): "), 2)
        (rec,) = [r for r in self.fh.log()
                  if r["role"] == "ssh" and "--start" in r["argv"][-1]]
        self.assertTrue(rec["argv"][-1].endswith(" " + WS))

    def test_earlier_group_asked_again(self):
        self.fh.add_remote("host-a")
        run = self.run_start(["host-a", "/home/user/dev/beta"])
        run.expect("Group [1-5, Enter for 1]: ")
        run.send(b"4\n")
        run.expect("group first comes before group second")
        run.expect("Group [1-5, Enter for 1]: ")
        self.assertEqual([r for r in self.fh.log() if r["role"] == "ssh"], [])
        run.send(b"3\n")
        self.assertEqual(run.wait(), 0)
        self.assertEqual(self.conf.read_text(), CFG)  # first already matches

    def test_ctrl_d_cancels(self):
        run = self.run_start([])
        run.expect("Host [1-3]: ")
        run.send(b"\x04")
        self.assertEqual(run.wait(), 130)
        self.assertIn("tidepool: start: cancelled; nothing was started", run.output())
        self.assertEqual(self.fh.log(), [])

    def test_ctrl_d_at_group_cancels(self):
        self.fh.add_remote("host-a")
        run = self.run_start(["host-a", WS])
        run.expect("Group [1-5, Enter for 1]: ")
        run.send(b"\x04")
        self.assertEqual(run.wait(), 130)
        self.assertEqual(self.fh.log(), [])


class PassThroughTest(Base):
    def test_approval_prompt_answered(self):
        self.fh.add_remote("host-a", ask="Approve the Dockerfile? [y/N] ")
        run = self.run_start(["--no-group", "--", "host-a", WS])
        run.expect("Approve the Dockerfile? [y/N] ")
        run.send(b"y\n")
        self.assertEqual(run.wait(), 0, run.output())
        self.assertIn({"role": "ssh", "answer": "y"}, self.fh.log())
        self.assertIn("started %s; the session is ready to attach" % WS, run.output())

    def test_typed_ahead_input_reaches_sandy(self):
        # Prompts read byte by byte, so what is typed after the answer stays in
        # the terminal for sandy.
        self.fh.add_remote("host-a", ask="Approve? ")
        run = self.run_start(["host-a"])
        run.expect("Workspace on host-a (absolute path): ")
        run.send((WS + "\n").encode())
        run.expect("Group [1-5, Enter for 1]: ")
        run.send(b"2\nyes\n")
        self.assertEqual(run.wait(), 0, run.output())
        self.assertIn({"role": "ssh", "answer": "yes"}, self.fh.log())


class LocalTest(Base):
    def test_local_sandy_direct_with_tty(self):
        self.fh.add_local_sandy()
        run = self.run_start(["--no-group", "--", "mac", WS])
        self.assertEqual(run.wait(), 0, run.output())
        log = self.fh.log()
        self.assertEqual([r["role"] for r in log], ["sandy"])
        self.assertEqual(log[0]["argv"], ["--start", "--workspace", WS])
        self.assertTrue(log[0]["stdin_tty"])


if __name__ == "__main__":
    unittest.main()
