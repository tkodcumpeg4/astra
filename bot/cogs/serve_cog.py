"""Post-setup steady-state serving features: welcome cards, temp voice rooms, info, announcements, polls."""

from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from ..config import get_theme_banner_path, get_theme_color, get_theme_icon_path
from ..views.persistent import PollView, TempVoiceControlView, format_poll_embed


class ServeCog(commands.Cog):
    """Steady-state community service features after provisioning completes."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @property
    def db(self):
        return self.bot.db  # type: ignore[attr-defined]

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        cfg = self.db.get_guild_config(guild.id)
        if not cfg:
            return

        lang = cfg.get("language", "tr")
        theme = cfg.get("brand_theme", "monolith_dark")
        gated = bool(cfg.get("enable_verification", 1)) and cfg.get("security_level", "medium") in ("medium", "high")

        # Assign initial role based on security gate
        target_slug = "unverified" if gated else "member"
        role_id = self.db.get_provisioned_id(guild.id, "role", target_slug)
        if role_id:
            role = guild.get_role(role_id)
            if role is not None:
                try:
                    await member.add_roles(role, reason="Astra otomatik giriş rolü")
                except discord.HTTPException:
                    pass

        if not cfg.get("enable_welcome", 1):
            return

        welcome_id = self.db.get_provisioned_id(guild.id, "channel", "welcome")
        welcome_ch = guild.get_channel(welcome_id) if welcome_id else None
        if welcome_ch is None or not hasattr(welcome_ch, "send"):
            return

        custom_text = (cfg.get("welcome_message") or "").strip()
        if not custom_text:
            verify_ch_id = self.db.get_provisioned_id(guild.id, "channel", "verify")
            verify_mention = f"<#{verify_ch_id}>" if verify_ch_id else "#dogrulama"
            if lang == "tr":
                custom_text = (
                    f"{member.mention}, **{cfg['community_name']}** topluluğuna hoş geldin!\n"
                    + (f"Topluluk kanallarını açmak için {verify_mention} kanalından kuralları onayla." if gated else "Sohbet kanallarından hemen aramıza katılabilirsin!")
                )
            else:
                custom_text = (
                    f"Welcome {member.mention} to **{cfg['community_name']}**!\n"
                    + (f"Head over to {verify_mention} to verify and unlock channels." if gated else "Jump straight into the community channels!")
                )

        embed = discord.Embed(
            title=f"🌻 {cfg['community_name']} • Yeni Üye",
            description=custom_text,
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Topluluk Üye Sayısı", value=f"`{guild.member_count}`", inline=True)
        icon_path = get_theme_icon_path(theme)
        files = []
        if icon_path.exists():
            files.append(discord.File(icon_path, filename="astra_icon.png"))
            embed.set_thumbnail(url="attachment://astra_icon.png")

        try:
            await welcome_ch.send(embed=embed, files=files)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        guild = member.guild
        cfg = self.db.get_guild_config(guild.id)
        if not cfg or not cfg.get("enable_logging", 1):
            return
        log_id = self.db.get_provisioned_id(guild.id, "channel", "audit_log")
        log_ch = guild.get_channel(log_id) if log_id else None
        if log_ch is not None and hasattr(log_ch, "send"):
            embed = discord.Embed(
                title="👋 Üye Ayrıldı",
                description=f"**{member}** (`{member.id}`) sunucudan ayrıldı.",
                color=get_theme_color(cfg.get("brand_theme", "monolith_dark")),
                timestamp=discord.utils.utcnow(),
            )
            try:
                await log_ch.send(embed=embed)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        guild = member.guild
        cfg = self.db.get_guild_config(guild.id)
        if not cfg or not cfg.get("enable_voice_generator", 1):
            return

        # Cleanup empty temporary room first
        if before.channel is not None and self.db.is_temp_voice(before.channel.id):
            if len(before.channel.members) == 0:
                self.db.remove_temp_voice(before.channel.id)
                try:
                    await before.channel.delete(reason="Astra Geçici Ses Odası boşaldı")
                except discord.HTTPException:
                    pass

        # Create room if member joined the Join-to-Create generator channel
        creator_id = self.db.get_provisioned_id(guild.id, "channel", "voice_creator")
        if after.channel is not None and creator_id and after.channel.id == creator_id:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(connect=True, view_channel=True),
                member: discord.PermissionOverwrite(manage_channels=True, move_members=True, connect=True),
            }
            try:
                temp_room = await guild.create_voice_channel(
                    name=f"🔊 {member.display_name[:20]} Odası",
                    category=after.channel.category,
                    overwrites=overwrites,
                    reason=f"Astra Geçici Ses Odası: {member}",
                )
                self.db.add_temp_voice(temp_room.id, guild.id, member.id)
                await member.move_to(temp_room, reason="Geçici ses odasına taşındı")
                if hasattr(temp_room, "send"):
                    ctrl_embed = discord.Embed(
                        title=f"🎛️ {member.display_name} — Özel Ses Odası Kontrolü",
                        description="Aşağıdaki butonlarla veya `/ses` komutlarıyla odanı kilitleyebilir, adını ve kişi limitini değiştirebilirsin.",
                        color=get_theme_color(cfg.get("brand_theme", "monolith_dark")),
                    )
                    try:
                        await temp_room.send(content=member.mention, embed=ctrl_embed, view=TempVoiceControlView(db=self.db))
                    except discord.HTTPException:
                        pass
            except discord.HTTPException:
                pass

    @app_commands.command(name="sunucu-bilgi", description="Sunucu ve aktif Astra yapılandırma bilgilerini gösterir.")
    async def sunucu_bilgi(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        cfg = self.db.get_guild_config(guild.id) or {}
        theme = cfg.get("brand_theme", "monolith_dark")
        embed = discord.Embed(
            title=f"🌻 {cfg.get('community_name', guild.name)}",
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Kurucu", value=f"<@{guild.owner_id}>" if guild.owner_id else "-", inline=True)
        embed.add_field(name="Üyeler", value=f"`{guild.member_count}`", inline=True)
        embed.add_field(name="Şablon / Güvenlik", value=f"`{cfg.get('preset', '-')}` / `{cfg.get('security_level', '-')}`", inline=True)
        embed.add_field(name="Marka Teması", value=f"`{theme}`", inline=True)

        icon_path = get_theme_icon_path(theme)
        files = []
        if icon_path.exists():
            files.append(discord.File(icon_path, filename="astra_icon.png"))
            embed.set_thumbnail(url="attachment://astra_icon.png")
        await interaction.response.send_message(embed=embed, files=files)

    @app_commands.command(name="profil", description="Bir üyenin Astra sunucu profilini ve uyarı sayısını gösterir.")
    async def profil(self, interaction: discord.Interaction, uye: Optional[discord.Member] = None) -> None:
        guild = interaction.guild
        if guild is None:
            return
        target = uye or interaction.user
        cfg = self.db.get_guild_config(guild.id) or {}
        theme = cfg.get("brand_theme", "monolith_dark")
        warns = self.db.get_warnings(guild.id, target.id)
        stats = self.db.get_member_stats(guild.id, target.id)
        roles = [r.mention for r in getattr(target, "roles", []) if r != guild.default_role]

        embed = discord.Embed(
            title=f"👤 {target.display_name}",
            color=get_theme_color(theme),
        )
        embed.add_field(name="Kullanıcı ID", value=f"`{target.id}`", inline=True)
        embed.add_field(name="🤝 İtibar", value=f"`{stats['reputation']}`", inline=True)
        embed.add_field(name="✅ Çözümler / ⭐ Vitrin", value=f"`{stats['solutions']}` / `{stats['stars']}`", inline=True)
        embed.add_field(name="⚠️ Uyarı Sayısı", value=f"`{len(warns)}`", inline=True)
        embed.add_field(name="Roller", value=" ".join(roles[:10]) or "Yok", inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="duyuru", description="Monolith Ink görselli resmi duyuru gönderir.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def duyuru(
        self,
        interaction: discord.Interaction,
        baslik: str,
        mesaj: str,
        kanal: Optional[discord.TextChannel] = None,
        banner_ekle: bool = True,
        herkesi_etiketle: bool = False,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        cfg = self.db.get_guild_config(guild.id) or {}
        theme = cfg.get("brand_theme", "monolith_dark")

        target_ch = kanal
        if target_ch is None:
            ann_id = self.db.get_provisioned_id(guild.id, "channel", "announcements")
            ch = guild.get_channel(ann_id) if ann_id else None
            target_ch = ch if isinstance(ch, discord.TextChannel) else interaction.channel  # type: ignore[assignment]

        if target_ch is None or not hasattr(target_ch, "send"):
            await interaction.response.send_message("❌ Duyuru kanalı bulunamadı.", ephemeral=True)
            return

        embed = discord.Embed(
            title=f"📢 {baslik}",
            description=mesaj,
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"{cfg.get('community_name', guild.name)} • {interaction.user.display_name}")

        files = []
        if banner_ekle:
            banner_path = get_theme_banner_path(theme)
            if banner_path.exists():
                files.append(discord.File(banner_path, filename="astra_banner.png"))
                embed.set_image(url="attachment://astra_banner.png")

        ping = "@everyone" if herkesi_etiketle else None
        await target_ch.send(content=ping, embed=embed, files=files)
        await interaction.response.send_message(f"✅ Duyuru {target_ch.mention} kanalına gönderildi.", ephemeral=True)

    @app_commands.command(name="anket", description="Butonlu canlı topluluk anketi başlatır (2-4 seçenek).")
    async def anket(
        self,
        interaction: discord.Interaction,
        soru: str,
        secenek1: str,
        secenek2: str,
        secenek3: Optional[str] = None,
        secenek4: Optional[str] = None,
    ) -> None:
        guild = interaction.guild
        if guild is None or interaction.channel is None:
            return
        options = [s.strip() for s in (secenek1, secenek2, secenek3, secenek4) if s and s.strip()]
        cfg = self.db.get_guild_config(guild.id) or {}
        theme = cfg.get("brand_theme", "monolith_dark")

        view = PollView(option_labels=options, db=self.db)
        initial_poll = {"question": soru, "options": options, "votes": {}}
        embed = format_poll_embed(initial_poll, theme)

        await interaction.response.send_message(embed=embed, view=view)
        msg = await interaction.original_response()
        self.db.create_poll(
            guild_id=guild.id,
            channel_id=interaction.channel.id,
            message_id=msg.id,
            question=soru,
            options=options,
            created_by=interaction.user.id,
        )

    @app_commands.command(name="yardim", description="Astra kurulum ve sunucu yönetim komutlarını listeler.")
    async def yardim(self, interaction: discord.Interaction) -> None:
        cfg = self.db.get_guild_config(interaction.guild_id) if interaction.guild_id else None
        theme = (cfg or {}).get("brand_theme", "monolith_dark")
        embed = discord.Embed(
            title="🌻 Astra Bot — Komut Rehberi",
            description="İki aşamalı **Kurucu Onaylı Kurulum** ve **7/24 Serve** sistemi:",
            color=get_theme_color(theme),
        )
        embed.add_field(
            name="⚙️ Kurulum (Kurucu Onaylı)",
            value="`/kurulum` • `/kurulum-onizle` • `/kurulum-durum` • `/kurulum-geri-al` • `/astra-ayar` • `/panelleri-yenile`",
            inline=False,
        )
        embed.add_field(
            name="🌻 Topluluk Hizmetleri (Serve)",
            value="`/sunucu-bilgi` • `/profil` • `/duyuru` • `/anket` • `/tesekkur` • `/liderlik` • `/oneri` • `/oneri-durum` • `/cozuldu`",
            inline=False,
        )
        embed.add_field(
            name="🎛️ Üretici Araçları & Ses Kontrolü",
            value="`/ses kilitle|ac|ad|limit|devret` • `/etiket goster|ekle|sil|liste` • `/hatirlat` • `/hatirlatmalarim` • Sağ Tık: `📌 Yer İmine Ekle` • `⭐` Vitrin Kürasyonu",
            inline=False,
        )
        embed.add_field(
            name="🛡️ Moderasyon & Anti-Raid",
            value="`/mod uyar` • `/mod uyarilar` • `/mod temizle` • `/mod sustur` • `/mod at` • `/mod yasakla` • `/mod yavas-mod` • `/mod kilitle` • `/mod kilit-ac` • `/mod raid-kalkan`",
            inline=False,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ServeCog(bot))
