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
import sys
import time

import discord
from discord.ext import commands

import config
from core import assetgen
from core.emojis import Emojis
from core.store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("zarks")

COGS = [
    "cogs.events", "cogs.help", "cogs.music", "cogs.ai", "cogs.utility",
    "cogs.antinuke", "cogs.moderation", "cogs.giveaway", "cogs.tracker", "cogs.prefix", "cogs.backup", "cogs.tools",
]


async def get_prefix(bot: "ZarKs", message: discord.Message):
    base = bot.prefix_for(message.guild)
    np = bot.store.noprefix()
    if message.author.id in np["users"] or (message.guild and message.guild.id in np["guilds"]):
        return [base, ""]  # base first so "+play" still strips the prefix
    return base


class ZarKs(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.presences = True
        super().__init__(
            command_prefix=get_prefix,
            intents=intents,
            help_command=None,
            case_insensitive=True,
            activity=discord.Game(name=f"{config.DEFAULT_PREFIX}help | /help"),
        )
        self.store = Store()
        self.ico = Emojis()
        self.started = time.time()

    def prefix_for(self, guild: discord.Guild | None) -> str:
        if guild is None:
            return config.DEFAULT_PREFIX
        return self.store.guild(guild.id).get("prefix", config.DEFAULT_PREFIX)

    async def is_owner(self, user) -> bool:
        return user.id in config.OWNER_IDS or await super().is_owner(user)

    async def setup_hook(self):
        assetgen.ensure()
        await self.ico.load(self)
        for ext in COGS:
            try:
                await self.load_extension(ext)
            except Exception:
                log.exception("Failed to load %s", ext)
        synced = await self.tree.sync()
        log.info("Synced %d slash commands", len(synced))

    async def on_ready(self):
        log.info("Logged in as %s (%s) in %d guilds", self.user, self.user.id, len(self.guilds))


def main():
    if not config.TOKEN:
        sys.exit("DISCORD_TOKEN is missing. Copy .env.example to .env and fill it in.")
    ZarKs().run(config.TOKEN, log_handler=None)


if __name__ == "__main__":
    main()

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
