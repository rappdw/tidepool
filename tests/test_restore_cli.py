"""`tidepool restore` end to end: the real CLI, with fake `ssh`, `sandy` and
`osascript` executables (tests/fakes) first on PATH and stdin on /dev/null (no
terminal). Every test installs the fake `osascript`, so that no test on a Mac
can reach the real one.
"""

import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tidepool.iterm_refresh import ask_argv

from tests.fakes import FakeHosts, fixture_file

ROOT = Path(__file__).resolve().parent.parent
SSH_PROBE = ["-n", "-T", "-o", "BatchMode=yes"]
SSH_RUN = SSH_PROBE + ["-o", "ConnectTimeout=15",
                       "-o", "ServerAliveInterval=15",
                       "-o", "ServerAliveCountMax=3"]
SANDY = "~/.local/bin/sandy"
CONF = "[host host-a]\n[host host-b]\n"


def answer(args, path=None, exit=0, **extra):
    route = dict(extra, args=args, exit=exit)
    if path:
        route["stdout_file"] = fixture_file(path)
    return route


def routes(schema="restart/schema-2.16.json", plan="plan-two.json",
           run="run-two.json", plan_exit=0, run_exit=0, plan_extra=None,
           run_extra=None):
    return [
        answer(["--print-schema"], schema),
        answer(["--restore-sessions", "--dry-run"], "restore/" + plan,
               plan_exit, **(plan_extra or {})),
        answer(["--restore-sessions", "--yes"],
               None if run is None else "restore/" + run, run_exit,
               **(run_extra or {})),
        answer(["--print-state"], "restart/state-host-a.json"),
    ]


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_osascript()

    def host(self, alias, **kw):
        self.fh.add_remote(alias, routes=routes(**kw))

    def argv(self, args, config=CONF):
        conf = self.fh.write_config(config)
        return [sys.executable, "-m", "tidepool", "restore",
                "--config", conf] + args

    def run_restore(self, args, config=CONF):
        return subprocess.run(
            self.argv(args, config), cwd=str(ROOT), env=self.fh.env(TZ="UTC"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=60)

    def calls(self, flag=None, alias=None):
        """The logged ssh calls, as (alias, sandy arguments, record)."""
        out = []
        for r in self.fh.log():
            if r["role"] != "ssh":
                continue
            args = r["argv"][-1].split(" ")[1:]
            if flag in (None, " ".join(args[:2])) and alias in (None, r["alias"]):
                out.append((r["alias"], args, r))
        return out

    def runs(self, alias=None):
        return self.calls("--restore-sessions --yes", alias)

    def asked(self):
        return [r for r in self.fh.log() if r["role"] == "osascript"]

    def interval(self, record):
        """(t0, t1) of one routed call: its end record follows it."""
        log = self.fh.log()
        end = next(r for r in log[log.index(record) + 1:]
                   if r["role"] == record["role"] + "-end"
                   and r["alias"] == record["alias"]
                   and r["route"] == record["route"])
        return record["t0"], end["t1"]


class UsageTest(Base):
    def setUp(self):
        super().setUp()
        self.host("host-a")
        self.host("host-b")

    def refused(self, args):
        p = self.run_restore(args)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertEqual(p.stdout, "")
        self.assertEqual(self.fh.log(), [])
        return p.stderr

    def test_no_selector_runs_nothing(self):
        err = self.refused(["--yes"])
        for part in ("tidepool: restore: say which hosts", "--all", "--host H"):
            self.assertIn(part, err)

    def test_host_name_refused(self):
        err = self.refused(["--yes", "host-a:web"])
        self.assertIn("whole hosts", err)
        self.assertIn("--host host-a", err)

    def test_host_name_with_host_refused(self):
        err = self.refused(["--host", "host-b", "host-a:web", "--yes"])
        self.assertIn("whole hosts", err)
        self.assertIn("--host host-a", err)

    def test_unknown_host(self):
        self.assertIn("no host nope; configured hosts: host-a, host-b",
                      self.refused(["--yes", "--host", "nope"]))

    def test_all_exclusive(self):
        self.assertIn("--all cannot be combined",
                      self.refused(["--yes", "--all", "--host", "host-a"]))

    def test_no_terminal_without_yes(self):
        err = self.refused(["--host", "host-a"])
        self.assertIn("pass --yes", err)

    def test_help(self):
        p = self.run_restore(["--help"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("usage: tidepool restore [--config PATH] [--yes] [--all] "
                      "[--host H]...", p.stdout)
        self.assertNotIn("names", p.stdout.split("options:")[0])
        self.assertNotIn("HOST:NAME", p.stdout)


class RunTest(Base):
    def test_yes_without_terminal_runs(self):
        self.host("host-a")
        p = self.run_restore(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        self.assertIn("Restoring 2 sessions (--yes).\n"
                      "host-a: restoring 2 sessions...\n", p.stdout)
        self.assertIn("Restore finished: 2 restored, 0 taken over, 0 already "
                      "running, 0 skipped, 0 failed.\n"
                      "Asked iTerm2 to refresh the tidepool window;", p.stdout)
        self.assertNotIn("did not report", p.stdout)

    def test_plan_printed_before_question(self):
        self.host("host-a", plan="plan-mixed.json", run="run-mixed.json",
                  plan_exit=1, run_exit=1)
        out = self.run_restore(["--yes", "--host", "host-a"]).stdout
        self.assertTrue(out.startswith("Restore plan "), out)
        for part in ("take over: api-5e6f7a8b", "skip: old-3a4b5c6d",
                     "failed: the record (unreadable record line 3)",
                     "Approvals are never answered"):
            self.assertLess(out.index(part), out.index("restoring 2 sessions..."))

    def test_report_lines(self):
        self.host("host-a", plan="plan-mixed.json", run="run-mixed.json",
                  plan_exit=1, run_exit=1)
        p = self.run_restore(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(
            "host-a: web-1a2b3c4d: restored (restored)\n"
            "host-a: api-5e6f7a8b: taken over (taken over)\n"
            "host-a: docs-2c3d4e5f: already running (already running)\n"
            "host-a: old-3a4b5c6d: skipped (workspace missing)\n"
            "Restore finished: 1 restored, 1 taken over, 1 already running, "
            "1 skipped, 1 failed.\n", p.stdout)
        self.assertNotIn("did not report", p.stdout)

    def test_plan_argv_exact(self):
        self.host("host-a")
        self.run_restore(["--yes", "--host", "host-a"])
        ((_, _, record),) = self.calls("--restore-sessions --dry-run")
        self.assertEqual(
            record["argv"], SSH_PROBE + [
                "host-a", SANDY + " --restore-sessions --dry-run --json"])

    def test_run_argv_exact(self):
        self.host("host-a")
        self.run_restore(["--yes", "--host", "host-a"])
        ((_, _, record),) = self.runs()
        self.assertEqual(
            record["argv"], SSH_RUN + [
                "host-a", SANDY + " --restore-sessions --yes --json"])

    def test_local_host_runs_sandy_directly(self):
        self.fh.add_local_sandy(routes=routes())
        p = self.run_restore(["--yes", "--host", "mac"],
                             "[host mac]\nlocal = yes\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(
            [r["argv"] for r in self.fh.log() if r["role"] == "sandy"],
            [["--print-schema"],
             ["--restore-sessions", "--dry-run", "--json"],
             ["--restore-sessions", "--yes", "--json"]])
        self.assertIn("mac: web-1a2b3c4d: restored (restored)\n", p.stdout)

    def test_unsupported_host_skipped_others_go_on(self):
        self.host("host-a", schema="restore/schema-no-yes.json")
        self.host("host-b")
        p = self.run_restore(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("host-a: skipped: does not support restore: sandy's "
                      "--restore-sessions does not accept --yes\n", p.stdout)
        self.assertEqual([c[1] for c in self.calls(alias="host-a")],
                         [["--print-schema"]])
        self.assertIn("host-b: web-1a2b3c4d: restored (restored)\n", p.stdout)

    def test_unknown_plan_value_host_not_run(self):
        self.host("host-a", plan="plan-unknown.json")
        self.host("host-b")
        p = self.run_restore(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('failed (unknown plan "migrate")', p.stdout)
        self.assertEqual(self.runs("host-a"), [])
        self.assertEqual(len(self.runs("host-b")), 1)

    def test_hosts_run_in_parallel(self):
        for alias in ("host-a", "host-b"):
            self.host(alias, run_extra={"sleep": 0.5})
        p = self.run_restore(["--yes", "--all"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        times = [self.interval(r) for _, _, r in self.runs()]
        self.assertEqual(len(times), 2)
        self.assertLess(max(t0 for t0, _ in times),
                        min(t1 for _, t1 in times))

    def test_one_host_fails_other_restored(self):
        self.host("host-a", run=None, run_exit=255,
                  run_extra={"stderr": "Connection reset by peer\n"})
        self.host("host-b")
        p = self.run_restore(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("host-a: ssh could not reach the host (exit 255): "
                      "Connection reset by peer; sessions may have been "
                      "restored or taken over: check tidepool list\n", p.stdout)
        self.assertIn("host-b: web-1a2b3c4d: restored (restored)\n", p.stdout)
        self.assertIn("1 host did not report; see above.\n", p.stdout)
        self.assertEqual(len(self.asked()), 1)

    def test_refused_host_others_go_on(self):
        self.host("host-a", run=None, run_exit=1,
                  run_extra={"stderr": "Docker is not reachable\n"})
        self.host("host-b")
        p = self.run_restore(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("host-a: sandy refused the restore (exit 1), nothing was "
                      "started or stopped: Docker is not reachable\n", p.stdout)
        self.assertIn("host-b: api-5e6f7a8b: restored (restored)\n", p.stdout)

    def test_nothing_to_do_not_run(self):
        self.host("host-a", plan="plan-empty.json")
        self.host("host-b", plan="plan-already.json")
        self.host("host-c")
        p = self.run_restore(["--yes", "--all"],
                             CONF + "[host host-c]\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual([a for a, _, _ in self.runs()], ["host-c"])
        self.assertIn("host-a: nothing to restore\n", p.stdout)
        self.assertIn("host-b: nothing to restore:\n", p.stdout)

    def test_all_nothing_to_do(self):
        self.host("host-a", plan="plan-empty.json")
        p = self.run_restore(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(p.stdout.endswith(
            "host-a: nothing to restore\nNothing to restore.\n"), p.stdout)
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.asked(), [])

    def test_skip_only_exit_1(self):
        self.host("host-a", plan="plan-skip-only.json")
        p = self.run_restore(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("Nothing to restore.\n", p.stdout)
        self.assertEqual(self.runs(), [])

    def test_refresh_once_after_all_hosts(self):
        self.host("host-a", run_extra={"sleep": 0.3})
        self.host("host-b", run_extra={"sleep": 0.8})
        p = self.run_restore(["--yes", "--all"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        (asked,) = self.asked()
        ends = [self.interval(r)[1] for _, _, r in self.runs()]
        self.assertEqual(len(ends), 2)
        self.assertGreaterEqual(asked["t0"], max(ends))
        self.assertEqual(asked["argv"], ask_argv("osascript")[1:])
        self.assertEqual(self.calls("--print-state light"), [])


class FallbackTest(Base):
    def setUp(self):
        super().setUp()
        self.host("host-a")

    def fallback(self):
        p = self.run_restore(["--yes", "--host", "host-a"],
                             "[host host-a]\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # tidepool iterm ran after the restore, and wrote the profiles
        log = self.fh.log()
        ((_, _, state),) = self.calls("--print-state light")
        ((_, _, run),) = self.runs()
        self.assertGreater(log.index(state), log.index(run))
        profiles = (self.fh.home / "Library" / "Application Support"
                    / "iTerm2" / "DynamicProfiles" / "tidepool.json")
        titles = [p["Custom Tab Title"] for p in
                  json.loads(profiles.read_text())["Profiles"]]
        self.assertEqual(len(titles), 2, titles)
        self.assertTrue(all(t.startswith("host-a:") for t in titles), titles)
        self.assertIn("wrote ", p.stdout)
        return p

    def test_fallback_when_not_running(self):
        self.fh.add_osascript(stdout="not running\n")
        err = self.fallback().stderr
        self.assertIn("tidepool: restore: iTerm2 is not running; updating the "
                      "profiles with tidepool iterm instead\n", err)
        self.assertIn("tidepool: restore: open iTerm2 and press the refresh key "
                      "to open tabs for the restored sessions\n", err)

    def test_fallback_when_osascript_fails(self):
        self.fh.add_osascript(stdout="", exit=1)
        err = self.fallback().stderr
        self.assertIn("could not ask iTerm2 to refresh (osascript exited with "
                      "status 1: (no error output)); running tidepool iterm "
                      "instead\n", err)
        self.assertIn("tidepool: restore: press the refresh key to open tabs "
                      "for the restored sessions\n", err)


class InterruptTest(Base):
    def start(self, args):
        proc = subprocess.Popen(
            self.argv(args, "[host host-a]\n"), cwd=str(ROOT),
            env=self.fh.env(TZ="UTC"), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True)

        def cleanup():
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            proc.wait()
            for pipe in (proc.stdout, proc.stderr):
                pipe.close()

        self.addCleanup(cleanup)
        return proc

    def wait_for(self, what, ready, timeout=15):
        end = time.time() + timeout
        while not ready():
            self.assertLess(time.time(), end, "timed out waiting for " + what)
            time.sleep(0.05)

    def test_ctrl_c_while_planning(self):
        self.host("host-a", plan_extra={"sleep": 30})
        proc = self.start(["--yes", "--host", "host-a"])
        self.wait_for("the dry run",
                      lambda: self.calls("--restore-sessions --dry-run"))
        os.kill(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 130, out + err)
        self.assertEqual(out, "")
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.asked(), [])

    def test_ctrl_c_waits_then_stops(self):
        self.host("host-a", run_extra={"sleep": 2})
        proc = self.start(["--yes", "--host", "host-a"])
        self.wait_for("the run", self.runs)
        os.kill(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 130, out + err)
        self.assertIn("interrupted; waiting for the restore running", err)
        self.assertIn("the tidepool window was not refreshed", err)
        self.assertIn("host-a: web-1a2b3c4d: restored (restored)\n", out)
        self.assertEqual(self.asked(), [])

    def test_second_ctrl_c_kills(self):
        self.host("host-a", run_extra={"sleep": 30})
        proc = self.start(["--yes", "--host", "host-a"])
        self.wait_for("the run", self.runs)
        os.kill(proc.pid, signal.SIGINT)
        first = proc.stderr.readline()  # the first is acted on before the second
        self.assertIn("interrupted; waiting", first)
        os.kill(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 130, out + err)
        self.assertIn("stopped waiting", err)
        self.assertIn("host-a: ssh was killed by signal 9; sessions may have "
                      "been restored or taken over: check tidepool list\n", out)
        pid = self.runs()[0][2]["pid"]
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertEqual(self.asked(), [])


if __name__ == "__main__":
    unittest.main()
