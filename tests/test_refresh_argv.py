import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tidepool.iterm import dumps_json, refresh_argv, render_iterm

from tests.fakes import FakeHosts, fixture_file
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent
TWO = fixture_file("print-state/light-two-sessions.json")
FIX = ROOT / "tests" / "fixtures" / "iterm"


class RefreshArgvTest(unittest.TestCase):
    def test_minimal(self):
        self.assertEqual(refresh_argv(["/usr/local/bin/tidepool"]),
                         ["/usr/local/bin/tidepool", "iterm"])

    def test_all_options_in_order(self):
        self.assertEqual(
            refresh_argv(["/usr/bin/env", "PYTHONPATH=/p", "py", "-m", "tidepool"],
                         config_path="/c/t.conf", display_name="slug",
                         profiles_dir="/p/dp", state_dir="/s", tidepool_command_text="t x"),
            ["/usr/bin/env", "PYTHONPATH=/p", "py", "-m", "tidepool", "iterm",
             "--config=/c/t.conf", "--display-name=slug", "--profiles-dir=/p/dp",
             "--state-dir=/s", "--tidepool-command=t x"])

    def test_values_starting_with_dash_kept_whole(self):
        argv = refresh_argv(["t"], tidepool_command_text="-x y", config_path="-c")
        self.assertEqual(argv, ["t", "iterm", "--config=-c", "--tidepool-command=-x y"])

    def test_render_adds_last_key(self):
        layout = self._render(refresh_argv=["t", "iterm"]).layout
        self.assertEqual(list(layout)[-1], "refresh_argv")
        self.assertEqual(layout["refresh_argv"], ["t", "iterm"])

    def test_render_without_is_unchanged(self):
        layout = self._render().layout
        self.assertNotIn("refresh_argv", layout)
        want = (FIX / "layout-grouped.json").read_text("utf-8")
        self.assertEqual(dumps_json(layout), want)

    def _render(self, **kw):
        doc = json.loads(
            (ROOT / "tests" / "fixtures" / "merge" / "document-grouped.json")
            .read_text("utf-8"))
        return render_iterm(doc, tidepool_command=["/usr/local/bin/tidepool"], **kw)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.fh.add_remote("host-c", stdout_file=TWO)
        self.cfg = self.fh.write_config("[host host-c]\n")

    def layout(self, state):
        return json.loads((Path(state) / "iterm-layout.json").read_text("utf-8"))

    def test_layout_carries_refresh_argv(self):
        profiles, state = self.fh.root / "dp", self.fh.root / "st"
        r = run_tidepool(
            ["iterm", "--config", self.cfg, "--profiles-dir", str(profiles),
             "--state-dir", str(state), "--tidepool-command", "/opt/t/tidepool",
             "--display-name", "slug"], self.fh.env(TZ="UTC"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.layout(state)["refresh_argv"], [
            "/opt/t/tidepool", "iterm", "--config=" + self.cfg, "--display-name=slug",
            "--profiles-dir=" + str(profiles), "--state-dir=" + str(state),
            "--tidepool-command=/opt/t/tidepool"])
        self.assertEqual(list(self.layout(state))[-1], "refresh_argv")

    def test_terminal_path_recorded(self):
        profiles, state = self.fh.root / "dp", self.fh.root / "st"
        env = self.fh.env(TZ="UTC")
        r = run_tidepool(
            ["iterm", "--config", self.cfg, "--profiles-dir", str(profiles),
             "--state-dir", str(state), "--tidepool-command", "/opt/t/tidepool"], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.layout(state)["path"], env["PATH"])
        doc = json.loads((profiles / "tidepool.json").read_text("utf-8"))
        self.assertTrue(doc["Profiles"])
        for p in doc["Profiles"]:
            self.assertTrue(p["Command"].startswith("/usr/bin/env "), p["Command"])
            self.assertIn(" /opt/t/tidepool attach ", p["Command"])

    def test_tidepool_path_wins_over_path(self):
        # A refresh from the key: PATH has gained a launcher's folders, and
        # TIDEPOOL_PATH holds the PATH recorded by the terminal run.
        profiles, state = self.fh.root / "dp", self.fh.root / "st"
        env = self.fh.env(TZ="UTC")
        recorded = env["PATH"]
        env = dict(env, PATH="/shim/bin" + os.pathsep + recorded, TIDEPOOL_PATH=recorded)
        r = run_tidepool(
            ["iterm", "--config", self.cfg, "--profiles-dir", str(profiles),
             "--state-dir", str(state), "--tidepool-command", "/opt/t/tidepool"], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.layout(state)["path"], recorded)

    def test_relative_dirs_made_absolute(self):
        cwd = self.fh.root / "work"
        cwd.mkdir()
        base = os.path.realpath(str(cwd))
        env = self.fh.env(TZ="UTC", PYTHONPATH=str(ROOT))
        r = subprocess.run(
            [sys.executable, "-m", "tidepool", "iterm", "--config", self.cfg,
             "--profiles-dir", "rel/dp", "--state-dir", "rel/st",
             "--tidepool-command", "tidepool"],
            cwd=str(cwd), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.layout(cwd / "rel" / "st")["refresh_argv"]
        self.assertIn("--profiles-dir=" + os.path.join(base, "rel", "dp"), argv)
        self.assertIn("--state-dir=" + os.path.join(base, "rel", "st"), argv)

    def test_config_from_env_made_absolute(self):
        state = self.fh.root / "st"
        rel = os.path.relpath(self.cfg, str(ROOT))
        r = run_tidepool(
            ["iterm", "--profiles-dir", str(self.fh.root / "dp"),
             "--state-dir", str(state), "--tidepool-command", "tidepool"],
            self.fh.env(TZ="UTC", TIDEPOOL_CONFIG=rel))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.layout(state)["refresh_argv"][2],
                         "--config=" + os.path.abspath(os.path.join(str(ROOT), rel)))

    def test_default_run_minimal(self):
        sandy = self.fh.home / ".sandy"
        sandy.mkdir()
        (sandy / "tidepool.conf").write_text("[host host-c]\n")
        r = run_tidepool(["iterm", "--tidepool-command", "tidepool"],
                         self.fh.env(TZ="UTC"))
        self.assertEqual(r.returncode, 0, r.stderr)
        state = self.fh.home / "Library" / "Application Support" / "tidepool"
        self.assertEqual(self.layout(state)["refresh_argv"],
                         ["tidepool", "iterm", "--tidepool-command=tidepool"])


if __name__ == "__main__":
    unittest.main()
