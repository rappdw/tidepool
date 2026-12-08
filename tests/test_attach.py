import io
import os
import pty
import sys
import tempfile
import unittest
from datetime import timedelta, timezone
from unittest import mock

try:
    import termios
    import tty
except ImportError:  # pragma: no cover
    termios = None

from tidepool import attach
from tidepool.attach import (
    GONE, RETRY, STOP, Decision, attach_loop, decide, describe_failure,
    launch_failure_message, next_streak, render_placeholder, retry_delay,
    retry_message, run_attach, run_attempt, stop_message, wait_for_enter,
)
from tidepool.hosts import ATTACH_SSH_OPTIONS, Host, attach_args, sandy_argv
from tidepool.listing import LEGEND

from tests.fakes import FakeHosts

REMOTE = Host("host-a")
LOCAL = Host("mac", local=True)
EST = timezone(timedelta(hours=-5))


class DecideTest(unittest.TestCase):
    def test_zero_stops_with_0(self):
        self.assertEqual(decide(0), Decision(STOP, 0))

    def test_three_stops_with_3(self):
        self.assertEqual(decide(3), Decision(STOP, 3))

    def test_four_is_gone_with_4(self):
        self.assertEqual(decide(4), Decision(GONE, 4))

    def test_other_codes_retry(self):
        for rc in (1, 2, 5, 126, 127, 130, 255):
            self.assertEqual(decide(rc), Decision(RETRY, None), rc)

    def test_signals_retry_never_gone(self):
        for rc in (-1, -2, -3, -4, -9, -15):
            self.assertEqual(decide(rc), Decision(RETRY, None), rc)


class DelayTest(unittest.TestCase):
    def test_delays_1_2_4_8_then_15(self):
        self.assertEqual([retry_delay(n) for n in range(1, 9)],
                         [1, 2, 4, 8, 15, 15, 15, 15])

    def test_streak_below_1_rejected(self):
        with self.assertRaises(ValueError):
            retry_delay(0)

    def test_long_attempt_resets_streak(self):
        self.assertEqual(next_streak(5, 60.0), 1)
        self.assertEqual(next_streak(5, 59.9), 6)


class MessageTest(unittest.TestCase):
    def test_retry_message_remote(self):
        self.assertEqual(
            retry_message(REMOTE, 255, 2),
            "tidepool: host-a: ssh exited with status 255; reconnecting in 2 s "
            "(Ctrl-C to stop)")

    def test_retry_message_signal(self):
        self.assertEqual(describe_failure(REMOTE, -9), "ssh was killed by signal 9")
        self.assertEqual(describe_failure(LOCAL, -9), "sandy was killed by signal 9")

    def test_retry_message_127_names_sandy_path(self):
        self.assertEqual(
            describe_failure(REMOTE, 127),
            "ssh exited with status 127 (is sandy at ~/.local/bin/sandy on host-a?)")

    def test_retry_message_local(self):
        self.assertEqual(
            retry_message(LOCAL, 1, 15),
            "tidepool: mac: sandy exited with status 1; reconnecting in 15 s "
            "(Ctrl-C to stop)")

    def test_stop_messages(self):
        self.assertEqual(stop_message(REMOTE, "/w", decide(0)),
                         "tidepool: host-a: the session has ended")
        self.assertEqual(stop_message(REMOTE, "/w", decide(3)),
                         "tidepool: host-a: detached; the session is still running")
        self.assertEqual(
            stop_message(REMOTE, "/w\x1b", decide(4)),
            "tidepool: host-a: no session for /w\\x1b: it has ended or was never "
            "started")

    def test_launch_failure_messages(self):
        self.assertEqual(launch_failure_message(REMOTE, "ssh", FileNotFoundError()),
                         "tidepool: host-a: ssh was not found on PATH")
        self.assertEqual(
            launch_failure_message(LOCAL, "/h/sandy", FileNotFoundError()),
            "tidepool: mac: sandy not found at /h/sandy on this machine")
        self.assertEqual(
            launch_failure_message(LOCAL, "/h/sandy", PermissionError()),
            "tidepool: mac: sandy at /h/sandy on this machine is not executable")
        self.assertEqual(
            launch_failure_message(REMOTE, "/bin/ssh", OSError(8, "Exec format error")),
            "tidepool: host-a: could not run /bin/ssh: Exec format error")


