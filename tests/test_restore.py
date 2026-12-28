"""`tidepool restore`'s pure parts: selectors, the plan from a dry run, its
rendering, the run report and the exit status. No process is started except
where a test says so (tests/fakes)."""

import io
import json
import unittest
from unittest import mock

from tidepool import gather, restore
from tidepool.config import load_config
from tidepool.hosts import Host, restore_plan_args, restore_run_args
from tidepool.sandycmd import SelectionError, parse_selection

from tests.fakes import FIXTURES, FakeHosts, fixture_file

HOST = Host("host-a")


def fixture(name, folder="restore"):
    return (FIXTURES / folder / name).read_bytes()


def outcome(stdout=b"", code=0, stderr=b"", **kw):
    return gather.Outcome(code, stdout, stderr, **kw)


def plan(name, code=0, alias="host-a"):
    return restore.plan_from_outcome(
        Host(alias), outcome(fixture(name), code), 10)


def report(name, code=0, stderr=b""):
    return restore.run_report(HOST, outcome(fixture(name), code, stderr))


class ArgsTest(unittest.TestCase):
    def test_restore_sessions_is_first(self):
        self.assertEqual(restore_plan_args(),
                         ["--restore-sessions", "--dry-run", "--json"])
        self.assertEqual(restore_run_args(),
                         ["--restore-sessions", "--yes", "--json"])


class SelectionTest(unittest.TestCase):
    def setUp(self):
        fh = FakeHosts()
        self.addCleanup(fh.__exit__, None, None, None)
        self.config = load_config(fh.write_config(
            "[host host-a]\n[host host-b]\n"))

    def select(self, all_hosts=False, hosts=(), names=()):
        return parse_selection(self.config, all_hosts, hosts, names,
                               command="restore", allow_names=False)

    def refused(self, **kw):
        with self.assertRaises(SelectionError) as c:
            self.select(**kw)
        return c.exception.message

    def test_none_is_an_error(self):
        self.assertEqual(
            self.refused(),
            "restore: say which hosts to restore: --all (every configured "
            "host) or --host H (it may repeat); nothing was restored")

    def test_names_refused_first(self):
        want = ("restore: host-a:web: restore works on whole hosts, not single "
                "sessions; use --host host-a (or --all); nothing was restored")
        self.assertEqual(self.refused(names=["host-a:web"]), want)
        for kw in ({"all_hosts": True}, {"hosts": ["host-b"]},
                   {"hosts": ["nope"]}):
            self.assertEqual(self.refused(names=["host-a:web"], **kw), want)
        self.assertIn("use --host host-a (", self.refused(names=["host-a"]))

    def test_all_with_host_and_unknown_host(self):
        self.assertIn("--all cannot be combined",
                      self.refused(all_hosts=True, hosts=["host-a"]))
        self.assertIn("no host nope; configured hosts: host-a, host-b",
                      self.refused(hosts=["nope"]))

    def test_hosts_in_config_order_once(self):
        s = self.select(hosts=["host-b", "host-a", "host-b"])
        self.assertEqual([h.alias for h in s.hosts], ["host-a", "host-b"])
        self.assertEqual(s.whole, frozenset({"host-a", "host-b"}))
        self.assertEqual(s.names, ())
        self.assertEqual(len(self.select(all_hosts=True).hosts), 2)

    def test_command_without_messages_is_a_programming_error(self):
        with self.assertRaises(ValueError):
            parse_selection(self.config, True, [], [], command="restart",
                            allow_names=False)


