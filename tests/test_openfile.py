import json
import os
import re
import shlex
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from tidepool.openfile import (
    CODE_FALLBACKS,
    Target,
    code_argv,
    document_argv,
    notify_argv,
    notify_failure,
    is_document,
    find_code,
    OPEN_COMMAND,
    parse_clicked,
    parse_url,
    resolve,
    url_argv,
)

from tests.test_list_cli import run_tidepool


class ParseTest(unittest.TestCase):
    def test_paths_and_positions(self):
        cases = [
            ("docs/MAC-CHECKS.md", Target("docs/MAC-CHECKS.md")),
            ("README.md", Target("README.md")),
            ("tidepool/iterm.py:42", Target("tidepool/iterm.py", 42)),
            ("tidepool/iterm.py:42:7", Target("tidepool/iterm.py", 42, 7)),
            ("`docs/MAC-CHECKS.md`", Target("docs/MAC-CHECKS.md")),
            ("`docs/MAC-CHECKS.md`,", Target("docs/MAC-CHECKS.md")),
            ("(tidepool/cli.py:12).", Target("tidepool/cli.py", 12)),
            ("\"a/b c.txt\"", Target("a/b c.txt")),
            ("docs/DESIGN.md:", Target("docs/DESIGN.md")),
            ("/home/user/dev/x/y.py", Target("/home/user/dev/x/y.py")),
            ("./run", Target("./run")),
            ("~/notes.md", Target("~/notes.md")),
            ("f(x).py", Target("f(x).py")),
        ]
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_clicked(text), want)

    def test_not_paths(self):
        for text in ("", "the", "`", "...", ".", "..", ":12", "https://example.com/a.md",
                     "a\x1bb.md", "a\nb.md", "word,"):
            with self.subTest(text=text):
                self.assertIsNone(parse_clicked(text))


