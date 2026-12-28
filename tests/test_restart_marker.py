"""`tidepool restart` writing and removing the tabs' markers (step 21): the real
CLI with fake hosts, `run_restart` in-process, and `never_stopped`."""

import io
import json
import os
import unittest
from datetime import datetime, timezone

from tidepool.config import load_config
from tidepool.gather import Outcome
from tidepool.hosts import Host
from tidepool.restart import never_stopped, run_restart
from tidepool.restartmark import marker_folder, marker_path
from tidepool.sandycmd import parse_selection
from tidepool.utctime import format_utc, parse_utc

from tests import test_restart_cli as cli
from tests.fakes import FakeHosts

WEB, API = cli.WEB, cli.API


class MarkerCliTest(cli.Base):
    def path(self, workspace, alias="host-a"):
        return marker_path(self.fh.env(), alias, workspace)

    def left(self):
        folder = marker_folder(self.fh.env())
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def names(self, *workspaces):
        return sorted(os.path.basename(self.path(w)) for w in workspaces)

    def restart(self, *restarts, args=("--yes", "--host", "host-a"), **kw):
        self.host("host-a", restarts=list(restarts), **kw)
        return self.run_restart(list(args))

    def test_marker_exists_when_restart_runs(self):
        folder = marker_folder(self.fh.env())
        p = self.restart(cli.restart_route(WEB, log_dir=folder),
                         cli.restart_route(API, log_dir=folder))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        seen = []
        routes = {}
        for r in self.fh.log():
            if "log_dir" in r:
                seen.append(sorted(r["files"]))
            elif r["role"] == "ssh" and "--restart" in r["argv"][-1]:
                routes[len(seen)] = WEB if WEB in r["argv"][-1] else API
        # api is restarted first: web's marker is not written yet
        self.assertEqual([routes[0], routes[1]], [API, WEB])
        self.assertEqual(seen, [self.names(API), self.names(API, WEB)])

    def test_marker_content(self):
        before = parse_utc(format_utc(datetime.now(timezone.utc)))
        p = self.restart(cli.restart_route(WEB), args=("--yes", "host-a:web"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        after = datetime.now(timezone.utc)
        with open(self.path(WEB), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("\n"), 1)
        got = json.loads(text)
        written, expires = got.pop("written_at"), got.pop("expires_at")
        self.assertEqual(got, {"marker_version": 1, "host": "host-a",
                               "workspace": WEB, "sandbox": "web-1a2b3c4d"})
        self.assertTrue(written.endswith("Z") and expires.endswith("Z"))
        self.assertTrue(before <= parse_utc(written) <= after)
        self.assertEqual(
            (parse_utc(expires) - parse_utc(written)).total_seconds(), 600)

    def test_removed_after_refused_and_no_session(self):
        p = self.restart(
            cli.restart_route(WEB, "restart-refused.json", 1),
            cli.restart_route(API, "restart-no-session.json", 1))
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.left(), [])
        self.assertEqual(p.stderr, "")

    def test_kept_after_restarted_and_failed(self):
        p = self.restart(cli.restart_route(WEB),
                         cli.restart_route(API, "restart-failed.json", 7))
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.left(), self.names(API, WEB))

    def test_refused_before_start_removes(self):
        p = self.restart(
            cli.answer(["--restart", "--workspace", WEB], exit=1),
            args=("--yes", "host-a:web"))
        self.assertIn("nothing was stopped", p.stdout)
        self.assertEqual(self.left(), [])

    def test_transport_failure_keeps(self):
        p = self.restart(
            cli.answer(["--restart", "--workspace", WEB], exit=255),
            args=("--yes", "host-a:web"))
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.left(), self.names(WEB))

    def test_no_marker_when_build_fails(self):
        p = self.restart(cli.restart_route(WEB), cli.restart_route(API),
                         build="build-failed.json", build_exit=1)
        self.assertIn("the build on host-a failed", p.stdout)
        self.assertEqual(self.left(), [])

    def test_no_marker_when_nothing_to_restart(self):
        p = self.restart(state="state-empty.json")
        self.assertIn("Nothing to restart.", p.stdout)
        self.assertEqual(self.left(), [])

    def test_only_the_marker_folder_is_written(self):
        self.host("host-a")
        self.host("host-b", state="state-host-b.json",
                  restarts=[cli.restart_route(WEB)])
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        folder = marker_folder(self.fh.env())
        files = [os.path.join(top, name)
                 for top, _, names in os.walk(str(self.fh.home))
                 for name in names]
        self.assertEqual(len(files), 3)
        self.assertEqual({os.path.dirname(f) for f in files}, {folder})
        self.assertFalse((self.fh.home / ".sandy").exists())

    def test_marker_write_failure_warns(self):
        state = os.path.dirname(marker_folder(self.fh.env()))
        os.makedirs(os.path.dirname(state))
        with open(state, "w") as f:
            f.write("in the way")
        p = self.restart(cli.restart_route(WEB), args=("--yes", "host-a:web"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(len(self.calls("--restart")), 1)
        self.assertIn("tidepool: restart: host-a:web: could not leave a note for "
                      "its tab (", p.stderr)
        self.assertTrue(p.stderr.endswith(
            '); an open tab shows "Session ended" instead of reattaching by '
            "itself\n"), p.stderr)
        self.assertIn("host-a:web: restarted\n", p.stdout)


class DeclinedTest(unittest.TestCase):
    def test_no_marker_when_declined(self):
        fh = FakeHosts()
        self.addCleanup(fh.__exit__, None, None, None)
        fh.add_remote("host-a", routes=cli.routes())
        config = load_config(fh.write_config("[host host-a]\n"))
        out = io.StringIO()
        rc = run_restart(
            config,
            parse_selection(config, True, [], [], command="restart"),
            yes=False, readline=lambda: "n", out=out, err=io.StringIO(),
            env=fh.env())
        self.assertEqual(rc, 0)
        self.assertIn("Nothing was restarted.", out.getvalue())
        self.assertFalse(os.path.exists(marker_folder(fh.env())))


class NeverStoppedTest(unittest.TestCase):
    def outcome(self, fixture=None, code=0, **kw):
        stdout = b""
        if fixture:
            with open(cli.ROOT / cli.F(fixture), "rb") as f:
                stdout = f.read()
        return Outcome(code, stdout, b"", executable="/usr/bin/ssh", **kw)

    def test_table(self):
        local = Host("host-a", local=True)
        cases = [
            ("refused", self.outcome("restart-refused.json", 1), True),
            ("no_session", self.outcome("restart-no-session.json", 1), True),
            ("restarted", self.outcome("restart-restarted.json"), False),
            ("failed", self.outcome("restart-failed.json", 7), False),
            ("unknown result", self.outcome("restart-unknown.json", 1), False),
            ("two results", self.outcome("restart-two.json", 1), False),
            ("unreadable", Outcome(1, b"banner", b""), False),
            ("no document, exit 1", self.outcome(code=1), True),
            ("no document, exit 2", self.outcome(code=2), False),
            ("ssh 255", self.outcome(code=255), False),
            ("ssh 127", self.outcome(code=127), False),
            ("signal", self.outcome(code=-9), False),
            ("timed out", self.outcome(code=None, timed_out=True), False),
            ("not launched",
             self.outcome(code=None, launch_error=FileNotFoundError("ssh")), False),
        ]
        for label, outcome, want in cases:
            with self.subTest(label):
                self.assertIs(never_stopped(Host("host-a"), outcome), want)
        self.assertTrue(never_stopped(local, self.outcome(code=1)))


if __name__ == "__main__":
    unittest.main()
