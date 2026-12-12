"""The workspace picker of `tidepool start` (steps/12-workspace-picker.md)."""

import io
import json
import unittest
from datetime import timezone
from pathlib import Path

from tidepool.hosts import Host
from tidepool.merge import HostError, HostResult
from tidepool.start import (
    Cancelled, KnownWorkspace, KnownWorkspaces, choose_workspace, known_workspaces,
    render_workspace_list,
)

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
UTC = timezone.utc
HOST = Host("host-a")
D = "/home/user/dev/"


def feeder(*answers):
    it = iter(answers)
    return lambda: next(it, None)


def result(rel, alias="host-a"):
    return HostResult.from_output(alias, (FIX / rel).read_bytes())


GA = result("groups/host-a.json")
GA_PATHS = [D + p for p in ("forge/api", "forge/web", "notes", "recipes", "sandy",
                            "sandy-plugins", "sandy-ui", "tidepool", "zork")]


class KnownTest(unittest.TestCase):
    def test_fixture_order_by_path_and_marks(self):
        k = known_workspaces(result("start/picker-host.json"))
        self.assertIsNone(k.error)
        self.assertIs(k.docker_reachable, True)
        self.assertEqual([(w.path, w.last_used_at, w.running) for w in k.workspaces], [
            (D + "alpha", "2026-12-05T09:00:00Z", True),
            (D + "beta", "2026-12-06T07:30:00Z", True),
            (D + "delta", "2026-12-05T09:00:00Z", False),
            (D + "eps", None, False),
            (D + "gamma", "2026-12-05T17:00:00Z", False),
            (D + "zeta", None, False),
        ])

    def test_groups_fixture(self):
        k = known_workspaces(GA)
        self.assertEqual([w.path for w in k.workspaces], GA_PATHS)
        running = {w.path for w in k.workspaces if w.running is True}
        self.assertEqual(running, {D + "tidepool", D + "sandy", D + "sandy-ui", D + "notes"})
        self.assertTrue(all(w.running is False for w in k.workspaces
                            if w.path not in running))

    def test_docker_unreachable_running_unknown(self):
        k = known_workspaces(result("groups/host-b.json", "host-b"))
        self.assertIs(k.docker_reachable, False)
        self.assertEqual([w.path for w in k.workspaces], [
            D + "blog", D + "sandy-ui", "/home/user/work/acme/app",
            "/home/user/work/acme/sandy-ui", "/home/user/work/acme/site"])
        self.assertTrue(all(w.running is None for w in k.workspaces))

    def test_error_result(self):
        k = known_workspaces(HostResult("host-a", error=HostError("timeout", "no answer")))
        self.assertEqual((k.error, k.workspaces, k.docker_reachable),
                         ("no answer", (), None))

    def test_no_sandboxes(self):
        doc = {"schema_version": 4, "host_id": "host-a", "host_id_source": "hostname",
               "docker_reachable": True, "sandboxes": [], "running_containers": []}
        k = known_workspaces(HostResult.from_output("host-a", json.dumps(doc).encode()))
        self.assertEqual((k.error, k.workspaces), (None, ()))


def doc_result(*entries):
    sbs = [{"name": "n%d-5a5a000%d" % (i, i), "workspace_path": path,
            "workspace_exists": True, "agents": ["claude"], "last_used_at": t}
           for i, (path, t) in enumerate(entries)]
    doc = {"schema_version": 4, "host_id": "host-a", "host_id_source": "hostname",
           "docker_reachable": True, "sandboxes": sbs, "running_containers": []}
    return HostResult.from_output("host-a", json.dumps(doc).encode())


