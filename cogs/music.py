# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Music: yt-dlp + FFmpeg (no Lavalink needed). Requires FFmpeg on PATH."""
from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from dataclasses import dataclass
from typing import Literal, Optional

import aiohttp
import discord
import yt_dlp
from discord.ext import commands

import config
from core import ui

log = logging.getLogger("zarks.music")
URL_RE = re.compile(r"^https?://\S+$")
FFMPEG_BEFORE = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
YTDL = {"format": "bestaudio/best", "quiet": True, "no_warnings": True, "skip_download": True,
        "source_address": "0.0.0.0", "default_search": "ytsearch"}

FILTERS = {
    "bassboost": "bass=g=10,dynaudnorm=f=200",
    "nightcore": "aresample=48000,asetrate=48000*1.25",
    "vaporwave": "aresample=48000,asetrate=48000*0.8",
    "8d": "apulsator=hz=0.08",
    "karaoke": "stereotools=mlev=0.03",
    "treble": "treble=g=5",
    "tremolo": "tremolo=f=5:d=0.6",
    "vibrato": "vibrato=f=5:d=0.5",
}
FilterName = Literal["bassboost", "nightcore", "vaporwave", "8d", "karaoke", "treble", "tremolo", "vibrato"]


@dataclass
class Track:
    title: str
    url: str
    duration: int
    requester: int
    thumbnail: Optional[str] = None
    uploader: Optional[str] = None
    stream: Optional[str] = None
    resolved_at: float = 0.0


async def extract(query: str, *, playlist: bool = False, flat: bool = False) -> dict:
    opts = dict(YTDL)
    opts["noplaylist"] = not playlist
    if playlist or flat:
        opts["extract_flat"] = "in_playlist"

    def run():
        with yt_dlp.YoutubeDL(opts) as y:
            return y.extract_info(query, download=False)

    return await asyncio.get_running_loop().run_in_executor(None, run)


def _entry_url(e: dict) -> str:
    u = e.get("webpage_url") or e.get("url") or ""
    if not u.startswith("http") and e.get("id"):
        u = f"https://www.youtube.com/watch?v={e['id']}"
    return u


def track_from(e: dict, uid: int) -> Track:
    thumbs = e.get("thumbnails") or [{}]
    t = Track(title=e.get("title") or "Unknown", url=_entry_url(e), duration=int(e.get("duration") or 0),
              requester=uid, thumbnail=e.get("thumbnail") or thumbs[-1].get("url"),
              uploader=e.get("uploader") or e.get("channel"))
    if e.get("formats") and e.get("url"):
        t.stream, t.resolved_at = e["url"], time.time()
    return t


def parse_time(s: str) -> int:
    sec = 0
    for part in s.strip().split(":"):
        sec = sec * 60 + int(part)
    return sec


def dj():
    async def pred(ctx):
        rid = ctx.bot.store.guild(ctx.guild.id).get("dj_role")
        if not rid or ctx.author.guild_permissions.manage_guild or any(r.id == rid for r in ctx.author.roles):
            return True
        raise commands.CheckFailure("You need the DJ role to use this command.")
    return commands.check(pred)


