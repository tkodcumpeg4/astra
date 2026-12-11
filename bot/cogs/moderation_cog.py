"""Auto-Mod guard, audit event listeners, and /mod slash command suite."""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from ..config import get_theme_color, is_founder

INVITE_REGEX = re.compile(r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/[A-Za-z0-9-]+", re.I)


def evaluate_message_policy(
    content: str,
    security_level: str,
    is_staff: bool,
    recent_timestamps: list[float] | deque[float],
    mention_count: int,
    now: float | None = None,
) -> tuple[bool, str | None, int]:
    """Pure Auto-Mod evaluator returning (should_delete, violation_reason, timeout_seconds)."""
    if is_staff or security_level == "low":
        return False, None, 0

    ts = now if now is not None else time.monotonic()
    recent_window = [t for t in recent_timestamps if ts - t <= 5.0]

    if INVITE_REGEX.search(content):
        return True, "İzinsiz Discord davet linki tespit edildi.", (60 if security_level == "high" else 0)

    max_mentions = 3 if security_level == "high" else 5
    if mention_count >= max_mentions:
        return True, f"Aşırı etiketleme / mention flood ({mention_count} etiket).", 60

    spam_limit = 4 if security_level == "high" else 6
    if len(recent_window) >= spam_limit:
        return True, f"Hızlı spam algılandı (5s içinde {len(recent_window)} mesaj).", (60 if security_level == "high" else 30)

    return False, None, 0


def evaluate_raid_spike(
    join_timestamps: list[float] | deque[float],
    security_level: str,
    now: float | None = None,
) -> tuple[bool, int]:
    """Return (is_raid_spike, joins_in_window) within a 12-second join window."""
    if security_level == "low":
        return False, 0
    ts = now if now is not None else time.monotonic()
    recent = [t for t in join_timestamps if ts - t <= 12.0]
    threshold = 5 if security_level == "high" else 7
    return len(recent) >= threshold, len(recent)


class ModerationCog(commands.Cog):
    """Auto-Mod guard, Anti-Raid join-spike shield, audit event logger, and /mod commands."""

    mod_group = app_commands.Group(name="mod", description="Astra moderasyon ve kanal kontrol komutları")

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._msg_history: dict[tuple[int, int], deque[float]] = defaultdict(lambda: deque(maxlen=10))
        self._join_history: dict[int, deque[float]] = defaultdict(lambda: deque(maxlen=20))
        self._raid_shield_guilds: set[int] = set()

    @property
    def db(self):
        return self.bot.db  # type: ignore[attr-defined]

    async def _log(self, guild: discord.Guild, title: str, description: str) -> None:
        cfg = self.db.get_guild_config(guild.id)
        if not cfg or not cfg.get("enable_logging", 1):
            return
        log_id = self.db.get_provisioned_id(guild.id, "channel", "audit_log")
        ch = guild.get_channel(log_id) if log_id else None
        if ch is None or not hasattr(ch, "send"):
            return
        embed = discord.Embed(
            title=title,
            description=description,
            color=get_theme_color(cfg.get("brand_theme", "monolith_dark")),
            timestamp=discord.utils.utcnow(),
        )
        try:
            await ch.send(embed=embed)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        guild = message.guild
        cfg = self.db.get_guild_config(guild.id)
        if not cfg:
            return

        member = message.author
        is_staff = is_founder(member.id, guild, self.db) or (
            hasattr(member, "guild_permissions") and member.guild_permissions.manage_messages
        )
        key = (guild.id, member.id)
        now = time.monotonic()
        self._msg_history[key].append(now)

        mention_total = len(message.mentions) + len(message.role_mentions) + (2 if message.mention_everyone else 0)
        should_delete, reason, timeout_sec = evaluate_message_policy(
            content=message.content,
            security_level=cfg.get("security_level", "medium"),
            is_staff=is_staff,
            recent_timestamps=self._msg_history[key],
            mention_count=mention_total,
            now=now,
        )
        if not should_delete or reason is None:
            return

        try:
            await message.delete()
        except discord.HTTPException:
            pass

        if timeout_sec > 0 and hasattr(member, "timeout"):
            try:
                await member.timeout(timedelta(seconds=timeout_sec), reason=f"Astra Auto-Mod: {reason}")
            except discord.HTTPException:
                pass

        try:
            await message.channel.send(f"🛡️ {member.mention} — **Auto-Mod:** {reason}", delete_after=6)
        except discord.HTTPException:
            pass

        await self._log(guild, "🛡️ Auto-Mod Müdahalesi", f"{member.mention} (<#{message.channel.id}>): {reason}")

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        preview = (message.content or "[Ek / Embed]")[:400]
        await self._log(
            message.guild,
            "🗑️ Mesaj Silindi",
            f"**Yazar:** {message.author.mention}\n**Kanal:** <#{message.channel.id}>\n**İçerik:** {preview}",
        )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.author.bot or before.guild is None or before.content == after.content:
            return
        await self._log(
            before.guild,
            "✏️ Mesaj Düzenlendi",
            f"**Yazar:** {before.author.mention} (<#{before.channel.id}>)\n"
            f"**Önce:** {(before.content or '-')[:250]}\n**Sonra:** {(after.content or '-')[:250]}",
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        cfg = self.db.get_guild_config(guild.id)
        if not cfg:
            return
        now = time.monotonic()
        self._join_history[guild.id].append(now)
        triggered, count = evaluate_raid_spike(
            self._join_history[guild.id],
            cfg.get("security_level", "medium"),
            now=now,
        )
        if triggered and guild.id not in self._raid_shield_guilds:
            self._raid_shield_guilds.add(guild.id)
            try:
                await guild.edit(
                    verification_level=discord.VerificationLevel.high,
                    reason=f"Astra Anti-Raid Kalkanı: 12 sn içinde {count} giriş",
                )
            except (discord.HTTPException, TypeError):
                pass
            await self._log(
                guild,
                "🚨 Anti-Raid Kalkanı Otomatik Devrede",
                f"Son `12` saniye içinde **`{count}`** yeni hesap girişi algılandı.\n"
                "Sunucu doğrulama seviyesi yükseltildi. Kapatmak için `/mod raid-kalkan durum:kapali` kullanın.",
            )

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._log(guild, "🔨 Üye Yasaklandı", f"**{user}** (`{user.id}`) sunucudan yasaklandı.")

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._log(guild, "🔓 Yasak Kaldırıldı", f"**{user}** (`{user.id}`) yasağı kaldırıldı.")

    @mod_group.command(name="uyar", description="Bir üyeye kayıtlı moderasyon uyarısı ekler.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def uyar(self, interaction: discord.Interaction, uye: discord.Member, sebep: str) -> None:
        if interaction.guild is None:
            return
        total = self.db.add_warning(interaction.guild.id, uye.id, interaction.user.id, sebep)
        await interaction.response.send_message(f"⚠️ {uye.mention} uyarıldı (Toplam uyarı: **{total}**). Sebep: `{sebep}`")
        await self._log(interaction.guild, "⚠️ Üye Uyarıldı", f"{uye.mention} — Yetkili: {interaction.user.mention}\nSebep: {sebep}")

    @mod_group.command(name="uyarilar", description="Bir üyenin uyarı geçmişini listeler.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def uyarilar(self, interaction: discord.Interaction, uye: discord.Member) -> None:
        if interaction.guild is None:
            return
        rows = self.db.get_warnings(interaction.guild.id, uye.id)
        if not rows:
            await interaction.response.send_message(f"✅ {uye.mention} için kayıtlı uyarı bulunmuyor.", ephemeral=True)
            return
        text = "\n".join(f"`#{i + 1}` {r['reason']} (<@{r['moderator_id']}>)" for i, r in enumerate(rows[-10:]))
        await interaction.response.send_message(f"📋 **{uye.display_name}** Uyarıları ({len(rows)}):\n{text}", ephemeral=True)

    @mod_group.command(name="temizle", description="Bulunulan kanalda belirtilen sayıda son mesajı siler.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def temizle(self, interaction: discord.Interaction, adet: app_commands.Range[int, 1, 100]) -> None:
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Bu komut yalnızca metin kanallarında çalışır.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        deleted = await channel.purge(limit=adet)
        await interaction.followup.send(f"🧹 `{len(deleted)}` mesaj temizlendi.", ephemeral=True)
        if interaction.guild:
            await self._log(interaction.guild, "🧹 Mesajlar Temizlendi", f"{interaction.user.mention} -> <#{channel.id}> (`{len(deleted)}` mesaj)")

    @mod_group.command(name="sustur", description="Üyeye belirli dakika timeout (susturma) uygular.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def sustur(
        self,
        interaction: discord.Interaction,
        uye: discord.Member,
        dakika: app_commands.Range[int, 1, 10080],
        sebep: str = "Kural ihlali",
    ) -> None:
        await uye.timeout(timedelta(minutes=dakika), reason=sebep)
        await interaction.response.send_message(f"🔇 {uye.mention} `{dakika}` dakika susturuldu. Sebep: `{sebep}`")
        if interaction.guild:
            await self._log(interaction.guild, "🔇 Üye Susturuldu", f"{uye.mention} (`{dakika} dk`) — {interaction.user.mention}\nSebep: {sebep}")

    @mod_group.command(name="at", description="Üyeyi sunucudan atar (kick).")
    @app_commands.checks.has_permissions(kick_members=True)
    async def at(self, interaction: discord.Interaction, uye: discord.Member, sebep: str = "Yetkili kararı") -> None:
        await uye.kick(reason=sebep)
        await interaction.response.send_message(f"👢 **{uye}** sunucudan atıldı. Sebep: `{sebep}`")

    @mod_group.command(name="yasakla", description="Üyeyi sunucudan yasaklar (ban).")
    @app_commands.checks.has_permissions(ban_members=True)
    async def yasakla(self, interaction: discord.Interaction, uye: discord.Member, sebep: str = "Yetkili kararı") -> None:
        await uye.ban(reason=sebep)
        await interaction.response.send_message(f"🔨 **{uye}** sunucudan yasaklandı. Sebep: `{sebep}`")

    @mod_group.command(name="yavas-mod", description="Bulunulan kanalın slowmode süresini (saniye) ayarlar.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def yavas_mod(self, interaction: discord.Interaction, saniye: app_commands.Range[int, 0, 21600]) -> None:
        if not isinstance(interaction.channel, discord.TextChannel):
            return
        await interaction.channel.edit(slowmode_delay=saniye, reason=f"Yetkili: {interaction.user}")
        await interaction.response.send_message(f"⏱️ Slowmode `{saniye}` saniye olarak ayarlandı.")

    @mod_group.command(name="kilitle", description="Bulunulan kanalda üyelerin mesaj göndermesini kilitler.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def kilitle(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or not isinstance(interaction.channel, discord.TextChannel):
            return
        overwrite = interaction.channel.overwrites_for(interaction.guild.default_role)
        overwrite.send_messages = False
        await interaction.channel.set_permissions(interaction.guild.default_role, overwrite=overwrite, reason=f"Kanal kilitlendi: {interaction.user}")
        await interaction.response.send_message("🔒 Kanal geçici olarak kilitlendi.")

    @mod_group.command(name="kilit-ac", description="Bulunulan kanaldaki mesaj kilidini kaldırır.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def kilit_ac(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or not isinstance(interaction.channel, discord.TextChannel):
            return
        overwrite = interaction.channel.overwrites_for(interaction.guild.default_role)
        overwrite.send_messages = None
        await interaction.channel.set_permissions(interaction.guild.default_role, overwrite=overwrite, reason=f"Kanal kilidi açıldı: {interaction.user}")
        await interaction.response.send_message("🔓 Kanal kilidi açıldı.")

    @mod_group.command(name="raid-kalkan", description="Sunucu Anti-Raid koruma kalkanını manuel olarak açar veya kapatır.")
    @app_commands.choices(
        durum=[
            app_commands.Choice(name="🛡️ Açık (Yüksek Doğrulama Kilidi)", value="acik"),
            app_commands.Choice(name="🟢 Kapalı (Normal Akış)", value="kapali"),
        ]
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    async def raid_kalkan(self, interaction: discord.Interaction, durum: str) -> None:
        guild = interaction.guild
        if guild is None:
            return
        enable = durum == "acik"
        if enable:
            self._raid_shield_guilds.add(guild.id)
            target_level = discord.VerificationLevel.high
        else:
            self._raid_shield_guilds.discard(guild.id)
            self._join_history[guild.id].clear()
            target_level = discord.VerificationLevel.medium

        try:
            await guild.edit(verification_level=target_level, reason=f"Astra Raid Kalkanı ({durum}): {interaction.user}")
        except (discord.HTTPException, TypeError):
            pass

        label = "🛡️ **AKTİF** (Doğrulama seviyesi yükseltildi)" if enable else "🟢 **DEVRE DIŞI** (Normal akışa dönüldü)"
        await interaction.response.send_message(f"🚨 Anti-Raid Kalkanı durumu: {label}")
        await self._log(guild, "🚨 Raid Kalkanı Güncellendi", f"Yetkili: {interaction.user.mention} → {label}")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModerationCog(bot))
