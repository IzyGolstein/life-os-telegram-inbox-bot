from __future__ import annotations

import asyncio
import logging
import tempfile
from contextlib import suppress
from pathlib import Path

from telegram import Update
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

from telegram_inbox_bot.config import BotConfig, ConfigError
from telegram_inbox_bot.git_inbox import GitInboxError, GitInboxWriter
from telegram_inbox_bot.models import Attachment, DownloadedAttachment, InboxPayload
from telegram_inbox_bot.summary import safe_filename

LOGGER = logging.getLogger(__name__)


def is_allowed_user(user_id: int, config: BotConfig) -> bool:
    return user_id in config.allowed_telegram_ids


def build_attachment_and_type(message) -> tuple[str, Attachment | None]:
    if message.voice:
        voice = message.voice
        return (
            "voice",
            Attachment(
                file_id=voice.file_id,
                file_unique_id=voice.file_unique_id,
                original_filename=f"voice_{voice.file_unique_id}.ogg",
                file_size=voice.file_size,
                mime_type=voice.mime_type or "audio/ogg",
            ),
        )
    if message.audio:
        audio = message.audio
        filename = audio.file_name or f"audio_{audio.file_unique_id}"
        return (
            "audio",
            Attachment(
                file_id=audio.file_id,
                file_unique_id=audio.file_unique_id,
                original_filename=filename,
                file_size=audio.file_size,
                mime_type=audio.mime_type,
            ),
        )
    if message.document:
        document = message.document
        filename = document.file_name or f"document_{document.file_unique_id}"
        return (
            "document",
            Attachment(
                file_id=document.file_id,
                file_unique_id=document.file_unique_id,
                original_filename=filename,
                file_size=document.file_size,
                mime_type=document.mime_type,
            ),
        )
    if message.photo:
        photo = message.photo[-1]
        return (
            "photo",
            Attachment(
                file_id=photo.file_id,
                file_unique_id=photo.file_unique_id,
                original_filename=f"photo_{photo.file_unique_id}.jpg",
                file_size=photo.file_size,
                mime_type="image/jpeg",
            ),
        )
    if message.text:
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
        text=message.text,
        caption=message.caption,
        attachment=attachment,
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
        await message.reply_text("Unsupported message type. Send text, voice, audio, photo, or document.")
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
    app = ApplicationBuilder().token(config.bot_token).post_init(post_init).post_shutdown(post_shutdown).build()
    app.bot_data["config"] = config
    app.bot_data["queue"] = queue
    app.bot_data["writer"] = GitInboxWriter(config)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("whoami", whoami))
    app.add_handler(CommandHandler("status", status))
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
