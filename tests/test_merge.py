import ast
import copy
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tidepool.merge import (
    HostError, HostResult, build_document, dumps_document,
)
from tidepool.printstate import HostState, Session, parse_print_state

ROOT = Path(__file__).resolve().parent
FIX = ROOT / "fixtures" / "print-state"
GOLDEN = ROOT / "fixtures" / "merge" / "document-six-hosts.json"
T0 = datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)

NOISY = b'\x1b]0;user@host-e: ~\x07{"schema_version": 4}\n'


def raw(name):
    return (FIX / name).read_bytes()


def load(name):
    return json.loads(raw(name))


def res(alias, name):
    return HostResult.from_output(alias, raw(name))


def from_doc(alias, d):
    return HostResult.from_output(alias, json.dumps(d).encode())


def six():
    return [
        res("host-c", "light-two-sessions.json"),
        res("host-a", "light-spec-example.json"),
        res("host-d", "light-unattachable.json"),
        HostResult.from_output("host-e", NOISY),
        res("host-f", "light-docker-unreachable.json"),
        HostResult.from_output("host-g", b'{"schema_version": 5}\n'),
    ]


def build(results, at=T0):
    return build_document(results, at)


def host(doc, alias):
    return [h for h in doc["hosts"] if h["alias"] == alias][0]


class KeyingTest(unittest.TestCase):
    def test_same_sandbox_on_two_hosts_is_two_sessions(self):
        doc = build([res("host-c", "light-two-sessions.json"),
                     res("host-d", "light-unattachable.json")])
        found = [s for s in doc["sessions"] if s["sandbox"] == "alpha-1111aaaa"]
        self.assertEqual(len(found), 2)
        self.assertEqual({s["host"] for s in found}, {"host-c", "host-d"})
        self.assertEqual(sorted(s["attached_clients"] for s in found), [0, 1])

    def test_same_fixture_under_two_aliases(self):
        doc = build([res("host-x", "light-two-sessions.json"),
                     res("host-y", "light-two-sessions.json")])
        pairs = [(s["host"], s["sandbox"]) for s in doc["sessions"]]
        self.assertEqual(len(pairs), 4)
        self.assertEqual(len(set(pairs)), 4)

    def test_duplicate_session_in_hand_built_state_raises(self):
        s = Session("a-1", None, "/p", None, None, None, None, None, None)
        st = HostState(4, None, None, True, (s, s), ())
        with self.assertRaises(ValueError) as cm:
            build([HostResult("host-a", state=st)])
        self.assertIn("host-a", str(cm.exception))
        self.assertIn("a-1", str(cm.exception))

    def test_host_id_is_label_alias_is_identity(self):
        doc = build(six())
        self.assertEqual(host(doc, "host-a")["host_id"], "host-a")
        self.assertEqual(host(doc, "host-f")["host_id"], "host-a")
        self.assertEqual(host(doc, "host-c")["host_id"], "host-b")
        self.assertEqual(len(doc["hosts"]), 6)
        for s in doc["sessions"]:
            self.assertNotIn("host_id", s)
        self.assertEqual({s["host"] for s in doc["sessions"] if s["sandbox"] == "beta-2222bbbb"},
                         {"host-c"})
        self.assertIsNone(host(doc, "host-d")["host_id"])
        self.assertTrue([s for s in doc["sessions"] if s["host"] == "host-d"])

    def test_duplicate_alias_raises(self):
        with self.assertRaises(ValueError) as cm:
            build([res("host-a", "light-no-sessions.json"),
                   res("host-a", "light-no-sessions.json")])
        self.assertIn("host-a", str(cm.exception))

    def test_non_host_result_raises(self):
        with self.assertRaises(TypeError):
            build(["host-a"])


