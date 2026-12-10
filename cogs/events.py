# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

from __future__ import annotations
import logging
import discord
from discord.ext import commands
import config
from core import ui

log = logging.getLogger("zarks.events")


class Events(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, m: discord.Message):
        if m.author.bot or not m.guild or not self.bot.user:
            return
        if m.content.strip() not in (f"<@{self.bot.user.id}>", f"<@!{self.bot.user.id}>"):
            return
        p = self.bot.prefix_for(m.guild)
        e, files = ui.branded(
            f"Hey {m.author.mention}, my prefix for this server is `{p}`\n"
            f"Type `{p}help` or `/help` to view all commands."
        )
        view = discord.ui.View()
        if config.SUPPORT_URL.startswith("http"):
            view.add_item(discord.ui.Button(label="Support Server", emoji="🔗", url=config.SUPPORT_URL))
        try:
            await m.reply(embed=e, view=view, files=files, mention_author=False)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: Exception):
        error = getattr(error, "original", error)
        if isinstance(error, commands.CommandNotFound):
            return
        p = self.bot.prefix_for(ctx.guild) if ctx.guild else "+"
        if isinstance(error, commands.MissingPermissions):
            msg = "You need: " + ", ".join(f"`{x.replace('_',' ')}`" for x in error.missing_permissions)
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I need: " + ", ".join(f"`{x.replace('_',' ')}`" for x in error.missing_permissions)
        elif isinstance(error, commands.MissingRequiredArgument):
            # show usage like screenshot: "Usage: +cmd <arg> [opt]"
            sig = ctx.command.signature
            e = discord.Embed(color=config.COLOR)
            e.description = f"**Usage:** `{p}{ctx.command.qualified_name} {sig}`"
            return await ctx.reply(embed=e, mention_author=False)
        elif isinstance(error, (commands.BadArgument, commands.BadLiteralArgument)):
            msg = f"Invalid argument: {error}"
        elif isinstance(error, commands.NoPrivateMessage):
            msg = "This command only works in servers."
        elif isinstance(error, commands.NotOwner):
            msg = "Only the bot owner can use this."
        elif isinstance(error, commands.CommandOnCooldown):
            name = ctx.author.display_name
            secs = f"{error.retry_after:.1f}s"
            try:
                cd_view = discord.ui.LayoutView(timeout=None)
                cd_c = discord.ui.Container(accent_colour=discord.Colour(config.COLOR))
                cd_c.add_item(discord.ui.TextDisplay(f"🕐 | **{name}** Please wait for **{secs}**"))
                cd_view.add_item(cd_c)
                return await ctx.reply(view=cd_view, mention_author=False)
            except Exception:
                msg = f"🕐 | **{name}** Please wait for **{secs}**"
        elif isinstance(error, commands.CheckFailure):
            msg = str(error) or "You can't use this command."
        else:
            log.error("Unhandled in %s", ctx.command, exc_info=error)
            msg = "Something went wrong."
        try:
            await ctx.reply(embed=ui.err(msg), mention_author=False)
        except discord.HTTPException:
            pass


async def setup(bot):
    await bot.add_cog(Events(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