class UrlTest(unittest.TestCase):
    def test_urls(self):
        u = "https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh"
        for text, want in [
            (u, u),
            ("`%s`," % u, u),
            ("(%s)." % u, u),
            ("<http://example.com/a?b=1&c=2#x>", "http://example.com/a?b=1&c=2#x"),
            ("HTTPS://EXAMPLE.COM", "HTTPS://EXAMPLE.COM"),
            ("https://en.wikipedia.org/wiki/Foo_(bar)", "https://en.wikipedia.org/wiki/Foo_(bar)"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse_url(text), want)

    def test_not_urls(self):
        for text in ("docs/MAC-CHECKS.md", "ftp://example.com/x", "https://",
                     "https://a b", "https://a\x1bb", "see https://x.y"):
            with self.subTest(text=text):
                self.assertIsNone(parse_url(text))

    def test_url_argv(self):
        self.assertEqual(url_argv("https://example.com/"),
                         [OPEN_COMMAND, "https://example.com/"])
        self.assertEqual(OPEN_COMMAND, "/usr/bin/open")


class ResolveTest(unittest.TestCase):
    def test_relative_joins_workspace(self):
        t = resolve(Target("docs/A.md", 3), "/home/user/dev/proj", local=False, home="/h")
        self.assertEqual(t, Target("/home/user/dev/proj/docs/A.md", 3))

    def test_dot_dot_normalised(self):
        t = resolve(Target("../other/x.py"), "/home/user/dev/proj", local=False, home="/h")
        self.assertEqual(t.path, "/home/user/dev/other/x.py")

    def test_absolute_kept(self):
        t = resolve(Target("/etc/hosts.txt"), "/w", local=False, home="/h")
        self.assertEqual(t.path, "/etc/hosts.txt")

    def test_home_only_local(self):
        self.assertEqual(resolve(Target("~/n.md"), "/w", local=True, home="/Users/user").path,
                         "/Users/user/n.md")
        self.assertIsNone(resolve(Target("~/n.md"), "/w", local=False, home="/Users/user"))


class CodeTest(unittest.TestCase):
    def test_remote_argv(self):
        self.assertEqual(
            code_argv("/c/code", Target("/w/a.py", 4, 2), "host-b", local=False),
            ["/c/code", "--remote", "ssh-remote+host-b", "-g", "/w/a.py:4:2"])

    def test_local_argv(self):
        self.assertEqual(code_argv("/c/code", Target("/w/a.py"), "mac", local=True),
                         ["/c/code", "-g", "/w/a.py"])

    def test_find_code_on_path_then_fallbacks(self):
        self.assertEqual(find_code({"PATH": "/p"}, which=lambda n, path: "/p/code",
                                   exists=lambda p: False), "/p/code")
        self.assertEqual(find_code({"PATH": "/p"}, which=lambda n, path: None,
                                   exists=lambda p: p == CODE_FALLBACKS[-1]),
                         CODE_FALLBACKS[-1])
        self.assertIsNone(find_code({}, which=lambda n, path: None, exists=lambda p: False))


class DocumentTest(unittest.TestCase):
    def test_office_and_pdf_are_documents(self):
        for p in ("/w/a.docx", "/w/b.PPTX", "/w/c.xlsx", "/w/d.xls", "/w/e.pdf",
                  "/w/f.doc", "/w/g.key", "/w/h.Numbers", "/w/i.html", "/w/j.HTM"):
            with self.subTest(p=p):
                self.assertTrue(is_document(p))

    def test_text_and_code_are_not(self):
        for p in ("/w/a.md", "/w/b.txt", "/w/c.py", "/w/d.csv", "/w/Makefile",
                  "/w/docx", "/w/.pdf.d/x.json", "/w/k.xhtml", "/w/l.css", "/w/m.js"):
            with self.subTest(p=p):
                self.assertFalse(is_document(p))

    def test_document_argv(self):
        self.assertEqual(document_argv("/w/a b.docx"), [OPEN_COMMAND, "/w/a b.docx"])


class NotifyTest(unittest.TestCase):
    def test_message_is_an_argument_not_script(self):
        msg = 'open: /w/a "b" \'c\' \\ d: no such file'
        argv = notify_argv("/usr/bin/osascript", msg)
        self.assertEqual(argv[0], "/usr/bin/osascript")
        self.assertEqual(argv[-1], msg)
        script = " ".join(argv[1:-1])
        self.assertNotIn("/w/a", script)
        self.assertIn("item 1 of argv", script)

    def test_control_characters_and_length(self):
        argv = notify_argv("osascript", "a\nb\x1b[31mc")
        self.assertEqual(argv[-1], "a b [31mc")
        long = notify_argv("osascript", "x" * 1000)[-1]
        self.assertEqual(len(long), 240)
        self.assertTrue(long.endswith("..."))

    def test_no_osascript_is_quiet(self):
        ran = []
        shown = notify_failure("m", {"PATH": "/nowhere"}, which=lambda n, path: None,
                               run=lambda *a, **k: ran.append(a))
        self.assertFalse(shown)
        self.assertEqual(ran, [])

    def test_runner_failure_is_ignored(self):
        def boom(*a, **k):
            raise OSError("no")
        self.assertFalse(notify_failure("m", {"PATH": "/x"}, which=lambda n, path: "/x/osascript",
                                        run=boom))

    def test_runs_found_osascript(self):
        ran = []
        shown = notify_failure("m", {"PATH": "/x"}, which=lambda n, path: "/x/osascript",
                               run=lambda argv, **k: ran.append(argv))
        self.assertTrue(shown)
        self.assertEqual(ran, [notify_argv("/x/osascript", "m")])


class CliTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "ws"
        (self.ws / "docs").mkdir(parents=True)
        (self.ws / "docs" / "A.md").write_text("x")
        self.cfg = self.root / "t.conf"
        self.cfg.write_text("[host host-b]\n\n[host mac]\nlocal = yes\n")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "code.log"
        code = self.bin / "code"
        code.write_text(
            "#!%s\nimport json, os, sys\n"
            "open(os.environ['CODE_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "sys.exit(int(os.environ.get('CODE_EXIT', '0')))\n"
            % sys.executable)
        code.chmod(code.stat().st_mode | stat.S_IXUSR)
        # A fake osascript, alone in its own folder so a test can have it
        # without the fake code.
        self.nbin = self.root / "nbin"
        self.nbin.mkdir()
        self.nlog = self.root / "notify.log"
        osa = self.nbin / "osascript"
        osa.write_text(
            "#!%s\nimport json, os, sys\n"
            "open(os.environ['NOTIFY_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
            % sys.executable)
        osa.chmod(osa.stat().st_mode | stat.S_IXUSR)

    def run_open(self, host, text, *extra, path=None, code_exit=0):
        if path is None:
            path = os.pathsep.join([str(self.bin), str(self.nbin), "/usr/bin:/bin"])
        else:
            path = str(self.nbin) + os.pathsep + path
        env = {"PATH": path, "HOME": str(self.root), "CODE_LOG": str(self.log),
               "NOTIFY_LOG": str(self.nlog), "CODE_EXIT": str(code_exit)}
        return run_tidepool(["open", "--config", str(self.cfg)] + list(extra)
                            + ["--", host, str(self.ws), text], env)

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def notified(self):
        """The message of each notification shown."""
        if not self.nlog.exists():
            return []
        return [json.loads(x)[-1] for x in self.nlog.read_text().splitlines()]

    def check_remote_copy(self, text, base):
        sbin = self.root / "sbin"
        sbin.mkdir()
        ssh = sbin / "ssh"
        ssh.write_text("#!/bin/sh\nexit 99\n")
        ssh.chmod(ssh.stat().st_mode | stat.S_IXUSR)
        tmpdir = self.root / "tmpdir"
        tmpdir.mkdir()
        env = {"PATH": os.pathsep.join([str(sbin), str(self.bin), str(self.nbin),
                                        "/usr/bin:/bin"]),
               "HOME": str(self.root), "CODE_LOG": str(self.log),
               "NOTIFY_LOG": str(self.nlog), "TMPDIR": str(tmpdir)}
        r = run_tidepool(["open", "--config", str(self.cfg), "--print", "--",
                          "host-b", str(self.ws), text], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 3, r.stdout)
        self.assertTrue(lines[0].startswith(
            shlex.quote(str(ssh)) + " -n -T -o BatchMode=yes"), lines[0])
        m = re.fullmatch(re.escape("copy to " + str(tmpdir) + "/tidepool-open/host-b/")
                         + "[0-9a-f]{16}/" + re.escape(base), lines[1])
        self.assertIsNotNone(m, lines[1])
        self.assertEqual(lines[2], "/usr/bin/open " + lines[1][len("copy to "):])
        self.assertEqual(self.calls(), [])
        self.assertEqual(list(tmpdir.iterdir()), [])

    def test_failure_is_notified(self):
        r = self.run_open("mac", "docs/missing.md")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        missing = str(self.ws / "docs" / "missing.md")
        self.assertEqual(self.notified(), ["open: %s: no such file" % missing])
        self.assertEqual(self.calls(), [])

    def test_unknown_host_is_notified(self):
        r = self.run_open("host-z", "docs/A.md")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(self.notified()), 1)
        self.assertIn("no host host-z", self.notified()[0])

    def test_code_failure_is_notified_with_its_status(self):
        r = self.run_open("host-b", "docs/A.md", code_exit=3)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.notified(), ["open: code exited with status 3"])

    def test_success_is_not_notified(self):
        r = self.run_open("host-b", "docs/A.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.notified(), [])

    def test_print_is_not_notified(self):
        r = self.run_open("mac", "docs/missing.md", "--print")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        self.assertEqual(self.notified(), [])

    def test_code_missing_is_notified(self):
        if any(os.path.exists(c) for c in CODE_FALLBACKS):
            self.skipTest("a real VS Code is installed here")
        r = self.run_open("host-b", "docs/A.md", path="/usr/bin:/bin")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(self.notified()), 1)
        self.assertIn("`code` command was not found", self.notified()[0])

    def test_remote_runs_code_with_remote(self):
        r = self.run_open("host-b", "`docs/B.md:9`,")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [["--remote", "ssh-remote+host-b", "-g",
                                         str(self.ws / "docs" / "B.md") + ":9"]])

    def test_local_runs_code_without_remote(self):
        r = self.run_open("mac", "docs/A.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [["-g", str(self.ws / "docs" / "A.md")]])

    def test_local_missing_file_not_opened(self):
        r = self.run_open("mac", "docs/missing.md")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_not_a_path_does_nothing(self):
        r = self.run_open("host-b", "hello")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not a path", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_print_only(self):
        r = self.run_open("host-b", "a b/c.md", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "%s --remote ssh-remote+host-b -g '%s'\n"
                         % (self.bin / "code", self.ws / "a b" / "c.md"))
        self.assertEqual(self.calls(), [])

    def test_url_goes_to_browser_not_code(self):
        for host in ("host-b", "mac"):
            with self.subTest(host=host):
                r = self.run_open(host, "`https://example.com/a.md`,", "--print")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "/usr/bin/open https://example.com/a.md\n")
        self.assertEqual(self.calls(), [])

    def test_local_document_opens_in_default_app(self):
        (self.ws / "docs" / "Plan.docx").write_text("x")
        r = self.run_open("mac", "docs/Plan.docx", "--print", path="/usr/bin:/bin")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "/usr/bin/open %s\n" % (self.ws / "docs" / "Plan.docx"))
        self.assertEqual(self.calls(), [])

    def test_local_html_opens_in_browser(self):
        (self.ws / "forge-options-slides.html").write_text("<p>x</p>")
        r = self.run_open("mac", "forge-options-slides.html:3", "--print", path="/usr/bin:/bin")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "/usr/bin/open %s\n" % (self.ws / "forge-options-slides.html"))
        self.assertEqual(self.calls(), [])

    def test_remote_html_is_copied_not_code(self):
        self.check_remote_copy('site/index.html', 'index.html')

    def test_local_missing_document_not_opened(self):
        r = self.run_open("mac", "docs/missing.xlsx", "--print")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_remote_document_is_copied_not_code(self):
        self.check_remote_copy('docs/Deck.pptx', 'Deck.pptx')

    def test_unknown_host(self):
        r = self.run_open("host-z", "docs/A.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no host host-z", r.stderr)

    def test_code_missing(self):
        if any(os.path.exists(c) for c in CODE_FALLBACKS):
            self.skipTest("a real VS Code is installed here")
        r = self.run_open("host-b", "docs/A.md", path="/usr/bin:/bin")
        self.assertEqual(r.returncode, 1)
        self.assertIn("`code` command was not found", r.stderr)


if __name__ == "__main__":
    unittest.main()
