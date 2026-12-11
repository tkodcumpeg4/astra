"""Slash commands for founder-consented setup, dry-run previews, status, config updates, and rollback."""

from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from ..config import MONOLITH_THEMES, get_theme_color, is_founder
from ..provisioner import GuildProvisioner, format_blueprint_preview
from ..templates import (
    VALID_CHANNEL_STYLES,
    VALID_LANGUAGES,
    VALID_PRESETS,
    VALID_SECURITY_LEVELS,
    SetupParams,
    build_server_blueprint,
)
from ..views.setup_wizard import FounderConsentView, SetupWizardView


def _choices(values: tuple[str, ...] | list[str]) -> list[app_commands.Choice[str]]:
    return [app_commands.Choice(name=v, value=v) for v in values]


class SetupCog(commands.Cog):
    """Founder-gated guild provisioning commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.provisioner = getattr(bot, "provisioner", GuildProvisioner())

    @property
    def db(self):
        return self.bot.db  # type: ignore[attr-defined]

    def _params_from_args(
        self,
        guild_name: str,
        sablon: str,
        dil: str,
        guvenlik: str,
        kanal_stili: str,
        tema: str,
        topluluk_adi: Optional[str],
        dogrulama: bool,
        ticket: bool,
        rol_secimi: bool,
        ozel_ses: bool,
        logo_uygula: bool,
    ) -> SetupParams:
        return SetupParams(
            preset=sablon,
            language=dil,
            security_level=guvenlik,
            channel_style=kanal_stili,
            brand_theme=tema,
            community_name=topluluk_adi or guild_name or "ASTRA COMMUNITY",
            enable_verification=dogrulama,
            enable_tickets=ticket,
            enable_reaction_roles=rol_secimi,
            enable_welcome=True,
            enable_voice_generator=ozel_ses,
            enable_logging=True,
            apply_branding=logo_uygula,
        ).normalized()

    @app_commands.command(name="kurulum", description="Kurucu izni ve parametrelerle Astra sunucu kurulumunu başlatır.")
    @app_commands.describe(
        sablon="Sunucu şablon tipi",
        dil="Kanal ve sistem mesajı dili",
        guvenlik="Doğrulama, slowmode ve Auto-Mod seviyesi",
        kanal_stili="Kanal isimlendirme estetiği",
        tema="Astra Monolith Ink görsel teması",
        topluluk_adi="Özel sunucu/topluluk başlığı",
        dogrulama="Üye doğrulama kapısı açılsın mı?",
        ticket="Destek / başvuru bilet sistemi kurulsun mu?",
        rol_secimi="Self-service rol seçim paneli kurulsun mu?",
        ozel_ses="Otomatik geçici ses odası oluşturucu kurulsun mu?",
        logo_uygula="Seçilen Monolith Ink piksel logosunu sunucu ikonu yap",
        hemen_uygula="Kurucuysa sihirbaz açmadan doğrudan kurulumu uygula",
    )
    @app_commands.choices(
        sablon=_choices(VALID_PRESETS),
        dil=_choices(VALID_LANGUAGES),
        guvenlik=_choices(VALID_SECURITY_LEVELS),
        kanal_stili=_choices(VALID_CHANNEL_STYLES),
        tema=_choices(list(MONOLITH_THEMES.keys())),
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def kurulum(
        self,
        interaction: discord.Interaction,
        sablon: str = "community",
        dil: str = "tr",
        guvenlik: str = "medium",
        kanal_stili: str = "aesthetic",
        tema: str = "monolith_dark",
        topluluk_adi: Optional[str] = None,
        dogrulama: bool = True,
        ticket: bool = True,
        rol_secimi: bool = True,
        ozel_ses: bool = True,
        logo_uygula: bool = True,
        hemen_uygula: bool = False,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Bu komut yalnızca bir sunucu içinde kullanılabilir.", ephemeral=True)
            return

        params = self._params_from_args(
            guild.name,
            sablon,
            dil,
            guvenlik,
            kanal_stili,
            tema,
            topluluk_adi,
            dogrulama,
            ticket,
            rol_secimi,
            ozel_ses,
            logo_uygula,
        )

        # Non-founder administrators trigger a Founder Approval card that pings the server owner.
        if not is_founder(interaction.user.id, guild, self.db):
            consent_view = FounderConsentView(params, self.db, self.provisioner, requested_by_id=interaction.user.id)
            owner_ping = f"<@{guild.owner_id}>" if getattr(guild, "owner_id", None) else ""
            await interaction.response.send_message(
                content=f"{owner_ping} — Kurulum onayı bekleniyor:".strip(),
                embed=consent_view.build_embed(guild),
                view=consent_view,
            )
            return

        if hemen_uygula:
            await interaction.response.defer(thinking=True)
            report = await self.provisioner.execute(guild, params, self.db, operator_id=interaction.user.id)
            msg = (
                f"✅ **{params.community_name}** kurulumu tamamlandı!\n"
                f"Roller: +{report.roles_created}/~{report.roles_updated} • "
                f"Kategoriler: +{report.categories_created}/~{report.categories_updated} • "
                f"Kanallar: +{report.channels_created}/~{report.channels_updated} • "
                f"Paneller: {report.panels_posted}"
            )
            if report.warnings:
                msg += "\n⚠️ Uyarılar: " + " | ".join(report.warnings[:3])
            await interaction.followup.send(msg)
            return

        wizard = SetupWizardView(params, self.db, self.provisioner, requested_by_id=interaction.user.id)
        await interaction.response.send_message(embed=wizard.build_embed(), view=wizard)

    @app_commands.command(name="kurulum-onizle", description="Sunucuda değişiklik yapmadan kurulacak yapıyı önizler.")
    @app_commands.choices(
        sablon=_choices(VALID_PRESETS),
        dil=_choices(VALID_LANGUAGES),
        guvenlik=_choices(VALID_SECURITY_LEVELS),
        kanal_stili=_choices(VALID_CHANNEL_STYLES),
        tema=_choices(list(MONOLITH_THEMES.keys())),
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    async def kurulum_onizle(
        self,
        interaction: discord.Interaction,
        sablon: str = "community",
        dil: str = "tr",
        guvenlik: str = "medium",
        kanal_stili: str = "aesthetic",
        tema: str = "monolith_dark",
        topluluk_adi: Optional[str] = None,
        dogrulama: bool = True,
        ticket: bool = True,
        rol_secimi: bool = True,
        ozel_ses: bool = True,
    ) -> None:
        guild_name = interaction.guild.name if interaction.guild else "ASTRA COMMUNITY"
        params = self._params_from_args(
            guild_name, sablon, dil, guvenlik, kanal_stili, tema, topluluk_adi, dogrulama, ticket, rol_secimi, ozel_ses, True
        )
        preview = format_blueprint_preview(build_server_blueprint(params))
        await interaction.response.send_message(preview[:1980], ephemeral=True)

    @app_commands.command(name="kurulum-durum", description="Sunucudaki mevcut Astra kurulum ve Serve modüllerini raporlar.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def kurulum_durum(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        cfg = self.db.get_guild_config(guild.id)
        if not cfg:
            await interaction.response.send_message(
                "ℹ️ Bu sunucuda henüz Astra kurulumu yapılmamış. Başlatmak için Kurucu izniyle `/kurulum` çalıştırın.",
                ephemeral=True,
            )
            return

        entities = self.db.get_all_provisioned_entities(guild.id)
        counts: dict[str, int] = {}
        for row in entities:
            counts[row["entity_type"]] = counts.get(row["entity_type"], 0) + 1

        embed = discord.Embed(
            title=f"📊 {cfg['community_name']} — Kurulum & Hizmet Durumu",
            color=get_theme_color(cfg["brand_theme"]),
        )
        embed.add_field(name="Şablon / Dil", value=f"`{cfg['preset']}` / `{cfg['language']}`", inline=True)
        embed.add_field(name="Güvenlik / Stil", value=f"`{cfg['security_level']}` / `{cfg['channel_style']}`", inline=True)
        embed.add_field(name="Marka Teması", value=f"`{cfg['brand_theme']}`", inline=True)
        embed.add_field(
            name="Yönetilen Varlıklar",
            value=(
                f"Roller: `{counts.get('role', 0)}` • "
                f"Kategoriler: `{counts.get('category', 0)}` • "
                f"Kanallar: `{counts.get('channel', 0)}` • "
                f"Paneller: `{counts.get('message', 0)}`"
            ),
            inline=False,
        )
        flags = [
            ("Doğrulama", cfg["enable_verification"]),
            ("Ticket", cfg["enable_tickets"]),
            ("Rol Seçimi", cfg["enable_reaction_roles"]),
            ("Karşılama", cfg["enable_welcome"]),
            ("Özel Ses", cfg["enable_voice_generator"]),
            ("Denetim Logu", cfg["enable_logging"]),
        ]
        embed.add_field(
            name="Aktif Serve Modülleri",
            value=" • ".join(f"{'✅' if v else '⛔'} {k}" for k, v in flags),
            inline=False,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="kurulum-geri-al", description="Kurucu onayıyla botun kurduğu rol, kategori ve kanalları kaldırır.")
    @app_commands.describe(onay="Geri alma işlemini onaylamak için True seçin.")
    async def kurulum_geri_al(self, interaction: discord.Interaction, onay: bool = False) -> None:
        guild = interaction.guild
        if guild is None:
            return
        if not is_founder(interaction.user.id, guild, self.db):
            await interaction.response.send_message("⛔ Geri alma işlemini yalnızca Kurucu Üye çalıştırabilir.", ephemeral=True)
            return
        if not onay:
            await interaction.response.send_message(
                "⚠️ Bu işlem botun oluşturduğu kanalları, kategorileri ve rolleri siler. Onaylamak için `/kurulum-geri-al onay:True` çalıştırın.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True, ephemeral=True)
        res = await self.provisioner.rollback(guild, self.db, operator_id=interaction.user.id)
        await interaction.followup.send(
            f"🧹 Geri alma tamamlandı: `{res['channels_deleted']}` kanal, "
            f"`{res['categories_deleted']}` kategori, `{res['roles_deleted']}` rol kaldırıldı.",
            ephemeral=True,
        )

    @app_commands.command(name="astra-ayar", description="Kurulum sonrası güvenlik, tema, karşılama veya modül ayarlarını canlı günceller.")
    @app_commands.choices(
        guvenlik=_choices(VALID_SECURITY_LEVELS),
        tema=_choices(list(MONOLITH_THEMES.keys())),
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def astra_ayar(
        self,
        interaction: discord.Interaction,
        guvenlik: Optional[str] = None,
        tema: Optional[str] = None,
        karsilama_mesaji: Optional[str] = None,
        ozel_ses: Optional[bool] = None,
        loglama: Optional[bool] = None,
        yildiz_esigi: Optional[app_commands.Range[int, 1, 25]] = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        if not is_founder(interaction.user.id, guild, self.db):
            await interaction.response.send_message("⛔ Canlı kurulum ayarlarını yalnızca Kurucu Üye değiştirebilir.", ephemeral=True)
            return

        cfg = self.db.get_guild_config(guild.id) or {}
        if guvenlik is not None:
            cfg["security_level"] = guvenlik
        if tema is not None:
            cfg["brand_theme"] = tema
        if karsilama_mesaji is not None:
            cfg["welcome_message"] = karsilama_mesaji
        if ozel_ses is not None:
            cfg["enable_voice_generator"] = int(ozel_ses)
        if loglama is not None:
            cfg["enable_logging"] = int(loglama)
        if yildiz_esigi is not None:
            cfg["starboard_threshold"] = int(yildiz_esigi)

        updated = self.db.upsert_guild_config(guild.id, cfg, founder_id=interaction.user.id, mark_completed=False)
        await interaction.response.send_message(
            f"✅ Canlı ayarlar güncellendi: Güvenlik=`{updated['security_level']}`, Tema=`{updated['brand_theme']}`, "
            f"Özel Ses=`{bool(updated['enable_voice_generator'])}`, Loglama=`{bool(updated['enable_logging'])}`, "
            f"Vitrin Yıldız Eşiği=`⭐ {updated['starboard_threshold']}`",
            ephemeral=True,
        )

    @app_commands.command(name="panelleri-yenile", description="Doğrulama, rol seçimi ve destek panellerini yeniden yerleştirir.")
    @app_commands.checks.has_permissions(administrator=True)
    async def panelleri_yenile(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        cfg = self.db.get_guild_config(guild.id)
        if not cfg:
            await interaction.response.send_message("Önce `/kurulum` ile sunucuyu yapılandırın.", ephemeral=True)
            return

        await interaction.response.defer(thinking=True, ephemeral=True)
        params = SetupParams.from_dict(cfg)
        channels_by_slug = {}
        for row in self.db.get_all_provisioned_entities(guild.id):
            if row["entity_type"] == "channel":
                ch = guild.get_channel(row["discord_id"])
                if ch is not None:
                    channels_by_slug[row["slug"]] = ch

        from ..provisioner import ProvisionReport

        report = ProvisionReport(guild_id=guild.id)
        await self.provisioner._deploy_panels(guild, params, channels_by_slug, self.db, report)
        await interaction.followup.send(f"🔄 `{report.panels_posted}` etkileşim paneli güncellendi.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SetupCog(bot))
