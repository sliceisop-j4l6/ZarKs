# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Backup & Templates.

backup   create | load | list | delete
template create | load | list | link | delete

`backup *` and `template create/load/list/delete` save the server *structure*
(roles, channels, permission overwrites, emojis, settings) in a local SQLite DB.
`template link` hands out Discord's own native server-template link (discord.new).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import config
from core import ui
from core.backup_db import BackupDB
from core.backup_engine import restore_guild, serialize_guild

log = logging.getLogger("zarks.backup")

MAX_BACKUPS_PER_USER = 15


def _ago(ts: int) -> str:
    return f"<t:{int(ts)}:R>"


# --- bot-themed embeds: purple ZarKs colour + the bot's own gradient emojis everywhere ---
def card(ico, name: str, title: str, body: str = "") -> discord.Embed:
    """Big-emoji heading card (same style as the help menu)."""
    text = f"{config.TITLE_HEADING}{ico.get(name)} {title}" + (f"\n{body}" if body else "")
    return discord.Embed(description=text, color=config.COLOR)


def ok(ico, text: str) -> discord.Embed:
    return discord.Embed(description=f"{ico.get('success')} **{text}**", color=config.COLOR)


def err(ico, text: str) -> discord.Embed:
    return discord.Embed(description=f"{ico.get('error')} {text}", color=config.COLOR)


