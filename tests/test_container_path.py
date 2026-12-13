import ast
import glob
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tidepool.carry import carry_forward, check_previous
from tidepool.containerpath import MAX_BYTES, container_path_problem, map_container_path
from tidepool.merge import HostError, HostResult, build_document
from tidepool.printstate import parse_print_state

from tests.fakes import FakeHosts, fixture_file
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "print-state"
NAME = "light-container-path.json"
RAW = (FIXTURES / NAME).read_bytes()
T0 = datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 12, 7, 13, 0, 0, tzinfo=timezone.utc)

# (index in running_containers, sandbox prefix, value, problem reason)
ROWS = [
    (0, "zork", "/home/sandy/dev/zork", None),
    (1, "root", "/", None),
    (2, "nulled", None, None),
    (3, "absent", None, None),
    (4, "relative", None, "not an absolute path"),
    (5, "dotdot", None, "has an empty, . or .. component"),
    (6, "dot", None, "has an empty, . or .. component"),
    (7, "empty", None, "has an empty, . or .. component"),
    (8, "trailing", None, "ends with /"),
    (9, "control", None, "contains a control character"),
    (10, "c1", None, "contains a control character"),
    (11, "number", None, "expected a string or null, got a number"),
    (12, "list", None, "expected a string or null, got a list"),
    (13, "surrogate", None, "not valid UTF-8"),
    (14, "blank", None, "not an absolute path"),
    (15, "spaced", "/home/sandy/dev/my proj", None),
]
WARNED = ["blank", "c1", "control", "dot", "dotdot", "empty", "list", "number",
          "relative", "surrogate", "trailing"]


def by_prefix(items, key):
    return {key(i).split("-")[0]: i for i in items}


def document():
    return build_document([HostResult.from_output("host-a", RAW)], T0)


class ParseTest(unittest.TestCase):
    def test_fixture_values(self):
        state = parse_print_state(RAW)
        got = by_prefix(state.sessions, lambda s: s.sandbox)
        self.assertEqual(len(got), 16)
        for idx, name, value, reason in ROWS:
            s = got[name]
            self.assertEqual(s.container_workspace_path, value, name)
            want = (None if reason is None else
                    "running_containers[%d].container_workspace_path: %s" % (idx, reason))
            self.assertEqual(s.container_workspace_problem, want, name)

    def test_fixture_host_is_ok(self):
        r = HostResult.from_output("host-a", RAW)
        self.assertIsNotNone(r.state)
        self.assertEqual(len(r.state.sessions), 16)

    def test_non_daemon_value_is_ignored(self):
        state = parse_print_state(RAW)
        self.assertEqual(state.unattachable, ())
        self.assertEqual(len(state.sessions), 16)

    def test_old_fixtures_have_none(self):
        files = sorted(glob.glob(str(FIXTURES / "*.json")))
        self.assertGreater(len(files), 4)
        for f in files:
            if f.endswith(NAME):
                continue
            try:
                state = parse_print_state(Path(f).read_bytes())
            except Exception:
                continue
            for s in state.sessions:
                self.assertIsNone(s.container_workspace_path, f)
                self.assertIsNone(s.container_workspace_problem, f)


class ValidatorTest(unittest.TestCase):
    def test_valid(self):
        for v in ("/", "/a", "/home/sandy/dev/zork", "/home/sandy/dev/café",
                  "/" + "a" * 4095):
            self.assertIsNone(container_path_problem(v), v)

    def test_each_reason(self):
        cases = [
            ("/x/\ud800/", "not valid UTF-8"),
            ("/" + "é" * 2048, "longer than 4096 bytes"),
            ("/" + "a" * 4096, "longer than 4096 bytes"),
            ("\x07", "contains a control character"),
            ("\x7f", "contains a control character"),
            ("\x85", "contains a control character"),
            ("/a\x00", "contains a control character"),
            ("", "not an absolute path"),
            ("a/b", "not an absolute path"),
            ("/a/", "ends with /"),
            ("/a/./b", "has an empty, . or .. component"),
            ("/a/../b", "has an empty, . or .. component"),
            ("/a//b", "has an empty, . or .. component"),
            ("/..", "has an empty, . or .. component"),
        ]
        self.assertEqual(MAX_BYTES, 4096)
        for value, reason in cases:
            self.assertEqual(container_path_problem(value), reason, repr(value))

    def test_module_imports(self):
        tree = ast.parse((ROOT / "tidepool" / "containerpath.py").read_text("utf-8"))
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                mods.add(n.module)
        self.assertLessEqual(mods, {"posixpath", "typing", "__future__"})


