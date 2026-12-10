# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Utility cog — matches exact embed styles from screenshots."""
from __future__ import annotations

import time
from typing import Optional

import discord
from discord.ext import commands

import config
from core import ui


def _pill(text: str) -> str:
    return f"`{text}`"


class Utility(commands.Cog):
    category = "utility"

    def __init__(self, bot):
        self.bot = bot

    # ── add_emojis  (buttons with emoji image + name, paginated)
    @commands.hybrid_command(name="add_emojis", description="Show server emojis as buttons with paging")
    @commands.guild_only()
    async def add_emojis(self, ctx):
        emojis = ctx.guild.emojis
        if not emojis:
            return await ctx.reply(embed=ui.err("This server has no custom emojis."), mention_author=False)

        pages = [emojis[i:i+9] for i in range(0, len(emojis), 9)]
        total_pages = len(pages)

        async def make_view(page_idx: int) -> discord.ui.View:
            view = discord.ui.View(timeout=180)
            for e in pages[page_idx]:
                btn = discord.ui.Button(label=e.name, emoji=e, style=discord.ButtonStyle.secondary)
                btn.callback = lambda inter, _e=e: inter.response.send_message(str(_e), ephemeral=True)
                view.add_item(btn)
            # nav row
            prev_btn = discord.ui.Button(label="◀", style=discord.ButtonStyle.primary,
                                         disabled=(page_idx == 0), row=4)
            page_btn = discord.ui.Button(label=f"{page_idx+1}/{total_pages}",
                                         style=discord.ButtonStyle.secondary, disabled=True, row=4)
            next_btn = discord.ui.Button(label="▶", style=discord.ButtonStyle.primary,
                                         disabled=(page_idx == total_pages-1), row=4)

            async def go_prev(inter: discord.Interaction):
                nv = await make_view(page_idx - 1)
                await inter.response.edit_message(view=nv)
            async def go_next(inter: discord.Interaction):
                nv = await make_view(page_idx + 1)
                await inter.response.edit_message(view=nv)

            prev_btn.callback = go_prev
            next_btn.callback = go_next
            view.add_item(prev_btn); view.add_item(page_btn); view.add_item(next_btn)
            return view

        view = await make_view(0)
        await ctx.reply(view=view, mention_author=False)

    # ── info user  (matches screenshot: title=name\nInformation, User Info section, Keys)
    @commands.hybrid_group(name="info", description="Info commands", invoke_without_command=True)
    async def info(self, ctx):
        await ui.group_help(ctx)

    @info.command(name="user", description="Show user information")
    async def info_user(self, ctx, user: Optional[discord.Member] = None):
        m = user or ctx.author
        is_owner = await self.bot.is_owner(m)
        top_role = m.roles[-1] if len(m.roles) > 1 else None

        status_dot = {"online": "🟢", "idle": "🟡", "dnd": "🔴", "offline": "⚫"}.get(str(m.status), "⚫")

        keys = []
        if is_owner:            keys.append("owner")
        if m.guild_permissions.administrator: keys.append("admin")
        if m.guild_permissions.manage_guild:  keys.append("manager")
        if m.bot:               keys.append("bot")

        lines = (
            f"**User:** `{m.name}`\n"
            f"**ID:** `{m.id}`\n"
            f"**Ping:** {m.mention}\n"
            f"**Owner:** `{'Yes' if is_owner else 'No'}`\n"
            f"**Bot:** `{'Yes' if m.bot else 'No'}`\n"
            f"**Status:** {status_dot} `{m.status}`\n"
            f"**Top Role:** {top_role.mention if top_role else '`None`'}\n"
            f"**Badges:**\n• `{'None'}`"
        )

        e = discord.Embed(color=config.COLOR)
        e.set_author(name=f"{m.display_name}\nInformation")
        e.set_thumbnail(url=m.display_avatar.url)
        e.description = f"**User Info**\n{lines}"
        if keys:
            e.add_field(name="Keys :", value=" ".join(f"`{k}`" for k in keys), inline=False)
        await ctx.reply(embed=e, mention_author=False)

    # ── info server
    @info.command(name="server", description="Show server information")
    @commands.guild_only()
    async def info_server(self, ctx):
        g = ctx.guild
        # counts
        text_ch   = len(g.text_channels)
        voice_ch  = len(g.voice_channels)
        stage_ch  = len(g.stage_channels)
        cat_ch    = len(g.categories)
        total_ch  = len(g.channels)
        role_cnt  = len(g.roles)
        emoji_cnt = len(g.emojis)
        sticker_cnt = len(g.stickers)
        member_cnt  = g.member_count or len(g.members)
        bots  = sum(1 for m in g.members if m.bot)
        humans = member_cnt - bots

        # boost
        tier  = g.premium_tier
        boosts = g.premium_subscription_count or 0

        # owner
        owner = g.owner
        owner_str = owner.mention if owner else f"`{g.owner_id}`"

        # verification level
        vlevel = str(g.verification_level).replace("_", " ").title()

        # created
        created_ts = int(g.created_at.timestamp())

        # features
        feats = ", ".join(f"`{f.lower()}`" for f in g.features) if g.features else "`None`"

        lines = (
            f"**Name:** `{g.name}`\n"
            f"**ID:** `{g.id}`\n"
            f"**Owner:** {owner_str}\n"
            f"**Verification:** `{vlevel}`\n"
            f"**Created:** <t:{created_ts}:R> (<t:{created_ts}:D>)\n\n"
            f"**Members**\n"
            f"> **Total:** `{member_cnt:,}` | **Humans:** `{humans:,}` | **Bots:** `{bots:,}`\n\n"
            f"**Channels**\n"
            f"> **Total:** `{total_ch}` | **Text:** `{text_ch}` | **Voice:** `{voice_ch}`\n"
            f"> **Stage:** `{stage_ch}` | **Categories:** `{cat_ch}`\n\n"
            f"**Other**\n"
            f"> **Roles:** `{role_cnt}` | **Emojis:** `{emoji_cnt}` | **Stickers:** `{sticker_cnt}`\n"
            f"> **Boost Tier:** `{tier}` | **Boosts:** `{boosts}`\n\n"
            f"**Features:** {feats}"
        )

        e = discord.Embed(color=config.COLOR)
        e.set_author(name=f"{g.name}\nServer Information")
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        if g.banner:
            e.set_image(url=g.banner.with_size(1024).url)
        e.description = lines
        await ctx.reply(embed=e, mention_author=False)

    # ── ping  (API Latency, WebSocket, Uptime — bullet list style)
    @commands.hybrid_command(name="ping", description="Show bot latency and uptime")
    async def ping(self, ctx):
        ws = round(self.bot.latency * 1000)
        t = time.monotonic()
        msg = await ctx.reply(embed=ui.info("Pinging…"), mention_author=False)
        rest = round((time.monotonic() - t) * 1000)
        uptime_str = ui.fmt_uptime(time.time() - self.bot.started)
        # format like screenshot: h, m, s with commas
        e = discord.Embed(color=config.COLOR)
        e.set_thumbnail(url=self.bot.user.display_avatar.url)
        e.description = (
            f"• **API Latency:** `{rest}ms`\n"
            f"• **WebSocket:** `{ws}ms`\n"
            f"• **Uptime:** `{uptime_str}`"
        )
        await msg.edit(embed=e)

    # ── uptime
    @commands.hybrid_command(name="uptime", description="Show how long the bot has been online")
    async def uptime(self, ctx):
        uptime_str = ui.fmt_uptime(time.time() - self.bot.started)
        e = discord.Embed(color=config.COLOR)
        e.description = f"• **Uptime :** `{uptime_str}`"
        await ctx.reply(embed=e, mention_author=False)

    # ── server avatar / banner
    @commands.hybrid_group(name="server", description="Server asset commands", invoke_without_command=True)
    async def server(self, ctx):
        await ui.group_help(ctx)

    @server.command(name="avatar", description="Show server icon with download links")
    async def server_avatar(self, ctx):
        if not ctx.guild.icon:
            return await ctx.reply(embed=ui.err("This server has no icon."), mention_author=False)
        a = ctx.guild.icon
        e = discord.Embed(title=f"{ctx.guild.name} Server Icon", color=config.COLOR)
        e.description = " | ".join(
            f"[{fmt}]({a.with_format(fmt.lower()).with_size(1024).url})"
            for fmt in ("PNG", "JPG", "WEBP")
        )
        e.set_image(url=a.with_size(1024).url)
        view = discord.ui.View()
        for fmt in ("PNG", "JPG", "WEBP"):
            view.add_item(discord.ui.Button(label=fmt, emoji="🔗",
                url=a.with_format(fmt.lower()).with_size(1024).url,
                style=discord.ButtonStyle.link))
        await ctx.reply(embed=e, view=view, mention_author=False)

    @server.command(name="banner", description="Show server banner with download links")
    async def server_banner(self, ctx):
        if not ctx.guild.banner:
            return await ctx.reply(embed=ui.err("This server has no banner."), mention_author=False)
        a = ctx.guild.banner
        e = discord.Embed(title=f"{ctx.guild.name} Server Banner", color=config.COLOR)
        e.description = " | ".join(
            f"[{fmt}]({a.with_format(fmt.lower()).with_size(2048).url})"
            for fmt in ("PNG", "JPG", "WEBP")
        )
        e.set_image(url=a.with_size(2048).url)
        view = discord.ui.View()
        for fmt in ("PNG", "JPG", "WEBP"):
            view.add_item(discord.ui.Button(label=fmt, emoji="🔗",
                url=a.with_format(fmt.lower()).with_size(2048).url,
                style=discord.ButtonStyle.link))
        await ctx.reply(embed=e, view=view, mention_author=False)

    # ── stats  (Bot Info + Bot Stats + Performance + Technical)
    @commands.hybrid_command(name="stats", description="Show bot statistics and information")
    async def stats(self, ctx):
        import sys, platform, os
        guilds   = len(self.bot.guilds)
        users    = sum(g.member_count or 0 for g in self.bot.guilds)
        channels = sum(len(g.channels) for g in self.bot.guilds)
        ping_ms  = round(self.bot.latency * 1000)
        uptime   = ui.fmt_uptime(time.time() - self.bot.started)
        try:
            import psutil
            ram = f"{psutil.Process(os.getpid()).memory_info().rss / 1024**2:.1f}MB"
        except ImportError:
            ram = "N/A"

        owner_mentions = []
        for oid in (config.OWNER_IDS or set()):
            u = self.bot.get_user(oid)
            owner_mentions.append(u.mention if u else f"`{oid}`")
        owners_str = "\n".join(f"• {m}" for m in owner_mentions) if owner_mentions else "• `Unknown`"

        e = discord.Embed(color=config.COLOR)
        e.set_thumbnail(url=self.bot.user.display_avatar.url)
        e.description = (
            f"**Bot Info**\n"
            f"> **Name:** `{self.bot.user.name}`\n"
            f"> **ID:** `{self.bot.user.id}`\n"
            f"> **Version:** `2.0.0`\n"
            f"> **Credits:** `{config.CREDITS}`\n"
            f"> **Owner:**\n{owners_str}\n\n"
            f"**Bot Stats**\n"
            f"> **Servers:** `{guilds}`\n"
            f"> **Users:** `{users:,}`\n"
            f"> **Channels:** `{channels}`\n"
            f"> **Shards:** `1`\n\n"
            f"**Performance**\n"
            f"> **Ping:** `{ping_ms}ms`\n"
            f"> **Uptime:** `{uptime}`\n"
            f"> **RAM:** `{ram}`\n\n"
            f"**Technical**\n"
            f"> **Python:** `{sys.version.split()[0]}`\n"
            f"> **discord.py:** `{discord.__version__}`\n"
            f"> **Platform:** `{platform.system().lower()}`"
        )
        e.set_footer(text=f"{config.BOT_NAME} • {config.CREDITS}")
        await ctx.reply(embed=e, mention_author=False)

    # ── user avatar / banner  (title: "Name\nAvatar's", PNG|JPG|WEBP links + buttons)
    @commands.hybrid_group(name="user", description="User asset commands", invoke_without_command=True)
    async def user_group(self, ctx):
        await ui.group_help(ctx)

    @user_group.command(name="avatar", description="Show user avatar with download links")
    async def user_avatar(self, ctx, user: Optional[discord.User] = None):
        target = user or ctx.author
        a = target.display_avatar
        e = discord.Embed(color=config.COLOR)
        e.set_author(name=f"{target.display_name}\nAvatar's")
        e.description = " | ".join(
            f"[{fmt}]({a.with_format(fmt.lower()).with_size(1024).url})"
            for fmt in ("PNG", "JPG", "WEBP")
        )
        e.set_image(url=a.with_size(1024).url)
        view = discord.ui.View()
        for fmt in ("PNG", "JPG", "WEBP"):
            view.add_item(discord.ui.Button(label=fmt, emoji="🔗",
                url=a.with_format(fmt.lower()).with_size(1024).url,
                style=discord.ButtonStyle.link))
        await ctx.reply(embed=e, view=view, mention_author=False)

    @user_group.command(name="banner", description="Show user banner with download links")
    async def user_banner(self, ctx, user: Optional[discord.User] = None):
        target = user or ctx.author
        try:
            fetched = await self.bot.fetch_user(target.id)
        except Exception:
            fetched = target
        a = fetched.banner
        if not a:
            e = discord.Embed(description="This user has no banner.", color=0xE74C3C)
            return await ctx.reply(embed=e, mention_author=False)
        e = discord.Embed(color=config.COLOR)
        e.set_author(name=f"{fetched.display_name}\nBanner's")
        e.description = " | ".join(
            f"[{fmt}]({a.with_format(fmt.lower()).with_size(2048).url})"
            for fmt in ("PNG", "JPG", "WEBP")
        )
        e.set_image(url=a.with_size(2048).url)
        view = discord.ui.View()
        for fmt in ("PNG", "JPG", "WEBP"):
            view.add_item(discord.ui.Button(label=fmt, emoji="🔗",
                url=a.with_format(fmt.lower()).with_size(2048).url,
                style=discord.ButtonStyle.link))
        await ctx.reply(embed=e, view=view, mention_author=False)


async def setup(bot):
    await bot.add_cog(Utility(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
