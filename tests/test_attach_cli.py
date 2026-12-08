import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import timedelta, timezone
from pathlib import Path

from tidepool.attach import render_placeholder
from tidepool.listing import LEGEND

from tests.fakes import FakeHosts

ROOT = Path(__file__).resolve().parent.parent
CFG = "[host host-a]\n"


def start(args, env, stdin=subprocess.PIPE):
    return subprocess.Popen([sys.executable, "-m", "tidepool", "attach"] + args,
                            cwd=str(ROOT), env=env, stdin=stdin,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def cfg(self, text=CFG):
        return self.fh.write_config(text)

    def run_attach(self, args, stdin="", env=None, config=True, timeout=60):
        full = (["--config", self.cfg()] if config else []) + args
        return subprocess.run(
            [sys.executable, "-m", "tidepool", "attach"] + full, cwd=str(ROOT),
            env=env or self.fh.env(), input=stdin, capture_output=True, text=True,
            timeout=timeout)

    def ssh_records(self):
        return [r for r in self.fh.log() if r["role"] == "ssh"]


class ExitTest(Base):
    def attach_status(self, seq):
        self.fh.add_remote("host-a", sequence=seq)
        return self.run_attach(["--", "host-a", "/w"])

    def test_session_ended_exits_0(self):
        r = self.attach_status([0])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "tidepool: host-a: the session has ended\n")

    def test_detached_exits_3(self):
        r = self.attach_status([3])
        self.assertEqual(r.returncode, 3)
        self.assertEqual(
            r.stderr, "tidepool: host-a: detached; the session is still running\n")
        self.assertEqual(len(self.ssh_records()), 1)

    def test_gone_exits_4_with_message(self):
        r = self.attach_status([4])
        self.assertEqual(r.returncode, 4)
        self.assertEqual(
            r.stderr, "tidepool: host-a: no session for /w: it has ended or was "
            "never started\n")

    def test_retry_then_detach(self):
        r = self.attach_status([255, 3])
        self.assertEqual(r.returncode, 3)
        recs = self.ssh_records()
        self.assertEqual([x["attempt"] for x in recs], [0, 1])
        self.assertEqual(r.stderr.count("reconnecting in 1 s"), 1)
        self.assertIn("ssh exited with status 255", r.stderr)

    def test_ssh_argv_has_keepalives_and_tty(self):
        self.attach_status([3])
        argv = self.ssh_records()[0]["argv"]
        self.assertEqual(argv, [
            "-t", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "-o", "ConnectTimeout=15", "host-a",
            "~/.local/bin/sandy --attach --workspace /w"])


class QuotingTest(Base):
    PATHS = ["/home/user/dev/my project", "/home/user/dev/it's",
             "/home/user/a;b&c|d", "/home/user/$HOME `id` $(id)",
             "/home/user/x\"y*?[z]", "/home/user/tab\tand\nnewline",
             "/home/user/~x", "/home/user/dév"]

    def test_awkward_paths_reach_sandy_intact(self):
        self.fh.add_remote_home("host-a", sandy_scenario={"sequence": [3]})
        env = self.fh.env(LC_ALL="C.UTF-8", LANG="C.UTF-8")
        for path in self.PATHS:
            n = len([r for r in self.fh.log() if r["role"] == "sandy"])
            r = self.run_attach(["--", "host-a", path], env=env)
            self.assertEqual(r.returncode, 3, (path, r.stderr))
            sandy = [x for x in self.fh.log() if x["role"] == "sandy"]
            self.assertEqual(len(sandy), n + 1, path)
            self.assertEqual(sandy[-1]["argv"], ["--attach", "--workspace", path])

    def test_custom_sandy_path_used(self):
        self.fh.add_remote_home("host-a", sandy_rel="opt/sandy",
                                sandy_scenario={"sequence": [3]})
        cfg = self.cfg("[host host-a]\nsandy = ~/opt/sandy\n")
        r = subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", cfg,
             "--", "host-a", "/w"], cwd=str(ROOT), env=self.fh.env(),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertEqual(len([x for x in self.fh.log() if x["role"] == "sandy"]), 1)


class LocalTest(Base):
    def test_local_host_runs_sandy_directly(self):
        self.fh.add_local_sandy(sequence=[3])
        cfg = self.cfg("[host mac]\nlocal = yes\n")
        ws = "/Users/user/dev/my project"
        r = subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", cfg,
             "--", "mac", ws], cwd=str(ROOT), env=self.fh.env(),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 3, r.stderr)
        log = self.fh.log()
        self.assertEqual([x["role"] for x in log], ["sandy"])
        self.assertEqual(log[0]["argv"], ["--attach", "--workspace", ws])

    def test_local_sandy_missing_exits_127(self):
        cfg = self.cfg("[host mac]\nlocal = yes\n")
        r = subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", cfg,
             "--", "mac", "/w"], cwd=str(ROOT), env=self.fh.env(),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 127)
        self.assertEqual(
            r.stderr, "tidepool: mac: sandy not found at %s on this machine\n"
            % (self.fh.home / ".local" / "bin" / "sandy"))


class LaunchTest(Base):
    def test_no_ssh_on_path_exits_127(self):
        empty = self.fh.root / "empty"
        empty.mkdir()
        env = self.fh.env(PATH=str(empty))
        r = self.run_attach(["--placeholder", "--", "host-a", "/w"], env=env)
        self.assertEqual(r.returncode, 127)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "tidepool: host-a: ssh was not found on PATH\n")


