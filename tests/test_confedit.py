"""The group placement: plan, text edit, verification and the file update.

Real files in temporary folders, the real parser and matcher. Nothing is faked.
"""

import fcntl
import os
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tidepool import confedit
from tidepool.confedit import (
    ADD, ALREADY, EARLIER, GLOB, EditError, Placement, add_match_line, edit_problem,
    place_in_group, plan_placement, replace_file, workspace_pattern,
)
from tidepool.config import parse_config

FIX = Path(__file__).resolve().parent / "fixtures" / "start"
TEXT = (FIX / "tidepool.conf").read_text("utf-8")
SANDY = ("sandy",)
RESEARCH = ("research",)


def groups(text=TEXT):
    return parse_config(text, "c").groups


class PatternTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(workspace_pattern("/home/user/dev/x/"), "/home/user/dev/x")

    def test_whitespace_becomes_question_mark(self):
        self.assertEqual(workspace_pattern("/home/user/a b c"),
                         "/home/user/a?b?c")

    def test_glob_characters_refused(self):
        for p in ("/a/*", "/a/b?", "/a/[x]"):
            self.assertIsNone(workspace_pattern(p), p)


class PlanTest(unittest.TestCase):
    def test_add(self):
        p = plan_placement(groups(), SANDY, "/home/user/dev/tidepool")
        self.assertEqual(p, Placement(ADD, SANDY, pattern="/home/user/dev/tidepool"))

    def test_already(self):
        p = plan_placement(groups(), SANDY, "/home/user/dev/sandy-x")
        self.assertEqual(p.kind, ALREADY)

    def test_earlier(self):
        p = plan_placement(groups(), SANDY, "/home/user/dev/sandy-ui")
        self.assertEqual((p.kind, p.claimer), (EARLIER, ("sandy", "ui")))

    def test_glob(self):
        p = plan_placement(groups(), RESEARCH, "/home/user/dev/a*b")
        self.assertEqual(p.kind, GLOB)

    def test_earlier_decided_before_glob(self):
        p = plan_placement(groups(), RESEARCH, "/home/user/dev/sandy-*")
        self.assertEqual((p.kind, p.claimer), (EARLIER, SANDY))

    def test_message_texts(self):
        c = "/tmp/c.conf"
        self.assertEqual(
            confedit.placement_message(Placement(ADD, SANDY, pattern="/w"), "/w", c),
            "tidepool: added /w to the match of [group sandy] in /tmp/c.conf")
        self.assertEqual(
            confedit.placement_message(Placement(ALREADY, SANDY), "/w", c),
            "tidepool: /w is already in group sandy; /tmp/c.conf not changed")
        self.assertIn("group sandy/ui comes before group sandy in /tmp/c.conf",
                      confedit.placement_message(
                          Placement(EARLIER, SANDY, claimer=("sandy", "ui")), "/w", c))
        self.assertIn("contains * ? or [",
                      confedit.placement_message(Placement(GLOB, SANDY), "/w", c))


class EditTest(unittest.TestCase):
    def lines_with_one_inserted(self, old, new, index, line):
        o, n = old.splitlines(True), new.splitlines(True)
        self.assertEqual(n[:index] + n[index + 1:], o)
        self.assertEqual(n[index], line)

    def test_continuation_line_added(self):
        out = add_match_line(TEXT, SANDY, "/home/user/dev/tidepool")
        self.assertEqual(out, (FIX / "sandy.expected").read_text("utf-8"))
        self.lines_with_one_inserted(TEXT, out, 16, "        /home/user/dev/tidepool\n")

    def test_section_without_match(self):
        out = add_match_line(TEXT, RESEARCH, "/home/user/dev/notes")
        self.assertEqual(out, (FIX / "research.expected").read_text("utf-8"))

    def test_key_line_only_indent_8(self):
        text = "[host a]\n[group g]\nmatch = x\n\n# c\n[group h]\n"
        out = add_match_line(text, ("g",), "/w")
        self.assertEqual(out, "[host a]\n[group g]\nmatch = x\n        /w\n\n# c\n[group h]\n")

    def test_comments_and_blank_after_value_stay_after(self):
        text = "[host a]\n[group g]\nmatch = x\n    y\n\n# c\n; d\n[group h]\n"
        out = add_match_line(text, ("g",), "/w")
        self.assertEqual(
            out, "[host a]\n[group g]\nmatch = x\n    y\n    /w\n\n# c\n; d\n[group h]\n")

    def test_crlf_file(self):
        text = "[host a]\r\n[group g]\r\nmatch = x\r\n[group h]\r\n"
        out = add_match_line(text, ("g",), "/w")
        self.assertEqual(
            out, "[host a]\r\n[group g]\r\nmatch = x\r\n        /w\r\n[group h]\r\n")

    def test_no_final_newline(self):
        out = add_match_line("[host a]\n[group g]\nmatch = x", ("g",), "/w")
        self.assertEqual(out, "[host a]\n[group g]\nmatch = x\n        /w\n")
        out = add_match_line("[host a]\n[group g]", ("g",), "/w")
        self.assertEqual(out, "[host a]\n[group g]\nmatch = /w\n")

    def test_indented_key(self):
        text = "[host a]\n[group g]\n  match = x\n[group h]\n"
        out = add_match_line(text, ("g",), "/w")
        self.assertEqual(out, "[host a]\n[group g]\n  match = x\n          /w\n[group h]\n")
        self.assertIsNone(edit_problem(text, out, ("g",), "/w", "/w", "c"))

    def test_tab_indented_continuation(self):
        text = "[host a]\n[group g]\nmatch = x\n\ty\n[group h]\n"
        out = add_match_line(text, ("g",), "/w")
        self.assertEqual(out, "[host a]\n[group g]\nmatch = x\n\ty\n\t/w\n[group h]\n")
        self.assertIsNone(edit_problem(text, out, ("g",), "/w", "/w", "c"))

    def test_glob_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.conf")
            Path(path).write_text(TEXT)
            written, msg = place_in_group(path, RESEARCH, "/home/user/a*b")
            self.assertFalse(written)
            self.assertIn("contains * ? or [", msg)
            self.assertEqual(Path(path).read_text(), TEXT)

    def test_whitespace_becomes_question_mark(self):
        for ws in ("/home/user/my notes", "/home/user/my notes"):
            with self.subTest(ws=ws):
                pat = workspace_pattern(ws)
                out = add_match_line(TEXT, RESEARCH, pat)
                self.assertIsNone(edit_problem(TEXT, out, RESEARCH, pat, ws, "c"))
                self.assertEqual(
                    plan_placement(groups(out), RESEARCH, ws).kind, ALREADY)

    def test_missing_section(self):
        with self.assertRaises(EditError):
            add_match_line(TEXT, ("nope",), "/w")

    def test_unverifiable_edit_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.conf")
            Path(path).write_text(TEXT)
            bad = TEXT.replace("[group research]", "[group research]\nmatch = /w", 1)
            bad = bad.replace("match = sandy\n", "match = sandy\n        /w2\n", 1)
            with mock.patch.object(confedit, "add_match_line", return_value=bad):
                written, msg = place_in_group(path, RESEARCH, "/w")
            self.assertFalse(written)
            self.assertIn("could not add /w to [group research] safely", msg)
            self.assertEqual(Path(path).read_text(), TEXT)

    def test_edit_problem_reasons(self):
        out = add_match_line(TEXT, SANDY, "/home/user/dev/tidepool")
        ws = "/home/user/dev/tidepool"
        self.assertIsNone(edit_problem(TEXT, out, SANDY, ws, ws, "c"))
        self.assertIsNotNone(edit_problem(TEXT, out + "[bogus]\n", SANDY, ws, ws, "c"))
        self.assertIsNotNone(edit_problem(TEXT, TEXT, SANDY, ws, ws, "c"))
        # the matcher puts the workspace in an earlier group
        self.assertIsNotNone(edit_problem(TEXT, out, SANDY, ws, "/x/sandy-ui", "c"))


class WriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "tidepool.conf"
        self.path.write_text(TEXT)
        self.path.chmod(0o600)

    def test_replaced_by_rename(self):
        before = os.stat(self.path).st_ino
        written, msg = place_in_group(str(self.path), SANDY, "/home/user/dev/tidepool")
        self.assertTrue(written, msg)
        self.assertEqual(self.path.read_text(), (FIX / "sandy.expected").read_text())
        self.assertNotEqual(os.stat(self.path).st_ino, before)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(os.listdir(self.dir), ["tidepool.conf"])

    def test_failed_replace_leaves_original(self):
        with mock.patch.object(confedit.os, "replace", side_effect=OSError(13, "denied")):
            written, msg = place_in_group(str(self.path), SANDY, "/home/user/dev/x")
        self.assertFalse(written)
        self.assertIn("cannot write", msg)
        self.assertIn("denied", msg)
        self.assertEqual(self.path.read_text(), TEXT)
        self.assertEqual(os.listdir(self.dir), ["tidepool.conf"])

    def test_symlink_target_edited(self):
        real = self.dir / "dotfiles"
        real.mkdir()
        target = real / "tidepool.conf"
        self.path.rename(target)
        os.symlink(str(target), str(self.path))
        written, msg = place_in_group(str(self.path), SANDY, "/home/user/dev/tidepool")
        self.assertTrue(written, msg)
        self.assertTrue(os.path.islink(self.path))
        self.assertEqual(target.read_text(), (FIX / "sandy.expected").read_text())

    def test_waits_for_lock(self):
        fd = os.open(str(self.path), os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX)
        result = []
        t = threading.Thread(target=lambda: result.append(
            place_in_group(str(self.path), SANDY, "/home/user/dev/tidepool")))
        t.start()
        time.sleep(0.3)
        self.assertEqual(self.path.read_text(), TEXT)
        self.assertEqual(result, [])
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
        t.join(10)
        self.assertTrue(result[0][0], result)
        self.assertEqual(self.path.read_text(), (FIX / "sandy.expected").read_text())

    def test_reports_group_gone_and_bad_config(self):
        self.path.write_text(TEXT.replace("[group research]", "[group other]"))
        written, msg = place_in_group(str(self.path), RESEARCH, "/w")
        self.assertFalse(written)
        self.assertEqual(msg, "tidepool: %s has no group research now; not changed"
                         % self.path)
        self.path.write_text("garbage\n")
        written, msg = place_in_group(str(self.path), RESEARCH, "/w")
        self.assertFalse(written)
        self.assertTrue(msg.startswith("tidepool: %s: " % self.path))
        self.assertTrue(msg.endswith("; not changed"))
        self.path.write_bytes(b"\xff\xfe")
        written, msg = place_in_group(str(self.path), RESEARCH, "/w")
        self.assertFalse(written)
        self.assertIn("not valid UTF-8", msg)

    def test_replace_file_removes_temp_on_failure(self):
        with mock.patch.object(confedit.os, "chmod", side_effect=OSError(1, "no")):
            with self.assertRaises(OSError):
                replace_file(str(self.path), b"x", 0o600)
        self.assertEqual(os.listdir(self.dir), ["tidepool.conf"])
        self.assertEqual(self.path.read_text(), TEXT)


if __name__ == "__main__":
    unittest.main()
