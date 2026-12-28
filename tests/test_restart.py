"""The pure functions of `tidepool/restart.py`."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from tidepool.config import Config
from tidepool.gather import Outcome
from tidepool.hosts import Host
from tidepool.merge import HostError, HostResult, build_document
from tidepool.restart import (
    HostPlan, build_verdict, exit_status, make_plans, render_plan, resolve_names,
    restart_line,
)
from tidepool.sandycmd import parse_selection

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "restart"
NOW = datetime(2026, 12, 27, 14, 0, tzinfo=timezone.utc)
A, B = Host("host-a"), Host("host-b")
CONFIG = Config("c", (A, B, Host("host-c"), Host("host-d"), Host("host-e")), 5.0)


def fixture(name):
    return (FIXTURES / name).read_bytes()


def result(alias, name):
    return HostResult.from_output(alias, fixture(name))


def document(results, mode="workspace"):
    return build_document(results, NOW, display_name=mode)


def select(all_hosts=False, hosts=(), names=()):
    return parse_selection(CONFIG, all_hosts, hosts, names, command="restart")


class NamesTest(unittest.TestCase):
    def setUp(self):
        self.results = [result("host-a", "state-host-a.json"),
                        result("host-b", "state-host-b.json")]

    def sandboxes(self, names, mode="workspace"):
        named, errors = resolve_names(
            document(self.results, mode), select(names=names))
        return ({a: [s["sandbox"] for s in v] for a, v in named.items()}, errors)

    def test_slug_and_title_name(self):
        for name in ("web-1a2b3c4d", "web"):
            self.assertEqual(self.sandboxes(["host-a:" + name]),
                             ({"host-a": ["web-1a2b3c4d"]}, []), name)

    def test_title_name_under_slug_mode(self):
        self.assertEqual(self.sandboxes(["host-b:web-1a2b3c4d"], "slug"),
                         ({"host-b": ["web-1a2b3c4d"]}, []))
        self.assertEqual(len(self.sandboxes(["host-b:web"], "slug")[1]), 1)

    def test_unknown_name(self):
        _, errors = self.sandboxes(["host-a:gone-0000aaaa", "host-b:api"])
        self.assertEqual(errors, [
            "tidepool: restart: host-a has no running session named "
            "gone-0000aaaa; its sessions: api (api-5e6f7a8b), web "
            "(web-1a2b3c4d); nothing was restarted",
            "tidepool: restart: host-b has no running session named api; its "
            "sessions: web (web-1a2b3c4d); nothing was restarted"])

    def test_host_that_did_not_answer_is_not_checked(self):
        self.results = [HostResult("host-a", error=HostError("unreachable", "no"))]
        self.assertEqual(self.sandboxes(["host-a:web"]), ({}, []))

    def test_union_restarts_once(self):
        sel = select(hosts=["host-a"], names=["host-a:web", "host-a:web-1a2b3c4d"])
        doc = document(self.results[:1])
        (plan,) = make_plans(sel, {"host-a": (None, self.results[0])}, doc)
        self.assertEqual([s["sandbox"] for s in plan.sessions],
                         ["api-5e6f7a8b", "web-1a2b3c4d"])

    def test_a_name_leaves_the_other_sessions_and_notes_out(self):
        sel = select(names=["host-a:web"])
        (plan,) = make_plans(sel, {"host-a": (None, self.results[0])},
                             document(self.results[:1]))
        self.assertEqual([s["sandbox"] for s in plan.sessions], ["web-1a2b3c4d"])
        self.assertEqual(plan.notes, ())


class PlanTest(unittest.TestCase):
    def test_render_plan_exact(self):
        results = [
            result("host-a", "state-host-a.json"),
            HostResult("host-c", error=HostError(
                "unreachable", "ssh could not reach the host (exit 255): x")),
            HostResult.from_output(
                "host-d", fixture("state-empty.json").replace(
                    b'"docker_reachable": true', b'"docker_reachable": false')),
            result("host-e", "state-empty.json"),
        ]
        probes = {r.alias: (None, r) for r in results}
        probes["host-b"] = (
            "does not support restart: sandy's --print-schema has no --restart "
            "command (it is new in sandy 2.16.0)", None)
        plans = make_plans(select(all_hosts=True), probes, document(results))
        message = plans[0].notes[0].split("restarted: ", 1)[1]
        self.assertIn("gone-0000aaaa", message)
        self.assertEqual(
            render_plan(plans, "2026-12-27T14:00:00Z", timezone.utc),
            "Restart plan:\n"
            "host-a: build the images once (sandy --update-sessions --dry-run "
            "--json), then restart one at a time:\n"
            "  host-a:api (api-5e6f7a8b)  /home/user/dev/api  activity unknown\n"
            "  host-a:web (web-1a2b3c4d)  /home/user/dev/web  working since 13:02"
            "  1 client attached\n"
            "  host-a: gone-0000aaaa cannot be restarted: " + message + "\n"
            "host-b: skipped: does not support restart: sandy's --print-schema "
            "has no --restart command (it is new in sandy 2.16.0)\n"
            "host-c: skipped: did not answer: unreachable: ssh could not reach "
            "the host (exit 255): x\n"
            "host-d: skipped: Docker is not reachable on this host; its sessions "
            "are unknown\n"
            "host-e: no sessions to restart\n")

    def test_bad_workspace_is_not_restartable(self):
        for bad in (b"relative/web", b"/home/user/dev/w\\u0007eb"):
            raw = fixture("state-host-b.json").replace(b"/home/user/dev/web", bad)
            res = HostResult.from_output("host-b", raw)
            doc = document([res])
            (plan,) = make_plans(
                select(hosts=["host-b"]), {"host-b": (None, res)}, doc)
            self.assertEqual(plan.sessions, ())
            self.assertEqual(plan.notes, (
                "host-b: web-1a2b3c4d cannot be restarted: its workspace path "
                "is not an absolute path",))


def done(name=None, code=0, err=b"", stdout=None, **kw):
    raw = fixture(name) if name else (stdout or b"")
    return Outcome(code, raw, err, executable="/usr/bin/ssh", **kw)


class BuildVerdictTest(unittest.TestCase):
    def test_ok_mixed_results_go_on(self):
        self.assertEqual(build_verdict(A, done("build-ok.json")), (True, (
            "build: sandy-base current (up to date); sandy-claude-code built "
            "(rebuilt for claude@2.1.300); sandy-codex held_back (newer release "
            "held back); sandy-codex skipped (not needed)")))

    def test_nothing_to_build(self):
        self.assertEqual(build_verdict(A, done("build-empty.json")),
                         (True, "build: nothing to build"))

    def test_null_image_and_reason(self):
        raw = (b'{"schema_version":4,"results":[{"image":null,"result":"built",'
               b'"reason":null}]}')
        self.assertEqual(build_verdict(A, done(stdout=raw)),
                         (True, "build: unknown image built"))

    def test_failed_names_image_and_reason(self):
        go, line = build_verdict(A, done("build-failed.json", code=1))
        self.assertFalse(go)
        self.assertEqual(line, (
            "build failed, so no session on host-a is restarted: sandy-codex: "
            "build failed (docker build exit 17) and no previous image exists"))

    def test_failed_entry_stops_even_with_exit_0(self):
        self.assertFalse(build_verdict(A, done("build-failed.json"))[0])

    def test_unknown_result_is_a_failure(self):
        go, line = build_verdict(A, done("build-unknown.json"))
        self.assertFalse(go)
        self.assertIn('sandy-base: unknown result "exploded": something new', line)

    def test_bad_entry(self):
        for entry in (b"7", b'{"image":"x"}'):
            raw = b'{"schema_version":4,"results":[' + entry + b"]}"
            go, line = build_verdict(A, done(stdout=raw))
            self.assertFalse(go)
            self.assertIn("sandy's build result could not be read", line)

    def test_no_document_exit_1(self):
        go, line = build_verdict(
            A, done(code=1, err=b"Cannot reach Docker\n"))
        self.assertFalse(go)
        self.assertTrue(line.endswith(
            "the build printed no result (exit 1): Cannot reach Docker"), line)

    def test_ssh_255(self):
        go, line = build_verdict(A, done(code=255, err=b"broken pipe\n"))
        self.assertFalse(go)
        self.assertIn("ssh could not reach the host (exit 255): broken pipe", line)

    def test_exit_1_without_failed_entry(self):
        go, line = build_verdict(A, done("build-ok.json", code=1, err=b"odd\n"))
        self.assertFalse(go)
        self.assertIn("exited with status 1 but reported no failed image: odd", line)


class RestartLineTest(unittest.TestCase):
    def line(self, outcome, host=A):
        return restart_line(host, "/home/user/dev/web", outcome)

    def test_every_row(self):
        start = "tidepool start -- host-a /home/user/dev/web"
        failed = "start failed (exit 7): crash-looping"
        tail = b"some line\n"
        cases = [
            (done("restart-restarted.json"), True, "restarted"),
            (done("restart-no-session.json", 1), False,
             "not restarted: sandy found no session for its workspace (it may "
             "have ended): no daemon session for this workspace"),
            (done("restart-refused.json", 6), False,
             "refused, still running: refused before stopping (approval "
             "pending: dockerfile)"),
            (done("restart-failed.json", 5), False,
             "failed (exit 5): %s; the stop failed, so it may still be running: "
             "check tidepool list" % failed),
            (done("restart-failed.json", 9), False,
             "failed (exit 9): %s; its container is left running: attach to "
             "see why" % failed),
            (done("restart-failed.json", 7), False,
             "failed (exit 7): %s; it is stopped: start it with %s"
             % (failed, start)),
            # the document decides, not the exit status
            (done("restart-failed.json", 0), False,
             "failed (exit 0): %s; it is stopped: start it with %s"
             % (failed, start)),
            (done("restart-restarted.json", 1), True, "restarted"),
            (done("restart-unknown.json"), False,
             'failed: sandy reported the unknown result "rebooted" (exit 0): '
             "something new; check tidepool list"),
            (done(code=1, err=tail), False,
             "refused before starting (exit 1), nothing was stopped: some line"),
            (done(code=255, err=tail), False,
             "ssh could not reach the host (exit 255): some line; check "
             "tidepool list"),
            (done(code=-9), False,
             "ssh was killed by signal 9; check tidepool list"),
            (done(code=3, err=tail), False,
             "failed with no result (exit 3): some line; check tidepool list"),
        ]
        for outcome, restarted, text in cases:
            with self.subTest(text=text):
                self.assertEqual(self.line(outcome), (restarted, text))

    def test_unreadable(self):
        for outcome, problem in (
            (done("restart-two.json"), "results is not one object with a result"),
            (done(stdout=b'{"schema_version":4,"results":[{}]}'),
             "results is not one object with a result"),
            (done(stdout=b"hello"), "starting: hello"),
        ):
            restarted, text = self.line(outcome)
            self.assertFalse(restarted)
            self.assertTrue(text.startswith(
                "failed: sandy's result could not be read ("), text)
            self.assertIn(problem, text)
            self.assertTrue(text.endswith("; exit 0); check tidepool list"), text)

    def test_local_host_255_is_not_transport(self):
        self.assertEqual(
            self.line(done(code=255), Host("mac", local=True))[1],
            "failed with no result (exit 255): (no error output); check "
            "tidepool list")

    def test_reason_not_a_string_and_control_characters(self):
        raw = b'{"schema_version":4,"results":[{"result":"refused","reason":%s}]}'
        self.assertEqual(self.line(done(stdout=raw % b"null"))[1],
                         "refused, still running: no reason given")
        self.assertEqual(self.line(done(stdout=raw % b'"a\\u001bb"'))[1],
                         "refused, still running: a\\x1bb")


class ExitStatusTest(unittest.TestCase):
    def test_statuses(self):
        ok = HostPlan(A, None, (), ())
        skipped = HostPlan(B, "did not answer", (), ())
        self.assertEqual(exit_status([ok], []), 0)
        self.assertEqual(exit_status([ok], [True, True]), 0)
        self.assertEqual(exit_status([ok], [True, False]), 1)
        self.assertEqual(exit_status([ok, skipped], [True]), 1)
        self.assertEqual(exit_status([skipped], []), 1)


if __name__ == "__main__":
    unittest.main()
