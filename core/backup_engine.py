# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Serialize a discord.Guild to a JSON-safe dict and restore it onto another guild.

Covers roles, categories, channels (text/news/voice/stage/forum), role permission
overwrites, custom emojis and basic server settings. Messages, members and bans
are NOT part of a backup.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import logging

import discord

log = logging.getLogger("zarks.backup")

VERSION = 2


# --------------------------------------------------------------------------- save
def _overwrites(ch: discord.abc.GuildChannel) -> list[dict]:
    out = []
    for target, ow in ch.overwrites.items():
        if isinstance(target, discord.Role):
            allow, deny = ow.pair()
            out.append({"role_id": target.id, "allow": allow.value, "deny": deny.value})
    return out


def _role(r: discord.Role) -> dict:
    return {
        "id": r.id, "name": r.name, "color": r.color.value, "hoist": r.hoist,
        "mentionable": r.mentionable, "permissions": r.permissions.value,
        "position": r.position, "is_default": r.is_default(),
    }


def _channel(ch: discord.abc.GuildChannel) -> dict:
    base = {
        "id": ch.id, "name": ch.name, "position": ch.position,
        "category_id": getattr(ch, "category_id", None), "overwrites": _overwrites(ch),
    }
    if isinstance(ch, discord.CategoryChannel):
        base["type"] = "category"
    elif isinstance(ch, discord.TextChannel):
        base.update(type="news" if ch.is_news() else "text", topic=ch.topic,
                    nsfw=ch.nsfw, slowmode=ch.slowmode_delay)
    elif isinstance(ch, discord.VoiceChannel):
        base.update(type="voice", bitrate=min(ch.bitrate, 96000), user_limit=ch.user_limit)
    elif isinstance(ch, discord.StageChannel):
        base.update(type="stage", bitrate=min(ch.bitrate, 96000))
    elif isinstance(ch, discord.ForumChannel):
        base.update(type="forum", topic=ch.topic, nsfw=ch.nsfw, slowmode=ch.slowmode_delay)
    else:
        base["type"] = "unknown"
    return base


async def serialize_guild(guild: discord.Guild) -> dict:
    roles = [_role(r) for r in guild.roles if not r.managed]
    channels = [_channel(c) for c in guild.channels]
    emojis, skipped = [], 0
    for e in guild.emojis:
        try:
            img = await e.read()
        except (discord.HTTPException, asyncio.TimeoutError):
            skipped += 1
            continue
        emojis.append({
            "name": e.name, "animated": e.animated,
            "roles": [r.id for r in e.roles],
            "image": base64.b64encode(img).decode("ascii"),
        })
    return {
        "version": VERSION,
        "settings": {
            "name": guild.name,
            "verification_level": guild.verification_level.value,
            "default_notifications": guild.default_notifications.value,
            "explicit_content_filter": guild.explicit_content_filter.value,
            "afk_timeout": guild.afk_timeout,
            "afk_channel_id": guild.afk_channel.id if guild.afk_channel else None,
            "system_channel_id": guild.system_channel.id if guild.system_channel else None,
        },
        "roles": roles,
        "channels": channels,
        "emojis": emojis,
        "skipped_emojis": skipped,
    }


