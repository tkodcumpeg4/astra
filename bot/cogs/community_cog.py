"""Astra Bot v2 Community Engagement Suite:
Starboard curation, Peer Reputation/Kudos, Suggestions with threads, Help Thread Solver,
VoiceMaster room commands, Knowledge Base Tags, Persistent Reminders, and Bookmark Context Menu.
"""

from __future__ import annotations

import re
import time
from typing import Any, Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from ..config import get_theme_color, is_founder
from ..views.persistent import SuggestionVoteView, format_suggestion_embed

STAR_EMOJIS = {"⭐", "🌟", "🌻"}
KUDOS_COOLDOWN_SECONDS = 900  # 15 minutes per (giver -> receiver) pair
VIP_REP_MILESTONE = 10

_DURATION_PART_RE = re.compile(r"(\d+)\s*(sn|dk|sa|g|s|m|h|d)", re.I)
_UNIT_SECONDS = {
    "s": 1,
    "sn": 1,
    "m": 60,
    "dk": 60,
    "h": 3600,
    "sa": 3600,
    "d": 86400,
    "g": 86400,
}


def parse_duration_seconds(raw: str) -> int | None:
    """Parse human duration strings like '30m', '45dk', '2h', '1sa30dk', '1d' into seconds (10s..30d)."""
    cleaned = (raw or "").strip().lower()
    if not cleaned:
        return None
    matches = list(_DURATION_PART_RE.finditer(cleaned))
    if not matches:
        return None
    # Reject trailing garbage that did not match duration tokens
    consumed = "".join(m.group(0) for m in matches).replace(" ", "")
    if consumed != cleaned.replace(" ", ""):
        return None
    total = sum(int(m.group(1)) * _UNIT_SECONDS[m.group(2).lower()] for m in matches)
    if total < 10 or total > 30 * 86400:
        return None
    return total


def format_starboard_embed(message: Any, star_count: int, theme_key: str) -> discord.Embed:
    """Build a Monolith Ink showcase card for a community-curated starred message."""
    content = (getattr(message, "content", "") or "").strip()
    if len(content) > 1600:
        content = content[:1597] + "..."

    jump_url = getattr(message, "jump_url", None)
    desc_parts = []
    if content:
        desc_parts.append(content)
    if jump_url:
        desc_parts.append(f"\n🔗 **[Orijinal Mesaja Git]({jump_url})**")

    embed = discord.Embed(
        title=f"⭐ Topluluk Vitrini • {star_count} Yıldız",
        description="\n".join(desc_parts) or "[Görsel / Dosya Paylaşımı]",
        color=get_theme_color(theme_key),
        timestamp=discord.utils.utcnow(),
    )
    author = getattr(message, "author", None)
    if author is not None:
        avatar_url = getattr(getattr(author, "display_avatar", None), "url", None)
        embed.set_author(name=getattr(author, "display_name", str(author)), icon_url=avatar_url)

    ch = getattr(message, "channel", None)
    if ch is not None and hasattr(ch, "mention"):
        embed.add_field(name="Kanal", value=ch.mention, inline=True)
    embed.add_field(name="Yıldız", value=f"`⭐ {star_count}`", inline=True)

    for att in getattr(message, "attachments", []) or []:
        ctype = (getattr(att, "content_type", "") or "").lower()
        url = getattr(att, "url", "")
        if ctype.startswith("image/") or url.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            embed.set_image(url=url)
            break

    embed.set_footer(text=f"Mesaj ID: {getattr(message, 'id', '-')}")
    return embed


