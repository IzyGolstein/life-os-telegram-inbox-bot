from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram_inbox_bot.models import Attachment, DownloadedAttachment, InboxPayload
from telegram_inbox_bot.summary import item_id_for, paths_for, render_summary, safe_filename


class SummaryTests(unittest.TestCase):
    def payload(self) -> InboxPayload:
        return InboxPayload(
            created_at=datetime(2026, 5, 9, 21, 30, 5, tzinfo=ZoneInfo("Europe/Moscow")),
            user_id=123,
            username="alex",
            chat_id=123,
            message_id=77,
            content_type="voice",
            text=None,
            caption="business idea",
            attachment=Attachment(
                file_id="file-id",
                file_unique_id="unique",
                original_filename="voice_unique.ogg",
                file_size=42,
                mime_type="audio/ogg",
            ),
        )

    def test_safe_filename_removes_path_and_shell_chars(self) -> None:
        self.assertEqual(safe_filename("../bad name?.ogg"), "bad_name_.ogg")

    def test_paths_use_date_and_stable_item_id(self) -> None:
        payload = self.payload()
        downloaded = DownloadedAttachment(
            source_path=Path(__file__),
            original_filename="voice_unique.ogg",
            file_size=42,
            mime_type="audio/ogg",
        )
        summary_path, raw_path = paths_for(payload, downloaded)
        self.assertEqual(item_id_for(payload), "20260509_213005_123_77")
        self.assertEqual(
            summary_path,
            "queue/2026-05-09/20260509_213005_123_77/summary.md",
        )
        self.assertEqual(
            raw_path,
            "raw/2026-05-09/20260509_213005_123_77/voice_unique.ogg",
        )

    def test_render_summary_contains_raw_path_and_status(self) -> None:
        payload = self.payload()
        summary = render_summary(
            payload,
            DownloadedAttachment(
                source_path=Path(__file__),
                original_filename="voice_unique.ogg",
                file_size=42,
                mime_type="audio/ogg",
            ),
            "raw/2026-05-09/item/voice_unique.ogg",
        )
        self.assertIn("status: new", summary)
        self.assertIn("Raw path: `raw/2026-05-09/item/voice_unique.ogg`", summary)
        self.assertIn("business idea", summary)


if __name__ == "__main__":
    unittest.main()
