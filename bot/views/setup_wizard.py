"""Interactive Parametric Setup Wizard & Founder Consent Views."""

from __future__ import annotations

from typing import Any

import discord

from ..config import MONOLITH_THEMES, get_theme_color, is_founder
from ..provisioner import GuildProvisioner, format_blueprint_preview
from ..templates import PRESET_LABELS, SECURITY_LABELS, VALID_SECURITY_LEVELS, SetupParams, build_server_blueprint


class CommunityTextModal(discord.ui.Modal, title="Topluluk Adı & Karşılama Metni"):
    """Modal allowing founders to customize community name and welcome greeting."""

    community_name = discord.ui.TextInput(
        label="Topluluk / Sunucu Adı",
        placeholder="ASTRA COMMUNITY",
        max_length=64,
    )
    welcome_message = discord.ui.TextInput(
        label="Özel Karşılama Mesajı (Opsiyonel)",
        placeholder="Boş bırakılırsa dile ve şablona göre otomatik oluşturulur.",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=400,
    )

    def __init__(self, wizard: SetupWizardView) -> None:
        super().__init__()
        self.wizard = wizard
        self.community_name.default = wizard.params.community_name
        self.welcome_message.default = wizard.params.welcome_message

    async def on_submit(self, interaction: discord.Interaction) -> None:
        self.wizard.params.community_name = str(self.community_name.value).strip() or "ASTRA COMMUNITY"
        self.wizard.params.welcome_message = str(self.welcome_message.value or "").strip()
        self.wizard.params = self.wizard.params.normalized()
        await interaction.response.edit_message(embed=self.wizard.build_embed(), view=self.wizard)


def _toggle_style(enabled: bool) -> discord.ButtonStyle:
    return discord.ButtonStyle.success if enabled else discord.ButtonStyle.secondary


async def _run_provisioning_reply(
    interaction: discord.Interaction,
    provisioner: GuildProvisioner,
    params: SetupParams,
    db: Any,
    view: discord.ui.View,
    embed: discord.Embed,
) -> None:
    guild = interaction.guild
    if guild is None:
        return

    await interaction.response.defer(thinking=True)
    for item in view.children:
        if hasattr(item, "disabled"):
            item.disabled = True  # type: ignore[attr-defined]

    report = await provisioner.execute(guild, params, db, operator_id=interaction.user.id)
    summary = (
        f"✅ **{params.community_name}** sunucu kurulumu Kurucu ({interaction.user.mention}) izniyle tamamlandı!\n"
        f"- Roller: **+{report.roles_created}** yeni / **{report.roles_updated}** güncellendi\n"
        f"- Kategoriler: **+{report.categories_created}** yeni / **{report.categories_updated}** güncellendi\n"
        f"- Kanallar: **+{report.channels_created}** yeni / **{report.channels_updated}** güncellendi\n"
        f"- Paneller: **{report.panels_posted}** yerleştirildi • Marka İkonu: **{'Uygulandı' if report.branding_applied else 'Atlandı'}**"
    )
    if report.warnings:
        summary += "\n⚠️ Uyarılar: " + " | ".join(report.warnings[:3])

    await interaction.edit_original_response(embed=embed, view=view)
    await interaction.followup.send(summary)