class MergeTieTest(unittest.TestCase):
    OLD, NEW = "2026-12-01T08:00:00Z", "2026-12-06T07:30:00Z"

    def times(self, *entries):
        return [(w.path, w.last_used_at)
                for w in known_workspaces(doc_result(*entries)).workspaces]

    def test_duplicate_keeps_newest_older_first(self):
        self.assertEqual(self.times((D + "b/", self.OLD), (D + "b", self.NEW)),
                         [(D + "b", self.NEW)])

    def test_duplicate_keeps_newest_newer_first(self):
        self.assertEqual(self.times((D + "b", self.NEW), (D + "b/", self.OLD)),
                         [(D + "b", self.NEW)])

    def test_duplicate_known_time_beats_unknown_either_order(self):
        self.assertEqual(self.times((D + "b", None), (D + "b/", self.OLD)),
                         [(D + "b", self.OLD)])
        self.assertEqual(self.times((D + "b", self.OLD), (D + "b/", None)),
                         [(D + "b", self.OLD)])

    def test_case_ignored_then_code_point(self):
        t = self.OLD
        self.assertEqual(
            [p for p, _ in self.times((D + "b", t), (D + "B", t), (D + "a", None),
                                      (D + "C", self.NEW))],
            [D + "a", D + "B", D + "b", D + "C"])

    def test_equal_times_ordered_by_path(self):
        t = self.OLD
        self.assertEqual(self.times((D + "c", t), (D + "a", t), (D + "b", t)),
                         [(D + "a", t), (D + "b", t), (D + "c", t)])

    def test_equal_unknown_times_ordered_by_path(self):
        self.assertEqual(self.times((D + "c", None), (D + "a", None), (D + "b", None)),
                         [(D + "a", None), (D + "b", None), (D + "c", None)])

    def test_all_filtered_out_falls_back_to_path_prompt(self):
        res = doc_result(("dev/relative", self.OLD), (D + "../x", self.OLD))
        out = io.StringIO()
        got = choose_workspace(HOST, lambda h: res, feeder("/home/user/p"), out, UTC)
        self.assertEqual(got, "/home/user/p")
        self.assertIn("  sandy knows no existing workspace on host-a\n"
                      "Workspace on host-a (absolute path): ", out.getvalue())


class RenderTest(unittest.TestCase):
    EXPECTED = (
        "Workspaces on host-a (by path, with when each was last used):\n"
        "  1  /home/user/dev/forge/api      2026-12-02 10:00\n"
        "  2  /home/user/dev/forge/web      2026-12-03 10:00\n"
        "  3  /home/user/dev/notes          unknown           running\n"
        "  4  /home/user/dev/recipes        2026-10-01 10:00\n"
        "  5  /home/user/dev/sandy          2026-12-01 10:00  running\n"
        "  6  /home/user/dev/sandy-plugins  2026-11-01 10:00\n"
        "  7  /home/user/dev/sandy-ui       2026-11-20 10:00  running\n"
        "  8  /home/user/dev/tidepool       2026-12-04 10:00  running\n"
        "  9  /home/user/dev/zork           2026-09-15 10:00\n"
        "  0  another path\n")

    def test_exact_text_groups_fixture(self):
        self.assertEqual(render_workspace_list(known_workspaces(GA), UTC), self.EXPECTED)

    def test_docker_line(self):
        text = render_workspace_list(
            known_workspaces(result("groups/host-b.json", "host-b")), UTC)
        lines = text.splitlines()
        self.assertEqual(lines[1], "  (Docker is not reachable on host-b, so running "
                                   "sessions are not marked)")
        self.assertFalse(any(l.endswith("running") for l in lines[2:]))

    def test_width_ten_or_more(self):
        ws = tuple(KnownWorkspace("/w/%02d" % i, None, False) for i in range(12))
        lines = render_workspace_list(KnownWorkspaces("host-a", ws, None, True), UTC
                                      ).splitlines()
        self.assertTrue(lines[1].startswith("   1  /w/00"))
        self.assertTrue(lines[12].startswith("  12  /w/11"))
        self.assertEqual(lines[-1], "   0  another path")

    def test_control_characters_escaped(self):
        k = KnownWorkspaces("ho\x1bst", (KnownWorkspace("/a", None, False),), None, True)
        text = render_workspace_list(k, UTC)
        self.assertNotIn("\x1b", text)
        self.assertIn("ho", text)


