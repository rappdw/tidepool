import ast
import copy
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tidepool.carry import carried_hosts, carry_forward, check_previous
from tidepool.groups import GroupRule
from tidepool.merge import HostError, HostResult, build_document
from tidepool.printstate import parse_print_state

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
T1 = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 12, 7, 13, 0, tzinfo=timezone.utc)
T3 = datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)
WORK = (GroupRule(("work",), ("alpha",)),)


def state(name):
    return parse_print_state((FIX / "print-state" / name).read_bytes())


def ok(alias, name):
    return HostResult(alias, state=state(name))


def down(alias):
    return HostResult(alias, error=HostError("unreachable", "no route"))


def doc(results, at=T1, groups=(), mode="workspace"):
    return build_document(results, at, groups=groups, display_name=mode)


def carry(d, prev, groups=(), mode="workspace"):
    return carry_forward(d, prev, groups=groups, display_name=mode)


def sandboxes(d, host=None):
    return [s["sandbox"] for s in d["sessions"] if host in (None, s["host"])]


class CarryTest(unittest.TestCase):
    def setUp(self):
        self.prev = doc([ok("host-a", "light-spec-example.json"),
                         ok("host-c", "light-two-sessions.json")])

    def test_no_previous_is_identity(self):
        d = doc([down("host-a")])
        before = copy.deepcopy(d)
        out = carry(d, None)
        self.assertEqual(out, d)
        self.assertEqual(d, before)
        self.assertIsNot(out, d)

    def test_error_host_keeps_previous_sessions(self):
        d = doc([down("host-a"), ok("host-c", "light-two-sessions.json")], T2)
        before = copy.deepcopy(d)
        out = carry(d, self.prev)
        self.assertEqual(d, before)
        self.assertEqual(sandboxes(out, "host-a"), sandboxes(self.prev, "host-a"))
        self.assertTrue(sandboxes(out, "host-a"))
        h = out["hosts"][0]
        self.assertEqual(h["carried_at"], self.prev["generated_at"])
        self.assertEqual(list(h)[-1], "carried_at")
        self.assertEqual(h["status"], "error")
        self.assertNotIn("carried_at", out["hosts"][1])
        self.assertEqual(carried_hosts(out),
                         [("host-a", len(sandboxes(out, "host-a")), "2026-12-07T12:00:00Z")])

    def test_answered_host_updated(self):
        d = doc([ok("host-a", "light-spec-example.json"),
                 ok("host-c", "light-no-sessions.json")], T2)
        out = carry(d, self.prev)
        self.assertEqual(sandboxes(out, "host-c"), [])
        self.assertEqual(out, d)

    def test_carried_at_kept_across_failures(self):
        d2 = carry(doc([down("host-a")], T2), self.prev)
        d3 = carry(doc([down("host-a")], T3), d2)
        self.assertEqual(d3["hosts"][0]["carried_at"], "2026-12-07T12:00:00Z")
        self.assertEqual(sandboxes(d3), sandboxes(self.prev, "host-a"))

    def test_docker_unreachable_carries(self):
        d = doc([ok("host-a", "light-docker-unreachable.json")], T2)
        self.assertEqual(sandboxes(d), [])
        out = carry(d, self.prev)
        self.assertEqual(sandboxes(out), sandboxes(self.prev, "host-a"))
        self.assertEqual(out["hosts"][0]["status"], "ok")
        self.assertIn("carried_at", out["hosts"][0])

    def test_host_removed_from_config_not_carried(self):
        out = carry(doc([down("host-c")], T2), self.prev)
        self.assertEqual(sandboxes(out, "host-a"), [])

    def test_previous_error_without_carried_not_carried(self):
        prev = doc([down("host-a")])
        out = carry(doc([down("host-a")], T2), prev)
        self.assertEqual(out["sessions"], [])
        self.assertNotIn("carried_at", out["hosts"][0])

    def test_zero_sessions_previous_carries_nothing(self):
        prev = doc([ok("host-a", "light-no-sessions.json")])
        out = carry(doc([down("host-a")], T2), prev)
        self.assertNotIn("carried_at", out["hosts"][0])
        self.assertEqual(out["sessions"], [])

    def test_groups_recomputed_with_current_rules(self):
        prev = doc([ok("host-c", "light-two-sessions.json")], groups=WORK)
        self.assertEqual(prev["sessions"][0]["group"], ["work"])
        out = carry(doc([down("host-c")], T2), prev, groups=())
        self.assertEqual([s["group"] for s in out["sessions"]], [[], []])
        out = carry(doc([down("host-c")], T2), prev, groups=WORK)
        self.assertEqual(out["sessions"][0]["group"], ["work"])

    def test_display_names_unique_across_fresh_and_carried(self):
        prev = doc([ok("host-d", "light-two-sessions.json"),
                    ok("host-c", "light-no-sessions.json")])
        d = doc([ok("host-c", "light-two-sessions.json"), down("host-d")], T2)
        out = carry(d, prev)
        names = [(s["host"], s["display_name"]) for s in out["sessions"]
                 if s["sandbox"] == "alpha-1111aaaa"]
        self.assertEqual(sorted(names), [("host-c", "alpha @ host-c"),
                                         ("host-d", "alpha @ host-d")])

    def test_order_by_host_then_sandbox(self):
        d = doc([ok("host-c", "light-two-sessions.json"), down("host-a")], T2)
        out = carry(d, self.prev)
        pairs = [(s["host"], s["sandbox"]) for s in out["sessions"]]
        pos = {"host-c": 0, "host-a": 1}
        self.assertEqual(pairs, sorted(pairs, key=lambda p: (pos[p[0]], p[1])))
        self.assertEqual({p[0] for p in pairs}, {"host-a", "host-c"})

    def test_carried_session_keys_exact(self):
        prev = copy.deepcopy(self.prev)
        for s in prev["sessions"]:
            s["surprise"] = 1
        out = carry(doc([down("host-a")], T2), prev)
        want = ["host", "sandbox", "workspace_path", "workspace_exists", "agents",
                "attached_clients", "started_at", "updated_at", "last_used_at",
                "container", "activity", "container_workspace_path", "group",
                "display_name"]
        for s in out["sessions"]:
            self.assertEqual(list(s), want)

    def test_carried_does_not_alias_previous(self):
        out = carry(doc([down("host-a")], T2), self.prev)
        out["sessions"][0]["agents"].append("x")
        self.assertNotIn("x", self.prev["sessions"][0]["agents"])


