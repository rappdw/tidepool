import glob
import json
import os
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tidepool import listing, printstate
from tidepool.carry import carry_forward, check_previous
from tidepool.merge import HostResult, build_document
from tidepool.printstate import parse_print_state

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "print-state"
RAW = (FIXTURES / "light-activity.json").read_bytes()
T0 = datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)


def by_name(state):
    return {s.sandbox.split("-")[0]: s for s in state.sessions}


def doc():
    return build_document([HostResult.from_output("host-a", RAW)], T0)


def session(document, name):
    return next(s for s in document["sessions"] if s["sandbox"].startswith(name + "-"))


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.s = by_name(parse_print_state(RAW))

    def test_each_summary(self):
        for name, state, since in [
            ("waiter", "waiting", "2026-12-07T11:48:00Z"),
            ("worker", "working", "2026-12-07T11:57:00Z"),
            ("idler", "idle", "2026-12-07T10:00:00Z"),
            ("ender", "ended", "2026-12-05T11:00:00Z"),
        ]:
            a = self.s[name].activity
            self.assertEqual((a.summary, a.since), (state, since), name)
            self.assertIsNone(self.s[name].activity_problem)
        w = self.s["waiter"].activity
        self.assertEqual(len(w.sessions), 2)
        self.assertEqual(
            w.sessions[0],
            printstate.AgentActivity(
                "claude", "c-001", None, "waiting", "2026-12-07T11:48:00Z",
                "2026-12-07T11:59:00Z", 0, "permission_prompt"),
        )
        self.assertEqual(
            (w.sessions[1].agent, w.sessions[1].session_name,
             w.sessions[1].state, w.sessions[1].subagents_active),
            ("codex", "review", "working", 2))
        self.assertEqual(self.s["idler"].activity.sessions, ())

    def test_null_and_absent_are_unknown(self):
        for n in ("nulled", "absent"):
            self.assertEqual((self.s[n].activity, self.s[n].activity_problem), (None, None))

    def test_summary_null_object_kept(self):
        a = self.s["empty"].activity
        self.assertEqual((a.summary, a.since, a.sessions), (None, None, ()))

    def test_unknown_values_are_unknown_not_errors(self):
        a = self.s["odd"].activity
        self.assertIsNone(a.summary)
        self.assertIsNone(a.sessions[0].state)
        self.assertEqual(a.sessions[0].agent, "claude")
        self.assertIsNone(self.s["odd"].activity_problem)

    def test_malformed_object_is_unknown_and_host_ok(self):
        state = parse_print_state(RAW)
        self.assertEqual(len(state.sessions), 11)
        b = self.s["broken"]
        self.assertIsNone(b.activity)
        self.assertEqual(
            b.activity_problem,
            "running_containers[8].activity: expected an object or null, got a string")
        d = self.s["badsub"]
        self.assertIsNone(d.activity)
        self.assertIn("activity.sessions[0].subagents_active", d.activity_problem)
        self.assertIsNotNone(self.s["waiter"].activity)

    def test_extra_keys_ignored(self):
        self.assertEqual(self.s["waiter"].activity.summary, "waiting")

    def test_non_daemon_activity_ignored(self):
        names = [s.sandbox for s in parse_print_state(RAW).sessions]
        self.assertNotIn("plain-99999999", names)

    def test_existing_fixtures_unchanged(self):
        for f in sorted(glob.glob(str(FIXTURES / "light-*.json"))):
            if f.endswith("light-activity.json"):
                continue
            with open(f, "rb") as fh:
                state = parse_print_state(fh.read())
            for s in state.sessions:
                self.assertEqual((s.activity, s.activity_problem), (None, None), f)


