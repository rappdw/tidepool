"""A pseudo-terminal that keeps its slave open, so tests can read the terminal
settings while and after a process runs. Not a test module."""

import os
import pty
import select
import signal
import subprocess
import termios
import time


def can_pty():
    try:
        m, s = pty.openpty()
    except OSError:
        return False
    os.close(m)
    os.close(s)
    return True


def masked(attrs):
    """Terminal attributes with the PENDIN bit (set by the OS on tcsetattr) cleared."""
    got = list(attrs)
    got[3] &= ~getattr(termios, "PENDIN", 0)
    return got


class PtyTerminal:
    def __init__(self, argv, env, cwd):
        self.master, self.slave = pty.openpty()
        self.initial = termios.tcgetattr(self.slave)
        self.proc = subprocess.Popen(
            argv, env=env, cwd=cwd, stdin=self.slave, stdout=self.slave,
            stderr=self.slave, start_new_session=True)
        self.raw = b""
        self.mark = 0

    def _read(self, timeout):
        ready, _, _ = select.select([self.master], [], [], timeout)
        if not ready:
            return False
        try:
            data = os.read(self.master, 4096)
        except OSError:
            return False
        if data == b"":
            return False
        self.raw += data
        return True

    def pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self._read(min(0.05, max(0.0, end - time.time())))

    def expect(self, data, timeout=10, after=0):
        """Wait until `data` is in the raw stream at or after offset `after`;
        return the offset just past it."""
        end = time.time() + timeout
        while True:
            i = self.raw.find(data, after)
            if i >= 0:
                return i + len(data)
            left = end - time.time()
            if left <= 0:
                self.close()
                raise AssertionError(
                    "did not see %r within %gs; raw so far:\n%r"
                    % (data, timeout, self.raw))
            self._read(min(left, 0.2))

    def send(self, data):
        os.write(self.master, data)

    def signal(self, sig):
        self.proc.send_signal(sig)

    def attrs(self):
        return termios.tcgetattr(self.slave)

    def wait(self, timeout=15):
        end = time.time() + timeout
        while self.proc.poll() is None:
            if time.time() > end:
                self.close()
                raise AssertionError("did not exit within %gs; raw:\n%r"
                                     % (timeout, self.raw))
            self._read(0.1)
        self.pump(0.2)
        return self.proc.returncode

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def bound_test(case, seconds=20):
    """Make a hang in `case` fail within `seconds` (SIGALRM in the main thread
    interrupts a blocked read, select or terminal call and raises). Must be
    called from setUp; the alarm is cancelled when the test ends."""
    def expired(signum, frame):
        raise AssertionError(
            "%s: no result within %d s (a pty read or terminal call blocked)"
            % (case.id(), seconds))
    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(seconds)

    def cancel():
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    case.addCleanup(cancel)
