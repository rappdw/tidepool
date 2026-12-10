import copy
import json
import unittest
from pathlib import Path

from tidepool.gather import gather
from tidepool.hosts import Host
from tidepool.merge import HostError, HostResult
from tidepool.printstate import Sandbox, parse_print_state
from tidepool.survey import SurveyedWorkspace, survey

from tests.fakes import FakeHosts, fixture_file

FIX = Path(__file__).resolve().parent / "fixtures"
TWO = FIX / "print-state" / "light-two-sessions.json"
DOCKER = FIX / "print-state" / "light-docker-unreachable.json"


def fixture_results():
    fh = FakeHosts()
    for n in ("host-a", "host-b", "host-m"):
        fh.add_remote(n, stdout_file=fixture_file("groups/%s.json" % n))
    fh.add_remote("host-c", exit=255,
                  stderr="ssh: connect to host host-c: Connection refused\n")
    try:
        return gather([Host(a) for a in ("host-a", "host-b", "host-m", "host-c")],
                      10.0, env=fh.env())
    finally:
        fh.__exit__(None, None, None)


def state(sandboxes, reachable=True):
    return parse_print_state(json.dumps({
        "schema_version": 4, "host_id": "h", "host_id_source": "env",
        "docker_reachable": reachable, "sandboxes": sandboxes,
        "running_containers": [] if reachable else None}).encode())


def sb(name, path, exists=True, used=None, **extra):
    d = {"name": name, "workspace_path": path, "workspace_exists": exists,
         "last_used_at": used}
    d.update(extra)
    return d


class SurveyTest(unittest.TestCase):
    def test_fixture_entries(self):
        s = survey(fixture_results())
        want = [
            ("/Users/user/dev/forge/cli", ("host-m",), "2026-12-06T10:00:00Z"),
            ("/Users/user/dev/forge/web/old", ("host-m",), "2026-07-01T10:00:00Z"),
            ("/Users/user/dev/sandy", ("host-m",), "2026-12-07T10:00:00Z"),
            ("/Users/user/scratch", ("host-m",), "2026-12-08T10:00:00Z"),
            ("/home/user/dev/blog", ("host-b",), "2026-08-01T10:00:00Z"),
            ("/home/user/dev/forge/api", ("host-a",), "2026-12-02T10:00:00Z"),
            ("/home/user/dev/forge/web", ("host-a",), "2026-12-03T10:00:00Z"),
            ("/home/user/dev/notes", ("host-a",), None),
            ("/home/user/dev/recipes", ("host-a",), "2026-10-01T10:00:00Z"),
            ("/home/user/dev/sandy", ("host-a",), "2026-12-01T10:00:00Z"),
            ("/home/user/dev/sandy-plugins", ("host-a",), "2026-11-01T10:00:00Z"),
            ("/home/user/dev/sandy-ui", ("host-a", "host-b"), "2026-12-05T10:00:00Z"),
            ("/home/user/dev/tidepool", ("host-a",), "2026-12-04T10:00:00Z"),
            ("/home/user/dev/zork", ("host-a",), "2026-09-15T10:00:00Z"),
            ("/home/user/work/acme/app", ("host-b",), "2026-08-03T10:00:00Z"),
            ("/home/user/work/acme/sandy-ui", ("host-b",), "2026-08-04T10:00:00Z"),
            ("/home/user/work/acme/site", ("host-b",), "2026-08-02T10:00:00Z"),
        ]
        self.assertEqual(list(s.workspaces),
                         [SurveyedWorkspace(*w) for w in want])
        self.assertEqual(s.answered, ("host-a", "host-b", "host-m"))
        self.assertEqual([(a, k) for a, k, _m in s.failed], [("host-c", "unreachable")])
        self.assertEqual(s.warnings, ())

    def test_normalises_and_dedupes(self):
        st = state([sb("a-1", "/home/user/x/"), sb("b-2", "/home/user/x")])
        s = survey([HostResult("h1", state=st)])
        self.assertEqual(list(s.workspaces),
                         [SurveyedWorkspace("/home/user/x", ("h1",), None)])

    def test_missing_workspace_and_legacy_skipped(self):
        st = state([sb("a-1", "/p/a", exists=False), sb("b-2", None, exists=None),
                    sb("c-3", "/p/c", exists=None)])
        self.assertEqual(survey([HostResult("h", state=st)]).workspaces, ())

    def test_problem_sandbox_warned_and_skipped(self):
        st = state([sb("a-1", "/p/a", exists="yes"), sb("b-2", "/p/b")])
        s = survey([HostResult("h", state=st)])
        self.assertEqual([w.path for w in s.workspaces], ["/p/b"])
        (alias, text), = s.warnings
        self.assertEqual(alias, "h")
        self.assertEqual(
            text, "sandboxes[0].workspace_exists: expected true, false or null, "
                  "got a string; that sandbox is left out")

    def test_failed_host_reported_with_message(self):
        r = HostResult("h", error=HostError("timeout", "no answer"))
        self.assertEqual(survey([r]).failed, (("h", "timeout", "no answer"),))

    def test_unreadable_time_is_unknown(self):
        st = state([sb("a-1", "/p/a", used="yesterday")])
        s = survey([HostResult("h", state=st)])
        self.assertIsNone(s.workspaces[0].last_used_at)
        self.assertEqual(s.warnings, ())


class ParseTest(unittest.TestCase):
    def test_all_sandboxes_listed(self):
        st = parse_print_state(TWO.read_bytes())
        self.assertEqual(len(st.sandboxes), 3)
        gamma = st.sandboxes[2]
        self.assertEqual((gamma.name, gamma.workspace_exists, gamma.problem),
                         ("gamma-3333cccc", False, None))
        self.assertEqual(gamma.workspace_path, "/home/user/dev/gamma")
        self.assertEqual(gamma.last_used_at is None, False)

    def test_docker_unreachable_keeps_sandboxes(self):
        d = json.loads(TWO.read_bytes())
        d["docker_reachable"] = False
        d["running_containers"] = None
        st = parse_print_state(json.dumps(d).encode())
        self.assertFalse(st.docker_reachable)
        self.assertEqual([s.name for s in st.sandboxes],
                         ["alpha-1111aaaa", "beta-2222bbbb", "gamma-3333cccc"])

    def test_bad_field_becomes_problem_not_error(self):
        d = json.loads(TWO.read_bytes())
        extra = dict(copy.deepcopy(d["sandboxes"][0]), name="unjoined-9999ffff",
                     workspace_exists="yes")
        d["sandboxes"].append(extra)
        st = parse_print_state(json.dumps(d).encode())
        bad = st.sandboxes[-1]
        self.assertEqual(bad.problem, "sandboxes[3].workspace_exists: expected "
                                      "true, false or null, got a string")
        self.assertIsNone(bad.workspace_exists)

    def test_empty_path_and_bad_time_are_problems(self):
        st = state([sb("a-1", ""), sb("b-2", "/p", used=5)])
        self.assertIn("workspace_path", st.sandboxes[0].problem)
        self.assertIsNone(st.sandboxes[0].workspace_path)
        self.assertIn("last_used_at", st.sandboxes[1].problem)

    def test_not_compared(self):
        a = state([sb("a-1", "/p/a")])
        b = state([sb("a-1", "/p/other")])
        self.assertEqual(a, b)
        self.assertEqual(a.sandboxes[0], Sandbox("a-1", "/p/a", True, None))


if __name__ == "__main__":
    unittest.main()
