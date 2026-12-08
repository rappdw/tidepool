import fcntl
import json
import os
import select
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from tidepool.iterm_files import lock_path, refresh_lock

from tests.fakes import FakeHosts, fixture_file

ROOT = Path(__file__).resolve().parent.parent
TWO = fixture_file("print-state/light-two-sessions.json")
WAITING = "tidepool: iterm: another refresh is running; waiting for it to finish\n"


def read_line(stream, timeout=10.0):
    ready, _, _ = select.select([stream], [], [], timeout)
    if not ready:
        raise AssertionError("no line within %s seconds" % timeout)
    return stream.readline()


class LockUnitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "state.lock")

    def test_lock_path_beside_state_dir(self):
        self.assertEqual(lock_path("/Users/user/Library/Application Support/tidepool"),
                         "/Users/user/Library/Application Support/tidepool.lock")

    def test_free_lock_does_not_call_on_wait(self):
        calls = []
        with refresh_lock(self.path, lambda: calls.append(1)):
            pass
        self.assertEqual(calls, [])

    def test_second_waits_until_first_releases(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        waited = threading.Event()
        done = threading.Event()

        def work():
            with refresh_lock(self.path, waited.set):
                pass
            done.set()

        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.assertTrue(waited.wait(5))
        time.sleep(0.3)
        self.assertFalse(done.is_set())
        os.close(fd)
        self.assertTrue(done.wait(5))
        t.join(5)

    def test_released_after_exception(self):
        with self.assertRaises(RuntimeError):
            with refresh_lock(self.path, lambda: None):
                raise RuntimeError("boom")
        fd = os.open(self.path, os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


class CliLockTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.profiles = self.fh.root / "iTerm2" / "DynamicProfiles"
        self.state = self.fh.root / "state"
        self.cfg = self.fh.write_config("[host host-c]\n")

    def popen(self):
        args = [sys.executable, "-m", "tidepool", "iterm", "--config", self.cfg,
                "--profiles-dir", str(self.profiles), "--state-dir", str(self.state),
                "--tidepool-command", "tidepool"]
        p = subprocess.Popen(args, cwd=str(ROOT), env=self.fh.env(TZ="UTC"),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.kill, p)
        return p

    @staticmethod
    def kill(p):
        if p.poll() is None:
            p.kill()
        p.communicate()

    def tree_files(self):
        found = []
        for d in (self.profiles, self.profiles.parent, self.state):
            if d.exists():
                found += [n for n in os.listdir(str(d)) if n.endswith(".tmp")]
        return found

    def test_waits_while_locked_then_refreshes(self):
        self.fh.add_remote("host-c", stdout_file=TWO)
        fd = os.open(lock_path(str(self.state)), os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            p = self.popen()
            self.assertEqual(read_line(p.stderr), WAITING)
            time.sleep(1.0)
            self.assertIsNone(p.poll())
            self.assertFalse((self.profiles / "tidepool.json").exists())
            self.assertEqual(self.fh.log(), [])
        finally:
            os.close(fd)
        out, err = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 0, err)
        profiles = json.loads((self.profiles / "tidepool.json").read_text("utf-8"))
        self.assertEqual(len(profiles["Profiles"]), 2)

    def test_concurrent_runs_leave_valid_files(self):
        self.fh.add_remote("host-c", stdout_file=TWO, sleep=0.5)
        a, b = self.popen(), self.popen()
        for p in (a, b):
            p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0)

        def files():
            out = {}
            layout = json.loads((self.state / "iterm-layout.json").read_text("utf-8"))
            layout.pop("generated_at")
            doc = json.loads((self.state / "iterm-document.json").read_text("utf-8"))
            doc.pop("generated_at")
            out["layout"], out["doc"] = layout, doc
            out["profiles"] = json.loads(
                (self.profiles / "tidepool.json").read_text("utf-8"))
            return out

        after_two = files()
        c = self.popen()
        c.communicate(timeout=60)
        self.assertEqual(files(), after_two)
        self.assertEqual(self.tree_files(), [])

    def test_lock_held_while_gathering(self):
        self.fh.add_remote("host-c", stdout_file=TWO, sleep=3)
        p = self.popen()
        deadline = time.time() + 20
        while not any(e["role"] == "ssh" for e in self.fh.log()):
            self.assertIsNone(p.poll(), "run ended before asking the host")
            self.assertLess(time.time(), deadline, "fake ssh never started")
            time.sleep(0.05)
        # The host is now being asked, and has not answered: the lock is held.
        fd = os.open(lock_path(str(self.state)), os.O_RDWR)
        self.addCleanup(os.close, fd)
        with self.assertRaises(BlockingIOError):
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertFalse((self.profiles / "tidepool.json").exists())
        p.communicate(timeout=30)
        self.assertEqual(p.returncode, 0)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_lock_not_in_state_or_profiles_dir(self):
        self.fh.add_remote("host-c", stdout_file=TWO)
        p = self.popen()
        p.communicate(timeout=30)
        self.assertEqual(p.returncode, 0)
        self.assertTrue(os.path.exists(lock_path(str(self.state))))
        self.assertEqual(os.listdir(str(self.profiles)), ["tidepool.json"])
        self.assertEqual(sorted(os.listdir(str(self.state))),
                         ["iterm-document.json", "iterm-layout.json"])

    def test_lock_released_after_run(self):
        self.fh.add_remote("host-c", stdout_file=TWO)
        p = self.popen()
        p.communicate(timeout=30)
        fd = os.open(lock_path(str(self.state)), os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


if __name__ == "__main__":
    unittest.main()
