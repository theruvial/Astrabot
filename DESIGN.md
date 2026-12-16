# Astrabot — Design Document

How Astrabot fits together and why. Read this once before changing code, then only the doc for the part you are changing (§7 and §8 say which). The rules for agents are in [AGENTS.md](AGENTS.md).

Last full review of the code against these docs: **2026-11-17** (Claude Code, Opus 5.5), before they were split into separate files on 2026-12-15.

---

## 0. For agents

The rules (branches, approvals, credentials, line endings, when to update docs) moved to [AGENTS.md](AGENTS.md), where every tool loads them by itself. Section numbers here are kept stable, because code comments and older notes refer to them.

---

## 1. What Astrabot is

### 1.1 Overview

A personal Discord bot (discord.py 2.7, slash commands, SQLite) running since 2019 on Thea's Windows machine. It began as a points/roles bot for a friends' server and is now a small platform:

| Area | What it does | Section |
|---|---|---|
| Audiobook requests | Public website + Discord embeds for requesting books for Thea's Audiobookshelf server; watches Transmission and Audiobookshelf to move requests along automatically | §7.1 |
| Team tasks | Reads #astra-feedback in the mcdungeons guild, classifies messages with the local AstraThought model, manages the team to-do list on the wiki backend | §7.2 |
| Wiki | `/wiki` sends the Aboard the Astra mechanics wiki as one HTML file | §7.3 |
| Portfolio | Serves theruvial.com from Thea's CV, with owner approval of every CV change | §7.4 |
| Music and clips | `/play` queue from YouTube/YT Music/SoundCloud/Spotify; `/clip`, `/sclip`, `/cplay` for sound clips | §7.5, §7.6 |
| Moderation | `/kick`, `/purge`, `/speak`, `/reloadcog`, stream presence; also the console's reload/alert flag watcher | §7.7 |
| Self-update | Polls git every 15 min, pulls and hot-reloads only changed cogs | §7.8 |
| Golurk-Agent | Allowlisted users talk to the house in Discord through the local `ha_agent` (Qwen on Ollama); risky actions need an Allow button | §7.10 |
| Golurk Console | Tkinter control panel that runs and supervises the bot and its sibling services | §8 |
| Legacy cogs | 2019–2021 economy, roles, shop, gambling, pets, houses; in the repo, off by default | §7.9 |

### 1.2 Architecture at a glance

```
startConsole.bat ──> astra_console.py (Golurk Console, tkinter)
                       ├─ bot.py  (py -3.14 -u)            Discord gateway
                       │    ├─ cogs.audiobooks ── aiohttp web UI :13380 (requests.theruvial.com)
                       │    │     ├─ TorrentWatcher  → Transmission RPC <ubuntu-server>:9092
                       │    │     ├─ LibraryWatcher  → Audiobookshelf audio.theruvial.com
                       │    │     └─ intake :13385   ← Automated Librarian on <ubuntu-server> (private, secret)
                       │    ├─ cogs.portfolio  ── aiohttp :13384 (theruvial.com), polls GitHub CV
                       │    ├─ cogs.tasks      → classifier :13383, wiki backend :13382
                       │    ├─ cogs.wiki       → wiki backend :13382
                       │    ├─ cogs.music / cogs.clip → yt-dlp + FFmpeg → voice
                       │    ├─ cogs.moderation (polls logs/*.flag every 2 s)
                       │    ├─ cogs.selfupdate (git fetch/pull every 15 min)
                       │    └─ cogs.golurk_agent → ha_agent → Ollama 127.0.0.1:11434 + Home Assistant <home-assistant> (port 80)
                       ├─ absLogin app.py                 :13381 (audio.theruvial.com/signup)
                       ├─ wiki backend server.py          :13382 (Aboard the Astra repo, loopback)
                       ├─ AstraThought classifier         :13383 (separate repo + venv; or an SSH tunnel to it on Amethyst, `classifier.ssh`)
                       └─ extra services from console.json (e.g. Dragonwilds server)
nginx on <ubuntu-server> terminates TLS and proxies the public hostnames to <bot-host>.
```

Bot host: Windows 11, **`<bot-host>`**, checkout `X:\codingShit\Astrabot` (local NTFS disk `extraShitMkX`; moved off Google Drive `G:\My Drive\codingShit\Astrabot` on 2026-12-09, see §8 and §14), with `absLogin` next to it in `X:\codingShit\absLogin`. The Startup folder's `Golurk Console.bat` starts it. Nginx/Audiobookshelf/Transmission host: Ubuntu `thea-ubuntu-server`, **`<ubuntu-server>`**.

