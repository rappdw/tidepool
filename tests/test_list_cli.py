import json
import os
import signal
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tidepool.merge import HostResult, build_document, dumps_document

from tests.fakes import FakeHosts, fixture_file

ROOT = Path(__file__).resolve().parent.parent
TWO = fixture_file("print-state/light-two-sessions.json")
SPEC = fixture_file("print-state/light-spec-example.json")
DOCKER = fixture_file("print-state/light-docker-unreachable.json")
NOISY = "\x1b]0;user@host-e: ~\x07{\"schema_version\": 4}\n"
SCHEMA5 = "{\"schema_version\": 5}"


def run_tidepool(args, env, timeout=60):
    return subprocess.run([sys.executable, "-m", "tidepool"] + args, cwd=str(ROOT),
                          env=env, capture_output=True, text=True, timeout=timeout)


def pid_gone(pid, seconds=2.0):
    end = time.time() + seconds
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


class ConfigCliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def test_missing_config_names_file_exit_2(self):
        path = str(self.fh.root / "nope.conf")
        r = run_tidepool(["list"], self.fh.env(TIDEPOOL_CONFIG=path))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertTrue(r.stderr.startswith("tidepool: %s: no such file; " % path),
                        r.stderr)

    def test_default_path_used_when_nothing_set(self):
        r = run_tidepool(["list"], self.fh.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("tidepool: %s: no such file" %
                      (self.fh.home / ".sandy" / "tidepool.conf"), r.stderr)

    def test_sandy_home_is_used(self):
        sh = self.fh.root / "sh"
        r = run_tidepool(["list"], self.fh.env(SANDY_HOME=str(sh)))
        self.assertIn("tidepool: %s: no such file" % (sh / "tidepool.conf"), r.stderr)

    def test_malformed_config_exit_2(self):
        path = self.fh.write_config("[host a]\njunk\n")
        r = run_tidepool(["list", "--config", path], self.fh.env())
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertIn(path, r.stderr)
        self.assertIn("line 2", r.stderr)


class ListCliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def hosts(self, with_g=True):
        self.fh.add_remote("host-c", stdout_file=TWO)
        self.fh.add_remote("host-a", stdout_file=SPEC)
        self.fh.add_remote("host-e", stdout=NOISY)
        self.fh.add_remote("host-f", stdout_file=DOCKER)
        text = "".join("[host %s]\n" % a for a in ("host-c", "host-a", "host-e", "host-f"))
        if with_g:
            self.fh.add_remote("host-g", stdout=SCHEMA5)
            text += "[host host-g]\n"
        return self.fh.write_config(text)

    def test_list_json_equals_document(self):
        cfg = self.hosts()
        before = datetime.now(timezone.utc).replace(microsecond=0)
        r = run_tidepool(["list", "--json", "--config", cfg], self.fh.env())
        after = datetime.now(timezone.utc)
        self.assertEqual(r.returncode, 1, r.stderr)
        got = json.loads(r.stdout)
        raw = lambda p: (ROOT / p).read_bytes()
        expected = build_document([
            HostResult.from_output("host-c", raw(TWO)),
            HostResult.from_output("host-a", raw(SPEC)),
            HostResult.from_output("host-e", NOISY.encode()),
            HostResult.from_output("host-f", raw(DOCKER)),
            HostResult.from_output("host-g", SCHEMA5.encode()),
        ], datetime(2000, 1, 1, tzinfo=timezone.utc))
        stamp = got.pop("generated_at")
        expected.pop("generated_at")
        self.assertEqual(got, expected)
        self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        t = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        self.assertTrue(before <= t <= after, (before, t, after))
        self.assertEqual(r.stdout, dumps_document(json.loads(r.stdout)))
        self.assertTrue(r.stdout.endswith("}\n"))

    def test_list_human_end_to_end(self):
        cfg = self.hosts(with_g=False)
        r = run_tidepool(["list", "--config", cfg], self.fh.env(TZ="EST5"))
        self.assertEqual(r.returncode, 1)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[0].split(), ["NAME", "HOST", "WORKSPACE", "AGENTS", "CLIENTS", "STARTED"])
        self.assertTrue(any(l.split()[1:2] == ["host-c"] and "2026-12-01 03:00" in l
                            for l in lines), r.stdout)
        self.assertTrue(any(l.split()[1:2] == ["host-a"] for l in lines))
        self.assertIn("the last attach wins", r.stdout)
        self.assertIn("tidepool: host-e: not-json:", r.stderr)
        self.assertIn("tidepool: host-f: Docker is not reachable on this host; "
                      "its sessions are unknown", r.stderr)

    def test_all_hosts_ok_exits_0(self):
        self.fh.add_remote("host-c", stdout_file=TWO)
        cfg = self.fh.write_config("[host host-c]\n")
        r = run_tidepool(["list", "--config", cfg], self.fh.env())
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_docker_unreachable_only_exits_0(self):
        self.fh.add_remote("host-f", stdout_file=DOCKER)
        cfg = self.fh.write_config("[host host-f]\n")
        r = run_tidepool(["list", "--config", cfg], self.fh.env())
        self.assertEqual(r.returncode, 0)
        self.assertIn("Docker is not reachable", r.stderr)
        self.assertEqual(r.stdout, "no running sessions\n")

    def test_one_down_host_exits_1_others_listed(self):
        self.fh.add_remote("host-c", stdout_file=TWO)
        cfg = self.fh.write_config("[host host-c]\n[host nowhere-x]\n")
        r = run_tidepool(["list", "--config", cfg], self.fh.env())
        self.assertEqual(r.returncode, 1)
        self.assertIn("host-c", r.stdout)
        self.assertIn("tidepool: nowhere-x: unreachable: ssh could not reach the host "
                      "(exit 255): ssh: Could not resolve hostname nowhere-x", r.stderr)

    def test_local_host_listed(self):
        self.fh.add_local_sandy(stdout_file=SPEC)
        cfg = self.fh.write_config("[host mac]\nlocal = yes\n")
        r = run_tidepool(["list", "--config", cfg], self.fh.env())
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("mac", r.stdout)

    def test_ctrl_c_exits_130_and_leaves_no_children(self):
        self.fh.add_remote("host-a", sleep=30, stdout_file=TWO)
        cfg = self.fh.write_config("[tidepool]\ntimeout = 60\n[host host-a]\n")
        proc = subprocess.Popen(
            [sys.executable, "-m", "tidepool", "list", "--config", cfg],
            cwd=str(ROOT), env=self.fh.env(), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        pid = None
        end = time.time() + 5
        while time.time() < end and pid is None:
            for l in self.fh.log():
                if l["role"] == "ssh":
                    pid = l["pid"]
            time.sleep(0.05)
        self.assertIsNotNone(pid, "fake ssh never started")
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 130)
        self.assertTrue(err.endswith("tidepool: interrupted\n"), err)
        self.assertTrue(pid_gone(pid), "fake ssh still running")


if __name__ == "__main__":
    unittest.main()