class ProbeTest(unittest.TestCase):
    def probe(self, schema, folder="restore"):
        with FakeHosts() as fh:
            fh.add_remote("host-a", routes=[
                {"args": ["--print-schema"],
                 "stdout_file": fixture_file(folder + "/" + schema)},
                {"args": ["--restore-sessions", "--dry-run"],
                 "stdout_file": fixture_file("restore/plan-two.json")}])
            made = restore.probe(HOST, 10, fh.env(), gather._Tracker())
            ran = [r["argv"][-1] for r in fh.log() if r["role"] == "ssh"]
        return made, ran

    def test_supported(self):
        made, ran = self.probe("schema-2.16.json", "restart")
        self.assertIsNone(made.problem)
        self.assertEqual(made.to_run, 2)
        self.assertEqual(len(ran), 2)

    def test_each_missing_piece(self):
        for folder, schema, part in (
                ("restore", "schema-no-yes.json", "does not accept --yes"),
                ("restore", "schema-no-dry-run.json",
                 "does not accept --dry-run"),
                ("restore", "schema-no-json.json", "does not accept --json"),
                ("restart", "schema-2.15.json",
                 "has no --restore-sessions command"),
                ("restart", "schema-label-new-no-subopts.json",
                 "lists no sub-options for --restore-sessions"),
                ("restart", "schema-v5.json", "schema_version 5")):
            with self.subTest(schema=schema):
                made, ran = self.probe(schema, folder)
                self.assertTrue(made.problem.startswith(
                    "does not support restore: "), made.problem)
                self.assertIn(part, made.problem)
                self.assertFalse(made.runnable)
                self.assertEqual(len(ran), 1, ran)


class PlanTest(unittest.TestCase):
    def test_render_plan_exact(self):
        old = restore.HostPlan(
            Host("host-c"), "does not support restore: too old", ())
        text = restore.render_plan([
            plan("plan-mixed.json", 1),
            plan("plan-empty.json", alias="host-b"), old])
        self.assertEqual(text, (
            "Restore plan (sandy --restore-sessions --dry-run --json on each "
            "host):\n"
            "host-a: 2 to restore (start 1, take over 1):\n"
            "  failed: the record (unreadable record line 3)\n"
            "  restore: web-1a2b3c4d /home/user/dev/web (restore)\n"
            "  take over: api-5e6f7a8b /home/user/dev/api (take over)\n"
            "  already running: docs-2c3d4e5f /home/user/dev/docs (already "
            "running)\n"
            "  skip: old-3a4b5c6d /home/user/dev/old (workspace missing)\n"
            "host-b: nothing to restore\n"
            "host-c: skipped: does not support restore: too old\n"))

    def test_nothing_to_run_with_entries(self):
        made = plan("plan-already.json")
        self.assertFalse(made.runnable)
        self.assertIn("host-a: nothing to restore:\n  already running: ",
                      restore.render_plan([made]))

    def skipped(self, name):
        made = plan(name)
        self.assertEqual(
            made.problem, "sandy's plan has a value tidepool does not know; "
            "nothing is run on host-a")
        self.assertFalse(made.runnable)
        self.assertEqual(made.to_run, 0)
        text = restore.render_plan([made])
        self.assertIn("host-a: skipped: %s:\n" % made.problem, text)
        return text

    def test_outcome_value_in_plan_skips_host(self):
        self.assertIn('failed (unknown plan "restored"): web-1a2b3c4d',
                      self.skipped("plan-outcome-value.json"))

    def test_unknown_plan_value_skips_host(self):
        text = self.skipped("plan-unknown.json")
        self.assertIn("  restore: web-1a2b3c4d", text)
        self.assertIn('failed (unknown plan "migrate"): api-5e6f7a8b', text)

    def test_bad_entry_skips_host(self):
        self.assertIn(
            "  failed: the record (an entry tidepool cannot read)\n",
            self.skipped("plan-bad-entry.json"))

    def test_answers_that_are_no_plan(self):
        cases = [
            (outcome(b"", 1, b"Docker is not reachable\n"),
             "sandy refused the plan (exit 1): Docker is not reachable"),
            (outcome(b"banner\n{}", 0), "sandy's plan could not be read: "),
            (outcome(fixture("plan-two.json"), 7),
             "sandy's plan exited with status 7"),
            (outcome(b"", 255, b"no route\n"),
             "did not answer: ssh could not reach the host"),
            (gather.Outcome(None, b"", b"", timed_out=True),
             "did not answer: no answer within 10 seconds"),
        ]
        for answer, want in cases:
            with self.subTest(want=want):
                made = restore.plan_from_outcome(HOST, answer, 10)
                self.assertTrue(made.problem.startswith(want), made.problem)
                self.assertEqual(made.entries, ())

    def test_sandy_text_is_made_printable(self):
        raw = json.dumps({"schema_version": 4, "results": [
            {"session": "a\x1b[2J", "workspace": 7, "result": "restore",
             "reason": None}]}).encode()
        made = restore.plan_from_outcome(HOST, outcome(raw), 10)
        text = restore.render_plan([made])
        self.assertNotIn("\x1b", text)
        self.assertIn("(no reason given)", text)


