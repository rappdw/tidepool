"""Unit tests of tidepool/start.py and the start additions to hosts.py.

Prompts run against StringIO; read_line runs against a real pipe.
"""

import io
import os
import unittest
from pathlib import Path

from tidepool import start
from tidepool.config import parse_config
from tidepool.hosts import START_SSH_OPTIONS, Host, sandy_argv, start_args
from tidepool.start import (
    GROUP, NONE, RULES, Cancelled, GroupChoice, ask_group, ask_host, ask_workspace,
    exit_status, outcome_message, read_line, rules_line, workspace_problem,
)

FIX = Path(__file__).resolve().parent / "fixtures" / "start" / "tidepool.conf"
CONFIG = parse_config(FIX.read_text("utf-8"), "/tmp/c.conf")
REMOTE = Host("host-a")
LOCAL = Host("mac", local=True)


def feeder(*answers):
    it = iter(answers)
    return lambda: next(it, None)


class HostsTest(unittest.TestCase):
    def test_start_args(self):
        self.assertEqual(start_args("/w"), ["--start", "--workspace", "/w"])

    def test_remote_argv_exact(self):
        argv = sandy_argv(REMOTE, start_args("/home/user/it's"),
                          ssh_options=START_SSH_OPTIONS, env={})
        self.assertEqual(argv, [
            "ssh", "-t", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "-o", "ConnectTimeout=15", "host-a",
            "~/.local/bin/sandy --start --workspace '/home/user/it'\"'\"'s'"])

    def test_local_argv(self):
        argv = sandy_argv(LOCAL, start_args("/w"), ssh_options=START_SSH_OPTIONS,
                          env={"HOME": "/Users/user"})
        self.assertEqual(argv, ["/Users/user/.local/bin/sandy", "--start",
                                "--workspace", "/w"])


