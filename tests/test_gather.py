import os
import tempfile
import time
import unittest
from pathlib import Path

from tidepool.gather import Outcome, classify, describe_stderr, gather
from tidepool.hosts import Host
from tidepool.merge import HostResult

from tests.fakes import FakeHosts, fixture_file

TWO = fixture_file("print-state/light-two-sessions.json")
SPEC = fixture_file("print-state/light-spec-example.json")
ADVICE = fixture_file("gather/bash5-advice.txt")
ROOT = Path(__file__).resolve().parent.parent


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def wait_gone(pid, seconds=2.0):
    end = time.time() + seconds
    while time.time() < end:
        if not alive(pid):
            return True
        time.sleep(0.05)
    return not alive(pid)


class GatherTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def run_gather(self, hosts, timeout=10.0, **env):
        return gather(hosts, timeout, env=self.fh.env(**env))

    def one(self, host=None, timeout=10.0):
        return self.run_gather([host or Host("host-a")], timeout)[0]

    def test_argv_reaching_ssh_is_exact(self):
        self.fh.add_remote("host-a", stdout_file=TWO)
        r = self.one()
        self.assertEqual(r.error, None)
        ssh = [l for l in self.fh.log() if l["role"] == "ssh"]
        self.assertEqual(len(ssh), 1)
        self.assertEqual(ssh[0]["argv"], [
            "-n", "-T", "-o", "BatchMode=yes", "host-a",
            "~/.local/bin/sandy --print-state light"])

    def test_remote_command_runs_without_local_bin_on_path(self):
        home = self.fh.add_remote_home("host-a", sandy_scenario={"stdout_file": TWO})
        r = self.one()
        self.assertIsNone(r.error, r.error)
        self.assertEqual(len(r.state.sessions), 2)
        sandy = [l for l in self.fh.log() if l["role"] == "sandy"]
        self.assertEqual(len(sandy), 1)
        self.assertEqual(sandy[0]["argv"], ["--print-state", "light"])
        self.assertEqual(os.path.realpath(sandy[0]["cwd"]), os.path.realpath(str(home)))
        self.assertEqual(sandy[0]["alias"], "host-a")

    def test_tilde_path_with_space_runs(self):
        self.fh.add_remote_home("host-a", sandy_rel="my dir/sandy",
                                sandy_scenario={"stdout_file": TWO})
        r = self.one(Host("host-a", sandy="~/my dir/sandy"))
        self.assertIsNone(r.error, r.error)
        self.assertEqual(len(r.state.sessions), 2)

    def test_missing_sandy_is_sandy_not_found(self):
        self.fh.add_remote_home("host-a", with_sandy=False)
        r = self.one()
        self.assertEqual(r.error.kind, "sandy-not-found")
        self.assertTrue(r.error.message.startswith(
            "sandy not found at ~/.local/bin/sandy (exit 127): "), r.error.message)
        self.assertTrue("not found" in r.error.message or "No such file" in r.error.message)

    def test_bash5_advice_is_surfaced(self):
        self.fh.add_remote("host-a", stderr_file=ADVICE, exit=1)
        r = self.one()
        self.assertEqual(r.error.kind, "sandy-failed")
        self.assertTrue(r.error.message.startswith(
            "sandy exited with status 1: [sandy] ERROR: sandy requires bash 5 or newer; "
            "this is bash 3.2.57 at /bin/bash. [sandy] No bash 5"), r.error.message)

    def test_timeout_reported_while_others_complete(self):
        self.fh.add_remote("fast-1", stdout_file=TWO)
        self.fh.add_remote("slow", sleep=30, stdout_file=TWO)
        self.fh.add_remote("fast-2", stdout_file=SPEC)
        t0 = time.time()
        rs = self.run_gather([Host("fast-1"), Host("slow"), Host("fast-2")], 1.0)
        self.assertLess(time.time() - t0, 4)
        self.assertEqual([r.alias for r in rs], ["fast-1", "slow", "fast-2"])
        self.assertEqual(rs[1].error.kind, "timeout")
        self.assertEqual(rs[1].error.message, "no answer within 1 seconds")
        self.assertIsNone(rs[0].error)
        self.assertIsNone(rs[2].error)

    def test_timeout_kills_grandchildren(self):
        self.fh.add_remote("slow", grandchild_sleep=30, sleep=30)
        t0 = time.time()
        r = self.one(Host("slow"), timeout=1.0)
        self.assertLess(time.time() - t0, 4)
        self.assertEqual(r.error.kind, "timeout")
        gc = [l["pid"] for l in self.fh.log() if l["role"] == "grandchild"]
        self.assertEqual(len(gc), 1)
        self.addCleanup(lambda: alive(gc[0]) and os.kill(gc[0], 9))
        self.assertTrue(wait_gone(gc[0]), "grandchild still running")

    def test_exit_255_is_unreachable(self):
        text = "ssh: connect to host host-a port 22: Connection refused"
        self.fh.add_remote("host-a", stderr=text + "\n", exit=255)
        r = self.one()
        self.assertEqual(r.error.kind, "unreachable")
        self.assertTrue(r.error.message.endswith(text), r.error.message)

    def test_unknown_alias_is_unreachable(self):
        r = self.one(Host("nowhere-x"))
        self.assertEqual(r.error.kind, "unreachable")
        self.assertIn("Could not resolve hostname nowhere-x", r.error.message)

    def test_ssh_missing_from_path(self):
        self.fh.add_local_sandy(stdout_file=TWO)
        self.fh.add_remote("host-a", stdout_file=TWO)
        with tempfile.TemporaryDirectory() as empty:
            rs = self.run_gather([Host("host-a"), Host("mac", local=True)],
                                 PATH=empty)
        self.assertEqual(rs[0].error.kind, "ssh-not-found")
        self.assertEqual(rs[0].error.message, "ssh was not found on PATH")
        self.assertIsNone(rs[1].error, rs[1].error)

    def test_killed_by_signal(self):
        self.fh.add_remote("host-a", signal=15)
        r = self.one()
        self.assertEqual(r.error.kind, "killed")
        self.assertEqual(r.error.message, "ssh was killed by signal 15")

    def test_other_exit_is_sandy_failed(self):
        self.fh.add_remote("host-a", exit=2)
        r = self.one()
        self.assertEqual(r.error.kind, "sandy-failed")
        self.assertEqual(r.error.message,
                         "sandy exited with status 2: (no error output)")

    def test_noise_before_json_is_not_json(self):
        body = (ROOT / TWO).read_text("utf-8")
        self.fh.add_remote("host-a", stdout="\x1b]0;user@host-a: ~\x07" + body)
        r = self.one()
        self.assertEqual(r.error.kind, "not-json")
        self.assertIn("starting: \\x1b]0;user@host-a: ~\\x07{", r.error.message)

    def test_hosts_run_in_parallel(self):
        aliases = ["host-%s" % c for c in "abcde"]
        for a in aliases:
            self.fh.add_remote(a, sleep=1.2, stdout_file=TWO)
        t0 = time.time()
        rs = self.run_gather([Host(a) for a in aliases], 10.0)
        took = time.time() - t0
        self.assertTrue(all(r.error is None for r in rs), [r.error for r in rs])
        self.assertGreaterEqual(took, 1.2)
        self.assertLess(took, 3.5)

    def test_results_in_config_order(self):
        for a, s in (("one", 0.6), ("two", 0.0), ("three", 0.3)):
            self.fh.add_remote(a, sleep=s, stdout_file=TWO)
        rs = self.run_gather([Host("one"), Host("two"), Host("three")])
        self.assertEqual([r.alias for r in rs], ["one", "two", "three"])

    def test_no_hosts(self):
        self.assertEqual(self.run_gather([]), [])

    def test_local_host_runs_sandy_directly(self):
        self.fh.add_local_sandy(stdout_file=SPEC)
        self.fh.add_remote("host-a", stdout_file=TWO)
        rs = self.run_gather([Host("host-a"), Host("mac", local=True)])
        self.assertIsNone(rs[1].error, rs[1].error)
        log = self.fh.log()
        sandy = [l for l in log if l["role"] == "sandy"]
        self.assertEqual(len(sandy), 1)
        self.assertIsNone(sandy[0]["alias"])
        self.assertEqual(sandy[0]["argv"], ["--print-state", "light"])
        self.assertEqual([l["alias"] for l in log if l["role"] == "ssh"], ["host-a"])

    def test_local_sandy_missing(self):
        r = self.one(Host("mac", local=True))
        self.assertEqual(r.error.kind, "sandy-not-found")
        self.assertEqual(r.error.message, "sandy not found at %s on this machine"
                         % (self.fh.home / ".local" / "bin" / "sandy"))

    def test_local_sandy_not_executable(self):
        self.fh.add_local_sandy(executable=False)
        r = self.one(Host("mac", local=True))
        self.assertEqual(r.error.kind, "sandy-not-found")
        self.assertEqual(r.error.message, "sandy at %s on this machine is not executable"
                         % (self.fh.home / ".local" / "bin" / "sandy"))

    def test_local_exit_127_is_sandy_failed(self):
        self.fh.add_local_sandy(exit=127, stderr="boom")
        r = self.one(Host("mac", local=True))
        self.assertEqual(r.error.kind, "sandy-failed")
        self.assertEqual(r.error.message, "sandy exited with status 127: boom")


