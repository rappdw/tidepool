import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_list_cli import run_tidepool

CP = "/home/sandy/dev/proj"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "ws"
        (self.ws / "src").mkdir(parents=True)
        (self.ws / "src" / "x.py").write_text("x")
        (self.ws / "r.docx").write_text("x")
        self.cfg = self.root / "t.conf"
        self.cfg.write_text("[host host-b]\n\n[host mac]\nlocal = yes\n")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "code.log"
        self.nlog = self.root / "notify.log"
        for name, var in (("code", "CODE_LOG"), ("osascript", "NOTIFY_LOG")):
            f = self.bin / name
            f.write_text(
                "#!%s\nimport json, os, sys\n"
                "open(os.environ[%r], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                % (sys.executable, var))
            f.chmod(f.stat().st_mode | stat.S_IXUSR)

    def run_open(self, host, text, *extra):
        env = {"PATH": str(self.bin) + os.pathsep + "/usr/bin:/bin",
               "HOME": str(self.root), "CODE_LOG": str(self.log),
               "NOTIFY_LOG": str(self.nlog)}
        return run_tidepool(["open", "--config", str(self.cfg)] + list(extra)
                            + ["--", host, str(self.ws), text], env)

    def printed(self, host, text, cp=CP, *extra):
        r = self.run_open(host, text, "--print", "--container-path=" + cp, *extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def goto(self, host, text, cp=CP):
        out = self.printed(host, text, cp)
        self.assertIn("-g ", out)
        return out.split("-g ", 1)[1]

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text().splitlines()]


class RemoteTest(Base):
    def test_equal_and_under(self):
        ws = str(self.ws)
        self.assertEqual(self.goto("host-b", CP), ws)
        self.assertEqual(self.goto("host-b", CP + "/src/x.py"), ws + "/src/x.py")

    def test_position_kept(self):
        ws = str(self.ws)
        self.assertEqual(self.goto("host-b", CP + "/src/x.py:12"), ws + "/src/x.py:12")
        self.assertEqual(self.goto("host-b", CP + "/src/x.py:12:3"), ws + "/src/x.py:12:3")

    def test_wrapped(self):
        self.assertEqual(self.goto("host-b", "`%s/a.py:3`," % CP), str(self.ws) + "/a.py:3")

    def test_full_command(self):
        out = self.printed("host-b", CP + "/src/x.py:5")
        self.assertEqual(out, "%s --remote ssh-remote+host-b -g %s/src/x.py:5"
                         % (self.bin / "code", self.ws))

    def test_sibling_not_mapped(self):
        self.assertEqual(self.goto("host-b", "/home/sandy/dev/proj/x", "/home/sandy/dev/p"),
                         "/home/sandy/dev/proj/x")

    def test_outside_not_mapped(self):
        self.assertEqual(self.goto("host-b", "/tmp/x.log"), "/tmp/x.log")
        self.assertEqual(self.goto("host-b", "/home/sandy/.claude/settings.json"),
                         "/home/sandy/.claude/settings.json")

    def test_relative_as_before(self):
        self.assertEqual(self.goto("host-b", "src/x.py"), str(self.ws) + "/src/x.py")

    def test_root_value(self):
        self.assertEqual(self.goto("host-b", "/src/x.py", "/"), str(self.ws) + "/src/x.py")

    def test_dotdot_out(self):
        self.assertEqual(self.goto("host-b", CP + "/../other/x"), "/home/sandy/dev/other/x")

    def test_no_option_passes_container_path_through(self):
        r = self.run_open("host-b", CP + "/x.py", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip().endswith("-g " + CP + "/x.py"))


class LocalTest(Base):
    def test_mapped_before_checks(self):
        ws = str(self.ws)
        self.assertEqual(self.goto("mac", CP + "/src/x.py:4"), ws + "/src/x.py:4")
        out = self.printed("mac", CP + "/r.docx")
        self.assertEqual(out, "/usr/bin/open " + ws + "/r.docx")

    def test_missing_mapped(self):
        r = self.run_open("mac", CP + "/missing.py", "--print", "--container-path=" + CP)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        self.assertIn(str(self.ws / "missing.py"), r.stderr)

    def test_without_option_is_today(self):
        r = self.run_open("mac", CP + "/src/x.py", "--print")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        self.assertIn(CP + "/src/x.py", r.stderr)

    def test_root_sibling_outside(self):
        self.assertEqual(self.goto("mac", "/src/x.py", "/"), str(self.ws) + "/src/x.py")
        r = self.run_open("mac", "/home/sandy/dev/proj/x", "--print",
                          "--container-path=/home/sandy/dev/p")
        self.assertEqual(r.returncode, 1)
        self.assertIn("/home/sandy/dev/proj/x: no such file", r.stderr)
        r = self.run_open("mac", "/tmp/x.log", "--print", "--container-path=" + CP)
        self.assertIn("/tmp/x.log: no such file", r.stderr)

    def test_tilde_expanded_as_today(self):
        (self.root / "x").write_text("x")
        self.assertEqual(self.goto("mac", "~/x"), str(self.root / "x"))


class OptionTest(Base):
    def test_invalid_values_exit_2(self):
        for v, reason in (("rel", "not an absolute path"), ("/a/", "ends with /"),
                          ("/a/../b", "has an empty, . or .. component"),
                          ("", "not an absolute path"),
                          ("/a\x01b", "contains a control character")):
            r = self.run_open("host-b", "x.py", "--print", "--container-path=" + v)
            self.assertEqual(r.returncode, 2, v)
            self.assertIn("open: --container-path must be an absolute path as sandy "
                          "reports it (%s), not " % reason, r.stderr)
            self.assertEqual(r.stdout, "")
            self.assertEqual(self.calls(), [])

    def test_invalid_is_notified_on_click(self):
        r = self.run_open("host-b", "x.py", "--container-path=rel")
        self.assertEqual(r.returncode, 2)
        notes = [json.loads(x)[-1] for x in self.nlog.read_text().splitlines()]
        self.assertEqual(len(notes), 1)
        self.assertIn("--container-path must be an absolute path", notes[0])
        self.assertEqual(self.calls(), [])

    def test_url_not_mapped(self):
        out = self.printed("host-b", "https://example.com/x")
        self.assertEqual(out, "/usr/bin/open https://example.com/x")

    def test_help_lists_option(self):
        r = run_tidepool(["open", "--help"], {"PATH": "/usr/bin:/bin"})
        self.assertIn("--container-path", r.stdout)


if __name__ == "__main__":
    unittest.main()