class MapTest(unittest.TestCase):
    CP = "/home/sandy/dev/proj"
    WS = "/Users/user/dev/proj"

    def m(self, path, cp=None, ws=None):
        return map_container_path(path, cp or self.CP, ws or self.WS)

    def test_under_the_workspace(self):
        self.assertEqual(self.m(self.CP), self.WS)
        self.assertEqual(self.m(self.CP + "/src/x.py"), self.WS + "/src/x.py")
        self.assertEqual(self.m(self.CP + "/"), self.WS)
        self.assertEqual(self.m(self.CP + "/./src/x"), self.WS + "/src/x")
        self.assertEqual(self.m(self.CP + "/src//x"), self.WS + "/src/x")
        self.assertEqual(self.m(self.CP + "/a/../b"), self.WS + "/b")
        self.assertEqual(self.m("/" + self.CP + "/x"), self.WS + "/x")

    def test_not_mapped(self):
        self.assertIsNone(self.m("/home/sandy/dev/projx/a"))
        self.assertIsNone(self.m("/home/sandy/dev/proj/x", cp="/home/sandy/dev/p",
                                 ws="/home/user/dev/p"))
        self.assertIsNone(self.m("/tmp/x"))
        self.assertIsNone(self.m("/home/sandy/.claude/s.json"))
        self.assertIsNone(self.m(self.CP + "/../other/x"))
        self.assertIsNone(self.m("src/x.py"))
        self.assertIsNone(self.m("~/x"))

    def test_root_value(self):
        self.assertEqual(self.m("/", cp="/"), self.WS)
        self.assertEqual(self.m("/src/x", cp="/"), self.WS + "/src/x")

    def test_root_workspace(self):
        self.assertEqual(self.m("/c/x", cp="/c", ws="/"), "/x")
        self.assertEqual(self.m("/c", cp="/c", ws="/"), "/")


class MergeTest(unittest.TestCase):
    def test_document_values(self):
        d = document()
        got = by_prefix(d["sessions"], lambda s: s["sandbox"])
        for _, name, value, _ in ROWS:
            s = got[name]
            self.assertEqual(s["container_workspace_path"], value, name)
            keys = list(s)
            self.assertEqual(keys[keys.index("activity") + 1], "container_workspace_path")
        self.assertEqual({n for n, s in got.items() if s["container_workspace_path"]},
                         {"zork", "root", "spaced"})

    def test_warnings_exact(self):
        d = document()
        host = d["hosts"][0]
        self.assertEqual(host["status"], "ok")
        reasons = {n: r for _, n, _, r in ROWS}
        idx = {n: i for i, n, _, _ in ROWS}
        sandboxes = {n: s["sandbox"] for n, s in
                     by_prefix(d["sessions"], lambda s: s["sandbox"]).items()}
        want = [
            "%s: container_workspace_path is not understood "
            "(running_containers[%d].container_workspace_path: %s); shown as unknown"
            % (sandboxes[n], idx[n], reasons[n])
            for n in WARNED
        ]
        self.assertEqual(host["warnings"], want)

    def test_list_json_carries_field(self):
        with FakeHosts() as fh:
            fh.add_remote("host-a", stdout_file=fixture_file("print-state/" + NAME))
            cfg = fh.write_config("[host host-a]\n")
            r = run_tidepool(["list", "--json", "--config", cfg], fh.env(TZ="UTC"))
        self.assertEqual(r.returncode, 0, r.stderr)
        got = by_prefix(json.loads(r.stdout)["sessions"], lambda s: s["sandbox"])
        self.assertEqual(got["zork"]["container_workspace_path"], "/home/sandy/dev/zork")
        self.assertIsNone(got["nulled"]["container_workspace_path"])


class CarryTest(unittest.TestCase):
    def prev(self):
        return document()

    def carried(self, prev):
        down = HostResult("host-a", error=HostError("unreachable", "no route"))
        d = build_document([down], T1)
        return carry_forward(d, prev, groups=(), display_name="workspace")

    def test_carried_is_null(self):
        out = self.carried(self.prev())
        self.assertEqual(len(out["sessions"]), 16)
        for s in out["sessions"]:
            self.assertIsNone(s["container_workspace_path"])
            keys = list(s)
            self.assertEqual(keys[keys.index("activity") + 1], "container_workspace_path")

    def test_previous_without_key(self):
        prev = self.prev()
        for s in prev["sessions"]:
            del s["container_workspace_path"]
        self.assertIsNone(check_previous(prev))
        out = self.carried(prev)
        self.assertEqual(len(out["sessions"]), 16)
        for s in out["sessions"]:
            self.assertIsNone(s["container_workspace_path"])


if __name__ == "__main__":
    unittest.main()