class ParseRulesTest(unittest.TestCase):
    def parse(self, activity, present=True):
        c = {"daemon": True, "sandbox": "a-1", "name": "n"}
        if present:
            c["activity"] = activity
        raw = json.dumps({
            "schema_version": 4, "docker_reachable": True,
            "sandboxes": [{"name": "a-1", "workspace_path": "/home/user/x"}],
            "running_containers": [c]}).encode()
        s = parse_print_state(raw).sessions[0]
        return s.activity, s.activity_problem

    def item(self, **kw):
        base = {"agent": "claude", "state": "idle"}
        base.update(kw)
        return {"summary": "idle", "since": None, "sessions": [base]}

    def test_type_rules(self):
        bad = [
            ([], "activity"), (3, "activity"),
            ({"summary": 3}, "activity.summary"),
            ({"summary": True}, "activity.summary"),
            ({"since": 3}, "activity.since"),
            ({"sessions": "x"}, "activity.sessions"),
            ({"sessions": ["x"]}, "activity.sessions[0]"),
            (self.item(agent=1), "sessions[0].agent"),
            (self.item(session_id=1), "sessions[0].session_id"),
            (self.item(session_name=[]), "sessions[0].session_name"),
            (self.item(detail=1), "sessions[0].detail"),
            (self.item(since=1), "sessions[0].since"),
            (self.item(last_event_ts=1), "sessions[0].last_event_ts"),
            (self.item(state=1), "sessions[0].state"),
            (self.item(subagents_active=True), "subagents_active"),
            (self.item(subagents_active=-1), "subagents_active"),
            (self.item(subagents_active=1.5), "subagents_active"),
        ]
        for value, path in bad:
            a, p = self.parse(value)
            self.assertIsNone(a, value)
            self.assertIn(path, p, value)
        for value in (self.item(subagents_active=0), self.item(subagents_active=256),
                      self.item(), {"summary": "waiting"}, {"summary": None},
                      {"sessions": None}, None):
            a, p = self.parse(value)
            self.assertIsNone(p, value)
        a, _ = self.parse({"summary": "waiting", "since": "2026-12-07T11:00:00Z"})
        self.assertEqual((a.summary, a.since, a.sessions),
                         ("waiting", "2026-12-07T11:00:00Z", None))
        a, _ = self.parse(self.item(subagents_active=256))
        self.assertEqual(a.sessions[0].subagents_active, 256)

    def test_empty_sessions_null_summary_and_since(self):
        a, p = self.parse({"summary": None, "since": None, "sessions": []})
        self.assertEqual((a.summary, a.since, a.sessions, p), (None, None, (), None))

    def test_acceptance_of_pinned_values(self):
        a, p = self.parse({"summary": "waiting", "since": None, "sessions": [{
            "agent": "codex", "session_id": "a.b_c-1", "session_name": "My Name 1",
            "state": "waiting", "since": None, "last_event_ts": None,
            "subagents_active": None, "detail": "idle_prompt"}]})
        self.assertIsNone(p)
        self.assertEqual(a.sessions[0].detail, "idle_prompt")
        self.assertIsNone(a.since)


class MergeTest(unittest.TestCase):
    def test_document_activity(self):
        d = doc()
        w = session(d, "waiter")
        self.assertEqual(list(w), [
            "host", "sandbox", "workspace_path", "workspace_exists", "agents",
            "attached_clients", "started_at", "updated_at", "last_used_at",
            "container", "activity", "container_workspace_path", "group",
            "display_name"])
        self.assertEqual(list(w["activity"]), ["summary", "since", "sessions"])
        self.assertEqual(w["activity"]["summary"], "waiting")
        self.assertEqual(w["activity"]["since"], "2026-12-07T11:48:00Z")
        self.assertEqual(list(w["activity"]["sessions"][0]), [
            "agent", "session_id", "session_name", "state", "since",
            "last_event_ts", "subagents_active", "detail"])
        self.assertEqual(w["activity"]["sessions"][0]["detail"], "permission_prompt")
        self.assertNotIn("future", w["activity"]["sessions"][0])
        self.assertNotIn("extra", w["activity"])
        self.assertEqual(session(d, "idler")["activity"]["sessions"], [])
        self.assertEqual(
            session(d, "empty")["activity"],
            {"summary": None, "since": None, "sessions": []})
        self.assertEqual(session(d, "badtime")["activity"],
                         {"summary": "waiting", "since": None, "sessions": None})
        for n in ("nulled", "absent", "broken", "badsub"):
            self.assertIsNone(session(d, n)["activity"], n)
        self.assertIsNone(session(d, "odd")["activity"]["summary"])
        self.assertIsNone(session(d, "odd")["activity"]["sessions"][0]["state"])

    def test_warnings(self):
        w = doc()["hosts"][0]["warnings"]
        self.assertEqual(w, [
            "badsub-33333333: activity is not understood "
            "(running_containers[9].activity.sessions[0].subagents_active: "
            "expected a non-negative integer or null, got a number); shown as unknown",
            'badtime-44444444: activity.since "yesterday" is not a time tidepool can '
            "read; shown as unknown",
            "broken-22222222: activity is not understood "
            "(running_containers[8].activity: expected an object or null, got a "
            "string); shown as unknown",
        ])

    def test_summaries_agree_with_listing_constants(self):
        self.assertEqual(listing.ACTIVITY_STATES, printstate.ACTIVITY_STATES)

    def test_carried_activity_is_null(self):
        prev = doc()
        self.assertEqual(session(prev, "waiter")["activity"]["summary"], "waiting")
        down = HostResult.from_output("host-a", b"garbage")
        new = build_document([down], T0)
        out = carry_forward(new, prev, groups=(), display_name="workspace")
        carried = [s for s in out["sessions"] if s["host"] == "host-a"]
        self.assertEqual(len(carried), 11)
        for s in carried:
            self.assertIsNone(s["activity"])
            self.assertEqual(list(s)[-3:],
                             ["container_workspace_path", "group", "display_name"])

    def test_check_previous_tolerates_activity(self):
        prev = doc()
        self.assertIsNone(check_previous(prev))
        for s in prev["sessions"]:
            del s["activity"]
        self.assertIsNone(check_previous(prev))


if __name__ == "__main__":
    unittest.main()
