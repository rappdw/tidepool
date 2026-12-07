import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path

from tidepool.cli import main

ROOT = Path(__file__).resolve().parent.parent


def run(*args):
    return subprocess.run(
        [sys.executable, "-m", "tidepool", *args],
        cwd=str(ROOT), capture_output=True, text=True, timeout=30,
    )


class CliTest(unittest.TestCase):
    def test_no_arguments_prints_usage(self):
        r = run()
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("usage: tidepool"), r.stderr)
        self.assertEqual(r.stdout, "")

    def test_help_exits_zero(self):
        r = run("--help")
        self.assertEqual(r.returncode, 0)
        self.assertTrue(r.stdout.startswith("usage: tidepool"), r.stdout)

    def test_unknown_argument_is_an_error(self):
        r = run("anything")
        self.assertEqual(r.returncode, 2)
        self.assertIn("tidepool: error:", r.stderr)

    def test_main_without_arguments_returns_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main([]), 2)
        self.assertTrue(err.getvalue().startswith("usage: tidepool"))

    def test_main_help_exits_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        self.assertTrue(out.getvalue().startswith("usage: tidepool"))


if __name__ == "__main__":
    unittest.main()
