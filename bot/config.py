"""Configuration, founder authorization helpers, and Monolith Ink branding assets."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import discord
from dotenv import load_dotenv

BOT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BOT_DIR.parent
ASSETS_DIR = (PROJECT_ROOT / "assets") if (PROJECT_ROOT / "assets").exists() else (PROJECT_ROOT / "web" / "assets")
ASSETS_PNG_DIR = ASSETS_DIR / "png"
DATA_DIR = BOT_DIR / "data"

# Load project root .env first, then bot/.env so local bot overrides take precedence.
load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(BOT_DIR / ".env", override=True)

MONOLITH_THEMES: dict[str, dict[str, Any]] = {
    "monolith_dark": {
        "label": "Monolith Ink Dark",
        "description": "Obsidyen koyu zemin & Gümüş Gravür (varsayılan)",
        "embed_color": 0x94A3B8,
        "accent_color": 0xCBD5E1,
        "bg_hex": "#050608",
    },
    "pure_black": {
        "label": "OLED Pure Black",
        "description": "Saf siyah OLED & yüksek kontrastlı Platin",
        "embed_color": 0xE4E4E7,
        "accent_color": 0xFFFFFF,
        "bg_hex": "#000000",
    },
    "monolith_white": {
        "label": "Pure White Ink",
        "description": "Saf beyaz & koyu Antrasit-Mürekkep siluet",
        "embed_color": 0x0F172A,
        "accent_color": 0x334155,
        "bg_hex": "#FFFFFF",
    },
    "paper_light": {
        "label": "Technical Paper",
        "description": "Teknik kâğıt açık ton & Kömür çizim estetiği",
        "embed_color": 0x111827,
        "accent_color": 0x4B5563,
        "bg_hex": "#E2E8F0",
    },
    "monolith_transparent": {
        "label": "Transparent Ink",
        "description": "Şeffaf alfa katmanlı mürekkep & arduvaz vurgu",
        "embed_color": 0x334155,
        "accent_color": 0x0F172A,
        "bg_hex": "transparent",
    },
}

DEFAULT_THEME = "monolith_dark"


def get_db_path() -> Path:
    """Return configured SQLite database path."""
    raw = os.getenv("ASTRA_DB_PATH", "").strip()
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = BOT_DIR / path
        return path
    return DATA_DIR / "astra_bot.db"


def get_default_guild_id() -> int | None:
    """Return optional guild ID for fast slash-command syncing during setup."""
    raw = os.getenv("DEFAULT_GUILD_ID", "").strip()
    if not raw or not raw.isdigit():
        return None
    return int(raw)


def get_env_founder_ids() -> set[int]:
    """Parse comma-separated founder Discord user IDs from ASTRA_FOUNDER_IDS."""
    raw = os.getenv("ASTRA_FOUNDER_IDS", "").strip()
    if not raw:
        return set()
    ids: set[int] = set()
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            ids.add(int(cleaned))
    return ids


def is_founder(user_id: int, guild: Any = None, db: Any = None) -> bool:
    """Check whether user_id is authorized as a Founder for guild provisioning actions."""
    if guild is not None and getattr(guild, "owner_id", None) == user_id:
        return True
    if user_id in get_env_founder_ids():
        return True
    if guild is not None and db is not None:
        guild_id = getattr(guild, "id", None)
        if guild_id is not None and db.is_authorized_co_founder(guild_id, user_id):
            return True
    return False


def get_theme_meta(theme_key: str) -> dict[str, Any]:
    """Return metadata dict for a Monolith Ink theme key, falling back safely."""
    return MONOLITH_THEMES.get(theme_key, MONOLITH_THEMES[DEFAULT_THEME])


def get_theme_color(theme_key: str) -> discord.Color:
    """Return discord.Color aligned with the selected Monolith Ink theme."""
    return discord.Color(get_theme_meta(theme_key)["embed_color"])


def get_theme_icon_path(theme_key: str) -> Path:
    """Return local PNG path to the 1:1 Monolith Ink upright sunflower icon."""
    key = theme_key if theme_key in MONOLITH_THEMES else DEFAULT_THEME
    return ASSETS_PNG_DIR / key / "1x1_botanical_bust.png"


def get_theme_banner_path(theme_key: str) -> Path:
    """Return local PNG path to the 16:9 Monolith Ink banner."""
    key = theme_key if theme_key in MONOLITH_THEMES else DEFAULT_THEME
    return ASSETS_PNG_DIR / key / "16x9_cinematic_banner.png"
