# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""AntiNuke — real-time protection against server nukes (audit-log based).

Commands
  antinuke enable | disable
  quarantine <user> [reason]  |  unquarantine <user>

How it works
  * Every dangerous action (channel/role delete or create, ban, kick, webhook create,
    bot add, dangerous permission grants ...) is read from the audit log.
  * Server owner, whitelisted users and the bot itself are trusted. Everybody else is
    counted per action inside a time window; when the limit is reached the user is
    punished (quarantine by default) and everything they did in that window is rolled back.
  * Quarantine = all roles removed (saved) + the "[Z+] Quarantine" role that can't see or
    talk anywhere. `unquarantine` gives the saved roles back.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque
from typing import Optional

import discord
from discord.ext import commands

import config
from core import ui

log = logging.getLogger("zarks.antinuke")

QROLE_NAME = "[Z+] Quarantine"
LOG_NAME = "antinuke-log"
A = discord.AuditLogAction

# key -> (audit action, default limit, default window seconds)
ACTIONS: dict[str, tuple[discord.AuditLogAction, int, int]] = {
    "channel_create": (A.channel_create, 3, 60),
    "channel_delete": (A.channel_delete, 2, 60),
    "role_create":    (A.role_create,    3, 60),
    "role_delete":    (A.role_delete,    2, 60),
    "ban":            (A.ban,            3, 60),
    "kick":           (A.kick,           3, 60),
    "webhook_create": (A.webhook_create, 2, 60),
    "emoji_delete":   (A.emoji_delete,   3, 60),
    "guild_update":   (A.guild_update,   3, 60),
}
# always punished on the very first time
IMMEDIATE = {"bot_add", "role_perm", "role_grant", "prune"}
LABELS = {
    "channel_create": "Channel create", "channel_delete": "Channel delete",
    "role_create": "Role create", "role_delete": "Role delete", "ban": "Mass ban",
    "kick": "Mass kick", "webhook_create": "Webhook create", "emoji_delete": "Emoji delete",
    "guild_update": "Server update", "bot_add": "Unauthorised bot add",
    "role_perm": "Dangerous role permission edit", "role_grant": "Dangerous role grant",
    "prune": "Member prune",
}
DANGEROUS = ("administrator", "manage_guild", "manage_roles", "manage_channels",
             "ban_members", "kick_members", "manage_webhooks")
PUNISHMENTS = ("quarantine", "ban", "kick")

Q_DENY = dict(
    view_channel=False, send_messages=False, send_messages_in_threads=False,
    create_public_threads=False, create_private_threads=False, add_reactions=False,
    connect=False, speak=False, use_application_commands=False,
)


# ---------------------------------------------------------------- UI helpers
class Confirm(discord.ui.View):
    def __init__(self, author_id: int, style: discord.ButtonStyle):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.result: Optional[bool] = None
        self.message: Optional[discord.Message] = None
        self.confirm_btn.style = style

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message("This isn't your confirmation.", ephemeral=True)
            return False
        return True

    async def _finish(self, i: discord.Interaction, value: bool):
        self.result = value
        for c in self.children:
            c.disabled = True
        await i.response.edit_message(view=self)
        self.stop()

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm_btn(self, i: discord.Interaction, _):
        await self._finish(i, True)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_btn(self, i: discord.Interaction, _):
        await self._finish(i, False)

    async def on_timeout(self):
        for c in self.children:
            c.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Progress:
    """The live 'Antinuke Setup' checklist (edited step by step, like the original)."""

    def __init__(self, bot, msg: discord.Message):
        self.bot, self.msg = bot, msg
        self.items: list[list] = []  # [state, text]  state: run | ok | fail
        self.reason = ""

    def _render(self) -> discord.Embed:
        ico = self.bot.ico
        lines = []
        for state, text in self.items:
            mark = {"ok": ico.get("success"), "fail": ico.get("error"), "run": ico.get("loading") or "⏳"}[state]
            lines.append(f"{mark} **{text}**" if state != "run" else f"{mark} {text}")
        if self.reason:
            lines.append(self.reason)
        e = discord.Embed(title="Antinuke Setup", description="\n".join(lines), color=config.COLOR)
        return e

    async def push(self):
        try:
            await self.msg.edit(embed=self._render())
        except discord.HTTPException:
            pass

    async def step(self, text: str):
        self.items.append(["run", text])
        await self.push()

    async def done(self, text: Optional[str] = None):
        self.items[-1][0] = "ok"
        if text:
            self.items[-1][1] = text
        await self.push()

    async def fail(self, reason: str):
        self.items[-1][0] = "fail"
        self.reason = f"> **Reason:** {reason}"
        await self.push()