### 1.3 Who wrote what

| Files | Origin |
|---|---|
| `config.py`, `cogs/roles.py`, `points.py`, `gambling.py`, `shop.py`, `pet.py`, `house.py`, `test.py`, `cogs/__init__.py` | Thea, 2019–2021, by hand (ported to slash commands by an agent in 2026) |
| `bot.py` | Thea 2019; agents since 2026 (discord.py 2 port, logging, command sync, config-driven cogs) |
| `cogs/music.py`, `cogs/clip.py` | Thea 2020; ported and largely rewritten by agents in 2026 (multi-provider search, playlists, progress logging, clip cutting, cookies) |
| `cogs/tasks.py` | Started as Thea's 2020 Trello tasks cog; fully rewritten by agents 2026-11 |
| Everything else in `cogs/` (audiobooks*, wiki, selfupdate, portfolio*, owner), `astra_console.py`, `console_*.py`, `startup_cogs.py`, `startConsole.bat`, `scripts/`, `tests/`, `docs/` | AI agents (Muse, Claude Code) at Thea's direction, 2026-10-29 onward |
| `startBot.bat` | Thea 2021; crash handling and logging by agents 2026-11-05 |

---

## 2. Repository map

```
bot.py                  Astrabot(commands.Bot): creates thi.db tables, loads cogs, syncs commands
config.py               config = json.load("config.json") at import (the only config loader)
startup_cogs.py         extensions_from_config(): "cogs" list in config.json → extension names
config.example.json     tracked template of config.json (no secrets)
console.example.json    tracked template of console.json
astra_console.py        Golurk Console (tkinter), supervisors, watchdog, decisions panel
console_services.py     pure helpers for console extra services and console.json
console_settings.py     the console's Settings window
console_terminal.py     embedded terminal for the console (ConPTY via pywinpty + pyte screen)
console_strata.py       Strata runtime start/stop/restart for the console (plan-guarded); SSH tunnel for a remote server
console_job.py          Windows job object: ends the console's own programs when its process ends
console_wiki.py         where the wiki backend's task list lives; the guarded one-time move (§8)
console_remote.py       watch-only remote feed of the console's panes (HTTP + WebSocket, docs/CONSOLE_REMOTE.md)
startConsole.bat        opens the console through its deployment launcher
console_deploy.py       opt-in local verification, backup, startup checks and code rollback
bot_deploy.py           headless bot-only runner for the launcher's --bot mode (docs/CONSOLE_INTERNALS.md)
startBot.bat            plain launcher: pulls, starts absLogin, runs bot with crash restarts
startBot.sh             empty (unused)
requirements.txt        Python packages for the bot and the console (§5)
LICENSE                 MIT; does not cover the wiki copy in older commits (README "License")
cogs/
  audiobooks.py         cog: Discord embeds/buttons, /email_user, starts web UI + watchers
  audiobooks_db.py      SQLite layer for audiobooks.db (users, sessions, requests, migrations)
  audiobooks_web.py     aiohttp site: user pages, admin dashboard, JSON API
  audiobooks_access.py  pure rules: home-network admin check, proxy trust, invite code
  audiobooks_providers.py  link validation for Audible/Amazon/Spotify/Apple/Google/Goodreads, series
  audiobooks_notify.py  SMTP email sending
  audiobooks_torrents.py  Transmission RPC client + strict request↔torrent matcher + watcher
  audiobooks_library.py Audiobookshelf client + matcher + watcher (closes In Progress requests)
  tasks.py              cog: classifier pipeline, review flow, #todo board, /task_* commands
  wiki.py               cog: /wiki; its fallback wiki.html is untracked, on the host only
  portfolio.py          cog: theruvial.com server, CV watcher, owner approval DMs
  portfolio_cv.py       pure: CV Markdown → safe HTML, publish rules, change summary
  portfolio_render.py   pure: CV → hero/cards/chips/timeline layout
  portfolio_page.html   template for the rendered page; portfolio.html = bundled fallback page
  owner.py              who the bot DMs (team-owned app workaround)
  music.py              cog: /play and queue; shared yt-dlp/FFmpeg helpers used by clip.py
  clip.py               cog: /clip, /sclip, /cplay
  moderation.py         cog: moderation commands + console flag watcher
  selfupdate.py         cog: git poll + hot reload
  golurk_agent.py       cog: Discord <-> the local agent (ha_agent package, separate repo)
  roles.py points.py gambling.py shop.py pet.py house.py test.py   legacy cogs (§7.9)
scripts/                one-off tools: backfill_audiobook_titles, check_torrents, check_library,
                        export_youtube_cookies
automated-librarian/      server-side companion that runs on the Ubuntu server, not the PC: files torrents into the
                        Audiobookshelf library (see §9); has its own tests/ and README.md
tests/                  unittest suites (353 tests on 2026-11-24; one known console-test failure, §11)
docs/                   cogs/ (one file per cog, §7), CONSOLE.md (using the console), CONSOLE_INTERNALS.md (§8),
                        CONSOLE_REMOTE.md (remote feed protocol), AUDIOBOOKS.md (what users see),
                        README_tasks.md, LIBRARIAN_INTAKE.md (librarian ↔ bot contract), YOUTUBE_COOKIES.md,
                        AGENT_COG_DESIGN.md (copy of ha-agent's COG_GUIDE.md),
                        CHANGELOG-2026-11.md, CHANGELOG-2026-12.md (history, not required reading)
AGENTS.md               the rules for every agent; CLAUDE.md imports it
.githooks/              branch rules as Git hooks; on with: git config core.hooksPath .githooks
Saved/                  saved clips for /sclip and /cplay (only .keepfolder.txt is tracked)
```

