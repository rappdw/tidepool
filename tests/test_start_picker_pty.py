"""The workspace list of `tidepool start` on a real pseudo-terminal, with fake ssh
and sandy (steps/12-workspace-picker.md 6)."""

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
FIX = ROOT / "tests" / "fixtures" / "groups"
CFG = ("[host host-a]\n[host host-x]\n[host mac]\nlocal = yes\n"
       "[group g]\nmatch = nothing\n")
PRINT_STATE = ["-n", "-T", "-o", "BatchMode=yes", "host-a",
               "~/.local/bin/sandy --print-state light"]
LIST = (
    "Asking host-a for its workspaces...\n"
    "Workspaces on host-a (by path, with when each was last used):\n"
    "  1  /home/user/dev/forge/api      2026-12-02 10:00\n"
    "  2  /home/user/dev/forge/web      2026-12-03 10:00\n"
    "  3  /home/user/dev/notes          unknown           running\n"
    "  4  /home/user/dev/recipes        2026-10-01 10:00\n"
    "  5  /home/user/dev/sandy          2026-12-01 10:00  running\n"
    "  6  /home/user/dev/sandy-plugins  2026-11-01 10:00\n"
    "  7  /home/user/dev/sandy-ui       2026-11-20 10:00  running\n"
    "  8  /home/user/dev/tidepool       2026-12-04 10:00  running\n"
    "  9  /home/user/dev/zork           2026-09-15 10:00\n"
    "  0  another path\n"
    "Workspace [0-9, or a path]: ")


