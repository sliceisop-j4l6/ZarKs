# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Up Tracker — monitor URLs and show status changes.

Matching ZarKs Ultimate UI exactly:
  tracker list   → Components V2 paginated list (purple accent, bold title, 1 🔴 Name - #ch)
  tracker remove → no args: interactive Select dropdown to pick tracker to remove
                   no trackers: red container error
  tracker setup  → ✅ Tracker for @target has been set up successfully in #channel.
  tracker edit   → no args: Usage box
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Optional

import aiohttp
import discord
from discord.ext import commands

import config
from core import ui

log = logging.getLogger("zarks.tracker")
CHECK_INTERVAL = 120
PAGE_SIZE = 5  # trackers per page in list


# ─── helpers ────────────────────────────────────────────────────────────────

def _v2(text: str, *, color: int | None = None) -> discord.ui.LayoutView:
    """Purple (or custom) accent Components V2 container."""
    view = discord.ui.LayoutView(timeout=None)
    c = discord.ui.Container(accent_colour=discord.Colour(color if color is not None else config.COLOR))
    c.add_item(discord.ui.TextDisplay(text))
    view.add_item(c)
    return view


# ─── tracker list paginator (Components V2) ─────────────────────────────────

class TrackerListView(discord.ui.LayoutView):
    """Paged Components V2 view for tracker list."""

    def __init__(self, rows: list[str], *, timeout: float = 120):
        super().__init__(timeout=timeout)
        self.rows = rows
        self.page = 0
        self.total = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE) if rows else 1
        self._build()

    def _page_rows(self) -> list[str]:
        s = self.page * PAGE_SIZE
        return self.rows[s: s + PAGE_SIZE]

    def _build(self):
        self.clear_items()
        c = discord.ui.Container(accent_colour=discord.Colour(config.COLOR))
        c.add_item(discord.ui.TextDisplay("**ZarKs Ultimate Tracker List**"))
        c.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        if not self.rows:
            c.add_item(discord.ui.TextDisplay("> No active trackers found for this server."))
        else:
            for row in self._page_rows():
                c.add_item(discord.ui.TextDisplay(row))
        c.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        label = f"{self.page + 1}/{self.total}"
        c.add_item(discord.ui.ActionRow(
            discord.ui.Button(emoji="⏮", style=discord.ButtonStyle.secondary,
                              custom_id="t_first", disabled=self.page == 0),
            discord.ui.Button(emoji="◀", style=discord.ButtonStyle.secondary,
                              custom_id="t_prev",  disabled=self.page == 0),
            discord.ui.Button(label=label, style=discord.ButtonStyle.secondary,
                              custom_id="t_label", disabled=True),
            discord.ui.Button(emoji="▶", style=discord.ButtonStyle.secondary,
                              custom_id="t_next",  disabled=self.page >= self.total - 1),
            discord.ui.Button(emoji="⏭", style=discord.ButtonStyle.secondary,
                              custom_id="t_last",  disabled=self.page >= self.total - 1),
        ))
        self.add_item(c)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        cid = interaction.data.get("custom_id", "")
        if cid == "t_first":   self.page = 0
        elif cid == "t_prev":  self.page = max(0, self.page - 1)
        elif cid == "t_next":  self.page = min(self.total - 1, self.page + 1)
        elif cid == "t_last":  self.page = self.total - 1
        else:
            await interaction.response.defer()
            return False
        self._build()
        await interaction.response.edit_message(view=self)
        return False


# ─── tracker remove select (Components V2) ──────────────────────────────────

class RemoveSelect(discord.ui.Select):
    def __init__(self, cog: "Tracker", guild_id: int, options: list[discord.SelectOption]):
        super().__init__(placeholder="Select Target To Remove", options=options, min_values=1, max_values=1)
        self.cog = cog
        self.guild_id = guild_id

    async def callback(self, interaction: discord.Interaction):
        name = self.values[0]
        key = self.cog._key(self.guild_id, name)
        store = self.cog._store()
        if key in store:
            del store[key]
            self.cog._cache.pop(key, None)
            self.cog.bot.store.save()
        await interaction.response.edit_message(
            view=_v2(f"✅ **Tracker `{name}` removed.**")
        )


class TrackerRemoveView(discord.ui.LayoutView):
    def __init__(self, cog: "Tracker", guild_id: int, trackers: dict, *, timeout: float = 120):
        super().__init__(timeout=timeout)
        rows = []
        opts = []
        for i, (key, data) in enumerate(trackers.items(), 1):
            up = cog._cache.get(key)
            dot = "🟢" if up is True else "🔴"
            ch_mention = f"<#{data['channel']}>"
            name_display = data.get("display_name") or data["name"]
            rows.append(f"**{i}** {dot} **{name_display}** - {ch_mention}")
            opts.append(discord.SelectOption(label=f"{i}. {name_display}"[:100], value=data["name"]))

        c = discord.ui.Container(accent_colour=discord.Colour(config.COLOR))
        c.add_item(discord.ui.TextDisplay("**Remove The Target**"))
        c.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        for row in rows:
            c.add_item(discord.ui.TextDisplay(row))
        c.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        c.add_item(discord.ui.ActionRow(RemoveSelect(cog, guild_id, opts)))
        self.add_item(c)