# ------------------------------------------------------------------------- restore
async def restore_guild(guild: discord.Guild, data: dict) -> dict:
    """Wipe channels + editable roles on `guild` and rebuild them from `data`."""
    me = guild.me
    roles_data = data["roles"]
    channels_data = data["channels"]
    emojis_data = data.get("emojis", [])

    # 1. delete every channel
    for ch in list(guild.channels):
        try:
            await ch.delete(reason="Backup load")
        except discord.HTTPException as e:
            log.warning("channel delete failed (%s): %s", ch, e)

    # 2. delete roles the bot can touch
    for role in list(guild.roles):
        if role.is_default() or role.managed or role >= me.top_role:
            continue
        try:
            await role.delete(reason="Backup load")
        except discord.HTTPException as e:
            log.warning("role delete failed (%s): %s", role, e)

    # 3. roles. New roles are inserted at the bottom, so create highest first
    #    to keep the original hierarchy.
    role_map: dict[int, discord.Role] = {}
    for r in roles_data:
        if r["is_default"]:
            role_map[r["id"]] = guild.default_role
            try:
                await guild.default_role.edit(permissions=discord.Permissions(r["permissions"]),
                                              reason="Backup load")
            except discord.HTTPException:
                pass
    for r in sorted((r for r in roles_data if not r["is_default"]), key=lambda x: x["position"], reverse=True):
        try:
            role_map[r["id"]] = await guild.create_role(
                name=r["name"], permissions=discord.Permissions(r["permissions"]),
                colour=discord.Colour(r["color"]), hoist=r["hoist"],
                mentionable=r["mentionable"], reason="Backup load",
            )
        except discord.HTTPException as e:
            log.warning("role create failed (%s): %s", r["name"], e)
        await asyncio.sleep(0.2)

    def overwrites(items: list[dict]) -> dict:
        out = {}
        for o in items:
            role = role_map.get(o["role_id"])
            if role is not None:
                out[role] = discord.PermissionOverwrite.from_pair(
                    discord.Permissions(o["allow"]), discord.Permissions(o["deny"]))
        return out

    # 4. categories
    cat_map: dict[int, discord.CategoryChannel] = {}
    for c in sorted((c for c in channels_data if c["type"] == "category"), key=lambda x: x["position"]):
        try:
            cat_map[c["id"]] = await guild.create_category(
                name=c["name"], overwrites=overwrites(c["overwrites"]), reason="Backup load")
        except discord.HTTPException as e:
            log.warning("category failed (%s): %s", c["name"], e)
        await asyncio.sleep(0.2)

    # 5. channels (text-like first, then voice-like, each by position)
    ch_map: dict[int, discord.abc.GuildChannel] = {}
    others = [c for c in channels_data if c["type"] not in ("category", "unknown")]
    for c in sorted(others, key=lambda x: (x["type"] in ("voice", "stage"), x["position"])):
        cat = cat_map.get(c.get("category_id"))
        ows = overwrites(c["overwrites"])
        t = c["type"]
        try:
            if t in ("text", "news"):
                new = await guild.create_text_channel(
                    name=c["name"], category=cat, overwrites=ows, topic=c.get("topic"),
                    nsfw=c.get("nsfw", False), slowmode_delay=c.get("slowmode", 0),
                    news=(t == "news") if "COMMUNITY" in guild.features else False,
                    reason="Backup load")
            elif t == "voice":
                new = await guild.create_voice_channel(
                    name=c["name"], category=cat, overwrites=ows,
                    bitrate=min(c.get("bitrate", 64000), int(guild.bitrate_limit)),
                    user_limit=c.get("user_limit", 0), reason="Backup load")
            elif t == "stage":
                new = await guild.create_stage_channel(
                    name=c["name"], category=cat, overwrites=ows, reason="Backup load")
            elif t == "forum":
                new = await guild.create_forum(
                    name=c["name"], category=cat, overwrites=ows, topic=c.get("topic") or "",
                    nsfw=c.get("nsfw", False), slowmode_delay=c.get("slowmode", 0),
                    reason="Backup load")
            else:
                new = None
            if new:
                ch_map[c["id"]] = new
        except discord.HTTPException as e:
            log.warning("channel failed (%s): %s", c["name"], e)
        await asyncio.sleep(0.2)

    # 6. emojis (existing ones are kept; same-name emojis are skipped)
    have = {e.name for e in guild.emojis}
    made = skipped = failed = 0
    for item in emojis_data:
        name = str(item.get("name") or "").strip()
        if not name or name in have:
            skipped += 1
            continue
        src_roles = item.get("roles", [])
        mapped = [role_map.get(int(rid)) for rid in src_roles]
        if src_roles and any(m is None for m in mapped):
            failed += 1
            continue
        try:
            await guild.create_custom_emoji(
                name=name, image=base64.b64decode(item["image"], validate=True),
                roles=[m for m in mapped if m is not None], reason="Backup load")
            have.add(name)
            made += 1
        except (discord.HTTPException, KeyError, ValueError, binascii.Error) as e:
            log.warning("emoji failed (%s): %s", name, e)
            failed += 1
        await asyncio.sleep(0.3)

    # 7. server settings
    s = data.get("settings", {})
    try:
        afk = ch_map.get(s.get("afk_channel_id"))
        sysch = ch_map.get(s.get("system_channel_id"))
        await guild.edit(
            name=s.get("name", guild.name),
            verification_level=discord.VerificationLevel(s.get("verification_level", 0)),
            default_notifications=discord.NotificationLevel(s.get("default_notifications", 0)),
            explicit_content_filter=discord.ContentFilter(s.get("explicit_content_filter", 0)),
            afk_timeout=s.get("afk_timeout", 300),
            afk_channel=afk if isinstance(afk, discord.VoiceChannel) else None,
            system_channel=sysch if isinstance(sysch, discord.TextChannel) else None,
            reason="Backup load",
        )
    except (discord.HTTPException, ValueError) as e:
        log.warning("guild edit failed: %s", e)

    first_text = next((c for c in ch_map.values() if isinstance(c, discord.TextChannel)), None)
    return {"roles": len(role_map), "channels": len(ch_map) + len(cat_map),
            "emoji_created": made, "emoji_skipped": skipped, "emoji_failed": failed,
            "first_text": first_text}

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
