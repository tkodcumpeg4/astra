"""Unit and async integration tests with mocked Discord objects (no token required)."""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from bot.cogs.community_cog import CommunityCog, parse_duration_seconds
from bot.cogs.moderation_cog import ModerationCog, evaluate_message_policy, evaluate_raid_spike
from bot.cogs.serve_cog import ServeCog
from bot.cogs.setup_cog import SetupCog
from bot.config import is_founder
from bot.database import AstraDatabase
from bot.provisioner import GuildProvisioner, format_blueprint_preview
from bot.templates import SetupParams, build_server_blueprint
from bot.views.persistent import (
    SuggestionVoteView,
    TempVoiceControlView,
    TicketControlView,
    VerificationView,
    create_ticket_channel,
    format_poll_embed,
)


class FakeRole:
    def __init__(self, role_id: int, name: str, permissions=None, color=None, hoist=False, mentionable=False):
        self.id = role_id
        self.name = name
        self.permissions = permissions or discord.Permissions.none()
        self.color = color or discord.Color.default()
        self.hoist = hoist
        self.mentionable = mentionable

    @property
    def mention(self) -> str:
        return f"<@&{self.id}>"

    async def edit(self, **kwargs):
        for k, v in kwargs.items():
            if k != "reason":
                setattr(self, k, v)
        return self

    async def delete(self, reason=None):
        return None


class FakeMessage:
    def __init__(self, msg_id: int, author, channel, content="", embed=None, view=None, attachments=None):
        self.id = msg_id
        self.author = author
        self.channel = channel
        self.guild = getattr(channel, "guild", None)
        self.content = content
        self.embed = embed
        self.view = view
        self.attachments = attachments or []
        self.created_at = "2026-11-20T21:00:00Z"
        self.mentions = []
        self.role_mentions = []
        self.mention_everyone = False
        self.reactions = []
        self.jump_url = f"https://discord.com/channels/1001/{getattr(channel, 'id', 0)}/{msg_id}"
        self.deleted = False
        self.edit_count = 0
        self.created_thread = None

    async def create_thread(self, name: str, auto_archive_duration: int = 1440):
        thread = FakeChannel(self.channel.guild._next_id(), name, self.channel.guild, kind="thread")
        self.created_thread = thread
        self.channel.guild._channels.append(thread)
        return thread

    async def edit(self, **kwargs):
        self.edit_count += 1
        if "embed" in kwargs:
            self.embed = kwargs["embed"]
        if "view" in kwargs:
            self.view = kwargs["view"]
        if "content" in kwargs:
            self.content = kwargs["content"]
        return self

    async def delete(self):
        self.deleted = True


class _HistoryIter:
    def __init__(self, messages):
        self._msgs = list(messages)
        self._idx = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._idx >= len(self._msgs):
            raise StopAsyncIteration
        item = self._msgs[self._idx]
        self._idx += 1
        return item


class FakeChannel:
    def __init__(self, ch_id: int, name: str, guild, kind: str = "text", category=None, overwrites=None, topic="", slowmode_delay=0):
        self.id = ch_id
        self.name = name
        self.guild = guild
        self.kind = kind
        self.category = category
        self.overwrites = overwrites or {}
        self.topic = topic
        self.slowmode_delay = slowmode_delay
        self.user_limit = 0
        self.archived = False
        self.owner_id = None
        self.messages: list[FakeMessage] = []
        self.members: list[FakeMember] = []
        self.deleted = False

    async def set_permissions(self, target, overwrite=None, reason=None, **perms):
        if overwrite is not None:
            self.overwrites[target] = overwrite
        else:
            cur = self.overwrites.get(target, discord.PermissionOverwrite())
            for k, v in perms.items():
                setattr(cur, k, v)
            self.overwrites[target] = cur

    @property
    def mention(self) -> str:
        return f"<#{self.id}>"

    @property
    def channels(self):
        return [c for c in self.guild._channels if getattr(c, "category", None) is self]

    async def edit(self, **kwargs):
        for k, v in kwargs.items():
            if k != "reason":
                setattr(self, k, v)
        return self

    async def send(self, content=None, embed=None, view=None, file=None, files=None, delete_after=None):
        msg = FakeMessage(
            self.guild._next_id(),
            author=self.guild.me,
            channel=self,
            content=content or "",
            embed=embed,
            view=view,
        )
        msg.files_sent = ([file] if file else []) + (list(files) if files else [])
        self.messages.append(msg)
        return msg

    async def fetch_message(self, msg_id: int):
        for m in self.messages:
            if m.id == msg_id:
                return m
        raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "message not found")

    def history(self, limit=200, oldest_first=True):
        msgs = self.messages if oldest_first else list(reversed(self.messages))
        return _HistoryIter(msgs[:limit])

    async def delete(self, reason=None):
        self.deleted = True
        self.guild._remove_channel(self.id)


