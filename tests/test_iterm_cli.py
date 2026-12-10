import json
import os
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

from tidepool.iterm import profile_guid

from tests.fakes import FakeHosts, fixture_file
from tests.test_list_cli import run_tidepool

ROOT = Path(__file__).resolve().parent.parent
TWO = fixture_file("print-state/light-two-sessions.json")
SPEC = fixture_file("print-state/light-spec-example.json")
UNATT = fixture_file("print-state/light-unattachable.json")
NONE = fixture_file("print-state/light-no-sessions.json")
DOCKER = fixture_file("print-state/light-docker-unreachable.json")
GROUPS = ("[group work]\nmatch = alpha\n"
          "[group work/foo]\nmatch = /Users/*/dev/foo/*\n")
HOSTS = "[host host-c]\n[host host-a]\n[host host-d]\n"
TOOL = shlex.quote(sys.executable) + " -m tidepool"


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.profiles = self.fh.root / "iTerm2" / "DynamicProfiles"
        self.state = self.fh.root / "state"
        self.fh.add_remote("host-c", stdout_file=TWO)
        self.fh.add_remote("host-a", stdout_file=SPEC)
        self.fh.add_remote("host-d", stdout_file=UNATT)

    def config(self, groups=GROUPS, head=""):
        return self.fh.write_config(head + HOSTS + groups)

    def env(self, **kw):
        return self.fh.env(TZ="UTC", **kw)

    def run_iterm(self, cfg=None, *extra, env=None):
        args = ["iterm", "--config", cfg or self.config(),
                "--profiles-dir", str(self.profiles), "--state-dir", str(self.state),
                "--tidepool-command", TOOL] + list(extra)
        return run_tidepool(args, env or self.env())

    def profile_list(self):
        return json.loads((self.profiles / "tidepool.json").read_text("utf-8"))["Profiles"]

    def names(self):
        return [p["Name"] for p in self.profile_list()]

    def guids(self):
        return {p["Name"]: p["Guid"] for p in self.profile_list()}


