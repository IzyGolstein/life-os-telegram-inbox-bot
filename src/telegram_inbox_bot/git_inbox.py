from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from telegram_inbox_bot.config import BotConfig
from telegram_inbox_bot.models import DownloadedAttachment, InboxPayload, StoredInboxItem
from telegram_inbox_bot.summary import (
    item_id_for,
    metadata_path_for,
    paths_for,
    render_metadata_json,
    render_summary,
)

LOGGER = logging.getLogger(__name__)


class GitInboxError(RuntimeError):
    pass


@dataclass(frozen=True)
class GitCommandResult:
    stdout: str
    stderr: str


class GitInboxWriter:
    def __init__(self, config: BotConfig) -> None:
        self.config = config

    def save(
        self,
        payload: InboxPayload,
        downloaded: DownloadedAttachment | None,
    ) -> StoredInboxItem:
        with tempfile.TemporaryDirectory(prefix="telegram-inbox-repo-") as tmp:
            repo_dir = Path(tmp) / "repo"
            self._clone(repo_dir)
            summary_path, raw_path = paths_for(payload, downloaded)
            metadata_path = metadata_path_for(summary_path)
            self._write_item(
                repo_dir,
                payload,
                downloaded,
                summary_path,
                metadata_path,
                raw_path,
            )
            self._commit(repo_dir, payload, summary_path, metadata_path, raw_path)
            self._push(repo_dir)
            commit_sha = self._git(repo_dir, "rev-parse", "HEAD").stdout.strip()
            return StoredInboxItem(
                item_id=item_id_for(payload),
                queue_summary_path=summary_path,
                queue_metadata_path=metadata_path,
                raw_file_path=raw_path,
                commit_sha=commit_sha,
            )

    def _clone(self, repo_dir: Path) -> None:
        parent = repo_dir.parent
        cmd = [
            "git",
            "clone",
            "--filter=blob:none",
            "--depth=1",
            "--single-branch",
            "--branch",
            self.config.inbox_repo_branch,
            self.config.inbox_repo_ssh_url,
            str(repo_dir),
        ]
        LOGGER.info("Cloning inbox repo into temporary directory")
        result = subprocess.run(cmd, cwd=parent, capture_output=True, text=True)
        if result.returncode != 0:
            raise GitInboxError(f"git clone failed: {result.stderr.strip()}")

    def _write_item(
        self,
        repo_dir: Path,
        payload: InboxPayload,
        downloaded: DownloadedAttachment | None,
        summary_path: str,
        metadata_path: str,
        raw_path: str | None,
    ) -> None:
        summary_abs = repo_dir / summary_path
        summary_abs.parent.mkdir(parents=True, exist_ok=False)
        metadata_abs = repo_dir / metadata_path
        if downloaded and raw_path:
            raw_abs = repo_dir / raw_path
            raw_abs.parent.mkdir(parents=True, exist_ok=False)
            shutil.copy2(downloaded.source_path, raw_abs)
        summary_abs.write_text(
            render_summary(payload, downloaded, raw_path, metadata_path),
            encoding="utf-8",
        )
        metadata_abs.write_text(render_metadata_json(payload, downloaded, raw_path), encoding="utf-8")

    def _commit(
        self,
        repo_dir: Path,
        payload: InboxPayload,
        summary_path: str,
        metadata_path: str,
        raw_path: str | None,
    ) -> None:
        add_args = ["add", "--", summary_path, metadata_path]
        if raw_path:
            add_args.append(raw_path)
        self._git(repo_dir, *add_args)
        message = f"Add telegram inbox item {item_id_for(payload)}"
        self._git(
            repo_dir,
            "-c",
            f"user.name={self.config.git_author_name}",
            "-c",
            f"user.email={self.config.git_author_email}",
            "commit",
            "-m",
            message,
        )

    def _push(self, repo_dir: Path) -> None:
        try:
            self._git(repo_dir, "push", "origin", self.config.inbox_repo_branch)
        except GitInboxError:
            LOGGER.warning("Initial push failed; attempting pull --rebase and one retry")
            self._git(repo_dir, "pull", "--rebase", "origin", self.config.inbox_repo_branch)
            self._git(repo_dir, "push", "origin", self.config.inbox_repo_branch)

    def _git(self, repo_dir: Path, *args: str) -> GitCommandResult:
        result = subprocess.run(
            ["git", *args],
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            command = "git " + " ".join(args)
            raise GitInboxError(f"{command} failed: {result.stderr.strip()}")
        return GitCommandResult(stdout=result.stdout, stderr=result.stderr)