@unittest.skipUnless(HAVE_PTY, "no pseudo-terminal support (pty.openpty)")
class PickerTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.conf = self.fh.root / "tidepool.conf"

    def run_start(self, args):
        self.fh.write_config(CFG)
        run = PtyRun([sys.executable, "-m", "tidepool", "start", "--config",
                      str(self.conf)] + args, self.fh.env(TZ="UTC"), str(ROOT))
        self.addCleanup(run.close)
        return run

    def ssh_log(self):
        return [r for r in self.fh.log() if r["role"] == "ssh"]

    def host_a(self, *rest):
        self.fh.add_remote("host-a", sequence=[
            {"stdout_file": str(FIX / "host-a.json")}] + list(rest or [{"exit": 0}]))

    def test_list_order_and_marks_then_start(self):
        self.host_a()
        run = self.run_start(["host-a"])
        out = run.expect("Workspace [0-9, or a path]: ")
        self.assertIn(LIST, out)
        run.send(b"5\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 0, run.output())
        a, b = self.ssh_log()
        self.assertEqual(a["argv"], PRINT_STATE)
        self.assertIn("-t", b["argv"])
        self.assertTrue(b["argv"][-1].endswith(
            "~/.local/bin/sandy --start --workspace /home/user/dev/sandy"))
        self.assertIn("/home/user/dev/sandy already has a running session on host-a; "
                      "starting it again leaves it as it is", run.output())

    def test_choose_by_number_with_group(self):
        self.host_a()
        run = self.run_start(["host-a"])
        run.expect("Workspace [0-9, or a path]: ")
        run.send(b"2\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"3\n")
        self.assertEqual(run.wait(), 0, run.output())
        self.assertEqual(self.conf.read_text(),
                         CFG + "        /home/user/dev/forge/web\n")
        self.assertTrue(self.ssh_log()[1]["argv"][-1].endswith(
            " --start --workspace /home/user/dev/forge/web"))
        self.assertNotIn("already has a running session", run.output())

    def test_zero_asks_for_path(self):
        self.host_a()
        run = self.run_start(["host-a"])
        run.expect("Workspace [0-9, or a path]: ")
        run.send(b"0\n")
        run.expect("Workspace on host-a (absolute path): ")
        run.send(b"/home/user/dev/new\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 0, run.output())
        self.assertTrue(self.ssh_log()[1]["argv"][-1].endswith(
            " --start --workspace /home/user/dev/new"))

    def test_not_json_falls_back(self):
        self.fh.add_remote("host-a", sequence=[
            {"stdout": "\u001b]0;title\u0007{}"}, {"exit": 0}])
        run = self.run_start(["host-a"])
        run.expect("  could not list the workspaces on host-a: output is not a "
                   "single JSON document")
        run.expect("Workspace on host-a (absolute path): ")
        run.send(b"/home/user/dev/p\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 0, run.output())

    def test_unreachable_host_falls_back(self):
        run = self.run_start([])
        run.expect("Host [1-3]: ")
        run.send(b"host-x\n")
        run.expect("  could not list the workspaces on host-x: ssh could not reach "
                   "the host (exit 255)")
        run.expect("Workspace on host-x (absolute path): ")
        run.send(b"/home/user/dev/p\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 255, run.output())
        self.assertEqual(len(self.ssh_log()), 2)

    def test_local_host_list(self):
        self.fh.add_local_sandy(sequence=[
            {"stdout_file": str(FIX / "host-m.json")}, {"exit": 0}])
        run = self.run_start(["mac"])
        out = run.expect("Workspace [0-4, or a path]: ")
        pos = [out.index(p) for p in (
            "/Users/user/dev/forge/cli", "/Users/user/dev/forge/web/old",
            "/Users/user/dev/sandy", "/Users/user/scratch")]
        self.assertEqual(pos, sorted(pos))
        self.assertEqual(out.count("running\n"), 4)
        run.send(b"4\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 0, run.output())
        sandy = [r for r in self.fh.log() if r["role"] == "sandy"]
        self.assertEqual([r["argv"] for r in sandy], [
            ["--print-state", "light"],
            ["--start", "--workspace", "/Users/user/scratch"]])
        self.assertEqual(self.ssh_log(), [])

    def test_docker_unreachable_list(self):
        self.fh.add_remote("host-a", sequence=[
            {"stdout_file": str(FIX / "host-b.json")}, {"exit": 0}])
        run = self.run_start(["host-a"])
        out = run.expect("Workspace [0-5, or a path]: ")
        self.assertIn("(Docker is not reachable on host-a, so running sessions are "
                      "not marked)", out)
        self.assertNotIn("running\n", out)
        run.send(b"1\n")
        run.expect("Group [1-3, Enter for 1]: ")
        run.send(b"2\n")
        self.assertEqual(run.wait(), 0, run.output())

    def test_config_timeout_reaches_the_query(self):
        self.fh.add_remote("host-a", sequence=[{"sleep": 5}, {"exit": 0}])
        self.fh.write_config(CFG + "[tidepool]\ntimeout = 0.7\n")
        run = PtyRun([sys.executable, "-m", "tidepool", "start", "--config",
                      str(self.conf), "host-a"], self.fh.env(TZ="UTC"), str(ROOT))
        self.addCleanup(run.close)
        run.expect("  could not list the workspaces on host-a: no answer within "
                   "0.7 seconds")
        run.expect("Workspace on host-a (absolute path): ")
        run.send(b"\x04")
        self.assertEqual(run.wait(), 130, run.output())

    def test_ctrl_d_at_list(self):
        self.host_a()
        run = self.run_start(["host-a"])
        run.expect("Workspace [0-9, or a path]: ")
        run.send(b"\x04")
        self.assertEqual(run.wait(), 130, run.output())
        self.assertIn("cancelled; nothing was started", run.output())
        self.assertEqual(len(self.ssh_log()), 1)

    def test_workspace_given_no_query(self):
        self.fh.add_remote("host-a")
        run = self.run_start(["--no-group", "--", "host-a", "/home/user/dev/x"])
        self.assertEqual(run.wait(), 0, run.output())
        self.assertEqual(len(self.ssh_log()), 1)
        self.assertNotIn("Asking", run.output())
        self.assertIn("--start", self.ssh_log()[0]["argv"][-1])


if __name__ == "__main__":
    unittest.main()