class FailureTest(unittest.TestCase):
    def test_failed_host_has_entry_and_others_survive(self):
        good = [res("host-c", "light-two-sessions.json"),
                res("host-a", "light-spec-example.json")]
        doc = build([good[0], HostResult.from_output("host-e", NOISY), good[1]])
        e = host(doc, "host-e")
        self.assertEqual(e["status"], "error")
        self.assertEqual(e["error"]["kind"], "not-json")
        self.assertIn("\\x1b]0;", e["error"]["message"])
        self.assertIsNone(e["host_id"])
        self.assertIsNone(e["host_id_source"])
        self.assertIsNone(e["docker_reachable"])
        self.assertEqual(e["unattachable"], [])
        self.assertEqual(e["warnings"], [])
        self.assertEqual(doc["sessions"], build(good)["sessions"])
        self.assertEqual([h["alias"] for h in doc["hosts"]],
                         ["host-c", "host-e", "host-a"])

    def test_every_failure_kind_passes_through(self):
        cases = [
            ("not-json", b"nope"),
            ("unsupported-schema", b'{"schema_version": 9}'),
            ("bad-shape", b'{"schema_version": 4}'),
        ]
        for kind, data in cases:
            with self.subTest(kind=kind):
                r = HostResult.from_output("host-a", data)
                h = build([r])["hosts"][0]
                self.assertEqual(h["status"], "error")
                self.assertEqual(h["error"]["kind"], kind)
                self.assertEqual(h["error"]["message"], r.error.message)
        h = build([HostResult("host-a", error=HostError("unreachable", "no route"))])["hosts"][0]
        self.assertEqual(h["error"], {"kind": "unreachable", "message": "no route"})

    def test_all_hosts_failed(self):
        doc = build([HostResult.from_output("host-a", b"x"),
                     HostResult.from_output("host-b", b"")])
        self.assertEqual(doc["sessions"], [])
        self.assertEqual([h["status"] for h in doc["hosts"]], ["error", "error"])

    def test_docker_unreachable_is_ok_and_distinct(self):
        doc = build([res("host-f", "light-docker-unreachable.json"),
                     res("host-n", "light-no-sessions.json")])
        f, n = doc["hosts"]
        self.assertEqual(f["status"], "ok")
        self.assertIs(f["docker_reachable"], False)
        self.assertIs(n["docker_reachable"], True)
        self.assertEqual(doc["sessions"], [])
        diff = {k for k in f if f[k] != n[k]}
        self.assertLessEqual(diff, {"alias", "docker_reachable", "host_id", "host_id_source"})
        self.assertIn("docker_reachable", diff)


class ResultTest(unittest.TestCase):
    def test_host_result_needs_exactly_one_of_state_or_error(self):
        st = parse_print_state(raw("light-no-sessions.json"))
        er = HostError("k", "m")
        for args in [("h", st, er), ("h", None, None), ("", st, None)]:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    HostResult(*args)

    def test_host_error_needs_kind_and_message(self):
        for k, m in [("", "m"), ("k", ""), (None, "m")]:
            with self.assertRaises(ValueError):
                HostError(k, m)

    def test_from_output_success_and_failure(self):
        r = res("host-a", "light-two-sessions.json")
        self.assertEqual(r.state, parse_print_state(raw("light-two-sessions.json")))
        r = HostResult.from_output("host-a", b"<html>")
        self.assertIsNone(r.state)
        self.assertEqual(r.error.kind, "not-json")
        self.assertIn("<html>", r.error.message)


