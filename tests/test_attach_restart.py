"""A tab after `tidepool restart` (step 21): `run_attach` in-process with a fake
ssh or sandy and fake time, and the real CLI in a subprocess."""

import io
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tidepool import attach
from tidepool.attach import render_placeholder, run_attach
from tidepool.config import load_config
from tidepool.restartmark import marker_folder, marker_path, marker_text
from tidepool.utctime import format_utc

from tests.fakes import FakeHosts

ROOT = Path(__file__).resolve().parent.parent
BASE = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
WAIT_LINE = ("tidepool: host-a: tidepool restart is restarting this session; "
             "waiting up to 3 minutes for it to come back (Ctrl-C to stop)\n")


def render(returned=None, on_select=False):
    return render_placeholder("host-a", "/w", None, 2, name="n",
                              on_select=on_select, returned=returned)


# step 19's output for two exits of 0 and then end of input
UNCHANGED = render() + ("\n" + render(0)) * 2


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []
        self.reads = 0

    def clock(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        if len(self.sleeps) > 1000:
            raise AssertionError("the wait has no end")
        self.t += seconds

    def now(self):
        self.reads += 1
        if self.reads > 100:  # a marker used again and again never sleeps
            raise AssertionError("attached over and over")
        return BASE + timedelta(seconds=self.t)


def place_marker(fh, text=None, alias="host-a", workspace="/w"):
    path = marker_path(fh.env(), alias, workspace)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if text is None:
        text = marker_text(alias, workspace, "w-1", BASE)
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode())
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.fresh()

    def fresh(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        self.time = Clock()

    def run_it(self, seq, typed=b"\n", local=False, sleep=None, **kw):
        if local:
            self.fh.add_local_sandy(sequence=seq)
            conf = "[host host-a]\nlocal = yes\n"
        else:
            self.fh.add_remote("host-a", sequence=seq)
            conf = "[host host-a]\n"
        config = load_config(self.fh.write_config(conf))
        r, w = os.pipe()
        os.write(w, typed)
        os.close(w)
        self.addCleanup(os.close, r)
        self.stdin_fd = r
        self.out, self.err = io.StringIO(), io.StringIO()
        kw.setdefault("placeholder", True)
        return run_attach(
            config.host("host-a"), "/w", name="n", attached_clients=2,
            env=self.fh.env(), out=self.out, err=self.err, stdin_fd=r,
            sleep=sleep or self.time.sleep, clock=self.time.clock,
            now=self.time.now, **kw)

    def runs(self, role="ssh"):
        return len([r for r in self.fh.log()
                    if r["role"] == role and "answer" not in r])

    def assertUnchanged(self, rc):
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertEqual(self.runs(), 2)
        self.assertEqual(self.out.getvalue(), UNCHANGED)
        self.assertNotIn("tidepool restart", self.err.getvalue())


class WaitTest(Base):
    def test_reattaches_without_enter(self):
        path = place_marker(self.fh)
        rc = self.run_it([0, 3])
        self.assertEqual(rc, 3, self.err.getvalue())
        self.assertEqual(self.runs(), 2)
        self.assertFalse(os.path.exists(path))
        self.assertIn("tidepool: host-a: the session has ended\n" + WAIT_LINE,
                      self.err.getvalue())
        self.assertEqual(self.out.getvalue(), render())

    def test_waits_through_no_session(self):
        place_marker(self.fh)
        rc = self.run_it([0, 4, 4, 3])
        self.assertEqual(rc, 3, self.err.getvalue())
        self.assertEqual(self.runs(), 4)
        self.assertEqual(self.time.sleeps, [2.0, 2.0])
        self.assertNotIn("no session for", self.err.getvalue())
        self.assertEqual(self.out.getvalue(), render())

    def test_wait_is_bounded(self):
        place_marker(self.fh)
        with mock.patch.object(attach, "RESTART_WAIT", 10.0):
            rc = self.run_it([0, 4])
        self.assertEqual(rc, 0)
        self.assertEqual(self.runs(), 1 + 6)
        self.assertEqual(self.time.sleeps, [2.0] * 5)
        self.assertTrue(self.err.getvalue().endswith(
            "tidepool: host-a: the session did not come back within 10 s\n"),
            self.err.getvalue())
        self.assertEqual(self.out.getvalue(), render() + "\n" + render(4))

    def test_the_wait_is_three_minutes(self):
        place_marker(self.fh)
        self.run_it([0, 4])
        self.assertEqual(sum(self.time.sleeps), 180.0)
        self.assertIn("did not come back within 3 minutes", self.err.getvalue())

    def test_wait_text(self):
        self.assertEqual(attach.wait_text(180.0), "3 minutes")
        self.assertEqual(attach.wait_text(60), "1 minute")
        self.assertEqual(attach.wait_text(90), "90 s")

    def test_ctrl_c_in_wait_raises(self):
        def interrupted(seconds):
            raise KeyboardInterrupt

        place_marker(self.fh)
        with self.assertRaises(KeyboardInterrupt):
            self.run_it([0, 4], sleep=interrupted)
        self.assertEqual(self.runs(), 2)

    def test_used_once(self):
        place_marker(self.fh)
        rc = self.run_it([0, 0], typed=b"\n")
        self.assertEqual(rc, 0)
        self.assertEqual(self.runs(), 2)
        self.assertEqual(self.out.getvalue(), render() + "\n" + render(0))
        self.assertEqual(self.err.getvalue().count(WAIT_LINE), 1)

    def test_transport_failure_in_wait(self):
        place_marker(self.fh)
        rc = self.run_it([0, 255, 3])
        self.assertEqual(rc, 3)
        self.assertEqual(self.runs(), 3)
        self.assertEqual(self.err.getvalue().count("reconnecting in 1 s"), 1)
        self.assertEqual(self.time.sleeps, [1.0])

    def test_discards_before_each_wait_attempt(self):
        calls = []
        place_marker(self.fh)
        with mock.patch.object(attach, "discard_input", calls.append):
            rc = self.run_it([0, 4, 4, 3])
        self.assertEqual(rc, 3)
        # once as the wait starts, then before each of its three attempts
        self.assertEqual(calls, [self.stdin_fd] * 4)

    def test_local_host_reattaches(self):
        place_marker(self.fh)
        rc = self.run_it([0, 3], local=True)
        self.assertEqual(rc, 3, self.err.getvalue())
        self.assertEqual(self.runs("sandy"), 2)


class NoWaitTest(Base):
    def test_no_marker(self):
        self.assertUnchanged(self.run_it([0, 0], typed=b"\n\n"))

    def test_expired_marker(self):
        dead = json.loads(marker_text("host-a", "/w", "w-1", BASE))
        dead["expires_at"] = format_utc(BASE - timedelta(seconds=1))
        path = place_marker(self.fh, json.dumps(dead))
        self.assertUnchanged(self.run_it([0, 0], typed=b"\n\n"))
        self.assertTrue(os.path.exists(path))

    def other(self, alias, workspace):
        # both its own file, and its content where this tab looks
        theirs = place_marker(self.fh, alias=alias, workspace=workspace)
        ours = place_marker(
            self.fh, marker_text(alias, workspace, "w-1", BASE))
        self.assertUnchanged(self.run_it([0, 0], typed=b"\n\n"))
        self.assertTrue(os.path.exists(theirs))
        self.assertTrue(os.path.exists(ours))

    def test_other_host_marker(self):
        self.other("host-b", "/w")

    def test_other_workspace_marker(self):
        self.other("host-a", "/x")

    def test_marker_from_before_the_attach_is_ignored(self):
        path = place_marker(self.fh, marker_text(
            "host-a", "/w", "w-1", BASE - timedelta(seconds=5)))
        self.assertUnchanged(self.run_it([0, 0], typed=b"\n\n"))
        self.assertTrue(os.path.exists(path))

    def test_marker_from_before_the_last_attempt_is_ignored(self):
        # written as the command starts; the attach that ends with 0 begins
        # later, at BASE + 1 s, after a reconnect
        path = place_marker(self.fh)
        rc = self.run_it([255, 0])
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertEqual(self.time.sleeps, [1.0])
        self.assertEqual(self.runs(), 2)
        self.assertEqual(self.out.getvalue(), render() + "\n" + render(0))
        self.assertNotIn("tidepool restart", self.err.getvalue())
        self.assertTrue(os.path.exists(path))

    def test_malformed_markers(self):
        def changed(**kw):
            got = json.loads(marker_text("host-a", "/w", "w-1", BASE))
            got.update(kw)
            return json.dumps({k: v for k, v in got.items() if v is not None})

        cases = {
            "not json": "{",
            "not an object": "[]",
            "version 2": changed(marker_version=2),
            "version true": changed(marker_version=True),
            "no expires_at": changed(expires_at=None),
            "bad time": changed(expires_at="later"),
            "too long": changed(expires_at=format_utc(
                BASE + timedelta(seconds=700))),
            "over 4096 bytes": changed(pad="x" * 4096),
            "not utf-8": b"\xff",
            "a directory": None,
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.fresh()
                if text is None:
                    os.makedirs(marker_path(self.fh.env(), "host-a", "/w"))
                else:
                    place_marker(self.fh, text)
                self.assertUnchanged(self.run_it([0, 0], typed=b"\n\n"))

    def test_plain_attach_ignores_marker(self):
        path = place_marker(self.fh)
        rc = self.run_it([0], placeholder=False)
        self.assertEqual(rc, 0)
        self.assertEqual(self.runs(), 1)
        self.assertTrue(os.path.exists(path))

    def test_first_gone_with_marker_ends(self):
        path = place_marker(self.fh)
        rc = self.run_it([4])
        self.assertEqual(rc, 4)
        self.assertEqual(self.runs(), 1)
        self.assertTrue(os.path.exists(path))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)

    def run_cli(self, seq, stdin):
        self.fh.add_remote("host-a", sequence=seq)
        cfg = self.fh.write_config("[host host-a]\n")
        return subprocess.run(
            [sys.executable, "-m", "tidepool", "attach", "--config", cfg,
             "--placeholder", "--name", "n", "--attached-clients", "2",
             "--", "host-a", "/w"],
            cwd=str(ROOT), env=self.fh.env(TZ="UTC"), input=stdin,
            capture_output=True, text=True, timeout=60)

    def runs(self):
        return len([r for r in self.fh.log() if r["role"] == "ssh"])

    def test_cli_reattaches(self):
        env = self.fh.env()
        os.makedirs(marker_folder(env))
        # the fake writes it while the attach runs; dated ahead, so that it is
        # not older than the attach however long the CLI takes to start
        now = datetime.now(timezone.utc)
        doc = json.loads(marker_text("host-a", "/w", "w-1", now))
        doc["written_at"] = format_utc(now + timedelta(seconds=60))
        written = {"write_file": {"path": marker_path(env, "host-a", "/w"),
                                  "text": json.dumps(doc)}, "exit": 0}
        r = self.run_cli([written, 3], "\n")
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertEqual(self.runs(), 2)
        self.assertIn(WAIT_LINE, r.stderr)
        self.assertEqual(r.stdout, render())
        self.assertEqual(os.listdir(marker_folder(env)), [])

    def test_cli_no_marker_unchanged(self):
        r = self.run_cli([0, 0], "\n\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.runs(), 2)
        self.assertEqual(r.stdout, UNCHANGED)
        self.assertNotIn("tidepool restart", r.stderr)


if __name__ == "__main__":
    unittest.main()