class FakeMember:
    def __init__(self, user_id: int, name: str, guild, admin=False, manage_messages=False, bot=False):
        self.id = user_id
        self.name = name
        self.display_name = name
        self.guild = guild
        self.bot = bot
        self.roles: list[FakeRole] = [guild.default_role]
        self.guild_permissions = discord.Permissions(administrator=admin, manage_messages=manage_messages)
        self.moved_to = None
        self.timed_out_until = None
        self.voice = None
        self.dms: list[dict] = []
        self.block_dm = False
        self.display_avatar = SimpleNamespace(url="https://astra.zorven.app/icon.png")

    async def send(self, content=None, embed=None):
        if self.block_dm:
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "Cannot send messages to this user")
        self.dms.append({"content": content, "embed": embed})

    @property
    def mention(self) -> str:
        return f"<@{self.id}>"

    async def add_roles(self, *roles, reason=None):
        for r in roles:
            if r not in self.roles:
                self.roles.append(r)

    async def remove_roles(self, *roles, reason=None):
        for r in roles:
            if r in self.roles:
                self.roles.remove(r)

    async def move_to(self, channel, reason=None):
        self.moved_to = channel
        if channel is not None and hasattr(channel, "members"):
            channel.members.append(self)

    async def timeout(self, delta, reason=None):
        self.timed_out_until = delta


class FakeGuild:
    def __init__(self, guild_id: int = 1001, owner_id: int = 777, name: str = "Astra Test"):
        self.id = guild_id
        self.owner_id = owner_id
        self.name = name
        self._id_seq = 10000
        self.default_role = FakeRole(guild_id, "@everyone")
        self.roles: list[FakeRole] = [self.default_role]
        self._channels: list[FakeChannel] = []
        self.me = FakeMember(99999, "AstraBot", self, admin=True, bot=True)
        self.icon_bytes: bytes | None = None
        self.member_count = 42

    def _next_id(self) -> int:
        self._id_seq += 1
        return self._id_seq

    @property
    def categories(self):
        return [c for c in self._channels if c.kind == "category"]

    def get_role(self, role_id: int):
        for r in self.roles:
            if r.id == role_id:
                return r
        return None

    def get_channel(self, channel_id: int):
        for c in self._channels:
            if c.id == channel_id:
                return c
        return None

    def _remove_channel(self, channel_id: int):
        self._channels = [c for c in self._channels if c.id != channel_id]

    async def create_role(self, name: str, permissions=None, color=None, hoist=False, mentionable=False, reason=None):
        r = FakeRole(self._next_id(), name, permissions=permissions, color=color, hoist=hoist, mentionable=mentionable)
        self.roles.append(r)
        return r

    async def create_category(self, name: str, overwrites=None, reason=None):
        c = FakeChannel(self._next_id(), name, self, kind="category", overwrites=overwrites)
        self._channels.append(c)
        return c

    async def create_text_channel(self, name: str, category=None, topic="", slowmode_delay=0, overwrites=None, reason=None):
        c = FakeChannel(
            self._next_id(), name, self, kind="text", category=category, overwrites=overwrites, topic=topic, slowmode_delay=slowmode_delay
        )
        self._channels.append(c)
        return c

    async def create_voice_channel(self, name: str, category=None, overwrites=None, reason=None):
        c = FakeChannel(self._next_id(), name, self, kind="voice", category=category, overwrites=overwrites)
        self._channels.append(c)
        return c

    async def edit(self, **kwargs):
        if "icon" in kwargs:
            self.icon_bytes = kwargs["icon"]
        if "name" in kwargs:
            self.name = kwargs["name"]


class FakeResponse:
    def __init__(self):
        self.done = False
        self.messages: list[dict] = []

    def is_done(self):
        return self.done

    async def defer(self, thinking=False, ephemeral=False):
        self.done = True

    async def send_message(self, content=None, embed=None, view=None, file=None, files=None, ephemeral=False):
        self.done = True
        self.messages.append({"content": content, "embed": embed, "view": view, "file": file, "ephemeral": ephemeral})

    async def edit_message(self, content=None, embed=None, view=None):
        self.done = True
        self.messages.append({"edited": True, "content": content, "embed": embed, "view": view})


