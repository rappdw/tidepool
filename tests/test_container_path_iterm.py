import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tidepool.iterm import dumps_json, interp_escape, render_iterm, usable_container_path

from tests.fakes import FakeHosts, fixture_file
from tests.test_iterm import doc, session
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent
CMD = ["/usr/local/bin/tidepool"]
PLAIN = "/usr/local/bin/tidepool open -- host-a /home/user/dev/s \\1"


def render(sessions, **kw):
    return render_iterm(doc(sessions), tidepool_command=CMD, **kw)


def with_value(value, **kw):
    s = session()
    s["container_workspace_path"] = value
    return render([s], **kw)


def text_of(rendered):
    (p,) = rendered.profiles["Profiles"]
    return p["Semantic History"]["text"]


class RenderTest(unittest.TestCase):
    def test_option_text(self):
        r = with_value("/home/sandy/dev/zork")
        self.assertEqual(
            text_of(r),
            "/usr/local/bin/tidepool open --container-path=/home/sandy/dev/zork "
            "-- host-a /home/user/dev/s \\1")

    def test_option_order_with_config_and_path(self):
        r = with_value("/home/sandy/dev/zork", config_path="/c/t.conf",
                       path_env="/opt/bin:/usr/bin")
        self.assertEqual(
            text_of(r),
            "/usr/bin/env PATH=/opt/bin:/usr/bin /usr/local/bin/tidepool open "
            "--config=/c/t.conf --container-path=/home/sandy/dev/zork "
            "-- host-a /home/user/dev/s \\1")

    def test_quoting(self):
        for value in ("/home/sandy/dev/my proj", "/home/sandy/it's", "/home/sandy/a\\b"):
            word = "--container-path=" + value
            by_hand = interp_escape(" ".join(
                shlex.quote(w) for w in CMD + ["open", word, "--", "host-a",
                                               "/home/user/dev/s"])) + " \\1"
            text = text_of(with_value(value))
            self.assertEqual(text, by_hand, value)
            body = text[:-3].replace("\\\\", "\\")
            self.assertIn(word, shlex.split(body))

    def test_root_value(self):
        self.assertIn("--container-path=/", text_of(with_value("/")))
        self.assertEqual(
            text_of(with_value("/")),
            "/usr/local/bin/tidepool open --container-path=/ -- host-a "
            "/home/user/dev/s \\1")

    def test_null_absent_identical(self):
        absent = render([session()])
        null = with_value(None)
        invalid = with_value("rel")
        self.assertEqual(dumps_json(absent.profiles), dumps_json(null.profiles))
        self.assertEqual(dumps_json(absent.profiles), dumps_json(invalid.profiles))
        self.assertEqual(text_of(absent), PLAIN)

    def test_non_string_is_dropped(self):
        self.assertEqual(text_of(with_value(7)), PLAIN)

    def test_unsafe_value_dropped_not_profile(self):
        for v in ("/home/sandy/a$$b", "/home/sandy/a\\1b", "/home/sandy/a\x1bb"):
            r = with_value(v)
            self.assertEqual(len(r.profiles["Profiles"]), 1, v)
            self.assertEqual(r.skipped, [], v)
            self.assertNotIn("--container-path", text_of(r), v)
            self.assertEqual(text_of(r), PLAIN, v)
        self.assertIsNone(usable_container_path({}))

    def test_only_semantic_history_changes(self):
        sess = []
        for i, v in enumerate(("/home/sandy/dev/a", "/", None)):
            s = session(sandbox="s-%d" % i, path="/home/user/dev/s%d" % i)
            s["container_workspace_path"] = v
            sess.append(s)
        with_v = render(sess)
        none = []
        for s in sess:
            s = dict(s)
            s["container_workspace_path"] = None
            none.append(s)
        without = render(none)
        self.assertEqual(with_v.layout, without.layout)
        a, b = with_v.profiles["Profiles"], without.profiles["Profiles"]
        for pa, pb in zip(a, b):
            pa, pb = dict(pa), dict(pb)
            ha, hb = pa.pop("Semantic History"), pb.pop("Semantic History")
            self.assertEqual(pa, pb)
            if "--container-path" in ha["text"]:
                self.assertNotEqual(ha, hb)
        self.assertNotEqual(a[0]["Semantic History"], b[0]["Semantic History"])
        self.assertEqual(a[2]["Semantic History"], b[2]["Semantic History"])


SPEC = fixture_file("print-state/light-container-path.json")
TOOL = shlex.quote(sys.executable) + " -m tidepool"


class CliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.profiles = self.fh.root / "iTerm2" / "DynamicProfiles"
        self.state = self.fh.root / "state"
        self.fh.add_remote("host-a", stdout_file=SPEC)
        self.cfg = self.fh.write_config("[host host-a]\n")
        self.code_bin = self.fh.root / "codebin"
        self.code_bin.mkdir()
        self.code_log = self.fh.root / "code.log"
        code = self.code_bin / "code"
        code.write_text(
            "#!%s\nimport json, os, sys\n"
            "open(os.environ['CODE_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
            % sys.executable)
        code.chmod(code.stat().st_mode | stat.S_IXUSR)

    def run_iterm(self):
        return run_tidepool(
            ["iterm", "--config", self.cfg, "--profiles-dir", str(self.profiles),
             "--state-dir", str(self.state), "--tidepool-command", TOOL],
            self.fh.env(TZ="UTC", PATH=str(self.code_bin) + os.pathsep
                        + self.fh.env()["PATH"]))

    def texts(self):
        data = json.loads((self.profiles / "tidepool.json").read_text("utf-8"))
        return {p["Guid"]: p["Semantic History"]["text"] for p in data["Profiles"]}, data

    def by_name(self):
        _, data = self.texts()
        out = {}
        for p in data["Profiles"]:
            title = p["Custom Tab Title"].split(":", 1)[1]
            out["spaced" if title == "my proj" else title] = p["Semantic History"]["text"]
        return out

    def test_iterm_writes_option(self):
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.by_name()
        self.assertEqual(len(t), 16)
        self.assertIn("--container-path=/home/sandy/dev/zork ", t["zork"])
        self.assertIn("'--container-path=/home/sandy/dev/my proj'", t["spaced"])
        self.assertIn("--container-path=/ ", t["root"])
        for n in ("nulled", "absent", "relative", "dotdot", "dot", "empty",
                  "trailing", "control", "c1", "number", "list", "surrogate", "blank"):
            self.assertNotIn("--container-path", t[n], n)
        self.assertIn("relative-5a5a5a05: container_workspace_path is not understood",
                      r.stderr)

    def test_semantic_history_round_trip(self):
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.by_name()["zork"]
        self.assertTrue(text.endswith(" \\1"))
        line = text[:-3].replace("\\\\", "\\")
        line += " " + shlex.quote("/home/sandy/dev/zork/src/x.py:7")
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.fh.home),
               "CODE_LOG": str(self.code_log)}
        p = subprocess.run(["/bin/sh", "-c", line], cwd=str(ROOT), env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        calls = [json.loads(x) for x in self.code_log.read_text().splitlines()]
        self.assertEqual(calls, [["--remote", "ssh-remote+host-a", "-g",
                                  "/home/user/dev/zork/src/x.py:7"]])


if __name__ == "__main__":
    unittest.main()
