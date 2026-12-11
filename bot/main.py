"""Entry point and CLI diagnostics for Astra Community Provisioning & Serve Bot."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from .config import (
    DEFAULT_THEME,
    MONOLITH_THEMES,
    get_default_guild_id,
    get_theme_banner_path,
    get_theme_icon_path,
)
from .database import AstraDatabase
from .provisioner import GuildProvisioner, format_blueprint_preview
from .templates import (
    VALID_CHANNEL_STYLES,
    VALID_LANGUAGES,
    VALID_PRESETS,
    VALID_SECURITY_LEVELS,
    SetupParams,
    build_server_blueprint,
)
from .views.persistent import (
    PollView,
    RoleSelectionView,
    SuggestionVoteView,
    TempVoiceControlView,
    TicketControlView,
    TicketLauncherView,
    VerificationView,
)

COGS = (
    "bot.cogs.setup_cog",
    "bot.cogs.serve_cog",
    "bot.cogs.moderation_cog",
    "bot.cogs.community_cog",
)


class AstraBot(commands.Bot):
    """Dual-phase Astra Discord Bot: Founder-Gated Provisioning + 24/7 Community Serving."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.message_content = True
        intents.voice_states = True

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
        )
        self.db = AstraDatabase(db_path=db_path)
        self.provisioner = GuildProvisioner()
        self._synced_guilds: set[int] = set()
        self.tree.on_error = self._on_app_command_error  # type: ignore[method-assign]

    def _invite_url(self) -> str:
        app_id = self.application_id or (self.user.id if self.user else "YOUR_CLIENT_ID")
        return f"https://discord.com/oauth2/authorize?client_id={app_id}&permissions=8&scope=bot%20applications.commands"

    async def _sync_guild_commands(self, guild: discord.abc.Snowflake, label: str | None = None) -> bool:
        try:
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            self._synced_guilds.add(guild.id)
            print(f"[ASTRA] {label or guild.id}: {len(synced)} slash komutu senkronlandi.")
            return True
        except discord.HTTPException as exc:
            self.tree.clear_commands(guild=guild)
            print(f"[ASTRA] UYARI: {label or guild.id} komut senkronizasyonu basarisiz ({exc}).")
            print(f"[ASTRA] Botu sunucuya davet etmek icin: {self._invite_url()}")
            return False

    async def setup_hook(self) -> None:
        """Register persistent views, load cogs, and sync slash commands."""
        self.add_view(VerificationView(db=self.db))
        self.add_view(RoleSelectionView(db=self.db))
        self.add_view(TicketLauncherView(db=self.db))
        self.add_view(TicketControlView(db=self.db))
        self.add_view(PollView(db=self.db))
        self.add_view(SuggestionVoteView(db=self.db))
        self.add_view(TempVoiceControlView(db=self.db))

        for ext in COGS:
            await self.load_extension(ext)

        guild_id = get_default_guild_id()
        if guild_id is not None:
            ok = await self._sync_guild_commands(discord.Object(id=guild_id), f"DEFAULT_GUILD_ID={guild_id}")
            if not ok:
                await self.tree.sync()
        else:
            await self.tree.sync()

    async def on_ready(self) -> None:
        assert self.user is not None
        print(f"[ASTRA] Logged in as {self.user} (ID: {self.user.id}) across {len(self.guilds)} guild(s).")
        print(f"[ASTRA] Davet Linki: {self._invite_url()}")

        default_gid = get_default_guild_id()
        if default_gid is not None and not any(g.id == default_gid for g in self.guilds):
            print(f"[ASTRA] Bot henuz DEFAULT_GUILD_ID={default_gid} sunucusunda degil; yukaridaki davet linkini tarayicida acip sunucuya ekleyin.")

        for g in self.guilds:
            if g.id not in self._synced_guilds:
                await self._sync_guild_commands(g, f"{g.name} ({g.id})")

        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="Astra Community • /kurulum & /yardim")
        )

    async def on_guild_join(self, guild: discord.Guild) -> None:
        print(f"[ASTRA] Yeni sunucuya katildi: {guild.name} ({guild.id})")
        await self._sync_guild_commands(guild, f"{guild.name} ({guild.id})")

    async def close(self) -> None:
        self.db.close()
        await super().close()

    async def _on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            msg = f"⛔ Bu komutu kullanmak için eksik izinler var: `{', '.join(error.missing_permissions)}`"
        elif isinstance(error, app_commands.BotMissingPermissions):
            msg = f"❌ Botun bu işlem için şu izinlere ihtiyacı var: `{', '.join(error.missing_permissions)}`"
        else:
            msg = f"❌ Beklenmeyen komut hatası: `{error}`"

        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


