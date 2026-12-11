import re
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path

import tidepool

ROOT = Path(__file__).resolve().parent.parent


class VersionTest(unittest.TestCase):
    def run_version(self):
        return subprocess.run([sys.executable, "-m", "tidepool", "--version"],
                              cwd=str(ROOT), capture_output=True, text=True,
                              timeout=60)

    def test_version_option(self):
        r = self.run_version()
        self.assertEqual(r.stdout, "tidepool 0.10.0\n")
        self.assertEqual(r.stderr, "")
        self.assertEqual(r.returncode, 0)

    def test_version_matches_package(self):
        self.assertRegex(tidepool.__version__, r"^[0-9]+\.[0-9]+\.[0-9]+$")
        self.assertEqual(self.run_version().stdout,
                         "tidepool %s\n" % tidepool.__version__)


class FullVersionTest(unittest.TestCase):
    """The installer's _build file adds +COMMIT (docs/DESIGN.md 3.6)."""

    def version_with(self, content):
        from tidepool.cli import full_version
        with tempfile.TemporaryDirectory() as d:
            if content is not None:
                with open(Path(d) / "_build", "wb") as f:
                    f.write(content)
            return full_version(d)

    def test_no_file_is_plain(self):
        self.assertEqual(self.version_with(None), tidepool.__version__)

    def test_commit_is_appended(self):
        self.assertEqual(self.version_with(b"0123456\n"),
                         tidepool.__version__ + "+0123456")
        self.assertEqual(self.version_with(b"0123456.dirty\n"),
                         tidepool.__version__ + "+0123456.dirty")

    def test_bad_content_is_ignored(self):
        for bad in (b"", b"012345\n", b"0123456X\n", b"ABCDEF0\n", b"../x\n",
                    b"0123456.dirty.dirty\n", b"0123456 extra\n", b"\xff\xfe"):
            with self.subTest(bad=bad):
                self.assertEqual(self.version_with(bad), tidepool.__version__)

    def test_checkout_has_no_build_file(self):
        self.assertFalse((ROOT / "tidepool" / "_build").exists())
        self.assertEqual(self.run_version_text(), "tidepool %s\n" % tidepool.__version__)

    def run_version_text(self):
        return subprocess.run([sys.executable, "-m", "tidepool", "--version"],
                              cwd=str(ROOT), capture_output=True, text=True,
                              timeout=60).stdout
