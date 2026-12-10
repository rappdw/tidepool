import fcntl
import io
import os
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tidepool import assist, confedit
from tidepool.assist import confirm_and_write, show_diff, walk
from tidepool.config import parse_config, read_config
from tidepool.confedit import (
    Change, GroupEdit, apply_change, change_problem, section_lines, write_change,
)
from tidepool.start import Cancelled
from tidepool.suggest import propose
from tidepool.survey import survey

from tests.test_survey import fixture_results

FIX = Path(__file__).resolve().parent / "fixtures" / "groups"
TEXT = (FIX / "tidepool.conf").read_text("utf-8")
CLI = "/Users/user/dev/forge/cli"
API = "/home/user/dev/forge/api"
WEB = "/home/user/dev/forge/web"
FORGE = GroupEdit(("forge",), (CLI, API, WEB), (CLI, API, WEB), True)


def world(text=TEXT):
    sv = survey(fixture_results())
    config = parse_config(text, "t.conf")
    paths = [w.path for w in sv.workspaces]
    return sv, config, propose(paths, config.groups, config.ungrouped_group), paths


def scripted(answers):
    it = iter(answers)
    return lambda: next(it, None)


def run_walk(answers, text=TEXT):
    sv, config, proposal, _ = world(text)
    out = io.StringIO()
    try:
        change = walk(proposal, sv, config, scripted(answers), out)
    except Cancelled:
        change = None
    return change, out.getvalue()


MENU = ("[a]ccept, [r]ename, [s]plit, [m]erge into a configured group, "
        "or s[k]ip: ")


class WalkUnitTest(unittest.TestCase):
    def test_menu_text_exact(self):
        _, out = run_walk(["k", "k", "k"])
        self.assertTrue(out.startswith(
            "\nGroup 1 of 3: forge (3 workspaces in folder dev/forge)\n"
            "  1  /Users/user/dev/forge/cli  (host-m)\n"
            "  2  /home/user/dev/forge/api  (host-a)\n"
            "  3  /home/user/dev/forge/web  (host-a)\n"
            "  match = /Users/user/dev/forge/cli\n"
            "          /home/user/dev/forge/api\n"
            "          /home/user/dev/forge/web\n"
            "  note: */dev/forge/* would also catch /Users/user/dev/forge/web/old, "
            "so exact paths are used\n" + MENU + "\nGroup 2 of 3: acme "), out)

    def test_accept_skip(self):
        change, _ = run_walk(["a", "skip", "K"])
        self.assertEqual(change, Change((FORGE,)))

    def test_ctrl_d_cancels(self):
        change, _ = run_walk(["a"])
        self.assertIsNone(change)

    def test_keyboard_interrupt_propagates(self):
        sv, config, proposal, _ = world()

        def boom():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            walk(proposal, sv, config, boom, io.StringIO())

    def test_unknown_answer(self):
        change, out = run_walk(["", "x", "k", "k", "k"])
        self.assertEqual(out.count("  type a, r, s, m or k\n"), 2)
        self.assertEqual(change, Change(()))

    def test_rename_refusals(self):
        change, out = run_walk(["r", "x y", "misc", "tools", "forge-tools", "a",
                                "k", "k"])
        self.assertIn("  not a group name: parts of letters, digits and _ . + -, "
                      "separated by /\n", out)
        self.assertIn("  misc is the iTerm2 tab group for ungrouped sessions "
                      "([iterm] ungrouped_group)\n", out)
        self.assertIn("  tools is taken by a configured or proposed group\n", out)
        self.assertIn("New name (Enter keeps forge): ", out)
        self.assertEqual(change.edits[0].path, ("forge-tools",))
        # the new name is shown again
        self.assertIn("Group 1 of 3: forge-tools (", out)

    def test_rename_enter_keeps(self):
        change, out = run_walk(["r", "", "a", "k", "k"])
        self.assertEqual(change.edits[0].path, ("forge",))
        self.assertEqual(out.count("Group 1 of 3: forge ("), 1)

    def test_rename_proposed_name_taken(self):
        _, out = run_walk(["r", "acme", "", "k", "k", "k"])
        self.assertIn("  acme is taken by a configured or proposed group\n", out)

    def test_split_validation(self):
        _, out = run_walk(["k", "k", "s", "9", "x", "1 2 3 4", "", "k", "k"])
        self.assertEqual(
            out.count("  type numbers from 1 to 4, such as 1 3\n"), 2)
        self.assertIn("  that takes out every workspace; to leave them all "
                      "ungrouped, skip\n", out)

    def test_split_offs_proposed_next(self):
        change, out = run_walk(["k", "k", "s", "3, 4", "a", "a", "k"])
        self.assertIn("  sandy-2 is proposed next for the ones taken out\n", out)
        self.assertIn("Group 4 of 4: sandy-2 (2 workspaces split from sandy)", out)
        self.assertEqual(change, Change((
            GroupEdit(("sandy",), ("sandy",),
                      ("/Users/user/dev/sandy", "/home/user/dev/sandy"), True),
            GroupEdit(("sandy-2",), ("sandy-plugins", "/home/user/dev/sandy-ui"),
                      ("/home/user/dev/sandy-plugins", "/home/user/dev/sandy-ui"),
                      True))))

    def test_split_folder_falls_back_to_exact_paths(self):
        sv, config, proposal, paths = world()
        out = io.StringIO()
        change = walk(proposal, sv, config,
                      scripted(["k", "s", "1", "a", "a", "k"]), out)
        first, second = change.edits
        self.assertEqual(first.path, ("acme",))
        self.assertEqual(first.patterns, ("/home/user/work/acme/sandy-ui",
                                          "/home/user/work/acme/site"))
        self.assertEqual(second.path, ("acme-2",))
        self.assertEqual(second.patterns, ("app",))
        self.assertIn("note: */work/acme/* would also catch "
                      "/home/user/work/acme/app, so exact paths are used", out.getvalue())

    def test_merge_lists_groups_and_accepts_name(self):
        change, out = run_walk(["m", "7", "research", "k", "k"])
        self.assertIn("Configured groups:\n  1  tools\n  2  research\n", out)
        self.assertIn("Merge into [1-2, Enter to go back]: ", out)
        self.assertIn("  type a number from 1 to 2, or a group's name\n", out)
        self.assertIn("  merged into research\n", out)
        self.assertEqual(change, Change((
            GroupEdit(("research",), (CLI, API, WEB), (CLI, API, WEB), False),)))

    def test_merge_back_with_enter(self):
        change, out = run_walk(["m", "", "k", "k", "k"])
        self.assertEqual(change, Change(()))

    def test_merge_without_groups(self):
        text = "[host host-a]\n[host host-b]\n[host host-m]\n"
        change, out = run_walk(["m", "k", "k", "k", "k"], text)
        self.assertIn("  no groups are configured to merge into\n", out)