async def _run_self_check() -> int:
    """Verify assets, SQLite schema, persistent views, and cog loading without connecting to Discord."""
    missing_assets: list[str] = []
    for theme_key in MONOLITH_THEMES:
        for p in (get_theme_icon_path(theme_key), get_theme_banner_path(theme_key)):
            if not p.exists():
                missing_assets.append(str(p))
    if missing_assets:
        print("CHECK FAILED — Missing Monolith Ink assets:", missing_assets)
        return 1

    bot = AstraBot(db_path=":memory:")
    try:
        # Register persistent views and load cogs inside an active event loop without tree.sync()
        bot.add_view(VerificationView(db=bot.db))
        bot.add_view(RoleSelectionView(db=bot.db))
        bot.add_view(TicketLauncherView(db=bot.db))
        bot.add_view(TicketControlView(db=bot.db))
        bot.add_view(PollView(db=bot.db))
        bot.add_view(SuggestionVoteView(db=bot.db))
        bot.add_view(TempVoiceControlView(db=bot.db))
        for ext in COGS:
            await bot.load_extension(ext)

        cmds = sorted(c.name for c in bot.tree.get_commands())
        ctx_menus = sorted(c.name for c in bot.tree.get_commands(type=discord.AppCommandType.message))
        print(
            f"[OK] Self-check passed: discord.py={discord.__version__}, "
            f"themes={len(MONOLITH_THEMES)} (icons & banners verified), "
            f"cogs={len(bot.cogs)}, top_commands={len(cmds)} {cmds}, context_menus={ctx_menus}"
        )
        return 0
    finally:
        await bot.close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Astra Community Discord Provisioning & Serve Bot")
    parser.add_argument("--check", action="store_true", help="Verify modules, assets, SQLite DB, and cogs without token.")
    parser.add_argument("--dry-run", action="store_true", help="Print a parametric setup blueprint without token.")
    parser.add_argument("--preset", default="community", choices=VALID_PRESETS)
    parser.add_argument("--lang", default="tr", choices=VALID_LANGUAGES)
    parser.add_argument("--security", default="medium", choices=VALID_SECURITY_LEVELS)
    parser.add_argument("--style", default="aesthetic", choices=VALID_CHANNEL_STYLES)
    parser.add_argument("--theme", default=DEFAULT_THEME, choices=list(MONOLITH_THEMES.keys()))
    parser.add_argument("--name", default="ASTRA COMMUNITY")
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    args = _parse_args()

    if args.check:
        return asyncio.run(_run_self_check())

    if args.dry_run:
        params = SetupParams(
            preset=args.preset,
            language=args.lang,
            security_level=args.security,
            channel_style=args.style,
            brand_theme=args.theme,
            community_name=args.name,
        )
        print(format_blueprint_preview(build_server_blueprint(params)))
        return 0

    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token == "your_discord_bot_token_here":
        print(
            "HATA: DISCORD_TOKEN tanimli degil.\n"
            "1) bot/.env.example dosyasini bot/.env olarak kopyalayin ve bot tokeninizi girin.\n"
            "2) Token olmadan test etmek icin `python -m bot.main --check` veya `--dry-run` kullanabilirsiniz.",
            file=sys.stderr,
        )
        return 2

    bot = AstraBot()
    bot.run(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