class FakeInteraction:
    def __init__(self, guild, user, channel=None, message=None, client=None):
        self.guild = guild
        self.guild_id = guild.id if guild else None
        self.user = user
        self.channel = channel
        self.message = message
        self.client = client or SimpleNamespace(db=None)
        self.response = FakeResponse()
        self.followup = SimpleNamespace(send=AsyncMock())
        self.edit_original_response = AsyncMock()


class AstraBotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.db = AstraDatabase(":memory:")
        self.guild = FakeGuild()
        self.founder = FakeMember(777, "Founder", self.guild, admin=True)
        self.admin = FakeMember(888, "AdminUser", self.guild, admin=True)
        self.member = FakeMember(555, "AstraDev", self.guild, admin=False)
        self.provisioner = GuildProvisioner(rate_delay=0.0)

    def tearDown(self) -> None:
        self.db.close()

    def test_founder_authorization(self):
        self.assertTrue(is_founder(777, self.guild, self.db))
        self.assertFalse(is_founder(888, self.guild, self.db))

        # DB co-founder grant/revoke
        self.db.add_co_founder(self.guild.id, 888, granted_by=777)
        self.assertTrue(is_founder(888, self.guild, self.db))
        self.db.remove_co_founder(self.guild.id, 888)
        self.assertFalse(is_founder(888, self.guild, self.db))

        # Env ASTRA_FOUNDER_IDS
        old = os.environ.get("ASTRA_FOUNDER_IDS", "")
        try:
            os.environ["ASTRA_FOUNDER_IDS"] = "9001, 9002"
            self.assertTrue(is_founder(9002, self.guild, self.db))
        finally:
            os.environ["ASTRA_FOUNDER_IDS"] = old

    def test_parametric_blueprint_generation(self):
        p_tech = SetupParams(preset="tech_dev", security_level="high", channel_style="clean", language="en", enable_tickets=False)
        bp = build_server_blueprint(p_tech)
        preview = format_blueprint_preview(bp)
        self.assertIn("tech_dev", preview)
        self.assertIn("💻-software-and-ai", preview)
        self.assertNotIn("support-ticket", preview)

        # High security sets slowmode on showcase channel
        flat = {c.slug: c for cat in bp.categories for c in cat.channels}
        self.assertEqual(flat["showcase"].slowmode_for("high"), 15)
        self.assertEqual(flat["showcase"].slowmode_for("low"), 0)

    async def test_idempotent_provisioning_and_rollback(self):
        params = SetupParams(
            preset="tech_dev",
            security_level="medium",
            brand_theme="monolith_dark",
            channel_style="aesthetic",
            language="tr",
        )
        r1 = await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)
        self.assertGreater(r1.roles_created, 5)
        self.assertGreater(r1.categories_created, 3)
        self.assertGreater(r1.channels_created, 8)
        self.assertEqual(r1.panels_posted, 4)
        self.assertTrue(r1.branding_applied)
        self.assertIsNotNone(self.guild.icon_bytes)

        # Verify permission matrix for verification gate
        general_id = self.db.get_provisioned_id(self.guild.id, "channel", "general")
        verify_id = self.db.get_provisioned_id(self.guild.id, "channel", "verify")
        member_role_id = self.db.get_provisioned_id(self.guild.id, "role", "member")
        general_ch = self.guild.get_channel(general_id)
        verify_ch = self.guild.get_channel(verify_id)
        member_role = self.guild.get_role(member_role_id)

        self.assertFalse(general_ch.overwrites[self.guild.default_role].view_channel)
        self.assertTrue(general_ch.overwrites[member_role].view_channel)
        self.assertTrue(verify_ch.overwrites[self.guild.default_role].view_channel)
        self.assertFalse(verify_ch.overwrites[self.guild.default_role].send_messages)

        # Second run must be idempotent (zero new creations, edits existing panels)
        r2 = await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)
        self.assertEqual(r2.roles_created, 0)
        self.assertEqual(r2.categories_created, 0)
        self.assertEqual(r2.channels_created, 0)
        self.assertEqual(r2.roles_updated, len(build_server_blueprint(params).roles))
        self.assertEqual(verify_ch.messages[0].edit_count, 1)

        # Rollback cleans up bot-created entities
        pre_role_ids = {self.guild.default_role.id}
        summary = await self.provisioner.rollback(self.guild, self.db, operator_id=self.founder.id)
        self.assertEqual(summary["channels_deleted"], r1.channels_created)
        self.assertEqual(summary["categories_deleted"], r1.categories_created)
        self.assertEqual(summary["roles_deleted"], r1.roles_created)
        self.assertIsNone(self.db.get_guild_config(self.guild.id))
        self.assertIn(self.guild.default_role.id, pre_role_ids)

    async def test_non_founder_requires_consent_card(self):
        bot = SimpleNamespace(db=self.db, provisioner=self.provisioner)
        cog = SetupCog(bot)  # type: ignore[arg-type]
        inter = FakeInteraction(self.guild, self.admin, client=bot)
        await cog.kurulum.callback(cog, inter, hemen_uygula=True)
        # Provisioning must NOT run without founder consent
        self.assertIsNone(self.db.get_guild_config(self.guild.id))
        self.assertTrue(inter.response.messages[0]["embed"].title.startswith("🛡️ Kurucu Onayı"))

    async def test_member_join_and_verification_flow(self):
        params = SetupParams(preset="community", security_level="medium", brand_theme="monolith_white")
        await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)

        serve = ServeCog(SimpleNamespace(db=self.db))
        await serve.on_member_join(self.member)

        unverified_role = self.guild.get_role(self.db.get_provisioned_id(self.guild.id, "role", "unverified"))
        member_role = self.guild.get_role(self.db.get_provisioned_id(self.guild.id, "role", "member"))
        welcome_ch = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "welcome"))

        self.assertIn(unverified_role, self.member.roles)
        self.assertEqual(len(welcome_ch.messages), 1)
        self.assertIn("ASTRA COMMUNITY", welcome_ch.messages[0].embed.title)

        # Member clicks verification button
        vview = VerificationView(db=self.db)
        inter = FakeInteraction(self.guild, self.member, client=SimpleNamespace(db=self.db))
        await vview.verify_confirm.callback(inter)

        self.assertIn(member_role, self.member.roles)
        self.assertNotIn(unverified_role, self.member.roles)

    async def test_ticket_lifecycle_and_temp_voice_room(self):
        params = SetupParams(preset="community", security_level="medium")
        await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)

        inter = FakeInteraction(self.guild, self.member, client=SimpleNamespace(db=self.db))
        ticket_ch = await create_ticket_channel(inter, "destek", "Yardım Talebi", "Bot testi yapıyorum", self.db)
        self.assertIsNotNone(ticket_ch)
        assert ticket_ch is not None
        self.assertFalse(ticket_ch.overwrites[self.guild.default_role].view_channel)
        self.assertTrue(ticket_ch.overwrites[self.member].view_channel)

        # Duplicate ticket rejected
        inter_dup = FakeInteraction(self.guild, self.member, client=SimpleNamespace(db=self.db))
        dup = await create_ticket_channel(inter_dup, "destek", "İkinci", "Deneme", self.db)
        self.assertIsNone(dup)

        # Staff claims and closes ticket
        ctrl = TicketControlView(db=self.db)
        claim_inter = FakeInteraction(self.guild, self.founder, channel=ticket_ch, client=SimpleNamespace(db=self.db))
        await ctrl.claim_ticket.callback(claim_inter)
        self.assertEqual(self.db.get_ticket_by_channel(ticket_ch.id)["status"], "claimed")

        close_inter = FakeInteraction(self.guild, self.member, channel=ticket_ch, client=SimpleNamespace(db=self.db))
        await ctrl.close_ticket.callback(close_inter)
        self.assertTrue(ticket_ch.deleted)
        self.assertEqual(self.db.get_ticket_by_channel(ticket_ch.id)["status"], "closed")

        # Temporary voice generator
        serve = ServeCog(SimpleNamespace(db=self.db))
        creator = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "voice_creator"))
        await serve.on_voice_state_update(self.member, SimpleNamespace(channel=None), SimpleNamespace(channel=creator))
        temp_ch = self.member.moved_to
        self.assertIsNotNone(temp_ch)
        assert temp_ch is not None
        self.assertTrue(self.db.is_temp_voice(temp_ch.id))

        # Leaving empty temp room deletes it
        temp_ch.members.clear()
        await serve.on_voice_state_update(self.member, SimpleNamespace(channel=temp_ch), SimpleNamespace(channel=None))
        self.assertTrue(temp_ch.deleted)
        self.assertFalse(self.db.is_temp_voice(temp_ch.id))

    async def test_automod_policy_and_polls(self):
        # Low security allows invites
        ok, _, _ = evaluate_message_policy("discord.gg/test", "low", False, [1.0], 0, now=1.0)
        self.assertFalse(ok)

        # High security blocks invite with timeout and mention flood
        delete_inv, _, to_sec = evaluate_message_policy("join discord.gg/spam", "high", False, [1.0], 0, now=1.0)
        self.assertTrue(delete_inv)
        self.assertEqual(to_sec, 60)

        delete_flood, _, _ = evaluate_message_policy("hi", "medium", False, [1.0, 1.2, 1.3, 1.4, 1.5, 1.6], 0, now=1.6)
        self.assertTrue(delete_flood)

        # Staff bypasses Auto-Mod
        staff_del, _, _ = evaluate_message_policy("discord.gg/official", "high", True, [1.0], 10, now=1.0)
        self.assertFalse(staff_del)

        # Live on_message listener integration
        params = SetupParams(security_level="high")
        await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)
        mod = ModerationCog(SimpleNamespace(db=self.db))
        gen_ch = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "general"))
        bad_msg = FakeMessage(901, self.member, gen_ch, content="Check https://discord.gg/free")
        await mod.on_message(bad_msg)
        self.assertTrue(bad_msg.deleted)
        self.assertIsNotNone(self.member.timed_out_until)

        # Poll vote aggregation
        self.db.create_poll(self.guild.id, gen_ch.id, 4444, "Favori tema?", ["Dark", "White"], self.founder.id)
        updated = self.db.record_poll_vote(4444, self.member.id, 1)
        assert updated is not None
        embed = format_poll_embed(updated, "monolith_dark")
        self.assertIn("100%", embed.description)

    async def test_reputation_vip_milestone_and_thread_solver(self):
        params = SetupParams(preset="tech_dev", security_level="medium")
        await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)

        fake_tree = SimpleNamespace(add_command=lambda *a, **k: None, remove_command=lambda *a, **k: None)
        bot = SimpleNamespace(db=self.db, tree=fake_tree, get_guild=lambda gid: self.guild)
        comm = CommunityCog(bot)  # type: ignore[arg-type]
        helper = FakeMember(666, "HelperDev", self.guild)

        # Self-thank is blocked
        self_inter = FakeInteraction(self.guild, self.member, client=bot)
        await comm.tesekkur.callback(comm, self_inter, uye=self.member, sebep="Kendime")
        self.assertEqual(self.db.get_member_stats(self.guild.id, self.member.id)["reputation"], 0)

        # Valid kudos awards +1 rep and enforces cooldown for same giver -> receiver pair
        k1 = FakeInteraction(self.guild, self.member, client=bot)
        await comm.tesekkur.callback(comm, k1, uye=helper, sebep="Asyncio hatasını çözdü")
        self.assertEqual(self.db.get_member_stats(self.guild.id, helper.id)["reputation"], 1)

        k_cool = FakeInteraction(self.guild, self.member, client=bot)
        await comm.tesekkur.callback(comm, k_cool, uye=helper, sebep="Tekrar")
        self.assertEqual(self.db.get_member_stats(self.guild.id, helper.id)["reputation"], 1)
        self.assertIn("beklemelisin", k_cool.response.messages[0]["content"])

        # Seed reputation to 8, then solve a help thread (+2 rep -> hits 10 VIP milestone!)
        self.db.add_reputation(self.guild.id, self.founder.id, helper.id, amount=7, source="seed", reason="Önceki katkılar")
        help_thread = FakeChannel(self.guild._next_id(), "SQLite kilit hatası", self.guild, kind="thread")
        help_thread.owner_id = self.member.id
        self.guild._channels.append(help_thread)

        solve_inter = FakeInteraction(self.guild, self.member, channel=help_thread, client=bot)
        await comm.cozuldu.callback(comm, solve_inter, yardimci=helper, ozet="WAL modu aktif edildi.")
        self.assertTrue(help_thread.archived)
        self.assertTrue(help_thread.name.startswith("[ÇÖZÜLDÜ]"))

        stats = self.db.get_member_stats(self.guild.id, helper.id)
        self.assertEqual(stats["reputation"], 10)
        self.assertEqual(stats["solutions"], 1)

        vip_role = self.guild.get_role(self.db.get_provisioned_id(self.guild.id, "role", "vip"))
        self.assertIn(vip_role, helper.roles)

        # Leaderboard lists helper at #1
        lb_inter = FakeInteraction(self.guild, self.member, client=bot)
        await comm.liderlik.callback(comm, lb_inter)
        self.assertIn(str(helper.id), lb_inter.response.messages[0]["embed"].description)

    async def test_starboard_suggestions_tags_reminders_bookmark_and_raid(self):
        params = SetupParams(preset="community", security_level="high")
        await self.provisioner.execute(self.guild, params, self.db, operator_id=self.founder.id)

        fake_tree = SimpleNamespace(add_command=lambda *a, **k: None, remove_command=lambda *a, **k: None)
        bot = SimpleNamespace(
            db=self.db,
            tree=fake_tree,
            get_guild=lambda gid: self.guild if gid == self.guild.id else None,
            get_channel=self.guild.get_channel,
            get_user=lambda uid: self.member if uid == self.member.id else None,
        )
        comm = CommunityCog(bot)  # type: ignore[arg-type]

        # 1. Starboard curation (ignores self-star, posts at 3 external stars, edits on 4th)
        gen_ch = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "general"))
        showcase_ch = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "showcase"))
        post = FakeMessage(7001, self.member, gen_ch, content="Yeni Monolith Ink pixel shader!")
        gen_ch.messages.append(post)

        u1 = FakeMember(101, "U1", self.guild)
        u2 = FakeMember(102, "U2", self.guild)
        u3 = FakeMember(103, "U3", self.guild)
        u4 = FakeMember(104, "U4", self.guild)

        class _FakeReaction:
            def __init__(self, emoji, reactors):
                self.emoji = emoji
                self._reactors = reactors
                self.count = len(reactors)

            def users(self):
                return _HistoryIter(self._reactors)

        # Only author + 2 others = 2 valid stars (< 3 threshold -> not posted)
        post.reactions = [_FakeReaction("⭐", [self.member, u1, u2])]
        payload = SimpleNamespace(guild_id=self.guild.id, channel_id=gen_ch.id, message_id=post.id, user_id=u2.id, emoji="⭐")
        await comm.on_raw_reaction_add(payload)  # type: ignore[arg-type]
        self.assertEqual(len(showcase_ch.messages), 0)

        # 3rd external star triggers showcase post
        post.reactions = [_FakeReaction("⭐", [self.member, u1, u2, u3])]
        payload.user_id = u3.id
        await comm.on_raw_reaction_add(payload)  # type: ignore[arg-type]
        self.assertEqual(len(showcase_ch.messages), 1)
        self.assertIn("3 Yıldız", showcase_ch.messages[0].embed.title)

        # 4th external star updates existing showcase card instead of duplicating
        post.reactions = [_FakeReaction("⭐", [self.member, u1, u2, u3, u4])]
        payload.user_id = u4.id
        await comm.on_raw_reaction_add(payload)  # type: ignore[arg-type]
        self.assertEqual(len(showcase_ch.messages), 1)
        self.assertIn("4 Yıldız", showcase_ch.messages[0].embed.title)

        # 2. Suggestions + Voting + Auto-Thread + Staff Status Update
        ideas_ch = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "ideas"))
        sug_inter = FakeInteraction(self.guild, self.member, channel=gen_ch, client=bot)
        await comm.oneri.callback(comm, sug_inter, baslik="Haftalık Code Jam", detay="Her cumartesi 2 saatlik mini hackathon yapalım.")
        self.assertEqual(len(ideas_ch.messages), 1)
        sug_msg = ideas_ch.messages[0]
        self.assertIsNotNone(sug_msg.created_thread)

        vote_view = SuggestionVoteView(db=self.db)
        v_inter = FakeInteraction(self.guild, u1, channel=ideas_ch, message=sug_msg, client=bot)
        await vote_view.btn_up.callback(v_inter)
        sug_data = self.db.get_suggestion_by_message(sug_msg.id)
        self.assertEqual(len(sug_data["upvotes"]), 2)

        st_inter = FakeInteraction(self.guild, self.founder, channel=ideas_ch, client=bot)
        await comm.oneri_durum.callback(comm, st_inter, no=sug_data["suggestion_id"], durum="approved", notu="Bu hafta başlıyoruz!")
        self.assertIn("Onaylandı", sug_msg.embed.fields[1].value)

        # 3. Knowledge Base Tags & Duration / Reminders
        t_add = FakeInteraction(self.guild, self.founder, channel=gen_ch, client=bot)
        await comm.etiket_ekle.callback(comm, t_add, ad="warp", baslik="Cloudflare WARP Kurulumu", icerik="WARP tam tünel modunu açın.")
        t_show = FakeInteraction(self.guild, self.member, channel=gen_ch, client=bot)
        await comm.etiket_goster.callback(comm, t_show, ad="warp", hedef=u1)
        self.assertIn("Cloudflare WARP", t_show.response.messages[0]["embed"].title)
        self.assertEqual(self.db.get_tag(self.guild.id, "warp")["uses"], 1)

        self.assertEqual(parse_duration_seconds("1sa30dk"), 5400)
        self.assertEqual(parse_duration_seconds("45m"), 2700)
        self.assertIsNone(parse_duration_seconds("3s"))  # < 10s rejected
        rem_id = self.db.create_reminder(self.guild.id, gen_ch.id, self.member.id, "PR kontrol et", due_at=100)
        due = self.db.pop_due_reminders(now_ts=150)
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]["reminder_id"], rem_id)
        self.assertEqual(len(self.db.pop_due_reminders(now_ts=150)), 0)

        # 4. Bookmark Context Menu (DM success + closed-DM ephemeral fallback)
        bm_inter = FakeInteraction(self.guild, self.member, channel=gen_ch, client=bot)
        await comm.bookmark_context_menu(bm_inter, post)  # type: ignore[arg-type]
        self.assertEqual(len(self.member.dms), 1)

        self.member.block_dm = True
        bm_closed = FakeInteraction(self.guild, self.member, channel=gen_ch, client=bot)
        await comm.bookmark_context_menu(bm_closed, post)  # type: ignore[arg-type]
        self.assertTrue(bm_closed.response.messages[0]["ephemeral"])
        self.assertIsNotNone(bm_closed.response.messages[0]["embed"])

        # 5. VoiceMaster room controls & Anti-Raid Join-Spike Shield
        serve = ServeCog(bot)  # type: ignore[arg-type]
        creator = self.guild.get_channel(self.db.get_provisioned_id(self.guild.id, "channel", "voice_creator"))
        await serve.on_voice_state_update(self.member, SimpleNamespace(channel=None), SimpleNamespace(channel=creator))
        temp_vc = self.member.moved_to
        assert temp_vc is not None
        self.member.voice = SimpleNamespace(channel=temp_vc)
        # Control card was sent automatically inside temp voice channel
        self.assertEqual(len(temp_vc.messages), 1)

        vc_ctrl = TempVoiceControlView(db=self.db)
        lock_inter = FakeInteraction(self.guild, self.member, channel=temp_vc, client=bot)
        await vc_ctrl.lock_room.callback(lock_inter)
        member_role = self.guild.get_role(self.db.get_provisioned_id(self.guild.id, "role", "member"))
        self.assertFalse(temp_vc.overwrites[member_role].connect)

        lim_inter = FakeInteraction(self.guild, self.member, channel=temp_vc, client=bot)
        await comm.ses_limit.callback(comm, lim_inter, kisi=4)
        self.assertEqual(temp_vc.user_limit, 4)

        # Anti-Raid detector triggers on 5 joins within 12s under high security
        is_spike, cnt = evaluate_raid_spike([10.0, 11.0, 12.0, 13.0, 14.0], "high", now=14.5)
        self.assertTrue(is_spike)
        self.assertEqual(cnt, 5)
        mod = ModerationCog(bot)  # type: ignore[arg-type]
        for idx in range(5):
            raider = FakeMember(8000 + idx, f"Raider{idx}", self.guild)
            await mod.on_member_join(raider)  # type: ignore[arg-type]
        self.assertIn(self.guild.id, mod._raid_shield_guilds)

        off_inter = FakeInteraction(self.guild, self.founder, channel=gen_ch, client=bot)
        await mod.raid_kalkan.callback(mod, off_inter, durum="kapali")
        self.assertNotIn(self.guild.id, mod._raid_shield_guilds)


if __name__ == "__main__":
    unittest.main()
