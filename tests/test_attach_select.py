import io
import os
import pty
import select
import sys
import termios
import threading
from unittest import mock
import time
import unittest

from tidepool.attach import (DA_QUERY, DA_REPLY, ENTER, ENTER_PROMPT, FOCUS_IN,
                             FOCUS_OFF, FOCUS_ON, LEAVE, SELECT_PROMPT,
                             InputParser, render_placeholder, wait_for_select)
from tidepool.listing import LEGEND

from tests.fakes.pty_terminal import bound_test, can_pty, masked
from tests.test_attach_cli import Base

DA = b"\x1b[?62;4c"


def events(data):
    p = InputParser()
    return [e for e in (p.feed(b) for b in data) if e]


class ParserTest(unittest.TestCase):
    def test_events(self):
        table = [
            (b"\x1b[I", [FOCUS_IN]),
            (b"\n", [ENTER]),
            (b"\r", [ENTER]),
            (b"\x04", [LEAVE]),
            (b"\x1b[O", []),
            (b"\x1b[A", []),
            (b"\x1bOA", []),
            (b"\x1b[1;5A", []),
            (b"\x1b[1I", []),
            (b"\x1b[?I", []),
            (b"abc", []),
            (b"\x1b", []),
            (b"\x1b[", []),
            (b"\x1bx", []),
            (b"\x1b[" + b"1;" * 20, []),
            (b"\x1b[?62;4c", [DA_REPLY]),
            (b"\x1b\n", [ENTER]),
            (b"\x1b\x04", [LEAVE]),
            (b"\x1b\x1b[I", [FOCUS_IN]),
            (b"\x1b[\xc3\xa9", []),
            (b"\x1b[" + b"1;" * 20 + b"I", []),
        ]
        for data, want in table:
            self.assertEqual(events(data), want, data)

    def test_split_feed(self):
        p = InputParser()
        self.assertEqual([p.feed(0x1B), p.feed(0x5B), p.feed(0x49)],
                         [None, None, FOCUS_IN])

    def test_long_sequence_dropped_then_normal(self):
        self.assertEqual(events(b"\x1b[" + b"1" * 60 + b"\n"), [ENTER])


class WaitPipeTest(unittest.TestCase):
    def run_wait(self, data):
        r, w = os.pipe()
        os.write(w, data)
        os.close(w)
        out = io.StringIO()
        try:
            return wait_for_select(r, out), out.getvalue()
        finally:
            os.close(r)

    def test_table(self):
        for data, want in [(b"\x1b[I", True), (b"\n", True), (b"\x04", False),
                           (b"", False), (b"\x1b[O", False), (b"\x1b[A", False),
                           (b"abc", False), (b"\x1b", False), (b"\x1b[", False),
                           (b"\x1b[O\x1b[I", True), (b"hi\x1b[A\r", True)]:
            got, out = self.run_wait(data)
            self.assertIs(got, want, data)
            self.assertEqual(out, "")

    def test_closed_fd(self):
        r, w = os.pipe()
        os.close(r)
        os.close(w)
        self.assertFalse(wait_for_select(r, io.StringIO()))


