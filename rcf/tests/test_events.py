"""The event contract: what must be true before anything else may read a record."""
import unittest
from datetime import datetime, timedelta, timezone

from rcf.events import Event, EventError, parse_time

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


class EventContract(unittest.TestCase):
    def test_record_roundtrip_is_equal_and_digests_equal(self):
        event = Event("e1", T0, "acct", 10.0, "eur", "card", raw={"k": "v"})
        back = Event.from_record(event.to_record())
        self.assertEqual(back, event)
        self.assertEqual(back.digest(), event.digest())
        self.assertEqual(event.currency, "EUR")

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(EventError):
            Event("e1", datetime(2026, 1, 1), "acct", 1.0, "usd", "card")

    def test_non_finite_amount_is_rejected(self):
        for bad in (float("nan"), float("inf")):
            with self.assertRaises(EventError):
                Event("e1", T0, "acct", bad, "usd", "card")

    def test_bad_currency_is_rejected(self):
        with self.assertRaises(EventError):
            Event("e1", T0, "acct", 1.0, "dollars", "card")

    def test_empty_channel_is_rejected(self):
        with self.assertRaises(EventError):
            Event("e1", T0, "acct", 1.0, "usd", "")

    def test_payload_changes_the_digest(self):
        left = Event("e1", T0, "acct", 1.0, "usd", "card", raw={"x": 1})
        right = Event("e1", T0, "acct", 1.0, "usd", "card", raw={"x": 2})
        self.assertNotEqual(left.digest(), right.digest())

    def test_from_row_names_source_columns(self):
        row = {
            "Timestamp": "2026-01-01T00:00:00Z",
            "From Bank": "010",
            "Account": "A-FROM",
            "To Bank": "020",
            "To Account": "A-TO",
            "Amount Paid": "10.5",
            "Payment Currency": "Usd",
            "Payment Format": "ACH",
        }
        event = Event.from_row(
            row,
            mapping={
                "event_id": "Timestamp",
                "event_time": "Timestamp",
                "subject": "Account",
                "amount": "Amount Paid",
                "currency": "Payment Currency",
                "channel": "Payment Format",
                "counterparty": "To Account",
            },
        )
        self.assertEqual(event.subject, "A-FROM")
        self.assertEqual(event.counterparty, "A-TO")
        self.assertEqual(event.currency, "USD")

    def test_missing_mapping_key_is_an_error(self):
        with self.assertRaises(EventError):
            Event.from_row({"a": 1}, mapping={"event_id": "a"})


class TimeParsing(unittest.TestCase):
    def test_offsets_are_normalised_to_utc(self):
        self.assertEqual(parse_time("2026-01-01T08:00:00+08:00"), T0)

    def test_naive_string_is_rejected(self):
        with self.assertRaises(EventError):
            parse_time("2026-01-01T00:00:00")


if __name__ == "__main__":
    unittest.main()
