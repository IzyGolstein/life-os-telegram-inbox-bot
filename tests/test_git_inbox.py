from __future__ import annotations

import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram_inbox_bot.config import BotConfig
from telegram_inbox_bot.git_inbox import GitInboxWriter
from telegram_inbox_bot.models import InboxPayload


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout


class GitInboxWriterTests(unittest.TestCase):
    def test_save_text_payload_pushes_commit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="telegram-inbox-git-test-") as tmp:
            root = Path(tmp)
            source = root / "source"
            remote = root / "remote.git"
            checkout = root / "checkout"

            source.mkdir()
            git(source, "init")
            git(source, "config", "user.name", "Test")
            git(source, "config", "user.email", "test@example.invalid")
            (source / "queue").mkdir()
            (source / "raw").mkdir()
            (source / "processed").mkdir()
            (source / "queue" / ".gitkeep").write_text("", encoding="utf-8")
            (source / "raw" / ".gitkeep").write_text("", encoding="utf-8")
            (source / "processed" / ".gitkeep").write_text("", encoding="utf-8")
            git(source, "add", ".")
            git(source, "commit", "-m", "init")
            git(source, "branch", "-M", "main")
            git(root, "clone", "--bare", str(source), str(remote))

            config = BotConfig(
                bot_token="1:fake",
                allowed_telegram_ids={123},
                inbox_repo_ssh_url=str(remote),
                inbox_repo_branch="main",
                max_file_mb=50,
                timezone=ZoneInfo("Europe/Moscow"),
                git_author_name="Telegram Inbox Bot",
                git_author_email="telegram-inbox-bot@example.invalid",
                log_level="INFO",
                review_ui_auth_codes_path=Path(root / "auth-codes.json"),
            )
            writer = GitInboxWriter(config)
            payload = InboxPayload(
                created_at=datetime(2026, 5, 9, 22, 5, 0, tzinfo=ZoneInfo("Europe/Moscow")),
                user_id=123,
                username="alex",
                chat_id=123,
                message_id=88,
                content_type="text",
                text="question about a business idea",
                caption=None,
                media_group_id=None,
                attachment=None,
                telegram_metadata={
                    "entities": {
                        "text": [{"type": "bold", "offset": 0, "length": 8}],
                        "caption": [],
                    },
                    "media": {},
                },
            )

            stored = writer.save(payload, None)

            git(root, "clone", str(remote), str(checkout))
            summary = checkout / stored.queue_summary_path
            metadata = checkout / stored.queue_metadata_path
            self.assertTrue(summary.exists())
            self.assertTrue(metadata.exists())
            self.assertIn("question about a business idea", summary.read_text(encoding="utf-8"))
            self.assertIn('"telegram"', metadata.read_text(encoding="utf-8"))
            self.assertIsNone(stored.raw_file_path)


if __name__ == "__main__":
    unittest.main()
