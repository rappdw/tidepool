import ast
import copy
import json
import unittest
from pathlib import Path

from tidepool.printstate import (
    DUPLICATE_SESSION, NO_SANDBOX_ENTRY, WORKSPACE_UNKNOWN, HEAD_LIMIT,
    HostState, NotJSONError, PrintStateError, Session, ShapeError,
    Unattachable, UnsupportedSchemaError, escape_head, parse_print_state,
)

ROOT = Path(__file__).resolve().parent
FIX = ROOT / "fixtures" / "print-state"


def raw(name):
    return (FIX / name).read_bytes()


def load(name):
    return json.loads(raw(name))


def enc(d):
    return json.dumps(d).encode()


def parse_doc(d):
    return parse_print_state(enc(d))


class ParseTest(unittest.TestCase):
    def test_spec_example_yields_the_daemon_session(self):
        self.assertEqual(
            parse_print_state(raw("light-spec-example.json")),
            HostState(
                schema_version=4, host_id="host-a", host_id_source="hostname",
                docker_reachable=True,
                sessions=(Session(
                    sandbox="zork-3dfda686", container="sandy-zork-3dfda686",
                    workspace_path="/Users/user/dev/foo/zork",
                    workspace_exists=True, agents=("claude",),
                    attached_clients=1, started_at="2026-04-20T14:00:00Z",
                    updated_at="2026-04-20T13:30:00Z",
                    last_used_at="2026-04-20T14:45:00Z"),),
                unattachable=(),
            ),
        )

    def test_two_sessions_in_container_order(self):
        s = parse_print_state(raw("light-two-sessions.json"))
        self.assertEqual(s.host_id, "host-b")
        self.assertEqual(s.host_id_source, "env")
        self.assertEqual(s.unattachable, ())
        self.assertEqual(s.sessions, (
            Session("alpha-1111aaaa", "sandy-alpha-1111aaaa",
                    "/home/user/dev/alpha", True, ("claude",), 0,
                    "2026-12-01T08:00:00Z", None, "2026-11-30T09:00:00Z"),
            Session("beta-2222bbbb", "sandy-beta-2222bbbb",
                    "/home/user/dev/beta", True, None, 2,
                    "2026-12-02T10:15:00Z", "2026-12-03T04:00:00Z",
                    "2026-11-29T18:00:00Z"),
        ))

    def test_non_daemon_container_is_not_a_session_even_with_a_sandbox(self):
        s = parse_print_state(raw("light-two-sessions.json"))
        names = [x.sandbox for x in s.sessions] + [u.sandbox for u in s.unattachable]
        self.assertNotIn("gamma-3333cccc", names)

    def test_non_daemon_without_sandbox_is_not_reported(self):
        s = parse_print_state(raw("light-spec-example.json"))
        names = [x.sandbox for x in s.sessions] + [u.sandbox for u in s.unattachable]
        self.assertNotIn("quux-99999999", names)

    def test_unknown_fields_ignored_everywhere(self):
        base = parse_print_state(raw("light-two-sessions.json"))
        d = load("light-two-sessions.json")
        d["future_field"] = {"x": [1]}
        for e in d["sandboxes"] + d["running_containers"]:
            e["future_field"] = {"x": [1]}
        self.assertEqual(parse_doc(d), base)

    def test_null_agents_is_none_not_claude(self):
        s = parse_print_state(raw("light-two-sessions.json"))
        self.assertIsNone(s.sessions[1].agents)

    def test_empty_agents_is_empty_tuple(self):
        d = load("light-two-sessions.json")
        d["sandboxes"][1]["agents"] = []
        self.assertEqual(parse_doc(d).sessions[1].agents, ())

    def test_zero_attached_clients_is_distinct_from_null(self):
        s = parse_print_state(raw("light-two-sessions.json"))
        self.assertEqual(s.sessions[0].attached_clients, 0)
        self.assertIsNotNone(s.sessions[0].attached_clients)
        self.assertEqual(s.sessions[1].attached_clients, 2)
        d = load("light-two-sessions.json")
        d["running_containers"][0]["attached_clients"] = None
        n = parse_doc(d)
        self.assertIsNone(n.sessions[0].attached_clients)
        self.assertNotEqual(s.sessions[0].attached_clients, n.sessions[0].attached_clients)

    def _optional_mutations(self, absent):
        d = load("light-two-sessions.json")
        for k in ("host_id", "host_id_source"):
            if absent:
                del d[k]
            else:
                d[k] = None
        for sb in d["sandboxes"]:
            for k in ("workspace_exists", "last_used_at"):
                if absent:
                    sb.pop(k)
                else:
                    sb[k] = None
        for c in d["running_containers"]:
            for k in ("started_at", "updated_at"):
                if absent:
                    c.pop(k)
                else:
                    c[k] = None
        s = parse_doc(d)
        self.assertIsNone(s.host_id)
        self.assertIsNone(s.host_id_source)
        for x in s.sessions:
            self.assertIsNone(x.workspace_exists)
            self.assertIsNone(x.started_at)
            self.assertIsNone(x.updated_at)
            self.assertIsNone(x.last_used_at)

    def test_null_optional_fields_come_through_as_none(self):
        self._optional_mutations(False)

    def test_absent_optional_fields_are_none(self):
        self._optional_mutations(True)