Untracked on the host only: `cogs/wiki.html`, `config.json` (+ `.bak`), `console.json`, `cookies.txt`, `audiobooks.db` (+ dated `.bak` copies made by migrations), `thi.db`, `logs/`, `data/`, `backups/`.

---

## 3. Runtime: how the bot starts

1. `bot.py` imports `config` (reads `config.json` from the **current directory**; the launchers `cd` to the repo first).
2. `Astrabot.__init__`: prefix from `config["prefix"]`, `Intents.all()`, `heartbeat_timeout=150`.
3. `setup_hook`: opens `thi.db` (name from `config["db"]`, `.db` added if missing) as `bot.db` with `sqlite3.Row`, creates the legacy tables (`exp`, `bucks`, `jackpot`, `tasks`, `roles`, `fct_pet_hp`, `fct_pet_xp`, `fct_pet_stats`, `dim_pet`), then loads each cog from `extensions_from_config(config)`. A cog that fails to load is printed and skipped; the bot keeps starting.
4. First `on_ready`: `_sync_commands()` does one global `tree.sync()` and then a per-guild sync of every guild (clears stale per-guild copies from an old design). Presence: listening to "Metronome rant about girls".
5. Logging: `discord.utils.setup_logging(level=INFO)` in `__main__`, because `bot.start()` sets up none. Cogs use named loggers (`audiobooks`, `portfolio`, `selfupdate`, `tasks`, ...); `music.py` has its own `log()` that prints with timestamps.

**Which cogs load** is the `"cogs"` list in `config.json` (since 2026-11-16): short (`tasks`) or full (`cogs.tasks`) names, order kept, duplicates dropped, invalid names skipped with a warning. No key → `DEFAULT_COGS` in `startup_cogs.py` (moderation, tasks, clip, audiobooks, wiki, portfolio, selfupdate). Empty list → nothing. A list change needs a restart, or `/reloadcog` for a cog already loaded.

**Golurk-Agent** loads as `cogs.golurk_agent`. Startup and manual reload accept `homeassistant` and `Golurk-Agent` as aliases and resolve them to the same extension.

**Host's list on 2026-11-17:** moderation, tasks, clip, music, audiobooks, wiki, portfolio, selfupdate.

**Command scope:** commands are global unless a cog uses `app_commands.guilds(...)`. Audiobooks commands (`/email_user`) are limited to Thea's guild `454792201633792001` (`audiobooks.guild_id`, falling back to `DEFAULT_GUILD_ID`, never global); the cog syncs that guild in `setup()`. `/todo` answers only in mcdungeons (`TEAM_GUILD_ID 1407601802827792525`). Tests: `tests/test_guild_commands.py`.

