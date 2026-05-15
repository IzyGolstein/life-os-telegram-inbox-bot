from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Attachment:
    file_id: str
    file_unique_id: str | None
    original_filename: str
    file_size: int | None
    mime_type: str | None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class InboxPayload:
    created_at: datetime
    user_id: int
    username: str | None
    chat_id: int
    message_id: int
    content_type: str
    text: str | None
    caption: str | None
    media_group_id: str | None
    attachment: Attachment | None
    telegram_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DownloadedAttachment:
    source_path: Path
    original_filename: str
    file_size: int | None
    mime_type: str | None


@dataclass(frozen=True)
class StoredInboxItem:
    item_id: str
    queue_summary_path: str
    queue_metadata_path: str
    raw_file_path: str | None
    commit_sha: str
