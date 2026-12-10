# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Giveaways — saved to disk (survive restarts). gcreate / gend / greroll / glist / gdelete."""
from __future__ import annotations

import logging
import random
import time
from datetime import datetime, timezone
from typing import Optional

import discord
from discord.ext import commands, tasks

import config
from core import ui
from core.timeutil import parse_dur

log = logging.getLogger("zarks.giveaway")
EMOJI = "🎉"


def _dt(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def _active_embed(d: dict) -> discord.Embed:
    e = discord.Embed(title=d["prize"], color=config.COLOR)
    e.description = (f"React with {EMOJI} to enter!\n\n"
                     f"**Ends:** {discord.utils.format_dt(_dt(d['ends_at']), 'R')} "
                     f"({discord.utils.format_dt(_dt(d['ends_at']), 'f')})\n"
                     f"**Winners:** {d['winners']}\n"
                     f"**Hosted by:** <@{d['host']}>")
    e.set_footer(text="Giveaway • ends at")
    e.timestamp = _dt(d["ends_at"])
    return e


def _end_embed(prize: str, winners: list, host: int) -> discord.Embed:
    e = discord.Embed(title=prize, color=0xFFD700, timestamp=discord.utils.utcnow())
    e.description = (f"**Winner(s):** {' '.join(m.mention for m in winners) or 'No valid participants'}\n"
                     f"**Hosted by:** <@{host}>")
    e.set_footer(text="Giveaway ended")
    return e


async def _pick(msg: discord.Message, count: int) -> list:
    for r in msg.reactions:
        if str(r.emoji) == EMOJI:
            users = [u async for u in r.users() if not u.bot]
            return random.sample(users, min(count, len(users)))
    return []


class Giveaway(commands.Cog):
    category = "giveaway"

    def __init__(self, bot):
        self.bot = bot

    def _data(self) -> dict:
        return self.bot.store.ns("giveaways")

    async def cog_load(self):
        self.checker.start()

    async def cog_unload(self):
        self.checker.cancel()

    @tasks.loop(seconds=5)
    async def checker(self):
        now = time.time()
        for mid, d in list(self._data().items()):
            if d["ends_at"] <= now:
                try:
                    await self.finish(mid)
                except Exception:
                    log.exception("giveaway %s failed to finish", mid)
                    self._data().pop(mid, None)
                    self.bot.store.save()

    @checker.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

    async def finish(self, mid: str, *, announce: bool = True) -> Optional[tuple]:
        d = self._data().pop(mid, None)
        self.bot.store.save()
        if not d:
            return None
        ch = self.bot.get_channel(d["channel"])
        if not ch:
            return None
        try:
            msg = await ch.fetch_message(int(mid))
        except discord.HTTPException:
            return None
        winners = await _pick(msg, d["winners"])
        try:
            await msg.edit(content=f"{EMOJI} **GIVEAWAY ENDED** {EMOJI}", embed=_end_embed(d["prize"], winners, d["host"]))
        except discord.HTTPException:
            pass
        if announce:
            text = (f"🎊 Congratulations {' '.join(m.mention for m in winners)}! You won **{d['prize']}**!\n{msg.jump_url}"
                    if winners else f"No valid participants for **{d['prize']}**.\n{msg.jump_url}")
            try:
                await ch.send(text)
            except discord.HTTPException:
                pass
        return d, winners

    @commands.hybrid_command(name="gcreate", description="Start a giveaway (e.g. gcreate 1h 1 Nitro)")
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(add_reactions=True)
    @commands.guild_only()
    async def gcreate(self, ctx, duration: str, winners: int, *, prize: str):
        secs = parse_dur(duration)
        if not secs:
            return await ctx.reply(embed=ui.err("Invalid duration. Example: `10m`, `2h`, `1d`."), mention_author=False)
        if secs < 10:
            return await ctx.reply(embed=ui.err("Giveaway must last at least 10 seconds."), mention_author=False)
        winners = max(1, min(winners, 20))
        d = {"guild": ctx.guild.id, "channel": ctx.channel.id, "ends_at": time.time() + secs,
             "prize": prize[:200], "winners": winners, "host": ctx.author.id}
        msg = await ctx.channel.send(content=f"{EMOJI} **GIVEAWAY** {EMOJI}", embed=_active_embed(d))
        await msg.add_reaction(EMOJI)
        self._data()[str(msg.id)] = d
        self.bot.store.save()
        if ctx.interaction:
            await ctx.interaction.response.send_message("Giveaway started!", ephemeral=True)

    @commands.hybrid_command(name="gend", description="End a giveaway early")
    @commands.has_permissions(manage_guild=True)
    @commands.guild_only()
    async def gend(self, ctx, message_id: str):
        d = self._data().get(message_id)
        if not d or d["guild"] != ctx.guild.id:
            return await ctx.reply(embed=ui.err("No active giveaway with that message ID."), mention_author=False)
        res = await self.finish(message_id)
        if res is None:
            return await ctx.reply(embed=ui.err("Couldn't finish that giveaway (message or channel missing)."),
                                   mention_author=False)
        _, winners = res
        await ctx.reply(embed=ui.ok(f"Giveaway ended. Winner(s): {' '.join(m.mention for m in winners) or 'none'}"),
                        mention_author=False)

    @commands.hybrid_command(name="greroll", description="Re-roll winner(s) of an ended giveaway (run in its channel)")
    @commands.has_permissions(manage_guild=True)
    @commands.guild_only()
    async def greroll(self, ctx, message_id: str, winners: int = 1):
        if message_id in self._data():
            return await ctx.reply(embed=ui.err("That giveaway is still running. Use `gend` first."), mention_author=False)
        try:
            msg = await ctx.channel.fetch_message(int(message_id))
        except (ValueError, discord.HTTPException):
            return await ctx.reply(embed=ui.err("Message not found in this channel."), mention_author=False)
        won = await _pick(msg, max(1, min(winners, 20)))
        if not won:
            return await ctx.reply(embed=ui.err("Couldn't find valid participants."), mention_author=False)
        await ctx.reply(embed=ui.ok(f"🎊 New winner(s): {' '.join(m.mention for m in won)}"), mention_author=False)

    @commands.hybrid_command(name="glist", description="List active giveaways in this server")
    @commands.guild_only()
    async def glist(self, ctx):
        rows = [(mid, d) for mid, d in self._data().items() if d["guild"] == ctx.guild.id]
        if not rows:
            return await ctx.reply(embed=ui.info("No active giveaways."), mention_author=False)
        rows.sort(key=lambda r: r[1]["ends_at"])
        lines = [f"**[{d['prize']}](https://discord.com/channels/{d['guild']}/{d['channel']}/{mid})** — "
                 f"ends {discord.utils.format_dt(_dt(d['ends_at']), 'R')} • {d['winners']} winner(s)"
                 for mid, d in rows[:15]]
        await ctx.reply(embed=ui.info("\n".join(lines), "Active giveaways"), mention_author=False)

    @commands.hybrid_command(name="gdelete", description="Cancel a giveaway without picking winners")
    @commands.has_permissions(manage_guild=True)
    @commands.guild_only()
    async def gdelete(self, ctx, message_id: str):
        d = self._data().get(message_id)
        if not d or d["guild"] != ctx.guild.id:
            return await ctx.reply(embed=ui.err("No active giveaway with that message ID."), mention_author=False)
        self._data().pop(message_id)
        self.bot.store.save()
        ch = self.bot.get_channel(d["channel"])
        if ch:
            try:
                await (await ch.fetch_message(int(message_id))).delete()
            except discord.HTTPException:
                pass
        await ctx.reply(embed=ui.ok("Giveaway cancelled."), mention_author=False)


async def setup(bot):
    await bot.add_cog(Giveaway(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
