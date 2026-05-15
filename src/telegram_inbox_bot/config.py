from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ConfigError(ValueError):
    pass


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def parse_allowed_ids(raw: str) -> set[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        try:
            ids.add(int(item))
        except ValueError as exc:
            raise ConfigError(f"Invalid Telegram user id in ALLOWED_TELEGRAM_IDS: {item}") from exc
    return ids


@dataclass(frozen=True)
class BotConfig:
    bot_token: str
    allowed_telegram_ids: set[int]
    inbox_repo_ssh_url: str
    inbox_repo_branch: str
    max_file_mb: int
    timezone: ZoneInfo
    git_author_name: str
    git_author_email: str
    log_level: str
    review_ui_auth_codes_path: Path

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "BotConfig":
        if env_path is not None:
            load_dotenv(env_path)

        bot_token = os.environ.get("BOT_TOKEN", "").strip()
        allowed_raw = os.environ.get("ALLOWED_TELEGRAM_IDS", "").strip()
        repo_url = os.environ.get("INBOX_REPO_SSH_URL", "").strip()
        branch = os.environ.get("INBOX_REPO_BRANCH", "main").strip() or "main"

        if not bot_token:
            raise ConfigError("BOT_TOKEN is required")
        if not allowed_raw:
            raise ConfigError("ALLOWED_TELEGRAM_IDS is required")
        if not repo_url:
            raise ConfigError("INBOX_REPO_SSH_URL is required")

        max_file_mb_raw = os.environ.get("MAX_FILE_MB", "50").strip()
        try:
            max_file_mb = int(max_file_mb_raw)
        except ValueError as exc:
            raise ConfigError("MAX_FILE_MB must be an integer") from exc
        if max_file_mb <= 0:
            raise ConfigError("MAX_FILE_MB must be positive")

        timezone_name = os.environ.get("TIMEZONE", "Europe/Moscow").strip() or "Europe/Moscow"
        try:
            timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ConfigError(f"Unknown TIMEZONE: {timezone_name}") from exc

        return cls(
            bot_token=bot_token,
            allowed_telegram_ids=parse_allowed_ids(allowed_raw),
            inbox_repo_ssh_url=repo_url,
            inbox_repo_branch=branch,
            max_file_mb=max_file_mb,
            timezone=timezone,
            git_author_name=os.environ.get("GIT_AUTHOR_NAME", "Telegram Inbox Bot").strip(),
            git_author_email=os.environ.get(
                "GIT_AUTHOR_EMAIL", "telegram-inbox-bot@example.invalid"
            ).strip(),
            log_level=os.environ.get("LOG_LEVEL", "INFO").strip().upper() or "INFO",
            review_ui_auth_codes_path=Path(
                os.environ.get("REVIEW_UI_AUTH_CODES_PATH", "/var/lib/life-os-review-ui/auth-codes.json")
            ),
        )