@unittest.skipUnless(can_pty(), "no pty available")
class WaitPtyTest(unittest.TestCase):
    """`wait_for_select` on an in-process pty.

    Input is always written to the master only after the function has switched
    the terminal out of canonical mode (it has then written FOCUS_ON to `out`),
    so no test depends on how a platform carries a half-typed line across the
    mode switch (BSD and Linux differ there). Every test has a watchdog."""

    def setUp(self):
        bound_test(self)

    def pair(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        return master, slave

    def after_focus_on(self, out, steps):
        """In a thread: wait until FOCUS_ON is in `out`, then run `steps()`."""
        def run():
            end = time.time() + 10
            while FOCUS_ON not in out.getvalue() and time.time() < end:
                time.sleep(0.01)
            steps()
        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)

    def wait_for(self, out, text, timeout=10):
        end = time.time() + timeout
        while text not in out.getvalue() and time.time() < end:
            time.sleep(0.01)

    def test_error_restores(self):
        master, slave = self.pair()
        saved = masked(termios.tcgetattr(slave))

        class Boom(io.StringIO):
            def write(self, s):
                raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            wait_for_select(slave, Boom())
        self.assertEqual(masked(termios.tcgetattr(slave)), saved)

    def test_focus_in_in_process(self):
        master, slave = self.pair()
        saved = masked(termios.tcgetattr(slave))
        seen = {}
        out = io.StringIO()

        def terminal():
            lflag = termios.tcgetattr(slave)[3]
            seen["echo"] = bool(lflag & termios.ECHO)
            seen["icanon"] = bool(lflag & termios.ICANON)
            os.write(master, b"\x1b[I")
            self.wait_for(out, DA_QUERY)
            os.write(master, DA)

        self.after_focus_on(out, terminal)
        self.assertTrue(wait_for_select(slave, out))
        self.assertEqual(out.getvalue(), FOCUS_ON + FOCUS_OFF + DA_QUERY)
        self.assertEqual(seen, {"echo": False, "icanon": False})
        self.assertEqual(masked(termios.tcgetattr(slave)), saved)

    def queued_after(self, master, slave):
        """What the slave reads once a newline follows (a flush removes the rest).
        Reads until the newline arrives, up to a bound."""
        os.write(master, b"\n")
        got = b""
        end = time.time() + 5
        while not got.endswith(b"\n") and time.time() < end:
            if select.select([slave], [], [], 0.1)[0]:
                got += os.read(slave, 100)
        return got

    def test_deadline_flushes_queued_bytes(self):
        master, slave = self.pair()
        out = io.StringIO()

        def late_fence(fd, timeout):
            os.write(master, b"\x1b[O")  # arrives, unread, as the deadline passes
            time.sleep(0.2)  # let the terminal deliver it to the input queue
            return False

        self.after_focus_on(out, lambda: os.write(master, b"\n"))
        with mock.patch("tidepool.attach._fence", late_fence):
            self.assertTrue(wait_for_select(slave, out))
        self.assertEqual(self.queued_after(master, slave), b"\n")

    def test_reply_in_time_keeps_later_bytes(self):
        master, slave = self.pair()
        out = io.StringIO()

        def fence(fd, timeout):
            os.write(master, b"after")  # typed after the reply: not ours to drop
            time.sleep(0.2)
            return True

        self.after_focus_on(out, lambda: os.write(master, b"\n"))
        with mock.patch("tidepool.attach._fence", fence):
            self.assertTrue(wait_for_select(slave, out))
        self.assertEqual(self.queued_after(master, slave), b"after\n")

    def test_error_flushes_queued_bytes(self):
        master, slave = self.pair()
        out = io.StringIO()

        def broken(self, byte):
            raise RuntimeError("boom")

        def typed():
            os.write(master, b"abcd")
            time.sleep(0.2)

        self.after_focus_on(out, typed)
        with mock.patch.object(InputParser, "feed", broken):
            with self.assertRaises(RuntimeError):
                wait_for_select(slave, out)
        # "a" was read before the error; "bcd" was queued and must be flushed.
        self.assertEqual(self.queued_after(master, slave), b"\n")


class PromptTest(unittest.TestCase):
    ARGS = ("host-a", "/w", "2026-12-01T08:00:00Z")

    def test_select_last_line(self):
        for clients in (0, 2):
            e = render_placeholder(*self.ARGS, clients, name="n")
            s = render_placeholder(*self.ARGS, clients, name="n", on_select=True)
            self.assertTrue(e.endswith(ENTER_PROMPT))
            self.assertTrue(s.endswith(SELECT_PROMPT))
            self.assertEqual(s[:-len(SELECT_PROMPT)], e[:-len(ENTER_PROMPT)])
        self.assertEqual(
            SELECT_PROMPT,
            "Attaches when you switch to this tab; press Enter to attach now, "
            "or Ctrl-D to leave.\n")

    def test_select_warning_kept(self):
        s = render_placeholder(*self.ARGS, 1, on_select=True)
        self.assertIn(LEGEND, s)

    def test_default_is_enter_text(self):
        self.assertIn("Press Enter to attach, or Ctrl-D to leave.\n",
                      render_placeholder(*self.ARGS, 0))


class UsageTest(Base):
    def test_on_select_needs_placeholder(self):
        r = self.run_attach(["--on-select", "--", "host-a", "/w"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("--on-select", r.stderr)
        self.assertIn("--placeholder", r.stderr)
        self.assertEqual(self.fh.log(), [])


if __name__ == "__main__":
    unittest.main()
