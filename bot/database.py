"""SQLite persistence layer for guild configuration, provisioned entities, tickets, warnings, polls, and voice rooms."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class AstraDatabase:
    """Thread-safe SQLite store backing provisioning idempotency and steady-state serving."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        if db_path is None:
            from .config import get_db_path

            resolved: str | Path = get_db_path()
        else:
            resolved = db_path

        self.db_path = str(resolved)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self.init_schema()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            self._conn.close()

    def init_schema(self) -> None:
        """Create required tables if they do not already exist."""
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS guild_configs (
                    guild_id INTEGER PRIMARY KEY,
                    preset TEXT NOT NULL DEFAULT 'community',
                    language TEXT NOT NULL DEFAULT 'tr',
                    security_level TEXT NOT NULL DEFAULT 'medium',
                    channel_style TEXT NOT NULL DEFAULT 'aesthetic',
                    brand_theme TEXT NOT NULL DEFAULT 'monolith_dark',
                    community_name TEXT NOT NULL DEFAULT 'ASTRA COMMUNITY',
                    welcome_message TEXT NOT NULL DEFAULT '',
                    enable_verification INTEGER NOT NULL DEFAULT 1,
                    enable_tickets INTEGER NOT NULL DEFAULT 1,
                    enable_reaction_roles INTEGER NOT NULL DEFAULT 1,
                    enable_welcome INTEGER NOT NULL DEFAULT 1,
                    enable_voice_generator INTEGER NOT NULL DEFAULT 1,
                    enable_logging INTEGER NOT NULL DEFAULT 1,
                    apply_branding INTEGER NOT NULL DEFAULT 1,
                    founder_id INTEGER,
                    setup_completed_at INTEGER,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS co_founders (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    granted_by INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS provisioned_entities (
                    guild_id INTEGER NOT NULL,
                    entity_type TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    discord_id INTEGER NOT NULL,
                    created_by_bot INTEGER NOT NULL DEFAULT 1,
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, entity_type, slug)
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL UNIQUE,
                    user_id INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open',
                    claimed_by INTEGER,
                    created_at INTEGER NOT NULL,
                    closed_at INTEGER
                );

                CREATE TABLE IF NOT EXISTS warnings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    moderator_id INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS polls (
                    poll_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL UNIQUE,
                    question TEXT NOT NULL,
                    options_json TEXT NOT NULL,
                    votes_json TEXT NOT NULL,
                    created_by INTEGER NOT NULL,
                    closed INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS temp_voice_channels (
                    channel_id INTEGER PRIMARY KEY,
                    guild_id INTEGER NOT NULL,
                    owner_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                );
                """
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Guild Config & Co-Founders
    # ------------------------------------------------------------------

    def upsert_guild_config(
        self,
        guild_id: int,
        config: dict[str, Any],
        founder_id: int | None = None,
        mark_completed: bool = True,
    ) -> dict[str, Any]:
        """Insert or update a guild's setup & serving parameters."""
        now = int(time.time())
        existing = self.get_guild_config(guild_id) or {}
        completed_at = existing.get("setup_completed_at")
        if mark_completed and not completed_at:
            completed_at = now

        row = {
            "guild_id": guild_id,
            "preset": config.get("preset", existing.get("preset", "community")),
            "language": config.get("language", existing.get("language", "tr")),
            "security_level": config.get("security_level", existing.get("security_level", "medium")),
            "channel_style": config.get("channel_style", existing.get("channel_style", "aesthetic")),
            "brand_theme": config.get("brand_theme", existing.get("brand_theme", "monolith_dark")),
            "community_name": config.get("community_name", existing.get("community_name", "ASTRA COMMUNITY")),
            "welcome_message": config.get("welcome_message", existing.get("welcome_message", "")),
            "enable_verification": int(bool(config.get("enable_verification", existing.get("enable_verification", 1)))),
            "enable_tickets": int(bool(config.get("enable_tickets", existing.get("enable_tickets", 1)))),
            "enable_reaction_roles": int(bool(config.get("enable_reaction_roles", existing.get("enable_reaction_roles", 1)))),
            "enable_welcome": int(bool(config.get("enable_welcome", existing.get("enable_welcome", 1)))),
            "enable_voice_generator": int(bool(config.get("enable_voice_generator", existing.get("enable_voice_generator", 1)))),
            "enable_logging": int(bool(config.get("enable_logging", existing.get("enable_logging", 1)))),
            "apply_branding": int(bool(config.get("apply_branding", existing.get("apply_branding", 1)))),
            "founder_id": founder_id if founder_id is not None else existing.get("founder_id"),
            "setup_completed_at": completed_at,
            "updated_at": now,
        }
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO guild_configs (
                    guild_id, preset, language, security_level, channel_style, brand_theme,
                    community_name, welcome_message, enable_verification, enable_tickets,
                    enable_reaction_roles, enable_welcome, enable_voice_generator,
                    enable_logging, apply_branding, founder_id, setup_completed_at, updated_at
                ) VALUES (
                    :guild_id, :preset, :language, :security_level, :channel_style, :brand_theme,
                    :community_name, :welcome_message, :enable_verification, :enable_tickets,
                    :enable_reaction_roles, :enable_welcome, :enable_voice_generator,
                    :enable_logging, :apply_branding, :founder_id, :setup_completed_at, :updated_at
                )
                ON CONFLICT(guild_id) DO UPDATE SET
                    preset = excluded.preset,
                    language = excluded.language,
                    security_level = excluded.security_level,
                    channel_style = excluded.channel_style,
                    brand_theme = excluded.brand_theme,
                    community_name = excluded.community_name,
                    welcome_message = excluded.welcome_message,
                    enable_verification = excluded.enable_verification,
                    enable_tickets = excluded.enable_tickets,
                    enable_reaction_roles = excluded.enable_reaction_roles,
                    enable_welcome = excluded.enable_welcome,
                    enable_voice_generator = excluded.enable_voice_generator,
                    enable_logging = excluded.enable_logging,
                    apply_branding = excluded.apply_branding,
                    founder_id = COALESCE(excluded.founder_id, guild_configs.founder_id),
                    setup_completed_at = COALESCE(guild_configs.setup_completed_at, excluded.setup_completed_at),
                    updated_at = excluded.updated_at
                """,
                row,
            )
            self._conn.commit()
        return self.get_guild_config(guild_id) or row

    def get_guild_config(self, guild_id: int) -> dict[str, Any] | None:
        """Fetch stored configuration for a guild, or None if not provisioned."""
        with self._lock:
            cur = self._conn.execute("SELECT * FROM guild_configs WHERE guild_id = ?", (guild_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def add_co_founder(self, guild_id: int, user_id: int, granted_by: int) -> None:
        """Grant founder-level provisioning authority to a user inside a guild."""
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO co_founders (guild_id, user_id, granted_by, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    granted_by = excluded.granted_by,
                    created_at = excluded.created_at
                """,
                (guild_id, user_id, granted_by, int(time.time())),
            )
            self._conn.commit()

    def remove_co_founder(self, guild_id: int, user_id: int) -> bool:
        """Revoke co-founder provisioning authority."""
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM co_founders WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def is_authorized_co_founder(self, guild_id: int, user_id: int) -> bool:
        """Check whether user_id is a DB-authorized co-founder in guild_id."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT 1 FROM co_founders WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            return cur.fetchone() is not None

    # ------------------------------------------------------------------
    # Provisioned Entities (Idempotency & Rollback)
    # ------------------------------------------------------------------

    def set_provisioned_entity(
        self,
        guild_id: int,
        entity_type: str,
        slug: str,
        discord_id: int,
        created_by_bot: bool = True,
    ) -> None:
        """Map a semantic entity slug (e.g. channel:rules) to a Discord ID."""
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO provisioned_entities (guild_id, entity_type, slug, discord_id, created_by_bot, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, entity_type, slug) DO UPDATE SET
                    discord_id = excluded.discord_id,
                    created_by_bot = MAX(provisioned_entities.created_by_bot, excluded.created_by_bot),
                    updated_at = excluded.updated_at
                """,
                (guild_id, entity_type, slug, discord_id, int(bool(created_by_bot)), int(time.time())),
            )
            self._conn.commit()

    def get_provisioned_id(self, guild_id: int, entity_type: str, slug: str) -> int | None:
        """Return mapped Discord ID for a guild entity slug."""
        with self._lock:
            cur = self._conn.execute(
                """
                SELECT discord_id FROM provisioned_entities
                WHERE guild_id = ? AND entity_type = ? AND slug = ?
                """,
                (guild_id, entity_type, slug),
            )
            row = cur.fetchone()
            return int(row["discord_id"]) if row else None

    def get_all_provisioned_entities(self, guild_id: int) -> list[dict[str, Any]]:
        """Return all provisioned entity mappings for a guild."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM provisioned_entities WHERE guild_id = ? ORDER BY entity_type, slug",
                (guild_id,),
            )
            return [dict(r) for r in cur.fetchall()]

    def delete_provisioned_entity(self, guild_id: int, entity_type: str, slug: str) -> None:
        """Remove a single entity mapping."""
        with self._lock:
            self._conn.execute(
                "DELETE FROM provisioned_entities WHERE guild_id = ? AND entity_type = ? AND slug = ?",
                (guild_id, entity_type, slug),
            )
            self._conn.commit()

    def clear_guild_provisioned_entities(self, guild_id: int) -> None:
        """Clear all provisioned entity mappings for a guild after rollback."""
        with self._lock:
            self._conn.execute("DELETE FROM provisioned_entities WHERE guild_id = ?", (guild_id,))
            self._conn.execute("DELETE FROM guild_configs WHERE guild_id = ?", (guild_id,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Tickets
    # ------------------------------------------------------------------

    def create_ticket(
        self,
        guild_id: int,
        channel_id: int,
        user_id: int,
        category: str,
        subject: str,
        description: str = "",
    ) -> int:
        """Create a support ticket record and return ticket_id."""
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO tickets (guild_id, channel_id, user_id, category, subject, description, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'open', ?)
                """,
                (guild_id, channel_id, user_id, category, subject, description, int(time.time())),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_open_ticket_for_user(self, guild_id: int, user_id: int) -> dict[str, Any] | None:
        """Return user's active open/claimed ticket in this guild, if any."""
        with self._lock:
            cur = self._conn.execute(
                """
                SELECT * FROM tickets
                WHERE guild_id = ? AND user_id = ? AND status IN ('open', 'claimed')
                ORDER BY ticket_id DESC LIMIT 1
                """,
                (guild_id, user_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def get_ticket_by_channel(self, channel_id: int) -> dict[str, Any] | None:
        """Return ticket row associated with a Discord channel ID."""
        with self._lock:
            cur = self._conn.execute("SELECT * FROM tickets WHERE channel_id = ?", (channel_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def claim_ticket(self, channel_id: int, staff_id: int) -> dict[str, Any] | None:
        """Assign an open ticket to a staff member."""
        with self._lock:
            self._conn.execute(
                "UPDATE tickets SET status = 'claimed', claimed_by = ? WHERE channel_id = ? AND status != 'closed'",
                (staff_id, channel_id),
            )
            self._conn.commit()
        return self.get_ticket_by_channel(channel_id)

    def close_ticket(self, channel_id: int) -> dict[str, Any] | None:
        """Mark a ticket closed."""
        with self._lock:
            self._conn.execute(
                "UPDATE tickets SET status = 'closed', closed_at = ? WHERE channel_id = ?",
                (int(time.time()), channel_id),
            )
            self._conn.commit()
        return self.get_ticket_by_channel(channel_id)

    # ------------------------------------------------------------------
    # Moderation Warnings
    # ------------------------------------------------------------------

    def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        """Record a user warning and return total active warning count for that user."""
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (guild_id, user_id, moderator_id, reason, int(time.time())),
            )
            self._conn.commit()
            cur = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM warnings WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            return int(cur.fetchone()["cnt"])

    def get_warnings(self, guild_id: int, user_id: int) -> list[dict[str, Any]]:
        """List all warnings for a user in chronological order."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM warnings WHERE guild_id = ? AND user_id = ? ORDER BY id ASC",
                (guild_id, user_id),
            )
            return [dict(r) for r in cur.fetchall()]

    # ------------------------------------------------------------------
    # Polls
    # ------------------------------------------------------------------

    def create_poll(
        self,
        guild_id: int,
        channel_id: int,
        message_id: int,
        question: str,
        options: list[str],
        created_by: int,
    ) -> int:
        """Store a persistent button-driven poll."""
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO polls (guild_id, channel_id, message_id, question, options_json, votes_json, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, '{}', ?, ?)
                """,
                (guild_id, channel_id, message_id, question, json.dumps(options), created_by, int(time.time())),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_poll_by_message(self, message_id: int) -> dict[str, Any] | None:
        """Fetch poll state by Discord message ID."""
        with self._lock:
            cur = self._conn.execute("SELECT * FROM polls WHERE message_id = ?", (message_id,))
            row = cur.fetchone()
            if not row:
                return None
            data = dict(row)
            data["options"] = json.loads(data["options_json"])
            data["votes"] = json.loads(data["votes_json"])
            return data

    def record_poll_vote(self, message_id: int, user_id: int, option_index: int) -> dict[str, Any] | None:
        """Record or update a member's vote on a poll and return updated poll state."""
        with self._lock:
            poll = self.get_poll_by_message(message_id)
            if not poll or poll["closed"]:
                return poll
            if option_index < 0 or option_index >= len(poll["options"]):
                return poll
            votes: dict[str, int] = poll["votes"]
            votes[str(user_id)] = option_index
            self._conn.execute(
                "UPDATE polls SET votes_json = ? WHERE message_id = ?",
                (json.dumps(votes), message_id),
            )
            self._conn.commit()
        return self.get_poll_by_message(message_id)

    # ------------------------------------------------------------------
    # Temporary Voice Rooms
    # ------------------------------------------------------------------

    def add_temp_voice(self, channel_id: int, guild_id: int, owner_id: int) -> None:
        """Track an auto-created temporary voice room."""
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO temp_voice_channels (channel_id, guild_id, owner_id, created_at) VALUES (?, ?, ?, ?)",
                (channel_id, guild_id, owner_id, int(time.time())),
            )
            self._conn.commit()

    def remove_temp_voice(self, channel_id: int) -> None:
        """Untrack a deleted temporary voice room."""
        with self._lock:
            self._conn.execute("DELETE FROM temp_voice_channels WHERE channel_id = ?", (channel_id,))
            self._conn.commit()

    def is_temp_voice(self, channel_id: int) -> bool:
        """Return True if channel_id is managed as a temporary voice room."""
        with self._lock:
            cur = self._conn.execute("SELECT 1 FROM temp_voice_channels WHERE channel_id = ?", (channel_id,))
            return cur.fetchone() is not None
