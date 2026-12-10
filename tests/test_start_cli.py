"""`tidepool start` end to end: the real CLI, with fake `ssh` and `sandy`
executables from tests/fakes first on PATH and stdin on /dev/null (no terminal).
Config files are real files in a temporary folder.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.fakes import FakeHosts

ROOT = Path(__file__).resolve().parent.parent
TWO = "tests/fixtures/print-state/light-two-sessions.json"
WS = "/home/user/dev/project"


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def start(self, args, config="[host host-a]\n", cfg=True, env=None, stdin=None):
        if config is not None:
            self.fh.write_config(config)
        full = (["--config", str(self.fh.root / "tidepool.conf")] if cfg else []) + args
        return subprocess.run(
            [sys.executable, "-m", "tidepool", "start"] + full, cwd=str(ROOT),
            env=env or self.fh.env(),
            stdin=subprocess.DEVNULL if stdin is None else stdin,
            capture_output=True, timeout=60, text=True)

    def ssh_records(self):
        return [r for r in self.fh.log() if r["role"] == "ssh"]


class CommandTest(Base):
    def test_remote_argv_exact(self):
        self.fh.add_remote("host-a")
        r = self.start(["--no-group", "--", "host-a", WS])
        self.assertEqual(r.returncode, 0, r.stderr)
        (rec,) = self.ssh_records()
        self.assertEqual(rec["argv"], [
            "-t", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "-o", "ConnectTimeout=15", "host-a",
            "~/.local/bin/sandy --start --workspace " + WS])

    def test_trailing_slash_normalised_before_sandy(self):
        self.fh.add_remote("host-a")
        self.start(["--no-group", "--", "host-a", WS + "//"])
        self.assertTrue(self.ssh_records()[0]["argv"][-1].endswith(" " + WS))

    def test_workspace_with_spaces_and_quotes_reaches_sandy_intact(self):
        self.fh.add_remote_home("host-a")
        ws = '/home/user/dev/it\'s a "test"'
        r = self.start(["--no-group", "--", "host-a", ws])
        self.assertEqual(r.returncode, 0, r.stderr)
        (rec,) = [x for x in self.fh.log() if x["role"] == "sandy"]
        self.assertEqual(rec["argv"], ["--start", "--workspace", ws])

    def test_local_argv(self):
        self.fh.add_local_sandy()
        r = self.start(["--no-group", "--", "mac", WS],
                       config="[host mac]\nlocal = yes\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.fh.log()
        self.assertEqual([x["role"] for x in log], ["sandy"])
        self.assertEqual(log[0]["argv"], ["--start", "--workspace", WS])
        self.assertIn("tidepool: mac: starting %s; sandy's output follows" % WS,
                      r.stderr)

    def test_output_not_captured(self):
        self.fh.add_remote("host-a", stdout="out \x1b[1mbold\x1b[0m\n",
                           stderr="err line\n")
        r = self.start(["--no-group", "--", "host-a", WS])
        self.assertEqual(r.stdout, "out \x1b[1mbold\x1b[0m\n")
        self.assertIn("err line\n", r.stderr)
        self.assertEqual(r.stderr.splitlines()[0],
                         "tidepool: host-a: starting %s; sandy's output follows" % WS)
        self.assertEqual(r.stderr.splitlines()[-1],
                         "tidepool: host-a: started %s; the session is ready to "
                         "attach" % WS)


class ExitCodeTest(Base):
    def test_each_code_remote(self):
        from tidepool.start import outcome_message
        from tidepool.hosts import Host
        for code in (0, 1, 6, 7, 8, 9, 255):
            with self.subTest(code=code):
                self.fh.add_remote("host-a", exit=code)
                r = self.start(["--no-group", "--", "host-a", WS])
                self.assertEqual(r.returncode, code)
                self.assertEqual(r.stderr.splitlines()[-1],
                                 outcome_message(Host("host-a"), WS, code))
        self.fh.add_remote("host-a", exit=6)
        r = self.start(["--no-group", "--", "host-a", WS])
        self.assertIn("(exit 6) and left nothing running", r.stderr)

    def test_signal_is_128_plus_n(self):
        self.fh.add_remote("host-a", signal=15)
        r = self.start(["--no-group", "--", "host-a", WS])
        self.assertEqual(r.returncode, 143)
        self.assertIn("tidepool: host-a: ssh was killed by signal 15; anything "
                      "already started on host-a keeps running", r.stderr)

    def test_remote_127_names_sandy_path(self):
        self.fh.add_remote("host-a", exit=127)
        r = self.start(["--no-group", "--", "host-a", WS],
                       config="[host host-a]\nsandy = /opt/x/sandy\n")
        self.assertEqual(r.returncode, 127)
        self.assertIn("is sandy at /opt/x/sandy on host-a? (set sandy = PATH in "
                      "[host host-a])", r.stderr)

    def test_ssh_not_found_127(self):
        env = self.fh.env(PATH="/nonexistent")
        r = self.start(["--no-group", "--", "host-a", WS], env=env)
        self.assertEqual(r.returncode, 127)
        self.assertIn("ssh was not found on PATH", r.stderr)
        self.assertEqual(self.fh.log(), [])

    def test_local_sandy_missing_127(self):
        r = self.start(["--no-group", "--", "mac", WS],
                       config="[host mac]\nlocal = yes\n")
        self.assertEqual(r.returncode, 127)
        self.assertIn("sandy not found at", r.stderr)


class NoTerminalTest(Base):
    def assert_refused(self, args):
        self.fh.add_remote("host-a")
        r = self.start(args)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertEqual(
            r.stderr,
            "tidepool: start: HOST and WORKSPACE are needed when there is no "
            "terminal to ask on\n")
        self.assertEqual(self.fh.log(), [])

    def test_missing_host(self):
        self.assert_refused([])

    def test_missing_workspace(self):
        self.assert_refused(["host-a"])

    def test_group_defaults_to_rules(self):
        self.fh.add_remote("host-a")
        cfg = "[host host-a]\n[group g]\nmatch = project\n"
        r = self.start(["host-a", WS], config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr.splitlines()[-1],
                         "tidepool: the match rules put %s in group g" % WS)
        self.assertEqual((self.fh.root / "tidepool.conf").read_text(), cfg)


class UsageTest(Base):
    def test_unknown_group(self):
        self.fh.add_remote("host-a")
        cfg = "[host host-a]\n[group a]\n[group b/c]\n"
        r = self.start(["--group", "zzz", "--", "host-a", WS], config=cfg)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(
            r.stderr, "tidepool: %s: no group zzz; configured groups: a, b/c\n"
            % (self.fh.root / "tidepool.conf"))
        self.assertEqual(self.fh.log(), [])
        r = self.start(["--group", "zzz", "--", "host-a", WS])
        self.assertIn("configured groups: none", r.stderr)

    def test_unknown_host(self):
        r = self.start(["--", "host-z", WS])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(
            r.stderr, "tidepool: %s: no host host-z; configured hosts: host-a\n"
            % (self.fh.root / "tidepool.conf"))
        self.assertEqual(self.fh.log(), [])

    def test_bad_workspace(self):
        for ws, why in (("rel/x", "not an absolute path: it must start with /"),
                        ("/a/../b", "the path has a . or .. part; give it without them"),
                        ("", "a workspace is needed")):
            with self.subTest(ws=ws):
                r = self.start(["--", "host-a", ws])
                self.assertEqual(r.returncode, 2)
                self.assertEqual(
                    r.stderr, "tidepool: start: WORKSPACE %r: %s\n" % (ws, why))
                self.assertEqual(self.fh.log(), [])

    def test_group_with_no_group_is_argparse_error(self):
        r = self.start(["--group", "g", "--no-group", "--", "host-a", WS])
        self.assertEqual(r.returncode, 2)
        self.assertIn("not allowed with argument", r.stderr)
        self.assertEqual(self.fh.log(), [])

    def test_bad_config(self):
        r = self.start(["--", "host-a", WS], config="nonsense\n")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.fh.log(), [])


class GroupTest(Base):
    CFG = "[host host-a]\n[group first]\nmatch = beta\n[group chosen]\n"

    def conf(self):
        return self.fh.root / "tidepool.conf"

    def test_group_added_after_success(self):
        self.fh.add_remote("host-a")
        r = self.start(["--group", "chosen", "--", "host-a", WS], config=self.CFG)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.conf().read_text(),
                         self.CFG.replace("[group chosen]\n",
                                          "[group chosen]\nmatch = %s\n" % WS))
        self.assertEqual(
            r.stderr.splitlines()[-1],
            "tidepool: added %s to the match of [group chosen] in %s" % (WS, self.conf()))

    def test_failed_start_writes_nothing(self):
        self.fh.add_remote("host-a", exit=6)
        path = self.fh.write_config(self.CFG)
        before = os.stat(path)
        r = self.start(["--group", "chosen", "--", "host-a", WS], config=None)
        self.assertEqual(r.returncode, 6)
        after = os.stat(path)
        self.assertEqual(self.conf().read_text(), self.CFG)
        self.assertEqual((before.st_ino, before.st_mtime_ns),
                         (after.st_ino, after.st_mtime_ns))
        self.assertNotIn("group", r.stderr.splitlines()[-1])

    def test_earlier_group_refused_before_start(self):
        self.fh.add_remote("host-a")
        r = self.start(["--group", "chosen", "--", "host-a", "/home/user/dev/beta"],
                       config=self.CFG)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.ssh_records(), [])
        self.assertEqual(self.conf().read_text(), self.CFG)
        self.assertIn("group first comes before group chosen", r.stderr)
        self.assertEqual(r.stderr.splitlines()[-1], "tidepool: start: nothing was started")

    def test_glob_refused_before_start(self):
        self.fh.add_remote("host-a")
        r = self.start(["--group", "chosen", "--", "host-a", "/home/user/a*b"],
                       config=self.CFG)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.ssh_records(), [])
        self.assertIn("contains * ? or [", r.stderr)

    def test_already_matches_writes_nothing(self):
        self.fh.add_remote("host-a")
        r = self.start(["--group", "first", "--", "host-a", "/home/user/dev/beta"],
                       config=self.CFG)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.conf().read_text(), self.CFG)
        self.assertEqual(
            r.stderr.splitlines()[-1],
            "tidepool: /home/user/dev/beta is already in group first; %s not changed"
            % self.conf())

    def test_config_changed_during_start(self):
        conf = self.fh.root / "tidepool.conf"
        changed = "[host host-a]\n[group claim]\nmatch = project\n[group chosen]\n"
        self.fh.add_remote("host-a", write_file={"path": str(conf), "text": changed})
        r = self.start(["--group", "chosen", "--", "host-a", WS], config=self.CFG)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(conf.read_text(), changed)
        self.assertIn("group claim comes before group chosen in %s" % conf,
                      r.stderr.splitlines()[-1])

    def test_config_group_removed_during_start(self):
        conf = self.fh.root / "tidepool.conf"
        self.fh.add_remote("host-a", write_file={"path": str(conf),
                                                 "text": "[host host-a]\n"})
        r = self.start(["--group", "chosen", "--", "host-a", WS], config=self.CFG)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr.splitlines()[-1],
                         "tidepool: %s has no group chosen now; not changed" % conf)

    def test_no_group_prints_rules_line(self):
        self.fh.add_remote("host-a")
        r = self.start(["--no-group", "--", "host-a", "/home/user/dev/beta"],
                       config=self.CFG)
        self.assertEqual(
            r.stderr.splitlines()[-1],
            "tidepool: no group chosen; the match rules put /home/user/dev/beta in "
            "group first")
        self.assertEqual(self.conf().read_text(), self.CFG)

    def test_list_after_start_shows_group(self):
        cfg = self.CFG
        self.fh.add_remote("host-a", stdout_file=TWO)
        r = self.start(["--group", "chosen", "--", "host-a", "/home/user/dev/alpha/"],
                       config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        listed = subprocess.run(
            [sys.executable, "-m", "tidepool", "list", "--json", "--config",
             str(self.conf())],
            cwd=str(ROOT), env=self.fh.env(), capture_output=True, text=True,
            timeout=60)
        doc = json.loads(listed.stdout)
        got = {s["workspace_path"]: s["group"] for s in doc["sessions"]}
        self.assertEqual(got["/home/user/dev/alpha"], ["chosen"])
        self.assertEqual(got["/home/user/dev/beta"], ["first"])


if __name__ == "__main__":
    unittest.main()
