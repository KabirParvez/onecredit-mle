import unittest
from datetime import UTC, datetime
from pathlib import Path

from app.events import (
    InvalidEvent,
    normalize_registration,
    normalize_timestamp,
    parse_event,
)


class TestEvents(unittest.TestCase):

    def test_registration_normalization(self):
        self.assertEqual(
            normalize_registration(" syn-001497 "),
            "SYN-001497",
        )

    def test_timestamp_normalization(self):
        expected = datetime(2026, 8, 14, 1, 0, tzinfo=UTC)

        timestamps = [
            "2026-08-14T09:00:00+08:00",
            "2026-08-14T09:00:00",
            "2026-08-14T01:00:00Z",
            int(expected.timestamp() * 1000),
        ]

        for value in timestamps:
            with self.subTest(value=value):
                self.assertEqual(
                    normalize_timestamp(value),
                    expected,
                )

    def test_malformed_json(self):
        with self.assertRaises(InvalidEvent):
            parse_event("{invalid")

    def test_non_object_json(self):
        with self.assertRaises(InvalidEvent):
            parse_event("null")

    def test_struck_off_event(self):
        event = parse_event("""
        {
            "type": "company-struck-off",
            "registrationNumber": "SYN-000001",
            "updatedAt": "2026-08-14T09:00:00+08:00"
        }
        """)

        self.assertEqual(
            event.event_type, "company-struck-off"
        )
        self.assertIsNone(event.data)

    def test_full_dataset(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "feed.jsonl"
        )

        valid = 0
        rejected = 0
        companies = set()

        for line in path.read_bytes().splitlines():
            try:
                event = parse_event(line)
                valid += 1
                companies.add(event.registration_number)
            except InvalidEvent:
                rejected += 1

        self.assertEqual(valid, 2481)
        self.assertEqual(rejected, 37)
        self.assertEqual(len(companies), 2000)


if __name__ == "__main__":
    unittest.main()