class ReadmeTest(unittest.TestCase):
    def test_example_block_is_what_the_code_prints(self):
        ws = (KnownWorkspace(D + "forge/web", "2026-12-03T10:00:00Z", False),
              KnownWorkspace(D + "notes", None, False),
              KnownWorkspace(D + "tidepool", "2026-12-04T10:00:00Z", True))
        want = ("Asking host-a for its workspaces...\n"
                + render_workspace_list(KnownWorkspaces("host-a", ws, None, True), UTC)
                + "Workspace [0-3, or a path]: ")
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        start = text.index("```text\nAsking host-a")
        block = text[start + len("```text\n"):text.index("```\n", start + 8)]
        self.assertEqual(block, want + "\n")


class ChooseTest(unittest.TestCase):
    def go(self, answers, res=GA, host=HOST):
        out = io.StringIO()
        calls = []

        def fetch(h):
            calls.append((h, out.getvalue()))
            return res
        got = choose_workspace(host, fetch, feeder(*answers), out, UTC)
        return got, out.getvalue(), calls

    def test_asking_line_before_fetch(self):
        _, _, calls = self.go(["1"])
        self.assertEqual(len(calls), 1)
        self.assertIs(calls[0][0], HOST)
        self.assertTrue(calls[0][1].endswith("Asking host-a for its workspaces...\n"))

    def test_number_returns_path(self):
        self.assertEqual(self.go(["5"])[0], D + "sandy")

    def test_number_with_spaces(self):
        self.assertEqual(self.go([" 2 "])[0], D + "forge/web")

    def test_zero_asks_path(self):
        got, out, _ = self.go(["0", "/home/user//x/"])
        self.assertEqual(got, "/home/user/x")
        self.assertIn("Workspace on host-a (absolute path): ", out)

    def test_typed_absolute_path(self):
        got, out, _ = self.go(["/home/user/dev/new/"])
        self.assertEqual(got, "/home/user/dev/new")
        self.assertNotIn("(absolute path)", out)

    def test_typed_relative_refused_and_reasked(self):
        got, out, _ = self.go(["dev/x", "2"])
        self.assertEqual(got, D + "forge/web")
        self.assertIn("  not an absolute path: it must start with /\n"
                      "Workspace [0-9, or a path]: ", out)
        self.assertEqual(out.count("Workspaces on host-a"), 1)

    def test_out_of_range_and_empty(self):
        got, out, _ = self.go(["10", "", "8"])
        self.assertEqual(got, D + "tidepool")
        self.assertEqual(
            out.count("  type a number from 0 to 9, or an absolute path\n"), 2)

    def test_running_choice_noted(self):
        note = "already has a running session on host-a; starting it again leaves it as it is"
        self.assertIn(note, self.go(["8"])[1])
        self.assertNotIn(note, self.go(["2"])[1])
        got, out, _ = self.go(["/home/user/dev/sandy/"])
        self.assertEqual(got, D + "sandy")
        self.assertIn(note, out)

    def test_failed_host_falls_back(self):
        res = HostResult("host-a", error=HostError("timeout", "no answer within 10 seconds"))
        got, out, _ = self.go(["/home/user/p"], res)
        self.assertEqual(got, "/home/user/p")
        self.assertEqual(out, (
            "Asking host-a for its workspaces...\n"
            "  could not list the workspaces on host-a: no answer within 10 seconds\n"
            "Workspace on host-a (absolute path): "))

    def test_empty_list_falls_back(self):
        doc = {"schema_version": 4, "host_id": "host-a", "host_id_source": "hostname",
               "docker_reachable": True, "sandboxes": [], "running_containers": []}
        res = HostResult.from_output("host-a", json.dumps(doc).encode())
        got, out, _ = self.go(["/home/user/p"], res)
        self.assertEqual(got, "/home/user/p")
        self.assertIn("  sandy knows no existing workspace on host-a\n"
                      "Workspace on host-a (absolute path): ", out)

    def test_cancel_at_list(self):
        with self.assertRaises(Cancelled):
            self.go([])

    def test_keyboard_interrupt_propagates(self):
        read = []

        def fetch(h):
            raise KeyboardInterrupt

        def readline():
            read.append(1)
            return "1"
        with self.assertRaises(KeyboardInterrupt):
            choose_workspace(HOST, fetch, readline, io.StringIO(), UTC)
        self.assertEqual(read, [])


if __name__ == "__main__":
    unittest.main()
