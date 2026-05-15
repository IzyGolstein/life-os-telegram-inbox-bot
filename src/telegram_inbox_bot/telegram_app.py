from __future__ import annotations

import asyncio
import base64
import logging
import tempfile
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any

from telegram import Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from telegram_inbox_bot.config import BotConfig, ConfigError
from telegram_inbox_bot.git_inbox import GitInboxError, GitInboxWriter
from telegram_inbox_bot.login_codes import OneTimeCodeStore
from telegram_inbox_bot.models import Attachment, DownloadedAttachment, InboxPayload
from telegram_inbox_bot.summary import safe_filename

LOGGER = logging.getLogger(__name__)


def is_allowed_user(user_id: int, config: BotConfig) -> bool:
    return user_id in config.allowed_telegram_ids


def telegram_to_jsonable(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, dict):
        return {str(key): telegram_to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [telegram_to_jsonable(item) for item in value]
    if hasattr(value, "to_dict"):
        return telegram_to_jsonable(value.to_dict())
    return value


def user_metadata(user: Any) -> dict[str, Any] | None:
    if not user:
        return None
    return {
        "id": getattr(user, "id", None),
        "is_bot": getattr(user, "is_bot", None),
        "first_name": getattr(user, "first_name", None),
        "last_name": getattr(user, "last_name", None),
        "username": getattr(user, "username", None),
        "language_code": getattr(user, "language_code", None),
    }


def chat_metadata(chat: Any) -> dict[str, Any] | None:
    if not chat:
        return None
    return {
        "id": getattr(chat, "id", None),
        "type": getattr(chat, "type", None),
        "title": getattr(chat, "title", None),
        "username": getattr(chat, "username", None),
        "first_name": getattr(chat, "first_name", None),
        "last_name": getattr(chat, "last_name", None),
    }


def entity_list_metadata(entities: Any) -> list[dict[str, Any]]:
    return [telegram_to_jsonable(entity) for entity in (entities or [])]


def media_metadata_for_message(message: Any) -> dict[str, Any]:
    voice = getattr(message, "voice", None)
    if voice:
        return {"type": "voice", "voice": telegram_to_jsonable(voice)}
    audio = getattr(message, "audio", None)
    if audio:
        return {"type": "audio", "audio": telegram_to_jsonable(audio)}
    video = getattr(message, "video", None)
    if video:
        return {"type": "video", "video": telegram_to_jsonable(video)}
    document = getattr(message, "document", None)
    if document:
        return {"type": "document", "document": telegram_to_jsonable(document)}
    photo_sizes = getattr(message, "photo", None)
    if photo_sizes:
        photos = list(photo_sizes or [])
        return {
            "type": "photo",
            "photo": {
                "selected": telegram_to_jsonable(photos[-1]) if photos else None,
                "sizes": telegram_to_jsonable(photos),
            },
        }
    return {}


def edit_metadata_for_message(message: Any) -> dict[str, Any] | None:
    edit_date = getattr(message, "edit_date", None)
    if not edit_date:
        return None
    return {"date": telegram_to_jsonable(edit_date)}


def forward_metadata_for_message(message: Any) -> dict[str, Any] | None:
    origin = getattr(message, "forward_origin", None)
    metadata: dict[str, Any] = {}
    if origin:
        metadata["origin"] = telegram_to_jsonable(origin)

    legacy_fields = {
        "date": getattr(message, "forward_date", None),
        "sender_user": user_metadata(getattr(message, "forward_from", None)),
        "sender_chat": chat_metadata(getattr(message, "forward_from_chat", None)),
        "message_id": getattr(message, "forward_from_message_id", None),
        "signature": getattr(message, "forward_signature", None),
        "sender_name": getattr(message, "forward_sender_name", None),
    }
    legacy = {
        key: telegram_to_jsonable(value)
        for key, value in legacy_fields.items()
        if value is not None
    }
    if legacy:
        metadata["legacy"] = legacy
    return metadata or None


def reply_metadata_for_message(message: Any) -> dict[str, Any] | None:
    reply = getattr(message, "reply_to_message", None)
    if not reply:
        return None
    content_type, _attachment = build_attachment_and_type(reply)
    return {
        "message_id": getattr(reply, "message_id", None),
        "date": telegram_to_jsonable(getattr(reply, "date", None)),
        "media_group_id": getattr(reply, "media_group_id", None),
        "from": user_metadata(getattr(reply, "from_user", None)),
        "sender_chat": chat_metadata(getattr(reply, "sender_chat", None)),
        "chat": chat_metadata(getattr(reply, "chat", None)),
        "content_type": content_type,
        "text": getattr(reply, "text", None),
        "caption": getattr(reply, "caption", None),
    }


def build_telegram_metadata(message: Any, user: Any, chat: Any) -> dict[str, Any]:
    return {
        "user": user_metadata(user),
        "chat": chat_metadata(chat),
        "message": {
            "id": getattr(message, "message_id", None),
            "date": telegram_to_jsonable(getattr(message, "date", None)),
            "media_group_id": getattr(message, "media_group_id", None),
            "message_thread_id": getattr(message, "message_thread_id", None),
            "has_protected_content": getattr(message, "has_protected_content", None),
        },
        "reply": reply_metadata_for_message(message),
        "forward": forward_metadata_for_message(message),
        "edit": edit_metadata_for_message(message),
        "entities": {
            "text": entity_list_metadata(getattr(message, "entities", None)),
            "caption": entity_list_metadata(getattr(message, "caption_entities", None)),
        },
        "media": media_metadata_for_message(message),
    }


def build_attachment_and_type(message) -> tuple[str, Attachment | None]:
    voice = getattr(message, "voice", None)
    if voice:
        metadata = telegram_to_jsonable(voice)
        file_unique_id = getattr(voice, "file_unique_id", None)
        return (
            "voice",
            Attachment(
                file_id=getattr(voice, "file_id", ""),
                file_unique_id=file_unique_id,
                original_filename=f"voice_{file_unique_id}.ogg",
                file_size=getattr(voice, "file_size", None),
                mime_type=getattr(voice, "mime_type", None) or "audio/ogg",
                metadata=metadata,
            ),
        )
    audio = getattr(message, "audio", None)
    if audio:
        file_unique_id = getattr(audio, "file_unique_id", None)
        filename = getattr(audio, "file_name", None) or f"audio_{file_unique_id}"
        metadata = telegram_to_jsonable(audio)
        return (
            "audio",
            Attachment(
                file_id=getattr(audio, "file_id", ""),
                file_unique_id=file_unique_id,
                original_filename=filename,
                file_size=getattr(audio, "file_size", None),
                mime_type=getattr(audio, "mime_type", None),
                metadata=metadata,
            ),
        )
    video = getattr(message, "video", None)
    if video:
        file_unique_id = getattr(video, "file_unique_id", None)
        filename = getattr(video, "file_name", None) or f"video_{file_unique_id}.mp4"
        metadata = telegram_to_jsonable(video)
        return (
            "video",
            Attachment(
                file_id=getattr(video, "file_id", ""),
                file_unique_id=file_unique_id,
                original_filename=filename,
                file_size=getattr(video, "file_size", None),
                mime_type=getattr(video, "mime_type", None) or "video/mp4",
                metadata=metadata,
            ),
        )
    document = getattr(message, "document", None)
    if document:
        file_unique_id = getattr(document, "file_unique_id", None)
        filename = getattr(document, "file_name", None) or f"document_{file_unique_id}"
        metadata = telegram_to_jsonable(document)
        return (
            "document",
            Attachment(
                file_id=getattr(document, "file_id", ""),
                file_unique_id=file_unique_id,
                original_filename=filename,
                file_size=getattr(document, "file_size", None),
                mime_type=getattr(document, "mime_type", None),
                metadata=metadata,
            ),
        )
    photo_sizes = getattr(message, "photo", None)
    if photo_sizes:
        photo = photo_sizes[-1]
        metadata = media_metadata_for_message(message).get("photo", {})
        return (
            "photo",
            Attachment(
                file_id=getattr(photo, "file_id", ""),
                file_unique_id=getattr(photo, "file_unique_id", None),
                original_filename=f"photo_{getattr(photo, 'file_unique_id', None)}.jpg",
                file_size=getattr(photo, "file_size", None),
                mime_type="image/jpeg",
                metadata=metadata,
            ),
        )
    if getattr(message, "text", None):
        return "text", None
    return "unsupported", None


def payload_from_update(update: Update, config: BotConfig) -> InboxPayload | None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not message or not user or not chat:
        return None

    content_type, attachment = build_attachment_and_type(message)
    created_at = message.date.astimezone(config.timezone)
    return InboxPayload(
        created_at=created_at,
        user_id=user.id,
        username=user.username,
        chat_id=chat.id,
        message_id=message.message_id,
        content_type=content_type,
        text=getattr(message, "text", None),
        caption=getattr(message, "caption", None),
        media_group_id=getattr(message, "media_group_id", None),
        attachment=attachment,
        telegram_metadata=build_telegram_metadata(message, user, chat),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text("Telegram inbox bot is running.")


async def whoami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await update.effective_message.reply_text(f"Your Telegram user id: {user.id}")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: BotConfig = context.application.bot_data["config"]
    user = update.effective_user
    if not user or not is_allowed_user(user.id, config):
        if user:
            LOGGER.warning("Rejected status command from unauthorized user_id=%s", user.id)
        await update.effective_message.reply_text("Not allowed.")
        return
    queue: asyncio.Queue = context.application.bot_data["queue"]
    await update.effective_message.reply_text(f"Queue size: {queue.qsize()}")


async def login(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: BotConfig = context.application.bot_data["config"]
    message = update.effective_message
    user = update.effective_user
    if not message or not user:
        return
    if not is_allowed_user(user.id, config):
        LOGGER.warning("Rejected login command from unauthorized user_id=%s", user.id)
        await message.reply_text("Not allowed.")
        return

    args = [arg.lower() for arg in getattr(context, "args", [])]
    if args and args != ["one-time-code"]:
        await message.reply_text("Usage: /login")
        return

    store: OneTimeCodeStore = context.application.bot_data["login_code_store"]
    issued = store.issue(user.id, user.username)
    await message.reply_text(f"Login code: {issued.code}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: BotConfig = context.application.bot_data["config"]
    message = update.effective_message
    user = update.effective_user
    if not message or not user:
        return
    if not is_allowed_user(user.id, config):
        LOGGER.warning("Rejected message from unauthorized user_id=%s", user.id)
        await message.reply_text("Not allowed.")
        return

    payload = payload_from_update(update, config)
    if payload is None:
        return
    if payload.content_type == "unsupported":
        await message.reply_text(
            "Unsupported message type. Send text, voice, audio, photo, video, or document."
        )
        return

    if payload.attachment and payload.attachment.file_size:
        max_bytes = config.max_file_mb * 1024 * 1024
        if payload.attachment.file_size > max_bytes:
            await message.reply_text(f"File is too large. Limit: {config.max_file_mb} MB.")
            return

    queue: asyncio.Queue[InboxPayload] = context.application.bot_data["queue"]
    await queue.put(payload)
    await message.reply_text("Queued for Git save.")


async def download_attachment(
    app: Application,
    payload: InboxPayload,
    tmp_dir: Path,
) -> DownloadedAttachment | None:
    if not payload.attachment:
        return None
    attachment = payload.attachment
    telegram_file = await app.bot.get_file(attachment.file_id)
    filename = safe_filename(attachment.original_filename)
    target = tmp_dir / filename
    await telegram_file.download_to_drive(custom_path=target)
    size = target.stat().st_size
    return DownloadedAttachment(
        source_path=target,
        original_filename=filename,
        file_size=attachment.file_size or size,
        mime_type=attachment.mime_type,
    )


async def inbox_worker(app: Application) -> None:
    queue: asyncio.Queue[InboxPayload] = app.bot_data["queue"]
    writer: GitInboxWriter = app.bot_data["writer"]
    while True:
        payload = await queue.get()
        try:
            with tempfile.TemporaryDirectory(prefix="telegram-inbox-download-") as tmp:
                downloaded = await download_attachment(app, payload, Path(tmp))
                config: BotConfig = app.bot_data["config"]
                if downloaded and downloaded.file_size and downloaded.file_size > config.max_file_mb * 1024 * 1024:
                    raise OSError(f"Downloaded file exceeds {config.max_file_mb} MB limit")
                stored = await asyncio.to_thread(writer.save, payload, downloaded)
            await app.bot.send_message(
                chat_id=payload.chat_id,
                reply_to_message_id=payload.message_id,
                text=f"Saved to Git: {stored.item_id}",
            )
            LOGGER.info("Saved Telegram inbox item %s at %s", stored.item_id, stored.commit_sha)
        except (GitInboxError, OSError) as exc:
            LOGGER.exception("Failed to save Telegram inbox item")
            await app.bot.send_message(
                chat_id=payload.chat_id,
                reply_to_message_id=payload.message_id,
                text=f"Save failed. Please resend later. Error: {exc}",
            )
        finally:
            queue.task_done()


async def post_init(app: Application) -> None:
    app.bot_data["worker_task"] = asyncio.create_task(inbox_worker(app))


async def post_shutdown(app: Application) -> None:
    task = app.bot_data.get("worker_task")
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def build_application(config: BotConfig) -> Application:
    queue: asyncio.Queue[InboxPayload] = asyncio.Queue()
    app = (
        ApplicationBuilder()
        .token(config.bot_token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.bot_data["config"] = config
    app.bot_data["queue"] = queue
    app.bot_data["writer"] = GitInboxWriter(config)
    app.bot_data["login_code_store"] = OneTimeCodeStore(path=config.review_ui_auth_codes_path)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("whoami", whoami))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("login", login))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
    return app


def main() -> None:
    env_path = Path(".env")
    try:
        config = BotConfig.from_env(env_path=env_path)
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    LOGGER.info("Starting Telegram inbox bot")
    app = build_application(config)
    app.run_polling(allowed_updates=Update.ALL_TYPES)
