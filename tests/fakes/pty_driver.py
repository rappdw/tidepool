"""Run a command on a pseudo-terminal and converse with it. Not a test module."""

import os
import pty
import select
import subprocess
import time


class PtyRun:
    def __init__(self, argv, env, cwd):
        self.master, slave = pty.openpty()
        self.proc = subprocess.Popen(
            argv, env=env, cwd=cwd, stdin=slave, stdout=slave, stderr=slave,
            start_new_session=True)
        os.close(slave)
        self.raw = b""
        self.eof = False

    def _read(self, timeout):
        if self.eof:
            return False
        ready, _, _ = select.select([self.master], [], [], timeout)
        if not ready:
            return False
        try:
            data = os.read(self.master, 4096)
        except OSError:  # EIO at EOF on Linux
            data = b""
        if data == b"":
            self.eof = True
            return False
        self.raw += data
        return True

    def output(self):
        return self.raw.decode("utf-8", "replace").replace("\r\n", "\n")

    def expect(self, text, timeout=15):
        end = time.time() + timeout
        while text not in self.output():
            left = end - time.time()
            if left <= 0 or (self.eof and not self._read(0)):
                if text not in self.output():
                    self.close()
                    raise AssertionError(
                        "did not see %r within %gs; output so far:\n%s"
                        % (text, timeout, self.output()))
            self._read(min(left, 0.2) if left > 0 else 0)
        return self.output()

    def send(self, data):
        os.write(self.master, data)

    def wait(self, timeout=30):
        end = time.time() + timeout
        while self.proc.poll() is None:
            if time.time() > end:
                self.close()
                raise AssertionError("did not exit within %gs; output:\n%s"
                                     % (timeout, self.output()))
            self._read(0.1)
        while self._read(0.1):
            pass
        rc = self.proc.returncode
        self.close()
        return rc

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        try:
            os.close(self.master)
        except OSError:
            pass
