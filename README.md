# ZarKs Discord Bot

A faithful recreation of the **ZarKs Ultimate** Discord bot with purple phoenix branding.

## Quick Start

```bash
# 1. Install Python 3.11+ and FFmpeg (music requires FFmpeg on PATH)
#    - Windows: https://www.gyan.dev/ffmpeg/builds/
#    - Linux:   sudo apt install ffmpeg
#    - macOS:   brew install ffmpeg

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Configure
cp .env.example .env
# Edit .env and set DISCORD_TOKEN (required) plus optional fields

# 4. Run
python main.py
```

## Bot Setup (Discord Portal)

1. Go to https://discord.com/developers/applications and create an application.
2. In **Bot** tab: enable **Message Content Intent** and **Server Members Intent**.
3. Copy the **Token** and paste it as `DISCORD_TOKEN` in your `.env`.
4. In **OAuth2 → URL Generator** pick scopes `bot` + `applications.commands`,
   permissions: `Administrator` (or at minimum Send Messages, Embed Links, Read
   Message History, Connect, Speak, Manage Messages, Ban Members, Manage Emojis).
5. Invite the bot with the generated URL.

## Environment Variables (`.env`)

| Variable | Required | Description |
|----------|----------|-------------|
| `DISCORD_TOKEN` | ✅ | Your bot token |
| `DEFAULT_PREFIX` | | Command prefix (default `+`) |
| `OWNER_IDS` | | Comma-separated owner Discord IDs |
| `SUPPORT_URL` | `https://dsc.gg/vestrlbot` | Support server link shown on `@mention` and `/invite` |
| `LOGO_URL` | | Override bot logo in embeds (leave blank to use generated asset) |
| `BANNER_URL` | | Override banner image (leave blank to use generated asset) |
| `AI_API_KEY` | | OpenAI / OpenRouter / Groq / Ollama key for AI chat feature |
| `AI_BASE_URL` | | API base URL (default `https://api.openai.com/v1`) |
| `AI_MODEL` | | Model name (default `gpt-4o-mini`) |

## Commands (50 total)

### 🎵 Music
| Command | Description |
|---------|-------------|
| `play <query/url>` | Play a song or add to queue |
| `playnow <query>` | Play immediately, skipping current |
| `playtop <query>` | Add to top of queue |
| `pause` / `resume` | Pause / resume playback |
| `skip` | Skip current track |
| `stop` | Stop and clear queue |
| `previous` | Play previous track |
| `queue` | Show the queue |
| `remove <pos>` | Remove track from queue |
| `move <from> <to>` | Move track in queue |
| `shuffle` | Shuffle the queue |
| `clear` | Clear queue (keep current) |
| `loop <off/track/queue>` | Set loop mode |
| `replay` | Replay from beginning |
| `seek <time>` | Seek (e.g. `1:30` or `90`) |
| `volume [0-200]` | Set / show volume |
| `lyrics [query]` | Get lyrics |
| `connect` / `disconnect` | Join / leave VC |
| `djrole [role]` | Set DJ role |
| `autoplay` | Toggle autoplay |
| `247` | Toggle 24/7 mode |
| `filter apply <name>` | Apply audio filter |
| `filter list` | List filters |
| `filter off` | Remove filter |

**Filters:** bassboost · nightcore · vaporwave · 8d · karaoke · treble · tremolo · vibrato

### 🤖 AI (requires API key)
| Command | Description |
|---------|-------------|
| `ai activate [channel]` | Enable AI in channel or server-wide |
| `ai deactivate [channel]` | Disable AI |

Once activated the AI answers **only when you @mention the bot or reply to one of its messages** (it talks in Hinglish). The **bot owner** (`OWNER_IDS`) can simply tell it what to do ("is bande ko ban kar de", "50 msg uda de", "gaana chala de") and it performs the action directly via tool-calling, with no commands needed. This needs a model/provider that supports OpenAI-style function calling (gpt-4o-mini, Groq llama-3.3, OpenRouter models etc.); otherwise it falls back to plain chat.

Reaction memes live in `assets/memes/` (file name = tag the AI can use, e.g. `arre_aap_bhi_na.png`). Drop in more.

### 🔧 Utility
| Command | Description |
|---------|-------------|
| `info user [@user]` | User info |
| `info server` | Server info |
| `user avatar [@user]` | User avatar |
| `user banner [@user]` | User banner |
| `server avatar` | Server icon |
| `server banner` | Server banner |
| `add_emojis` | Browse server emojis |
| `ping` | Latency |
| `uptime` | Bot uptime |
| `stats` | Bot statistics |

### 🛡️ Moderation
| Command | Description |
|---------|-------------|
| `ban <user> [days] [reason]` | Ban a user |
| `purge <amount> [@user]` | Bulk-delete messages |

### 💾 Backup *(new)*
| Command | Description |
|---------|-------------|
| `backup create` | Save this server's roles, channels, permissions, emojis & settings |
| `backup load <id>` | Restore a backup onto this server (wipes channels + editable roles) |
| `backup list` | List backups you can load here |
| `backup delete <id>` | Delete a backup |
| `template create <name>` | Publish this server's structure as a public template |
| `template load <id>` | Apply a public template to this server |
| `template list` | List public templates |
| `template link` | Get this server's native Discord template link (`discord.new/...`) |
| `template delete <id>` | Delete a template you made |