class ReadLineTest(unittest.TestCase):
    def test_stops_at_newline(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        os.write(w, b"2\nrest")
        os.close(w)
        self.assertEqual(read_line(r), "2")
        self.assertEqual(os.read(r, 100), b"rest")

    def test_eof_none(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        os.close(w)
        self.assertIsNone(read_line(r))

    def test_last_line_without_newline(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        os.write(w, "café".encode("utf-8"))
        os.close(w)
        self.assertEqual(read_line(r), "café")


class PromptUnitTest(unittest.TestCase):
    def test_workspace_problems(self):
        cases = [
            ("", "a workspace is needed"),
            ("/a/b\x07", "the path has a control character"),
            ("a/b", "not an absolute path: it must start with /"),
            ("~/x", "not an absolute path: it must start with /"),
            ("/a/../b", "the path has a . or .. part; give it without them"),
            ("/a/./b", "the path has a . or .. part; give it without them"),
            ("/home/user/dev/x", None),
            ("/home/user/dev/x/", None),
            ("/home/user/.hidden", None),
        ]
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(workspace_problem(text), want)

    def test_ask_host_by_number_and_name(self):
        hosts = (Host("host-a"), Host("host-b"), Host("mac", local=True))
        out = io.StringIO()
        got = ask_host(hosts, feeder("9", "x", "2"), out)
        self.assertEqual(got.alias, "host-b")
        self.assertEqual(
            out.getvalue(),
            "Hosts:\n  1  host-a\n  2  host-b\n  3  mac (this machine)\n"
            "Host [1-3]: "
            "  type a number from 1 to 3, or a host's name\nHost [1-3]: "
            "  type a number from 1 to 3, or a host's name\nHost [1-3]: ")
        self.assertEqual(ask_host(hosts, feeder(" mac "), io.StringIO()).alias, "mac")

    def test_ask_workspace_normalises_and_repeats(self):
        out = io.StringIO()
        got = ask_workspace(REMOTE, feeder("rel/path", "", "/home/user//dev/x/"), out)
        self.assertEqual(got, "/home/user/dev/x")
        self.assertEqual(
            out.getvalue(),
            "Workspace on host-a (absolute path): "
            "  not an absolute path: it must start with /\n"
            "Workspace on host-a (absolute path): "
            "  a workspace is needed\n"
            "Workspace on host-a (absolute path): ")

    def test_group_menu_text(self):
        out = io.StringIO()
        got = ask_group(CONFIG, "/home/user/dev/sandy-x", feeder(""), out)
        self.assertEqual(got, GroupChoice(RULES))
        self.assertEqual(
            out.getvalue(),
            "Groups:\n"
            "  1  by the match rules (default): sandy\n"
            "  2  none\n"
            "  3  sandy/ui\n"
            "  4  sandy\n"
            "  5  research\n"
            "Group [1-5, Enter for 1]: ")

    def test_group_menu_no_rules_result(self):
        out = io.StringIO()
        ask_group(CONFIG, "/home/user/dev/other", feeder("2"), out)
        self.assertIn("(default): no group\n", out.getvalue())

    def test_group_choices(self):
        w = "/home/user/dev/other"
        self.assertEqual(ask_group(CONFIG, w, feeder("2"), io.StringIO()),
                         GroupChoice(NONE))
        self.assertEqual(ask_group(CONFIG, w, feeder("5"), io.StringIO()),
                         GroupChoice(GROUP, ("research",)))
        self.assertEqual(ask_group(CONFIG, w, feeder("sandy/ui"), io.StringIO()),
                         GroupChoice(GROUP, ("sandy", "ui")))
        out = io.StringIO()
        self.assertEqual(ask_group(CONFIG, w, feeder("0", "nope", "1"), out),
                         GroupChoice(RULES))
        self.assertEqual(out.getvalue().count("  type a number from 1 to 5\n"), 2)

    def test_no_groups_skips_question(self):
        cfg = parse_config("[host host-a]\n", "c")
        out = io.StringIO()
        self.assertEqual(ask_group(cfg, "/w", feeder(), out), GroupChoice(RULES))
        self.assertEqual(out.getvalue(), "")

    def test_earlier_group_asked_again(self):
        out = io.StringIO()
        # sandy-ui is claimed by group sandy/ui, which comes before group sandy
        got = ask_group(CONFIG, "/home/user/dev/sandy-ui", feeder("4", "3"), out)
        self.assertEqual(got, GroupChoice(GROUP, ("sandy", "ui")))
        self.assertIn(
            "  tidepool: group sandy/ui comes before group sandy in /tmp/c.conf and "
            "matches /home/user/dev/sandy-ui", out.getvalue())

    def test_cancel_at_each_prompt(self):
        with self.assertRaises(Cancelled):
            ask_host((REMOTE,), feeder(), io.StringIO())
        with self.assertRaises(Cancelled):
            ask_workspace(REMOTE, feeder(), io.StringIO())
        with self.assertRaises(Cancelled):
            ask_group(CONFIG, "/w", feeder(), io.StringIO())

    def test_rules_line(self):
        w = "/home/user/dev/sandy-x"
        self.assertEqual(rules_line(CONFIG, w, GroupChoice(RULES)),
                         "tidepool: the match rules put %s in group sandy" % w)
        self.assertEqual(
            rules_line(CONFIG, "/home/user/dev/o", GroupChoice(RULES)),
            "tidepool: /home/user/dev/o matches no group's rules, so it is ungrouped")
        self.assertEqual(
            rules_line(CONFIG, w, GroupChoice(NONE)),
            "tidepool: no group chosen; the match rules put %s in group sandy" % w)
        self.assertEqual(
            rules_line(CONFIG, "/o", GroupChoice(NONE)),
            "tidepool: no group chosen; /o matches no group's rules, so it is "
            "ungrouped")
        self.assertIsNone(rules_line(CONFIG, w, GroupChoice(GROUP, ("sandy",))))
        nogroups = parse_config("[host host-a]\n", "c")
        self.assertIsNone(rules_line(nogroups, w, GroupChoice(RULES)))


class OutcomeTest(unittest.TestCase):
    def test_table(self):
        w = "/home/user/dev/p"
        a = "host-a"
        remote = {
            0: "tidepool: host-a: started /home/user/dev/p; the session is ready to attach",
            1: "tidepool: host-a: sandy could not start /home/user/dev/p (exit 1); see "
               "its message above: check that the folder exists on host-a and that "
               "Docker is running there",
            6: "tidepool: host-a: sandy refused to start /home/user/dev/p (exit 6) and "
               "left nothing running; its message above names the cause, such as an "
               "approval not given, a refused workspace (a home folder) or an agent "
               "login (run sandy --login AGENT on host-a)",
            7: "tidepool: host-a: the session for /home/user/dev/p is crash-looping "
               "(exit 7); see sandy's message above",
            8: "tidepool: host-a: sandy timed out starting /home/user/dev/p (exit 8); "
               "the session may still be running: check with tidepool list before "
               "starting it again",
            9: "tidepool: host-a: the named Claude session for /home/user/dev/p did "
               "not come up (exit 9); its container is left running: attach to it to "
               "see why",
            255: "tidepool: host-a: ssh could not connect or authenticate (exit 255); "
                 "check that ssh host-a works in a terminal",
            127: "tidepool: host-a: ssh exited with status 127: is sandy at "
                 "~/.local/bin/sandy on host-a? (set sandy = PATH in [host host-a])",
            -15: "tidepool: host-a: ssh was killed by signal 15; anything already "
                 "started on host-a keeps running, and starting again is safe",
            3: "tidepool: host-a: the start exited with status 3; see the message above",
        }
        for rc, want in remote.items():
            with self.subTest(host="remote", rc=rc):
                self.assertEqual(outcome_message(REMOTE, w, rc), want)
        for rc in (0, 1, 6, 7, 8, 9):
            with self.subTest(host="local", rc=rc):
                self.assertEqual(outcome_message(LOCAL, w, rc),
                                 remote[rc].replace(a, "mac"))
        self.assertEqual(
            outcome_message(LOCAL, w, 255),
            "tidepool: mac: the start exited with status 255; see the message above")
        self.assertEqual(
            outcome_message(LOCAL, w, 127),
            "tidepool: mac: the start exited with status 127; see the message above")
        self.assertEqual(
            outcome_message(LOCAL, w, -9),
            "tidepool: mac: sandy was killed by signal 9; anything already started on "
            "mac keeps running, and starting again is safe")

    def test_control_characters_not_printed(self):
        self.assertNotIn("\x1b", outcome_message(Host("h\x1b"), "/w\x1b", 0))

    def test_exit_status(self):
        self.assertEqual([exit_status(x) for x in (0, 6, 255, -2, -15)],
                         [0, 6, 255, 130, 143])


if __name__ == "__main__":
    unittest.main()