# ---------------------------------------------------------------- the cog
class AntiNuke(commands.Cog):
    category = "antinuke"

    def __init__(self, bot):
        self.bot = bot
        self.track: dict[tuple, deque] = defaultdict(deque)   # (gid, uid, key) -> (ts, target_id)
        self.punished: dict[tuple, float] = {}                # (gid, uid) -> ts
        self.snap_ch: dict[int, dict] = {}
        self.snap_role: dict[int, dict] = {}
        self.setup_locks: set[int] = set()

    # ------------------------------------------------------------ storage
    def cfg(self, gid: int) -> dict:
        d = self.bot.store.ns("antinuke").setdefault(str(gid), {})
        d.setdefault("enabled", False)
        d.setdefault("whitelist", [])
        d.setdefault("punishment", "quarantine")
        d.setdefault("limits", {})
        return d

    def save(self):
        self.bot.store.save()

    def qstore(self, gid: int) -> dict:
        return self.bot.store.ns("antinuke_q").setdefault(str(gid), {})

    def limit_for(self, gid: int, key: str) -> tuple[int, int]:
        if key in IMMEDIATE:
            return 1, 60
        _, lim, win = ACTIONS[key]
        o = self.cfg(gid)["limits"].get(key)
        if o:
            return int(o[0]), int(o[1])
        return lim, win

    def qrole(self, guild: discord.Guild) -> Optional[discord.Role]:
        rid = self.cfg(guild.id).get("role_id")
        r = guild.get_role(rid) if rid else None
        return r or discord.utils.get(guild.roles, name=QROLE_NAME)

    def logchan(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        cid = self.cfg(guild.id).get("log_id")
        c = guild.get_channel(cid) if cid else None
        return c if isinstance(c, discord.TextChannel) else None

    def trusted(self, guild: discord.Guild, uid: int) -> bool:
        return (uid == guild.owner_id or uid == self.bot.user.id
                or uid in self.cfg(guild.id)["whitelist"])

    # ------------------------------------------------------------ snapshots
    @staticmethod
    def _snap_channel(ch: discord.abc.GuildChannel) -> dict:
        return {
            "id": ch.id, "name": ch.name, "type": ch.type.value, "position": ch.position,
            "category": ch.category_id,
            "topic": getattr(ch, "topic", None), "nsfw": getattr(ch, "nsfw", False),
            "slow": getattr(ch, "slowmode_delay", 0),
            "bitrate": getattr(ch, "bitrate", None), "limit": getattr(ch, "user_limit", 0),
            "ow": [[t.id, isinstance(t, discord.Role), p[0].value, p[1].value]
                   for t, o in ch.overwrites.items() for p in [o.pair()]],
        }

    @staticmethod
    def _snap_role(r: discord.Role) -> dict:
        return {"id": r.id, "name": r.name, "color": r.colour.value, "perms": r.permissions.value,
                "hoist": r.hoist, "mention": r.mentionable, "position": r.position}

    def snapshot_guild(self, guild: discord.Guild):
        for ch in guild.channels:
            self.snap_ch[ch.id] = self._snap_channel(ch)
        for r in guild.roles:
            if not r.is_default() and not r.managed:
                self.snap_role[r.id] = self._snap_role(r)

    @commands.Cog.listener()
    async def on_ready(self):
        for g in self.bot.guilds:
            if self.cfg(g.id)["enabled"]:
                self.snapshot_guild(g)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, ch):
        if not self.cfg(ch.guild.id)["enabled"]:
            return
        self.snap_ch[ch.id] = self._snap_channel(ch)
        role = self.qrole(ch.guild)
        if role:
            try:
                await ch.set_permissions(role, reason="AntiNuke: quarantine lock", **Q_DENY)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        if self.cfg(after.guild.id)["enabled"]:
            self.snap_ch[after.id] = self._snap_channel(after)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role):
        if self.cfg(role.guild.id)["enabled"] and not role.managed:
            self.snap_role[role.id] = self._snap_role(role)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before, after):
        if self.cfg(after.guild.id)["enabled"] and not after.managed:
            self.snap_role[after.id] = self._snap_role(after)

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member):
        """A quarantined user that leaves and re-joins stays quarantined."""
        if str(m.id) in self.qstore(m.guild.id):
            role = self.qrole(m.guild)
            if role:
                try:
                    await m.add_roles(role, reason="AntiNuke: still quarantined")
                except discord.HTTPException:
                    pass

    # ------------------------------------------------------------ logging
    async def send_log(self, guild: discord.Guild, title: str, desc: str, color: int = config.COLOR):
        ch = self.logchan(guild)
        if not ch:
            return
        try:
            await ch.send(embed=discord.Embed(title=title, description=desc, color=color,
                                              timestamp=discord.utils.utcnow()))
        except discord.HTTPException:
            pass

    # ------------------------------------------------------------ quarantine core
    async def quarantine(self, guild: discord.Guild, member: discord.Member, reason: str) -> Optional[str]:
        """Returns None on success, otherwise an error string."""
        role = self.qrole(guild)
        if not role:
            return "Quarantine role is missing. Run `antinuke enable` once."
        me = guild.me
        if member.top_role >= me.top_role and member.id != guild.owner_id:
            return "That user's top role is higher than (or equal to) mine."
        saved = [r.id for r in member.roles
                 if not r.is_default() and not r.managed and r != role and r < me.top_role]
        q = self.qstore(guild.id)
        if str(member.id) not in q:
            q[str(member.id)] = saved
            self.save()
        try:
            keep = [r for r in member.roles if r.is_default() or r.managed or r >= me.top_role]
            await member.edit(roles=keep + [role], reason=f"AntiNuke quarantine: {reason}"[:512])
        except discord.HTTPException as e:
            q.pop(str(member.id), None)
            self.save()
            return f"Discord refused: {e.text or e.status}"
        return None

    async def unquarantine(self, guild: discord.Guild, member: discord.Member, reason: str) -> Optional[str]:
        role = self.qrole(guild)
        q = self.qstore(guild.id)
        saved = q.pop(str(member.id), [])
        self.save()
        me = guild.me
        restore = [r for rid in saved if (r := guild.get_role(rid)) and r < me.top_role]
        try:
            keep = [r for r in member.roles if r != role]
            await member.edit(roles=list({r.id: r for r in keep + restore}.values()),
                              reason=f"AntiNuke unquarantine: {reason}"[:512])
        except discord.HTTPException as e:
            return f"Discord refused: {e.text or e.status}"
        return None

    async def punish(self, guild: discord.Guild, uid: int, reason: str) -> str:
        mode = self.cfg(guild.id)["punishment"]
        member = guild.get_member(uid)
        if member is None:
            try:
                member = await guild.fetch_member(uid)
            except discord.HTTPException:
                member = None
        try:
            if member is None:
                await guild.ban(discord.Object(id=uid), reason=reason[:512])
                return "banned (user already left)"
            if member.bot and mode == "quarantine":
                mode = "kick"
            if mode == "ban":
                await guild.ban(member, reason=reason[:512], delete_message_days=0)
                return "banned"
            if mode == "kick":
                await guild.kick(member, reason=reason[:512])
                return "kicked"
            err = await self.quarantine(guild, member, reason)
            if err is None:
                return "quarantined"
            await guild.ban(member, reason=reason[:512], delete_message_days=0)  # fallback
            return f"banned (quarantine failed: {err})"
        except discord.HTTPException as e:
            return f"FAILED ({e.text or e.status})"

    # ------------------------------------------------------------ rollback
    async def rollback(self, guild: discord.Guild, key: str, tid: int):
        try:
            if key in ("channel_create", "role_create"):
                obj = guild.get_channel(tid) if key == "channel_create" else guild.get_role(tid)
                if obj:
                    await obj.delete(reason="AntiNuke: rollback")
            elif key == "channel_delete":
                await self.recreate_channel(guild, tid)
            elif key == "role_delete":
                await self.recreate_role(guild, tid)
            elif key == "ban":
                await guild.unban(discord.Object(id=tid), reason="AntiNuke: rollback")
            elif key == "webhook_create":
                for w in await guild.webhooks():
                    if w.id == tid:
                        await w.delete(reason="AntiNuke: rollback")
            elif key == "bot_add":
                m = guild.get_member(tid)
                if m:
                    await guild.kick(m, reason="AntiNuke: unauthorised bot")
        except discord.HTTPException as e:
            log.warning("rollback %s %s failed: %s", key, tid, e)

    async def recreate_channel(self, guild: discord.Guild, cid: int):
        s = self.snap_ch.get(cid)
        if not s:
            return
        ow = {}
        for tid, is_role, a, d in s["ow"]:
            tgt = guild.get_role(tid) if is_role else guild.get_member(tid)
            if tgt:
                ow[tgt] = discord.PermissionOverwrite.from_pair(discord.Permissions(a), discord.Permissions(d))
        cat = guild.get_channel(s["category"]) if s["category"] else None
        kw = dict(name=s["name"], overwrites=ow, reason="AntiNuke: rollback")
        t = s["type"]
        if t == 4:
            new = await guild.create_category(**kw)
        elif t in (2, 13):
            br = min(s["bitrate"] or 64000, guild.bitrate_limit)
            new = await guild.create_voice_channel(category=cat, bitrate=br, user_limit=s["limit"] or 0, **kw)
        else:
            new = await guild.create_text_channel(category=cat, topic=s["topic"], nsfw=bool(s["nsfw"]),
                                                  slowmode_delay=s["slow"] or 0, **kw)
        try:
            await new.edit(position=s["position"])
        except discord.HTTPException:
            pass
        # children of a deleted category are orphaned by Discord: re-attach them
        if t == 4:
            for ch in guild.channels:
                sn = self.snap_ch.get(ch.id)
                if sn and sn["category"] == cid and ch.category_id != new.id:
                    try:
                        await ch.edit(category=new)
                    except discord.HTTPException:
                        pass
        for k, v in list(self.snap_ch.items()):
            if v["category"] == cid:
                v["category"] = new.id
        self.snap_ch.pop(cid, None)
        self.snap_ch[new.id] = self._snap_channel(new)

    async def recreate_role(self, guild: discord.Guild, rid: int):
        s = self.snap_role.get(rid)
        if not s:
            return
        new = await guild.create_role(name=s["name"], colour=discord.Colour(s["color"]),
                                      permissions=discord.Permissions(s["perms"]), hoist=s["hoist"],
                                      mentionable=s["mention"], reason="AntiNuke: rollback")
        try:
            await new.edit(position=max(1, min(s["position"], guild.me.top_role.position - 1)))
        except discord.HTTPException:
            pass
        self.snap_role.pop(rid, None)
        self.snap_role[new.id] = self._snap_role(new)

    # ------------------------------------------------------------ detection
    def record(self, gid: int, uid: int, key: str, tid: int, window: int) -> list[int]:
        dq = self.track[(gid, uid, key)]
        now = time.time()
        while dq and now - dq[0][0] > window:
            dq.popleft()
        dq.append((now, tid))
        return [t for _, t in dq]

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry):
        guild = entry.guild
        if guild is None or not self.cfg(guild.id)["enabled"]:
            return
        uid = entry.user_id
        if uid is None or self.trusted(guild, uid):
            return

        act, key = entry.action, None
        tid = getattr(entry.target, "id", None)
        for k, (a, _, _) in ACTIONS.items():
            if act == a:
                key = k
                break
        if act == A.bot_add:
            key = "bot_add"
        elif act == A.member_prune:
            key, tid = "prune", 0
        elif act == A.role_update:
            before = getattr(entry.before, "permissions", None)
            after = getattr(entry.after, "permissions", None)
            if before is not None and after is not None and any(
                    getattr(after, p) and not getattr(before, p) for p in DANGEROUS):
                key = "role_perm"
                role = guild.get_role(tid)
                if role:
                    try:
                        await role.edit(permissions=before, reason="AntiNuke: revert dangerous permissions")
                    except discord.HTTPException:
                        pass
        elif act == A.member_role_update:
            added = [guild.get_role(r.id) for r in getattr(entry.after, "roles", [])]
            bad = [r for r in added if r and any(getattr(r.permissions, p) for p in DANGEROUS)]
            if bad:
                key = "role_grant"
                m = guild.get_member(tid)
                if m:
                    try:
                        await m.remove_roles(*bad, reason="AntiNuke: dangerous role grant")
                    except discord.HTTPException:
                        pass
        if key is None or tid is None:
            return

        # already punished -> just undo whatever they are still doing
        if time.time() - self.punished.get((guild.id, uid), 0) < 60:
            await self.rollback(guild, key, tid)
            return

        limit, window = self.limit_for(guild.id, key)
        ids = self.record(guild.id, uid, key, tid, window)
        if len(ids) < limit:
            await self.send_log(guild, "⚠️ AntiNuke warning",
                                f"<@{uid}> did **{LABELS[key]}** ({len(ids)}/{limit} in {window}s).",
                                0xF1C40F)
            return

        self.punished[(guild.id, uid)] = time.time()
        reason = f"AntiNuke: {LABELS[key]} limit reached"
        result = await self.punish(guild, uid, reason)
        for t in ids:
            await self.rollback(guild, key, t)
        self.track[(guild.id, uid, key)].clear()
        await self.send_log(
            guild, "🚨 AntiNuke triggered",
            f"**User:** <@{uid}> (`{uid}`)\n**Action:** {LABELS[key]} ×{len(ids)}\n"
            f"**Punishment:** {result}\n**Rollback:** attempted for {len(ids)} item(s)", 0xE74C3C)

    # ------------------------------------------------------------ permission gates
    async def owner_gate(self, ctx: commands.Context) -> bool:
        if not ctx.guild:
            await ctx.reply(embed=ui.err("This command only works in a server."), mention_author=False)
            return False
        if ctx.author.id == ctx.guild.owner_id or await self.bot.is_owner(ctx.author):
            return True
        await ctx.reply(embed=ui.err("Only the **server owner** can use this command."), mention_author=False)
        return False

    async def trusted_gate(self, ctx: commands.Context) -> bool:
        if not ctx.guild:
            await ctx.reply(embed=ui.err("This command only works in a server."), mention_author=False)
            return False
        if self.trusted(ctx.guild, ctx.author.id) or await self.bot.is_owner(ctx.author):
            return True
        await ctx.reply(embed=ui.err("Only the **server owner** or **whitelisted** users can use this command."),
                        mention_author=False)
        return False

    # ------------------------------------------------------------ commands: antinuke
    @commands.hybrid_group(name="antinuke", description="AntiNuke protection", invoke_without_command=True,
                           aliases=["an"])
    async def antinuke(self, ctx: commands.Context):
        await ui.group_help(ctx)

    @antinuke.command(name="enable", description="Set up and enable AntiNuke")
    async def an_enable(self, ctx: commands.Context):
        if not await self.owner_gate(ctx):
            return
        guild = ctx.guild
        if guild.id in self.setup_locks:
            return await ctx.reply(embed=ui.err("Setup is already running."), mention_author=False)
        if ctx.interaction:
            await ctx.defer()
        cfg = self.cfg(guild.id)
        if cfg["enabled"]:
            return await ctx.reply(embed=ui.info("**Anti-Nuke is already enabled.**"),
                                   mention_author=False)

        self.setup_locks.add(guild.id)
        try:
            await self._setup(ctx, guild, cfg)
        finally:
            self.setup_locks.discard(guild.id)

    async def _setup(self, ctx, guild: discord.Guild, cfg: dict):
        msg = await ctx.reply(embed=discord.Embed(title="Antinuke Setup", description="⏳ Starting…",
                                                  color=config.COLOR), mention_author=False)
        p = Progress(self.bot, msg)
        me = guild.me
        sleep = lambda: asyncio.sleep(0.6)

        # 1 ── explore server
        await p.step("Explore Server.")
        need = ["manage_roles", "manage_channels", "view_audit_log", "ban_members", "kick_members",
                "manage_webhooks"]
        if not me.guild_permissions.administrator:
            missing = [n.replace("_", " ").title() for n in need if not getattr(me.guild_permissions, n)]
            if missing:
                return await p.fail("Give me these permissions (or Administrator): " + ", ".join(f"`{m}`" for m in missing))
        above = [r for r in guild.roles if not r.is_default() and not r.managed and r > me.top_role]
        if above:
            shown = ", ".join(r.mention for r in sorted(above, key=lambda r: -r.position)[:12])
            more = f" … and {len(above) - 12} more" if len(above) > 12 else ""
            return await p.fail(f"Move the bot role above:\n{shown}{more}")
        await sleep()
        await p.done()

        # 2 ── quarantine role
        await p.step(f"Create **{QROLE_NAME}** role.")
        role = self.qrole(guild)
        try:
            if role is None:
                role = await guild.create_role(name=QROLE_NAME, colour=discord.Colour(0xF1C40F),
                                               permissions=discord.Permissions.none(),
                                               reason="AntiNuke setup")
            try:
                await role.edit(position=max(1, me.top_role.position - 1))
            except discord.HTTPException:
                pass
        except discord.HTTPException as e:
            return await p.fail(f"Could not create the role ({e.text or e.status}).")
        cfg["role_id"] = role.id
        await p.done(f"Create {role.mention} role.")

        # 3 ── lock it in every channel
        await p.step(f"Configure {role.mention} in all channels.")
        bad = 0
        for ch in guild.channels:
            try:
                await ch.set_permissions(role, reason="AntiNuke setup", **Q_DENY)
            except discord.HTTPException:
                bad += 1
        await p.done()

        # 4 ── log channel
        await p.step(f"Setup **#{LOG_NAME}**.")
        logc = self.logchan(guild) or discord.utils.get(guild.text_channels, name=LOG_NAME)
        try:
            if logc is None:
                ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
                      me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True)}
                owner = guild.owner or await guild.fetch_member(guild.owner_id)
                ow[owner] = discord.PermissionOverwrite(view_channel=True, send_messages=False)
                logc = await guild.create_text_channel(LOG_NAME, overwrites=ow, reason="AntiNuke setup")
        except discord.HTTPException as e:
            return await p.fail(f"Could not create the log channel ({e.text or e.status}).")
        cfg["log_id"] = logc.id
        await p.done(f"Setup {logc.mention}.")

        # 5 ── whitelist
        await p.step("Protect owner whitelist.")
        if guild.owner_id not in cfg["whitelist"]:
            cfg["whitelist"].append(guild.owner_id)
        await sleep()
        await p.done()

        # 6 ── defaults
        await p.step("Apply protection defaults.")
        cfg["limits"] = {}
        cfg["punishment"] = "quarantine"
        await sleep()
        await p.done()

        # 7 ── activate
        await p.step("Activate Anti-Nuke.")
        cfg["enabled"] = True
        self.snapshot_guild(guild)
        self.save()
        await sleep()
        await p.done()

        # 8 ── verify
        await p.step("Verify setup.")
        problems = []
        if not guild.get_role(cfg["role_id"]):
            problems.append("quarantine role missing")
        if not guild.get_channel(cfg["log_id"]):
            problems.append("log channel missing")
        if not me.guild_permissions.view_audit_log and not me.guild_permissions.administrator:
            problems.append("no access to the audit log")
        if problems:
            cfg["enabled"] = False
            self.save()
            return await p.fail(", ".join(problems).capitalize() + ".")
        await sleep()
        await p.done()

        # 9 ── done
        await p.step("Complete !!")
        await p.done()
        await self.send_log(guild, "🛡️ AntiNuke enabled",
                            f"Enabled by {ctx.author.mention}.\nPunishment: **{cfg['punishment']}**.", 0x2ECC71)

    @antinuke.command(name="disable", description="Disable AntiNuke")
    async def an_disable(self, ctx: commands.Context):
        if not await self.owner_gate(ctx):
            return
        cfg = self.cfg(ctx.guild.id)
        if not cfg["enabled"]:
            return await ctx.reply(embed=ui.err("Anti-Nuke is not enabled."), mention_author=False)
        cfg["enabled"] = False
        self.save()
        await self.send_log(ctx.guild, "🛑 AntiNuke disabled", f"Disabled by {ctx.author.mention}.", 0xE74C3C)
        await ctx.reply(embed=ui.ok("Anti-Nuke disabled successfully."), mention_author=False)

    # ------------------------------------------------------------ quarantine / unquarantine
    @commands.hybrid_command(name="quarantine", description="Strip a user's roles and lock them out")
    @commands.guild_only()
    async def quarantine_cmd(self, ctx: commands.Context, user: Optional[discord.Member] = None, *,
                             reason: Optional[str] = None):
        if not await self.trusted_gate(ctx):
            return
        p = self.bot.prefix_for(ctx.guild)
        if user is None:
            return await ctx.reply(embed=ui.info(f"**Usage:** `{p}quarantine <user> [reason]`"), mention_author=False)
        g = ctx.guild
        reason = reason or "No reason provided"
        if user.id == ctx.author.id:
            return await ctx.reply(embed=ui.err("You can't quarantine yourself."), mention_author=False)
        if user.id == self.bot.user.id:
            return await ctx.reply(embed=ui.err("I can't quarantine myself."), mention_author=False)
        if user.id == g.owner_id:
            return await ctx.reply(embed=ui.err("You can't quarantine the server owner."), mention_author=False)
        if ctx.author.id != g.owner_id and user.top_role >= ctx.author.top_role:
            return await ctx.reply(embed=ui.err(f"You can't quarantine {user.mention} — their top role is higher than (or equal to) yours."),
                                   mention_author=False)
        role = self.qrole(g)
        if not role:
            return await ctx.reply(embed=ui.err("Quarantine role not found. Run `antinuke enable` first."),
                                   mention_author=False)
        if str(user.id) in self.qstore(g.id) or role in user.roles:
            return await ctx.reply(embed=ui.err(f"{user.mention} is already quarantined."), mention_author=False)

        view = Confirm(ctx.author.id, discord.ButtonStyle.danger)
        view.message = await ctx.reply(
            embed=ui.info(f"Are you sure you want to quarantine {user.mention}?\n**Reason:** {reason}"),
            view=view, mention_author=False)
        await view.wait()
        if not view.result:
            return
        err = await self.quarantine(g, user, f"{reason} (by {ctx.author})")
        if err:
            return await view.message.edit(embed=ui.err(err), view=None)
        await view.message.edit(embed=ui.ok(f"Successfully quarantined {user.mention}"), view=None)
        await self.send_log(g, "🔒 User quarantined",
                            f"**User:** {user.mention}\n**By:** {ctx.author.mention}\n**Reason:** {reason}")

    @commands.hybrid_command(name="unquarantine", description="Release a quarantined user")
    @commands.guild_only()
    async def unquarantine_cmd(self, ctx: commands.Context, user: Optional[discord.Member] = None):
        if not await self.trusted_gate(ctx):
            return
        p = self.bot.prefix_for(ctx.guild)
        if user is None:
            return await ctx.reply(embed=ui.info(f"**Usage:** `{p}unquarantine <user>`"), mention_author=False)
        g = ctx.guild
        role = self.qrole(g)
        if str(user.id) not in self.qstore(g.id) and not (role and role in user.roles):
            return await ctx.reply(embed=ui.err(f"{user.mention} is not currently quarantined."), mention_author=False)

        view = Confirm(ctx.author.id, discord.ButtonStyle.success)
        view.message = await ctx.reply(
            embed=ui.info(f"Are you sure you want to unquarantine {user.mention}?"),
            view=view, mention_author=False)
        await view.wait()
        if not view.result:
            return
        err = await self.unquarantine(g, user, f"by {ctx.author}")
        if err:
            return await view.message.edit(embed=ui.err(err), view=None)
        await view.message.edit(embed=ui.ok(f"Successfully unquarantined {user.mention}"), view=None)
        await self.send_log(g, "🔓 User released",
                            f"**User:** {user.mention}\n**By:** {ctx.author.mention}", 0x2ECC71)


async def setup(bot):
    await bot.add_cog(AntiNuke(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
