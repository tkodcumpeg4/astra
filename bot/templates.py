"""Parametric server blueprint generator supporting presets, security tiers, styles, and localization."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .config import DEFAULT_THEME, MONOLITH_THEMES

VALID_PRESETS = ("community", "tech_dev", "creative_gaming", "minimal")
VALID_LANGUAGES = ("tr", "en")
VALID_SECURITY_LEVELS = ("low", "medium", "high")
VALID_CHANNEL_STYLES = ("aesthetic", "clean", "plain")

PRESET_LABELS = {
    "community": {"tr": "Genel Topluluk", "en": "General Community"},
    "tech_dev": {"tr": "Yazılım, AI & Açık Kaynak", "en": "Tech, AI & Open Source"},
    "creative_gaming": {"tr": "Pixel Art, Tasarım & Oyun", "en": "Creative, Art & Gaming"},
    "minimal": {"tr": "Minimal Çekirdek Yapı", "en": "Minimal Core Layout"},
}

SECURITY_LABELS = {
    "low": {"tr": "Düşük (Açık Giriş)", "en": "Low (Open Join)"},
    "medium": {"tr": "Orta (Doğrulama + Guard)", "en": "Medium (Verify Gate + Guard)"},
    "high": {"tr": "Yüksek (Sıkı Kilit + Slowmode)", "en": "High (Strict Gate + Slowmode)"},
}


@dataclass
class SetupParams:
    """User-configurable parameters accepted by /kurulum and the interactive Setup Wizard."""

    preset: str = "community"
    language: str = "tr"
    security_level: str = "medium"
    channel_style: str = "aesthetic"
    brand_theme: str = DEFAULT_THEME
    community_name: str = "ASTRA COMMUNITY"
    welcome_message: str = ""
    enable_verification: bool = True
    enable_tickets: bool = True
    enable_reaction_roles: bool = True
    enable_welcome: bool = True
    enable_voice_generator: bool = True
    enable_logging: bool = True
    apply_branding: bool = True

    def normalized(self) -> SetupParams:
        """Return a validated copy clamping invalid choices to safe defaults."""
        preset = self.preset if self.preset in VALID_PRESETS else "community"
        language = self.language if self.language in VALID_LANGUAGES else "tr"
        security = self.security_level if self.security_level in VALID_SECURITY_LEVELS else "medium"
        style = self.channel_style if self.channel_style in VALID_CHANNEL_STYLES else "aesthetic"
        theme = self.brand_theme if self.brand_theme in MONOLITH_THEMES else DEFAULT_THEME
        name = (self.community_name or "ASTRA COMMUNITY").strip()[:64] or "ASTRA COMMUNITY"
        return SetupParams(
            preset=preset,
            language=language,
            security_level=security,
            channel_style=style,
            brand_theme=theme,
            community_name=name,
            welcome_message=(self.welcome_message or "").strip()[:500],
            enable_verification=bool(self.enable_verification),
            enable_tickets=bool(self.enable_tickets),
            enable_reaction_roles=bool(self.enable_reaction_roles),
            enable_welcome=bool(self.enable_welcome),
            enable_voice_generator=bool(self.enable_voice_generator),
            enable_logging=bool(self.enable_logging),
            apply_branding=bool(self.apply_branding),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SetupParams:
        if not data:
            return cls()
        allowed = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in allowed}
        return cls(**filtered).normalized()


@dataclass
class RoleSpec:
    slug: str
    name: str
    color_hex: int
    hoist: bool
    mentionable: bool
    tier: int
    permission_preset: str  # founder | admin | moderator | support | vip | self_role | member | unverified


@dataclass
class ChannelSpec:
    slug: str
    kind: str  # text | voice
    base_name_tr: str
    base_name_en: str
    emoji: str
    topic_tr: str
    topic_en: str
    policy: str  # public_readonly | verification_gate | member_chat | member_readonly | ticket_lobby | voice_creator | staff_only
    slowmode_med: int = 0
    slowmode_high: int = 0

    def formatted_name(self, language: str, style: str) -> str:
        base = self.base_name_tr if language == "tr" else self.base_name_en
        if self.kind == "voice":
            if style == "aesthetic":
                return f"⌈{self.emoji}⌋・{base}"
            if style == "clean":
                return f"{self.emoji} {base}"
            return base
        if style == "aesthetic":
            return f"⌈{self.emoji}⌉・{base}"
        if style == "clean":
            return f"{self.emoji}-{base}"
        return base

    def localized_topic(self, language: str) -> str:
        return self.topic_tr if language == "tr" else self.topic_en

    def slowmode_for(self, security_level: str) -> int:
        if self.kind != "text":
            return 0
        if security_level == "high":
            return self.slowmode_high
        if security_level == "medium":
            return self.slowmode_med
        return 0


@dataclass
class CategorySpec:
    slug: str
    name_tr: str
    name_en: str
    policy: str
    channels: list[ChannelSpec] = field(default_factory=list)

    def localized_name(self, language: str) -> str:
        return self.name_tr if language == "tr" else self.name_en


@dataclass
class ServerBlueprint:
    params: SetupParams
    roles: list[RoleSpec]
    categories: list[CategorySpec]

    @property
    def total_channels(self) -> int:
        return sum(len(cat.channels) for cat in self.categories)


def _build_roles(params: SetupParams) -> list[RoleSpec]:
    tr = params.language == "tr"
    roles: list[RoleSpec] = [
        RoleSpec("founder", "✦ Kurucu" if tr else "✦ Founder", 0xF8FAFC, True, True, 90, "founder"),
        RoleSpec("admin", "❖ Yönetici" if tr else "❖ Admin", 0xCBD5E1, True, True, 80, "admin"),
        RoleSpec("moderator", "◈ Moderatör" if tr else "◈ Moderator", 0x94A3B8, True, True, 70, "moderator"),
        RoleSpec("support", "◇ Destek Ekibi" if tr else "◇ Support Team", 0x64748B, True, True, 60, "support"),
        RoleSpec("vip", "★ Astra VIP", 0xE2E8F0, True, False, 50, "vip"),
    ]

    if params.enable_reaction_roles:
        if params.preset == "tech_dev":
            tracks = [
                ("track_dev", "💻 Yazılım & AI" if tr else "💻 Software & AI", 0x60A5FA),
                ("track_art", "🎨 Sistem & Tasarım" if tr else "🎨 Architecture & UI", 0x38BDF8),
                ("track_game", "🛠️ Açık Kaynak" if tr else "🛠️ Open Source", 0x34D399),
                ("track_news", "🔔 Sürüm & Duyurular" if tr else "🔔 Releases & News", 0xA78BFA),
            ]
        elif params.preset == "creative_gaming":
            tracks = [
                ("track_dev", "🎮 Oyuncu & LFG" if tr else "🎮 Gamer & LFG", 0x34D399),
                ("track_art", "👾 Pixel Art & Grafik" if tr else "👾 Pixel Art & Design", 0xF472B6),
                ("track_game", "🎵 Ses & Atmosfer" if tr else "🎵 Audio & Lore", 0x60A5FA),
                ("track_news", "🔔 Etkinlik Bildirimi" if tr else "🔔 Event Pings", 0xA78BFA),
            ]
        else:
            tracks = [
                ("track_dev", "💻 Geliştirici" if tr else "💻 Developer", 0x60A5FA),
                ("track_art", "🎨 Tasarım & Pixel Art" if tr else "🎨 Design & Pixel Art", 0xF472B6),
                ("track_game", "🎮 Oyun & Etkinlik" if tr else "🎮 Gaming & Events", 0x34D399),
                ("track_news", "🔔 Duyuru Takipçisi" if tr else "🔔 Announcements", 0xA78BFA),
            ]
        for idx, (slug, name, color) in enumerate(tracks):
            roles.append(RoleSpec(slug, name, color, False, False, 40 - idx, "self_role"))

    roles.append(RoleSpec("member", "🌻 Astra Üyesi" if tr else "🌻 Astra Member", 0x9CA3AF, True, False, 20, "member"))
    if params.enable_verification:
        roles.append(RoleSpec("unverified", "⏳ Kayıtsız" if tr else "⏳ Unverified", 0x475569, False, False, 10, "unverified"))
    return roles


def _specialty_category(params: SetupParams) -> CategorySpec | None:
    if params.preset == "tech_dev":
        return CategorySpec(
            slug="specialty",
            name_tr="═══ 🛠️ TEKNOLOJİ & PROJELER ═══",
            name_en="═══ 🛠️ TECH & PROJECTS ═══",
            policy="member_chat",
            channels=[
                ChannelSpec("dev_chat", "text", "yazilim-ve-ai", "software-and-ai", "💻", "Yazılım mimarisi, yapay zekâ ve teknik tartışmalar.", "Software engineering, AI, and architecture.", "member_chat", 0, 5),
                ChannelSpec("code_help", "text", "kod-yardim", "code-help", "🧩", "Hata ayıklama, PR inceleme ve teknik soru-cevap.", "Debugging, PR review, and Q&A.", "member_chat", 0, 3),
                ChannelSpec("showcase", "text", "proje-vitrini", "project-showcase", "🚀", "Astra üyelerinin geliştirdiği projeler ve demolar.", "Projects and demos built by Astra members.", "member_chat", 5, 15),
                ChannelSpec("resources", "text", "kaynak-kutuphanesi", "resource-library", "📚", "Makale, araç ve dokümantasyon paylaşım arşivi.", "Curated articles, tools, and documentation.", "member_chat", 0, 5),
            ],
        )
    if params.preset == "creative_gaming":
        return CategorySpec(
            slug="specialty",
            name_tr="═══ 🎨 KREATİF STÜDYO & OYUN ═══",
            name_en="═══ 🎨 CREATIVE STUDIO & GAMING ═══",
            policy="member_chat",
            channels=[
                ChannelSpec("art_studio", "text", "pixel-ve-tasarim", "pixel-and-design", "👾", "Pixel art, logo çalışmaları, tipografi ve UI paylaşımları.", "Pixel art, logos, typography, and UI drops.", "member_chat", 0, 5),
                ChannelSpec("showcase", "text", "vitrin", "showcase", "🖼️", "Topluluk üyelerinin eser ve ekran görüntüsü vitrini.", "Member artwork and screenshot showcase.", "member_chat", 5, 10),
                ChannelSpec("lfg_arena", "text", "takim-bul", "looking-for-group", "🎮", "Co-op, turnuva ve ekip arkadaşlığı buluşma noktası.", "Co-op, tournaments, and team finder.", "member_chat", 0, 5),
            ],
        )
    if params.preset == "community":
        return CategorySpec(
            slug="specialty",
            name_tr="═══ ✨ TOPLULUK KÖŞELERİ ═══",
            name_en="═══ ✨ COMMUNITY CORNERS ═══",
            policy="member_chat",
            channels=[
                ChannelSpec("media", "text", "medya-ve-galeri", "media-and-gallery", "🖼️", "Fotoğraf, çizim, Monolith Ink tasarımları ve medyalar.", "Photos, artwork, and visual shares.", "member_chat", 3, 10),
                ChannelSpec("showcase", "text", "uretim-vitrini", "creation-showcase", "🌻", "Topluluk projeleri ve üretim paylaşımları.", "Community creations and project showcases.", "member_chat", 5, 10),
                ChannelSpec("ideas", "text", "fikir-ve-oneri", "ideas-and-feedback", "💡", "Astra topluluğunu geliştirecek fikirlerini paylaş.", "Share ideas and feedback for Astra.", "member_chat", 5, 15),
            ],
        )
    return None


def build_server_blueprint(params: SetupParams) -> ServerBlueprint:
    """Compile all setup parameters into a concrete role, category, and channel blueprint."""
    p = params.normalized()
    roles = _build_roles(p)
    categories: list[CategorySpec] = []

    # 1. Onboarding / Entry Gate
    gate_policy = "verification_gate" if (p.enable_verification and p.security_level in ("medium", "high")) else "public_readonly"
    entry_channels: list[ChannelSpec] = []
    if p.enable_welcome:
        entry_channels.append(
            ChannelSpec("welcome", "text", "hos-geldiniz", "welcome", "👋", f"{p.community_name} sunucusuna giriş kapısı.", f"Welcome lobby for {p.community_name}.", gate_policy)
        )
    entry_channels.extend([
        ChannelSpec("rules", "text", "kurallar", "rules", "📜", f"{p.community_name} topluluk kuralları ve ilkeleri.", f"{p.community_name} community rules & guidelines.", gate_policy),
        ChannelSpec("announcements", "text", "duyurular", "announcements", "📢", "Resmi topluluk duyuruları ve güncellemeler.", "Official community announcements and updates.", "member_readonly"),
    ])
    if p.enable_verification:
        entry_channels.append(
            ChannelSpec("verify", "text", "dogrulama", "verification", "✅", "Topluluğa erişim için kuralları onayla.", "Confirm rules below to unlock full community access.", gate_policy)
        )
    if p.enable_reaction_roles:
        entry_channels.append(
            ChannelSpec("role_select", "text", "rol-secimi", "role-selection", "🎭", "İlgi alanı ve bildirim rollerini tek tıkla seç.", "Pick your interest and ping roles.", "member_readonly")
        )
    categories.append(
        CategorySpec("onboarding", "═══ 🌻 ASTRA GİRİŞ & BİLGİ ═══", "═══ 🌻 ASTRA ONBOARDING ═══", gate_policy, entry_channels)
    )

    # 2. Community Hub
    hub_channels = [
        ChannelSpec("general", "text", "genel-sohbet", "general-chat", "💬", f"{p.community_name} ana sohbet kanalı.", f"Main chat room for {p.community_name}.", "member_chat", 0, 5),
        ChannelSpec("bot_commands", "text", "komut-alani", "bot-commands", "🤖", "Bot komutları, anketler ve profil sorguları.", "Bot commands, polls, and profiles.", "member_chat", 0, 3),
    ]
    if p.preset != "minimal":
        hub_channels.append(
            ChannelSpec("off_topic", "text", "gundem-ve-serbest", "off-topic", "☕", "Günlük muhabbet, müzik ve serbest paylaşım.", "Casual conversation and off-topic chat.", "member_chat", 0, 5)
        )
    categories.append(
        CategorySpec("hub", "═══ 💬 TOPLULUK MEYDANI ═══", "═══ 💬 COMMUNITY HUB ═══", "member_chat", hub_channels)
    )

    # 3. Preset Specialty Category
    spec_cat = _specialty_category(p)
    if spec_cat is not None:
        categories.append(spec_cat)

    # 4. Support / Tickets
    if p.enable_tickets:
        categories.append(
            CategorySpec(
                slug="support",
                name_tr="═══ 🎫 DESTEK & BAŞVURU ═══",
                name_en="═══ 🎫 SUPPORT & TICKETS ═══",
                policy="ticket_lobby",
                channels=[
                    ChannelSpec("ticket_panel", "text", "destek-bilet", "support-ticket", "🎫", "Destek talebi, ekip başvurusu veya öneri için bilet aç.", "Open a private ticket for help, staff applications, or feedback.", "ticket_lobby")
                ],
            )
        )

    # 5. Voice & Temporary Rooms
    voice_channels = [
        ChannelSpec("voice_lounge", "voice", "Astra Meydanı", "Astra Lounge", "🔊", "", "", "member_chat"),
    ]
    if p.preset != "minimal":
        voice_channels.append(ChannelSpec("voice_focus", "voice", "Odak & Çalışma", "Focus & Co-Work", "🎧", "", "", "member_chat"))
    if p.enable_voice_generator:
        voice_channels.append(ChannelSpec("voice_creator", "voice", "➕ Özel Oda Oluştur", "➕ Create Temp Room", "➕", "", "", "voice_creator"))
    categories.append(
        CategorySpec("voice", "═══ 🎙️ SES & TOPLANTI ═══", "═══ 🎙️ VOICE LOUNGES ═══", "member_chat", voice_channels)
    )

    # 6. Staff & Audit Logs
    staff_channels = [
        ChannelSpec("staff_chat", "text", "yetkili-sohbet", "staff-chat", "🛡️", "Yalnızca kurucu, yönetici ve moderatör ekibi içindir.", "Private coordination channel for Astra staff.", "staff_only")
    ]
    if p.enable_logging:
        staff_channels.append(
            ChannelSpec("audit_log", "text", "denetim-log", "audit-logs", "📋", "Kurulum, doğrulama, ticket ve moderasyon kayıtları.", "Automated setup, verification, ticket, and mod audit trail.", "staff_only")
        )
    if p.enable_tickets:
        staff_channels.append(
            ChannelSpec("ticket_archive", "text", "ticket-arsivi", "ticket-archive", "🗂️", "Kapatılan destek biletlerinin transcript dökümleri.", "Closed ticket text transcripts.", "staff_only")
        )
    categories.append(
        CategorySpec("staff", "═══ 🛡️ YÖNETİM & LOGLAR ═══", "═══ 🛡️ STAFF & AUDIT ═══", "staff_only", staff_channels)
    )

    return ServerBlueprint(params=p, roles=roles, categories=categories)
