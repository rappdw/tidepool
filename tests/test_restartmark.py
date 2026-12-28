"""`tidepool/restartmark.py`: the marker's rules (pure) and its files (in a
temporary HOME)."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from tidepool.restartmark import (
    MARKER_TTL, MAX_MARKER_BYTES, consume_marker, marker_live, marker_path,
    marker_text, remove_marker, write_marker,
)

NOW = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)


def doc(**changes):
    got = json.loads(marker_text("host-a", "/w", "w-1", NOW))
    got.update(changes)
    return {k: v for k, v in got.items() if v is not Ellipsis}


def raw(**changes):
    return json.dumps(doc(**changes)).encode()


def live(data, now=NOW, since=None, alias="host-a", workspace="/w"):
    return marker_live(data, alias, workspace, now, since)


class TextTest(unittest.TestCase):
    def test_one_line_of_the_documented_keys(self):
        text = marker_text("host-a", "/w", "w-1", NOW)
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text), {
            "marker_version": 1, "host": "host-a", "workspace": "/w",
            "sandbox": "w-1", "written_at": "2026-12-28T12:00:00Z",
            "expires_at": "2026-12-28T12:10:00Z"})
        self.assertEqual(MARKER_TTL, 600)
        self.assertIsNone(json.loads(marker_text("h", "/w", None, NOW))["sandbox"])


class LiveTest(unittest.TestCase):
    def test_live_with_unknown_keys(self):
        self.assertTrue(live(raw(extra="x")))

    def test_each_rule(self):
        cases = {
            "not json": b"nonsense",
            "not an object": b"[1]",
            "not utf-8": b"\xff\xfe",
            "deeply nested": b"[" * MAX_MARKER_BYTES,
            "too big": raw(pad="x" * MAX_MARKER_BYTES),
            "no version": raw(marker_version=...),
            "version 2": raw(marker_version=2),
            "version true": raw(marker_version=True),
            "version 1.0": raw(marker_version=1.0),
            "no written_at": raw(written_at=...),
            "no expires_at": raw(expires_at=...),
            "number as time": raw(expires_at=5),
            "bad time text": raw(expires_at="soon"),
            "expired": raw(expires_at="2026-12-28T11:59:59Z"),
            "too long lived": raw(expires_at="2026-12-28T12:10:01Z"),
        }
        for label, data in cases.items():
            with self.subTest(label):
                self.assertFalse(live(data))

    def test_key_must_match(self):
        self.assertFalse(live(raw(), alias="host-b"))
        self.assertFalse(live(raw(), workspace="/w/"))

    def test_expiry_instant_is_dead(self):
        end = NOW + timedelta(seconds=MARKER_TTL)
        self.assertTrue(live(raw(), now=end - timedelta(seconds=1)))
        self.assertFalse(live(raw(), now=end))

    def test_since_is_truncated_to_seconds(self):
        self.assertTrue(live(raw(), since=NOW.replace(microsecond=900000)))
        self.assertTrue(live(raw(), since=NOW))
        early = raw(written_at="2026-12-28T11:59:59Z")
        self.assertFalse(live(early, since=NOW.replace(microsecond=900000)))
        self.assertTrue(live(early))


class FileTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = {"HOME": tmp.name}
        self.folder = os.path.join(
            tmp.name, "Library", "Application Support", "tidepool",
            "restart-markers")

    def test_path_is_keyed_by_host_and_workspace(self):
        path = marker_path(self.env, "host-a", "/w")
        self.assertEqual(path, marker_path(self.env, "host-a", "/w"))
        self.assertEqual(os.path.dirname(path), self.folder)
        paths = [path, marker_path(self.env, "host-b", "/w"),
                 marker_path(self.env, "host-a", "/x")]
        self.assertEqual(len(set(paths)), 3)
        self.assertNotEqual(marker_path(self.env, "ab", "c"),
                            marker_path(self.env, "a", "bc"))

    def test_write_then_consume_once(self):
        path = write_marker(self.env, "host-a", "/w", "w-1", now=NOW)
        self.assertEqual(path, marker_path(self.env, "host-a", "/w"))
        self.assertEqual(os.listdir(self.folder), [os.path.basename(path)])
        self.assertTrue(consume_marker(self.env, "host-a", "/w", now=NOW))
        self.assertEqual(os.listdir(self.folder), [])
        self.assertFalse(consume_marker(self.env, "host-a", "/w", now=NOW))

    def test_dead_marker_is_left(self):
        path = write_marker(self.env, "host-a", "/w", None, now=NOW)
        later = NOW + timedelta(seconds=MARKER_TTL)
        self.assertFalse(consume_marker(self.env, "host-a", "/w", now=later))
        self.assertFalse(consume_marker(
            self.env, "host-a", "/w", now=NOW,
            since=NOW + timedelta(seconds=1)))
        self.assertTrue(os.path.exists(path))

    def test_remove(self):
        remove_marker(self.env, "host-a", "/w")  # nothing there: silent
        path = write_marker(self.env, "host-a", "/w", None)
        remove_marker(self.env, "host-a", "/w")
        self.assertFalse(os.path.exists(path))

    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_consume_when_it_cannot_be_removed(self):
        path = write_marker(self.env, "host-a", "/w", None, now=NOW)
        os.chmod(self.folder, 0o500)
        self.addCleanup(os.chmod, self.folder, 0o700)
        self.assertFalse(consume_marker(self.env, "host-a", "/w", now=NOW))
        self.assertTrue(os.path.exists(path))

    def test_surrogate_in_workspace(self):
        workspace = "/w/\udce9"
        write_marker(self.env, "host-a", workspace, None, now=NOW)
        self.assertTrue(consume_marker(self.env, "host-a", workspace, now=NOW))


if __name__ == "__main__":
    unittest.main()