**Intents:** `Intents.all()` means all three privileged intents must be on in the Developer Portal, or the bot exits with `PrivilegedIntentsRequired`. Message Content is genuinely needed by `cogs.tasks` (reads #astra-feedback) and the legacy points/shop listeners; Members by legacy roles. Tightening intents is a possible cleanup, not done.

**Invite:** scopes `bot applications.commands`; app id `622544371098845221`. Permissions needed by the loaded cogs: View Channel, Send Messages, Embed Links, Attach Files (`/wiki`, `/todo`, `/sclip`), Read Message History, Manage Messages (`/purge`, audiobooks channel resync, task message deletes), Manage Threads (review threads), Kick Members (`/kick`), Connect + Speak (music/clip).

---

## 4. Configuration reference

All settings are in the host's `config.json` (untracked; `config.example.json` shows the shape) or environment variables set with `setx`. Secrets never go in the repo, in docs, or in this file.

### 4.1 `config.json` keys

| Key | Used by | Notes |
|---|---|---|
| `prefix`, `description`, `token` | bot.py | token is the bot's secret |
| `db` | bot.py | legacy SQLite file, default `thi.db` |
| `cogs` | startup_cogs.py | list of cogs to load (§3) |
| `owner_id` | owner.py via moderation | who gets watchdog DMs; default Thea's id |
| `cookiesFile` | music/clip, export script | default `cookies.txt` (§7.5) |
| `spotifyClientId`, `spotifyClientSecret` | music | optional; Spotify links need them and the `spotipy` package |
| `maxClipSeconds` | clip | default 300 |
| `savedClipsChannel` | clip | channel id; falls back to a channel named `saved-clips` |
| `audiobooks` | audiobooks* | object: `guild_id`, `request_channel_id`, `web_host`, `web_port` (13380), `db_path`, `admin_user_ids`, `admin_email`, `invite_code`, `trusted_proxies`, `admin_networks`, `email` (SMTP), `torrents` {enabled, dry_run, url, username, password, interval_seconds}, `library` {enabled, dry_run, url, api_key, library_id, interval_seconds}, `intake` {enabled, dry_run, host, port (13385), secret, allowed_ips} |
| `portfolio` | portfolio | object: `web_host` (0.0.0.0), `web_port` (13384), `cv_watch`, `cv_repo`, `cv_path`, `cv_branch`, `cv_poll_minutes` (10), `cv_auto_publish` (false), `data_dir`, `owner_id` |
| `tasks` | tasks | optional object overriding classifier/wiki URLs and paths |
| `selfupdate` | selfupdate | object: `enabled`, `interval_minutes` |
| `golurk_agent` | golurk_agent | `homeassistant` is a fallback when the new key is absent. Object: `folder_approver_ids` (Discord folder approvers), `allowed_user_ids` (default Thea), `channel_id`, `ha_token` (blank = env `HA_TOKEN`), `ha_url`, `ollama_url`, `llm_url` (Strata/OpenAI-style URL ending in `/v1`; passed only when set), `model`, `timeout_seconds` (180), `show_steps` (default true: post thinking and tool calls live, §7.10), `fake_ha` (dev mode), `fake_ha_path` (§7.10) |
| `roles`, `crewmate`, `updates`, `rolesMessageID`, `updatesEmojiID`, `welcomeChannel` | legacy roles | ids |
| `botShop`, `workChannel` | legacy shop | ids |
| `be_webhook`, `bl_webhook`, `gd_webhook` | legacy house | webhook URLs (secrets) |
| `savedClipsChannel`, `roles`... | | the zeroed keys in the example are legacy placeholders |

Addresses in angle brackets, here and in `docs/`, stand for real ones in Thea's private notes. Known non-secret host values: guild `454792201633792001`, requests channel `1565347062965477386`, admin user `151408413744693248`, trusted proxy `<ubuntu-server>`, admin network `<home-network>`.

### 4.2 Environment variables

| Var | Used by |
|---|---|
| `WIKI_API_KEY`, `WIKI_API_URL` | wiki, tasks (shared secret header `X-Astra-Wiki-Key`; default URL `http://127.0.0.1:13382`) |
| `TASKS_CLASSIFIER_URL`, `TASKS_LABELS_PATH`, `TASKS_OVERRIDES_PATH`, `TASKS_STATE_PATH`, `TASKS_TODO_MARKDOWN_PATH`, `TASKS_RETRAIN_MARKER_PATH` | tasks (defaults under `data/`) |
| `ABS_API_KEY` | absLogin; audiobooks library watcher when `library.api_key` is blank |
| `AUDIOBOOKS_INTAKE_SECRET` | audiobooks librarian intake when `intake.secret` is blank (shared with the Automated Librarian on the Ubuntu server) |
| `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_SMTP_USER`, `EMAIL_SMTP_PASSWORD`, `EMAIL_FROM_ADDRESS` | audiobooks_notify (override `audiobooks.email`) |
| `AUDIOBOOKS_CHANNEL_ID`, `AUDIOBOOKS_WEB_HOST`, `AUDIOBOOKS_WEB_PORT`, `AUDIOBOOKS_DB_PATH`, `AUDIOBOOKS_ADMIN_IDS`, `AUDIOBOOKS_ADMIN_EMAIL` | audiobooks overrides |
| `PORTFOLIO_WEB_HOST`, `PORTFOLIO_WEB_PORT` | portfolio overrides |
| `SELFUPDATE_ENABLED`, `SELFUPDATE_INTERVAL_MINUTES` | selfupdate overrides |
| `HA_TOKEN` | Golurk-Agent (Home Assistant long-lived token, made by Thea) when `ha_token` is blank; `HA_URL`, `OLLAMA_URL`, `HA_AGENT_MODEL` are read by the agent itself when the config keys are blank |
| `GITHUB_TOKEN` | wiki backend (not the bot) |
| `SIGNUP_CONFIG` | absLogin, path to its config.json |

---

## 5. Host, launchers and deployment

- **Run everything with `startConsole.bat`** (opens the checked-out console via `console_deploy.py`, §8). `startBot.bat` is the older plain launcher (pulls, starts absLogin in its own window, runs the bot with crash restarts). Use one, never both: each starts its own bot. The plain launcher is unavailable while guarded deployment is enabled.
- **At logon:** the Startup folder's `Golurk Console.bat` (not in the repo) calls `X:\codingShit\Astrabot\startConsole.bat`. Until 2026-12-09 it pointed at G: and waited up to 3 minutes for Google Drive to mount. Start the console through Explorer or that script, never from an agent's shell, so it does not inherit the agent's environment or process tree.
- **Crash handling (both):** output appended to `logs\bot.log` (UTF-8); each start/stop with exit code in `logs\crashes.log`; restart after 10 s; stop after 5 crashes in a row; exit code 0 stops normally. The console also logs `logs\wiki.log`, `logs\absLogin.log`, `logs\classifier.log`.
- **Python packages:** `py -3.14 -m pip install -r requirements.txt` (added 2026-11-29). Minimums are the host's versions of that day, upper limits only against new major versions; yt-dlp has none so it can be kept current. Voice is listed as `PyNaCl` and `davey`, **not** `discord.py[voice]`: discord.py 2.7.1 caps that extra at `PyNaCl<1.6` and the host runs 1.6.2 (`pip check` does not look at extras). `ha_agent` is left out on purpose: it is a local project (`pip install -e`, §7.10) and must never be installed from an index by name. A new third-party import needs a line there.
- **Piped Python:** always `-u` and `PYTHONIOENCODING=utf-8`, or prints are buffered and emoji crash cp1252.
- **Going live:** with guarded deployment enabled, the launcher checks `origin/master` and brings up the verified revision (§8). Otherwise the cog self-updater (§7.8) or **Pull + Restart** pulls changes. Opening the console starts the checked-out revision. Core and launcher changes require restarting the relevant processes. `config.json` changes need a restart (or a cog reload for cog-specific keys).
- The **Restart** buttons on the Site, Golurk-Agent and Portfolio panes in the console write the cog name to `logs\reload_cog.flag`; `cogs/moderation.py` polls it every 2 s and calls `reload_extension`. Reloading audiobooks re-runs `cog_load`, which clears and re-posts the requests channel.
- **Watchdog alerts:** the console writes `logs\watchdog_alert.flag`; moderation DMs the owner its text.
- **Databases:** `audiobooks.db` (requests site) and `thi.db` (legacy) are untracked. Never switch branches in a way that would replace them; schema migrations back the file up first (`audiobooks.db.pre-*.bak`).
- **No process killing at launcher start** (Thea's choice). The console frees each service's port before starting it.
- **Host checkout is on `master`** and follows `origin/master`. The old `bot.py` divergence is gone: cog choice lives in `config.json`.

---

## 6. Data stores

| Store | Owner | Contents |
|---|---|---|
| `audiobooks.db` | audiobooks_db | `users(email PK, firstName)`, `sessions`, `requests(id, requester, bookName, author, linkToBook, status, discord message id, created...)`; legacy `*_phone_legacy` tables from the 2026-10-29 email migration |
| `thi.db` | bot.py, legacy cogs | append-only ledgers `exp`, `bucks`, `jackpot`; `roles` (emoji→role), legacy `tasks`, pet tables |
| `data/tasks_state.json`, `task_labels.jsonl`, `task_overrides.json`, `task_labels_last_retrain.json`, `TODO.md` | tasks | message↔task state, human rulings (training labels), live overrides, retrain marker, live to-do list |
| `data/portfolio_*` | portfolio | approved CV, pending CV, ETag, rendered page |
| `Saved/*.mp3` | clip | saved clips |
| `console.json` | console | window state, extra services, Strata and classifier remotes |
| wiki `tasks.json` | wiki backend (not this repo) | the team's task list. In the wiki checkout's `Tools/wiki/backend/data/` unless `wiki.tasks_file` moves it (§8); `data/wiki_tasks_moved.json` records a move |
| `logs/` | launchers, console | logs, flags, `watchdog_restarts.json` |

---

## 7. Cogs

Each cog's behaviour, decisions and traps are in its own file. Read the one you are changing.

| § | Cog | Read |
|---|---|---|
| 7.1 | Audiobooks (`cogs/audiobooks*.py`), the main feature | [docs/cogs/audiobooks.md](docs/cogs/audiobooks.md); for users: [docs/AUDIOBOOKS.md](docs/AUDIOBOOKS.md) |
| 7.2 | Tasks (`cogs/tasks.py`) | [docs/cogs/tasks.md](docs/cogs/tasks.md); full behaviour: [docs/README_tasks.md](docs/README_tasks.md) |
| 7.3 | Wiki (`cogs/wiki.py`) | [docs/cogs/wiki.md](docs/cogs/wiki.md) |
| 7.4 | Portfolio (`cogs/portfolio*.py`) | [docs/cogs/portfolio.md](docs/cogs/portfolio.md) |
| 7.5, 7.6 | Music and clip (`cogs/music.py`, `cogs/clip.py`) | [docs/cogs/music_clip.md](docs/cogs/music_clip.md); cookies: [docs/YOUTUBE_COOKIES.md](docs/YOUTUBE_COOKIES.md) |
| 7.7, 7.8 | Moderation and self-update | [docs/cogs/moderation_selfupdate.md](docs/cogs/moderation_selfupdate.md) |
| 7.9 | Legacy cogs, off by default | [docs/cogs/legacy.md](docs/cogs/legacy.md) |
| 7.10 | Golurk-Agent (`cogs/golurk_agent.py`) | [docs/cogs/golurk_agent.md](docs/cogs/golurk_agent.md); the agent's guide: [docs/AGENT_COG_DESIGN.md](docs/AGENT_COG_DESIGN.md) |

---

## 8. Golurk Console

The tkinter control panel that runs and supervises the bot and its sibling services (`astra_console.py`, `console_*.py`). Using it: [docs/CONSOLE.md](docs/CONSOLE.md). How it works inside, its decisions and the faults found so far: [docs/CONSOLE_INTERNALS.md](docs/CONSOLE_INTERNALS.md). Its phone feed: [docs/CONSOLE_REMOTE.md](docs/CONSOLE_REMOTE.md).

Know these before touching it:

- Every `subprocess` call passes `stdin=subprocess.DEVNULL`; without it the console cannot stop its services under `pythonw`. A test checks this.
- Never put the console's own process in its Windows job object: everything it starts would join, including the Strata server.
- Guarded deployment is live on the host: a commit on `origin/master` is tested and deployed by itself. Changes to the control files (`CONTROL_FILES` in `console_deploy.py`) need a manual deployment.
- **Bot-only mode** (`console_deploy.py --bot`, `bot_deploy.py`): the same guarded launcher, but it starts a headless bot-only runner instead of the console, for hosts where a dashboard helper supervises the bot. No console UI or sibling services start; neither the runner nor the launcher restarts a crashed bot — the launcher ends with the bot's own exit code and the dashboard helper decides whether to restart; the 97/98 exit codes, trial window, backup, rollback and control-file validation are unchanged. The launcher ties the runner to its own job object and the runner holds `logs/console-active.lock`, so a killed launcher takes the runner and bot with it. The dashboard asks for a graceful stop by creating `logs/bot-stop.request`; the launcher confirms it and exits without starting anything again. Without `--bot` the console path is untouched. Details: `docs/CONSOLE_INTERNALS.md`.

---

## 9. Related repos and services

| Repo | What | Local path |
|---|---|---|
| `theruvial/absLogin` (private, `main`) | Audiobookshelf signup at audio.theruvial.com/signup (`:13381`, stdlib). Creates `user` accounts (download on; upload/update/delete off). Needs `ABS_API_KEY` (admin). Invite code from its own `config.json` (`invite_code`, read every request; empty = closed; 20 bad codes / 10 min cap). Password change page verifies the current password. Usernames forced lowercase. | `X:\codingShit\absLogin` (next to Astrabot; the console uses `ROOT.parent / "absLogin"`) |
| `theruvial/AstraThought` (public) | SetFit task classifier service on `:13383`; data and model git-ignored | `C:\codingShit\AstraThought` (own venv, GPU torch; training); since 2026-12-12 also `~/AstraThought` on Amethyst (CPU torch; serves the bot when `classifier.ssh` is set, §8) |
| `SteveGinGames/Aboard-the-Astra---Remake` (private; the host clone's remote still says `egamI-rorriM/...`, which GitHub resolves to it) | the game; wiki backend under `Tools/wiki/backend` | `X:\codingShit\Aboard-the-Astra-Wiki` |
| `automated-librarian/` (in this repo) | Runs on `thea-ubuntu-server` as the user service `automated-librarian`. Files each `.torrent` as `Author/Series/Title`, adds it to Transmission, checks the downloaded file's tags, links multi-book packs into the library over SSH on the TrueNAS, asks Audiobookshelf to scan and match, runs a final check of every torrent (Transmission verify + full ffmpeg decode, `integrity.py`, since 2026-12-08 on its branch) and calls the bot's intake (`docs/LIBRARIAN_INTAKE.md`). Python 3.12, standard library only; secrets live in `~/.config/automated-librarian/env` on the server, never in the repo | `~/repos/Astrabot/automated-librarian` on the server (a clone of this repo; the service runs straight from it; update with `automated-librarian/update.sh`) |
| `ha-agent` (local only, package `ha_agent`) | Home Assistant agent for Qwen via Ollama; the bot imports it as a library (§7.10). Python ≥3.11; its own `pyproject` brings its packages (on 2026-11-29: aiohttp, langchain, langchain-ollama, ddgs, truststore) | `C:\codingShit\ha-agent` (installed editable into `py -3.14`) |
| `theruvial/theruvial` (public) | GitHub profile README and the CV the portfolio serves | edited via `gh api` |
| `theruvial/Astrabot-old`, `AstraThought-old` (private) | pre-2026-11-11 histories (contain old secrets) | — |

---

## 10. Network topology

Not in this public repo. Thea keeps it in private notes; ask when a change needs it.

---

## 11. Testing

- Run from the repo root: `py -3.14 -m unittest discover -s tests`. Latest full run (2026-12-12, on Golurk, branch `claude/project-thread-23bsgk`): 583 passed, 1 skipped (no local `cogs/wiki.html`), 1 failed: `test_golurk_agent.StopTests.test_shared_slash_command_routes_to_agent_or_music`, a known failure since before 2026-11-28. Modules importing `config` need a `config.json` in the working directory: in a fresh worktree, copy `config.example.json` to `config.json` (git-ignored).
- `test_console_orphans` (Windows only, 2026-11-28) runs `tests/standin_console.py` as a separate process and force-kills it or trips its Watchdog. Everything it starts is a sleeping Python process with logs in a temp folder; the Watchdog case runs the real window, hidden, with port clearing and the relaunch stubbed. It does not touch a running console.
- `test_console_deploy` covers exact-revision verification, the clean checkout and backup gates, Windows process readiness, and rollback using scratch Git repos. `test_bot_deploy_mode` covers the bot-only mode with a fake `bot.py` that only writes `bot-ready` and sleeps (it never cooperates with a stop): the runner's ready-file refresh, tree-kill stop with exit 97, the stop-during-start race, log-file output, tie-failure handling, the stale reload flag, the launcher's stop-request file and tie refusal, and end-to-end accept/rollback/crash scenarios in scratch Git repos through `tests/_bot_deploy_driver.py` (short timings, no environment switches). Git tests skip where there is no git binary; the Windows-only job-object and lock checks skip elsewhere. No test lists, matches or stops processes by name or command line.
- Suites: `test_astra_console`, `test_golurk_console`, `test_console_deploy`, `test_console_orphans`, `test_console_remote`, `test_console_terminal`, `test_console_wiki`, `test_audiobooks`, `test_audiobooks_security`, `test_audiobook_intake`, `test_audiobook_library`, `test_audiobook_resync`, `test_audiobook_torrents`, `test_audiobook_web_check`, `test_tasks`, `test_wiki`, `test_selfupdate`, `test_guild_commands`, `test_startup_cogs`, `test_portfolio_cv`, `test_portfolio_render`, `test_portfolio_cog`, `test_export_youtube_cookies`, `test_golurk_agent`.
- The Automated Librarian has its own suites: `cd automated-librarian && python3 -m unittest discover -s tests` (64 tests, all passing on the Ubuntu server with Python 3.12 on 2026-12-08, branch `feature/librarian-final-check`). The root run above does not collect them, and they have not been run on the Windows host.
- No tests yet for `music.py`, `clip.py` (beyond imports), `moderation.py` or the legacy cogs.
- `test_manual_restart_is_not_a_crash` used to fail with a 10 s join timeout and a PermissionError on `bot.log`: tearDown's `shutdown()` landed between the bot's spawn and `_proc` being set, leaving an orphan bot. Fixed in `astra_console.py`, not the test; `test_shutdown_during_a_start_leaves_no_orphan` forces that window every run.
- Windows quirk: SQLite keeps files open, so temp dirs in tests use `ignore_cleanup_errors=True`; a rare temp-cleanup error on a full run passes on rerun.
- Test values only: tests use made-up codes and keys (`test-invite-code`, fake ABS/Transmission servers). Never put real ones in tests.

---

## 12. Security notes

Known risks are in Thea's private notes, not in this public repo. Report new ones to Thea directly.

---

## 13. Open items

1. Test `/play` and `/clip` in a voice channel with the new cookies, including an age-restricted video.
2. Guarded console deployments use polling (§8). No webhook has been built.
3. Golurk-Agent cog (§7.10). To go live, set `HA_TOKEN`, add `"golurk_agent"` to `"cogs"`, optionally set `golurk_agent.channel_id`, and restart. The legacy config still loads. After deploying the module rename, restart the bot to register the new extension path.
4. Possible cleanups: tighten intents; add tests for music/clip/moderation; the old fallback `cogs/portfolio.html` still says "directed".
5. Two bot "web UI listening" lines 16 s apart were seen in `logs/bot.log` on 2026-11-17 09:58; not investigated (possible double start or reload).
6. Dragonwilds server build choice (newer 26419371 vs old 26161880) is open (details in `docs/CONSOLE.md`, "RuneScape: Dragonwilds server").
7. **Request-time matching (decided 2026-11-20, not built):** when a request is made, look the book up in canonical metadata to fix title/author/series, and warn if it is already in Audiobookshelf or already requested. Series requests stay website-only: Thea said the Discord side is for her, so no Discord request command.
8. **Automated Librarian code (merged into master 2026-11-21):** in the repo. Renamed from "audiobook watcher" on 2026-11-22 (folder, unit, config/state paths) and migrated on the server the same day: the clone is on `master`, the user service is `automated-librarian`, the old unit is gone. Leftover on the server, safe to delete: `~/.local/state/automated-librarian.empty-run` (already merged) and `plans/hash.tsv` in the state folder (test output, see the change log). The GitHub branch `feature/audiobook-watcher` can be deleted. Also open: author-spelling variants (`ccPenaranda` vs "Chloe C. Peñaranda") can create a duplicate author folder for staged books and many-author packs; the model's author for a whole pack is not cross-checked against the catalogue; Gemini's free tier returns 503 now and then (the librarian retries three times).
9. **License contributors (branch `docs/mit-license`, 2026-11-30):** Steven Gin and Justin Wong have commits from 2020, and `git blame` still credited them with 66 and 60 lines on `a493ac2`. No agreement from them to the MIT License is recorded; Thea to confirm.

---

## 14. History

No change log is kept here any more: commit messages say what changed, why and what was tested. Older entries are in [docs/CHANGELOG-2026-12.md](docs/CHANGELOG-2026-12.md) and [docs/CHANGELOG-2026-11.md](docs/CHANGELOG-2026-11.md). Search them when you need the history behind a decision; they are not required reading.