# ─── Cog ────────────────────────────────────────────────────────────────────

class Tracker(commands.Cog):
    category = "tracker"

    def __init__(self, bot):
        self.bot = bot
        self._task: Optional[asyncio.Task] = None
        self._cache: dict[str, bool] = {}

    def _store(self) -> dict:
        return self.bot.store.ns("trackers")

    def _key(self, guild_id: int, name: str) -> str:
        mention = re.search(r"<@!?(\d{15,20})>", str(name))
        clean = mention.group(1) if mention else str(name).strip()
        return f"{guild_id}:{clean.lower()}"

    def _guild_trackers(self, guild_id: int) -> dict:
        return {k: v for k, v in self._store().items() if v.get("guild") == guild_id}

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._task:
            self._task = asyncio.create_task(self._loop())

    async def _check(self, url: str) -> bool:
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=True) as r:
                    return r.status < 500
        except Exception:
            return False

    async def _loop(self):
        while True:
            try:
                await self._run_checks()
            except Exception as e:
                log.warning("tracker loop: %s", e)
            await asyncio.sleep(CHECK_INTERVAL)

    async def _notify(self, key: str, data: dict, online: bool, detail: str = ""):
        ch = self.bot.get_channel(data.get("channel", 0))
        if not ch:
            return
        color = 0x2ECC71 if online else 0xE74C3C
        status = "🟢 **Online**" if online else "🔴 **Offline**"
        target = data.get("display_name") or data.get("name", "Target")
        description = f"Status: {status}"
        if detail:
            description += f"\n{detail}"
        elif data.get("url"):
            description += f"\n{data['url']}"
        embed = discord.Embed(title=f"Status — {target}", description=description,
                              color=color, timestamp=discord.utils.utcnow())
        ping = []
        if data.get("role"):
            ping.append(f"<@&{data['role']}>")
        if data.get("ping_user"):
            ping.append(f"<@{data['ping_user']}>")
        try:
            await ch.send(content=" ".join(ping) or None, embed=embed,
                          allowed_mentions=discord.AllowedMentions(roles=True, users=True))
        except discord.HTTPException:
            log.exception("Could not send tracker notification for %s", key)

    @commands.Cog.listener()
    async def on_presence_update(self, before: discord.Member, after: discord.Member):
        # Mention targets (for example @FRIDAY) are monitored through Discord presence.
        online = after.status != discord.Status.offline
        was_online = before.status != discord.Status.offline
        if online == was_online:
            return
        for key, data in list(self._store().items()):
            if data.get("guild") != after.guild.id or data.get("target_id") != after.id:
                continue
            previous = self._cache.get(key, was_online)
            self._cache[key] = online
            if previous != online:
                await self._notify(key, data, online, f"Member: {after.mention}")

    async def _run_checks(self):
        for key, data in dict(self._store()).items():
            # URL targets are polled; Discord member targets are handled by presence events.
            if not data.get("url"):
                continue
            ch = self.bot.get_channel(data.get("channel", 0))
            if not ch:
                continue
            up = await self._check(data["url"])
            prev = self._cache.get(key)
            self._cache[key] = up
            if prev is not None and prev != up:
                await self._notify(key, data, up)

    # ── commands ──────────────────────────────────────────────────────────────

    @commands.hybrid_group(name="tracker", description="Up tracker commands", invoke_without_command=True)
    @commands.guild_only()
    async def tracker(self, ctx):
        await ui.group_help(ctx)

    @tracker.command(name="setup", description="Add a URL/bot mention to monitor")
    @commands.has_permissions(manage_guild=True)
    async def tracker_setup(self, ctx,
                             target: str,
                             channel: Optional[discord.TextChannel] = None,
                             ping_role: Optional[discord.Role] = None,
                             ping_user: Optional[discord.Member] = None):
        ch = channel or ctx.channel
        # Accept a bot mention, user mention, or URL as the target
        target_str = target.strip()
        # derive a display name: strip https?:// prefix for URLs, keep raw mention otherwise
        if target_str.startswith(("http://", "https://")):
            name = target_str.split("//")[-1].split("/")[0]
            display_name = target_str
            is_url = True
        else:
            # treat as a mention / bot tag — use the raw string as both name and display
            name = target_str.lstrip("<@!&").rstrip(">").strip() or target_str
            display_name = target_str
            is_url = False

        target_id_match = re.search(r"<@!?(\d{15,20})>", target_str)
        target_id = int(target_id_match.group(1)) if target_id_match and not is_url else None
        key = self._key(ctx.guild.id, name)
        self._store()[key] = {
            "url": target_str if is_url else "",
            "target_id": target_id,
            "channel": ch.id,
            "guild": ctx.guild.id,
            "name": name,
            "display_name": display_name,
            "role": ping_role.id if ping_role else None,
            "ping_user": ping_user.id if ping_user else None,
            "created_by": ctx.author.id,
            "since": time.time(),
        }
        self.bot.store.save()
        self._cache.pop(key, None)
        if target_id:
            member = ctx.guild.get_member(target_id)
            if member:
                self._cache[key] = member.status != discord.Status.offline

        # ✅ Tracker for @FRIDAY has been set up successfully in #welcome.
        await ctx.reply(
            view=_v2(f"✅ **Tracker for {display_name} has been set up successfully in {ch.mention}.**"),
            mention_author=False
        )

    @tracker.command(name="remove", description="Remove a tracker")
    @commands.has_permissions(manage_guild=True)
    async def tracker_remove(self, ctx, name: Optional[str] = None):
        gt = self._guild_trackers(ctx.guild.id)
        # no trackers at all
        if not gt:
            view = discord.ui.LayoutView(timeout=None)
            c = discord.ui.Container(accent_colour=discord.Colour(0xE74C3C))
            c.add_item(discord.ui.TextDisplay("❌ **No active trackers found in this server.**"))
            view.add_item(c)
            return await ctx.reply(view=view, mention_author=False)

        # no name given → show interactive select menu
        if not name:
            view = TrackerRemoveView(self, ctx.guild.id, gt)
            return await ctx.reply(view=view, mention_author=False)

        # name given directly
        key = self._key(ctx.guild.id, name)
        if key not in self._store():
            view = discord.ui.LayoutView(timeout=None)
            c = discord.ui.Container(accent_colour=discord.Colour(0xE74C3C))
            c.add_item(discord.ui.TextDisplay("❌ **No active trackers found in this server.**"))
            view.add_item(c)
            return await ctx.reply(view=view, mention_author=False)
        del self._store()[key]
        self._cache.pop(key, None)
        self.bot.store.save()
        await ctx.reply(view=_v2(f"✅ **Tracker `{name}` removed.**"), mention_author=False)

    @tracker.command(name="edit", description="Edit a tracker")
    @commands.has_permissions(manage_guild=True)
    async def tracker_edit(self, ctx, target: Optional[str] = None,
                            channel: Optional[discord.TextChannel] = None,
                            ping_role: Optional[discord.Role] = None,
                            ping_user: Optional[discord.Member] = None,
                            clear_ping: Optional[bool] = False):
        if not target:
            # show usage box — matches screenshot
            p = self.bot.prefix_for(ctx.guild)
            view = discord.ui.LayoutView(timeout=None)
            c = discord.ui.Container(accent_colour=discord.Colour(config.COLOR))
            c.add_item(discord.ui.TextDisplay(
                f"**Usage:** `{p}tracker edit <target> [channel] [ping_role] [ping_user] [clear_ping]`"
            ))
            view.add_item(c)
            return await ctx.reply(view=view, mention_author=False)

        gt = self._guild_trackers(ctx.guild.id)
        match = next((k for k, v in gt.items()
                      if v["name"] == target or v.get("display_name") == target or v.get("url") == target), None)
        if not match:
            return await ctx.reply(view=_v2(f"❌ No tracker found for `{target}`."), mention_author=False)

        data = self._store()[match]
        if channel:    data["channel"]    = channel.id
        if ping_role:  data["role"]       = ping_role.id
        if ping_user:  data["ping_user"]  = ping_user.id
        if clear_ping: data["role"] = None; data["ping_user"] = None
        self.bot.store.save()
        self._cache.pop(match, None)
        await ctx.reply(view=_v2(f"✅ **Tracker `{data['name']}` updated.**"), mention_author=False)

    @tracker.command(name="list", description="List active trackers for this server")
    async def tracker_list(self, ctx):
        gt = self._guild_trackers(ctx.guild.id)
        rows = []
        for i, (key, data) in enumerate(gt.items(), 1):
            up = self._cache.get(key)
            dot = "🟢" if up is True else "🔴"
            display = data.get("display_name") or data["name"]
            ch_mention = f"<#{data['channel']}>"
            rows.append(f"**{i}** {dot} **{display}** - {ch_mention}")

        view = TrackerListView(rows)
        await ctx.reply(view=view, mention_author=False)


async def setup(bot):
    await bot.add_cog(Tracker(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
