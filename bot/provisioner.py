"""Idempotent guild provisioning engine, preview formatter, branding applicator, and rollback support."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import discord

from .config import get_theme_color, get_theme_icon_path, get_theme_meta
from .database import AstraDatabase
from .templates import (
    PRESET_LABELS,
    SECURITY_LABELS,
    CategorySpec,
    ChannelSpec,
    RoleSpec,
    ServerBlueprint,
    SetupParams,
    build_server_blueprint,
)


@dataclass
class ProvisionReport:
    """Summary returned after applying or updating a server blueprint."""

    guild_id: int
    roles_created: int = 0
    roles_updated: int = 0
    categories_created: int = 0
    categories_updated: int = 0
    channels_created: int = 0
    channels_updated: int = 0
    panels_posted: int = 0
    branding_applied: bool = False
    warnings: list[str] = field(default_factory=list)


def format_blueprint_preview(blueprint: ServerBlueprint) -> str:
    """Render a human-readable dry-run plan without modifying Discord."""
    p = blueprint.params
    lang = p.language
    theme = get_theme_meta(p.brand_theme)
    lines = [
        f"### 🌻 {p.community_name} — Sunucu Kurulum Planı",
        f"- **Şablon:** `{p.preset}` ({PRESET_LABELS[p.preset][lang]})",
        f"- **Güvenlik:** `{p.security_level}` ({SECURITY_LABELS[p.security_level][lang]})",
        f"- **Kanal Stili:** `{p.channel_style}` | **Dil:** `{p.language.upper()}`",
        f"- **Marka Teması:** `{p.brand_theme}` ({theme['label']})",
        "- **Aktif Modüller:** "
        + ", ".join(
            name
            for name, flag in (
                ("Doğrulama", p.enable_verification),
                ("Ticket", p.enable_tickets),
                ("Rol Seçimi", p.enable_reaction_roles),
                ("Karşılama", p.enable_welcome),
                ("Özel Ses Odası", p.enable_voice_generator),
                ("Denetim Logları", p.enable_logging),
                ("Monolith Logo", p.apply_branding),
            )
            if flag
        ),
        "",
        f"**Roller ({len(blueprint.roles)}):** " + ", ".join(f"`{r.name}`" for r in blueprint.roles),
        "",
        f"**Kategoriler & Kanallar ({len(blueprint.categories)} kategori / {blueprint.total_channels} kanal):**",
    ]
    for cat in blueprint.categories:
        lines.append(f"- **{cat.localized_name(lang)}**")
        for ch in cat.channels:
            prefix = "🔊" if ch.kind == "voice" else "#"
            slow = ch.slowmode_for(p.security_level)
            slow_txt = f" *(slowmode {slow}s)*" if slow > 0 else ""
            lines.append(f"  - `{prefix}{ch.formatted_name(lang, p.channel_style)}` [{ch.policy}]{slow_txt}")
    return "\n".join(lines)


def _role_permissions_for(preset: str, security_level: str) -> discord.Permissions:
    if preset == "founder":
        return discord.Permissions.all()
    if preset == "admin":
        return discord.Permissions(administrator=True)
    if preset == "moderator":
        return discord.Permissions(
            manage_messages=True,
            moderate_members=True,
            kick_members=True,
            ban_members=True,
            manage_threads=True,
            mute_members=True,
            deafen_members=True,
            move_members=True,
            view_audit_log=True,
            read_messages=True,
            send_messages=True,
        )
    if preset == "support":
        return discord.Permissions(
            read_messages=True,
            send_messages=True,
            manage_threads=True,
            embed_links=True,
            attach_files=True,
            read_message_history=True,
        )
    if preset == "member":
        allow_external = security_level != "high"
        return discord.Permissions(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            add_reactions=True,
            attach_files=True,
            embed_links=True,
            use_external_emojis=allow_external,
            connect=True,
            speak=True,
            stream=True,
            use_application_commands=True,
        )
    if preset == "unverified":
        return discord.Permissions(view_channel=True, read_message_history=True, send_messages=False)
    return discord.Permissions.none()


def _build_overwrites(
    guild: discord.Guild,
    policy: str,
    params: SetupParams,
    roles_by_slug: dict[str, discord.Role],
) -> dict[discord.Role | discord.Member, discord.PermissionOverwrite]:
    overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {}
    everyone = guild.default_role
    member_role = roles_by_slug.get("member")
    unverified_role = roles_by_slug.get("unverified")
    staff_roles = [roles_by_slug[s] for s in ("founder", "admin", "moderator") if s in roles_by_slug]
    support_role = roles_by_slug.get("support")

    if guild.me is not None:
        overwrites[guild.me] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_channels=True,
            manage_messages=True,
            embed_links=True,
            attach_files=True,
            connect=True,
            move_members=True,
        )

    if policy == "public_readonly":
        overwrites[everyone] = discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)
    elif policy == "verification_gate":
        overwrites[everyone] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=False,
            add_reactions=False,
            read_message_history=True,
        )
        if unverified_role is not None:
            overwrites[unverified_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)
        if member_role is not None and params.enable_verification:
            overwrites[member_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)
    elif policy == "member_readonly":
        gated = params.enable_verification and params.security_level in ("medium", "high")
        overwrites[everyone] = discord.PermissionOverwrite(view_channel=not gated, send_messages=False, read_message_history=True)
        if unverified_role is not None and gated:
            overwrites[unverified_role] = discord.PermissionOverwrite(view_channel=False)
        if member_role is not None:
            overwrites[member_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)
    elif policy in ("member_chat", "voice_creator"):
        gated = params.enable_verification and params.security_level in ("medium", "high")
        overwrites[everyone] = discord.PermissionOverwrite(
            view_channel=not gated,
            send_messages=not gated,
            connect=not gated,
            speak=not gated,
        )
        if unverified_role is not None and gated:
            overwrites[unverified_role] = discord.PermissionOverwrite(view_channel=False, connect=False)
        if member_role is not None:
            overwrites[member_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
                embed_links=True,
                connect=True,
                speak=True,
            )
    elif policy == "ticket_lobby":
        gated = params.enable_verification and params.security_level in ("medium", "high")
        overwrites[everyone] = discord.PermissionOverwrite(view_channel=not gated, send_messages=False, read_message_history=True)
        if member_role is not None:
            overwrites[member_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)
    elif policy == "staff_only":
        overwrites[everyone] = discord.PermissionOverwrite(view_channel=False, connect=False)
        if unverified_role is not None:
            overwrites[unverified_role] = discord.PermissionOverwrite(view_channel=False)
        if member_role is not None:
            overwrites[member_role] = discord.PermissionOverwrite(view_channel=False)
        for sr in staff_roles:
            overwrites[sr] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        if support_role is not None:
            overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

    return overwrites


class GuildProvisioner:
    """Idempotent engine constructing and updating a guild from SetupParams."""

    def __init__(self, rate_delay: float = 0.08) -> None:
        self.rate_delay = rate_delay

    async def execute(
        self,
        guild: discord.Guild,
        params: SetupParams,
        db: AstraDatabase,
        operator_id: int,
        progress_cb: Callable[[str], Awaitable[None]] | None = None,
    ) -> ProvisionReport:
        """Apply a parametric blueprint idempotently onto guild."""
        blueprint = build_server_blueprint(params)
        p = blueprint.params
        report = ProvisionReport(guild_id=guild.id)

        if progress_cb:
            await progress_cb("1/4 Roller oluşturuluyor / güncelleniyor...")
        roles_by_slug = await self._provision_roles(guild, blueprint.roles, p, db, report)

        if progress_cb:
            await progress_cb("2/4 Kategoriler ve kanallar yapılandırılıyor...")
        channels_by_slug = await self._provision_categories_and_channels(
            guild, blueprint.categories, p, roles_by_slug, db, report
        )

        if p.apply_branding:
            if progress_cb:
                await progress_cb("3/4 Monolith Ink marka ikonu uygulanıyor...")
            await self._apply_branding(guild, p, report)

        if progress_cb:
            await progress_cb("4/4 Kalıcı doğrulama, rol seçimi ve destek panelleri yerleştiriliyor...")
        await self._deploy_panels(guild, p, channels_by_slug, db, report)

        db.upsert_guild_config(guild.id, p.to_dict(), founder_id=operator_id, mark_completed=True)
        await self._send_setup_audit(guild, p, operator_id, channels_by_slug, report)
        return report

    async def _provision_roles(
        self,
        guild: discord.Guild,
        role_specs: list[RoleSpec],
        params: SetupParams,
        db: AstraDatabase,
        report: ProvisionReport,
    ) -> dict[str, discord.Role]:
        roles_by_slug: dict[str, discord.Role] = {}
        for spec in role_specs:
            existing_id = db.get_provisioned_id(guild.id, "role", spec.slug)
            role = guild.get_role(existing_id) if existing_id else None
            created_by_bot = False

            if role is None:
                role = discord.utils.get(guild.roles, name=spec.name)

            perms = _role_permissions_for(spec.permission_preset, params.security_level)
            color = discord.Color(spec.color_hex)

            try:
                if role is None:
                    role = await guild.create_role(
                        name=spec.name,
                        permissions=perms,
                        color=color,
                        hoist=spec.hoist,
                        mentionable=spec.mentionable,
                        reason="Astra Bot: Parametrik Sunucu Kurulumu",
                    )
                    created_by_bot = True
                    report.roles_created += 1
                else:
                    await role.edit(
                        name=spec.name,
                        permissions=perms,
                        color=color,
                        hoist=spec.hoist,
                        mentionable=spec.mentionable,
                        reason="Astra Bot: Rol Senkronizasyonu",
                    )
                    report.roles_updated += 1
                db.set_provisioned_entity(guild.id, "role", spec.slug, role.id, created_by_bot=created_by_bot)
                roles_by_slug[spec.slug] = role
            except discord.Forbidden:
                report.warnings.append(f"Rol hiyerarşisi yetersiz: `{spec.name}` düzenlenemedi.")
            except discord.HTTPException as exc:
                report.warnings.append(f"Rol API hatası (`{spec.name}`): {exc}")

            if self.rate_delay > 0:
                await asyncio.sleep(self.rate_delay)
        return roles_by_slug

    async def _provision_categories_and_channels(
        self,
        guild: discord.Guild,
        categories: list[CategorySpec],
        params: SetupParams,
        roles_by_slug: dict[str, discord.Role],
        db: AstraDatabase,
        report: ProvisionReport,
    ) -> dict[str, Any]:
        channels_by_slug: dict[str, Any] = {}
        lang = params.language

        for cat_spec in categories:
            cat_name = cat_spec.localized_name(lang)
            cat_overwrites = _build_overwrites(guild, cat_spec.policy, params, roles_by_slug)
            cat_id = db.get_provisioned_id(guild.id, "category", cat_spec.slug)
            category = guild.get_channel(cat_id) if cat_id else None
            if category is None:
                category = discord.utils.get(guild.categories, name=cat_name)

            created_cat = False
            try:
                if category is None:
                    category = await guild.create_category(
                        name=cat_name,
                        overwrites=cat_overwrites,
                        reason="Astra Bot: Kategori Kurulumu",
                    )
                    created_cat = True
                    report.categories_created += 1
                else:
                    await category.edit(
                        name=cat_name,
                        overwrites=cat_overwrites,
                        reason="Astra Bot: Kategori Senkronizasyonu",
                    )
                    report.categories_updated += 1
                db.set_provisioned_entity(guild.id, "category", cat_spec.slug, category.id, created_by_bot=created_cat)
            except discord.HTTPException as exc:
                report.warnings.append(f"Kategori hatası (`{cat_name}`): {exc}")
                continue

            for ch_spec in cat_spec.channels:
                ch_name = ch_spec.formatted_name(lang, params.channel_style)
                ch_overwrites = _build_overwrites(guild, ch_spec.policy, params, roles_by_slug)
                ch_id = db.get_provisioned_id(guild.id, "channel", ch_spec.slug)
                channel = guild.get_channel(ch_id) if ch_id else None
                if channel is None and hasattr(category, "channels"):
                    channel = discord.utils.get(category.channels, name=ch_name)

                created_ch = False
                try:
                    if ch_spec.kind == "voice":
                        if channel is None:
                            channel = await guild.create_voice_channel(
                                name=ch_name,
                                category=category,
                                overwrites=ch_overwrites,
                                reason="Astra Bot: Ses Kanalı Kurulumu",
                            )
                            created_ch = True
                            report.channels_created += 1
                        else:
                            await channel.edit(
                                name=ch_name,
                                category=category,
                                overwrites=ch_overwrites,
                                reason="Astra Bot: Ses Kanalı Güncelleme",
                            )
                            report.channels_updated += 1
                    else:
                        topic = ch_spec.localized_topic(lang)
                        slow = ch_spec.slowmode_for(params.security_level)
                        if channel is None:
                            channel = await guild.create_text_channel(
                                name=ch_name,
                                category=category,
                                topic=topic,
                                slowmode_delay=slow,
                                overwrites=ch_overwrites,
                                reason="Astra Bot: Metin Kanalı Kurulumu",
                            )
                            created_ch = True
                            report.channels_created += 1
                        else:
                            await channel.edit(
                                name=ch_name,
                                category=category,
                                topic=topic,
                                slowmode_delay=slow,
                                overwrites=ch_overwrites,
                                reason="Astra Bot: Metin Kanalı Güncelleme",
                            )
                            report.channels_updated += 1
                    db.set_provisioned_entity(guild.id, "channel", ch_spec.slug, channel.id, created_by_bot=created_ch)
                    channels_by_slug[ch_spec.slug] = channel
                except discord.HTTPException as exc:
                    report.warnings.append(f"Kanal hatası (`{ch_name}`): {exc}")

                if self.rate_delay > 0:
                    await asyncio.sleep(self.rate_delay)

        return channels_by_slug

    async def _apply_branding(self, guild: discord.Guild, params: SetupParams, report: ProvisionReport) -> None:
        icon_path = get_theme_icon_path(params.brand_theme)
        if not icon_path.exists():
            report.warnings.append(f"Marka ikonu bulunamadı: {icon_path}")
            return
        try:
            await guild.edit(icon=icon_path.read_bytes(), reason=f"Astra Monolith Ink teması: {params.brand_theme}")
            report.branding_applied = True
        except discord.Forbidden:
            report.warnings.append("Sunucu ikonunu değiştirmek için `Sunucuyu Yönet` yetkisi gerekli.")
        except discord.HTTPException as exc:
            report.warnings.append(f"Sunucu ikonu güncellenemedi: {exc}")

    async def _upsert_panel_message(
        self,
        guild_id: int,
        slug: str,
        channel: Any,
        embed: discord.Embed,
        view: discord.ui.View | None,
        db: AstraDatabase,
    ) -> bool:
        if channel is None or not hasattr(channel, "send"):
            return False
        msg_id = db.get_provisioned_id(guild_id, "message", slug)
        if msg_id and hasattr(channel, "fetch_message"):
            try:
                existing_msg = await channel.fetch_message(msg_id)
                await existing_msg.edit(embed=embed, view=view)
                return True
            except discord.HTTPException:
                pass
        try:
            sent = await channel.send(embed=embed, view=view)
            db.set_provisioned_entity(guild_id, "message", slug, sent.id, created_by_bot=True)
            return True
        except discord.HTTPException:
            return False

    async def _deploy_panels(
        self,
        guild: discord.Guild,
        params: SetupParams,
        channels_by_slug: dict[str, Any],
        db: AstraDatabase,
        report: ProvisionReport,
    ) -> None:
        from .views.persistent import RoleSelectionView, TicketLauncherView, VerificationView

        lang = params.language
        color = get_theme_color(params.brand_theme)
        theme_meta = get_theme_meta(params.brand_theme)

        if "rules" in channels_by_slug:
            rules_embed = discord.Embed(
                title=f"📜 {params.community_name} — Topluluk Kuralları" if lang == "tr" else f"📜 {params.community_name} — Community Rules",
                description=(
                    "• Tüm üyelere saygılı, yapıcı ve kapsayıcı davranın.\n"
                    "• Spam, flood, izinsiz reklam ve DM/sunucu davet linki paylaşımı yasaktır.\n"
                    "• Her kanalı konusuna göre kullanın; soru ve projeleriniz için uygun kanalları seçin.\n"
                    "• Discord Hizmet Şartları ve Topluluk İlkeleri geçerlidir."
                    if lang == "tr"
                    else "• Treat everyone with respect and keep discussions constructive.\n"
                    "• No spam, flood, unauthorized advertising, or unsolicited invite links.\n"
                    "• Keep each channel on topic and follow Discord Terms of Service."
                ),
                color=color,
            )
            rules_embed.set_footer(text=f"Astra Monolith Ink • {theme_meta['label']}")
            if await self._upsert_panel_message(guild.id, "panel_rules", channels_by_slug["rules"], rules_embed, None, db):
                report.panels_posted += 1

        if params.enable_verification and "verify" in channels_by_slug:
            verify_embed = discord.Embed(
                title="🌻 Astra Doğrulama Kapısı" if lang == "tr" else "🌻 Astra Verification Gate",
                description=(
                    f"**{params.community_name}** topluluğuna katılmak ve tüm sohbet, proje ve ses kanallarını açmak için aşağıdaki onay butonuna tıklayın."
                    if lang == "tr"
                    else f"Click the confirmation button below to unlock full access to **{params.community_name}** channels."
                ),
                color=color,
            )
            verify_embed.set_footer(text=f"Güvenlik Seviyesi: {params.security_level.upper()}")
            if await self._upsert_panel_message(
                guild.id, "panel_verify", channels_by_slug["verify"], verify_embed, VerificationView(db=db), db
            ):
                report.panels_posted += 1

        if params.enable_reaction_roles and "role_select" in channels_by_slug:
            roles_embed = discord.Embed(
                title="🎭 İlgi Alanı & Bildirim Rolleri" if lang == "tr" else "🎭 Interest & Notification Roles",
                description=(
                    "Profiline eklemek veya kaldırmak istediğin topluluk rollerini aşağıdaki butonlara tıklayarak seçebilirsin."
                    if lang == "tr"
                    else "Toggle your interest and announcement roles with the buttons below."
                ),
                color=color,
            )
            if await self._upsert_panel_message(
                guild.id, "panel_roles", channels_by_slug["role_select"], roles_embed, RoleSelectionView(db=db), db
            ):
                report.panels_posted += 1

        if params.enable_tickets and "ticket_panel" in channels_by_slug:
            ticket_embed = discord.Embed(
                title="🎫 Astra Destek & Başvuru Merkezi" if lang == "tr" else "🎫 Astra Support & Ticket Desk",
                description=(
                    "Teknik destek, moderatör/ekip başvurusu veya işbirliği önerisi için kategori seçin. Size özel gizli bir kanal açılacaktır."
                    if lang == "tr"
                    else "Choose a category below to open a private ticket channel with the Astra team."
                ),
                color=color,
            )
            if await self._upsert_panel_message(
                guild.id, "panel_ticket", channels_by_slug["ticket_panel"], ticket_embed, TicketLauncherView(db=db), db
            ):
                report.panels_posted += 1

    async def _send_setup_audit(
        self,
        guild: discord.Guild,
        params: SetupParams,
        operator_id: int,
        channels_by_slug: dict[str, Any],
        report: ProvisionReport,
    ) -> None:
        log_ch = channels_by_slug.get("audit_log")
        if log_ch is None or not hasattr(log_ch, "send"):
            return
        embed = discord.Embed(
            title="🚀 Sunucu Kurulumu Tamamlandı",
            description=(
                f"<@{operator_id}> onayıyla **{params.community_name}** kurulumu uygulandı.\n"
                f"Şablon: `{params.preset}` | Güvenlik: `{params.security_level}` | Tema: `{params.brand_theme}`\n"
                f"Roller: +{report.roles_created}/~{report.roles_updated} • "
                f"Kategoriler: +{report.categories_created}/~{report.categories_updated} • "
                f"Kanallar: +{report.channels_created}/~{report.channels_updated}"
            ),
            color=get_theme_color(params.brand_theme),
            timestamp=discord.utils.utcnow(),
        )
        try:
            await log_ch.send(embed=embed)
        except discord.HTTPException:
            pass

    async def rollback(self, guild: discord.Guild, db: AstraDatabase, operator_id: int) -> dict[str, int]:
        """Safely remove channels, categories, and roles marked created_by_bot=1."""
        entities = db.get_all_provisioned_entities(guild.id)
        counts = {"channels_deleted": 0, "categories_deleted": 0, "roles_deleted": 0}

        for etype, counter_key in (("channel", "channels_deleted"), ("category", "categories_deleted")):
            for row in entities:
                if row["entity_type"] != etype or not row["created_by_bot"]:
                    continue
                obj = guild.get_channel(row["discord_id"])
                if obj is not None and hasattr(obj, "delete"):
                    try:
                        await obj.delete(reason=f"Astra Kurulum Geri Alma (Operatör: {operator_id})")
                        counts[counter_key] += 1
                    except discord.HTTPException:
                        pass

        for row in entities:
            if row["entity_type"] != "role" or not row["created_by_bot"]:
                continue
            role = guild.get_role(row["discord_id"])
            if role is not None and hasattr(role, "delete"):
                try:
                    await role.delete(reason=f"Astra Kurulum Geri Alma (Operatör: {operator_id})")
                    counts["roles_deleted"] += 1
                except discord.HTTPException:
                    pass

        db.clear_guild_provisioned_entities(guild.id)
        return counts
