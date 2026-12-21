"""Application configuration loaded from environment variables (.env)."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_admin_ids(raw: str | None) -> set[int]:
    if not raw:
        return set()
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            ids.add(int(part))
    return ids


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: set[int]
    db_path: str
    force_sub_enabled: bool
    force_sub_channel: str
    force_sub_channel_url: str

    @property
    def channel_invite_url(self) -> str:
        if self.force_sub_channel_url:
            return self.force_sub_channel_url
        if self.force_sub_channel.startswith("@"):
            return f"https://t.me/{self.force_sub_channel[1:]}"
        return ""

    def validate(self) -> None:
        if not self.bot_token:
            raise ValueError(
                "BOT_TOKEN is missing. Please set BOT_TOKEN in your .env file."
            )
        if self.force_sub_enabled and not self.force_sub_channel:
            raise ValueError(
                "FORCE_SUB_ENABLED is true, but FORCE_SUB_CHANNEL is not set."
            )


def load_config() -> Config:
    raw_db_path = os.getenv("DB_PATH", "bot_data.db").strip() or "bot_data.db"
    db_path = str(
        Path(raw_db_path)
        if Path(raw_db_path).is_absolute()
        else BASE_DIR / raw_db_path
    )
    return Config(
        bot_token=os.getenv("BOT_TOKEN", "").strip(),
        admin_ids=_parse_admin_ids(os.getenv("ADMIN_ID")),
        db_path=db_path,
        force_sub_enabled=_parse_bool(os.getenv("FORCE_SUB_ENABLED"), False),
        force_sub_channel=os.getenv("FORCE_SUB_CHANNEL", "").strip(),
        force_sub_channel_url=os.getenv("FORCE_SUB_CHANNEL_URL", "").strip(),
    )