class ReportTest(unittest.TestCase):
    def test_each_result_line(self):
        r = report("run-mixed.json", 1)
        self.assertEqual(r.lines, (
            "host-a: the record: failed (unreadable record line 3); check "
            "tidepool list",
            "host-a: web-1a2b3c4d: restored (restored)",
            "host-a: api-5e6f7a8b: taken over (taken over)",
            "host-a: docs-2c3d4e5f: already running (already running)",
            "host-a: old-3a4b5c6d: skipped (workspace missing)",
        ))
        self.assertFalse(r.failed_host)
        self.assertEqual(r.counts, {
            "restored": 1, "taken_over": 1, "already_running": 1,
            "skipped": 1, "failed": 1})

    def test_exit_1_with_document_is_per_session(self):
        r = report("run-skipped.json", 1)
        self.assertEqual(len(r.lines), 2)
        self.assertIn("skipped (approval pending: dockerfile)", r.lines[1])
        self.assertFalse(r.failed_host)

    def test_planned_value_in_run_is_failed(self):
        r = report("run-planned-value.json")
        self.assertEqual(r.lines, (
            'host-a: web-1a2b3c4d: failed: sandy reported the unknown result '
            '"restore" (restore); check tidepool list',))
        self.assertEqual(r.counts["failed"], 1)
        self.assertEqual(r.counts["restored"], 0)

    def test_unknown_outcome_is_failed(self):
        r = report("run-unknown.json")
        self.assertIn('unknown result "resurrected"', r.lines[0])
        self.assertEqual(r.counts["failed"], 1)

    def test_unreadable_entry(self):
        r = report("plan-bad-entry.json")
        self.assertEqual(r.lines, (
            "host-a: the record: failed: an entry tidepool cannot read; check "
            "tidepool list",))

    def test_empty(self):
        r = report("run-empty.json")
        self.assertEqual(r.lines, ("host-a: sandy found nothing to restore",))
        self.assertFalse(r.failed_host)

    def host_failure(self, answer):
        r = restore.run_report(HOST, answer)
        self.assertTrue(r.failed_host)
        self.assertEqual(len(r.lines), 1)
        self.assertEqual(sum(r.counts.values()), 0)
        return r.lines[0]

    def test_no_document_exit_1_is_refusal(self):
        self.assertEqual(
            self.host_failure(outcome(b"", 1, b"Docker is not reachable\n")),
            "host-a: sandy refused the restore (exit 1), nothing was started "
            "or stopped: Docker is not reachable")

    def test_no_document_other_status(self):
        self.assertEqual(
            self.host_failure(outcome(b"", 3, b"boom\n")),
            "host-a: the restore printed no result (exit 3): boom; check "
            "tidepool list")

    def test_unreadable_document(self):
        line = self.host_failure(outcome(b"banner\n", 0))
        self.assertIn("sandy's result could not be read (", line)
        self.assertTrue(line.endswith("exit 0); check tidepool list"), line)

    def test_transport_problem(self):
        line = self.host_failure(outcome(b"", 255, b"Connection reset\n"))
        self.assertIn("ssh could not reach the host", line)
        self.assertTrue(line.endswith(
            "; sessions may have been restored or taken over: check tidepool "
            "list"), line)