class ParentProfileTest(Base):
    def test_config_names_the_parent(self):
        r = self.run_iterm(self.config(head="[iterm]\nparent_profile = Dark\n"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual({p["Dynamic Profile Parent Name"] for p in self.profile_list()},
                         {"Dark"})


class OutputTest(Base):
    def test_stdout_and_exit_0(self):
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "wrote 4 profiles to %s\nwrote the tab layout to %s\n"
                         % (self.profiles / "tidepool.json", self.state / "iterm-layout.json"))
        self.assertEqual(self.names(), ["alpha @ host-c", "alpha @ host-d (attached)",
                                        "zork (attached)", "beta (attached)"])
        layout = json.loads((self.state / "iterm-layout.json").read_text())
        self.assertEqual([g["name"] for g in layout["groups"]], ["work", "work/foo", "misc"])
        self.assertTrue((self.state / "iterm-document.json").exists())
        self.assertEqual(os.listdir(str(self.profiles)), ["tidepool.json"])
        self.assertIn("tidepool: host-d: ", r.stderr)    # unattachable reported as list does

    def test_one_profile_singular(self):
        cfg = self.fh.write_config("[host host-a]\n")
        r = self.run_iterm(cfg)
        self.assertTrue(r.stdout.startswith("wrote 1 profile to "), r.stdout)

    def test_guids_stable_across_runs(self):
        self.run_iterm()
        first = self.guids()
        self.run_iterm()
        self.assertEqual(self.guids(), first)
        self.assertEqual(len(set(first.values())), 4)

    def test_some_failed_exit_1_files_written(self):
        self.fh.add_remote("host-a", exit=255, stderr="ssh: no route\n")
        r = self.run_iterm()
        self.assertEqual(r.returncode, 1)
        self.assertIn("tidepool: host-a: unreachable", r.stderr)
        self.assertTrue((self.profiles / "tidepool.json").exists())
        self.assertEqual(len(self.profile_list()), 3)    # first run: nothing carried

    def test_bad_config_exit_2(self):
        r = self.run_iterm(self.fh.write_config("[host a]\njunk\n"))
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.profiles.exists())
        self.assertFalse(self.state.exists())

    def test_unwritable_profiles_dir_exit_2(self):
        (self.fh.root / "iTerm2").mkdir()
        self.profiles.write_text("a file, not a folder")
        r = self.run_iterm()
        self.assertEqual(r.returncode, 2)
        self.assertIn("tidepool: cannot write %s" % (self.profiles / "tidepool.json"), r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertFalse(self.state.exists())       # nothing else written

    def test_bad_state_file_warns_and_recovers(self):
        self.state.mkdir()
        doc = self.state / "iterm-document.json"
        doc.write_text("{ not json")
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0)
        self.assertIn("tidepool: warning: %s: ignored (" % doc, r.stderr)
        self.assertIn("nothing carried forward", r.stderr)
        self.assertEqual(json.loads(doc.read_text())["schema_version"], 1)
        self.assertEqual(len(self.profile_list()), 4)

    def test_config_flag_reaches_command(self):
        cfg = self.config()
        self.run_iterm(cfg)
        for p in self.profile_list():
            self.assertIn("--config=" + cfg, p["Command"])

    def test_no_config_flag_when_default(self):
        home = self.fh.home / ".sandy"
        home.mkdir()
        (home / "tidepool.conf").write_text(HOSTS + GROUPS)
        r = run_tidepool(["iterm", "--profiles-dir", str(self.profiles),
                          "--state-dir", str(self.state), "--tidepool-command", TOOL],
                         self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        for p in self.profile_list():
            self.assertNotIn("--config", p["Command"])

    def test_display_name_flag(self):
        self.run_iterm(None, "--display-name", "slug")
        self.assertIn("alpha-1111aaaa @ host-c", self.names())

    def test_bad_tidepool_command_exit_2(self):
        for bad in ("", "'x"):
            r = run_tidepool(["iterm", "--config", self.config(), "--profiles-dir",
                              str(self.profiles), "--state-dir", str(self.state),
                              "--tidepool-command", bad], self.env())
            self.assertEqual(r.returncode, 2)
            self.assertIn("tidepool: iterm: --tidepool-command: ", r.stderr)
        self.assertFalse(self.profiles.exists())

    def test_default_folders_under_home(self):
        r = run_tidepool(["iterm", "--config", self.config(), "--tidepool-command", TOOL],
                         self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        base = self.fh.home / "Library" / "Application Support"
        self.assertTrue((base / "iTerm2" / "DynamicProfiles" / "tidepool.json").exists())
        self.assertTrue((base / "tidepool" / "iterm-layout.json").exists())
        self.assertTrue((base / "tidepool" / "iterm-document.json").exists())


class SkippedTest(Base):
    def test_skipped_session_reported_on_stderr(self):
        for name, ws, shown in (("dollars", "/home/user/dev/a$$b", "/home/user/dev/a$$b"),
                                ("newline", "/home/user/dev/a\\nb", "/home/user/dev/a\\x0ab")):
            with self.subTest(name):
                raw = (ROOT / TWO).read_text("utf-8").replace("/home/user/dev/beta", ws)
                json.loads(raw)
                self.fh.add_remote("host-c", stdout=raw)
                r = self.run_iterm()
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("tidepool: host-c: beta-2222bbbb: workspace %s cannot be "
                              "put in an iTerm2 command; no profile written\n" % shown,
                              r.stderr)
                self.assertNotIn("beta", " ".join(self.names()))
                self.assertEqual(len(self.profile_list()), 3)


class RefreshTest(Base):
    def test_failed_host_keeps_profiles(self):
        r1 = self.run_iterm()
        self.assertEqual(r1.returncode, 0)
        before = self.guids()
        self.fh.add_remote("host-a", exit=255, stderr="ssh: no route\n")
        self.fh.add_remote("host-c", stdout_file=NONE)
        r2 = self.run_iterm()
        self.assertEqual(r2.returncode, 1)
        after = self.guids()
        self.assertIn("zork (attached)", after)
        self.assertEqual(after["zork (attached)"], before["zork (attached)"])
        self.assertNotIn("alpha @ host-c", after)
        self.assertNotIn("beta (attached)", after)
        self.assertEqual(after["alpha (attached)"], profile_guid("host-d", "alpha-1111aaaa"))
        self.assertIn("tidepool: host-a: did not answer; kept 1 session last seen "
                      "2", r2.stderr)
        doc = json.loads((self.state / "iterm-document.json").read_text())
        self.assertIn("carried_at", doc["hosts"][1])

    def test_kept_plural(self):
        self.run_iterm()
        self.fh.add_remote("host-c", exit=255)
        r = self.run_iterm()
        self.assertIn("tidepool: host-c: did not answer; kept 2 sessions last seen ", r.stderr)

    def test_first_run_failed_host_has_no_profiles(self):
        self.fh.add_remote("host-c", exit=255)
        r = self.run_iterm()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(sorted(self.names()), ["alpha (attached)", "zork (attached)"])
        self.assertNotIn("beta (attached)", self.names())
        self.assertNotIn("did not answer", r.stderr)

    def test_docker_unreachable_keeps_profiles(self):
        self.run_iterm()
        self.fh.add_remote("host-a", stdout_file=DOCKER)
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0)
        self.assertIn("zork (attached)", self.names())
        self.assertIn("host-a: did not answer; kept 1 session", r.stderr)

    def test_ended_session_profile_removed(self):
        self.run_iterm()
        self.assertIn("beta (attached)", self.names())
        self.fh.add_remote("host-c", stdout_file=NONE)
        r = self.run_iterm()
        self.assertEqual(r.returncode, 0)
        self.assertEqual(sorted(self.names()), ["alpha (attached)", "zork (attached)"])
        self.assertNotIn("beta (attached)", self.names())
        self.assertNotIn("alpha @ host-c", self.names())
        layout = json.loads((self.state / "iterm-layout.json").read_text())
        self.assertNotIn("host-c", [t["host"] for t in layout["tabs"]])

    def test_host_removed_from_config_dropped(self):
        self.run_iterm()
        cfg = self.fh.write_config("[host host-c]\n[host host-a]\n" + GROUPS)
        self.run_iterm(cfg)
        self.assertEqual(len(self.profile_list()), 3)


class AttachCommandTest(unittest.TestCase):
    def test_profile_command_attaches_intact(self):
        fh = FakeHosts()
        self.addCleanup(fh.__exit__, None, None, None)
        workspace = "/home/user/dev/my proj's $x"
        raw = (ROOT / TWO).read_text("utf-8").replace("/home/user/dev/alpha", workspace)
        json.loads(raw)
        home = fh.add_remote_home("host-a", sandy_scenario={"stdout": raw})
        cfg = fh.write_config("[host host-a]\n")
        state, profiles = fh.root / "state", fh.root / "profiles"
        env = fh.env(TZ="UTC")
        r = run_tidepool(["iterm", "--config", cfg, "--profiles-dir", str(profiles),
                          "--state-dir", str(state), "--tidepool-command", TOOL], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        plist = json.loads((profiles / "tidepool.json").read_text())["Profiles"]
        prof = [p for p in plist if "my proj" in p["Command"]][0]
        argv = shlex.split(prof["Command"].replace("\\\\", "\\"))
        self.assertEqual(argv[-3:], ["--", "host-a", workspace])
        fh.log_path.unlink()
        a = subprocess.run(argv, cwd=str(ROOT), env=env, input="\n",
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(a.stdout.splitlines()[0], "session    " + prof["Name"])
        sandy = [x for x in fh.log() if x["role"] == "sandy"]
        self.assertEqual(sandy[-1]["argv"], ["--attach", "--workspace", workspace])


if __name__ == "__main__":
    unittest.main()