class SchemaTest(unittest.TestCase):
    def test_schema_version_5_names_both(self):
        d = load("light-two-sessions.json")
        d["schema_version"] = 5
        with self.assertRaises(UnsupportedSchemaError) as cm:
            parse_doc(d)
        e = cm.exception
        self.assertEqual((e.received, e.supported, e.kind), (5, 4, "unsupported-schema"))
        self.assertEqual(
            str(e),
            "sandy --print-state reported schema_version 5; "
            "tidepool supports schema_version 4")

    def test_schema_version_checked_before_shape(self):
        with self.assertRaises(UnsupportedSchemaError):
            parse_doc({"schema_version": 5})

    def test_schema_version_wrong_types(self):
        for label, value in [("null", None), ("string", "4"), ("float", 4.0),
                             ("bool", True), ("three", 3)]:
            with self.subTest(label):
                d = load("light-two-sessions.json")
                d["schema_version"] = value
                with self.assertRaises(UnsupportedSchemaError):
                    parse_doc(d)
        with self.subTest("absent"):
            d = load("light-two-sessions.json")
            del d["schema_version"]
            with self.assertRaises(UnsupportedSchemaError) as cm:
                parse_doc(d)
            self.assertIsNone(cm.exception.received)
            self.assertIn("no schema_version", str(cm.exception))
        with self.subTest("quoted"):
            d = load("light-two-sessions.json")
            d["schema_version"] = "4"
            with self.assertRaises(UnsupportedSchemaError) as cm:
                parse_doc(d)
            self.assertIn('"4"', str(cm.exception))


class NotJSONTest(unittest.TestCase):
    def fail(self, data):
        with self.assertRaises(NotJSONError) as cm:
            parse_print_state(data)
        e = cm.exception
        self.assertEqual(e.kind, "not-json")
        self.assertIn(e.head, str(e))
        self.assertEqual(e.message, str(e))
        return e

    def test_banner_before_json(self):
        e = self.fail(b"Welcome to host-b\n" + raw("light-two-sessions.json"))
        self.assertTrue(e.head.startswith("Welcome to host-b\\n{"))

    def test_osc_title_escape_before_json(self):
        e = self.fail(b"\x1b]0;user@host-b: ~\x07" + raw("light-two-sessions.json"))
        self.assertTrue(e.head.startswith("\\x1b]0;user@host-b: ~\\x07{"), e.head)

    def test_trailing_text_after_json(self):
        self.fail(raw("light-two-sessions.json") + b"logout\n")

    def test_two_documents(self):
        r = raw("light-two-sessions.json")
        self.fail(r + r)

    def test_empty_output(self):
        e = self.fail(b"")
        self.assertEqual((e.received_bytes, e.head, e.detail), (0, "", "empty output"))

    def test_whitespace_only(self):
        self.fail(b" \n\t\r\n")

    def test_invalid_utf8(self):
        e = self.fail(b'{"a": "\xff"}')
        self.assertEqual(e.detail, "not valid UTF-8")

    def test_bom_before_json(self):
        self.fail(b"\xef\xbb\xbf" + raw("light-two-sessions.json"))

    def test_nan_is_not_json(self):
        self.fail(b'{"schema_version": NaN}')

    def test_deep_nesting_is_not_json(self):
        e = self.fail(b"[" * 100000)
        self.assertTrue(e.detail)

    def test_head_is_bounded(self):
        e = self.fail(b"\xff" * 10000)
        self.assertLessEqual(len(e.head), 4 * HEAD_LIMIT + 3)
        self.assertTrue(e.head.endswith("..."))
        self.assertEqual(e.received_bytes, 10000)

    def test_escape_head_exact(self):
        self.assertEqual(
            escape_head(b"a\\b\n\r\t\x00\x7f\xffz~ "),
            "a\\\\b\\n\\r\\t\\x00\\x7f\\xffz~ ")
        self.assertEqual(escape_head(b"x" * 64), "x" * 64)
        self.assertEqual(escape_head(b"x" * 65), "x" * 64 + "...")

    def test_leading_and_trailing_whitespace_accepted(self):
        r = raw("light-two-sessions.json")
        self.assertEqual(parse_print_state(b"\n  " + r + b"\r\n\n"), parse_print_state(r))


