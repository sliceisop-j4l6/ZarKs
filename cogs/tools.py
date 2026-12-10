# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Extra utility commands: poll, remind/reminders, afk, invite, roleinfo.

Shares the 'utility' help category. Reminders are saved to disk, so they survive restarts.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

import discord
from discord.ext import commands, tasks

import config
from core import ui
from core.timeutil import fmt_secs, parse_dur

log = logging.getLogger("zarks.tools")
NUMS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
MAX_REMINDERS = 25


class Tools(commands.Cog):
    category = "utility"

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.remind_loop.start()

    async def cog_unload(self):
        self.remind_loop.cancel()

    def _reminders(self) -> list:
        return self.bot.store.data.setdefault("reminders", [])

    def _afk(self, gid: int) -> dict:
        return self.bot.store.guild(gid).setdefault("afk", {})

    # ------------------------------------------------------------ reminders
    @tasks.loop(seconds=10)
    async def remind_loop(self):
        now = time.time()
        due = [r for r in self._reminders() if r["at"] <= now]
        if not due:
            return
        for r in due:
            self._reminders().remove(r)
            e = discord.Embed(title="⏰ Reminder", description=r["text"], color=config.COLOR)
            e.set_footer(text=f"Set {fmt_secs(now - r['created'])} ago")
            ch = self.bot.get_channel(r["channel"])
            sent = False
            if ch:
                try:
                    await ch.send(content=f"<@{r['user']}>", embed=e,
                                  allowed_mentions=discord.AllowedMentions(users=True))
                    sent = True
                except discord.HTTPException:
                    pass
            if not sent:
                try:
                    user = self.bot.get_user(r["user"]) or await self.bot.fetch_user(r["user"])
                    await user.send(embed=e)
                except discord.HTTPException:
                    pass
        self.bot.store.save()

    @remind_loop.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    @commands.hybrid_command(name="remind", description="Remind you later, e.g. remind 30m take a break")
    async def remind(self, ctx, duration: str, *, text: str):
        secs = parse_dur(duration)
        if not secs:
            return await ctx.reply(embed=ui.err("Invalid duration. Example: `10m`, `2h`, `1d`."), mention_author=False)
        if secs > 365 * 86400:
            return await ctx.reply(embed=ui.err("Maximum reminder time is 1 year."), mention_author=False)
        mine = [r for r in self._reminders() if r["user"] == ctx.author.id]
        if len(mine) >= MAX_REMINDERS:
            return await ctx.reply(embed=ui.err(f"You can only have {MAX_REMINDERS} active reminders."), mention_author=False)
        at = time.time() + secs
        self._reminders().append({"user": ctx.author.id, "channel": ctx.channel.id, "at": at,
                                  "created": time.time(), "text": text[:1000]})
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"I'll remind you <t:{int(at)}:R> — {text[:100]}"), mention_author=False)

    @commands.hybrid_command(name="reminders", description="List your active reminders")
    async def reminders(self, ctx):
        mine = sorted((r for r in self._reminders() if r["user"] == ctx.author.id), key=lambda r: r["at"])
        if not mine:
            return await ctx.reply(embed=ui.info("You have no active reminders."), mention_author=False)
        lines = [f"**{n}.** <t:{int(r['at'])}:R> — {r['text'][:80]}" for n, r in enumerate(mine, 1)]
        await ctx.reply(embed=ui.info("\n".join(lines), "Your reminders"), mention_author=False)

    # ------------------------------------------------------------ poll
    @commands.hybrid_command(name="poll", description='Create a poll: poll Question | Option 1 | Option 2 ...')
    @commands.guild_only()
    async def poll(self, ctx, *, text: str):
        parts = [p.strip() for p in text.split("|") if p.strip()]
        if len(parts) == 1:
            question, opts = parts[0], ["Yes", "No"]
            marks = ["👍", "👎"]
        else:
            question, opts = parts[0], parts[1:]
            if len(opts) < 2 or len(opts) > 10:
                return await ctx.reply(embed=ui.err("A poll needs 2–10 options. Format: `question | option 1 | option 2`"),
                                       mention_author=False)
            marks = NUMS[:len(opts)]
        e = discord.Embed(title=f"📊 {question[:250]}", color=config.COLOR)
        e.description = "\n".join(f"{m} {o[:200]}" for m, o in zip(marks, opts))
        e.set_footer(text=f"Poll by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
        if ctx.interaction:
            await ctx.interaction.response.send_message(embed=e)
            msg = await ctx.interaction.original_response()
        else:
            msg = await ctx.send(embed=e)
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass
        for m in marks:
            try:
                await msg.add_reaction(m)
            except discord.HTTPException:
                break

    # ------------------------------------------------------------ afk
    @commands.hybrid_command(name="afk", description="Set yourself AFK; I'll tell people who mention you")
    @commands.guild_only()
    async def afk(self, ctx, *, reason: Optional[str] = None):
        self._afk(ctx.guild.id)[str(ctx.author.id)] = {"reason": (reason or "AFK")[:200], "since": int(time.time())}
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"You're now AFK: {(reason or 'AFK')[:200]}"), mention_author=False,
                        allowed_mentions=discord.AllowedMentions.none())

    @commands.Cog.listener()
    async def on_message(self, m: discord.Message):
        if m.author.bot or not m.guild:
            return
        afk = self._afk(m.guild.id)
        if not afk:
            return
        # coming back (ignore the message that sets AFK itself)
        if str(m.author.id) in afk:
            ctx = await self.bot.get_context(m)
            if not (ctx.command and ctx.command.name == "afk"):
                data = afk.pop(str(m.author.id))
                self.bot.store.save()
                try:
                    await m.reply(embed=ui.info(f"Welcome back {m.author.mention}! "
                                                f"You were AFK for **{fmt_secs(time.time() - data['since'])}**."),
                                  mention_author=False, delete_after=8)
                except discord.HTTPException:
                    pass
        # someone mentioned an AFK user
        notes = []
        for u in m.mentions:
            d = afk.get(str(u.id))
            if d and u.id != m.author.id:
                notes.append(f"**{u.display_name}** is AFK: {d['reason']} — <t:{d['since']}:R>")
        if notes:
            try:
                await m.reply("\n".join(notes[:5]), mention_author=False,
                              allowed_mentions=discord.AllowedMentions.none(), delete_after=15)
            except discord.HTTPException:
                pass

    # ------------------------------------------------------------ invite / roleinfo
    @commands.hybrid_command(name="invite", description="Get the bot invite link")
    async def invite(self, ctx):
        perms = discord.Permissions(
            view_channel=True, send_messages=True, embed_links=True, attach_files=True, add_reactions=True,
            read_message_history=True, use_external_emojis=True, connect=True, speak=True,
            manage_messages=True, manage_channels=True, manage_roles=True, manage_guild=True,
            kick_members=True, ban_members=True, moderate_members=True, manage_emojis=True)
        url = discord.utils.oauth_url(self.bot.user.id, permissions=perms,
                                      scopes=("bot", "applications.commands"))
        e = ui.info(f"Add **{config.BOT_NAME}** to your server!")
        v = discord.ui.View()
        v.add_item(discord.ui.Button(label="Invite me", url=url))
        if config.SUPPORT_URL.startswith("http"):
            v.add_item(discord.ui.Button(label="Support Server", url=config.SUPPORT_URL))
        await ctx.reply(embed=e, view=v, mention_author=False)

    @commands.hybrid_command(name="roleinfo", description="Show information about a role")
    @commands.guild_only()
    async def roleinfo(self, ctx, role: discord.Role):
        e = discord.Embed(title=role.name, color=role.color if role.color.value else config.COLOR)
        e.add_field(name="ID", value=f"`{role.id}`")
        e.add_field(name="Members", value=str(len(role.members)))
        e.add_field(name="Position", value=str(role.position))
        e.add_field(name="Color", value=str(role.color))
        e.add_field(name="Hoisted", value="Yes" if role.hoist else "No")
        e.add_field(name="Mentionable", value="Yes" if role.mentionable else "No")
        e.add_field(name="Created", value=discord.utils.format_dt(role.created_at, "R"))
        key = [n.replace("_", " ").title() for n, v in role.permissions if v and n in (
            "administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members",
            "kick_members", "moderate_members", "manage_messages", "mention_everyone")]
        e.add_field(name="Key permissions", value=", ".join(key) or "None", inline=False)
        await ctx.reply(embed=e, mention_author=False, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Tools(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