class Player:
    def __init__(self, cog: "Music", guild: discord.Guild):
        self.cog, self.guild = cog, guild
        self.queue: list[Track] = []
        self.history: list[Track] = []
        self.current: Optional[Track] = None
        self.loop = "off"
        self.volume = 100
        self.filter: Optional[str] = None
        self.text: Optional[discord.abc.Messageable] = None
        self.play_id = 0
        self.offset = 0
        self.started = 0.0
        self.paused_at: Optional[float] = None
        self.lock = asyncio.Lock()
        self.idle_task: Optional[asyncio.Task] = None
        self.np_msg: Optional[discord.Message] = None
        self.skip_votes: set[int] = set()

    # ---- helpers
    @property
    def vc(self) -> Optional[discord.VoiceClient]:
        return self.guild.voice_client

    @property
    def autoplay(self) -> bool:
        return bool(self.cog.bot.store.guild(self.guild.id).get("autoplay"))

    @property
    def position(self) -> int:
        if not self.current:
            return 0
        ref = self.paused_at or time.monotonic()
        return max(0, int(self.offset + ref - self.started))

    async def say(self, embed: discord.Embed, view=None):
        if self.text:
            try:
                return await self.text.send(embed=embed, view=view)
            except discord.HTTPException:
                pass

    def cancel_idle(self):
        if self.idle_task:
            self.idle_task.cancel()
            self.idle_task = None

    def schedule_idle(self):
        self.cancel_idle()
        self.idle_task = asyncio.create_task(self._idle())

    async def _idle(self):
        try:
            await asyncio.sleep(180)
            vc = self.vc
            if vc and not vc.is_playing() and not vc.is_paused() and "247" not in self.cog.bot.store.guild(self.guild.id):
                await vc.disconnect()
        except asyncio.CancelledError:
            pass

    def cleanup(self):
        self.cancel_idle()
        self.queue.clear()
        self.current = None
        self.play_id += 1

    # ---- stream resolving / playback
    async def resolve(self, t: Track):
        if t.stream and time.time() - t.resolved_at < 300:
            return
        info = await extract(t.url)
        if info and info.get("entries"):
            info = info["entries"][0]
        t.stream, t.resolved_at = info["url"], time.time()
        t.duration = int(info.get("duration") or t.duration)
        t.thumbnail = t.thumbnail or info.get("thumbnail")

    async def start(self, t: Track, offset: int = 0, announce: bool = True) -> bool:
        vc = self.vc
        if not vc or not vc.is_connected():
            return False
        self.cancel_idle()
        self.skip_votes.clear()
        try:
            await self.resolve(t)
        except Exception as e:
            log.warning("resolve failed for %s: %s", t.url, e)
            await self.say(ui.err(f"Couldn't play **{t.title}** - skipping."))
            self.current = None
            return False
        self.current = t
        af = FILTERS.get(self.filter or "")
        opts = "-vn" + (f' -af "{af}"' if af else "")
        before = FFMPEG_BEFORE + (f" -ss {offset}" if offset else "")
        src = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(t.stream, before_options=before, options=opts), volume=self.volume / 100)
        self.play_id += 1
        pid = self.play_id
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        self.offset, self.started, self.paused_at = offset, time.monotonic(), None
        vc.play(src, after=lambda e: self._after(e, pid))
        if announce:
            await self.announce(t)
        return True

    def _after(self, error, pid: int):
        if error:
            log.warning("player error: %s", error)
        asyncio.run_coroutine_threadsafe(self.on_finished(pid), self.cog.bot.loop)

    async def on_finished(self, pid: int):
        if pid == self.play_id:
            await self.play_next(natural=True)

    async def play_next(self, natural: bool = False):
        async with self.lock:
            prev = self.current
            if prev:
                self.history.append(prev)
                del self.history[:-50]
            if self.loop == "track" and prev and natural:
                nxt = prev
            else:
                if self.loop == "queue" and prev:
                    self.queue.append(prev)
                nxt = self.queue.pop(0) if self.queue else None
            if nxt is None and self.autoplay and prev:
                nxt = await self.find_related(prev)
            while nxt is not None:
                if await self.start(nxt):
                    return
                nxt = self.queue.pop(0) if self.queue else None
            self.current = None
            self.schedule_idle()
            if natural:
                await self.say(ui.info("Queue ended. Add more with the `play` command."))

    async def find_related(self, prev: Track) -> Optional[Track]:
        try:
            info = await extract(f"ytsearch6:{prev.uploader or ''} {prev.title}", flat=True)
        except Exception:
            return None
        seen = {t.url for t in self.history[-20:]} | {prev.url}
        for e in (info or {}).get("entries") or []:
            t = track_from(e, self.cog.bot.user.id)
            if t.url and t.url not in seen:
                return t
        return None

    async def skip(self):
        self.play_id += 1
        if self.vc and (self.vc.is_playing() or self.vc.is_paused()):
            self.vc.stop()
        await self.play_next(natural=False)

    async def stop(self):
        self.queue.clear()
        self.play_id += 1
        if self.vc and (self.vc.is_playing() or self.vc.is_paused()):
            self.vc.stop()
        self.current = None
        self.schedule_idle()

    async def restart(self, offset: int):
        if not self.current:
            return
        self.play_id += 1
        if self.vc:
            self.vc.stop()
        await self.start(self.current, offset=offset, announce=False)

    def pause(self):
        if self.vc and self.vc.is_playing():
            self.vc.pause()
            self.paused_at = time.monotonic()

    def resume(self):
        if self.vc and self.vc.is_paused():
            self.vc.resume()
            if self.paused_at:
                self.started += time.monotonic() - self.paused_at
            self.paused_at = None

    def set_volume(self, v: int):
        self.volume = v
        src = self.vc.source if self.vc else None
        if isinstance(src, discord.PCMVolumeTransformer):
            src.volume = v / 100

    async def announce(self, t: Track):
        e = discord.Embed(title="Now Playing", description=f"**[{t.title}]({t.url})**", color=config.COLOR)
        e.add_field(name="Duration", value=ui.fmt_dur(t.duration))
        e.add_field(name="Requested by", value=f"<@{t.requester}>")
        e.add_field(name="Volume", value=f"{self.volume}%")
        if t.thumbnail:
            e.set_thumbnail(url=t.thumbnail)
        if self.np_msg:
            try:
                await self.np_msg.delete()
            except discord.HTTPException:
                pass
        self.np_msg = await self.say(e, Controls(self))