class ClassifyTest(unittest.TestCase):
    def test_classify_table(self):
        remote = Host("host-a")
        local = Host("mac", local=True)
        good = (ROOT / TWO).read_bytes()
        rows = [
            ("timeout", remote, Outcome(None, b"", b"", timed_out=True),
             "timeout", "no answer within 5 seconds"),
            ("ssh missing", remote,
             Outcome(None, b"", b"", launch_error=FileNotFoundError("ssh")),
             "ssh-not-found", "ssh was not found on PATH"),
            ("local missing", local,
             Outcome(None, b"", b"", launch_error=FileNotFoundError(2, "No such file"),
                     executable="/x/sandy"),
             "sandy-not-found", "sandy not found at /x/sandy on this machine"),
            ("local perm", local,
             Outcome(None, b"", b"", launch_error=PermissionError(13, "Permission denied"),
                     executable="/x/sandy"),
             "sandy-not-found", "sandy at /x/sandy on this machine is not executable"),
            ("other launch error", remote,
             Outcome(None, b"", b"", launch_error=OSError(12, "Cannot allocate memory"),
                     executable="/bin/ssh"),
             "launch-failed", "could not run /bin/ssh: Cannot allocate memory"),
            ("ssh exec gone", remote,
             Outcome(None, b"", b"", launch_error=FileNotFoundError(2, "No such file"),
                     executable="/bin/ssh"),
             "launch-failed", "could not run /bin/ssh: No such file"),
            ("killed remote", remote, Outcome(-9, b"", b""),
             "killed", "ssh was killed by signal 9"),
            ("killed local", local, Outcome(-9, b"", b""),
             "killed", "sandy was killed by signal 9"),
            ("255 remote", remote, Outcome(255, b"", b"no route\n"),
             "unreachable", "ssh could not reach the host (exit 255): no route"),
            ("127 remote", remote, Outcome(127, b"", b"sh: not found\n"),
             "sandy-not-found",
             "sandy not found at ~/.local/bin/sandy (exit 127): sh: not found"),
            ("127 local", local, Outcome(127, b"", b""),
             "sandy-failed", "sandy exited with status 127: (no error output)"),
            ("255 local", local, Outcome(255, b"", b"x"),
             "sandy-failed", "sandy exited with status 255: x"),
            ("1 remote", remote, Outcome(1, b"", b"bash 3\n"),
             "sandy-failed", "sandy exited with status 1: bash 3"),
        ]
        for label, host, outcome, kind, message in rows:
            with self.subTest(label):
                r = classify(host, outcome, 5.0)
                self.assertEqual((r.error.kind, r.error.message), (kind, message))
        with self.subTest("ok"):
            r = classify(remote, Outcome(0, good, b"ignored noise"), 5.0)
            self.assertEqual(r, HostResult.from_output("host-a", good))
            self.assertIsNone(r.error)
        with self.subTest("exit 0 noise"):
            r = classify(remote, Outcome(0, b"banner\n" + good, b""), 5.0)
            self.assertEqual(r.error.kind, "not-json")

    def test_describe_stderr(self):
        self.assertEqual(describe_stderr(b" a \n\n  b\r\n"), "a b")
        self.assertEqual(describe_stderr(b"a\x1b[2Jb\x07"), "a\\x1b[2Jb\\x07")
        self.assertEqual(describe_stderr(b"x" * 401), "x" * 400 + "...")
        self.assertEqual(describe_stderr(b"x" * 400), "x" * 400)
        self.assertEqual(describe_stderr(b"a\xffb"), "a�b")
        self.assertEqual(describe_stderr(b""), "(no error output)")
        self.assertEqual(describe_stderr(b" \n \n"), "(no error output)")


if __name__ == "__main__":
    unittest.main()
