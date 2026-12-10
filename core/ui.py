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
import time
from pathlib import Path

import discord
import config

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def logo_file() -> discord.File:
    return discord.File(ASSETS / "logo.png", filename="logo.png")

def banner_file() -> discord.File:
    return discord.File(ASSETS / "banner.png", filename="banner.png")

def branded(description: str = "", *, banner: bool = False):
    e = discord.Embed(description=description, color=config.COLOR)
    e.set_footer(text=f"Powered by {config.CREDITS}")
    files = []
    if config.LOGO_URL:
        e.set_thumbnail(url=config.LOGO_URL)
    else:
        e.set_thumbnail(url="attachment://logo.png")
        files.append(logo_file())
    if banner:
        if config.BANNER_URL:
            e.set_image(url=config.BANNER_URL)
        else:
            e.set_image(url="attachment://banner.png")
            files.append(banner_file())
    return e, files

def ok(text: str) -> discord.Embed:
    return discord.Embed(description=f"✅ **{text}**", color=0x2ECC71)

def err(text: str) -> discord.Embed:
    return discord.Embed(description=f"❌ {text}", color=0xE74C3C)

def info(text: str, title: str | None = None) -> discord.Embed:
    return discord.Embed(title=title, description=text, color=config.COLOR)

def fmt_dur(sec: int) -> str:
    if not sec:
        return "Live"
    h, r = divmod(int(sec), 3600); m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fmt_uptime(sec: float) -> str:
    sec = int(sec)
    d, sec = divmod(sec, 86400); h, sec = divmod(sec, 3600); m, s = divmod(sec, 60)
    parts = []
    if d: parts.append(f"{d}d")
    if h: parts.append(f"{h}h")
    if m: parts.append(f"{m}m")
    parts.append(f"{s}s")
    # match screenshot format "15h, 2m, 17s"
    return ", ".join(parts)

async def group_help(ctx) -> None:
    p = ctx.bot.prefix_for(ctx.guild) if ctx.guild else "+"
    subs = ", ".join(f"`{p}{c.qualified_name}`" for c in sorted(ctx.command.commands, key=lambda c: c.name))
    e = discord.Embed(color=config.COLOR)
    e.description = f"**Usage:** `{p}{ctx.command.qualified_name} <subcommand>`\n\nSubcommands: {subs}"
    await ctx.reply(embed=e, mention_author=False)

class Paginator(discord.ui.View):
    def __init__(self, pages: list[discord.Embed], author_id: int, timeout: float = 120):
        super().__init__(timeout=timeout)
        self.pages, self.author_id, self.i = pages, author_id, 0
        for n, p in enumerate(pages):
            p.set_footer(text=f"Page {n+1}/{len(pages)}")

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message("This menu isn't yours.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary)
    async def prev(self, i: discord.Interaction, _):
        self.i = (self.i - 1) % len(self.pages)
        await i.response.edit_message(embed=self.pages[self.i], view=self)

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary)
    async def next(self, i: discord.Interaction, _):
        self.i = (self.i + 1) % len(self.pages)
        await i.response.edit_message(embed=self.pages[self.i], view=self)

async def send_pages(ctx, pages: list[discord.Embed]):
    if len(pages) == 1:
        return await ctx.reply(embed=pages[0], mention_author=False)
    return await ctx.reply(embed=pages[0], view=Paginator(pages, ctx.author.id), mention_author=False)

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