class Confirm(discord.ui.View):
    def __init__(self, author_id: int, ico, confirm_label: str = "Confirm"):
        super().__init__(timeout=60)
        self.author_id = author_id
        self.ico = ico
        self.result: Optional[bool] = None
        self.confirm.label = confirm_label
        self.confirm.emoji = ico.opt("restore")
        self.cancel.emoji = ico.opt("error")

    async def interaction_check(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message("This isn't your confirmation.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm(self, i: discord.Interaction, _):
        self.result = True
        await i.response.edit_message(
            embed=card(self.ico, "restore", "Restoring…",
                       "This can take a few minutes. I'll report here when it's done."),
            view=None)
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, i: discord.Interaction, _):
        self.result = False
        await i.response.edit_message(embed=err(self.ico, "Cancelled. Nothing was changed."), view=None)
        self.stop()


class Backup(commands.Cog):
    category = "backup"

    def __init__(self, bot):
        self.bot = bot
        self.db = BackupDB()
        self._busy: set[int] = set()  # guild ids with a restore in progress

    # ------------------------------------------------------------------ helpers
    def card(self, name, title, body=""):
        return card(self.bot.ico, name, title, body)

    def ok(self, text):
        return ok(self.bot.ico, text)

    def err(self, text):
        return err(self.bot.ico, text)

    async def _notify(self, ctx: commands.Context, embed: discord.Embed):
        """Restore deletes the channel the command was used in, so reply robustly."""
        if ctx.interaction:
            try:
                return await ctx.interaction.followup.send(embed=embed, ephemeral=True)
            except discord.HTTPException:
                pass
        try:
            return await ctx.author.send(embed=embed)
        except discord.HTTPException:
            pass
        me = ctx.guild.me
        for ch in ctx.guild.text_channels:
            if ch.permissions_for(me).send_messages:
                try:
                    return await ch.send(content=ctx.author.mention, embed=embed)
                except discord.HTTPException:
                    continue

    async def _restore(self, ctx: commands.Context, data: dict, source: str):
        guild = ctx.guild
        self._busy.add(guild.id)
        try:
            stats = await restore_guild(guild, data)
            embed = self.card(
                "success", f"Restored from {source}",
                f"Roles: `{stats['roles']}` · Channels: `{stats['channels']}`\n"
                f"Emojis added: `{stats['emoji_created']}` · already there: `{stats['emoji_skipped']}`"
                f" · failed: `{stats['emoji_failed']}`")
        except discord.Forbidden:
            embed = self.err("Discord refused part of the restore. Give me **Administrator** and move my role "
                           "to the top of the role list, then try again.")
        except Exception:
            log.exception("restore failed in guild %s", guild.id)
            embed = self.err("Restore failed. Check my permissions / role position and the bot logs.")
        finally:
            self._busy.discard(guild.id)
        await self._notify(ctx, embed)

    async def _guard_restore(self, ctx: commands.Context, title: str, warning: str) -> bool:
        """Common busy-check + confirm prompt. True when the user confirmed."""
        if ctx.guild.id in self._busy:
            await ctx.reply(embed=self.err("A restore is already running in this server."), mention_author=False)
            return False
        view = Confirm(ctx.author.id, self.bot.ico, "Confirm restore")
        e = self.card("warn", title, warning)
        msg = await ctx.reply(embed=e, view=view, mention_author=False, ephemeral=True)
        await view.wait()
        if view.result is None:  # timed out
            try:
                await msg.edit(embed=self.err("Timed out. Nothing was changed."), view=None)
            except discord.HTTPException:
                pass
        return bool(view.result)

    WARN = ("This will **DELETE every channel and every role I can edit** in this server and rebuild them "
            "from the saved structure.\n"
            "Emojis are added; existing emojis are kept and same-name ones skipped.\n"
            "Messages, members and bans are **not** restored.\n\n"
            "Make sure my role is at the very top. Continue?")

    # =================================================================== BACKUP
    @commands.hybrid_group(name="backup", description="Server backup commands", invoke_without_command=True)
    @commands.guild_only()
    async def backup_group(self, ctx):
        await ui.group_help(ctx)

    @backup_group.command(name="create", description="Create a backup of this server")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    @commands.cooldown(1, 15, commands.BucketType.guild)
    async def backup_create(self, ctx):
        if await asyncio.to_thread(self.db.count_backups, ctx.author.id) >= MAX_BACKUPS_PER_USER:
            return await ctx.reply(embed=self.err(
                f"You reached the limit of **{MAX_BACKUPS_PER_USER}** backups. "
                f"Remove one with `{ctx.clean_prefix}backup delete <id>`."), mention_author=False)
        await ctx.defer(ephemeral=True)
        try:
            data = await serialize_guild(ctx.guild)
        except Exception:
            log.exception("serialize failed in guild %s", ctx.guild.id)
            return await ctx.reply(embed=self.err("Couldn't read the server structure. Check the bot logs."),
                                   mention_author=False)
        bid = await asyncio.to_thread(self.db.create_backup, ctx.author.id, ctx.guild.id, ctx.guild.name, data)
        e = self.card("backup", "Backup created")
        e.add_field(name="ID", value=f"`{bid}`")
        e.add_field(name="Roles", value=str(len(data["roles"])))
        e.add_field(name="Channels", value=str(len(data["channels"])))
        e.add_field(name="Emojis", value=str(len(data["emojis"])))
        foot = f"Load it with {ctx.clean_prefix}backup load {bid}"
        if data.get("skipped_emojis"):
            foot += f" • {data['skipped_emojis']} emoji(s) couldn't be downloaded"
        e.set_footer(text=foot)
        await ctx.reply(embed=e, mention_author=False, ephemeral=True)

    @backup_group.command(name="load", description="Restore a backup onto this server")
    @app_commands.describe(backup_id="Pick a backup (search by ID or server name)")
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(administrator=True)
    @commands.guild_only()
    @commands.cooldown(1, 30, commands.BucketType.guild)
    async def backup_load(self, ctx, backup_id: str):
        b = await asyncio.to_thread(self.db.get_backup, backup_id)
        if not b or (b["owner_id"] != ctx.author.id and b["guild_id"] != ctx.guild.id):
            return await ctx.reply(embed=self.err("Backup not found."), mention_author=False, ephemeral=True)
        ok = await self._guard_restore(
            ctx, "Load backup",
            f"Backup `{b['id']}` from **{discord.utils.escape_markdown(b['guild_name'])}** "
            f"({_ago(b['created_at'])}).\n\n{self.WARN}")
        if ok:
            await self._restore(ctx, b["data"], f"backup `{b['id']}`")

    @backup_load.autocomplete("backup_id")
    async def _backup_ac(self, i: discord.Interaction, current: str):
        if not i.guild or not getattr(i.user.guild_permissions, "administrator", False):
            return []
        items = await asyncio.to_thread(self.db.list_backups, i.user.id, i.guild.id, 100)
        q = current.casefold().strip()
        return [app_commands.Choice(name=f"{x['id']} · {x['guild_name']}"[:100], value=x["id"])
                for x in items if not q or q in x["id"] or q in x["guild_name"].casefold()][:25]

    @backup_group.command(name="list", description="List the backups you can load here")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def backup_list(self, ctx):
        items = await asyncio.to_thread(self.db.list_backups, ctx.author.id, ctx.guild.id)
        if not items:
            return await ctx.reply(embed=self.card("backup", "No backups yet", "Use `backup create` to make one."),
                                   mention_author=False, ephemeral=True)
        lines = [
            f"`{x['id']}` · **{discord.utils.escape_markdown(x['guild_name'])}** · "
            f"{x['roles']}R / {x['channels']}C / {x['emojis']}E · {_ago(x['created_at'])}"
            for x in items
        ]
        e = self.card("list", "Backups", "\n".join(lines))
        e.set_footer(text="R = roles, C = channels, E = emojis")
        await ctx.reply(embed=e, mention_author=False, ephemeral=True)

    @backup_group.command(name="delete", description="Delete a backup (cannot be undone)")
    @app_commands.describe(backup_id="Backup ID")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def backup_delete(self, ctx, backup_id: str):
        done = await asyncio.to_thread(self.db.delete_backup, backup_id, ctx.author.id, ctx.guild.id)
        await ctx.reply(embed=self.ok("Backup deleted.") if done else self.err("Backup not found."),
                        mention_author=False, ephemeral=True)

    @backup_delete.autocomplete("backup_id")
    async def _backup_del_ac(self, i: discord.Interaction, current: str):
        return await self._backup_ac(i, current)

    # ================================================================ TEMPLATE
    @commands.hybrid_group(name="template", description="Server template commands", invoke_without_command=True)
    @commands.guild_only()
    async def template_group(self, ctx):
        await ui.group_help(ctx)

    @template_group.command(name="create", description="Publish this server's structure as a public template")
    @app_commands.describe(name="Short public name for the template")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    @commands.cooldown(1, 15, commands.BucketType.guild)
    async def template_create(self, ctx, *, name: str):
        name = name.strip()[:80]
        await ctx.defer(ephemeral=True)
        try:
            data = await serialize_guild(ctx.guild)
        except Exception:
            log.exception("serialize failed in guild %s", ctx.guild.id)
            return await ctx.reply(embed=self.err("Couldn't read the server structure. Check the bot logs."),
                                   mention_author=False)
        tid = await asyncio.to_thread(self.db.create_template, ctx.author.id, ctx.guild.id,
                                      ctx.guild.name, name, data)
        e = self.card(
            "template", "Template created",
            f"Anyone who is an admin with me in their server can apply it with "
            f"`{ctx.clean_prefix}template load {tid}`.\n"
            "It's **public** and includes roles, channels, settings and emojis.")
        e.add_field(name="Name", value=discord.utils.escape_markdown(name))
        e.add_field(name="ID", value=f"`{tid}`")
        await ctx.reply(embed=e, mention_author=False, ephemeral=True)

    @template_group.command(name="load", description="Apply a public template to this server")
    @app_commands.describe(template_id="Pick a template (search by name or ID)")
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(administrator=True)
    @commands.guild_only()
    @commands.cooldown(1, 30, commands.BucketType.guild)
    async def template_load(self, ctx, template_id: str):
        t = await asyncio.to_thread(self.db.get_template, template_id)
        if not t:
            return await ctx.reply(embed=self.err("Template not found."), mention_author=False, ephemeral=True)
        ok = await self._guard_restore(
            ctx, "Load template",
            f"Template **{discord.utils.escape_markdown(t['name'])}** (`{t['id']}`).\n\n{self.WARN}")
        if ok:
            await self._restore(ctx, t["data"], f"template `{t['id']}`")

    @template_load.autocomplete("template_id")
    async def _template_ac(self, i: discord.Interaction, current: str):
        items = await asyncio.to_thread(self.db.list_templates, current, 25)
        return [app_commands.Choice(name=f"{x['name']} · {x['id']}"[:100], value=x["id"]) for x in items]

    @template_group.command(name="list", description="List recent public templates")
    async def template_list(self, ctx):
        items = await asyncio.to_thread(self.db.list_templates, "", 25)
        if not items:
            return await ctx.reply(embed=self.card("template", "No templates yet", "Make one with `template create`."),
                                   mention_author=False, ephemeral=True)
        lines = [
            f"`{x['id']}` · **{discord.utils.escape_markdown(x['name'])}** · "
            f"{x['roles']}R / {x['channels']}C / {x['emojis']}E · {_ago(x['created_at'])}"
            for x in items
        ]
        e = self.card("template", "Public templates", "\n".join(lines))
        e.set_footer(text=f"Apply one with {ctx.clean_prefix}template load <id>")
        await ctx.reply(embed=e, mention_author=False, ephemeral=True)

    @template_group.command(name="link", description="Get this server's Discord template link (discord.new)")
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_guild=True)
    @commands.guild_only()
    @commands.cooldown(1, 10, commands.BucketType.guild)
    async def template_link(self, ctx):
        await ctx.defer(ephemeral=True)
        try:
            existing = await ctx.guild.templates()
            if existing:
                tpl = existing[0]
                try:
                    tpl = await tpl.sync()  # refresh it with the server's current structure
                except discord.HTTPException:
                    pass
            else:
                tpl = await ctx.guild.create_template(
                    name=ctx.guild.name[:100], description=f"Created with {config.BOT_NAME}")
        except discord.HTTPException as e:
            return await ctx.reply(embed=self.err(f"Discord refused to make a template link: {e.text or e}"),
                                   mention_author=False)
        e = self.card("link", "Server template link", tpl.url)
        e.add_field(name="Uses", value=str(tpl.uses))
        e.set_footer(text="Synced with the server's current structure")
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Open template", emoji=self.bot.ico.opt("link"), url=tpl.url))
        await ctx.reply(embed=e, view=view, mention_author=False, ephemeral=True)

    @template_group.command(name="delete", description="Delete a public template you made")
    @app_commands.describe(template_id="Template ID")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def template_delete(self, ctx, template_id: str):
        done = await asyncio.to_thread(self.db.delete_template, template_id, ctx.author.id, ctx.guild.id)
        await ctx.reply(embed=self.ok("Template deleted.") if done else
                        self.err("Template not found, or it wasn't made by you or this server."),
                        mention_author=False, ephemeral=True)

    @template_delete.autocomplete("template_id")
    async def _template_del_ac(self, i: discord.Interaction, current: str):
        return await self._template_ac(i, current)


async def setup(bot):
    await bot.add_cog(Backup(bot))

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
