from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Attachment:
    file_id: str
    file_unique_id: str | None
    original_filename: str
    file_size: int | None
    mime_type: str | None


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
    attachment: Attachment | None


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
    raw_file_path: str | None
    commit_sha: str

