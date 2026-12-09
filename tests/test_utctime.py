import unittest
from datetime import datetime, timedelta, timezone

from tidepool.utctime import (
    format_utc, normalize_sandy_time, normalize_utc, parse_sandy_time, parse_utc,
)

ACCEPTED = [
    ("2026-04-20T14:00:00Z", "2026-04-20T14:00:00Z"),
    ("2026-04-20T14:00:00.999999999Z", "2026-04-20T14:00:00Z"),
    ("2026-01-01T00:30:00+01:00", "2025-12-31T23:30:00Z"),
    ("2026-04-20T09:00:00-05:00", "2026-04-20T14:00:00Z"),
    ("2026-04-20T14:00:00+00:00", "2026-04-20T14:00:00Z"),
]
REJECTED = [
    "", "2026-04-20 14:00:00 -0700 PDT", "2026-04-20T14:00:00",
    "2026-04-20T14:00Z", "2026-04-20t14:00:00z", "2026-04-20T14:00:00+0000",
    "2026-02-30T00:00:00Z", "2026-04-20T14:00:60Z", "2026-04-20T14:00:00+24:00",
    "0001-01-01T00:00:00+01:00", "٢٠٢٦-04-20T14:00:00Z",
    " 2026-04-20T14:00:00Z", "2026-04-20T14:00:00.Z",
]

DOCKER_ACCEPTED = [
    ("2026-12-06 16:24:46 -0700 MST", "2026-12-06T23:24:46Z"),
    ("2026-12-07 04:43:56 +0000 UTC", "2026-12-07T04:43:56Z"),
    ("2026-01-01 05:00:00 +0530 IST", "2025-12-31T23:30:00Z"),
    ("2026-04-20 14:00:00.123456789 +0000 UTC", "2026-04-20T14:00:00Z"),
    ("2026-04-20 14:00:00 -0300 -03", "2026-04-20T17:00:00Z"),
    ("2026-04-20 14:00:00 +0000", "2026-04-20T14:00:00Z"),
]
DOCKER_REJECTED = [
    "2026-04-20 14:00:00", "2026-04-20 14:00:00 UTC", "2026-04-20 14:00:00 +00:00 UTC",
    "2026-04-20 14:00:00 +2400 X", "2026-02-30 00:00:00 +0000 UTC",
    "2026-04-20 14:00:00 +0000 UTC ", "2026-04-20  14:00:00 +0000 UTC",
    "2026-04-20 14:00:00 +0000 UTC m=+1.0", "0001-01-01 00:00:00 +0100 X",
]


class SandyTimeTest(unittest.TestCase):
    def test_iso_and_docker_forms_accepted(self):
        for text, want in ACCEPTED + DOCKER_ACCEPTED:
            with self.subTest(text=text):
                self.assertEqual(normalize_sandy_time(text), want)

    def test_other_forms_rejected(self):
        for text in DOCKER_REJECTED + [r for r in REJECTED if r != "2026-04-20 14:00:00 -0700 PDT"]:
            with self.subTest(text=text):
                self.assertIsNone(parse_sandy_time(text))
                self.assertIsNone(normalize_sandy_time(text))

    def test_parse_utc_stays_iso_only(self):
        for text, _ in DOCKER_ACCEPTED:
            with self.subTest(text=text):
                self.assertIsNone(parse_utc(text))

    def test_none_is_none(self):
        self.assertIsNone(normalize_sandy_time(None))


class UtcTimeTest(unittest.TestCase):
    def test_accepted_forms(self):
        for text, want in ACCEPTED:
            with self.subTest(text=text):
                self.assertEqual(normalize_utc(text), want)

    def test_rejected_forms(self):
        for text in REJECTED:
            with self.subTest(text=text):
                self.assertIsNone(parse_utc(text))
                self.assertIsNone(normalize_utc(text))

    def test_parse_returns_aware_utc(self):
        m = parse_utc("2026-04-20T09:00:00-05:00")
        self.assertEqual(m.utcoffset(), timedelta(0))
        self.assertEqual(m.hour, 14)

    def test_parse_rejects_non_str(self):
        with self.assertRaises(TypeError):
            parse_utc(b"2026-04-20T14:00:00Z")

    def test_format_converts_and_truncates(self):
        tz = timezone(timedelta(hours=5, minutes=30))
        m = datetime(2026, 1, 1, 5, 30, 1, 999999, tzinfo=tz)
        self.assertEqual(format_utc(m), "2026-01-01T00:00:01Z")

    def test_format_pads_small_years(self):
        self.assertEqual(
            format_utc(datetime(5, 1, 1, tzinfo=timezone.utc)), "0005-01-01T00:00:00Z"
        )

    def test_format_rejects_naive(self):
        with self.assertRaises(ValueError):
            format_utc(datetime(2026, 1, 1))

    def test_none_is_none(self):
        self.assertIsNone(normalize_utc(None))


if __name__ == "__main__":
    unittest.main()
