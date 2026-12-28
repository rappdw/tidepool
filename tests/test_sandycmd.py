"""`tidepool/sandycmd.py`: selectors, the envelope, the support check, the
stderr tail and the question. Pure."""

import io
import unittest
from pathlib import Path

from tidepool.config import Config
from tidepool.hosts import Host
from tidepool.restart import RESTART_SUPPORT
from tidepool.sandycmd import (
    EnvelopeError, SelectionError, ask_yes, parse_selection, read_envelope,
    stderr_tail, support_problem,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "restart"
CONFIG = Config("/tmp/x.conf", (Host("host-a"), Host("host-b"), Host("host-c")), 5.0)


def parse(all_hosts=False, hosts=(), names=()):
    return parse_selection(CONFIG, all_hosts, hosts, names, command="restart")


class SelectionTest(unittest.TestCase):
    def message(self, **kw):
        with self.assertRaises(SelectionError) as cm:
            parse(**kw)
        return cm.exception.message

    def test_none_is_an_error(self):
        m = self.message()
        for part in ("--all", "--host H", "HOST:NAME", "nothing was restarted"):
            self.assertIn(part, m)

    def test_all_exclusive(self):
        for kw in ({"hosts": ["host-a"]}, {"names": ["host-a:web"]}):
            self.assertEqual(
                self.message(all_hosts=True, **kw),
                "restart: --all cannot be combined with --host or HOST:NAME")

    def test_all_names_every_host(self):
        sel = parse(all_hosts=True)
        self.assertEqual(sel.whole, {"host-a", "host-b", "host-c"})
        self.assertEqual([h.alias for h in sel.hosts], ["host-a", "host-b", "host-c"])

    def test_union_dedup(self):
        sel = parse(hosts=["host-c", "host-c"],
                    names=["host-a:web", "host-c:api", "host-a:web"])
        self.assertEqual([h.alias for h in sel.hosts], ["host-a", "host-c"])
        self.assertEqual(sel.whole, {"host-c"})
        self.assertEqual(sel.names, (("host-a", "web"), ("host-c", "api")))

    def test_name_splits_at_first_colon(self):
        self.assertEqual(parse(names=["host-a:a:b"]).names, (("host-a", "a:b"),))

    def test_not_host_name(self):
        for text in ("web", ":web", "host-a:", ""):
            self.assertEqual(self.message(names=[text]),
                             "restart: %r is not HOST:NAME" % text)

    def test_unknown_host(self):
        self.assertEqual(
            self.message(hosts=["nope"]),
            "/tmp/x.conf: no host nope; configured hosts: host-a, host-b, host-c")
        self.assertIn("no host nope;", self.message(names=["nope:web"]))


def schema(name):
    return (FIXTURES / name).read_bytes()


def support(raw):
    return support_problem(raw, RESTART_SUPPORT, "restart")


class SupportTest(unittest.TestCase):
    def test_2_16_is_supported(self):
        self.assertIsNone(support(schema("schema-2.16.json")))

    def test_membership_not_version(self):
        self.assertIsNone(support(schema("schema-label-old.json")))
        self.assertIn("lists no sub-options for --update-sessions",
                      support(schema("schema-label-new-no-subopts.json")))

    def test_each_missing_piece(self):
        self.assertIn("lists no sub-options", support(schema("schema-2.15.json"))
                      )
        self.assertEqual(support(schema("schema-no-json.json")),
                         "sandy's --update-sessions does not accept --json")
        self.assertEqual(support(schema("schema-no-workspace.json")),
                         "sandy's --restart does not accept --workspace")

    def test_no_restart_command(self):
        raw = (b'{"schema_version":4,"cli_flags":[7,{"name":"--update-sessions",'
               b'"sub_options":["--dry-run","--json"]}]}')
        self.assertEqual(
            support(raw),
            "sandy's --print-schema has no --restart command (it is new in "
            "sandy 2.16.0)")

    def test_unknown_schema(self):
        self.assertEqual(
            support(schema("schema-v5.json")),
            "sandy --print-schema reported schema_version 5; tidepool supports "
            "schema_version 4")
        self.assertIn("no schema_version", support(b"{}"))
        self.assertIn("schema_version True", support(b'{"schema_version":true}'))

    def test_unreadable(self):
        noisy = support(b"Welcome!\n" + schema("schema-2.16.json"))
        self.assertIn("could not be read", noisy)
        self.assertIn("Welcome!", noisy)
        self.assertIn("cli_flags is not a list",
                      support(b'{"schema_version":4,"cli_flags":{}}'))
        self.assertIn(
            "--update-sessions's sub_options is not a list of names",
            support(b'{"schema_version":4,"cli_flags":[{"name":'
                    b'"--update-sessions","sub_options":"--json"}]}'))


class EnvelopeTest(unittest.TestCase):
    def test_results(self):
        self.assertEqual(
            read_envelope(b'{"schema_version":4,"results":[1],"new":2}\n', "--restart"),
            [1])

    def test_empty_is_no_document(self):
        for raw in (b"", b"  \n\n"):
            self.assertIsNone(read_envelope(raw, "--restart"))

    def test_refused(self):
        good = b'{"schema_version":4,"results":[]}'
        for raw, part in (
            (b"motd\n" + good, "motd"),
            (good + b"\n" + good, "not a single JSON document"),
            (b'{"schema_version":4,"results":[NaN]}', "NaN"),
            (b"\xff" + good, "UTF-8"),
            (b"[]", "not a JSON object"),
            (b'{"schema_version":5,"results":[]}', "schema_version 5"),
            (b'{"results":[]}', "no schema_version"),
            (b'{"schema_version":4,"results":{}}', "results is not a list"),
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(EnvelopeError) as cm:
                    read_envelope(raw, "--restart")
                self.assertIn(part, cm.exception.message)


class TailTest(unittest.TestCase):
    def test_last_three_lines(self):
        self.assertEqual(stderr_tail(b"one\n\ntwo\n  three \nfour\n\n"),
                         "two / three / four")

    def test_empty(self):
        self.assertEqual(stderr_tail(b"\n  \n"), "(no error output)")

    def test_printable_and_bounded(self):
        self.assertEqual(stderr_tail(b"\x1b[31mred\x07"), "\\x1b[31mred\\x07")
        long = stderr_tail(b"a" * 1000 + b"END")
        self.assertEqual(len(long), 303)
        self.assertTrue(long.startswith("...") and long.endswith("END"))


class AskTest(unittest.TestCase):
    def ask(self, answer):
        out = io.StringIO()
        return ask_yes("Go? ", lambda: answer, out), out.getvalue()

    def test_yes_only_for_y_or_yes(self):
        for answer in ("y", "yes", "Y", " YES "):
            self.assertEqual(self.ask(answer), (True, "Go? "))
        for answer in ("", "n", "no", "ye", "yess", "ok"):
            self.assertIs(self.ask(answer)[0], False, answer)

    def test_end_of_input(self):
        self.assertEqual(self.ask(None), (None, "Go? \n"))


if __name__ == "__main__":
    unittest.main()
