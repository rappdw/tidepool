import json
import shlex
import sys
import unittest
from pathlib import Path

from tidepool.config import ConfigError, parse_config
from tidepool.iterm import activity_argv, render_iterm

from tests.fakes import FakeHosts, fixture_file
from tests.test_activity_parse import RAW, T0
from tests.test_iterm import CMD, doc, render, session
from tests.test_iterm_cli import TOOL
from tests.test_list_cli import run_tidepool
from tidepool.merge import HostResult, build_document

ACTIVITY = fixture_file("print-state/light-activity.json")


def merged():
    return build_document([HostResult.from_output("host-a", RAW)], T0)


def with_activity(summary, **kw):
    s = session(**kw)
    s["activity"] = {"summary": summary, "since": None, "sessions": None}
    return s


class RenderTest(unittest.TestCase):
    def test_suffix_per_state(self):
        for state in ("waiting", "working", "idle", "ended"):
            r = render(doc([with_activity(state, host="host-a", sandbox="zork")]))
            p = r.profiles["Profiles"][0]
            self.assertEqual(p["Name"], "zork · " + state)
            self.assertEqual(p["Custom Tab Title"], "host-a:zork · " + state)

    def test_unknown_has_no_suffix(self):
        d = merged()
        profiles = render(d).profiles["Profiles"]
        by = {p["Name"].split(" ")[0].split("-")[0]: p for p in profiles}
        for n in ("nulled", "absent", "empty", "odd", "broken", "badsub"):
            self.assertNotIn("·", by[n]["Name"], n)
            self.assertEqual(by[n]["Custom Tab Title"], "host-a:" + n, n)
        self.assertEqual(by["waiter"]["Name"], "waiter · waiting")
        self.assertEqual(by["badtime"]["Name"], "badtime · waiting")
        plain = render(doc([session(host="host-a", sandbox="zork")]))
        self.assertEqual(plain.profiles["Profiles"][0]["Name"], "zork")

    def test_attached_then_state(self):
        r = render(doc([with_activity("waiting", host="host-a", sandbox="zork", clients=1)]))
        p = r.profiles["Profiles"][0]
        self.assertEqual(p["Name"], "zork (attached) · waiting")
        self.assertEqual(p["Custom Tab Title"], "host-a:zork · waiting")

    def test_guids_and_commands_unchanged(self):
        d = merged()
        a = render(d)
        for s in d["sessions"]:
            s["activity"] = None
        b = render(d)
        keys = ("Guid", "Command", "Semantic History", "Tags")
        for x, y in zip(a.profiles["Profiles"], b.profiles["Profiles"]):
            for k in keys:
                self.assertEqual(x[k], y[k])
        self.assertEqual([t["guid"] for t in a.layout["tabs"]],
                         [t["guid"] for t in b.layout["tabs"]])

    def test_layout_title_is_base(self):
        d = doc([with_activity("waiting", host="host-a", sandbox="zork", clients=1)])
        r = render(d)
        t = r.layout["tabs"][0]
        self.assertEqual(t["title"], "host-a:zork")
        self.assertEqual(t["profile"], r.profiles["Profiles"][0]["Name"])
        self.assertEqual(list(t), ["guid", "profile", "group", "host", "sandbox", "title"])

    def test_title_escaped(self):
        r = render(doc([session(host="host-a", sandbox="x", name="a\\b")]))
        self.assertEqual(r.layout["tabs"][0]["title"], "host-a:a\\\\b")

    def test_layout_activity_keys_order(self):
        r = render(doc([session()]), path_env="/usr/bin", parent_profile="P",
                   start_argv=["s"], activity_poll=30, activity_argv=["a"],
                   refresh_argv=["r"])
        self.assertEqual(list(r.layout)[-6:], [
            "path", "parent_profile", "start_argv", "activity_poll",
            "activity_argv", "refresh_argv"])
        self.assertEqual(r.layout["activity_poll"], 30)

    def test_activity_argv_values(self):
        self.assertEqual(activity_argv(["t", "x"]), ["t", "x", "list", "--json"])
        self.assertEqual(activity_argv(["t"], "/c"), ["t", "list", "--json", "--config=/c"])

    def test_without_activity_args_no_keys(self):
        r = render(doc([session()]))
        self.assertNotIn("activity_poll", r.layout)
        self.assertNotIn("activity_argv", r.layout)

    def test_zero_is_written(self):
        r = render(doc([session()]), activity_poll=0, activity_argv=["a"])
        self.assertEqual(r.layout["activity_poll"], 0)


class ConfigTest(unittest.TestCase):
    def poll(self, value):
        text = "[host a]\n[iterm]\n" + ("" if value is None else "activity_poll = %s\n" % value)
        return parse_config(text, "x.conf").activity_poll

    def test_values(self):
        self.assertEqual(self.poll(None), 30)
        for v, n in (("0", 0), ("5", 5), ("3600", 3600), (" 30 ", 30)):
            self.assertEqual(self.poll(v), n)
        for v in ("4", "3601", "-1", "1.5", "abc", ""):
            with self.assertRaises(ConfigError) as cm:
                self.poll(v)
            self.assertEqual(
                str(cm.exception),
                "x.conf: [iterm]: activity_poll must be 0 (off) or a whole number "
                "of seconds from 5 to 3600, not %r" % v)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_remote("host-a", stdout_file=ACTIVITY)
        self.profiles = self.fh.root / "iTerm2" / "DynamicProfiles"
        self.state = self.fh.root / "state"

    def run_iterm(self, head=""):
        cfg = self.fh.write_config(head + "[host host-a]\n")
        r = run_tidepool(["iterm", "--config", cfg, "--profiles-dir", str(self.profiles),
                          "--state-dir", str(self.state), "--tidepool-command", TOOL],
                         self.fh.env(TZ="UTC"))
        return cfg, r

    def layout(self):
        return json.loads((self.state / "iterm-layout.json").read_text("utf-8"))

    def test_iterm_writes_activity(self):
        cfg, r = self.run_iterm()
        self.assertEqual(r.returncode, 0, r.stderr)
        profiles = json.loads((self.profiles / "tidepool.json").read_text("utf-8"))["Profiles"]
        names = {p["Name"] for p in profiles}
        self.assertIn("waiter · waiting", names)
        self.assertIn("ender · ended", names)
        self.assertIn("nulled", names)
        titles = {p["Custom Tab Title"] for p in profiles}
        self.assertIn("host-a:worker · working", titles)
        lay = self.layout()
        self.assertEqual(lay["activity_poll"], 30)
        self.assertEqual(lay["activity_argv"],
                         shlex.split(TOOL) + ["list", "--json", "--config=" + cfg])
        self.assertIn("broken-22222222: activity is not understood", r.stderr)

    def test_poll_zero(self):
        _, r = self.run_iterm("[iterm]\nactivity_poll = 0\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.layout()["activity_poll"], 0)


if __name__ == "__main__":
    unittest.main()