class CommunityCog(commands.Cog):
    """Developer, designer, and creator engagement features for Astra Bot v2."""

    ses_group = app_commands.Group(name="ses", description="Geçici ses odası yönetim komutları (oda sahibi)")
    etiket_group = app_commands.Group(name="etiket", description="Hızlı bilgi bankası ve kod/rehber etiketleri")

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._bookmark_ctx = app_commands.ContextMenu(
            name="📌 Yer İmine Ekle",
            callback=self.bookmark_context_menu,
        )
        self.bot.tree.add_command(self._bookmark_ctx)

    async def cog_load(self) -> None:
        if not self._reminder_loop.is_running():
            self._reminder_loop.start()

    async def cog_unload(self) -> None:
        if self._reminder_loop.is_running():
            self._reminder_loop.cancel()
        self.bot.tree.remove_command(self._bookmark_ctx.name, type=self._bookmark_ctx.type)

    @property
    def db(self):
        return self.bot.db  # type: ignore[attr-defined]

    def _theme_for(self, guild_id: int | None) -> str:
        if not guild_id:
            return "monolith_dark"
        cfg = self.db.get_guild_config(guild_id)
        return (cfg or {}).get("brand_theme", "monolith_dark")

    async def _check_vip_promotion(self, guild: discord.Guild, member: Any, new_rep: int) -> bool:
        """Automatically grant Astra VIP when a contributor reaches VIP_REP_MILESTONE reputation."""
        if new_rep < VIP_REP_MILESTONE or not hasattr(member, "roles"):
            return False
        vip_role_id = self.db.get_provisioned_id(guild.id, "role", "vip")
        vip_role = guild.get_role(vip_role_id) if vip_role_id else None
        if vip_role is None or vip_role in member.roles:
            return False
        try:
            await member.add_roles(vip_role, reason=f"Astra İtibar Kilometre Taşı ({new_rep} puan)")
            return True
        except discord.HTTPException:
            return False

    # ------------------------------------------------------------------
    # 1. Starboard / Showcase Auto-Curation
    # ------------------------------------------------------------------

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if payload.guild_id is None or str(payload.emoji) not in STAR_EMOJIS:
            return
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None:
            return
        cfg = self.db.get_guild_config(guild.id) or {}
        threshold = int(cfg.get("starboard_threshold", 3) or 3)
        theme = cfg.get("brand_theme", "monolith_dark")

        showcase_id = self.db.get_provisioned_id(guild.id, "channel", "showcase") or self.db.get_provisioned_id(
            guild.id, "channel", "media"
        )
        if not showcase_id or payload.channel_id == showcase_id:
            return
        showcase_ch = guild.get_channel(showcase_id)
        source_ch = guild.get_channel(payload.channel_id)
        if showcase_ch is None or source_ch is None or not hasattr(source_ch, "fetch_message"):
            return

        try:
            msg = await source_ch.fetch_message(payload.message_id)  # type: ignore[union-attr]
        except discord.HTTPException:
            return

        if getattr(msg.author, "bot", False):
            return

        # Count unique non-bot, non-author star reactions across STAR_EMOJIS
        valid_reactors: set[int] = set()
        fallback_count = 0
        for rxn in getattr(msg, "reactions", []) or []:
            if str(rxn.emoji) not in STAR_EMOJIS:
                continue
            users_fn = getattr(rxn, "users", None)
            if callable(users_fn):
                async for u in users_fn():
                    if not getattr(u, "bot", False) and u.id != msg.author.id:
                        valid_reactors.add(u.id)
            else:
                cnt = int(getattr(rxn, "count", 0))
                if payload.user_id == msg.author.id and cnt > 0:
                    cnt -= 1
                fallback_count = max(fallback_count, cnt)

        star_count = len(valid_reactors) if valid_reactors else fallback_count
        if star_count < threshold:
            return

        existing = self.db.get_starboard_entry(guild.id, msg.id)
        embed = format_starboard_embed(msg, star_count, theme)
        sb_msg_id = existing.get("starboard_message_id") if existing else None

        if sb_msg_id and hasattr(showcase_ch, "fetch_message"):
            try:
                sb_msg = await showcase_ch.fetch_message(sb_msg_id)  # type: ignore[union-attr]
                await sb_msg.edit(embed=embed)
                self.db.upsert_starboard_entry(guild.id, msg.id, source_ch.id, msg.author.id, star_count, sb_msg.id)
                return
            except discord.HTTPException:
                pass

        if hasattr(showcase_ch, "send"):
            try:
                sent = await showcase_ch.send(embed=embed)  # type: ignore[union-attr]
                self.db.upsert_starboard_entry(guild.id, msg.id, source_ch.id, msg.author.id, star_count, sent.id)
            except discord.HTTPException:
                pass

    # ------------------------------------------------------------------
    # 2. Peer Reputation / Kudos (/tesekkur & /liderlik)
    # ------------------------------------------------------------------

    @app_commands.command(name="tesekkur", description="Yardımı veya değerli katkısı için bir üyeye +1 İtibar puanı verir.")
    @app_commands.describe(uye="Teşekkür etmek istediğin üye", sebep="Kısa teşekkür nedeni (örn: PR incelemesi, bug çözümü)")
    async def tesekkur(
        self,
        interaction: discord.Interaction,
        uye: discord.Member,
        sebep: str = "Topluluk katkısı",
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        if uye.id == interaction.user.id:
            await interaction.response.send_message("⚠️ Kendine itibar puanı veremezsin.", ephemeral=True)
            return
        if getattr(uye, "bot", False):
            await interaction.response.send_message("⚠️ Botlara itibar puanı verilemez.", ephemeral=True)
            return

        now_ts = int(time.time())
        last_ts = self.db.get_last_kudos_time(guild.id, interaction.user.id, uye.id)
        if last_ts is not None and (now_ts - last_ts) < KUDOS_COOLDOWN_SECONDS:
            rem_min = max(1, (KUDOS_COOLDOWN_SECONDS - (now_ts - last_ts) + 59) // 60)
            await interaction.response.send_message(
                f"⏳ Aynı üyeye tekrar teşekkür edebilmek için `{rem_min}` dakika beklemelisin.",
                ephemeral=True,
            )
            return

        clean_reason = sebep.strip()[:160] or "Topluluk katkısı"
        total_rep = self.db.add_reputation(
            guild.id,
            giver_id=interaction.user.id,
            receiver_id=uye.id,
            amount=1,
            source="kudos",
            reason=clean_reason,
            now_ts=now_ts,
        )
        promoted = await self._check_vip_promotion(guild, uye, total_rep)

        theme = self._theme_for(guild.id)
        desc = f"{interaction.user.mention} → {uye.mention} (**+1 İtibar**)\n**Sebep:** {clean_reason}\n**Toplam İtibar:** `{total_rep}`"
        if promoted:
            desc += "\n\n🌟 **Tebrikler!** `10` itibar barajına ulaştığın için **★ Astra VIP** rolü kazandın!"

        embed = discord.Embed(title="🤝 Topluluk Teşekkürü", description=desc, color=get_theme_color(theme))
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="liderlik", description="En yüksek itibar ve çözüm katkısına sahip Astra üyelerini sıralar.")
    async def liderlik(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        rows = self.db.get_reputation_leaderboard(guild.id, limit=10)
        theme = self._theme_for(guild.id)
        if not rows:
            await interaction.response.send_message(
                "ℹ️ Henüz itibar kaydı yok. Yardımcı olan üyelere `/tesekkur` veya `/cozuldu` ile puan kazandırabilirsin!",
                ephemeral=True,
            )
            return

        medals = ("🥇", "🥈", "🥉")
        lines = []
        for idx, r in enumerate(rows):
            prefix = medals[idx] if idx < 3 else f"`#{idx + 1}`"
            sol_txt = f" • `{r['solutions']}` çözüm" if r["solutions"] else ""
            lines.append(f"{prefix} <@{r['user_id']}> — **`{r['reputation']}` İtibar**{sol_txt}")

        embed = discord.Embed(
            title=f"🏆 {guild.name} — Üretici & Katkı Liderlik Tablosu",
            description="\n".join(lines),
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text="10 İtibar puanına ulaşan üyeler otomatik ★ Astra VIP rolü kazanır.")
        await interaction.response.send_message(embed=embed)

    # ------------------------------------------------------------------
    # 3. Suggestions with Persistent Voting & Auto-Threads (/oneri)
    # ------------------------------------------------------------------

    @app_commands.command(name="oneri", description="Topluluk veya projeler için oylamalı ve tartışma başlıklı öneri paylaşır.")
    @app_commands.describe(baslik="Önerinin kısa başlığı", detay="Önerinin amacı ve detayları")
    async def oneri(self, interaction: discord.Interaction, baslik: str, detay: str) -> None:
        guild = interaction.guild
        if guild is None or interaction.channel is None:
            return
        theme = self._theme_for(guild.id)
        ideas_id = self.db.get_provisioned_id(guild.id, "channel", "ideas")
        target_ch = guild.get_channel(ideas_id) if ideas_id else None
        if target_ch is None or not hasattr(target_ch, "send"):
            target_ch = interaction.channel  # type: ignore[assignment]

        clean_title = baslik.strip()[:100]
        clean_desc = detay.strip()[:1500]
        draft = {
            "suggestion_id": "...",
            "author_id": interaction.user.id,
            "title": clean_title,
            "description": clean_desc,
            "status": "pending",
            "staff_note": "",
            "upvotes": [interaction.user.id],
            "downvotes": [],
        }
        view = SuggestionVoteView(up_count=1, down_count=0, db=self.db)
        sent = await target_ch.send(embed=format_suggestion_embed(draft, theme), view=view)  # type: ignore[union-attr]

        sug_id = self.db.create_suggestion(
            guild_id=guild.id,
            channel_id=target_ch.id,  # type: ignore[union-attr]
            message_id=sent.id,
            author_id=interaction.user.id,
            title=clean_title,
            description=clean_desc,
        )
        saved = self.db.get_suggestion_by_id(guild.id, sug_id)
        if saved:
            await sent.edit(embed=format_suggestion_embed(saved, theme), view=view)

        if hasattr(sent, "create_thread"):
            try:
                thread = await sent.create_thread(
                    name=f"💬 Öneri #{sug_id} — {clean_title[:60]}",
                    auto_archive_duration=1440,
                )
                self.db.set_suggestion_thread(sug_id, thread.id)
            except discord.HTTPException:
                pass

        await interaction.response.send_message(
            f"✅ **Öneri #{sug_id}** {target_ch.mention} kanalında oylamaya açıldı!",  # type: ignore[union-attr]
            ephemeral=True,
        )

    @app_commands.command(name="oneri-durum", description="Bir topluluk önerisinin durumunu günceller ve yetkili notu ekler.")
    @app_commands.choices(
        durum=[
            app_commands.Choice(name="🔵 İnceleniyor", value="reviewing"),
            app_commands.Choice(name="🟢 Onaylandı", value="approved"),
            app_commands.Choice(name="✨ Uygulandı", value="implemented"),
            app_commands.Choice(name="🔴 Reddedildi", value="rejected"),
        ]
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    async def oneri_durum(
        self,
        interaction: discord.Interaction,
        no: int,
        durum: str,
        notu: str = "",
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        updated = self.db.update_suggestion_status(guild.id, no, durum, notu)
        if not updated:
            await interaction.response.send_message(f"❌ `#{no}` numaralı öneri bulunamadı.", ephemeral=True)
            return

        theme = self._theme_for(guild.id)
        ch = guild.get_channel(updated["channel_id"])
        if ch is not None and hasattr(ch, "fetch_message"):
            try:
                msg = await ch.fetch_message(updated["message_id"])  # type: ignore[union-attr]
                view = SuggestionVoteView(
                    up_count=len(updated["upvotes"]),
                    down_count=len(updated["downvotes"]),
                    db=self.db,
                )
                await msg.edit(embed=format_suggestion_embed(updated, theme), view=view)
            except discord.HTTPException:
                pass

        await interaction.response.send_message(f"✅ **Öneri #{no}** durumu `{durum}` olarak güncellendi.", ephemeral=True)

    # ------------------------------------------------------------------
    # 4. Technical Q&A / Help Thread Solver (/cozuldu)
    # ------------------------------------------------------------------

    @app_commands.command(name="cozuldu", description="Bulunulan yardım alt başlığını [ÇÖZÜLDÜ] olarak işaretler ve yardımcıya +2 İtibar verir.")
    @app_commands.describe(yardimci="Sorunu çözen üye (+2 İtibar kazanır)", ozet="Kısa çözüm özeti")
    async def cozuldu(
        self,
        interaction: discord.Interaction,
        yardimci: Optional[discord.Member] = None,
        ozet: str = "",
    ) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if guild is None or channel is None:
            return

        is_thread = isinstance(channel, discord.Thread) or getattr(channel, "kind", "") == "thread"
        if not is_thread:
            await interaction.response.send_message(
                "ℹ️ `/cozuldu` komutu yalnızca soru/yardım **alt başlıkları (Thread)** içinde kullanılabilir.",
                ephemeral=True,
            )
            return

        owner_id = getattr(channel, "owner_id", None)
        is_mod = is_founder(interaction.user.id, guild, self.db) or (
            hasattr(interaction.user, "guild_permissions") and interaction.user.guild_permissions.manage_threads  # type: ignore[union-attr]
        )
        if owner_id != interaction.user.id and not is_mod:
            await interaction.response.send_message(
                "⛔ Bu başlığı yalnızca soruyu açan üye veya moderatörler çözüldü olarak işaretleyebilir.",
                ephemeral=True,
            )
            return

        rep_msg = ""
        if yardimci is not None and not getattr(yardimci, "bot", False) and yardimci.id != interaction.user.id:
            new_rep = self.db.add_reputation(
                guild.id,
                giver_id=interaction.user.id,
                receiver_id=yardimci.id,
                amount=2,
                source="thread_solve",
                reason=f"Konu çözümü: #{getattr(channel, 'name', 'thread')}",
            )
            promoted = await self._check_vip_promotion(guild, yardimci, new_rep)
            rep_msg = f"\n🤝 **Çözüm Katkısı:** {yardimci.mention} (**+2 İtibar**, Toplam: `{new_rep}`)"
            if promoted:
                rep_msg += " 🌟 *(★ Astra VIP terfisi!)*"

        theme = self._theme_for(guild.id)
        desc = f"Bu konu {interaction.user.mention} tarafından **çözüldü** olarak işaretlendi.{rep_msg}"
        if ozet.strip():
            desc += f"\n\n**Çözüm Özeti:** {ozet.strip()[:500]}"

        embed = discord.Embed(title="✅ Konu Çözüldü", description=desc, color=get_theme_color(theme))
        await interaction.response.send_message(embed=embed)

        cur_name = getattr(channel, "name", "")
        new_name = cur_name if cur_name.startswith("[ÇÖZÜLDÜ]") else f"[ÇÖZÜLDÜ] {cur_name}"[:95]
        try:
            await channel.edit(name=new_name, archived=True, reason=f"Astra /cozuldu: {interaction.user}")  # type: ignore[call-arg]
        except discord.HTTPException:
            pass

    # ------------------------------------------------------------------
    # 5. VoiceMaster Slash Controls (/ses ...)
    # ------------------------------------------------------------------

    def _get_controlled_voice_room(self, interaction: discord.Interaction) -> tuple[Any | None, dict[str, Any] | None]:
        guild = interaction.guild
        user = interaction.user
        voice = getattr(user, "voice", None)
        vch = getattr(voice, "channel", None)
        if guild is None or vch is None:
            return None, None
        room = self.db.get_temp_voice(vch.id)
        if not room:
            return None, None
        is_staff = is_founder(user.id, guild, self.db) or (
            hasattr(user, "guild_permissions") and user.guild_permissions.manage_channels  # type: ignore[union-attr]
        )
        if room["owner_id"] != user.id and not is_staff:
            return None, room
        return vch, room

    @ses_group.command(name="kilitle", description="Bulunduğun geçici ses odasını yeni girişlere kilitler.")
    async def ses_kilitle(self, interaction: discord.Interaction) -> None:
        vch, room = self._get_controlled_voice_room(interaction)
        if vch is None or interaction.guild is None:
            msg = "⛔ Bu komutu yalnızca kendi geçici ses odandayken kullanabilirsin." if room else "ℹ️ Şu an bir geçici özel ses odasında değilsin."
            await interaction.response.send_message(msg, ephemeral=True)
            return
        role = interaction.guild.default_role
        m_id = self.db.get_provisioned_id(interaction.guild.id, "role", "member")
        if m_id and interaction.guild.get_role(m_id):
            role = interaction.guild.get_role(m_id)  # type: ignore[assignment]
        await vch.set_permissions(role, connect=False, reason=f"Astra /ses kilitle: {interaction.user}")
        await interaction.response.send_message("🔒 Ses odası yeni katılımlara kilitlendi.", ephemeral=True)

    @ses_group.command(name="ac", description="Bulunduğun geçici ses odasının kilidini açar.")
    async def ses_ac(self, interaction: discord.Interaction) -> None:
        vch, room = self._get_controlled_voice_room(interaction)
        if vch is None or interaction.guild is None:
            msg = "⛔ Bu komutu yalnızca kendi geçici ses odandayken kullanabilirsin." if room else "ℹ️ Şu an bir geçici özel ses odasında değilsin."
            await interaction.response.send_message(msg, ephemeral=True)
            return
        role = interaction.guild.default_role
        m_id = self.db.get_provisioned_id(interaction.guild.id, "role", "member")
        if m_id and interaction.guild.get_role(m_id):
            role = interaction.guild.get_role(m_id)  # type: ignore[assignment]
        await vch.set_permissions(role, connect=True, reason=f"Astra /ses ac: {interaction.user}")
        await interaction.response.send_message("🔓 Ses odası kilidi kaldırıldı.", ephemeral=True)

    @ses_group.command(name="ad", description="Bulunduğun geçici ses odasının başlığını değiştirir.")
    async def ses_ad(self, interaction: discord.Interaction, baslik: str) -> None:
        vch, room = self._get_controlled_voice_room(interaction)
        if vch is None:
            msg = "⛔ Bu komutu yalnızca kendi geçici ses odandayken kullanabilirsin." if room else "ℹ️ Şu an bir geçici özel ses odasında değilsin."
            await interaction.response.send_message(msg, ephemeral=True)
            return
        clean = baslik.strip()[:40]
        await vch.edit(name=f"🔊 {clean}", reason=f"Astra /ses ad: {interaction.user}")
        await interaction.response.send_message(f"✏️ Oda adı **`🔊 {clean}`** olarak değiştirildi.", ephemeral=True)

    @ses_group.command(name="limit", description="Bulunduğun geçici ses odasına kişi sınırı (0-99) koyar.")
    async def ses_limit(self, interaction: discord.Interaction, kisi: app_commands.Range[int, 0, 99]) -> None:
        vch, room = self._get_controlled_voice_room(interaction)
        if vch is None:
            msg = "⛔ Bu komutu yalnızca kendi geçici ses odandayken kullanabilirsin." if room else "ℹ️ Şu an bir geçici özel ses odasında değilsin."
            await interaction.response.send_message(msg, ephemeral=True)
            return
        await vch.edit(user_limit=kisi, reason=f"Astra /ses limit: {interaction.user}")
        await interaction.response.send_message(f"👥 Oda limiti **`{'Sınırsız' if kisi == 0 else kisi}`** olarak ayarlandı.", ephemeral=True)

    @ses_group.command(name="devret", description="Geçici ses odasının sahipliğini odadaki başka bir üyeye devreder.")
    async def ses_devret(self, interaction: discord.Interaction, yeni_sahip: discord.Member) -> None:
        vch, room = self._get_controlled_voice_room(interaction)
        if vch is None:
            await interaction.response.send_message("⛔ Yalnızca kendi geçici ses odanı devredebilirsin.", ephemeral=True)
            return
        if yeni_sahip not in getattr(vch, "members", []):
            await interaction.response.send_message("⚠️ Yeni sahip şu anda bu ses odasında bulunmalıdır.", ephemeral=True)
            return
        self.db.set_temp_voice_owner(vch.id, yeni_sahip.id)
        if hasattr(vch, "set_permissions"):
            await vch.set_permissions(yeni_sahip, manage_channels=True, move_members=True, connect=True)
        await interaction.response.send_message(f"👑 Ses odası sahipliği {yeni_sahip.mention} üyesine devredildi.")

    # ------------------------------------------------------------------
    # 6. Knowledge Base Tags / Snippets (/etiket ...)
    # ------------------------------------------------------------------

    async def _tag_autocomplete(
        self,
        interaction: discord.Interaction,
        current: str,
    ) -> list[app_commands.Choice[str]]:
        if not interaction.guild_id:
            return []
        tags = self.db.list_tags(interaction.guild_id)
        q = current.lower().strip()
        matched = [t for t in tags if not q or q in t["name"] or q in t["title"].lower()][:25]
        return [app_commands.Choice(name=f"{t['name']} — {t['title']}"[:100], value=t["name"]) for t in matched]

    @etiket_group.command(name="goster", description="Kayıtlı bir bilgi bankası / kod rehberi etiketini paylaşır.")
    @app_commands.autocomplete(ad=_tag_autocomplete)
    async def etiket_goster(
        self,
        interaction: discord.Interaction,
        ad: str,
        hedef: Optional[discord.Member] = None,
    ) -> None:
        if interaction.guild is None:
            return
        tag = self.db.get_tag(interaction.guild.id, ad, increment_use=True)
        if not tag:
            await interaction.response.send_message(f"❌ `{ad}` adında bir etiket bulunamadı. `/etiket liste` ile kontrol edin.", ephemeral=True)
            return
        theme = self._theme_for(interaction.guild.id)
        embed = discord.Embed(
            title=f"📚 {tag['title']}",
            description=tag["content"],
            color=get_theme_color(theme),
        )
        embed.set_footer(text=f"Etiket: {tag['name']} • Kullanım: {tag['uses']}")
        ping = f"📌 {hedef.mention} için bilgi kartı:" if hedef else None
        await interaction.response.send_message(content=ping, embed=embed)

    @etiket_group.command(name="ekle", description="Yeni bir bilgi bankası etiketi ekler veya mevcut olanı günceller.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def etiket_ekle(self, interaction: discord.Interaction, ad: str, baslik: str, icerik: str) -> None:
        if interaction.guild is None:
            return
        slug = re.sub(r"[^a-z0-9_-]", "", ad.lower().strip())[:32]
        if len(slug) < 2:
            await interaction.response.send_message("⚠️ Etiket kısa adı en az 2 karakter (`a-z`, `0-9`, `-`) olmalıdır.", ephemeral=True)
            return
        self.db.upsert_tag(interaction.guild.id, slug, baslik, icerik, interaction.user.id)
        await interaction.response.send_message(f"✅ **`{slug}`** etiketi bilgi bankasına kaydedildi.", ephemeral=True)

    @etiket_group.command(name="sil", description="Bir bilgi bankası etiketini siler.")
    @app_commands.autocomplete(ad=_tag_autocomplete)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def etiket_sil(self, interaction: discord.Interaction, ad: str) -> None:
        if interaction.guild is None:
            return
        ok = self.db.delete_tag(interaction.guild.id, ad)
        msg = f"🗑️ `{ad}` etiketi silindi." if ok else f"❌ `{ad}` etiketi bulunamadı."
        await interaction.response.send_message(msg, ephemeral=True)

    @etiket_group.command(name="liste", description="Sunucudaki tüm kayıtlı bilgi bankası etiketlerini listeler.")
    async def etiket_liste(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        tags = self.db.list_tags(interaction.guild.id)
        if not tags:
            await interaction.response.send_message("ℹ️ Henüz kayıtlı etiket yok. Yetkililer `/etiket ekle` ile oluşturabilir.", ephemeral=True)
            return
        lines = [f"• **`{t['name']}`** — {t['title']} *(`{t['uses']}` kullanım)*" for t in tags[:30]]
        embed = discord.Embed(
            title=f"📚 {interaction.guild.name} — Bilgi Bankası Etiketleri ({len(tags)})",
            description="\n".join(lines),
            color=get_theme_color(self._theme_for(interaction.guild.id)),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ------------------------------------------------------------------
    # 7. Persistent Reminders (/hatirlat & /hatirlatmalarim)
    # ------------------------------------------------------------------

    @app_commands.command(name="hatirlat", description="Belirtilen süre sonunda sana hatırlatma yapar (SQLite kalıcı).")
    @app_commands.describe(sure="Örn: 15dk, 45m, 2sa, 1g, 1sa30dk", mesaj="Hatırlatılacak not veya görev")
    async def hatirlat(self, interaction: discord.Interaction, sure: str, mesaj: str) -> None:
        if interaction.channel is None:
            return
        secs = parse_duration_seconds(sure)
        if secs is None:
            await interaction.response.send_message(
                "⚠️ Geçersiz süre biçimi. Örnekler: `30sn`, `25dk`, `2sa`, `1g`, `1sa30dk` (en az 10 sn, en fazla 30 gün).",
                ephemeral=True,
            )
            return
        due_at = int(time.time()) + secs
        rem_id = self.db.create_reminder(
            guild_id=interaction.guild_id,
            channel_id=interaction.channel.id,
            user_id=interaction.user.id,
            message=mesaj,
            due_at=due_at,
        )
        await interaction.response.send_message(
            f"⏰ **Hatırlatıcı #{rem_id}** kuruldu (<t:{due_at}:R> — <t:{due_at}:t>): `{mesaj.strip()[:180]}`",
            ephemeral=True,
        )

    @app_commands.command(name="hatirlatmalarim", description="Aktif bekleyen hatırlatıcılarını listeler.")
    async def hatirlatmalarim(self, interaction: discord.Interaction) -> None:
        rows = self.db.get_user_reminders(interaction.user.id)
        if not rows:
            await interaction.response.send_message("ℹ️ Bekleyen aktif bir hatırlatıcın bulunmuyor.", ephemeral=True)
            return
        lines = [f"• `#{r['reminder_id']}` <t:{r['due_at']}:R> — {r['message']}" for r in rows]
        await interaction.response.send_message("⏰ **Aktif Hatırlatıcıların:**\n" + "\n".join(lines), ephemeral=True)

    @tasks.loop(seconds=20)
    async def _reminder_loop(self) -> None:
        due = self.db.pop_due_reminders()
        for row in due:
            text = f"🔔 <@{row['user_id']}> **Hatırlatma (`#{row['reminder_id']}`):** {row['message']}"
            ch = self.bot.get_channel(row["channel_id"])
            if ch is not None and hasattr(ch, "send"):
                try:
                    await ch.send(text)  # type: ignore[union-attr]
                    continue
                except discord.HTTPException:
                    pass
            user = self.bot.get_user(row["user_id"])
            if user is not None:
                try:
                    await user.send(text)
                except discord.HTTPException:
                    pass

    @_reminder_loop.before_loop
    async def _before_reminder_loop(self) -> None:
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------------
    # 8. Right-Click Message Context Menu (📌 Yer İmine Ekle)
    # ------------------------------------------------------------------

    async def bookmark_context_menu(self, interaction: discord.Interaction, message: discord.Message) -> None:
        theme = self._theme_for(interaction.guild_id)
        snippet = (message.content or "").strip()
        if len(snippet) > 1500:
            snippet = snippet[:1497] + "..."

        embed = discord.Embed(
            title="📌 Astra Mesaj Yer İmi",
            description=snippet or "[Görsel / Embed Mesajı]",
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        )
        author_name = getattr(message.author, "display_name", str(message.author))
        avatar_url = getattr(getattr(message.author, "display_avatar", None), "url", None)
        embed.set_author(name=author_name, icon_url=avatar_url)

        if hasattr(message.channel, "mention"):
            embed.add_field(name="Kanal", value=message.channel.mention, inline=True)  # type: ignore[union-attr]
        jump_url = getattr(message, "jump_url", None)
        if jump_url:
            embed.add_field(name="Bağlantı", value=f"[Mesaja Git]({jump_url})", inline=True)

        for att in getattr(message, "attachments", []) or []:
            url = getattr(att, "url", "")
            if url:
                embed.add_field(name="Ek Dosya", value=url, inline=False)
                break

        try:
            await interaction.user.send(embed=embed)
            await interaction.response.send_message("📌 Mesaj yer imi özel mesaj (DM) kutuna gönderildi!", ephemeral=True)
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message(
                content="📌 DM kutun kapalı olduğu için yer imin yalnızca senin görebileceğin şekilde aşağıda gösterildi:",
                embed=embed,
                ephemeral=True,
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(CommunityCog(bot))
