# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Application-emoji loader.

On startup every icon in assets/emojis/*.png is uploaded as an *application emoji*
(if it does not exist yet) so the bot can use big custom emojis in any server with
no setup. If upload fails the unicode fallback is used instead.
"""
from __future__ import annotations

import logging
from pathlib import Path

import discord

log = logging.getLogger("zarks.emojis")
DIR = Path(__file__).resolve().parent.parent / "assets" / "emojis"

FALLBACK = {
    "home": "🏠", "music": "🎵", "ai": "🤖", "utility": "🔧", "moderation": "🛡️",
    "giveaway": "🎉", "tracker": "⏱️", "prefix": "🖌️", "counting": "🏆",
    "antinuke": "🛡️", "ticket": "🎟️", "actions": "❤️",
    "new": "🆕", "soon": "🔜", "backup": "💾", "template": "📋", "restore": "♻️",
    "loading": "⏳", "list": "📜", "link": "🔗", "success": "✅", "error": "❌", "warn": "⚠️",
}


class Emojis:
    def __init__(self):
        self.map: dict[str, discord.Emoji] = {}

    async def load(self, bot) -> None:
        try:
            existing = {e.name: e for e in await bot.fetch_application_emojis()}
        except Exception as e:  # old discord.py or API error
            log.warning("Could not fetch application emojis (%s). Using unicode fallbacks.", e)
            return
        for name in FALLBACK:
            full = f"zk_{name}"
            if full in existing:
                self.map[name] = existing[full]
                continue
            path = next((q for q in (DIR / f"{name}.gif", DIR / f"{name}.png") if q.exists()), None)
            if path is None:
                continue  # .gif is uploaded as an ANIMATED emoji
            try:
                self.map[name] = await bot.create_application_emoji(name=full, image=path.read_bytes())
                log.info("Uploaded emoji %s", full)
            except Exception as e:
                log.warning("Emoji upload failed for %s: %s", full, e)

    def get(self, name: str) -> str:
        e = self.map.get(name)
        return str(e) if e else FALLBACK.get(name, "")

    def opt(self, name: str):
        """Value usable as a Select/Button emoji."""
        return self.map.get(name) or FALLBACK.get(name)

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