class ExitStatusTest(unittest.TestCase):
    def status(self, plan_, run=None):
        reports = {} if run is None else {"host-a": run}
        return restore.exit_status([plan_], reports)

    def test_rows(self):
        self.assertEqual(self.status(plan("plan-empty.json")), 0)
        self.assertEqual(self.status(plan("plan-already.json")), 0)
        self.assertEqual(self.status(plan("plan-skip-only.json")), 1)
        failed_only = restore.HostPlan(
            HOST, None,
            (restore.Entry(None, None, "failed", "unreadable"),))
        self.assertEqual(self.status(failed_only), 1)
        self.assertEqual(self.status(plan("plan-unknown.json")), 1)
        self.assertEqual(
            self.status(restore.HostPlan(HOST, "did not answer", ())), 1)
        two = plan("plan-two.json")
        self.assertEqual(self.status(two, report("run-two.json")), 0)
        self.assertEqual(self.status(two, report("run-empty.json")), 0)
        self.assertEqual(self.status(two, report("run-skipped.json", 1)), 1)
        self.assertEqual(self.status(two, report("run-unknown.json")), 1)
        self.assertEqual(
            self.status(two, restore.run_report(HOST, outcome(b"", 1))), 1)
        # the run decides for a host that was run, not what its plan skipped
        self.assertEqual(
            self.status(plan("plan-mixed.json", 1), report("run-two.json")), 0)


class RunRestoreTest(unittest.TestCase):
    """``run_restore`` in this process, against fake hosts."""

    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        for alias in ("host-a", "host-b"):
            self.fh.add_remote(alias, routes=[
                {"args": ["--print-schema"],
                 "stdout_file": fixture_file("restart/schema-2.16.json")},
                {"args": ["--restore-sessions", "--dry-run"],
                 "stdout_file": fixture_file("restore/plan-two.json")},
                {"args": ["--restore-sessions", "--yes"],
                 "stdout_file": fixture_file("restore/run-two.json")}])
        self.config = load_config(self.fh.write_config(
            "[host host-a]\n[host host-b]\n"))
        self.refreshes = []

    def run_restore(self, refresh=None):
        selection = parse_selection(
            self.config, True, [], [], command="restore", allow_names=False)
        out, err = io.StringIO(), io.StringIO()
        status = restore.run_restore(
            self.config, selection, yes=True, readline=lambda: None, out=out,
            err=err, env=self.fh.env(),
            refresh=refresh or (lambda: self.refreshes.append(1)))
        return status, out.getvalue(), err.getvalue()

    def test_probe_exception_other_goes_on(self):
        real = restore.probe

        def probe(host, *args):
            if host.alias == "host-a":
                raise RuntimeError("boom")
            return real(host, *args)

        with mock.patch.object(restore, "probe", probe):
            status, out, _ = self.run_restore()
        self.assertEqual(status, 1, out)
        self.assertIn(
            "host-a: skipped: did not answer: launch-failed: boom\n", out)
        self.assertIn("host-b: web-1a2b3c4d: restored (restored)\n", out)
        self.assertEqual(self.refreshes, [1])

    def test_run_exception_is_a_failed_host(self):
        real = restore.run_report

        def run_report(host, answer):
            if host.alias == "host-a":
                raise RuntimeError("boom")
            return real(host, answer)

        with mock.patch.object(restore, "run_report", run_report):
            status, out, _ = self.run_restore()
        self.assertEqual(status, 1, out)
        self.assertIn("host-a: failed: boom; check tidepool list\n", out)
        self.assertIn("host-b: web-1a2b3c4d: restored (restored)\n", out)
        self.assertIn("1 host did not report; see above.\n", out)

    def test_interrupted_before_a_host_starts(self):
        real = restore.run_hosts

        def run_hosts(jobs, **kw):
            def pressed(job):
                def run(reporter, tracker):
                    reporter.interrupts = 1
                    job(reporter, tracker)
                return run
            return real([pressed(j) for j in jobs], **kw)

        with mock.patch.object(restore, "run_hosts", run_hosts):
            status, out, _ = self.run_restore()
        self.assertEqual(status, 130, out)
        self.assertIn("host-a: not restored: interrupted\n", out)
        self.assertIn("2 hosts did not report; see above.\n", out)
        self.assertEqual(self.refreshes, [])
        self.assertFalse(any("--yes" in r["argv"][-1] for r in self.fh.log()
                             if r["role"] == "ssh"))

    def test_refresh_failure_keeps_exit_status(self):
        def refresh():
            raise RuntimeError("no window")

        status, out, err = self.run_restore(refresh)
        self.assertEqual(status, 0, out + err)
        self.assertEqual(
            err, "tidepool: restore: could not refresh the tidepool window: "
            "no window\n")


if __name__ == "__main__":
    unittest.main()