def progress_bar(pos: int, dur: int, n: int = 16) -> str:
    if not dur:
        return "🔴 LIVE"
    i = min(n - 1, int(pos / dur * n))
    return f"{'▬' * i}🔘{'▬' * (n - 1 - i)}"


class SearchView(discord.ui.View):
    """Dropdown with the top search results; picking one queues it."""

    def __init__(self, cog: "Music", ctx, entries: list[dict]):
        super().__init__(timeout=60)
        self.cog, self.ctx, self.entries = cog, ctx, entries
        opts = []
        for n, e in enumerate(entries):
            who = (e.get("uploader") or e.get("channel") or "")[:50]
            opts.append(discord.SelectOption(
                label=f"{n + 1}. {(e.get('title') or 'Unknown')[:90]}", value=str(n),
                description=f"{who} • {ui.fmt_dur(int(e.get('duration') or 0))}"[:100]))
        self.sel = discord.ui.Select(placeholder="Pick a track to play", options=opts)
        self.sel.callback = self.picked
        self.add_item(self.sel)

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id != self.ctx.author.id:
            await i.response.send_message("This search isn't yours.", ephemeral=True)
            return False
        return True

    async def picked(self, i: discord.Interaction):
        e = self.entries[int(self.sel.values[0])]
        await i.response.edit_message(embed=ui.info(f"Loading **{(e.get('title') or 'track')[:100]}**…"), view=None)
        self.stop()
        await self.cog.enqueue(self.ctx, _entry_url(e), "end", defer=False)


