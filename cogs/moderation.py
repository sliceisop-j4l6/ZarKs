# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Moderation — ban/unban/kick/timeout/warns/lock/slowmode/purge + mod-log.

Temp-bans are stored on disk, so they still expire after a bot restart.
"""
from __future__ import annotations

import time
from datetime import timedelta
from typing import Optional

import discord
from discord.ext import commands, tasks

import config
from core import ui
from core.timeutil import fmt_secs, parse_dur

MAX_TIMEOUT = 28 * 86400  # Discord limit


class Confirm(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.result: Optional[bool] = None

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message("This isn't your confirmation.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm(self, i: discord.Interaction, _):
        self.result = True
        for c in self.children:
            c.disabled = True
        await i.response.edit_message(view=self)
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, i: discord.Interaction, _):
        self.result = False
        for c in self.children:
            c.disabled = True
        await i.response.edit_message(view=self)
        self.stop()


def hierarchy_error(ctx: commands.Context, member: discord.Member) -> Optional[str]:
    if member.id == ctx.author.id:
        return "You can't do that to yourself."
    if member.id == ctx.guild.me.id:
        return "I can't do that to myself."
    if member.id == ctx.guild.owner_id:
        return "You can't target the server owner."
    if member.top_role >= ctx.guild.me.top_role:
        return f"I can't do that to {member.mention} — their top role is higher than (or equal to) mine."
    if ctx.author.id != ctx.guild.owner_id and member.top_role >= ctx.author.top_role:
        return f"You can't do that to {member.mention} — their top role is higher than (or equal to) yours."
    return None


class Moderation(commands.Cog):
    category = "moderation"

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.unban_loop.start()

    async def cog_unload(self):
        self.unban_loop.cancel()

    # ------------------------------------------------------------ helpers
    def _tempbans(self) -> list:
        return self.bot.store.data.setdefault("tempbans", [])

    def _warns(self, gid: int) -> dict:
        return self.bot.store.guild(gid).setdefault("warns", {})

    async def modlog(self, guild: discord.Guild, action: str, target, mod, reason: str,
                     color: int = 0xE74C3C, extra: Optional[str] = None):
        cid = self.bot.store.guild(guild.id).get("modlog")
        ch = guild.get_channel(cid) if cid else None
        if not ch:
            return
        e = discord.Embed(title=action, color=color, timestamp=discord.utils.utcnow())
        e.add_field(name="User", value=f"{target} (`{target.id}`)")
        e.add_field(name="Moderator", value=f"{mod} (`{mod.id}`)")
        if extra:
            e.add_field(name="Details", value=extra)
        e.add_field(name="Reason", value=reason[:1000], inline=False)
        try:
            await ch.send(embed=e)
        except discord.HTTPException:
            pass

    def _result(self, title: str, target, ctx, reason: str, color: int = 0xE74C3C,
                extra: Optional[dict] = None) -> discord.Embed:
        e = discord.Embed(title=title, color=color)
        e.set_thumbnail(url=target.display_avatar.url)
        e.add_field(name="User", value=f"{target} (`{target.id}`)")
        e.add_field(name="Moderator", value=str(ctx.author))
        for k, v in (extra or {}).items():
            e.add_field(name=k, value=v)
        e.add_field(name="Reason", value=reason, inline=False)
        return e

    @tasks.loop(seconds=30)
    async def unban_loop(self):
        now = time.time()
        due = [t for t in self._tempbans() if t["until"] <= now]
        if not due:
            return
        for t in due:
            guild = self.bot.get_guild(t["guild"])
            if guild:
                try:
                    await guild.unban(discord.Object(id=t["user"]), reason="Temporary ban expired")
                except discord.HTTPException:
                    pass  # already unbanned / missing perms
            self._tempbans().remove(t)
        self.bot.store.save()

    @unban_loop.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------ ban / unban / kick
    @commands.hybrid_command(name="ban", description="Ban a member from the server")
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @commands.guild_only()
    async def ban(self, ctx, user: discord.User, duration: Optional[str] = None, *, reason: Optional[str] = None):
        dur_secs = parse_dur(duration) if duration else None
        if duration and not dur_secs:  # not a duration -> it was the start of the reason
            reason = f"{duration} {reason}" if reason else duration
        reason = reason or "No reason provided"

        member = ctx.guild.get_member(user.id)
        if member and (err := hierarchy_error(ctx, member)):
            return await ctx.reply(embed=ui.err(err), mention_author=False)

        dur_label = fmt_secs(dur_secs) if dur_secs else "permanent"
        view = Confirm(ctx.author.id)
        e = discord.Embed(description=f"Are you sure you want to ban {user.mention}"
                                      + (f" for **{dur_label}**" if dur_secs else "") + "?", color=config.COLOR)
        msg = await ctx.reply(embed=e, view=view, mention_author=False)
        await view.wait()
        if not view.result:
            return await msg.edit(embed=ui.err("Ban cancelled."), view=None)

        try:
            await ctx.guild.ban(user, reason=f"{ctx.author}: {reason}", delete_message_seconds=86400)
        except discord.Forbidden:
            return await msg.edit(embed=ui.err("I don't have permission to ban that user."), view=None)

        # replace any older temp-ban entry for this user
        self.bot.store.data["tempbans"] = [t for t in self._tempbans()
                                           if not (t["guild"] == ctx.guild.id and t["user"] == user.id)]
        if dur_secs:
            self._tempbans().append({"guild": ctx.guild.id, "user": user.id, "until": time.time() + dur_secs})
        self.bot.store.save()

        await msg.edit(embed=self._result("User Banned", user, ctx, reason, extra={"Duration": dur_label}), view=None)
        await self.modlog(ctx.guild, "Ban", user, ctx.author, reason, extra=dur_label)

    @commands.hybrid_command(name="unban", description="Unban a user by ID")
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @commands.guild_only()
    async def unban(self, ctx, user: discord.User, *, reason: Optional[str] = None):
        reason = reason or "No reason provided"
        try:
            await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}")
        except discord.NotFound:
            return await ctx.reply(embed=ui.err("That user isn't banned."), mention_author=False)
        self.bot.store.data["tempbans"] = [t for t in self._tempbans()
                                           if not (t["guild"] == ctx.guild.id and t["user"] == user.id)]
        self.bot.store.save()
        await ctx.reply(embed=self._result("User Unbanned", user, ctx, reason, 0x2ECC71), mention_author=False)
        await self.modlog(ctx.guild, "Unban", user, ctx.author, reason, 0x2ECC71)

    @commands.hybrid_command(name="kick", description="Kick a member from the server")
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @commands.guild_only()
    async def kick(self, ctx, member: discord.Member, *, reason: Optional[str] = None):
        reason = reason or "No reason provided"
        if err := hierarchy_error(ctx, member):
            return await ctx.reply(embed=ui.err(err), mention_author=False)
        await member.kick(reason=f"{ctx.author}: {reason}")
        await ctx.reply(embed=self._result("Member Kicked", member, ctx, reason, 0xE67E22), mention_author=False)
        await self.modlog(ctx.guild, "Kick", member, ctx.author, reason, 0xE67E22)

    # ------------------------------------------------------------ timeout
    @commands.hybrid_command(name="timeout", description="Timeout (mute) a member, e.g. 10m, 2h, 1d")
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @commands.guild_only()
    async def timeout(self, ctx, member: discord.Member, duration: str, *, reason: Optional[str] = None):
        reason = reason or "No reason provided"
        secs = parse_dur(duration)
        if not secs:
            return await ctx.reply(embed=ui.err("Invalid duration. Example: `10m`, `2h`, `1d`."), mention_author=False)
        if secs > MAX_TIMEOUT:
            return await ctx.reply(embed=ui.err("Timeout can't be longer than **28 days**."), mention_author=False)
        if err := hierarchy_error(ctx, member):
            return await ctx.reply(embed=ui.err(err), mention_author=False)
        await member.timeout(timedelta(seconds=secs), reason=f"{ctx.author}: {reason}")
        await ctx.reply(embed=self._result("Member Timed Out", member, ctx, reason, 0xF1C40F,
                                           {"Duration": fmt_secs(secs)}), mention_author=False)
        await self.modlog(ctx.guild, "Timeout", member, ctx.author, reason, 0xF1C40F, fmt_secs(secs))

    @commands.hybrid_command(name="untimeout", description="Remove a member's timeout")
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @commands.guild_only()
    async def untimeout(self, ctx, member: discord.Member, *, reason: Optional[str] = None):
        reason = reason or "No reason provided"
        await member.timeout(None, reason=f"{ctx.author}: {reason}")
        await ctx.reply(embed=self._result("Timeout Removed", member, ctx, reason, 0x2ECC71), mention_author=False)
        await self.modlog(ctx.guild, "Untimeout", member, ctx.author, reason, 0x2ECC71)

    # ------------------------------------------------------------ warnings
    @commands.hybrid_command(name="warn", description="Warn a member")
    @commands.has_permissions(moderate_members=True)
    @commands.guild_only()
    async def warn(self, ctx, member: discord.Member, *, reason: Optional[str] = None):
        reason = reason or "No reason provided"
        if member.bot:
            return await ctx.reply(embed=ui.err("You can't warn a bot."), mention_author=False)
        if err := hierarchy_error(ctx, member):
            return await ctx.reply(embed=ui.err(err), mention_author=False)
        lst = self._warns(ctx.guild.id).setdefault(str(member.id), [])
        lst.append({"mod": ctx.author.id, "reason": reason, "ts": int(time.time())})
        self.bot.store.save()
        try:
            await member.send(embed=discord.Embed(
                title=f"You were warned in {ctx.guild.name}", description=reason, color=0xF1C40F))
        except discord.HTTPException:
            pass
        await ctx.reply(embed=self._result("Member Warned", member, ctx, reason, 0xF1C40F,
                                           {"Total warnings": str(len(lst))}), mention_author=False)
        await self.modlog(ctx.guild, "Warn", member, ctx.author, reason, 0xF1C40F, f"Total: {len(lst)}")

    @commands.hybrid_command(name="warnings", description="Show a member's warnings")
    @commands.has_permissions(moderate_members=True)
    @commands.guild_only()
    async def warnings(self, ctx, member: discord.Member):
        lst = self._warns(ctx.guild.id).get(str(member.id), [])
        if not lst:
            return await ctx.reply(embed=ui.info(f"{member.mention} has no warnings."), mention_author=False)
        lines = [f"**{n}.** {w['reason'][:150]} — <@{w['mod']}> <t:{w['ts']}:R>" for n, w in enumerate(lst, 1)]
        e = discord.Embed(title=f"Warnings — {member}", description="\n".join(lines)[:4000], color=config.COLOR)
        e.set_thumbnail(url=member.display_avatar.url)
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="delwarn", description="Delete one warning (use /warnings to see numbers)")
    @commands.has_permissions(moderate_members=True)
    @commands.guild_only()
    async def delwarn(self, ctx, member: discord.Member, number: int):
        lst = self._warns(ctx.guild.id).get(str(member.id), [])
        if not 1 <= number <= len(lst):
            return await ctx.reply(embed=ui.err("Invalid warning number."), mention_author=False)
        lst.pop(number - 1)
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"Removed warning #{number} from {member.mention}."), mention_author=False)

    @commands.hybrid_command(name="clearwarns", description="Clear all warnings of a member")
    @commands.has_permissions(moderate_members=True)
    @commands.guild_only()
    async def clearwarns(self, ctx, member: discord.Member):
        n = len(self._warns(ctx.guild.id).pop(str(member.id), []))
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"Cleared **{n}** warning(s) of {member.mention}."), mention_author=False)

    # ------------------------------------------------------------ channel control
    @commands.hybrid_command(name="lock", description="Lock a channel (members can't send messages)")
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @commands.guild_only()
    async def lock(self, ctx, channel: Optional[discord.TextChannel] = None):
        ch = channel or ctx.channel
        ow = ch.overwrites_for(ctx.guild.default_role)
        ow.send_messages = False
        await ch.set_permissions(ctx.guild.default_role, overwrite=ow, reason=f"Locked by {ctx.author}")
        await ctx.reply(embed=ui.ok(f"Locked {ch.mention}."), mention_author=False)

    @commands.hybrid_command(name="unlock", description="Unlock a channel")
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @commands.guild_only()
    async def unlock(self, ctx, channel: Optional[discord.TextChannel] = None):
        ch = channel or ctx.channel
        ow = ch.overwrites_for(ctx.guild.default_role)
        ow.send_messages = None
        await ch.set_permissions(ctx.guild.default_role, overwrite=ow, reason=f"Unlocked by {ctx.author}")
        await ctx.reply(embed=ui.ok(f"Unlocked {ch.mention}."), mention_author=False)

    @commands.hybrid_command(name="slowmode", description="Set channel slowmode in seconds (0 = off)")
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @commands.guild_only()
    async def slowmode(self, ctx, seconds: int, channel: Optional[discord.TextChannel] = None):
        if not 0 <= seconds <= 21600:
            return await ctx.reply(embed=ui.err("Slowmode must be between 0 and 21600 seconds."), mention_author=False)
        ch = channel or ctx.channel
        await ch.edit(slowmode_delay=seconds, reason=f"Slowmode by {ctx.author}")
        await ctx.reply(embed=ui.ok(f"Slowmode in {ch.mention}: **{'off' if not seconds else f'{seconds}s'}**."),
                        mention_author=False)

    @commands.hybrid_command(name="modlog", description="Set the mod-log channel (run again without a channel to turn off)")
    @commands.has_permissions(manage_guild=True)
    @commands.guild_only()
    async def modlog_cmd(self, ctx, channel: Optional[discord.TextChannel] = None):
        g = self.bot.store.guild(ctx.guild.id)
        if channel is None:
            g.pop("modlog", None)
            self.bot.store.save()
            return await ctx.reply(embed=ui.ok("Mod-log **disabled**."), mention_author=False)
        g["modlog"] = channel.id
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"Mod actions will be logged in {channel.mention}."), mention_author=False)

    # ------------------------------------------------------------ purge
    @commands.hybrid_command(name="purge", description="Delete multiple messages (1–100)")
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    @commands.guild_only()
    async def purge(self, ctx, amount: int, user: Optional[discord.Member] = None):
        import asyncio
        amount = max(1, min(amount, 100))
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        else:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass
        check = (lambda m: m.author == user) if user else None
        deleted = await ctx.channel.purge(limit=amount, check=check)
        text = f"Successfully deleted **{len(deleted)}** messages." + (f" from {user.mention}" if user else "")
        if ctx.interaction:
            return await ctx.send(embed=ui.ok(text), ephemeral=True)
        msg = await ctx.send(embed=ui.ok(text))
        await asyncio.sleep(4)
        try:
            await msg.delete()
        except discord.HTTPException:
            pass


async def setup(bot):
    await bot.add_cog(Moderation(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