class ArgvTest(unittest.TestCase):
    def test_remote_attach_argv_is_exact(self):
        self.assertEqual(
            sandy_argv(REMOTE, attach_args("/w/a b"), ssh_options=ATTACH_SSH_OPTIONS),
            ["ssh", "-t", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
             "-o", "ConnectTimeout=15", "host-a",
             "~/.local/bin/sandy --attach --workspace '/w/a b'"])

    def test_local_attach_argv(self):
        self.assertEqual(
            sandy_argv(LOCAL, attach_args("/w/a b"), ssh_options=ATTACH_SSH_OPTIONS,
                       env={"HOME": "/x/h"}),
            ["/x/h/.local/bin/sandy", "--attach", "--workspace", "/w/a b"])

    def test_attach_uses_shared_sandy_argv(self):
        calls = []

        def recording(host, args, **kw):
            calls.append((host, list(args), kw["ssh_options"]))
            return sandy_argv(host, args, **kw)

        with FakeHosts() as fh:
            env = fh.env()
            err = io.StringIO()
            with mock.patch.object(attach, "sandy_argv", recording), \
                    mock.patch.object(attach, "run_attempt", lambda *a, **k: 3):
                rc = run_attach(REMOTE, "/w/x", env=env, err=err)
        self.assertEqual(rc, 3)
        self.assertEqual(calls, [(REMOTE, attach_args("/w/x"), ATTACH_SSH_OPTIONS)])


class LoopTest(unittest.TestCase):
    def run_loop(self, results, host=REMOTE, clock=None, sleep=None):
        it = iter(results)
        calls = []

        def attempt():
            calls.append(1)
            r = next(it)
            if isinstance(r, BaseException):
                raise r
            return r

        sleeps = []
        err = io.StringIO()
        kw = {}
        if clock:
            kw["clock"] = clock
        rc = attach_loop(host, "/w", attempt, err=err,
                         sleep=sleep or sleeps.append, **kw)
        return rc, calls, sleeps, err.getvalue()

    def test_stops_immediately_on_first_stop(self):
        rc, calls, sleeps, err = self.run_loop([0])
        self.assertEqual((rc, len(calls), sleeps), (0, 1, []))

    def test_interrupt_during_wait_propagates(self):
        calls = []

        def boom(_):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            attach_loop(REMOTE, "/w", lambda: calls.append(1) or 255,
                        err=io.StringIO(), sleep=boom)
        self.assertEqual(len(calls), 1)

    def test_reset_after_long_attempt(self):
        t = [0.0]
        durations = iter([1, 1, 120, 1, 1])
        results = iter([255, 255, 255, 255, 3])

        def attempt():
            t[0] += next(durations)
            return next(results)

        sleeps = []
        rc = attach_loop(REMOTE, "/w", attempt, err=io.StringIO(),
                         sleep=sleeps.append, clock=lambda: t[0])
        self.assertEqual(rc, 3)
        self.assertEqual(sleeps, [1, 2, 1, 2])

    def test_launch_error_mid_loop_exits_127(self):
        rc, calls, sleeps, err = self.run_loop([255, FileNotFoundError(2, 'No such file', '/h/sandy')], host=LOCAL)
        self.assertEqual(rc, 127)
        self.assertEqual(len(calls), 2)
        self.assertIn("tidepool: mac: sandy not found at /h/sandy on this machine", err)

    def test_sequence_against_fake_ssh(self):
        with FakeHosts() as fh:
            fh.add_remote("host-a", sequence=[255, 1, {"signal": 9}, 127, 4])
            env = fh.env()
            argv = sandy_argv(REMOTE, attach_args("/w"), ssh_options=ATTACH_SSH_OPTIONS)
            exe = os.path.join(str(fh.bin_dir), "ssh")
            sleeps = []
            err = io.StringIO()
            rc = attach_loop(
                REMOTE, "/w",
                lambda: run_attempt(argv, exe, env, terminal_fd=None),
                err=err, sleep=sleeps.append)
            log = fh.log()
        self.assertEqual(rc, 4)
        self.assertEqual(sleeps, [1, 2, 4, 8])
        self.assertEqual([r["attempt"] for r in log if r["role"] == "ssh"],
                         [0, 1, 2, 3, 4])
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 5)
        for l, status in zip(lines[:4], ["ssh exited with status 255",
                                         "ssh exited with status 1",
                                         "ssh was killed by signal 9",
                                         "ssh exited with status 127"]):
            self.assertIn(status, l)
        self.assertEqual(lines[4], "tidepool: host-a: no session for /w: it has ended "
                                   "or was never started")


