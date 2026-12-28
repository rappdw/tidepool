"""Asking iTerm2 to refresh: what is run, and what each answer leads to.
`osascript` is never run; `which` and `run` are injected."""

import io
import subprocess
import unittest

from tidepool.iterm_refresh import ask_argv, ask_iterm, refresh_window

OSA = "/fake/bin/osascript"


class AskTest(unittest.TestCase):
    def ask(self, stdout=b"", code=0, stderr=b"", error=None, found=OSA):
        self.calls = []

        def which(name, path=None):
            self.assertEqual((name, path), ("osascript", "/p"))
            return found

        def run(argv, **kw):
            self.calls.append((argv, kw))
            if error is not None:
                raise error
            return subprocess.CompletedProcess(argv, code, stdout, stderr)

        return ask_iterm({"PATH": "/p"}, which=which, run=run)

    def test_script_never_launches(self):
        self.assertEqual(ask_argv(OSA), [
            OSA,
            "-e", 'if application "iTerm2" is running then',
            "-e", 'tell application "iTerm2" to invoke API expression '
                  '"tidepool_refresh()"',
            "-e", 'return "sent"',
            "-e", "end if",
            "-e", 'return "not running"',
        ])

    def test_sent(self):
        self.assertEqual(self.ask(b"sent\n"), ("sent", ""))
        ((argv, kw),) = self.calls
        self.assertEqual(argv, ask_argv(OSA))
        self.assertEqual(kw["timeout"], 30.0)
        self.assertEqual(kw["stdin"], subprocess.DEVNULL)
        self.assertEqual(kw["env"], {"PATH": "/p"})

    def test_not_running(self):
        self.assertEqual(self.ask(b"not running\n"), ("not-running", ""))

    def test_failures(self):
        self.assertEqual(self.ask(found=None),
                         ("failed", "osascript was not found"))
        self.assertEqual(self.calls, [])
        self.assertEqual(
            self.ask(error=subprocess.TimeoutExpired("osascript", 30)),
            ("failed", "osascript did not finish within 30 seconds"))
        self.assertEqual(self.ask(error=OSError(8, "Exec format error")),
                         ("failed", "Exec format error"))
        self.assertEqual(
            self.ask(code=1, stderr=b"not allowed (-1743)\n"),
            ("failed",
             "osascript exited with status 1: not allowed (-1743)"))
        result, why = self.ask(b"odd\x1b" + b"x" * 200)
        self.assertEqual(result, "failed")
        self.assertTrue(why.startswith("osascript said odd"), why)
        self.assertNotIn("\x1b", why)
        self.assertLess(len(why), 120)


class RefreshWindowTest(unittest.TestCase):
    def refresh(self, answer, status=0):
        out, err = io.StringIO(), io.StringIO()
        ran = []

        def run_iterm():
            ran.append(1)
            return status

        refresh_window({}, out, err, run_iterm, ask=lambda env: answer)
        return out.getvalue(), err.getvalue(), len(ran)

    def test_sent_runs_nothing_else(self):
        out, err, ran = self.refresh(("sent", ""))
        self.assertTrue(out.startswith(
            "Asked iTerm2 to refresh the tidepool window;"), out)
        self.assertEqual((err, ran), ("", 0))

    def test_not_running(self):
        out, err, ran = self.refresh(("not-running", ""), status=1)
        self.assertEqual((out, ran), ("", 1))
        self.assertEqual(err, (
            "tidepool: restore: iTerm2 is not running; updating the profiles "
            "with tidepool iterm instead\n"
            "tidepool: restore: open iTerm2 and press the refresh key to open "
            "tabs for the restored sessions\n"))

    def test_failed(self):
        _, err, ran = self.refresh(("failed", "why"), status=2)
        self.assertEqual(ran, 1)
        self.assertEqual(err, (
            "tidepool: restore: could not ask iTerm2 to refresh (why); running "
            "tidepool iterm instead\n"
            "tidepool: restore: tidepool iterm exited with status 2\n"
            "tidepool: restore: press the refresh key to open tabs for the "
            "restored sessions\n"))


if __name__ == "__main__":
    unittest.main()
