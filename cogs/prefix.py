# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Prefix management: prefix set / reset / show + noprefix (owner-only)."""
from __future__ import annotations

from typing import Optional

import discord
from discord.ext import commands

import config
from core import ui


def _v2(text: str) -> discord.ui.LayoutView:
    """Purple-accent Components V2 container — matches ZarKs Ultimate style."""
    view = discord.ui.LayoutView(timeout=None)
    c = discord.ui.Container(accent_colour=discord.Colour(config.COLOR))
    c.add_item(discord.ui.TextDisplay(text))
    view.add_item(c)
    return view


class Prefix(commands.Cog):
    category = "prefix"

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_group(name="prefix", description="Prefix commands", invoke_without_command=True)
    @commands.guild_only()
    async def prefix_group(self, ctx):
        await ui.group_help(ctx)

    @prefix_group.command(name="set", description="Set a custom server prefix")
    @commands.has_permissions(manage_guild=True)
    async def prefix_set(self, ctx, new_prefix: str):
        if not 1 <= len(new_prefix) <= 3 or any(ch.isspace() for ch in new_prefix):
            return await ctx.reply(view=_v2("❌ **Prefix must be 1-3 characters with no spaces.**"),
                                   mention_author=False)
        self.bot.store.guild(ctx.guild.id)["prefix"] = new_prefix
        self.bot.store.save()
        await ctx.reply(view=_v2(f"Prefix set to **{new_prefix}**."), mention_author=False)

    @prefix_group.command(name="reset", description="Remove the custom server prefix")
    @commands.has_permissions(manage_guild=True)
    async def prefix_reset(self, ctx):
        g = self.bot.store.guild(ctx.guild.id)
        g.pop("prefix", None)
        self.bot.store.save()
        await ctx.reply(view=_v2("Prefix removed."), mention_author=False)

    @prefix_group.command(name="show", description="Show the current server prefix")
    async def prefix_show(self, ctx):
        p = self.bot.prefix_for(ctx.guild)
        await ctx.reply(view=_v2(f"Prefix is **{p}**."), mention_author=False)

    # ---- noprefix (owner-only) ----
    @commands.hybrid_group(name="noprefix", description="No-prefix exemptions (owner only)",
                           invoke_without_command=True)
    @commands.is_owner()
    async def noprefix(self, ctx):
        await ui.group_help(ctx)

    @noprefix.command(name="add", description="Add No Prefix to a user or server")
    @commands.is_owner()
    async def noprefix_add(self, ctx, target: str):
        np = self.bot.store.noprefix()
        try:
            uid = int(target)
        except ValueError:
            uid = None
        if uid:
            if uid not in np["users"]:
                np["users"].append(uid)
            self.bot.store.save()
            return await ctx.reply(embed=ui.ok(f"No-prefix added for user `{uid}`."), mention_author=False)
        try:
            gid = int(target)
        except ValueError:
            gid = ctx.guild.id if ctx.guild else None
        if gid and gid not in np["guilds"]:
            np["guilds"].append(gid)
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"No-prefix added for guild `{gid}`."), mention_author=False)

    @noprefix.command(name="remove", description="Remove No Prefix from a user or server")
    @commands.is_owner()
    async def noprefix_remove(self, ctx, target: str):
        np = self.bot.store.noprefix()
        try:
            tid = int(target)
        except ValueError:
            tid = ctx.guild.id if ctx.guild else None
        removed = False
        if tid in np["users"]:
            np["users"].remove(tid)
            removed = True
        if tid in np["guilds"]:
            np["guilds"].remove(tid)
            removed = True
        self.bot.store.save()
        msg = f"Removed no-prefix for `{tid}`." if removed else f"No entry found for `{tid}`."
        await ctx.reply(embed=ui.ok(msg) if removed else ui.err(msg), mention_author=False)

    @noprefix.command(name="list", description="List active No Prefix users or servers")
    @commands.is_owner()
    async def noprefix_list(self, ctx):
        np = self.bot.store.noprefix()
        u = ", ".join(f"`{i}`" for i in np["users"]) or "None"
        g = ", ".join(f"`{i}`" for i in np["guilds"]) or "None"
        await ctx.reply(embed=ui.info(f"**Users:** {u}\n**Guilds:** {g}", "No-prefix list"), mention_author=False)


async def setup(bot):
    await bot.add_cog(Prefix(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
