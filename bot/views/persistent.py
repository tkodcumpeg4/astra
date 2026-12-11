"""Persistent Discord UI views (timeout=None) registered across bot restarts."""

from __future__ import annotations

import io
import time
from typing import Any

import discord

from ..config import get_theme_color, is_founder


def _get_db(interaction: discord.Interaction, explicit_db: Any = None) -> Any:
    if explicit_db is not None:
        return explicit_db
    return getattr(interaction.client, "db", None)


def _get_theme(db: Any, guild_id: int) -> str:
    if db is None:
        return "monolith_dark"
    cfg = db.get_guild_config(guild_id)
    return (cfg or {}).get("brand_theme", "monolith_dark")


def _get_lang(db: Any, guild_id: int) -> str:
    if db is None:
        return "tr"
    cfg = db.get_guild_config(guild_id)
    return (cfg or {}).get("language", "tr")


async def _send_audit_log(guild: discord.Guild, db: Any, embed: discord.Embed) -> None:
    if db is None:
        return
    cfg = db.get_guild_config(guild.id) or {}
    if not cfg.get("enable_logging", 1):
        return
    log_id = db.get_provisioned_id(guild.id, "channel", "audit_log")
    if not log_id:
        return
    ch = guild.get_channel(log_id)
    if ch is not None and hasattr(ch, "send"):
        try:
            await ch.send(embed=embed)
        except discord.HTTPException:
            pass


def _is_staff_member(member: discord.Member, guild: discord.Guild, db: Any) -> bool:
    if member.guild_permissions.administrator or is_founder(member.id, guild, db):
        return True
    if db is not None:
        for slug in ("founder", "admin", "moderator", "support"):
            rid = db.get_provisioned_id(guild.id, "role", slug)
            if rid and any(r.id == rid for r in member.roles):
                return True
    return False


# ----------------------------------------------------------------------
# 1. Verification Gate View
# ----------------------------------------------------------------------