class ApplyTest(unittest.TestCase):
    def test_example_accept_all(self):
        want = (FIX / "assist-accept.conf").read_text("utf-8")
        sv, config, proposal, _ = world()
        change = Change(tuple(
            GroupEdit(tuple(c.name.split("/")), c.patterns, c.workspaces, True)
            for c in proposal.clusters))
        self.assertEqual(apply_change(TEXT, change), want)

    def test_crlf(self):
        text = TEXT.replace("\n", "\r\n")
        got = apply_change(text, Change((FORGE,)))
        self.assertEqual(got, text + "\r\n[group forge]\r\nmatch = " + CLI
                         + "\r\n        " + API + "\r\n        " + WEB + "\r\n")

    def test_no_final_newline(self):
        text = TEXT.rstrip("\n")
        got = apply_change(text, Change((FORGE,)))
        self.assertEqual(got, TEXT + "\n[group forge]\nmatch = " + CLI
                         + "\n        " + API + "\n        " + WEB + "\n")

    def test_two_merges_into_one_group_stack(self):
        c = Change((GroupEdit(("tools",), ("a1",), (), False),
                    GroupEdit(("tools",), ("a2", "a3"), (), False)))
        got = apply_change(TEXT, c)
        self.assertIn("        /opt/*/tools-*\n        a1\n        a2\n        a3\n", got)

    def test_merge_into_group_without_match(self):
        c = Change((GroupEdit(("research",), ("p1", "p2"), (), False),))
        got = apply_change(TEXT, c)
        self.assertIn("[group research]\nmatch = p1\n        p2\n# no match yet\n", got)

    def test_empty_text(self):
        self.assertEqual(apply_change("", Change((FORGE,))),
                         "\n[group forge]\nmatch = %s\n        %s\n        %s\n"
                         % (CLI, API, WEB))

    def test_section_lines(self):
        self.assertEqual(section_lines(("a", "b"), ["p", "q"]),
                         ["[group a/b]", "match = p", "        q"])


