import re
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