class DockerTest(unittest.TestCase):
    def test_docker_unreachable_reported(self):
        s = parse_print_state(raw("light-docker-unreachable.json"))
        self.assertIs(s.docker_reachable, False)
        self.assertEqual((s.sessions, s.unattachable), ((), ()))

    def test_no_sessions_is_reachable(self):
        s = parse_print_state(raw("light-no-sessions.json"))
        self.assertIs(s.docker_reachable, True)
        self.assertEqual((s.sessions, s.unattachable), ((), ()))

    def test_unreachable_and_no_sessions_differ(self):
        self.assertNotEqual(parse_print_state(raw("light-docker-unreachable.json")),
                            parse_print_state(raw("light-no-sessions.json")))

    def test_unreachable_with_empty_list_accepted(self):
        d = load("light-docker-unreachable.json")
        d["running_containers"] = []
        s = parse_doc(d)
        self.assertIs(s.docker_reachable, False)

    def test_unreachable_with_containers_is_shape_error(self):
        d = load("light-two-sessions.json")
        d["docker_reachable"] = False
        with self.assertRaises(ShapeError) as cm:
            parse_doc(d)
        self.assertEqual(cm.exception.path, "running_containers")

    def test_reachable_with_null_containers_is_shape_error(self):
        d = load("light-no-sessions.json")
        d["running_containers"] = None
        with self.assertRaises(ShapeError) as cm:
            parse_doc(d)
        self.assertEqual(cm.exception.path, "running_containers")

    def test_docker_reachable_null_is_shape_error(self):
        d = load("light-no-sessions.json")
        d["docker_reachable"] = None
        with self.assertRaises(ShapeError) as cm:
            parse_doc(d)
        self.assertEqual(cm.exception.path, "docker_reachable")


class UnattachableTest(unittest.TestCase):
    def test_daemon_without_sandbox_is_unattachable(self):
        s = parse_print_state(raw("light-unattachable.json"))
        o = [u for u in s.unattachable if u.sandbox == "orphan-5555eeee"]
        self.assertEqual(len(o), 1)
        self.assertEqual(o[0].reason, NO_SANDBOX_ENTRY)
        self.assertEqual(o[0].attached_clients, 0)
        self.assertEqual(o[0].container, "sandy-orphan-5555eeee")
        self.assertIn("orphan-5555eeee", o[0].message)

    def test_good_session_survives_beside_unattachable(self):
        s = parse_print_state(raw("light-unattachable.json"))
        self.assertEqual([x.sandbox for x in s.sessions], ["alpha-1111aaaa"])
        self.assertEqual([u.sandbox for u in s.unattachable],
                         ["orphan-5555eeee", "legacy-4444dddd"])
        self.assertIsNone(s.host_id)
        self.assertIsNone(s.host_id_source)

    def test_null_workspace_path_is_unattachable(self):
        s = parse_print_state(raw("light-unattachable.json"))
        u = s.unattachable[1]
        self.assertEqual((u.sandbox, u.reason), ("legacy-4444dddd", WORKSPACE_UNKNOWN))
        self.assertIsNone(u.attached_clients)
        self.assertEqual(
            u.message,
            "daemon session legacy-4444dddd is running but sandy does not know "
            "its workspace path")

    def test_empty_workspace_path_is_shape_error(self):
        d = load("light-unattachable.json")
        d["sandboxes"][1]["workspace_path"] = ""
        with self.assertRaises(ShapeError) as cm:
            parse_doc(d)
        self.assertEqual(cm.exception.path, "sandboxes[1].workspace_path")

    def test_duplicate_daemon_entry_reported_once(self):
        d = load("light-two-sessions.json")
        d["running_containers"].append(copy.deepcopy(d["running_containers"][0]))
        s = parse_doc(d)
        self.assertEqual([x.sandbox for x in s.sessions], ["alpha-1111aaaa", "beta-2222bbbb"])
        self.assertEqual(len(s.unattachable), 1)
        self.assertEqual(s.unattachable[0].reason, DUPLICATE_SESSION)
        self.assertEqual(s.unattachable[0].sandbox, "alpha-1111aaaa")


