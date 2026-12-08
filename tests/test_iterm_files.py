import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tidepool import iterm_files
from tidepool.iterm_files import (default_profiles_dir, default_state_dir,
                                  default_tidepool_command, parse_tidepool_command,
                                  read_previous, write_atomic, write_profiles)

ROOT = Path(__file__).resolve().parent.parent


class PathTest(unittest.TestCase):
    def test_defaults_under_home(self):
        env = {"HOME": "/Users/user"}
        self.assertEqual(default_profiles_dir(env),
                         "/Users/user/Library/Application Support/iTerm2/DynamicProfiles")
        self.assertEqual(default_state_dir(env),
                         "/Users/user/Library/Application Support/tidepool")


class CommandTest(unittest.TestCase):
    def test_found_on_path_made_absolute(self):
        got = default_tidepool_command(which=lambda n: "bin/tidepool")
        self.assertEqual(got, [os.path.abspath("bin/tidepool")])

    def test_checkout_fallback(self):
        got = default_tidepool_command(which=lambda n: None, executable="/py/python3",
                                       checkout="/src/tidepool")
        self.assertEqual(got, ["/usr/bin/env", "PYTHONPATH=/src/tidepool",
                               "/py/python3", "-m", "tidepool"])

    def test_default_checkout_is_this_repository(self):
        got = default_tidepool_command(which=lambda n: None)
        self.assertEqual(got[1], "PYTHONPATH=" + str(ROOT))

    def test_parse(self):
        self.assertEqual(parse_tidepool_command("'/a b/py' -m tidepool"),
                         ["/a b/py", "-m", "tidepool"])
        for bad in ("", "   ", "'unbalanced"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_tidepool_command(bad)


class AtomicTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.pdir = self.root / "iTerm2" / "DynamicProfiles"

    def test_temp_outside_profiles_dir(self):
        self.pdir.mkdir(parents=True)
        seen = {}
        real = os.replace

        def spy(src, dst):
            seen["src"] = src
            seen["listing"] = os.listdir(str(self.pdir))
            return real(src, dst)

        with mock.patch("tidepool.iterm_files.os.replace", spy):
            path = write_profiles(str(self.pdir), "{}\n")
        self.assertEqual(os.path.dirname(seen["src"]), str(self.pdir.parent))
        self.assertEqual(seen["listing"], [])
        self.assertEqual(path, str(self.pdir / "tidepool.json"))
        self.assertEqual(os.listdir(str(self.pdir)), ["tidepool.json"])
        self.assertEqual(os.listdir(str(self.pdir.parent)), ["DynamicProfiles"])
        self.assertEqual(Path(path).read_text("utf-8"), "{}\n")

    def test_failure_keeps_old_file_and_removes_temp(self):
        self.pdir.mkdir(parents=True)
        (self.pdir / "tidepool.json").write_text("old")
        with mock.patch("tidepool.iterm_files.os.replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                write_profiles(str(self.pdir), "new")
        self.assertEqual((self.pdir / "tidepool.json").read_text(), "old")
        self.assertEqual(os.listdir(str(self.pdir)), ["tidepool.json"])
        self.assertEqual(os.listdir(str(self.pdir.parent)), ["DynamicProfiles"])

    def test_creates_missing_folders(self):
        path = write_profiles(str(self.pdir), "x")
        self.assertEqual(Path(path).read_text(), "x")

    def test_layout_and_document_atomic_in_state_dir(self):
        state = self.root / "state"
        seen = []
        real = os.replace

        def spy(src, dst):
            seen.append((os.path.dirname(src), os.path.basename(src)))
            return real(src, dst)

        with mock.patch("tidepool.iterm_files.os.replace", spy):
            write_atomic(str(state / "iterm-layout.json"), "L")
            write_atomic(str(state / "iterm-document.json"), "D")
        self.assertEqual([d for d, _ in seen], [str(state)] * 2)
        self.assertEqual(sorted(os.listdir(str(state))),
                         ["iterm-document.json", "iterm-layout.json"])
        self.assertEqual(oct((state / "iterm-layout.json").stat().st_mode & 0o777), "0o644")


class ReadPreviousTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "iterm-document.json")

    def test_missing_is_quiet(self):
        self.assertEqual(read_previous(self.path), (None, None))

    def test_bad_files_warn(self):
        for name, data in (("not json", b"{"), ("not utf8", b"\xff\xfe"),
                           ("bad shape", b'{"schema_version": 1}'),
                           ("wrong version", b'{"schema_version": 2}')):
            with self.subTest(name):
                Path(self.path).write_bytes(data)
                doc, warning = read_previous(self.path)
                self.assertIsNone(doc)
                self.assertTrue(warning.startswith(self.path + ": ignored ("), warning)
                self.assertTrue(warning.endswith("); nothing carried forward"))

    def test_good_document_returned(self):
        good = json.loads((ROOT / "tests/fixtures/merge/document-grouped.json").read_text())
        Path(self.path).write_text(json.dumps(good))
        doc, warning = read_previous(self.path)
        self.assertEqual(doc, good)
        self.assertIsNone(warning)

    def test_unreadable_directory_warns(self):
        os.mkdir(self.path)
        doc, warning = read_previous(self.path)
        self.assertIsNone(doc)
        self.assertIn("ignored", warning)


if __name__ == "__main__":
    unittest.main()