class CheckPreviousTest(unittest.TestCase):
    def good(self):
        return json.loads(json.dumps(doc([ok("host-c", "light-two-sessions.json")])))

    def test_real_document_usable(self):
        self.assertIsNone(check_previous(self.good()))
        self.assertIsNone(check_previous(json.loads(
            (FIX / "merge" / "document-six-hosts.json").read_text("utf-8"))))

    def test_each_rule(self):
        def mutate(f):
            d = self.good()
            f(d)
            return d
        cases = {
            "not a dict": [],
            "wrong version": mutate(lambda d: d.update(schema_version=2)),
            "bool version": mutate(lambda d: d.update(schema_version=True)),
            "no hosts": mutate(lambda d: d.pop("hosts")),
            "bad time": mutate(lambda d: d.update(generated_at="yesterday")),
            "bad status": mutate(lambda d: d["hosts"][0].update(status="up")),
            "bad carried_at": mutate(lambda d: d["hosts"][0].update(carried_at="x")),
            "bad docker": mutate(lambda d: d["hosts"][0].update(docker_reachable="y")),
            "host not in hosts": mutate(lambda d: d["sessions"][0].update(host="nope")),
            "relative workspace": mutate(lambda d: d["sessions"][0].update(workspace_path="rel")),
            "negative clients": mutate(lambda d: d["sessions"][0].update(attached_clients=-1)),
            "bool clients": mutate(lambda d: d["sessions"][0].update(attached_clients=True)),
            "bad agents": mutate(lambda d: d["sessions"][0].update(agents="claude")),
            "bad started": mutate(lambda d: d["sessions"][0].update(started_at="x")),
            "no sessions": mutate(lambda d: d.pop("sessions")),
        }
        for name, obj in cases.items():
            with self.subTest(name):
                self.assertIsInstance(check_previous(obj), str)

    def test_unknown_keys_ignored(self):
        d = self.good()
        d["extra"] = 1
        d["sessions"][0]["more"] = 2
        self.assertIsNone(check_previous(d))


class PureTest(unittest.TestCase):
    def test_carry_imports_pure(self):
        tree = ast.parse((ROOT / "tidepool" / "carry.py").read_text("utf-8"))
        allowed = {"__future__", "copy", "typing", "tidepool.groups", "tidepool.utctime"}
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                mods.add(n.module)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                self.assertNotIn(n.func.id, ("open", "print"))
            elif isinstance(n, ast.Attribute):
                self.assertNotIn(n.attr, ("now", "utcnow"))
        self.assertLessEqual(mods, allowed)


if __name__ == "__main__":
    unittest.main()
