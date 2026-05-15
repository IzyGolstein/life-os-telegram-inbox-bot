from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


LOGIN_CODE_ALPHABET = "0123456789"


@dataclass(frozen=True)
class IssuedLoginCode:
    code: str
    expires_at: datetime


@dataclass(frozen=True)
class LoginCodeRecord:
    user_id: int
    username: str | None
    issued_at: datetime
    expires_at: datetime


class OneTimeCodeStore:
    def __init__(
        self,
        ttl: timedelta = timedelta(minutes=10),
        code_length: int = 6,
        path: Path | None = None,
    ) -> None:
        self.ttl = ttl
        self.code_length = code_length
        self.path = path
        self._records: dict[str, LoginCodeRecord] = {}

    def issue(
        self,
        user_id: int,
        username: str | None,
        now: datetime | None = None,
    ) -> IssuedLoginCode:
        current = self._now(now)
        self._load()
        self._purge_expired(current)

        for _ in range(20):
            raw_code = "".join(
                secrets.choice(LOGIN_CODE_ALPHABET) for _ in range(self.code_length)
            )
            code = self._format_code(raw_code)
            code_hash = self._hash(code)
            if code_hash not in self._records:
                expires_at = current + self.ttl
                self._records[code_hash] = LoginCodeRecord(
                    user_id=user_id,
                    username=username,
                    issued_at=current,
                    expires_at=expires_at,
                )
                self._save()
                return IssuedLoginCode(code=code, expires_at=expires_at)

        raise RuntimeError("Could not allocate a unique login code")

    def consume(self, code: str, now: datetime | None = None) -> LoginCodeRecord | None:
        current = self._now(now)
        self._load()
        self._purge_expired(current)
        record = self._records.pop(self._hash(code), None)
        if not record or record.expires_at <= current:
            self._save()
            return None
        self._save()
        return record

    def pending_count(self, now: datetime | None = None) -> int:
        self._load()
        self._purge_expired(self._now(now))
        self._save()
        return len(self._records)

    def _purge_expired(self, now: datetime) -> None:
        expired = [
            code_hash for code_hash, record in self._records.items() if record.expires_at <= now
        ]
        for code_hash in expired:
            del self._records[code_hash]

    def _now(self, now: datetime | None) -> datetime:
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            return current.replace(tzinfo=timezone.utc)
        return current.astimezone(timezone.utc)

    def _format_code(self, raw_code: str) -> str:
        return raw_code

    def _hash(self, code: str) -> str:
        normalized = code.strip().upper().replace(" ", "").replace("-", "")
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def _load(self) -> None:
        if not self.path or not self.path.exists():
            return
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        records: dict[str, LoginCodeRecord] = {}
        for item in payload.get("codes", []):
            code_hash = str(item.get("code_hash", ""))
            if not code_hash or item.get("used_at"):
                continue
            expires_raw = str(item.get("expires_at", ""))
            issued_raw = str(item.get("issued_at") or item.get("created_at") or expires_raw)
            records[code_hash] = LoginCodeRecord(
                user_id=int(item.get("telegram_user_id") or item.get("user_id")),
                username=item.get("username"),
                issued_at=self._parse_dt(issued_raw),
                expires_at=self._parse_dt(expires_raw),
            )
        self._records = records

    def _save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "codes": [
                {
                    "code_hash": code_hash,
                    "telegram_user_id": record.user_id,
                    "username": record.username,
                    "issued_at": record.issued_at.isoformat(timespec="seconds"),
                    "created_at": record.issued_at.isoformat(timespec="seconds"),
                    "expires_at": record.expires_at.isoformat(timespec="seconds"),
                    "used_at": "",
                }
                for code_hash, record in sorted(self._records.items())
            ]
        }
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def _parse_dt(self, value: str) -> datetime:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return self._now(parsed)