class PlaceholderTest(unittest.TestCase):
    def test_exact_text_with_warning(self):
        self.assertEqual(
            render_placeholder("host-a", "/home/user/dev/project",
                               "2026-12-01T08:00:00Z", 2, tz=EST),
            "host       host-a\n"
            "workspace  /home/user/dev/project\n"
            "started    2026-12-01 03:00\n"
            "clients    2 !\n"
            "\n" + LEGEND + "\n"
            "\n"
            "Press Enter to attach, or Ctrl-D to leave.\n")

    def test_no_warning_at_zero(self):
        text = render_placeholder("h", "/w", "2026-12-01T08:00:00Z", 0, tz=EST)
        self.assertIn("clients    0\n", text)
        self.assertNotIn(LEGEND, text)
        self.assertEqual(text.splitlines()[4:], ["", "Press Enter to attach, or "
                                                 "Ctrl-D to leave."])

    def test_unknowns(self):
        text = render_placeholder("h", "/w", None, None)
        self.assertIn("started    unknown\n", text)
        self.assertIn("clients    unknown\n", text)
        self.assertNotIn(LEGEND, text)

    def test_control_chars_escaped(self):
        text = render_placeholder("h\x1b[2J", "/w\x07x", None, None)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\x07", text)
        self.assertIn("h\\x1b[2J", text)


class EnterTest(unittest.TestCase):
    def read(self, data):
        r, w = os.pipe()
        os.write(w, data)
        os.close(w)
        try:
            result = wait_for_enter(r)
            rest = os.read(r, 100)
        finally:
            os.close(r)
        return result, rest

    def test_enter(self):
        self.assertEqual(self.read(b"\nTYPED"), (True, b"TYPED"))

    def test_text_then_enter(self):
        self.assertEqual(self.read(b"xyz\n"), (True, b""))

    def test_eof(self):
        self.assertEqual(self.read(b""), (False, b""))
        self.assertEqual(self.read(b"abc"), (False, b""))

    def test_closed_fd_is_eof(self):
        r, w = os.pipe()
        os.close(r)
        os.close(w)
        self.assertFalse(wait_for_enter(r))


def _can_pty():
    try:
        m, s = pty.openpty()
    except OSError:
        return False
    os.close(m)
    os.close(s)
    return termios is not None


@unittest.skipUnless(_can_pty(), "no pty available")
class TerminalTest(unittest.TestCase):
    CHILD = ("import sys, tty\n"
             "f = open(sys.argv[1], 'r+b', buffering=0)\n"
             "tty.setraw(f.fileno())\n")

    def test_attributes_restored(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        saved = termios.tcgetattr(slave)
        argv = [sys.executable, "-c", self.CHILD, os.ttyname(slave)]
        env = dict(os.environ)
        self.assertEqual(run_attempt(argv, sys.executable, env, terminal_fd=None), 0)
        self.assertNotEqual(termios.tcgetattr(slave), saved)
        termios.tcsetattr(slave, termios.TCSADRAIN, saved)
        self.assertEqual(run_attempt(argv, sys.executable, env, terminal_fd=slave), 0)
        # macOS/BSD sets PENDIN on tcsetattr (pending input to reprint); mask
        # only that lflag bit, compare every other field and bit exactly.
        pendin = getattr(termios, "PENDIN", 0)
        got = termios.tcgetattr(slave)
        got[3] &= ~pendin
        want = list(saved)
        want[3] &= ~pendin
        self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
