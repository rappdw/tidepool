import ast
import json
import re
import unittest
from datetime import timedelta, timezone
from pathlib import Path

from tidepool.listing import exit_status, render_list, short_workspace

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
UTC5 = timezone(timedelta(hours=-5))


def six():
    return json.loads((FIX / "merge" / "document-six-hosts.json").read_text("utf-8"))


def session(**kw):
    s = {"host": "host-a", "sandbox": "x-1", "workspace_path": "/home/user/p",
         "workspace_exists": True, "agents": ["claude"], "attached_clients": 0,
         "started_at": "2026-12-01T08:00:00Z", "updated_at": None,
         "last_used_at": None, "container": None}
    s.update(kw)
    return s


def host(alias="host-a", **kw):
    h = {"alias": alias, "status": "ok", "error": None, "host_id": None,
         "host_id_source": None, "docker_reachable": True, "unattachable": [],
         "warnings": []}
    h.update(kw)
    return h


def doc(hosts, sessions):
    return {"schema_version": 1, "generated_at": "2026-12-07T12:00:00Z",
            "hosts": hosts, "sessions": sessions}


class ListingTest(unittest.TestCase):
    def test_golden_six_hosts(self):
        out, err = render_list(six(), tz=UTC5)
        self.assertEqual(out, (FIX / "list" / "six-hosts.stdout.txt").read_text("utf-8"))
        self.assertEqual(err, (FIX / "list" / "six-hosts.stderr.txt").read_text("utf-8"))

    def test_nulls_shown_as_unknown(self):
        d = doc([host()], [
            session(sandbox="a", agents=None, attached_clients=None, started_at=None),
            session(sandbox="b", agents=[], attached_clients=0),
        ])
        out, _ = render_list(d, tz=timezone.utc)
        lines = out.splitlines()
        self.assertEqual(lines[1].split(), ["a", "host-a", "~/p", "unknown", "unknown", "unknown"])
        self.assertEqual(lines[2].split()[:5], ["b", "host-a", "~/p", "none", "0"])
        self.assertNotIn("!", out)
        self.assertNotIn("None", out)

    def test_no_legend_without_attached_clients(self):
        out, _ = render_list(doc([host()], [session()]), tz=timezone.utc)
        self.assertNotIn("displace", out)
        self.assertTrue(out.endswith("\n"))

    def test_legend_with_attached_clients(self):
        out, _ = render_list(doc([host()], [session(attached_clients=1)]), tz=timezone.utc)
        self.assertIn("1 !", out)
        self.assertIn("the last attach wins", out)

    def test_no_sessions_message(self):
        out, err = render_list(doc([host()], []))
        self.assertEqual((out, err), ("no running sessions\n", ""))

    def test_short_workspace(self):
        for path, want in [("/Users/user/dev/x", "~/dev/x"), ("/home/user", "~"),
                           ("/srv/x", "/srv/x"), ("/home/user/", "~/"),
                           ("/homey/user/x", "/homey/user/x")]:
            with self.subTest(path):
                self.assertEqual(short_workspace(path), want)

    def test_control_characters_are_escaped(self):
        d = doc([host(), host("host-b", status="error", docker_reachable=None,
                              error={"kind": "x", "message": "bad\x07bell"})],
                [session(workspace_path="/srv/a\x1b[2Jb")])
        out, err = render_list(d, tz=timezone.utc)
        self.assertIn("/srv/a\\x1b[2Jb", out)
        self.assertNotIn("\x1b", out)
        self.assertIn("bad\\x07bell", err)
        self.assertNotIn("\x07", err)

    def test_refuses_unknown_document_version(self):
        d = six()
        d["schema_version"] = 2
        with self.assertRaises(ValueError) as cm:
            render_list(d)
        self.assertEqual(str(cm.exception),
                         "tidepool document schema_version 2; this tidepool reads 1")

    def test_exit_status(self):
        self.assertEqual(exit_status(doc([host()], [])), 0)
        self.assertEqual(exit_status(doc([host(), host("b", status="error")], [])), 1)
        self.assertEqual(exit_status(doc([host(docker_reachable=False)], [])), 0)
        self.assertEqual(exit_status(six()), 1)

    def test_docker_and_warnings_lines(self):
        _, err = render_list(doc([host(docker_reachable=False, warnings=["w1"])], []))
        self.assertEqual(
            err,
            "tidepool: host-a: Docker is not reachable on this host; its sessions are unknown\n"
            "tidepool: host-a: warning: w1\n")

    def test_new_fixtures_use_placeholders(self):
        for sub in ("gather", "list"):
            for p in (FIX / sub).iterdir():
                text = p.read_text("utf-8")
                for m in re.finditer(r"/(?:Users|home)/[^/\s]*", text):
                    self.assertIn(m.group(0), ("/Users/user", "/home/user"), p.name)
                for m in re.finditer(r"\bhost-\S*", text):
                    self.assertRegex(m.group(0), r"^host-[a-z]", p.name)

    def test_listing_imports_no_io(self):
        tree = ast.parse((ROOT / "tidepool" / "listing.py").read_text("utf-8"))
        mods = set()
        names = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                mods.add(n.module)
            elif isinstance(n, ast.Name):
                names.add(n.id)
            elif isinstance(n, ast.Attribute):
                names.add(n.attr)
        self.assertLessEqual(
            mods, {"__future__", "datetime", "re", "typing", "tidepool.utctime"})
        for bad in ("open", "print", "now", "environ"):
            self.assertNotIn(bad, names)


if __name__ == "__main__":
    unittest.main()
