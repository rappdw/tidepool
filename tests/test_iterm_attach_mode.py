import json
import shlex
import unittest
from pathlib import Path

from tidepool.cli import build_parser
from tidepool.config import ConfigError, parse_config
from tidepool.iterm import attach_argv, dumps_json

from tests.test_iterm import CMD, FIX, grouped, render, session
from tests.test_iterm_cli import Base

HOST = "[host host-a]\n"


def cfg(extra=""):
    return parse_config("[iterm]\n" + extra + "\n" + HOST, "/c.conf")


class ConfigTest(unittest.TestCase):
    def test_modes_load(self):
        self.assertEqual(cfg("attach = enter").attach, "enter")
        self.assertEqual(cfg("attach = select").attach, "select")
        self.assertEqual(parse_config(HOST, "/c.conf").attach, "enter")
        self.assertEqual(cfg("").attach, "enter")

    def test_bad_values_refused(self):
        for raw in ("Select", "SELECT", "", "on", "enter select", "selected"):
            with self.assertRaises(ConfigError, msg=raw) as cm:
                cfg("attach = " + raw)
            self.assertEqual(
                cm.exception.problem,
                "[iterm]: attach must be enter or select, not %r" % raw)


class RenderTest(unittest.TestCase):
    def test_enter_is_golden(self):
        r = render(grouped(), config_path=None, attach_mode="enter")
        self.assertEqual(
            dumps_json(r.profiles),
            (FIX / "iterm" / "profiles-grouped.json").read_text("utf-8"))
        self.assertEqual(
            dumps_json(r.layout),
            (FIX / "iterm" / "layout-grouped.json").read_text("utf-8"))

    def test_select_only_adds_option(self):
        enter = render(grouped(), attach_mode="enter")
        sel = render(grouped(), attach_mode="select")
        self.assertEqual(sel.layout, enter.layout)
        a, b = enter.profiles["Profiles"], sel.profiles["Profiles"]
        self.assertTrue(a)
        self.assertEqual(len(a), len(b))
        for pe, ps in zip(a, b):
            self.assertRegex(ps["Command"], r" --placeholder --on-select '?--name=")
            self.assertNotIn("--on-select", pe["Command"])
            self.assertEqual(ps["Command"].replace(" --on-select", ""), pe["Command"])
            rest = lambda p: {k: v for k, v in p.items() if k != "Command"}
            self.assertEqual(rest(ps), rest(pe))

    def test_select_command_parses(self):
        r = render(grouped(), attach_mode="select")
        for p in r.profiles["Profiles"]:
            words = shlex.split(p["Command"].replace("\\\\", "\\"))
            args = build_parser().parse_args(words[words.index("attach"):])
            self.assertTrue(args.on_select)
            self.assertTrue(args.placeholder)

    def test_unknown_mode_raises(self):
        with self.assertRaises(ValueError):
            render(grouped(), attach_mode="focus")

    def test_attach_argv_option_position(self):
        s = session()
        argv = attach_argv(CMD, s, on_select=True)
        self.assertEqual(argv[argv.index("--placeholder") + 1], "--on-select")
        self.assertNotIn("--on-select", attach_argv(CMD, s))


class CliTest(Base):
    def run_with(self, attach_line):
        head = "[iterm]\n" + attach_line + "\n" if attach_line is not None else ""
        r = self.run_iterm(self.config(head=head))
        self.assertEqual(r.returncode, 0, r.stderr)
        layout = json.loads((self.state / "iterm-layout.json").read_text("utf-8"))
        layout.pop("generated_at", None)
        return (self.profiles / "tidepool.json").read_text("utf-8"), layout, \
            [p["Command"] for p in self.profile_list()]

    def test_bad_value_exit_2(self):
        r = self.run_iterm(self.config(head="[iterm]\nattach = Select\n"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("[iterm]: attach must be enter or select, not 'Select'", r.stderr)
        self.assertFalse((self.profiles / "tidepool.json").exists())

    def test_enter_and_absent_identical(self):
        a = self.run_with(None)
        b = self.run_with("attach = enter")
        self.assertEqual(a[0], b[0])
        self.assertEqual(a[1], b[1])
        self.assertTrue(a[2])
        for c in a[2] + b[2]:
            self.assertNotIn("--on-select", c)

    def test_select_written(self):
        enter = self.run_with("attach = enter")
        sel = self.run_with("attach = select")
        self.assertTrue(sel[2])
        for c in sel[2]:
            self.assertRegex(c, r" --placeholder --on-select '?--name=")
        self.assertEqual(sel[1], enter[1])


if __name__ == "__main__":
    unittest.main()