class DocumentTest(unittest.TestCase):
    def test_schema_version_is_1(self):
        v = build([])["schema_version"]
        self.assertEqual(v, 1)
        self.assertIs(type(v), int)

    def test_generated_at_is_utc_z(self):
        at = datetime(2026, 12, 7, 17, 30, 5, 123456,
                      tzinfo=timezone(timedelta(hours=5, minutes=30)))
        g = build([], at)["generated_at"]
        self.assertEqual(g, "2026-12-07T12:00:05Z")
        self.assertRegex(g, r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")

    def test_naive_generated_at_raises(self):
        with self.assertRaises(ValueError):
            build([], datetime(2026, 12, 7))

    def test_no_hosts(self):
        self.assertEqual(build([]), {
            "schema_version": 1, "generated_at": "2026-12-07T12:00:00Z",
            "hosts": [], "sessions": [], "groups": []})

    def test_matches_golden_file(self):
        self.assertEqual(dumps_document(build(six())), GOLDEN.read_text(encoding="utf-8"))

    def test_same_input_differs_only_in_generated_at(self):
        a = build(six(), T0)
        b = build(six(), T0 + timedelta(hours=1))
        self.assertNotEqual(a["generated_at"], b["generated_at"])
        del a["generated_at"], b["generated_at"]
        self.assertEqual(a, b)
        la = dumps_document(build(six(), T0)).splitlines()
        lb = dumps_document(build(six(), T0 + timedelta(hours=1))).splitlines()
        self.assertEqual([i for i, (x, y) in enumerate(zip(la, lb)) if x != y], [2])
        self.assertEqual(len(la), len(lb))

    def test_container_order_does_not_change_output(self):
        d = load("light-two-sessions.json")
        d2 = copy.deepcopy(d)
        d2["running_containers"].reverse()
        self.assertEqual(build([from_doc("h", d)]), build([from_doc("h", d2)]))

    def test_host_order_is_input_order(self):
        fwd = build(six())
        rev = build(list(reversed(six())))
        self.assertEqual([h["alias"] for h in rev["hosts"]],
                         list(reversed([h["alias"] for h in fwd["hosts"]])))
        self.assertEqual([(s["host"], s["sandbox"]) for s in rev["sessions"]],
                         [("host-d", "alpha-1111aaaa"), ("host-a", "zork-3dfda686"),
                          ("host-c", "alpha-1111aaaa"), ("host-c", "beta-2222bbbb")])

    def test_build_returns_fresh_objects(self):
        r = six()
        a = build(r)
        a["sessions"][0]["agents"].append("x")
        a["hosts"][0]["warnings"].append("x")
        a["hosts"][2]["unattachable"].clear()
        self.assertEqual(dumps_document(build(r)), GOLDEN.read_text(encoding="utf-8"))

    def test_every_entry_has_exactly_the_documented_keys(self):
        doc = build(six())
        self.assertEqual(list(doc), ["schema_version", "generated_at", "hosts", "sessions",
                                    "groups"])
        hk = ["alias", "status", "error", "host_id", "host_id_source",
              "docker_reachable", "unattachable", "warnings"]
        uk = ["sandbox", "container", "reason", "message", "attached_clients",
              "started_at", "updated_at"]
        sk = ["host", "sandbox", "workspace_path", "workspace_exists", "agents",
              "attached_clients", "started_at", "updated_at", "last_used_at", "container",
              "activity", "container_workspace_path", "group", "display_name"]
        for h in doc["hosts"]:
            self.assertEqual(list(h), hk)
            if h["error"] is not None:
                self.assertEqual(list(h["error"]), ["kind", "message"])
            for u in h["unattachable"]:
                self.assertEqual(list(u), uk)
        self.assertTrue(host(doc, "host-d")["unattachable"])
        for s in doc["sessions"]:
            self.assertEqual(list(s), sk)

    def test_nulls_survive(self):
        doc = build([res("host-c", "light-two-sessions.json")])
        alpha, beta = doc["sessions"]
        self.assertIsNone(beta["agents"])
        self.assertEqual(alpha["attached_clients"], 0)
        self.assertIsNone(alpha["updated_at"])
        d = load("light-two-sessions.json")
        for sb in d["sandboxes"]:
            if sb["name"] == "alpha-1111aaaa":
                sb["agents"] = []
        self.assertEqual(build([from_doc("h", d)])["sessions"][0]["agents"], [])


class TimesTest(unittest.TestCase):
    def mutated(self, fn):
        d = load("light-two-sessions.json")
        fn(d)
        return build([from_doc("h", d)])

    @staticmethod
    def container(d, sandbox):
        return [c for c in d["running_containers"] if c["sandbox"] == sandbox][0]

    def test_session_times_are_normalised(self):
        def fn(d):
            self.container(d, "alpha-1111aaaa")["started_at"] = "2026-12-01T09:00:00.123456789+01:00"
            self.container(d, "beta-2222bbbb")["updated_at"] = "2026-12-03T04:00:00.5Z"
        doc = self.mutated(fn)
        alpha, beta = doc["sessions"]
        self.assertEqual(alpha["started_at"], "2026-12-01T08:00:00Z")
        self.assertEqual(beta["updated_at"], "2026-12-03T04:00:00Z")
        self.assertEqual(doc["hosts"][0]["warnings"], [])

    def test_docker_time_form_accepted(self):
        # Sandy has been seen to emit started_at in Docker's form (operator
        # decision 2026-12-09: read it, converted to UTC, without a warning).
        for given, want in [
            ("2026-12-01 08:00:00 +0000 UTC", "2026-12-01T08:00:00Z"),
            ("2026-12-06 16:24:46 -0700 MST", "2026-12-06T23:24:46Z"),
        ]:
            with self.subTest(given=given):
                def fn(d):
                    self.container(d, "alpha-1111aaaa")["started_at"] = given
                doc = self.mutated(fn)
                s = [x for x in doc["sessions"] if x["sandbox"] == "alpha-1111aaaa"][0]
                self.assertEqual(s["started_at"], want)
                self.assertEqual(doc["hosts"][0]["warnings"], [])

    def test_unparseable_time_is_null_with_warning(self):
        def fn(d):
            self.container(d, "alpha-1111aaaa")["started_at"] = "2026-12-01 08:00:00"
        doc = self.mutated(fn)
        s = [x for x in doc["sessions"] if x["sandbox"] == "alpha-1111aaaa"][0]
        self.assertIsNone(s["started_at"])
        self.assertEqual(len(doc["sessions"]), 2)
        self.assertEqual(doc["hosts"][0]["warnings"], [
            'alpha-1111aaaa: started_at "2026-12-01 08:00:00" '
            "is not a time tidepool can read; shown as unknown"])

    def test_long_bad_time_is_bounded_in_warning(self):
        bad = "x" * 200
        def fn(d):
            self.container(d, "alpha-1111aaaa")["started_at"] = bad
        w = self.mutated(fn)["hosts"][0]["warnings"]
        self.assertEqual(w, ['alpha-1111aaaa: started_at "%s..." is not a time tidepool can read; '
                             "shown as unknown" % ("x" * 64)])

    def test_unattachable_times_normalised(self):
        d = load("light-unattachable.json")
        self.container(d, "orphan-5555eeee")["started_at"] = "2026-12-01T09:00:00+00:00"
        doc = build([from_doc("h", d)])
        orphan = [u for u in doc["hosts"][0]["unattachable"] if u["sandbox"] == "orphan-5555eeee"][0]
        self.assertEqual(orphan["started_at"], "2026-12-01T09:00:00Z")

    def test_unattachable_bad_time_warns(self):
        d = load("light-unattachable.json")
        self.container(d, "orphan-5555eeee")["updated_at"] = "yesterday"
        doc = build([from_doc("h", d)])
        self.assertEqual(doc["hosts"][0]["warnings"],
                         ['orphan-5555eeee: updated_at "yesterday" is not a time '
                          "tidepool can read; shown as unknown"])

    def test_null_time_has_no_warning(self):
        doc = build([res("host-c", "light-two-sessions.json")])
        self.assertIsNone(doc["sessions"][0]["updated_at"])
        self.assertEqual(doc["hosts"][0]["warnings"], [])


class SerialisationTest(unittest.TestCase):
    def test_dumps_is_ascii_and_ends_with_newline(self):
        d = load("light-two-sessions.json")
        for sb in d["sandboxes"]:
            if sb["name"] == "alpha-1111aaaa":
                sb["workspace_path"] = "/home/user/dev/café"
        doc = build([from_doc("h", d)])
        text = dumps_document(doc)
        self.assertIn("caf\\u00e9", text)
        self.assertTrue(text.isascii())
        self.assertTrue(text.endswith("}\n"))
        self.assertFalse(text.endswith("\n\n"))
        self.assertEqual(json.loads(text), doc)


class SourceTest(unittest.TestCase):
    def test_merge_and_utctime_import_no_io(self):
        allowed = {
            "merge": {"__future__", "dataclasses", "datetime", "json", "typing",
                      "tidepool.groups", "tidepool.printstate", "tidepool.utctime"},
            "utctime": {"__future__", "datetime", "re", "typing"},
        }
        banned = {"now", "utcnow", "today", "time", "open", "print"}
        for name, ok in allowed.items():
            tree = ast.parse((ROOT.parent / "tidepool" / (name + ".py")).read_text())
            imports, used = set(), set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    imports.update(a.name for a in n.names)
                elif isinstance(n, ast.ImportFrom):
                    imports.add(n.module)
                elif isinstance(n, ast.Attribute):
                    used.add(n.attr)
                elif isinstance(n, ast.Name):
                    used.add(n.id)
            with self.subTest(module=name):
                self.assertLessEqual(imports, ok)
                self.assertEqual(used & banned, set())


class GoldenSanitisedTest(unittest.TestCase):
    def test_golden_uses_placeholders(self):
        doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
        def strings(x):
            if isinstance(x, str):
                yield x
            elif isinstance(x, list):
                for i in x:
                    yield from strings(i)
            elif isinstance(x, dict):
                for i in x.values():
                    yield from strings(i)
        for s in strings(doc):
            if s.startswith(("/Users/", "/home/")):
                self.assertTrue(s.startswith(("/Users/user/", "/home/user/")), s)
        for h in doc["hosts"]:
            self.assertRegex(h["alias"], r"^host-[a-z]$")
            if h["host_id"] is not None:
                self.assertRegex(h["host_id"], r"^host-[a-z]$")


if __name__ == "__main__":
    unittest.main()
