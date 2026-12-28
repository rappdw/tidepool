"""`tidepool restart` end to end: the real CLI, with fake `ssh` and `sandy`
executables (tests/fakes) first on PATH and stdin on /dev/null (no terminal).
"""

import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tests.fakes import FakeHosts, fixture_file

ROOT = Path(__file__).resolve().parent.parent
WEB = "/home/user/dev/web"
API = "/home/user/dev/api"
SSH_OPTIONS = ["-n", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
               "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3"]


def F(name):
    return fixture_file("restart/" + name)


def answer(args, name=None, exit=0, **extra):
    route = dict(extra, args=args, exit=exit)
    if name:
        route["stdout_file"] = F(name)
    return route


def restart_route(workspace, name="restart-restarted.json", exit=0, **extra):
    return answer(["--restart", "--workspace", workspace], name, exit, **extra)


def routes(schema="schema-2.16.json", state="state-host-a.json",
           build="build-ok.json", build_exit=0, restarts=None):
    if restarts is None:
        restarts = [restart_route(WEB), restart_route(API)]
    return [answer(["--print-schema"], schema),
            answer(["--print-state"], state),
            answer(["--update-sessions"], build, build_exit)] + list(restarts)


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def host(self, alias, **kw):
        self.fh.add_remote(alias, routes=routes(**kw))

    def argv(self, args, config):
        conf = self.fh.write_config(config)
        return [sys.executable, "-m", "tidepool", "restart", "--config", conf] + args

    def run_restart(self, args, config="[host host-a]\n[host host-b]\n"):
        return subprocess.run(
            self.argv(args, config), cwd=str(ROOT), env=self.fh.env(TZ="UTC"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def calls(self, flag=None, alias=None):
        """The logged sandy calls, as (alias, sandy arguments, record)."""
        out = []
        for r in self.fh.log():
            if r["role"] == "ssh":
                args = r["argv"][-1].split(" ")[1:]
            elif r["role"] == "sandy":
                args = r["argv"]
            else:
                continue
            if flag in (None, args[0]) and alias in (None, r["alias"]):
                out.append((r["alias"], args, r))
        return out

    def interval(self, record):
        """(t0, t1) of one routed call: its end record follows it."""
        log = self.fh.log()
        end = next(r for r in log[log.index(record) + 1:]
                   if r["role"] == record["role"] + "-end"
                   and r["alias"] == record["alias"]
                   and r["route"] == record["route"])
        return record["t0"], end["t1"]


class UsageTest(Base):
    def refused(self, args):
        p = self.run_restart(args)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertEqual(p.stdout, "")
        return p.stderr

    def test_no_selector_contacts_nobody(self):
        self.host("host-a")
        err = self.refused(["--yes"])
        for part in ("--all", "--host H", "HOST:NAME"):
            self.assertIn(part, err)
        self.assertEqual(self.fh.log(), [])

    def test_unknown_host_option(self):
        self.assertIn("no host nope; configured hosts: host-a, host-b",
                      self.refused(["--yes", "--host", "nope"]))
        self.assertEqual(self.fh.log(), [])

    def test_unknown_host_in_name(self):
        self.assertIn("no host nope;", self.refused(["--yes", "nope:web"]))
        self.assertEqual(self.fh.log(), [])

    def test_no_terminal_without_yes(self):
        self.host("host-a")
        err = self.refused(["--host", "host-a"])
        self.assertIn("pass --yes", err)
        self.assertEqual(self.fh.log(), [])

    def test_unknown_name_runs_nothing(self):
        self.host("host-a")
        err = self.refused(["--yes", "host-a:web", "host-a:nothing"])
        self.assertIn("host-a has no running session named nothing", err)
        self.assertIn("api (api-5e6f7a8b), web (web-1a2b3c4d)", err)
        self.assertEqual([c[1][0] for c in self.calls()],
                         ["--print-schema", "--print-state"])


class RunTest(Base):
    def test_yes_without_terminal_runs(self):
        self.host("host-a")
        p = self.run_restart(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        self.assertIn("Restarting 2 sessions (--yes).\n"
                      "host-a: building images...\n"
                      "host-a: build: sandy-base current (up to date);", p.stdout)
        self.assertTrue(p.stdout.endswith(
            "host-a:api: restarting...\nhost-a:api: restarted\n"
            "host-a:web: restarting...\nhost-a:web: restarted\n"
            "Restarted 2 of 2 sessions.\n"), p.stdout)

    def test_plan_printed_before_anything_runs(self):
        self.host("host-a")
        out = self.run_restart(["--yes", "--host", "host-a"]).stdout
        self.assertTrue(out.startswith("Restart plan:\n"), out)
        self.assertLess(out.index("activity unknown"), out.index("building images"))
        self.assertLess(out.index("unsaved buffers"), out.index("building images"))

    def test_name_by_title_restarts_that_session(self):
        self.host("host-a")
        p = self.run_restart(["--yes", "host-a:web"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ((_, args, _),) = self.calls("--restart")
        self.assertEqual(args, ["--restart", "--workspace", WEB, "--json"])
        self.assertIn("Restarted 1 of 1 sessions.", p.stdout)

    def test_same_slug_two_hosts(self):
        other = "/home/user/dev/web"
        self.host("host-a")
        self.host("host-b", state="state-host-b.json",
                  restarts=[restart_route(other)])
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(
            sorted((a, args[2]) for a, args, _ in self.calls("--restart")),
            [("host-a", API), ("host-a", WEB), ("host-b", other)])
        self.assertIn("host-b:web: restarted\n", p.stdout)
        self.assertIn("host-a:web: restarted\n", p.stdout)

    def test_unsupported_host_skipped_others_go_on(self):
        self.host("host-a", schema="schema-no-json.json")
        self.host("host-b", state="state-host-b.json")
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("host-a: skipped: does not support restart: sandy's "
                      "--update-sessions does not accept --json\n", p.stdout)
        self.assertEqual([c[1][0] for c in self.calls(alias="host-a")],
                         ["--print-schema"])
        self.assertIn("host-b:web: restarted\n", p.stdout)

    def test_unreachable_host(self):
        self.host("host-b", state="state-host-b.json")
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("host-a: skipped: did not answer: unreachable:", p.stdout)
        self.assertIn("Restarted 1 of 1 sessions.", p.stdout)

    def test_nothing_to_restart(self):
        self.host("host-a", state="state-empty.json")
        p = self.run_restart(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout, "Restart plan:\nhost-a: no sessions to "
                         "restart\nNothing to restart.\n")
        self.assertEqual(self.calls("--update-sessions"), [])

    def test_build_once_before_restarts(self):
        self.host("host-a")
        self.run_restart(["--yes", "--host", "host-a"])
        ((_, args, build),) = self.calls("--update-sessions")
        self.assertEqual(args, ["--update-sessions", "--dry-run", "--json"])
        restarts = self.calls("--restart")
        self.assertEqual(len(restarts), 2)
        self.assertLessEqual(self.interval(build)[1], restarts[0][2]["t0"])

    def test_build_failed_skips_host(self):
        self.host("host-a", build="build-failed.json", build_exit=1)
        self.host("host-b", state="state-host-b.json")
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("host-a: build failed, so no session on host-a is "
                      "restarted: sandy-codex: build failed (docker build exit "
                      "17)", p.stdout)
        self.assertIn("host-a:web: not restarted: the build on host-a failed",
                      p.stdout)
        self.assertEqual({a for a, _, _ in self.calls("--restart")}, {"host-b"})
        self.assertIn("Restarted 1 of 3 sessions.", p.stdout)

    def test_build_ok_mixed_goes_on(self):
        self.host("host-a")  # held_back and skipped among the entries
        p = self.run_restart(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("held_back", p.stdout)
        self.assertEqual(len(self.calls("--restart")), 2)

    def test_build_no_document(self):
        self.fh.add_remote("host-a", routes=routes()[:2] + [
            answer(["--update-sessions"], exit=1, stderr="Cannot reach Docker\n")])
        p = self.run_restart(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("the build printed no result (exit 1): Cannot reach Docker",
                      p.stdout)
        self.assertEqual(self.calls("--restart"), [])

    def test_restart_argv_exact(self):
        self.host("host-a")
        self.run_restart(["--yes", "host-a:web"])
        ((_, _, record),) = self.calls("--restart")
        self.assertEqual(record["argv"], SSH_OPTIONS + [
            "host-a", "~/.local/bin/sandy --restart --workspace %s --json" % WEB])
        self.assertFalse(record["stdin_tty"])
        ((_, _, build),) = self.calls("--update-sessions")
        self.assertEqual(build["argv"], SSH_OPTIONS + [
            "host-a", "~/.local/bin/sandy --update-sessions --dry-run --json"])

    def test_local_host_runs_sandy_directly(self):
        self.fh.add_local_sandy(routes=routes())
        p = self.run_restart(["--yes", "mac:web"],
                             config="[host mac]\nlocal = yes\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual([r["role"] for r in self.fh.log()
                          if r["role"].startswith("ssh")], [])
        ((_, args, _),) = self.calls("--restart")
        self.assertEqual(args, ["--restart", "--workspace", WEB, "--json"])

    def test_workspace_with_spaces_reaches_sandy(self):
        path = "/home/user/dev/it's a web"
        state = self.fh.root / "state.json"
        state.write_bytes(
            (ROOT / F("state-host-b.json")).read_bytes().replace(
                WEB.encode(), path.encode()))
        scenario = routes(restarts=[restart_route(path)])
        scenario[1]["stdout_file"] = str(state)
        self.fh.add_remote_home("host-a", sandy_scenario={"routes": scenario})
        p = self.run_restart(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        (rec,) = [r for r in self.fh.log()
                  if r["role"] == "sandy" and r["argv"][0] == "--restart"]
        self.assertEqual(rec["argv"], ["--restart", "--workspace", path, "--json"])

    def test_one_host_in_turn_hosts_in_parallel(self):
        slow = {"sleep": 0.5}
        self.host("host-a", restarts=[restart_route(WEB, **slow),
                                      restart_route(API, **slow)])
        self.host("host-b", state="state-host-b.json",
                  restarts=[restart_route(WEB, sleep=1.2)])
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        a = [self.interval(r) for _, _, r in self.calls("--restart", "host-a")]
        (b,) = [self.interval(r) for _, _, r in self.calls("--restart", "host-b")]
        self.assertEqual(len(a), 2)
        self.assertLessEqual(a[0][1], a[1][0])
        self.assertLess(max(a[0][0], b[0]), min(a[0][1], b[1]))

    def test_report_lines_each_result(self):
        def state(alias, names):
            doc = json.loads((ROOT / F("state-empty.json")).read_text())
            base = json.loads((ROOT / F("state-host-b.json")).read_text())
            for n in names:
                sandbox = dict(base["sandboxes"][0], name=n + "-0000aaaa",
                               workspace_path="/home/user/dev/" + n)
                container = dict(base["running_containers"][0],
                                 name="sandy-" + n, sandbox=n + "-0000aaaa")
                doc["sandboxes"].append(sandbox)
                doc["running_containers"].append(container)
            path = self.fh.root / (alias + ".state.json")
            path.write_text(json.dumps(doc))
            return str(path)

        cases = {
            "host-a": [("done", "restart-restarted.json", 0),
                       ("gone", "restart-no-session.json", 1),
                       ("held", "restart-refused.json", 6)],
            "host-b": [("loop", "restart-failed.json", 7),
                       ("odd", "restart-unknown.json", 0),
                       ("shut", None, 1)],
        }
        for alias, entries in cases.items():
            scenario = routes(restarts=[
                restart_route("/home/user/dev/" + n, f, rc) for n, f, rc in entries])
            scenario[1]["stdout_file"] = state(alias, [e[0] for e in entries])
            self.fh.add_remote(alias, routes=scenario)
        p = self.run_restart(["--yes", "--all"])
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        for line in (
            "host-a:done: restarted",
            "host-a:gone: not restarted: sandy found no session",
            "host-a:held: refused, still running: refused before stopping",
            "host-b:loop: failed (exit 7): start failed (exit 7): crash-looping; "
            "it is stopped: start it with tidepool start -- host-b "
            "/home/user/dev/loop",
            'host-b:odd: failed: sandy reported the unknown result "rebooted"',
            "host-b:shut: refused before starting (exit 1), nothing was stopped",
            "Restarted 1 of 6 sessions.",
        ):
            self.assertIn(line, p.stdout)

    def test_failure_does_not_stop_next(self):
        self.host("host-a", restarts=[
            restart_route(API, "restart-refused.json", 6), restart_route(WEB)])
        p = self.run_restart(["--yes", "--host", "host-a"])
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertEqual([args[2] for _, args, _ in self.calls("--restart")],
                         [API, WEB])
        self.assertIn("host-a:web: restarted\n", p.stdout)


class InterruptTest(Base):
    def start(self, args):
        proc = subprocess.Popen(
            self.argv(args, "[host host-a]\n"), cwd=str(ROOT),
            env=self.fh.env(TZ="UTC"), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True)

        def clean():
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            for r in self.fh.log():  # children have their own sessions
                if "pid" in r and proc.returncode != 130:
                    try:
                        os.killpg(r["pid"], signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
            proc.communicate()

        self.addCleanup(clean)
        return proc

    def wait_for(self, what, check):
        end = time.time() + 10
        while not check():
            if time.time() > end:
                self.fail("never saw " + what)
            time.sleep(0.02)

    def test_ctrl_c_waits_then_stops(self):
        self.host("host-a", restarts=[restart_route(API, sleep=2),
                                      restart_route(WEB)])
        proc = self.start(["--yes", "--host", "host-a"])
        self.wait_for("a restart", lambda: self.calls("--restart"))
        os.kill(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 130, out + err)
        self.assertIn("interrupted; waiting for the build or restart", err)
        self.assertIn("host-a:api: restarted\n"
                      "host-a:web: not restarted: interrupted\n"
                      "Restarted 1 of 2 sessions.\n", out)
        self.assertEqual(len(self.calls("--restart")), 1)

    def test_second_ctrl_c_kills(self):
        self.host("host-a", restarts=[restart_route(API, sleep=30),
                                      restart_route(WEB)])
        proc = self.start(["--yes", "--host", "host-a"])
        self.wait_for("a restart", lambda: self.calls("--restart"))
        os.kill(proc.pid, signal.SIGINT)
        first = proc.stderr.readline()  # the first is acted on before the second
        self.assertIn("interrupted; waiting", first)
        os.kill(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 130, out + err)
        self.assertIn("stopped waiting", err)
        self.assertIn("host-a:api: ssh was killed by signal 9; check tidepool "
                      "list\nhost-a:web: not restarted: interrupted\n", out)
        pid = self.calls("--restart")[0][2]["pid"]
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_ctrl_c_while_probing(self):
        scenario = routes()
        scenario[1]["sleep"] = 30
        self.fh.add_remote("host-a", routes=scenario)
        proc = self.start(["--yes", "--host", "host-a"])
        self.wait_for("print-state", lambda: self.calls("--print-state"))
        os.kill(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 130, out + err)
        self.assertEqual(out, "")
        self.assertEqual(self.calls("--update-sessions"), [])


if __name__ == "__main__":
    unittest.main()
