from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from telegram_inbox_bot.login_codes import OneTimeCodeStore


class OneTimeCodeStoreTests(unittest.TestCase):
    def test_code_can_be_consumed_once(self) -> None:
        store = OneTimeCodeStore(ttl=timedelta(minutes=10))
        now = datetime(2026, 5, 9, 21, 30, tzinfo=timezone.utc)

        issued = store.issue(user_id=123, username="alex", now=now)
        self.assertRegex(issued.code, r"^\d{6}$")

        record = store.consume(issued.code.lower(), now=now + timedelta(seconds=1))

        self.assertIsNotNone(record)
        assert record is not None
        self.assertEqual(record.user_id, 123)
        self.assertEqual(record.username, "alex")
        self.assertIsNone(store.consume(issued.code, now=now + timedelta(seconds=2)))

    def test_expired_code_is_not_consumed(self) -> None:
        store = OneTimeCodeStore(ttl=timedelta(seconds=1))
        now = datetime(2026, 5, 9, 21, 30, tzinfo=timezone.utc)

        issued = store.issue(user_id=123, username=None, now=now)

        self.assertIsNone(store.consume(issued.code, now=now + timedelta(seconds=1)))
        self.assertEqual(store.pending_count(now=now + timedelta(seconds=1)), 0)

    def test_file_backed_code_can_be_consumed_by_new_store(self) -> None:
        now = datetime(2026, 5, 9, 21, 30, tzinfo=timezone.utc)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "auth-codes.json"
            issued = OneTimeCodeStore(path=path).issue(123, "alex", now=now)

            record = OneTimeCodeStore(path=path).consume(
                f"{issued.code[:3]}-{issued.code[3:]}",
                now=now + timedelta(seconds=1),
            )

            self.assertIsNotNone(record)
            assert record is not None
            self.assertEqual(record.user_id, 123)
            self.assertEqual(OneTimeCodeStore(path=path).pending_count(now=now), 0)


if __name__ == "__main__":
    unittest.main()
