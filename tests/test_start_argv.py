"""`start_argv` and the layout keys `tidepool iterm` writes for the new-session key."""

import json
import os
import shlex
import sys
import unittest
from pathlib import Path

from tidepool.iterm import dumps_json, render_iterm, start_argv

from tests.fakes import FakeHosts, fixture_file
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent
TWO = fixture_file("print-state/light-two-sessions.json")
FIX = ROOT / "tests" / "fixtures" / "iterm"


def render(**kw):
    doc = json.loads((ROOT / "tests/fixtures/merge/document-grouped.json").read_text("utf-8"))
    return render_iterm(doc, tidepool_command=["/usr/local/bin/tidepool"], **kw)


class RenderTest(unittest.TestCase):
    def test_start_argv_values(self):
        self.assertEqual(start_argv(["/usr/local/bin/tidepool"]),
                         ["/usr/local/bin/tidepool", "start"])
        self.assertEqual(
            start_argv(["/usr/bin/env", "P=1", "py", "-m", "tidepool"], "/c/t.conf"),
            ["/usr/bin/env", "P=1", "py", "-m", "tidepool", "start", "--config=/c/t.conf"])

    def test_layout_key_order(self):
        layout = render(parent_profile="Base", start_argv=["t", "start"],
                        refresh_argv=["t", "iterm"], path_env="/usr/bin").layout
        keys = list(layout)
        self.assertEqual(keys[-4:], ["path", "parent_profile", "start_argv", "refresh_argv"])
        self.assertEqual(layout["parent_profile"], "Base")
        self.assertEqual(layout["start_argv"], ["t", "start"])

    def test_start_without_parent_or_refresh(self):
        layout = render(start_argv=["t", "start"]).layout
        self.assertEqual(list(layout)[-1], "start_argv")
        self.assertNotIn("parent_profile", layout)

    def test_unchanged_without_new_arguments(self):
        layout = render().layout
        self.assertEqual(dumps_json(layout), (FIX / "layout-grouped.json").read_text("utf-8"))


class CliTest(unittest.TestCase):
    def test_iterm_writes_start_argv_and_parent(self):
        with FakeHosts() as fh:
            fh.add_remote("host-c", stdout_file=TWO)
            cfg = fh.write_config("[host host-c]\n[iterm]\nparent_profile = Base\n")
            state = fh.root / "state"
            tool = shlex.quote(sys.executable) + " -m tidepool"
            r = run_tidepool(["iterm", "--config", cfg, "--profiles-dir",
                              str(fh.root / "dp"), "--state-dir", str(state),
                              "--tidepool-command", tool], fh.env(TZ="UTC"))
            self.assertEqual(r.returncode, 0, r.stderr)
            layout = json.loads((state / "iterm-layout.json").read_text())
            self.assertEqual(layout["start_argv"],
                             [sys.executable, "-m", "tidepool", "start",
                              "--config=" + os.path.abspath(cfg)])
            self.assertEqual(layout["parent_profile"], "Base")
            self.assertEqual(list(layout)[-1], "refresh_argv")

    def test_no_config_option_no_config_in_start_argv(self):
        with FakeHosts() as fh:
            fh.add_remote("host-c", stdout_file=TWO)
            fh.write_config("[host host-c]\n")
            home = fh.home / ".sandy"
            home.mkdir()
            (home / "tidepool.conf").write_text("[host host-c]\n")
            state = fh.root / "state"
            r = run_tidepool(["iterm", "--profiles-dir", str(fh.root / "dp"),
                              "--state-dir", str(state), "--tidepool-command", "tp"],
                             fh.env(TZ="UTC"))
            self.assertEqual(r.returncode, 0, r.stderr)
            layout = json.loads((state / "iterm-layout.json").read_text())
            self.assertEqual(layout["start_argv"], ["tp", "start"])
            self.assertNotIn("parent_profile", layout)


if __name__ == "__main__":
    unittest.main()