class PlaceholderCliTest(Base):
    ARGS = ["--placeholder", "--started-at", "2026-12-01T08:00:00Z",
            "--attached-clients", "2", "--", "host-a", "/home/user/dev/project"]

    def test_placeholder_text_in_local_time(self):
        self.fh.add_remote("host-a", exit=3)
        r = self.run_attach(self.ARGS, stdin="", env=self.fh.env(TZ="EST5"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, render_placeholder(
            "host-a", "/home/user/dev/project", "2026-12-01T08:00:00Z", 2,
            tz=timezone(timedelta(hours=-5))))
        self.assertIn("started    2026-12-01 03:00\n", r.stdout)
        self.assertIn(LEGEND, r.stdout)
        self.assertEqual(self.fh.log(), [])

    def test_enter_connects(self):
        self.fh.add_remote("host-a", sequence=[3])
        r = self.run_attach(self.ARGS, stdin="\n")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.ssh_records()), 1)

    def test_text_then_enter_connects(self):
        self.fh.add_remote("host-a", sequence=[3])
        r = self.run_attach(self.ARGS, stdin="xyz\n")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.ssh_records()), 1)

    def test_eof_leaves(self):
        self.fh.add_remote("host-a", sequence=[3])
        r = self.run_attach(self.ARGS, stdin="")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(self.fh.log(), [])

    def test_text_without_newline_leaves(self):
        self.fh.add_remote("host-a", sequence=[3])
        r = self.run_attach(self.ARGS, stdin="abc")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.fh.log(), [])

    def test_input_after_enter_reaches_session(self):
        self.fh.add_remote("host-a", log_stdin=True, exit=3)
        r = self.run_attach(self.ARGS, stdin="\nTYPED")
        self.assertEqual(r.returncode, 3)
        self.assertEqual([x["stdin"] for x in self.fh.log() if "stdin" in x],
                         ["TYPED"])


class UsageTest(Base):
    def test_started_at_needs_placeholder(self):
        r = self.run_attach(["--started-at", "2026-12-01T08:00:00Z", "host-a", "/w"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("tidepool attach: error:", r.stderr)
        self.assertIn("--placeholder", r.stderr)
        self.assertEqual(self.fh.log(), [])

    def test_clients_needs_placeholder(self):
        r = self.run_attach(["--attached-clients", "1", "host-a", "/w"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("--placeholder", r.stderr)

    def test_bad_started_at_exit_2(self):
        r = self.run_attach(["--placeholder", "--started-at", "yesterday",
                             "host-a", "/w"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("argument --started-at:", r.stderr)

    def test_negative_clients_exit_2(self):
        for bad in ("-1", "x"):
            r = self.run_attach(["--placeholder", "--attached-clients=" + bad,
                                 "host-a", "/w"])
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("argument --attached-clients:", r.stderr)

    def test_unknown_host_exit_2(self):
        path = self.cfg("[host host-a]\n[host host-b]\n")
        r = subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", path,
             "--", "nope", "/w"], cwd=str(ROOT), env=self.fh.env(),
            capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(
            r.stderr, "tidepool: %s: no host nope; configured hosts: host-a, "
            "host-b\n" % path)
        self.assertEqual(self.fh.log(), [])

    def test_missing_config_exit_2(self):
        path = str(self.fh.root / "nope.conf")
        r = self.run_attach(["--config", path, "host-a", "/w"], config=False)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("tidepool: %s: no such file" % path))
        self.assertEqual(self.fh.log(), [])

    def test_relative_workspace_exit_2(self):
        r = self.run_attach(["--", "host-a", "rel/path"])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(
            r.stderr, "tidepool: attach: WORKSPACE must be an absolute path, not "
            "'rel/path'\n")
        self.assertEqual(self.fh.log(), [])


class SignalTest(Base):
    def spawn(self, args, stdin=subprocess.PIPE):
        proc = start(["--config", self.cfg()] + args, self.fh.env(), stdin=stdin)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        self.addCleanup(lambda: proc.stdin and not proc.stdin.closed and proc.stdin.close())
        return proc

    def wait_for(self, predicate, what):
        end = time.time() + 5
        while time.time() < end:
            if predicate():
                return
            time.sleep(0.05)
        self.fail(what)

    def test_ctrl_c_while_waiting_exits_130(self):
        self.fh.add_remote("host-a", sequence=[255, 3])
        proc = self.spawn(["--", "host-a", "/w"])
        line = proc.stderr.readline()
        while "reconnecting in 1 s" not in line:
            self.assertNotEqual(line, "", "no reconnect line")
            line = proc.stderr.readline()
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 130)
        self.assertTrue(err.endswith("tidepool: interrupted\n"), err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(len(self.ssh_records()), 1)

    def test_ctrl_c_during_attempt_waits_for_child(self):
        self.fh.add_remote("host-a", sleep=2, exit=3)
        proc = self.spawn(["--", "host-a", "/w"])
        self.wait_for(lambda: self.ssh_records(), "fake ssh never started")
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 3, err)
        self.assertIn("detached", err)
        self.assertNotIn("interrupted", err)

    def prompt_open(self):
        proc = self.spawn(["--placeholder", "--", "host-a", "/w"])
        for line in iter(proc.stdout.readline, ""):
            if line.startswith("Press Enter"):
                break
        else:
            self.fail("no prompt")
        return proc

    def test_hangup_at_placeholder_leaves(self):
        self.fh.add_remote("host-a", exit=3)
        proc = self.prompt_open()
        proc.send_signal(signal.SIGHUP)
        proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, -signal.SIGHUP)
        self.assertEqual(self.fh.log(), [])

    def test_ctrl_c_at_placeholder_exits_130(self):
        self.fh.add_remote("host-a", exit=3)
        proc = self.prompt_open()
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 130)
        self.assertEqual(err, "tidepool: interrupted\n")
        self.assertEqual(self.fh.log(), [])


if __name__ == "__main__":
    unittest.main()