class FounderConsentView(discord.ui.View):
    """Two-step approval card posted when a non-founder admin initiates /kurulum."""

    def __init__(
        self,
        params: SetupParams,
        db: Any,
        provisioner: GuildProvisioner,
        requested_by_id: int,
    ) -> None:
        super().__init__(timeout=600)
        self.params = params.normalized()
        self.db = db
        self.provisioner = provisioner
        self.requested_by_id = requested_by_id

    def build_embed(self, guild: discord.Guild | None) -> discord.Embed:
        owner_mention = f"<@{guild.owner_id}>" if guild and getattr(guild, "owner_id", None) else "Kurucu Üye"
        p = self.params
        bp = build_server_blueprint(p)
        embed = discord.Embed(
            title="🛡️ Kurucu Onayı Bekleniyor",
            description=(
                f"<@{self.requested_by_id}> sunucu kurulumu talep etti.\n"
                f"Güvenlik gereği kurulum işlemini yalnızca {owner_mention} veya yetkili Kurucu Üye onaylayabilir."
            ),
            color=get_theme_color(p.brand_theme),
        )
        embed.add_field(
            name="Talep Edilen Parametreler",
            value=(
                f"• Şablon: `{p.preset}` • Güvenlik: `{p.security_level}`\n"
                f"• Dil/Stil: `{p.language}` / `{p.channel_style}` • Tema: `{p.brand_theme}`\n"
                f"• Yapı: `{len(bp.roles)}` rol, `{len(bp.categories)}` kategori, `{bp.total_channels}` kanal"
            ),
            inline=False,
        )
        return embed

    @discord.ui.button(label="✅ Kurucu Onayı Ver & Kurulumu Başlat", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not is_founder(interaction.user.id, interaction.guild, self.db):
            await interaction.response.send_message(
                "⛔ Bu onayı yalnızca Sunucu Kurucusu veya `ASTRA_FOUNDER_IDS` listesi verebilir.",
                ephemeral=True,
            )
            return
        await _run_provisioning_reply(
            interaction,
            self.provisioner,
            self.params,
            self.db,
            self,
            self.build_embed(interaction.guild),
        )

    @discord.ui.button(label="🔍 Planı Önizle", style=discord.ButtonStyle.secondary)
    async def preview(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        bp = build_server_blueprint(self.params)
        await interaction.response.send_message(format_blueprint_preview(bp)[:1950], ephemeral=True)

    @discord.ui.button(label="❌ Reddet", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not is_founder(interaction.user.id, interaction.guild, self.db) and interaction.user.id != self.requested_by_id:
            await interaction.response.send_message("⛔ Yalnızca Kurucu Üye veya talep sahibi iptal edebilir.", ephemeral=True)
            return
        for item in self.children:
            if hasattr(item, "disabled"):
                item.disabled = True  # type: ignore[attr-defined]
        await interaction.response.edit_message(content=f"❌ Kurulum talebi <@{interaction.user.id}> tarafından iptal edildi.", view=self)


class SetupWizardView(discord.ui.View):
    """Interactive parameter picker and founder-guarded launcher for /kurulum."""

    def __init__(
        self,
        params: SetupParams,
        db: Any,
        provisioner: GuildProvisioner,
        requested_by_id: int,
    ) -> None:
        super().__init__(timeout=600)
        self.params = params.normalized()
        self.db = db
        self.provisioner = provisioner
        self.requested_by_id = requested_by_id
        self._sync_button_styles()

    def _sync_button_styles(self) -> None:
        self.btn_verify.style = _toggle_style(self.params.enable_verification)
        self.btn_tickets.style = _toggle_style(self.params.enable_tickets)
        self.btn_roles.style = _toggle_style(self.params.enable_reaction_roles)
        self.btn_voice.style = _toggle_style(self.params.enable_voice_generator)
        self.btn_brand.style = _toggle_style(self.params.apply_branding)
        sec_map = {"low": "Güvenlik: DÜŞÜK", "medium": "Güvenlik: ORTA", "high": "Güvenlik: YÜKSEK"}
        self.btn_security.label = sec_map.get(self.params.security_level, "Güvenlik: ORTA")

    def build_embed(self) -> discord.Embed:
        p = self.params
        lang = p.language
        bp = build_server_blueprint(p)
        theme_meta = MONOLITH_THEMES[p.brand_theme]
        embed = discord.Embed(
            title=f"⚙️ {p.community_name} — İnteraktif Kurulum Sihirbazı",
            description=(
                "Aşağıdaki menülerden sunucu parametrelerini belirleyin, **Planı Önizle** ile kontrol edin "
                "ve **Kurucu Üye** onayıyla kurulumu başlatın."
            ),
            color=get_theme_color(p.brand_theme),
        )
        embed.add_field(name="1️⃣ Şablon", value=f"`{p.preset}` ({PRESET_LABELS[p.preset][lang]})", inline=True)
        embed.add_field(name="2️⃣ Güvenlik", value=f"`{p.security_level}` ({SECURITY_LABELS[p.security_level][lang]})", inline=True)
        embed.add_field(name="3️⃣ Dil & Stil", value=f"`{p.language.upper()}` / `{p.channel_style}`", inline=True)
        embed.add_field(name="4️⃣ Marka Teması", value=f"`{p.brand_theme}` ({theme_meta['label']})", inline=True)
        embed.add_field(
            name="📦 Oluşturulacak Yapı",
            value=f"`{len(bp.roles)}` Rol • `{len(bp.categories)}` Kategori • `{bp.total_channels}` Kanal",
            inline=True,
        )
        mod_flags = [
            f"{'✅' if p.enable_verification else '⬜'} Doğrulama",
            f"{'✅' if p.enable_tickets else '⬜'} Ticket",
            f"{'✅' if p.enable_reaction_roles else '⬜'} Rol Seçimi",
            f"{'✅' if p.enable_voice_generator else '⬜'} Özel Ses",
            f"{'✅' if p.apply_branding else '⬜'} Logo",
        ]
        embed.add_field(name="🎛️ Modüller", value=" • ".join(mod_flags), inline=False)
        embed.set_footer(text=f"İsteyen: ID {self.requested_by_id} • Yalnızca Kurucu Üye kurulumu başlatabilir.")
        return embed

    async def _require_control(self, interaction: discord.Interaction) -> bool:
        uid = interaction.user.id
        if uid == self.requested_by_id or is_founder(uid, interaction.guild, self.db):
            return True
        await interaction.response.send_message(
            "⛔ Bu sihirbazı yalnızca komutu açan yetkili veya Kurucu Üye düzenleyebilir.",
            ephemeral=True,
        )
        return False

    # Row 0: Preset select
    @discord.ui.select(
        row=0,
        placeholder="1. Şablon Seçin (Topluluk / Yazılım / Oyun / Minimal)",
        options=[
            discord.SelectOption(label="Genel Topluluk (community)", value="community", emoji="🌻"),
            discord.SelectOption(label="Yazılım, AI & Açık Kaynak (tech_dev)", value="tech_dev", emoji="💻"),
            discord.SelectOption(label="Pixel Art, Tasarım & Oyun (creative_gaming)", value="creative_gaming", emoji="👾"),
            discord.SelectOption(label="Minimal Çekirdek Yapı (minimal)", value="minimal", emoji="🧱"),
        ],
    )
    async def select_preset(self, interaction: discord.Interaction, select: discord.ui.Select) -> None:
        if not await self._require_control(interaction):
            return
        self.params.preset = select.values[0]
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    # Row 1: Monolith Ink Theme select
    @discord.ui.select(
        row=1,
        placeholder="2. Astra Monolith Ink Marka Teması",
        options=[
            discord.SelectOption(label="Monolith Ink Dark (Obsidyen & Gümüş)", value="monolith_dark", emoji="🌑"),
            discord.SelectOption(label="OLED Pure Black (Saf Siyah)", value="pure_black", emoji="⬛"),
            discord.SelectOption(label="Pure White Ink (Saf Beyaz)", value="monolith_white", emoji="⬜"),
            discord.SelectOption(label="Technical Paper (Teknik Kâğıt)", value="paper_light", emoji="📄"),
            discord.SelectOption(label="Transparent Ink (Arduvaz / Şeffaf)", value="monolith_transparent", emoji="💠"),
        ],
    )
    async def select_theme(self, interaction: discord.Interaction, select: discord.ui.Select) -> None:
        if not await self._require_control(interaction):
            return
        self.params.brand_theme = select.values[0]
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    # Row 2: Language & Channel style select
    @discord.ui.select(
        row=2,
        placeholder="3. Dil & Kanal İsimlendirme Stili",
        options=[
            discord.SelectOption(label="Türkçe • Estetik (⌈📜⌉・kurallar)", value="tr:aesthetic", emoji="🇹🇷"),
            discord.SelectOption(label="Türkçe • Temiz Emoji (📜-kurallar)", value="tr:clean", emoji="🇹🇷"),
            discord.SelectOption(label="Türkçe • Düz Sade (kurallar)", value="tr:plain", emoji="🇹🇷"),
            discord.SelectOption(label="English • Aesthetic (⌈📜⌉・rules)", value="en:aesthetic", emoji="🇬🇧"),
            discord.SelectOption(label="English • Clean Emoji (📜-rules)", value="en:clean", emoji="🇬🇧"),
        ],
    )
    async def select_lang_style(self, interaction: discord.Interaction, select: discord.ui.Select) -> None:
        if not await self._require_control(interaction):
            return
        lang, style = select.values[0].split(":", 1)
        self.params.language = lang
        self.params.channel_style = style
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    # Row 3: 5 Module Toggles
    @discord.ui.button(row=3, label="Doğrulama", style=discord.ButtonStyle.success)
    async def btn_verify(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        self.params.enable_verification = not self.params.enable_verification
        self._sync_button_styles()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(row=3, label="Ticket", style=discord.ButtonStyle.success)
    async def btn_tickets(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        self.params.enable_tickets = not self.params.enable_tickets
        self._sync_button_styles()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(row=3, label="Rol Seçimi", style=discord.ButtonStyle.success)
    async def btn_roles(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        self.params.enable_reaction_roles = not self.params.enable_reaction_roles
        self._sync_button_styles()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(row=3, label="Özel Ses", style=discord.ButtonStyle.success)
    async def btn_voice(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        self.params.enable_voice_generator = not self.params.enable_voice_generator
        self._sync_button_styles()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(row=3, label="Logo Uygula", style=discord.ButtonStyle.success)
    async def btn_brand(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        self.params.apply_branding = not self.params.apply_branding
        self._sync_button_styles()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    # Row 4: Security cycler + Customize + Preview + Launch
    @discord.ui.button(row=4, label="Güvenlik: ORTA", style=discord.ButtonStyle.secondary)
    async def btn_security(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        idx = VALID_SECURITY_LEVELS.index(self.params.security_level)
        self.params.security_level = VALID_SECURITY_LEVELS[(idx + 1) % len(VALID_SECURITY_LEVELS)]
        self._sync_button_styles()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(row=4, label="✏️ Özelleştir", style=discord.ButtonStyle.secondary)
    async def btn_customize(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        await interaction.response.send_modal(CommunityTextModal(self))

    @discord.ui.button(row=4, label="🔍 Planı Önizle", style=discord.ButtonStyle.primary)
    async def btn_preview(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_control(interaction):
            return
        bp = build_server_blueprint(self.params)
        await interaction.response.send_message(format_blueprint_preview(bp)[:1950], ephemeral=True)

    @discord.ui.button(row=4, label="🚀 Kurulumu Başlat (Kurucu)", style=discord.ButtonStyle.danger)
    async def btn_launch(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        if guild is None:
            return
        if not is_founder(interaction.user.id, guild, self.db):
            owner_ping = f"<@{guild.owner_id}>" if getattr(guild, "owner_id", None) else "Sunucu Kurucusu"
            await interaction.response.send_message(
                f"⛔ **Kurucu İzni Gerekli!** Kurulumu yalnızca {owner_ping} veya `.env` içindeki `ASTRA_FOUNDER_IDS` onaylayabilir.",
                ephemeral=False,
            )
            return
        await _run_provisioning_reply(interaction, self.provisioner, self.params, self.db, self, self.build_embed())