class ChangeProblemTest(unittest.TestCase):
    def setUp(self):
        _, _, _, self.paths = world()

    def problem(self, new, change=None):
        return change_problem(TEXT, new, change or Change((FORGE,)), self.paths, "c")

    def good(self):
        return apply_change(TEXT, Change((FORGE,)))


    def test_good(self):
        self.assertIsNone(self.problem(self.good()))

    def test_each_kind_of_bad_edit(self):
        good = self.good()
        sneaky = Change((GroupEdit(("forge",), (CLI, API, WEB, "blog"),
                                   (CLI, API, WEB), True),))
        cases = {
            "old does not load": (lambda: change_problem(
                "garbage", good, Change((FORGE,)), self.paths, "c"), "does not load"),
            "new does not load": (lambda: self.problem(good + "[nope\n"),
                                  "edited file does not load"),
            "timeout": (lambda: self.problem(good.replace("timeout = 10", "timeout = 11")),
                        "changed timeout"),
            "hosts": (lambda: self.problem(good.replace("[host host-c]\n", "")),
                      "changed hosts"),
            "ungrouped": (lambda: self.problem(
                "[iterm]\nungrouped_group = zz\n" + good), "ungrouped_group"),
            "group removed": (lambda: self.problem(
                good.replace("[group research]\n# no match yet\n", "")),
                "changed the groups"),
            "old patterns changed": (lambda: self.problem(
                good.replace("match = tidepool", "match = tidepool2")),
                "patterns of group tools"),
            "unasked pattern": (lambda: self.problem(
                good.replace("        /opt/*/tools-*\n",
                             "        /opt/*/tools-*\n        extra\n")),
                "patterns of group tools"),
            "new group wrong": (lambda: self.problem(
                good.replace("[group forge]", "[group fargo]")),
                "new groups are not the ones asked for"),
            "workspace not landing": (lambda: self.problem(
                self.good(), Change((GroupEdit(("forge",), (CLI, API, WEB),
                                               (CLI, API, WEB, "/home/user/dev/blog"),
                                               True),))),
                "/home/user/dev/blog would not be in group forge"),
            "other path moves": (lambda: self.problem(
                apply_change(TEXT, sneaky), sneaky),
                "would move /home/user/dev/blog"),
        }
        for label, (fn, text) in cases.items():
            with self.subTest(label):
                got = fn()
                self.assertIsNotNone(got)
                self.assertIn(text, got)


class WriteTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "tidepool.conf"
        self.path.write_text(TEXT)
        os.chmod(str(self.path), 0o600)
        self.original = TEXT.encode()
        _, _, _, self.paths = world()
        self.change = Change((FORGE,))

    def write(self):
        return write_change(str(self.path), self.original, self.change, self.paths)

    def test_replaced_by_rename(self):
        ino = self.path.stat().st_ino
        status, msg = self.write()
        self.assertEqual(status, 0, msg)
        self.assertNotEqual(self.path.stat().st_ino, ino)
        self.assertEqual(sorted(os.listdir(str(self.dir))),
                         ["tidepool.conf", "tidepool.conf.bak"])
        self.assertEqual(self.path.read_text(), apply_change(TEXT, self.change))
        self.assertEqual(
            msg, "tidepool: wrote %s (the previous text is in %s.bak); run "
                 "tidepool iterm, or press the refresh key, to see the new groups"
                 % (self.path, self.path))

    def test_backup_overwritten_and_mode_kept(self):
        bak = self.dir / "tidepool.conf.bak"
        bak.write_text("old backup")
        os.chmod(str(self.path), 0o640)
        status, _ = self.write()
        self.assertEqual(status, 0)
        self.assertEqual(bak.read_bytes(), self.original)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o640)

    def test_changed_meanwhile_refused(self):
        self.path.write_text(TEXT + "# edited\n")
        status, msg = self.write()
        self.assertEqual(status, 1)
        self.assertEqual(
            msg, "tidepool: %s changed while the assistant ran; not changed (run "
                 "tidepool groups --assist again)" % self.path)
        self.assertEqual(self.path.read_text(), TEXT + "# edited\n")
        self.assertFalse((self.dir / "tidepool.conf.bak").exists())

    def test_waits_for_lock(self):
        fd = os.open(str(self.path), os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX)
        result = []
        t = threading.Thread(target=lambda: result.append(self.write()))
        t.start()
        time.sleep(0.3)
        self.assertEqual(self.path.read_text(), TEXT)
        self.assertEqual(result, [])
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
        t.join(10)
        self.assertEqual(result[0][0], 0, result)

    def test_post_write_check_restores(self):
        old = parse_config(TEXT, "t")
        with mock.patch.object(confedit, "read_config",
                               return_value=(old, self.original)):
            status, msg = self.write()
        self.assertEqual(status, 1)
        self.assertEqual(
            msg, "tidepool: after writing, %s would not be in group forge; %s "
                 "restored to its previous text" % (CLI, self.path))
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual((self.dir / "tidepool.conf.bak").read_bytes(), self.original)

    def test_post_write_load_failure_restores(self):
        from tidepool.config import ConfigError
        with mock.patch.object(confedit, "read_config",
                               side_effect=ConfigError("p", "boom")):
            status, msg = self.write()
        self.assertEqual(status, 1)
        self.assertIn("boom", msg)
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_unsafe_change_refused(self):
        real = confedit.apply_change

        def dropping(text, change):
            return real(text, change).replace("        " + API + "\n", "")
        with mock.patch.object(confedit, "apply_change", dropping):
            status, msg = self.write()
        self.assertEqual(status, 1)
        self.assertTrue(msg.startswith("tidepool: could not make the change "
                                       "safely ("), msg)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse((self.dir / "tidepool.conf.bak").exists())

    def test_symlink_stays_link(self):
        real = self.dir / "dotfiles"
        real.mkdir()
        target = real / "tidepool.conf"
        self.path.rename(target)
        os.symlink(str(target), str(self.path))
        status, msg = self.write()
        self.assertEqual(status, 0, msg)
        self.assertTrue(os.path.islink(str(self.path)))
        self.assertEqual(target.read_text(), apply_change(TEXT, self.change))
        self.assertEqual((self.dir / "tidepool.conf.bak").read_bytes(), self.original)
        self.assertFalse((real / "tidepool.conf.bak").exists())

    def test_backup_failure_writes_nothing(self):
        real = confedit.replace_file

        def fail_bak(path, data, mode):
            if path.endswith(".bak"):
                raise OSError(13, "denied")
            return real(path, data, mode)
        with mock.patch.object(confedit, "replace_file", fail_bak):
            status, msg = self.write()
        self.assertEqual(status, 1)
        self.assertIn("cannot write %s.bak: denied" % self.path, msg)
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_write_failure_after_backup_is_reported(self):
        real = confedit.replace_file
        calls = []

        def fail_config(path, data, mode):
            calls.append(path)
            if not path.endswith(".bak") and data != self.original:
                raise OSError(28, "no space")
            return real(path, data, mode)
        with mock.patch.object(confedit, "replace_file", fail_config):
            status, msg = self.write()
        self.assertEqual(status, 1)
        self.assertIn("no space", msg)
        self.assertEqual(self.path.read_bytes(), self.original)


class ConfirmTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "tidepool.conf"
        self.path.write_text(TEXT)
        _, _, _, self.paths = world()

    def confirm(self, answers, change):
        out, err = io.StringIO(), io.StringIO()
        try:
            rc = confirm_and_write(str(self.path), TEXT.encode(), change, self.paths,
                                   scripted(answers), out, err)
        except Cancelled:
            rc = "cancelled"
        return rc, out.getvalue(), err.getvalue()

    def test_nothing_to_change(self):
        rc, out, err = self.confirm([], Change(()))
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(err, "tidepool: nothing to change; %s not changed\n" % self.path)

    def test_decline(self):
        for answer in ("n", "", "maybe"):
            rc, out, err = self.confirm([answer], Change((FORGE,)))
            self.assertEqual(rc, 0)
            self.assertEqual(err, "tidepool: %s not changed\n" % self.path)
            self.assertEqual(self.path.read_text(), TEXT)

    def test_yes_writes(self):
        rc, out, err = self.confirm(["YES"], Change((FORGE,)))
        self.assertEqual(rc, 0, err)
        self.assertTrue(err.startswith("tidepool: wrote "))
        self.assertIn("Write this to %s? [y/N]: " % self.path, out)
        self.assertEqual(self.path.read_text(), apply_change(TEXT, Change((FORGE,))))

    def test_eof_cancels(self):
        rc, _, _ = self.confirm([], Change((FORGE,)))
        self.assertEqual(rc, "cancelled")
        self.assertEqual(self.path.read_text(), TEXT)

    def test_diff_shape(self):
        out = io.StringIO()
        show_diff("a\nb\n", "a\nb\nc\n", "/p/c.conf", out)
        self.assertEqual(out.getvalue(),
                         "--- /p/c.conf\n+++ /p/c.conf (new)\n@@ -1,2 +1,3 @@\n a\n b\n+c\n")


if __name__ == "__main__":
    unittest.main()