class ShapeTest(unittest.TestCase):
    def test_shape_errors_name_the_field(self):
        def m(f):
            def go(d):
                f(d)
            return go

        def setp(path, value):
            def go(d):
                cur = d
                for k in path[:-1]:
                    cur = cur[k]
                if value is DELETE:
                    del cur[path[-1]]
                else:
                    cur[path[-1]] = value
            return go
        DELETE = object()
        cases = [
            ("top level list", lambda d: [1], "$"),
            ("sandboxes missing", setp(["sandboxes"], DELETE), "sandboxes"),
            ("name int", setp(["sandboxes", 0, "name"], 7), "sandboxes[0].name"),
            ("duplicate name",
             lambda d: d["sandboxes"][1].update(name=d["sandboxes"][0]["name"]),
             "sandboxes[1].name"),
            ("daemon string", setp(["running_containers", 0, "daemon"], "true"),
             "running_containers[0].daemon"),
            ("sandbox missing", setp(["running_containers", 0, "sandbox"], DELETE),
             "running_containers[0].sandbox"),
            ("clients bool", setp(["running_containers", 0, "attached_clients"], True),
             "running_containers[0].attached_clients"),
            ("clients string", setp(["running_containers", 0, "attached_clients"], "1"),
             "running_containers[0].attached_clients"),
            ("agents string", setp(["sandboxes", 0, "agents"], "claude"),
             "sandboxes[0].agents"),
            ("agents mixed", setp(["sandboxes", 0, "agents"], ["claude", 1]),
             "sandboxes[0].agents[1]"),
            ("started_at int", setp(["running_containers", 0, "started_at"], 0),
             "running_containers[0].started_at"),
        ]
        for label, mutate, path in cases:
            with self.subTest(label):
                d = load("light-two-sessions.json")
                out = mutate(d)
                if out is not None:
                    d = out
                with self.assertRaises(ShapeError) as cm:
                    parse_doc(d)
                self.assertEqual(cm.exception.path, path)
                self.assertEqual(cm.exception.kind, "bad-shape")
                self.assertTrue(str(cm.exception).startswith(path))

    def test_unused_entries_not_validated(self):
        base = parse_print_state(raw("light-two-sessions.json"))
        d = load("light-two-sessions.json")
        g = d["running_containers"][1]
        g["attached_clients"] = "x"
        g["sandbox"] = 5
        d["sandboxes"].append(dict(copy.deepcopy(d["sandboxes"][0]),
                                   name="unjoined-9999ffff", agents=5))
        self.assertEqual(parse_doc(d), base)


class PurityTest(unittest.TestCase):
    def test_same_bytes_same_result(self):
        r = raw("light-two-sessions.json")
        self.assertEqual(parse_print_state(r), parse_print_state(r))

    def test_printstate_imports_no_io(self):
        src = (ROOT.parent / "tidepool" / "printstate.py").read_text(encoding="utf-8")
        mods = set()
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Import):
                mods.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                mods.add(n.module or "")
        # Full module names: tidepool's own imports are listed exactly.
        self.assertLessEqual(mods, {"__future__", "dataclasses", "json", "typing",
                                    "tidepool.containerpath"})  # pure (step 15)

    def test_all_errors_are_print_state_errors(self):
        for e in (NotJSONError, UnsupportedSchemaError, ShapeError):
            self.assertTrue(issubclass(e, PrintStateError))


class FixtureHygieneTest(unittest.TestCase):
    def test_fixtures_use_placeholder_paths_and_hosts(self):
        import re
        files = sorted(FIX.glob("*.json"))
        self.assertGreaterEqual(len(files), 5)

        def walk(v):
            if isinstance(v, dict):
                for x in v.values():
                    yield from walk(x)
            elif isinstance(v, list):
                for x in v:
                    yield from walk(x)
            elif isinstance(v, str):
                yield v
        for f in files:
            with self.subTest(f.name):
                parse_print_state(f.read_bytes())
                d = json.loads(f.read_bytes())
                for s in walk(d):
                    if s.startswith(("/Users/", "/home/")):
                        # /home/sandy is sandy's fixed in-container user (step 15).
                        self.assertTrue(s.startswith(
                            ("/Users/user/", "/home/user/", "/home/sandy/")), s)
                if d["host_id"] is not None:
                    self.assertRegex(d["host_id"], r"^host-[a-z]$")


if __name__ == "__main__":
    unittest.main()
