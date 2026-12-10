# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Help menu — Components V2 layout, matched to the ZarKs Ultimate help screen.

Layout (top to bottom):
  banner  ->  "ZarKs™ - Help Menu" title  ->  separator
  prefix / command count (logo on the right)  ->  category list
  Privacy | Terms | Dashboard links  ->  separator
  "General Menu" dropdown  +  "Economy Menu" dropdown
Requires discord.py >= 2.6.
"""
from __future__ import annotations

import discord
from discord.ext import commands

import config
from core import ui

LABELS = {
    "home":       "Home",
    "music":      "Music",
    "ai":         "AI",
    "utility":    "Utility",
    "antinuke":   "AntiNuke",
    "moderation": "Moderation",
    "giveaway":   "Giveaway",
    "ticket":     "Ticket",
    "tracker":    "Up Tracker",
    "counting":   "Counting",
    "prefix":     "prefix",
    "actions":    "Actions",
    "backup":     "Backup",
}
BADGES = {"counting": "soon"}

# Same order as the original screen.
SHOW_BACKUP_IN_HELP = False
GENERAL = ["music", "ai", "utility", "antinuke", "moderation", "giveaway", "ticket", "tracker", "counting", "prefix"]
ECONOMY = ["actions"]
if SHOW_BACKUP_IN_HELP:
    GENERAL.insert(5, "backup")
LIST_ORDER = GENERAL + ECONOMY
HIDDEN = {"noprefix"}  # owner-only commands are not listed in help

# ---------------------------------------------------------------------------
# Static command list — matches the original ZarKs Ultimate help screens.
# Keys must match the LABELS dict above.
# ---------------------------------------------------------------------------
STATIC_CMDS: dict[str, list[str]] = {
    "music": [
        "247", "autoplay", "clear", "connect", "disconnect", "djrole",
        "filter apply", "filter list", "filter off",
        "lavalink status", "lavalink checker",
        "loop", "lyrics", "move", "nowplaying", "pause", "play", "playnow",
        "playtop", "previous", "queue", "remove", "replay", "resume",
        "seek", "shuffle", "skip", "stop", "volume",
    ],
    "ai": [
        "ai activate", "ai deactivate",
    ],
    "utility": [
        "add_emojis", "info user", "info server", "ping",
        "server avatar", "server banner", "stats", "uptime",
        "user avatar", "user banner", "users",
    ],
    "antinuke": [
        "antinuke enable", "antinuke disable",
        "backup create", "backup restore",
        "quarantine", "unquarantine",
    ],
    "moderation": [
        "ban", "hide", "purge", "unhide",
    ],
    "giveaway": [
        "gcreate", "gend", "greroll",
    ],
    "ticket": [
        "ticket close", "ticket claim",
    ],
    "tracker": [
        "tracker setup", "tracker remove", "tracker edit", "tracker list",
    ],
    "counting": [],  # Coming Soon
    "prefix": [
        "prefix set", "prefix reset", "prefix show",
    ],
    "actions": [
        "angry", "baka", "bite", "bleh", "blowkiss", "blush", "bonk",
        "bored", "carry", "clap", "confused", "cry", "cuddle", "dance",
        "facepalm", "feed", "handhold", "handshake", "happy", "highfive",
        "hug", "kabedon", "kick", "kill", "kiss", "lappillow", "laugh",
        "lick", "lurk", "nod", "nom", "nope", "nya", "pat", "peck",
        "poke", "pout", "punch", "run", "salute", "shake", "shocked",
        "shoot", "shrug", "sip", "slap", "sleep", "smile", "smug",
        "spin", "stare", "tableflip", "teehee", "think", "thumbsup",
        "tickle", "wag", "wave", "wink", "yawn", "yeet",
    ],
}


class GeneralSelect(discord.ui.Select):
    def __init__(self, cog: "Help", author_id: int, current: str):
        ico = cog.bot.ico
        opts = [
            discord.SelectOption(
                label=LABELS[k], value=k, emoji=ico.opt(k),
                description="Currently open" if k == current else f"Open {LABELS[k]}"
            )
            for k in ["home"] + GENERAL
        ]
        super().__init__(placeholder="General Menu", options=opts)
        self.cog, self.author_id = cog, author_id

    async def callback(self, interaction: discord.Interaction):
        view = HelpView(self.cog, self.author_id, interaction.guild, self.values[0])
        await interaction.response.edit_message(view=view)


class EconomySelect(discord.ui.Select):
    def __init__(self, cog: "Help", author_id: int, current: str):
        ico = cog.bot.ico
        opts = [
            discord.SelectOption(
                label=LABELS[k], value=k, emoji=ico.opt(k),
                description="Currently open" if k == current else f"Open {LABELS[k]}"
            )
            for k in ["home"] + ECONOMY
        ]
        super().__init__(placeholder="Economy Menu", options=opts)
        self.cog, self.author_id = cog, author_id

    async def callback(self, interaction: discord.Interaction):
        view = HelpView(self.cog, self.author_id, interaction.guild, self.values[0])
        await interaction.response.edit_message(view=view)


class HelpView(discord.ui.LayoutView):
    def __init__(self, cog: "Help", author_id: int, guild, current: str = "home"):
        super().__init__(timeout=300)
        self.cog, self.author_id = cog, author_id
        head, body, links = cog.texts(guild, current)

        logo   = config.LOGO_URL   or "attachment://logo.png"
        banner = config.BANNER_URL or "attachment://banner.png"

        c = discord.ui.Container(accent_colour=discord.Colour(config.COLOR))
        c.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(banner)))
        c.add_item(discord.ui.TextDisplay(f"# {config.BOT_NAME}™ - Help Menu"))
        c.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        if current == "home":
            c.add_item(discord.ui.Section(discord.ui.TextDisplay(head),
                                          accessory=discord.ui.Thumbnail(media=logo)))
        c.add_item(discord.ui.TextDisplay(body))
        if links:
            c.add_item(discord.ui.TextDisplay(links))
        c.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        c.add_item(discord.ui.ActionRow(GeneralSelect(cog, author_id, current)))
        c.add_item(discord.ui.ActionRow(EconomySelect(cog, author_id, current)))
        c.add_item(discord.ui.TextDisplay(f"-# Powered by **{config.CREDITS}**"))
        self.add_item(c)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Run the help command yourself to use this menu.", ephemeral=True
            )
            return False
        return True


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def cmds(self, key: str) -> list[str]:
        """Return static command list for a category, falling back to live walk."""
        if key in STATIC_CMDS:
            return STATIC_CMDS[key]
        # fallback: live-walk for any future cog that sets category = key
        out = []
        for c in self.bot.walk_commands():
            if (c.cog and getattr(c.cog, "category", None) == key
                    and not isinstance(c, commands.Group) and not c.hidden
                    and c.qualified_name.split()[0] not in HIDDEN):
                out.append(c.qualified_name)
        return sorted(out)

    def total(self) -> int:
        return sum(len(self.cmds(k)) for k in LIST_ORDER)

    def links(self) -> str:
        parts = [f"**[{name}]({url})**" for name, url in
                 (("Privacy", config.PRIVACY_URL), ("Terms", config.TERMS_URL),
                  ("Dashboard", config.DASHBOARD_URL)) if url]
        return "> " + "  **|**  ".join(parts) if parts else ""

    def texts(self, guild, key: str) -> tuple[str, str, str]:
        """Returns (text beside the logo, body text, links line)."""
        ico    = self.bot.ico
        prefix = self.bot.prefix_for(guild)
        head   = (f"- My prefix for this server is `{prefix}`\n"
                  f"- **My Commands :** `{self.total()}`\n")
        if key == "home":
            lines = []
            for k in LIST_ORDER:
                badge = f" {ico.get(BADGES[k])}" if k in BADGES else ""
                lines.append(f"{config.HOME_HEADING}{ico.get(k)} : **{LABELS[k]}**{badge}")
            body = "\n**Catagories :**\n" + "\n".join(lines)
        else:
            badge = f" {ico.get(BADGES[key])}" if key in BADGES else ""
            body  = f"{ico.get(key)} **{LABELS[key]}**{badge}\n"
            found = self.cmds(key)
            if not found:          # Counting, or a category whose cog is not added yet
                body += "> **Coming Soon.**"
            else:
                body += ", ".join(f"`{c}`" for c in found)
            return "", body, ""
        return head, body, self.links()

    def files(self) -> list[discord.File]:
        out = []
        if not config.LOGO_URL:
            out.append(ui.logo_file())
        if not config.BANNER_URL:
            out.append(ui.banner_file())
        return out

    @commands.hybrid_command(name="help", description="Show help menu")
    async def help(self, ctx: commands.Context):
        view = HelpView(self, ctx.author.id, ctx.guild)
        await ctx.reply(view=view, files=self.files(), mention_author=False)


async def setup(bot):
    await bot.add_cog(Help(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