Admin only. `backup load` / `template load` need the bot to have **Administrator** with its role at the top.
Messages, members and bans are not backed up. Data is stored in `data/backups.db`.

### 🎉 Giveaway
| Command | Description |
|---------|-------------|
| `gcreate <duration> <winners> <prize>` | Start giveaway (e.g. `+gcreate 1h 2 Nitro`) |
| `gend <message_id>` | End a giveaway early |
| `greroll <message_id> [winners]` | Re-roll winner |

### ⏱️ Up Tracker *(new)*
| Command | Description |
|---------|-------------|
| `tracker setup <target> [#channel] [@role] [@user]` | Track a mentioned Discord member's online/offline status, or monitor a URL |
| `tracker remove [target]` | Remove directly or choose from a dropdown |
| `tracker edit <target> [#channel] [@role] [@user] [clear_ping]` | Edit destination and notification pings |
| `tracker list` | Paginated tracker list with live status |

### 🖌️ prefix
| Command | Description |
|---------|-------------|
| `prefix set <prefix>` | Set custom prefix |
| `prefix reset` | Reset to default |
| `prefix show` | Show current prefix |
| `noprefix add <id>` | Grant no-prefix (owner) |
| `noprefix remove <id>` | Revoke no-prefix (owner) |
| `noprefix list` | List exemptions (owner) |

### 🏆 Counting *(coming soon)*

## Assets

All images are auto-generated on first run using Pillow:

- `assets/logo.png` — bot avatar (purple phoenix emblem)
- `assets/banner.png` — wide banner used in help embeds
- `assets/emojis/*.png` — 11 category icons uploaded as application emojis

Replace any of these files with your own art before starting the bot. To force a re-upload of an emoji, delete it from the Discord Developer Portal → Emojis page.

## File Structure

```
zarks-bot/
├── main.py           # Bot entry point
├── config.py         # Env-var loader
├── requirements.txt
├── .env.example
├── README.md
├── core/
│   ├── assetgen.py   # Generates logo/banner/emoji PNGs
│   ├── backup_db.py  # SQLite storage for backups/templates
│   ├── backup_engine.py # Guild serialize + restore
│   ├── emojis.py     # Application-emoji uploader
│   ├── store.py      # JSON persistence
│   └── ui.py         # Embed helpers, Paginator
├── cogs/
│   ├── ai.py
│   ├── backup.py     # backup + template commands
│   ├── events.py     # on_message (mention reply) + error handler
│   ├── giveaway.py
│   ├── help.py       # +help / /help with dropdown menus
│   ├── moderation.py
│   ├── music.py      # yt-dlp + FFmpeg player
│   ├── prefix.py
│   ├── tracker.py
│   └── utility.py
└── data/
    └── store.json    # Auto-created on first run
```

## What's new

**Help menu** — Components V2 layout matching ZarKs Ultimate: banner on top, title, prefix + command count with logo, category list, Privacy/Terms/Dashboard links (set `PRIVACY_URL`, `TERMS_URL`, `DASHBOARD_URL` in `.env`), and *General Menu* + *Economy Menu* dropdowns. Ticket and Actions show "Coming Soon" until a cog sets `category = "ticket"` / `"actions"`. (needs `discord.py >= 2.6`).

**Moderation** — `ban` (temp-bans now survive restarts), `unban`, `kick`, `timeout`, `untimeout`,
`warn`, `warnings`, `delwarn`, `clearwarns`, `lock`, `unlock`, `slowmode`, `modlog`, `purge`.
Role-hierarchy checks on every action; set a log channel with `modlog #channel`.

**Giveaway** — saved to disk (survive restarts), exact timestamps, `glist`, `gdelete`, safer `gend`/`greroll`.

**Music** — `nowplaying` (progress bar), `search` (pick from a dropdown), `skipto`, `voteskip`,
volume buttons on the player.

**Utility** — `poll`, `remind` / `reminders` (persistent), `afk`, `invite`, `roleinfo`.


### Tracker configuration note
For Discord member tracking, enable **Presence Intent** and **Server Members Intent**
in the Discord Developer Portal as well as in `main.py`. Mention a member/bot as
the target, for example `+tracker setup @FRIDAY #welcome @Staff @DSG`. URL targets
continue to be checked on the polling interval.


## AntiNuke (`cogs/antinuke.py`)
`+antinuke enable` (server owner only) runs the live setup checklist: checks bot permissions + role position, creates the **[Z+] Quarantine** role, locks it in every channel, creates **#antinuke-log**, whitelists the owner, applies default limits and activates protection.

Commands: `antinuke enable`, `antinuke disable`, `quarantine <user> [reason]`, `unquarantine <user>` (plus `backup create` / `backup restore` from the backup cog).

Needs: Administrator (or Manage Roles/Channels/Webhooks, Ban/Kick, View Audit Log) and the **bot role placed above all other roles**. Anyone not owner/whitelisted who deletes/creates channels or roles, mass bans/kicks, adds bots, creates webhooks or grants dangerous permissions is punished (default: quarantine) and the damage is rolled back.


## Credits

- **Project:** ZarKs
- **Author:** holdsworld (v e x o)
- **Organization:** FerenX Development
- **Support Server:** https://dsc.gg/vestrlbot
- **GitHub:** https://github.com/sliceisop-j4l6