class Controls(discord.ui.View):
    def __init__(self, player: Player):
        super().__init__(timeout=7200)
        self.p = player

    async def interaction_check(self, i: discord.Interaction) -> bool:
        vc = i.guild.voice_client
        if not vc or not i.user.voice or i.user.voice.channel != vc.channel:
            await i.response.send_message("Join my voice channel to use the controls.", ephemeral=True)
            return False
        rid = i.client.store.guild(i.guild.id).get("dj_role")
        if rid and not (i.user.guild_permissions.manage_guild or any(r.id == rid for r in i.user.roles)):
            await i.response.send_message("You need the DJ role.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="⏯", style=discord.ButtonStyle.primary)
    async def pause_btn(self, i: discord.Interaction, _):
        self.p.resume() if self.p.vc.is_paused() else self.p.pause()
        await i.response.defer()

    @discord.ui.button(label="⏭", style=discord.ButtonStyle.secondary)
    async def skip_btn(self, i: discord.Interaction, _):
        await i.response.defer()
        await self.p.skip()

    @discord.ui.button(label="⏹", style=discord.ButtonStyle.danger)
    async def stop_btn(self, i: discord.Interaction, _):  # NOTE: must not shadow View.stop()
        await i.response.defer()
        await self.p.stop()

    @discord.ui.button(label="🔁", style=discord.ButtonStyle.secondary)
    async def loop_btn(self, i: discord.Interaction, _):
        order = ["off", "track", "queue"]
        self.p.loop = order[(order.index(self.p.loop) + 1) % 3]
        await i.response.send_message(f"Loop mode: **{self.p.loop}**", ephemeral=True)

    @discord.ui.button(label="🔀", style=discord.ButtonStyle.secondary)
    async def shuffle_btn(self, i: discord.Interaction, _):
        random.shuffle(self.p.queue)
        await i.response.send_message("Queue shuffled.", ephemeral=True)

    @discord.ui.button(label="🔉 -10", style=discord.ButtonStyle.secondary, row=1)
    async def vol_down(self, i: discord.Interaction, _):
        self.p.set_volume(max(0, self.p.volume - 10))
        await i.response.send_message(f"Volume: **{self.p.volume}%**", ephemeral=True)

    @discord.ui.button(label="🔊 +10", style=discord.ButtonStyle.secondary, row=1)
    async def vol_up(self, i: discord.Interaction, _):
        self.p.set_volume(min(200, self.p.volume + 10))
        await i.response.send_message(f"Volume: **{self.p.volume}%**", ephemeral=True)


async def fetch_lyrics(q: str):
    async with aiohttp.ClientSession(headers={"User-Agent": "ZarKs-Bot"}) as s:
        async with s.get("https://lrclib.net/api/search", params={"q": q},
                         timeout=aiohttp.ClientTimeout(total=10)) as r:
            data = await r.json()
    for it in data or []:
        if it.get("plainLyrics"):
            return it
    return None


class Music(commands.Cog):
    category = "music"

    def __init__(self, bot):
        self.bot = bot
        self.players: dict[int, Player] = {}
        self.manual_leave: set[int] = set()
        self._ready = False

    async def cog_check(self, ctx):
        if not ctx.guild:
            raise commands.NoPrivateMessage()
        return True

    def player(self, guild: discord.Guild) -> Player:
        p = self.players.get(guild.id)
        if not p:
            p = self.players[guild.id] = Player(self, guild)
        return p

    async def ensure(self, ctx, connect: bool = False) -> Optional[Player]:
        vs, vc = ctx.author.voice, ctx.guild.voice_client
        if not vs or not vs.channel:
            await ctx.reply(embed=ui.err("Join a voice channel first."), mention_author=False)
            return None
        if vc and vc.channel.id != vs.channel.id:
            if [m for m in vc.channel.members if not m.bot]:
                await ctx.reply(embed=ui.err(f"I'm already playing in {vc.channel.mention}."), mention_author=False)
                return None
            await vc.move_to(vs.channel)
        if not vc:
            if not connect:
                await ctx.reply(embed=ui.err("I'm not connected to a voice channel."), mention_author=False)
                return None
            perms = vs.channel.permissions_for(ctx.guild.me)
            if not (perms.connect and perms.speak):
                await ctx.reply(embed=ui.err("I need **Connect** and **Speak** in your voice channel."), mention_author=False)
                return None
            try:
                await vs.channel.connect(self_deaf=True)
            except Exception as e:
                await ctx.reply(embed=ui.err(f"Couldn't join the voice channel: {e}"), mention_author=False)
                return None
            self.manual_leave.discard(ctx.guild.id)
        p = self.player(ctx.guild)
        p.text = ctx.channel
        return p

    async def search(self, query: str, uid: int) -> list[Track]:
        is_url = bool(URL_RE.match(query))
        playlist = is_url and any(k in query for k in ("list=", "/playlist", "/sets/", "/album"))
        info = await extract(query if is_url else f"ytsearch1:{query}", playlist=playlist)
        if not info:
            return []
        entries = info.get("entries")
        if entries is None:
            entries = [info]
        return [track_from(e, uid) for e in list(entries)[:100] if e]

    async def enqueue(self, ctx, query: str, mode: str, defer: bool = True):
        if defer:
            await ctx.defer()
        p = await self.ensure(ctx, connect=True)
        if not p:
            return
        try:
            tracks = await self.search(query, ctx.author.id)
        except Exception as e:
            return await ctx.reply(embed=ui.err(f"Nothing found: {str(e)[:200]}"), mention_author=False)
        if not tracks:
            return await ctx.reply(embed=ui.err("No results."), mention_author=False)
        if mode == "end":
            p.queue.extend(tracks)
        else:
            p.queue[0:0] = tracks
        pos = len(p.queue) - len(tracks) + 1 if mode == "end" else 1
        t = tracks[0]
        what = f"**[{t.title}]({t.url})**" if len(tracks) == 1 else f"**{len(tracks)} tracks** (first: {t.title})"
        if not p.current:
            await p.play_next()
            await ctx.reply(embed=ui.ok(f"Playing {what}"), mention_author=False)
        elif mode == "now":
            await p.skip()
            await ctx.reply(embed=ui.ok(f"Playing now: {what}"), mention_author=False)
        else:
            await ctx.reply(embed=ui.ok(f"Added {what} to the queue (position {pos})"), mention_author=False)

    # ---------- listeners
    @commands.Cog.listener()
    async def on_ready(self):
        if self._ready:
            return
        self._ready = True
        for gid, cfg in list(self.bot.store.ns("guilds").items()):
            info = cfg.get("247")
            guild = self.bot.get_guild(int(gid))
            ch = guild.get_channel(info["vc"]) if (info and guild) else None
            if ch:
                try:
                    await ch.connect(self_deaf=True)
                except Exception as e:
                    log.warning("247 rejoin failed in %s: %s", gid, e)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        guild = member.guild
        cfg247 = self.bot.store.guild(guild.id).get("247")
        if member.id == self.bot.user.id:
            if before.channel and not after.channel:
                p = self.players.pop(guild.id, None)
                if p:
                    p.cleanup()
                if cfg247 and guild.id not in self.manual_leave:
                    await asyncio.sleep(5)
                    ch = guild.get_channel(cfg247["vc"])
                    if ch and not guild.voice_client:
                        try:
                            await ch.connect(self_deaf=True)
                        except Exception:
                            pass
                self.manual_leave.discard(guild.id)
            return
        vc = guild.voice_client
        if vc and before.channel == vc.channel and not cfg247:
            if not [m for m in vc.channel.members if not m.bot]:
                await asyncio.sleep(60)
                vc = guild.voice_client
                if vc and not [m for m in vc.channel.members if not m.bot]:
                    await vc.disconnect()

    # ---------- commands
    @commands.hybrid_command(name="247", description="Keep the bot in voice channel 24/7 (stays + auto-rejoins)")
    @commands.has_permissions(manage_guild=True)
    async def _247(self, ctx):
        g = self.bot.store.guild(ctx.guild.id)
        if g.pop("247", None):
            self.bot.store.save()
            return await ctx.reply(embed=ui.ok("24/7 mode **disabled**."), mention_author=False)
        p = await self.ensure(ctx, connect=True)
        if not p:
            return
        g["247"] = {"vc": ctx.guild.voice_client.channel.id}
        self.bot.store.save()
        p.cancel_idle()
        await ctx.reply(embed=ui.ok(f"24/7 mode **enabled** in {ctx.guild.voice_client.channel.mention}."), mention_author=False)

    @commands.hybrid_command(name="autoplay", description="Toggle auto-play related tracks when queue ends")
    @dj()
    async def autoplay(self, ctx):
        g = self.bot.store.guild(ctx.guild.id)
        g["autoplay"] = not g.get("autoplay", False)
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(f"Autoplay is now **{'on' if g['autoplay'] else 'off'}**."), mention_author=False)

    @commands.hybrid_command(name="clear", description="Clear the entire queue (keeps current track)")
    @dj()
    async def clear(self, ctx):
        p = await self.ensure(ctx)
        if p:
            p.queue.clear()
            await ctx.reply(embed=ui.ok("Queue cleared."), mention_author=False)

    @commands.hybrid_command(name="connect", description="Join your voice channel")
    async def connect(self, ctx):
        p = await self.ensure(ctx, connect=True)
        if p:
            await ctx.reply(embed=ui.ok(f"Connected to {ctx.guild.voice_client.channel.mention}."), mention_author=False)

    @commands.hybrid_command(name="disconnect", description="Leave the voice channel")
    @dj()
    async def disconnect(self, ctx):
        p = await self.ensure(ctx)
        if p:
            self.manual_leave.add(ctx.guild.id)
            await ctx.guild.voice_client.disconnect()
            await ctx.reply(embed=ui.ok("Disconnected."), mention_author=False)

    @commands.hybrid_command(name="djrole", description="Set or view the DJ role for music commands (same role again = remove)")
    async def djrole(self, ctx, role: Optional[discord.Role] = None):
        g = self.bot.store.guild(ctx.guild.id)
        if role is None:
            cur = g.get("dj_role")
            return await ctx.reply(embed=ui.info(f"DJ role: {f'<@&{cur}>' if cur else 'Not set'}"), mention_author=False)
        if not ctx.author.guild_permissions.manage_guild:
            raise commands.MissingPermissions(["manage_guild"])
        if g.get("dj_role") == role.id:
            g.pop("dj_role")
            msg = "DJ role **removed**."
        else:
            g["dj_role"] = role.id
            msg = f"DJ role set to {role.mention}."
        self.bot.store.save()
        await ctx.reply(embed=ui.ok(msg), mention_author=False)

    @commands.hybrid_group(name="filter", description="Audio filters", invoke_without_command=True)
    async def filter_(self, ctx):
        await ui.group_help(ctx)

    @filter_.command(name="apply", description="Apply an audio filter")
    @dj()
    async def filter_apply(self, ctx, name: FilterName):
        p = await self.ensure(ctx)
        if not p:
            return
        p.filter = name
        await p.restart(p.position)
        await ctx.reply(embed=ui.ok(f"Filter **{name}** applied."), mention_author=False)

    @filter_.command(name="list", description="List all available filters")
    async def filter_list(self, ctx):
        cur = None
        p = self.players.get(ctx.guild.id)
        if p:
            cur = p.filter
        txt = "\n".join(f"{'▶ ' if k == cur else '• '}`{k}`" for k in FILTERS)
        await ctx.reply(embed=ui.info(txt, "Available filters"), mention_author=False)

    @filter_.command(name="off", description="Disable all filters")
    @dj()
    async def filter_off(self, ctx):
        p = await self.ensure(ctx)
        if p:
            p.filter = None
            await p.restart(p.position)
            await ctx.reply(embed=ui.ok("All filters disabled."), mention_author=False)

    @commands.hybrid_command(name="loop", description="Set loop mode")
    @dj()
    async def loop(self, ctx, mode: Literal["off", "track", "queue"]):
        p = await self.ensure(ctx)
        if p:
            p.loop = mode
            await ctx.reply(embed=ui.ok(f"Loop mode: **{mode}**."), mention_author=False)

    @commands.hybrid_command(name="lyrics", description="Get lyrics for the current or specified track")
    async def lyrics(self, ctx, *, query: Optional[str] = None):
        await ctx.defer()
        if not query:
            p = self.players.get(ctx.guild.id)
            if not p or not p.current:
                return await ctx.reply(embed=ui.err("Nothing is playing - give me a song name."), mention_author=False)
            query = p.current.title
        q = re.sub(r"[\(\[].*?[\)\]]|official|video|lyrics|audio|hd|4k", "", query, flags=re.I).strip(" -")
        try:
            it = await fetch_lyrics(q)
        except Exception:
            it = None
        if not it:
            return await ctx.reply(embed=ui.err(f"No lyrics found for **{q}**."), mention_author=False)
        text, pages, chunk = it["plainLyrics"], [], ""
        for line in text.splitlines(keepends=True):
            if len(chunk) + len(line) > 3500:
                pages.append(chunk)
                chunk = ""
            chunk += line
        pages.append(chunk)
        title = f"{it.get('trackName', q)} - {it.get('artistName', '')}"[:250]
        await ui.send_pages(ctx, [discord.Embed(title=title, description=c, color=config.COLOR) for c in pages])

    @commands.hybrid_command(name="move", description="Move a track to a different position in the queue")
    @dj()
    async def move(self, ctx, from_position: int, to_position: int):
        p = await self.ensure(ctx)
        if not p:
            return
        n = len(p.queue)
        if not (1 <= from_position <= n and 1 <= to_position <= n):
            return await ctx.reply(embed=ui.err(f"Positions must be between 1 and {n}."), mention_author=False)
        t = p.queue.pop(from_position - 1)
        p.queue.insert(to_position - 1, t)
        await ctx.reply(embed=ui.ok(f"Moved **{t.title}** to position {to_position}."), mention_author=False)

    @commands.hybrid_command(name="nowplaying", description="Show the current track with a progress bar")
    async def nowplaying(self, ctx):
        p = self.players.get(ctx.guild.id)
        if not p or not p.current:
            return await ctx.reply(embed=ui.err("Nothing is playing."), mention_author=False)
        t = p.current
        pos = min(p.position, t.duration) if t.duration else p.position
        e = discord.Embed(title="Now Playing", description=f"**[{t.title}]({t.url})**", color=config.COLOR)
        e.add_field(name="Progress",
                    value=f"`{ui.fmt_dur(pos)}` {progress_bar(pos, t.duration)} `{ui.fmt_dur(t.duration)}`",
                    inline=False)
        e.add_field(name="Requested by", value=f"<@{t.requester}>")
        e.add_field(name="Volume", value=f"{p.volume}%")
        e.add_field(name="Loop", value=p.loop)
        if p.filter:
            e.add_field(name="Filter", value=p.filter)
        if p.queue:
            e.add_field(name="Up next", value=p.queue[0].title[:100], inline=False)
        if t.thumbnail:
            e.set_thumbnail(url=t.thumbnail)
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="search", description="Search YouTube and pick a result from a dropdown")
    async def search_cmd(self, ctx, *, query: str):
        await ctx.defer()
        try:
            info = await extract(f"ytsearch5:{query}", flat=True)
        except Exception as e:
            return await ctx.reply(embed=ui.err(f"Search failed: {str(e)[:200]}"), mention_author=False)
        entries = [e for e in (info or {}).get("entries") or [] if e][:5]
        if not entries:
            return await ctx.reply(embed=ui.err("No results."), mention_author=False)
        lines = [f"**{n}.** [{(e.get('title') or 'Unknown')[:80]}]({_entry_url(e)}) "
                 f"`{ui.fmt_dur(int(e.get('duration') or 0))}`" for n, e in enumerate(entries, 1)]
        await ctx.reply(embed=ui.info("\n".join(lines), f"Results for: {query[:80]}"),
                        view=SearchView(self, ctx, entries), mention_author=False)

    @commands.hybrid_command(name="skipto", description="Skip to a position in the queue")
    @dj()
    async def skipto(self, ctx, position: int):
        p = await self.ensure(ctx)
        if not p:
            return
        if not 1 <= position <= len(p.queue):
            return await ctx.reply(embed=ui.err(f"Position must be between 1 and {len(p.queue)}."), mention_author=False)
        t = p.queue[position - 1]
        del p.queue[:position - 1]
        await p.skip()
        await ctx.reply(embed=ui.ok(f"Skipped to **{t.title}**."), mention_author=False)

    @commands.hybrid_command(name="voteskip", description="Vote to skip the current track (majority of listeners)")
    async def voteskip(self, ctx):
        p = await self.ensure(ctx)
        if not p:
            return
        if not p.current:
            return await ctx.reply(embed=ui.err("Nothing is playing."), mention_author=False)
        listeners = {m.id for m in p.vc.channel.members if not m.bot}
        p.skip_votes.add(ctx.author.id)
        need = max(1, (len(listeners) + 1) // 2)
        votes = len(p.skip_votes & listeners)
        if votes >= need:
            await p.skip()
            return await ctx.reply(embed=ui.ok(f"Vote passed ({votes}/{need}) — skipped."), mention_author=False)
        await ctx.reply(embed=ui.info(f"Skip vote registered: **{votes}/{need}**"), mention_author=False)

    @commands.hybrid_command(name="pause", description="Pause the current track")
    async def pause(self, ctx):
        p = await self.ensure(ctx)
        if p:
            p.pause()
            await ctx.reply(embed=ui.ok("Paused."), mention_author=False)

    @commands.hybrid_command(name="play", description="Play a song or add to queue")
    async def play(self, ctx, *, query: str):
        await self.enqueue(ctx, query, "end")

    @commands.hybrid_command(name="playnow", description="Play a song immediately (skips current track)")
    @dj()
    async def playnow(self, ctx, *, query: str):
        await self.enqueue(ctx, query, "now")

    @commands.hybrid_command(name="playtop", description="Add a song to the top of the queue (plays next)")
    @dj()
    async def playtop(self, ctx, *, query: str):
        await self.enqueue(ctx, query, "top")

    @commands.hybrid_command(name="previous", description="Play the previous track")
    @dj()
    async def previous(self, ctx):
        p = await self.ensure(ctx)
        if not p:
            return
        if not p.history:
            return await ctx.reply(embed=ui.err("No previous track."), mention_author=False)
        t = p.history.pop()
        if p.current:
            p.queue.insert(0, p.current)
        p.play_id += 1
        if p.vc.is_playing() or p.vc.is_paused():
            p.vc.stop()
        await p.start(t)
        await ctx.reply(embed=ui.ok(f"Playing previous: **{t.title}**"), mention_author=False)

    @commands.hybrid_command(name="queue", description="Show the music queue")
    async def queue(self, ctx):
        p = self.players.get(ctx.guild.id)
        if not p or (not p.current and not p.queue):
            return await ctx.reply(embed=ui.info("The queue is empty."), mention_author=False)
        total = sum(t.duration for t in p.queue)
        head = ""
        if p.current:
            head = (f"**Now playing:** [{p.current.title}]({p.current.url}) "
                    f"`{ui.fmt_dur(p.position)}/{ui.fmt_dur(p.current.duration)}`\n\n")
        pages = []
        for i in range(0, max(len(p.queue), 1), 10):
            lines = [f"**{n}.** [{t.title}]({t.url}) `{ui.fmt_dur(t.duration)}` <@{t.requester}>"
                     for n, t in enumerate(p.queue[i:i + 10], start=i + 1)]
            body = head + ("\n".join(lines) if lines else "_Nothing queued._")
            e = discord.Embed(title="Music Queue", description=body, color=config.COLOR)
            e.add_field(name="Tracks", value=str(len(p.queue)))
            e.add_field(name="Length", value=ui.fmt_dur(total) if total else "-")
            e.add_field(name="Loop", value=p.loop)
            pages.append(e)
        await ui.send_pages(ctx, pages)

    @commands.hybrid_command(name="remove", description="Remove a track from the queue by position")
    @dj()
    async def remove(self, ctx, position: int):
        p = await self.ensure(ctx)
        if not p:
            return
        if not 1 <= position <= len(p.queue):
            return await ctx.reply(embed=ui.err("Invalid position."), mention_author=False)
        t = p.queue.pop(position - 1)
        await ctx.reply(embed=ui.ok(f"Removed **{t.title}**."), mention_author=False)

    @commands.hybrid_command(name="replay", description="Replay the current track from the beginning")
    async def replay(self, ctx):
        p = await self.ensure(ctx)
        if p and p.current:
            await p.restart(0)
            await ctx.reply(embed=ui.ok("Replaying from the start."), mention_author=False)
        elif p:
            await ctx.reply(embed=ui.err("Nothing is playing."), mention_author=False)

    @commands.hybrid_command(name="resume", description="Resume the paused track")
    async def resume(self, ctx):
        p = await self.ensure(ctx)
        if p:
            p.resume()
            await ctx.reply(embed=ui.ok("Resumed."), mention_author=False)

    @commands.hybrid_command(name="seek", description="Seek to a position in the current track (e.g. 1:30 or 90)")
    @dj()
    async def seek(self, ctx, position: str):
        p = await self.ensure(ctx)
        if not p:
            return
        if not p.current:
            return await ctx.reply(embed=ui.err("Nothing is playing."), mention_author=False)
        try:
            sec = parse_time(position)
        except ValueError:
            return await ctx.reply(embed=ui.err("Use a format like `1:30` or `90`."), mention_author=False)
        if p.current.duration and sec >= p.current.duration:
            return await ctx.reply(embed=ui.err("That's past the end of the track."), mention_author=False)
        await p.restart(sec)
        await ctx.reply(embed=ui.ok(f"Seeked to `{ui.fmt_dur(sec)}`."), mention_author=False)

    @commands.hybrid_command(name="shuffle", description="Shuffle the queue")
    @dj()
    async def shuffle(self, ctx):
        p = await self.ensure(ctx)
        if p:
            random.shuffle(p.queue)
            await ctx.reply(embed=ui.ok("Queue shuffled."), mention_author=False)

    @commands.hybrid_command(name="skip", description="Skip the current track")
    @dj()
    async def skip(self, ctx):
        p = await self.ensure(ctx)
        if not p:
            return
        if not p.current:
            return await ctx.reply(embed=ui.err("Nothing is playing."), mention_author=False)
        await p.skip()
        await ctx.reply(embed=ui.ok("Skipped."), mention_author=False)

    @commands.hybrid_command(name="stop", description="Stop playback and clear the queue")
    @dj()
    async def stop(self, ctx):
        p = await self.ensure(ctx)
        if p:
            await p.stop()
            await ctx.reply(embed=ui.ok("Stopped and cleared the queue."), mention_author=False)

    @commands.hybrid_command(name="volume", description="Set or show the playback volume (0-200)")
    @dj()
    async def volume(self, ctx, level: Optional[int] = None):
        p = await self.ensure(ctx)
        if not p:
            return
        if level is None:
            return await ctx.reply(embed=ui.info(f"Volume: **{p.volume}%**"), mention_author=False)
        if not 0 <= level <= 200:
            return await ctx.reply(embed=ui.err("Volume must be between 0 and 200."), mention_author=False)
        p.set_volume(level)
        await ctx.reply(embed=ui.ok(f"Volume set to **{level}%**."), mention_author=False)


async def setup(bot):
    await bot.add_cog(Music(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