class VerificationView(discord.ui.View):
    """Persistent verification button that promotes Unverified users to Astra Member."""

    def __init__(self, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(
        label="✅ Kuralları Okudum & Katıl",
        style=discord.ButtonStyle.success,
        custom_id="astra:verify:confirm",
    )
    async def verify_confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, (discord.Member, object)) or not hasattr(member, "roles"):
            await interaction.response.send_message("Bu işlem yalnızca sunucu içinde kullanılabilir.", ephemeral=True)
            return

        db = _get_db(interaction, self.db)
        lang = _get_lang(db, guild.id)
        member_role_id = db.get_provisioned_id(guild.id, "role", "member") if db else None
        unverified_role_id = db.get_provisioned_id(guild.id, "role", "unverified") if db else None

        member_role = guild.get_role(member_role_id) if member_role_id else None
        if member_role is None:
            member_role = discord.utils.find(
                lambda r: "Astra Üyesi" in r.name or "Astra Member" in r.name,
                guild.roles,
            )

        if member_role is None:
            msg = (
                "Üye rolü bulunamadı. Kurucunun `/kurulum` veya `/panelleri-yenile` çalıştırması gerekiyor."
                if lang == "tr"
                else "Member role not found. Please ask the founder to run `/kurulum`."
            )
            await interaction.response.send_message(msg, ephemeral=True)
            return

        unverified_role = guild.get_role(unverified_role_id) if unverified_role_id else None
        try:
            if member_role not in member.roles:
                await member.add_roles(member_role, reason="Astra doğrulama kapısı tamamlandı")
            if unverified_role is not None and unverified_role in member.roles:
                await member.remove_roles(unverified_role, reason="Doğrulama tamamlandı")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Bot rolü üye rolünün üstünde değil; lütfen rol hiyerarşisini kontrol edin.",
                ephemeral=True,
            )
            return

        theme = _get_theme(db, guild.id)
        ok_msg = (
            f"🌻 Hoş geldin **{member.display_name}**! Doğrulaman tamamlandı ve {member_role.mention} rolün tanımlandı."
            if lang == "tr"
            else f"🌻 Welcome **{member.display_name}**! Verification complete — granted {member_role.mention}."
        )
        await interaction.response.send_message(ok_msg, ephemeral=True)

        log_embed = discord.Embed(
            title="✅ Üye Doğrulandı" if lang == "tr" else "✅ Member Verified",
            description=f"{member.mention} (`{member.id}`) doğrulama kapısından geçti.",
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        )
        await _send_audit_log(guild, db, log_embed)

    @discord.ui.button(
        label="📜 Kuralları Özeti",
        style=discord.ButtonStyle.secondary,
        custom_id="astra:verify:info",
    )
    async def verify_info(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        db = _get_db(interaction, self.db)
        lang = _get_lang(db, guild.id) if guild else "tr"
        theme = _get_theme(db, guild.id) if guild else "monolith_dark"
        embed = discord.Embed(
            title="📜 Astra Topluluk İlkeleri" if lang == "tr" else "📜 Astra Community Principles",
            description=(
                "1. Saygı ve yapıcı iletişim esastır.\n"
                "2. İzinsiz reklam, davet linki ve spam yasaktır.\n"
                "3. Kanalları amacına uygun kullanın ve Discord ToS'a uyun."
                if lang == "tr"
                else "1. Respectful & constructive communication.\n"
                "2. No unsolicited ads, invite links, or spam.\n"
                "3. Keep channels on-topic and follow Discord ToS."
            ),
            color=get_theme_color(theme),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


# ----------------------------------------------------------------------
# 2. Self-Service Role Selection View
# ----------------------------------------------------------------------


class RoleSelectionView(discord.ui.View):
    """Persistent toggle buttons for community interest & announcement roles."""

    ROLE_SLUGS = ("track_dev", "track_art", "track_game", "track_news")

    def __init__(self, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db

    async def _toggle_role(self, interaction: discord.Interaction, slug: str, fallback_label: str) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not hasattr(member, "roles"):
            await interaction.response.send_message("Bu buton yalnızca sunucuda çalışır.", ephemeral=True)
            return

        db = _get_db(interaction, self.db)
        lang = _get_lang(db, guild.id)
        role_id = db.get_provisioned_id(guild.id, "role", slug) if db else None
        role = guild.get_role(role_id) if role_id else None
        if role is None:
            await interaction.response.send_message(
                f"⚠️ `{fallback_label}` rolü sunucuda bulunamadı.",
                ephemeral=True,
            )
            return

        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Astra self-role seçimi (kaldırıldı)")
                text = (
                    f"➖ {role.mention} rolü profilinden kaldırıldı."
                    if lang == "tr"
                    else f"➖ Removed {role.mention}."
                )
            else:
                await member.add_roles(role, reason="Astra self-role seçimi (eklendi)")
                text = (
                    f"➕ {role.mention} rolü profiline eklendi."
                    if lang == "tr"
                    else f"➕ Added {role.mention}."
                )
        except discord.Forbidden:
            text = "❌ Bot rolü bu rolü yönetemiyor (hiyerarşiyi yukarı taşıyın)."

        await interaction.response.send_message(text, ephemeral=True)

    @discord.ui.button(label="💻 Geliştirici / AI", style=discord.ButtonStyle.primary, custom_id="astra:role:track_dev")
    async def role_dev(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._toggle_role(interaction, "track_dev", "Geliştirici")

    @discord.ui.button(label="🎨 Tasarım & Pixel Art", style=discord.ButtonStyle.primary, custom_id="astra:role:track_art")
    async def role_art(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._toggle_role(interaction, "track_art", "Tasarım")

    @discord.ui.button(label="🎮 Oyun & Etkinlik", style=discord.ButtonStyle.secondary, custom_id="astra:role:track_game")
    async def role_game(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._toggle_role(interaction, "track_game", "Oyun")

    @discord.ui.button(label="🔔 Duyuru Takipçisi", style=discord.ButtonStyle.secondary, custom_id="astra:role:track_news")
    async def role_news(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._toggle_role(interaction, "track_news", "Duyuru")


# ----------------------------------------------------------------------
# 3. Ticket System (Modal + Launcher + Ticket Controls)
# ----------------------------------------------------------------------


class TicketCreateModal(discord.ui.Modal):
    """Modal collecting ticket subject and context before creating a private channel."""

    subject = discord.ui.TextInput(
        label="Konu Başlığı",
        placeholder="Örn: Doğrulama sorunu veya proje başvurusu",
        min_length=3,
        max_length=80,
    )
    details = discord.ui.TextInput(
        label="Detaylı Açıklama",
        placeholder="Ekibimizin hızlıca yardımcı olabilmesi için detayları yazın...",
        style=discord.TextStyle.paragraph,
        required=True,
        min_length=5,
        max_length=800,
    )

    def __init__(self, category_key: str, category_label: str, db: Any = None) -> None:
        super().__init__(title=f"Astra Bilet — {category_label}"[:45])
        self.category_key = category_key
        self.category_label = category_label
        self.db = db

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await create_ticket_channel(
            interaction=interaction,
            category_key=self.category_key,
            subject=str(self.subject.value).strip(),
            description=str(self.details.value).strip(),
            db=_get_db(interaction, self.db),
        )


async def create_ticket_channel(
    interaction: discord.Interaction,
    category_key: str,
    subject: str,
    description: str,
    db: Any,
) -> discord.TextChannel | None:
    """Create a private ticket channel and record it in SQLite."""
    guild = interaction.guild
    user = interaction.user
    if guild is None:
        await interaction.response.send_message("Bu işlem yalnızca sunucu içinde kullanılabilir.", ephemeral=True)
        return None

    lang = _get_lang(db, guild.id)
    theme = _get_theme(db, guild.id)

    if db is not None:
        existing = db.get_open_ticket_for_user(guild.id, user.id)
        if existing:
            ch = guild.get_channel(existing["channel_id"])
            if ch is not None:
                msg = (
                    f"⚠️ Zaten açık bir biletin bulunuyor: {ch.mention}"
                    if lang == "tr"
                    else f"⚠️ You already have an open ticket: {ch.mention}"
                )
                await interaction.response.send_message(msg, ephemeral=True)
                return None

    overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
    }
    if guild.me is not None:
        overwrites[guild.me] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_channels=True,
            read_message_history=True,
        )

    if db is not None:
        for slug in ("founder", "admin", "moderator", "support"):
            rid = db.get_provisioned_id(guild.id, "role", slug)
            role = guild.get_role(rid) if rid else None
            if role is not None:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    manage_messages=True,
                )

    support_cat_id = db.get_provisioned_id(guild.id, "category", "support") if db else None
    support_cat = guild.get_channel(support_cat_id) if support_cat_id else None
    safe_name = "".join(c for c in user.name.lower() if c.isalnum())[:12] or str(user.id)[-4:]
    ch_name = f"ticket-{category_key}-{safe_name}"

    try:
        ticket_channel = await guild.create_text_channel(
            name=ch_name,
            category=support_cat if isinstance(support_cat, discord.CategoryChannel) else None,
            overwrites=overwrites,
            topic=f"Astra Ticket | Sahip: {user} ({user.id}) | Kategori: {category_key}",
            reason=f"Astra Destek Bileti: {user}",
        )
    except discord.Forbidden:
        await interaction.response.send_message("❌ Bilet kanalı oluşturmak için `Kanalları Yönet` izni gerekli.", ephemeral=True)
        return None

    ticket_id = 0
    if db is not None:
        ticket_id = db.create_ticket(
            guild_id=guild.id,
            channel_id=ticket_channel.id,
            user_id=user.id,
            category=category_key,
            subject=subject,
            description=description,
        )

    embed = discord.Embed(
        title=f"🎫 Bilet #{ticket_id or 'YENİ'} — {subject}",
        description=description or "-",
        color=get_theme_color(theme),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="Açan Üye" if lang == "tr" else "Opened By", value=f"{user.mention} (`{user.id}`)", inline=True)
    embed.add_field(name="Kategori" if lang == "tr" else "Category", value=f"`{category_key}`", inline=True)
    embed.add_field(name="Durum" if lang == "tr" else "Status", value="🟢 Açık" if lang == "tr" else "🟢 Open", inline=True)

    await ticket_channel.send(content=user.mention, embed=embed, view=TicketControlView(db=db))

    ok_msg = (
        f"✅ Destek biletin oluşturuldu: {ticket_channel.mention}"
        if lang == "tr"
        else f"✅ Your ticket has been created: {ticket_channel.mention}"
    )
    await interaction.response.send_message(ok_msg, ephemeral=True)
    await _send_audit_log(
        guild,
        db,
        discord.Embed(
            title=f"🎫 Yeni Bilet Açıldı (#{ticket_id})",
            description=f"{user.mention} -> {ticket_channel.mention}\n**Konu:** {subject}",
            color=get_theme_color(theme),
            timestamp=discord.utils.utcnow(),
        ),
    )
    return ticket_channel


class TicketLauncherView(discord.ui.View):
    """Persistent launcher panel displayed in #destek-bilet."""

    def __init__(self, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="🛠️ Teknik / Genel Destek", style=discord.ButtonStyle.primary, custom_id="astra:ticket:open:support")
    async def open_support(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(TicketCreateModal("destek", "Genel Destek", db=self.db))

    @discord.ui.button(label="🛡️ Ekip Başvurusu", style=discord.ButtonStyle.success, custom_id="astra:ticket:open:apply")
    async def open_apply(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(TicketCreateModal("basvuru", "Ekip Başvurusu", db=self.db))

    @discord.ui.button(label="🤝 İşbirliği & Öneri", style=discord.ButtonStyle.secondary, custom_id="astra:ticket:open:partner")
    async def open_partner(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(TicketCreateModal("oneri", "İşbirliği & Öneri", db=self.db))


async def _collect_transcript(channel: Any) -> str:
    lines = [f"Astra Ticket Transcript — #{getattr(channel, 'name', 'ticket')} ({getattr(channel, 'id', 0)})", "=" * 60]
    history = getattr(channel, "history", None)
    if callable(history):
        msgs = []
        async for msg in history(limit=200, oldest_first=True):
            author = getattr(msg.author, "name", str(msg.author))
            content = msg.content or "[Embed / Ek]"
            msgs.append(f"[{msg.created_at}] {author}: {content}")
        lines.extend(msgs)
    return "\n".join(lines)


class TicketControlView(discord.ui.View):
    """Persistent control bar inside each active ticket channel."""

    def __init__(self, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="🙋‍♂️ Üstlen (Claim)", style=discord.ButtonStyle.primary, custom_id="astra:ticket:claim")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        channel = interaction.channel
        user = interaction.user
        db = _get_db(interaction, self.db)
        if guild is None or channel is None or not _is_staff_member(user, guild, db):  # type: ignore[arg-type]
            await interaction.response.send_message("⛔ Bileti yalnızca yetkili/destek ekibi üstlenebilir.", ephemeral=True)
            return

        if db is not None:
            db.claim_ticket(channel.id, user.id)
        await interaction.response.send_message(f"🙋‍♂️ Bu bilet {user.mention} tarafından üstlenildi.")

    @discord.ui.button(label="📄 Kayıt Dökümü", style=discord.ButtonStyle.secondary, custom_id="astra:ticket:transcript")
    async def export_transcript(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        channel = interaction.channel
        if channel is None:
            return
        text = await _collect_transcript(channel)
        buf = io.BytesIO(text.encode("utf-8"))
        file = discord.File(buf, filename=f"{getattr(channel, 'name', 'ticket')}-transcript.txt")
        await interaction.response.send_message("📄 Kanal mesaj dökümü:", file=file, ephemeral=True)

    @discord.ui.button(label="🔒 Bileti Kapat", style=discord.ButtonStyle.danger, custom_id="astra:ticket:close")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        channel = interaction.channel
        user = interaction.user
        db = _get_db(interaction, self.db)
        if guild is None or channel is None:
            return

        ticket = db.get_ticket_by_channel(channel.id) if db else None
        is_owner = ticket is not None and ticket["user_id"] == user.id
        if not (is_owner or _is_staff_member(user, guild, db)):  # type: ignore[arg-type]
            await interaction.response.send_message("⛔ Bu bileti yalnızca sahibi veya yetkili ekip kapatabilir.", ephemeral=True)
            return

        await interaction.response.send_message("🔒 Bilet kapatılıyor ve transcript arşive kaydediliyor...")
        transcript = await _collect_transcript(channel)
        if db is not None:
            db.close_ticket(channel.id)

        archive_id = None
        if db is not None:
            archive_id = db.get_provisioned_id(guild.id, "channel", "ticket_archive") or db.get_provisioned_id(
                guild.id, "channel", "audit_log"
            )
        archive_ch = guild.get_channel(archive_id) if archive_id else None
        if archive_ch is not None and hasattr(archive_ch, "send"):
            buf = io.BytesIO(transcript.encode("utf-8"))
            file = discord.File(buf, filename=f"{getattr(channel, 'name', 'ticket')}-{int(time.time())}.txt")
            theme = _get_theme(db, guild.id)
            embed = discord.Embed(
                title=f"🗂️ Bilet Kapatıldı: #{getattr(channel, 'name', 'ticket')}",
                description=f"Kapatan: {user.mention}",
                color=get_theme_color(theme),
                timestamp=discord.utils.utcnow(),
            )
            try:
                await archive_ch.send(embed=embed, file=file)
            except discord.HTTPException:
                pass

        if hasattr(channel, "delete"):
            try:
                await channel.delete(reason=f"Astra Ticket kapatıldı: {user}")
            except discord.HTTPException:
                pass


# ----------------------------------------------------------------------
# 4. Persistent Poll View (/anket)
# ----------------------------------------------------------------------


def format_poll_embed(poll: dict[str, Any], theme_key: str) -> discord.Embed:
    """Render live bar-chart poll results from stored SQLite poll dict."""
    options: list[str] = poll["options"]
    votes: dict[str, int] = poll["votes"]
    total = len(votes)
    counts = [0] * len(options)
    for opt_idx in votes.values():
        if 0 <= int(opt_idx) < len(options):
            counts[int(opt_idx)] += 1

    lines = []
    for idx, label in enumerate(options):
        c = counts[idx]
        pct = round((c / total) * 100) if total > 0 else 0
        filled = round((pct / 100) * 10)
        bar = "█" * filled + "░" * (10 - filled)
        lines.append(f"**{idx + 1}. {label}**\n`{bar}` **{pct}%** ({c} oy)")

    embed = discord.Embed(
        title=f"📊 {poll['question']}",
        description="\n\n".join(lines),
        color=get_theme_color(theme_key),
        timestamp=discord.utils.utcnow(),
    )
    embed.set_footer(text=f"Astra Canlı Anket • Toplam {total} oy")
    return embed


class PollView(discord.ui.View):
    """Persistent up-to-4-option poll voting buttons backed by SQLite."""

    def __init__(self, option_labels: list[str] | None = None, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db
        labels = option_labels or ["1", "2", "3", "4"]
        for idx in range(4):
            btn = discord.ui.Button(
                label=f"{idx + 1}. {labels[idx]}"[:80] if idx < len(labels) else f"Seçenek {idx + 1}",
                style=discord.ButtonStyle.secondary,
                custom_id=f"astra:poll:vote:{idx}",
            )
            btn.callback = self._make_vote_callback(idx)
            if option_labels is not None and idx >= len(option_labels):
                continue
            self.add_item(btn)

    def _make_vote_callback(self, option_idx: int):
        async def callback(interaction: discord.Interaction) -> None:
            db = _get_db(interaction, self.db)
            if db is None or interaction.message is None:
                await interaction.response.send_message("Anket veritabanına ulaşılamadı.", ephemeral=True)
                return
            poll = db.record_poll_vote(interaction.message.id, interaction.user.id, option_idx)
            if not poll:
                await interaction.response.send_message("Bu anket kaydı bulunamadı.", ephemeral=True)
                return
            theme = _get_theme(db, interaction.guild_id or 0)
            embed = format_poll_embed(poll, theme)
            await interaction.response.edit_message(embed=embed)

        return callback


# ----------------------------------------------------------------------
# 5. Persistent Suggestion Voting View (/oneri)
# ----------------------------------------------------------------------

SUGGESTION_STATUS_META: dict[str, tuple[str, int | None]] = {
    "pending": ("🟡 Değerlendirme Bekliyor", None),
    "reviewing": ("🔵 İnceleniyor", 0x38BDF8),
    "approved": ("🟢 Onaylandı", 0x22C55E),
    "implemented": ("✨ Uygulandı", 0xA855F7),
    "rejected": ("🔴 Reddedildi", 0xEF4444),
}


def format_suggestion_embed(suggestion: dict[str, Any], theme_key: str) -> discord.Embed:
    """Render a structured community suggestion card with live vote bar and workflow status."""
    up_count = len(suggestion.get("upvotes", []))
    down_count = len(suggestion.get("downvotes", []))
    total = up_count + down_count
    net = up_count - down_count
    ratio = round((up_count / total) * 100) if total > 0 else 0
    filled = round((ratio / 100) * 10)
    bar = "█" * filled + "░" * (10 - filled)

    status_key = suggestion.get("status", "pending")
    status_label, override_hex = SUGGESTION_STATUS_META.get(status_key, SUGGESTION_STATUS_META["pending"])
    color = discord.Color(override_hex) if override_hex is not None else get_theme_color(theme_key)

    sug_id = suggestion.get("suggestion_id") or "?"
    embed = discord.Embed(
        title=f"💡 Öneri #{sug_id} — {suggestion['title']}",
        description=suggestion["description"],
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="Öneren", value=f"<@{suggestion['author_id']}>", inline=True)
    embed.add_field(name="Durum", value=status_label, inline=True)
    embed.add_field(
        name="Topluluk Oyu",
        value=f"`{bar}` **{ratio}%** (`+{up_count}` / `-{down_count}` • Net `{net:+d}`)",
        inline=False,
    )
    staff_note = (suggestion.get("staff_note") or "").strip()
    if staff_note:
        embed.add_field(name="🛡️ Yetkili Notu", value=staff_note, inline=False)
    embed.set_footer(text="Astra Öneri Sistemi • Aşağıdaki butonlarla oy kullanabilirsiniz")
    return embed


class SuggestionVoteView(discord.ui.View):
    """Persistent upvote/downvote buttons for community suggestions."""

    def __init__(self, up_count: int = 1, down_count: int = 0, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db
        self.btn_up.label = f"👍 Destekle ({up_count})"
        self.btn_down.label = f"👎 Katılmıyorum ({down_count})"

    async def _handle_vote(self, interaction: discord.Interaction, direction: str) -> None:
        db = _get_db(interaction, self.db)
        if db is None or interaction.message is None:
            await interaction.response.send_message("Öneri veritabanına ulaşılamadı.", ephemeral=True)
            return
        updated = db.vote_suggestion(interaction.message.id, interaction.user.id, direction)
        if not updated:
            await interaction.response.send_message("Bu öneri kaydı bulunamadı.", ephemeral=True)
            return
        theme = _get_theme(db, interaction.guild_id or 0)
        new_view = SuggestionVoteView(
            up_count=len(updated["upvotes"]),
            down_count=len(updated["downvotes"]),
            db=db,
        )
        await interaction.response.edit_message(embed=format_suggestion_embed(updated, theme), view=new_view)

    @discord.ui.button(label="👍 Destekle (1)", style=discord.ButtonStyle.success, custom_id="astra:suggest:up")
    async def btn_up(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_vote(interaction, "up")

    @discord.ui.button(label="👎 Katılmıyorum (0)", style=discord.ButtonStyle.secondary, custom_id="astra:suggest:down")
    async def btn_down(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_vote(interaction, "down")


# ----------------------------------------------------------------------
# 6. Persistent Temp Voice Room Controller (VoiceMaster-style)
# ----------------------------------------------------------------------


def _can_manage_temp_voice(interaction: discord.Interaction, db: Any) -> tuple[bool, dict[str, Any] | None]:
    guild = interaction.guild
    channel = interaction.channel
    user = interaction.user
    if guild is None or channel is None or db is None:
        return False, None
    room = db.get_temp_voice(channel.id)
    if not room:
        return False, None
    if room["owner_id"] == user.id or _is_staff_member(user, guild, db):  # type: ignore[arg-type]
        return True, room
    return False, room


class TempVoiceRenameModal(discord.ui.Modal, title="Geçici Ses Odası Adı"):
    new_name = discord.ui.TextInput(
        label="Yeni Oda Başlığı",
        placeholder="Örn: Python Pair Programming",
        min_length=2,
        max_length=40,
    )

    def __init__(self, channel: Any) -> None:
        super().__init__()
        self.channel = channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        clean = str(self.new_name.value).strip()[:40]
        await self.channel.edit(name=f"🔊 {clean}", reason=f"Astra Ses Odası Yeniden Adlandırma: {interaction.user}")
        await interaction.response.send_message(f"✏️ Oda adı **`🔊 {clean}`** olarak güncellendi.", ephemeral=True)


class TempVoiceLimitModal(discord.ui.Modal, title="Ses Odası Kişi Limiti"):
    raw_limit = discord.ui.TextInput(
        label="Maksimum Kişi Sayısı (0 = Sınırsız, 1-99)",
        placeholder="Örn: 5",
        min_length=1,
        max_length=2,
    )

    def __init__(self, channel: Any) -> None:
        super().__init__()
        self.channel = channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        val = str(self.raw_limit.value).strip()
        if not val.isdigit() or not (0 <= int(val) <= 99):
            await interaction.response.send_message("⚠️ Lütfen `0` ile `99` arasında bir sayı girin.", ephemeral=True)
            return
        limit = int(val)
        await self.channel.edit(user_limit=limit, reason=f"Astra Ses Odası Limiti: {interaction.user}")
        label = "Sınırsız" if limit == 0 else str(limit)
        await interaction.response.send_message(f"👥 Oda kişi limiti **`{label}`** olarak ayarlandı.", ephemeral=True)


class TempVoiceControlView(discord.ui.View):
    """Persistent control panel sent inside auto-created temporary voice rooms."""

    def __init__(self, db: Any = None) -> None:
        super().__init__(timeout=None)
        self.db = db

    @discord.ui.button(label="🔒 Kilitle", style=discord.ButtonStyle.secondary, custom_id="astra:vc:lock")
    async def lock_room(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        db = _get_db(interaction, self.db)
        ok, room = _can_manage_temp_voice(interaction, db)
        if not ok or interaction.guild is None or interaction.channel is None:
            await interaction.response.send_message("⛔ Bu odayı yalnızca oda sahibi veya yetkililer yönetebilir.", ephemeral=True)
            return
        target_role = interaction.guild.default_role
        member_rid = db.get_provisioned_id(interaction.guild.id, "role", "member") if db else None
        if member_rid and interaction.guild.get_role(member_rid):
            target_role = interaction.guild.get_role(member_rid)  # type: ignore[assignment]
        await interaction.channel.set_permissions(target_role, connect=False, reason="Astra geçici oda kilitlendi")  # type: ignore[union-attr]
        await interaction.response.send_message("🔒 Ses odası yeni girişlere kilitlendi.", ephemeral=True)

    @discord.ui.button(label="🔓 Kilidi Aç", style=discord.ButtonStyle.success, custom_id="astra:vc:unlock")
    async def unlock_room(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        db = _get_db(interaction, self.db)
        ok, room = _can_manage_temp_voice(interaction, db)
        if not ok or interaction.guild is None or interaction.channel is None:
            await interaction.response.send_message("⛔ Bu odayı yalnızca oda sahibi veya yetkililer yönetebilir.", ephemeral=True)
            return
        target_role = interaction.guild.default_role
        member_rid = db.get_provisioned_id(interaction.guild.id, "role", "member") if db else None
        if member_rid and interaction.guild.get_role(member_rid):
            target_role = interaction.guild.get_role(member_rid)  # type: ignore[assignment]
        await interaction.channel.set_permissions(target_role, connect=True, reason="Astra geçici oda açıldı")  # type: ignore[union-attr]
        await interaction.response.send_message("🔓 Ses odası kilidi kaldırıldı.", ephemeral=True)

    @discord.ui.button(label="✏️ Oda Adı", style=discord.ButtonStyle.primary, custom_id="astra:vc:rename")
    async def rename_room(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        db = _get_db(interaction, self.db)
        ok, _ = _can_manage_temp_voice(interaction, db)
        if not ok or interaction.channel is None:
            await interaction.response.send_message("⛔ Bu odayı yalnızca oda sahibi veya yetkililer yönetebilir.", ephemeral=True)
            return
        await interaction.response.send_modal(TempVoiceRenameModal(interaction.channel))

    @discord.ui.button(label="👥 Kişi Limiti", style=discord.ButtonStyle.secondary, custom_id="astra:vc:limit")
    async def limit_room(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        db = _get_db(interaction, self.db)
        ok, _ = _can_manage_temp_voice(interaction, db)
        if not ok or interaction.channel is None:
            await interaction.response.send_message("⛔ Bu odayı yalnızca oda sahibi veya yetkililer yönetebilir.", ephemeral=True)
            return
        await interaction.response.send_modal(TempVoiceLimitModal(interaction.channel))
