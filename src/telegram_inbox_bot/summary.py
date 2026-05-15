from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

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


def metadata_path_for(summary_path: str) -> str:
    return PurePosixPath(summary_path).with_name("metadata.json").as_posix()


def markdown_block(value: str | None) -> str:
    if not value:
        return "_empty_"
    return "```text\n" + value.replace("```", "'''") + "\n```"


def isoformat(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def json_ready(value: Any) -> Any:
    if isinstance(value, datetime):
        return isoformat(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value


def metadata_for(
    payload: InboxPayload,
    downloaded: DownloadedAttachment | None,
    raw_path: str | None,
) -> dict[str, Any]:
    attachment = payload.attachment
    telegram_metadata = json_ready(payload.telegram_metadata)
    if not isinstance(telegram_metadata, dict):
        telegram_metadata = {}

    message_metadata = {
        "id": payload.message_id,
        "date": isoformat(payload.created_at),
        "content_type": payload.content_type,
        "media_group_id": payload.media_group_id,
        "text": payload.text,
        "caption": payload.caption,
        **dict(telegram_metadata.get("message") or {}),
    }

    attachment_metadata = None
    if attachment:
        attachment_metadata = {
            "file_id": attachment.file_id,
            "file_unique_id": attachment.file_unique_id,
            "original_filename": attachment.original_filename,
            "file_size": attachment.file_size,
            "mime_type": attachment.mime_type,
            "media": json_ready(attachment.metadata),
        }

    downloaded_metadata = None
    if downloaded:
        downloaded_metadata = {
            "original_filename": downloaded.original_filename,
            "file_size": downloaded.file_size,
            "mime_type": downloaded.mime_type,
            "raw_path": raw_path,
        }

    return {
        "schema_version": 1,
        "id": f"tg_{item_id_for(payload)}",
        "type": "telegram_inbox_item",
        "status": "new",
        "privacy": "sensitive",
        "created": isoformat(payload.created_at),
        "updated": isoformat(payload.created_at),
        "tags": ["telegram-inbox", "raw-capture"],
        "telegram": {
            "user": {
                "id": payload.user_id,
                "username": payload.username,
            },
            "chat": {
                "id": payload.chat_id,
            },
            "message": message_metadata,
            "media_group_id": payload.media_group_id,
            "reply": telegram_metadata.get("reply"),
            "forward": telegram_metadata.get("forward"),
            "edit": telegram_metadata.get("edit"),
            "entities": telegram_metadata.get("entities", {"text": [], "caption": []}),
            "media": telegram_metadata.get("media", {}),
            "raw": telegram_metadata,
        },
        "attachment": attachment_metadata,
        "download": downloaded_metadata,
    }


def render_metadata_json(
    payload: InboxPayload,
    downloaded: DownloadedAttachment | None,
    raw_path: str | None,
) -> str:
    return json.dumps(
        metadata_for(payload, downloaded, raw_path),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ) + "\n"


def render_summary(
    payload: InboxPayload,
    downloaded: DownloadedAttachment | None,
    raw_path: str | None,
    metadata_path: str | None = None,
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
        f"- Media group id: `{payload.media_group_id or ''}`",
        f"- Original filename: `{original_filename}`",
        f"- File size: `{file_size if file_size is not None else ''}`",
        f"- MIME type: `{mime_type or ''}`",
        f"- Telegram file unique id: `{file_unique_id or ''}`",
        f"- Raw path: `{raw_path or ''}`",
        f"- Metadata JSON: `{metadata_path or ''}`",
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
