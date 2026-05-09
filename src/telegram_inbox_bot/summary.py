from __future__ import annotations

import re
from datetime import datetime
from pathlib import PurePosixPath

from telegram_inbox_bot.models import DownloadedAttachment, InboxPayload


SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str, fallback: str = "file") -> str:
    cleaned = SAFE_NAME_RE.sub("_", name.strip()).strip("._-")
    return cleaned[:160] if cleaned else fallback


def item_id_for(payload: InboxPayload) -> str:
    stamp = payload.created_at.strftime("%Y%m%d_%H%M%S")
    return f"{stamp}_{payload.user_id}_{payload.message_id}"


def paths_for(payload: InboxPayload, downloaded: DownloadedAttachment | None) -> tuple[str, str | None]:
    date_part = payload.created_at.strftime("%Y-%m-%d")
    item_id = item_id_for(payload)
    summary_path = PurePosixPath("queue", date_part, item_id, "summary.md").as_posix()
    raw_path = None
    if downloaded:
        filename = safe_filename(downloaded.original_filename)
        raw_path = PurePosixPath("raw", date_part, item_id, filename).as_posix()
    return summary_path, raw_path


def markdown_block(value: str | None) -> str:
    if not value:
        return "_empty_"
    return "```text\n" + value.replace("```", "'''") + "\n```"


def isoformat(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def render_summary(
    payload: InboxPayload,
    downloaded: DownloadedAttachment | None,
    raw_path: str | None,
) -> str:
    attachment = payload.attachment
    original_filename = downloaded.original_filename if downloaded else ""
    file_size = downloaded.file_size if downloaded else None
    mime_type = downloaded.mime_type if downloaded else None
    file_unique_id = attachment.file_unique_id if attachment else ""

    lines = [
        "---",
        f"id: tg_{item_id_for(payload)}",
        "type: telegram_inbox_item",
        f"created: {isoformat(payload.created_at)}",
        f"updated: {isoformat(payload.created_at)}",
        "privacy: sensitive",
        "status: new",
        "tags:",
        "  - telegram-inbox",
        "  - raw-capture",
        "---",
        "",
        "# Telegram Inbox Item",
        "",
        "## Metadata",
        "",
        f"- Timestamp: `{isoformat(payload.created_at)}`",
        f"- Telegram user id: `{payload.user_id}`",
        f"- Username: `{payload.username or ''}`",
        f"- Chat id: `{payload.chat_id}`",
        f"- Message id: `{payload.message_id}`",
        f"- Content type: `{payload.content_type}`",
        f"- Original filename: `{original_filename}`",
        f"- File size: `{file_size if file_size is not None else ''}`",
        f"- MIME type: `{mime_type or ''}`",
        f"- Telegram file unique id: `{file_unique_id or ''}`",
        f"- Raw path: `{raw_path or ''}`",
        "",
        "## Text",
        "",
        markdown_block(payload.text),
        "",
        "## Caption",
        "",
        markdown_block(payload.caption),
        "",
        "## Processing Notes",
        "",
        "- Status: `new`",
        "- The bot does not transcribe voice or audio.",
        "- Codex should classify this item later and ask where to file it.",
        "",
    ]
    return "\n".join(lines)

