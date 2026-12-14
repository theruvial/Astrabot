# Astrabot — Design Document

**Read this whole file before touching the code.** It is the single shared memory of the project between Thea and every AI agent that works on it. If you are a model starting a session here, this file is where you pick up exactly where the last session left off.

Last full review of the code against this document: **2026-11-17** (Claude Code, Opus 5.5). Every file in the repo was read for that review; sections 1–13 describe the code as it is on `master` at that point. The change log (§14) is history and is not rewritten.

---

## 0. For agents: read me first

### You wrote most of this

Since 2026-10-29, nearly all new code in this repo was written by AI agents (first Muse, then Claude Code, Sonnet and Opus) at Thea's direction. That includes the audiobook system, the tasks cog rewrite, the wiki cog, the self-updater, the portfolio site, the Golurk Console, the launchers' crash handling, the startup-cog loader and every test in `tests/`. Treat that code as **your own earlier work**: you know why it is shaped the way it is because the reasons are written down here and in each module's docstring. Do not describe it to Thea as someone else's code, and do not "rediscover" decisions that are recorded below. The 2019–2021 code (legacy cogs in §7.9, the first `bot.py`, `config.py`) is Thea's hand-written work; `music.py` and `clip.py` started as hers and were later ported and extended by agents.

See §1.3 for a file-by-file authorship table.

### Rules that always apply

- **Workflow (Thea, 2026-11-05):** keep working without asking for every step. **Ask first only for merges, pushes, pull requests, or anything that could damage `master`**, the live databases, or host config. Mention any change Thea would want to know about.
- **Branches:** do work in a worktree on a feature branch (`git worktree add -b feature/x .claude/worktrees/x master`), fast-forward merge into `master` only after Thea says so, push only after Thea says so, then delete the branch and worktree.
- **Never record or repeat credentials** (bot token, API keys, SMTP password, invite code, cookies). Their *names* and *where they live* are fine; values never. The invite code and every secret are read from config or env, never hard-coded.
- **Never commit** `config.json`, `console.json`, `cookies.txt`, `*.db`, `logs/`, `data/`. All are git-ignored; keep it that way.
- **Keep this file current **after every change, finished or still in progress**, not at the end of the day. A change that is half done, on a branch, unmerged or abandoned still gets recorded, with its state (Thea, 2026-11-17).** Each time: fix anything that changed in place in §1–13, and add a dated entry at the top of §14 (date, agent and model, what changed, what was tested and what was not). The same rule is in `CLAUDE.md` and `AGENTS.md`.
- **Thea's preferences:** military time in replies; shell instructions as copyable code blocks (PowerShell on the host); web UIs dark by default; plain, direct wording.
- **Python on the host is `py -3.14`.** Plain `python` is a different install without discord.py. Never suggest `pip install` into the wrong one.
- **Repo files use CRLF line endings.** Preserve them when editing.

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
                       │    │     ├─ TorrentWatcher  → Transmission RPC 192.168.4.74:9092
                       │    │     ├─ LibraryWatcher  → Audiobookshelf audio.theruvial.com
                       │    │     └─ intake :13385   ← Automated Librarian on 192.168.4.74 (private, secret)
                       │    ├─ cogs.portfolio  ── aiohttp :13384 (theruvial.com), polls GitHub CV
                       │    ├─ cogs.tasks      → classifier :13383, wiki backend :13382
                       │    ├─ cogs.wiki       → wiki backend :13382
                       │    ├─ cogs.music / cogs.clip → yt-dlp + FFmpeg → voice
                       │    ├─ cogs.moderation (polls logs/*.flag every 2 s)
                       │    ├─ cogs.selfupdate (git fetch/pull every 15 min)
                       │    └─ cogs.golurk_agent → ha_agent → Ollama 127.0.0.1:11434 + Home Assistant 192.168.4.229 (port 80)
                       ├─ absLogin app.py                 :13381 (audio.theruvial.com/signup)
                       ├─ wiki backend server.py          :13382 (Aboard the Astra repo, loopback)
                       ├─ AstraThought classifier         :13383 (separate repo + venv; or an SSH tunnel to it on Amethyst, `classifier.ssh`)
                       └─ extra services from console.json (e.g. Dragonwilds server)
nginx on 192.168.4.74 terminates TLS and proxies the public hostnames to 192.168.4.80.
```

Bot host: Windows 11, **192.168.4.80**, checkout `X:\codingShit\Astrabot` (local NTFS disk `extraShitMkX`; moved off Google Drive `G:\My Drive\codingShit\Astrabot` on 2026-12-09, see §8 and §14), with `absLogin` next to it in `X:\codingShit\absLogin`. The Startup folder's `Golurk Console.bat` starts it. Nginx/Audiobookshelf/Transmission host: Ubuntu `thea-ubuntu-server`, **192.168.4.74**.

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
docs/                   AUDIOBOOKS.md, README_tasks.md, CONSOLE.md, CONSOLE_REMOTE.md (remote feed
                        protocol), LIBRARIAN_INTAKE.md (librarian ↔ bot contract), YOUTUBE_COOKIES.md,
                        AGENT_COG_DESIGN.md (copy of ha-agent's COG_GUIDE.md),
                        CHANGELOG-2026-11.md (archived §14 entries, not required reading)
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

Known non-secret host values: guild `454792201633792001`, requests channel `1565347062965477386`, admin user `151408413744693248`, trusted proxy `192.168.4.74`, admin network `192.168.4.0/24`.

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

### 7.1 Audiobooks (`cogs/audiobooks*.py`) — the main feature

Full user-facing spec: `docs/AUDIOBOOKS.md`.

**Request lifecycle:** `Requested` → (Fulfill, torrent match, or librarian intake) → `In Progress` → (Request Fulfilled, or library match) → `Fulfilled`. The library match also closes a row still `Requested` straight to `Fulfilled` (one email). Reject and cancel hard-delete the row. Every step emails the requester, except the watcher intake's move to In Progress (no email, by Thea's choice) (SMTP, `audiobooks_notify.py`; Gmail needs an app password). If email fails, the admin is told; it never pretends it was sent.

**Discord side (`audiobooks.py`):**
- Requests post as embeds in the dedicated channel `request_channel_id`. **On every cog load the channel is reconciled in place (since 2026-11-20; it used to be wiped and re-posted):** posts of open requests stay and are edited only if they differ from the row, missing ones are posted, everything else is deleted (`plan_resync`, `resync_channel`). Buttons survive restarts as persistent views routed by message ID. Nothing else belongs in that channel.
- Persistent views: `Fulfill Request` + `Reject Request`; after Fulfill, `Request Fulfilled` + `Reject`. Fulfilled deletes the post. Reject opens a modal with an optional reason (≤500 chars); the email uses the original wording verbatim ("Request Rejected for {book} Speak to Thea for more information") plus "\n\nReason: ..." if given.
- Admin = `admin_user_ids`, or guild owner, or `Bot.is_owner()`.
- `/email_user` (admin, private guild only): requester autocomplete "FirstName (email)", message sent exactly as typed, subject default "A message from Thea"; an ambiguous first name is refused.
- Emails and embeds say "Title by Author".

**Website (`audiobooks_web.py`, aiohttp on `0.0.0.0:13380`, public as requests.theruvial.com):**
- Pages `/` (login), `/create-account`, `/requests`, `/new-request`; admin `/admin` → `/admin/users`, `/admin/requests`, `/admin/email` with a 72px icon sidebar. Material dark theme (`#141218` background, `#1e1b24` cards, `#d0bcff` primary).
- JSON API: `/api/login`, `/api/logout`, `/api/me`, `/api/users` (create account), `/api/requests` (list/create), `/api/requests/{id}/cancel`, and `/api/admin/...` for users (create/edit/delete), requests (fulfill/fulfilled/reject/edit/delete) and email. Authorisation is server-side on every route; `isMine` is computed by the server.
- Final check on held requests (2026-12-08, branch `feature/librarian-final-check`): both request lists' JSON carry `check` (`pending` / `failed` / null, `public_check()`, only while In Progress). The requests page shows a yellow chip with "Downloaded, checking files" or a red one with "File problem, being looked at"; the admin table adds "Checking files" or "File check failed (see bot log)" under the status. Status and closing are unchanged: the hold is the shared database state, so Discord and the site agree.
- Website cancel = hard delete + delete Discord post + "Your audiobook request for {book} has been cancelled." email.
- Topbar also links to absLogin signup and the Audiobookshelf login.
- **Login is email-only with no password** for ordinary users: anyone who knows a user's email can sign in as them. Known weakness, not yet addressed.

**Public-site security (`audiobooks_access.py`, 2026-11-14):**
- Admin (the `admin_email` account) only works from `admin_networks` (empty = this machine only). Behind nginx the visitor IP is the last `X-Forwarded-For` entry (or `X-Real-IP`), trusted only when the peer is in `trusted_proxies`; proxy headers from anyone else, or a trusted proxy naming no visitor, count as "not home" (fails closed). Outside the home network the admin cannot sign in or be created, and an admin cookie is ignored.
- Creating an account needs `invite_code` from config (constant-time compare; empty/missing = sign-ups closed). Guess limits: 5/min per visitor, 40/10 min overall.
- nginx must send `proxy_set_header X-Forwarded-For $remote_addr;` for requests.theruvial.com. **Not yet verified behind the real nginx.**

**Link validation (`audiobooks_providers.py`):** accepts Audible, Amazon, Spotify, Apple Books, Google Books, Goodreads. Each book needs positive audiobook evidence (format label, narrator, or listening length). Audible links are not scraped: the ASIN is looked up on Audnexus for title/author, falling back to the URL slug. Amazon is scraped (must be `/dp/` or `/gp/product/` and show audiobook evidence; Amazon may block it). Goodreads series: capped at the "X primary works" count, collected editions ("Book 1-3") dropped, decimals kept; series are partial, never all-or-nothing.

**Automation (all off by default, `dry_run` true by default; on 2026-11-17 the host log showed the torrent and library watchers running with dry run off):**
- `audiobooks_torrents.py`: polls Transmission RPC (desktop app on the Ubuntu server, port 9092, basic auth) and marks matching `Requested` rows In Progress. Strict matcher: all title words, author surname, torrent added after the request; ambiguous matches are left for Thea. Words are split on camelCase (2026-11-20) so the watcher's author folders (`lynsaySands`, `dennisETaylor`), which Audiobookshelf shows as the author until its metadata match, still count; a title that is a bare Audible ID (`B0...` or ISBN-10-shaped like `0062977776`) never matches. Preview with `scripts/check_torrents.py`.
- `audiobooks_library.py`: polls Audiobookshelf's recent items and marks matching `Requested` or `In Progress` rows Fulfilled (via `admin_fulfilled(..., allow_requested=True)`; the dashboard button still requires In Progress), using the stricter `match_title_exact` (since 2026-11-20): the request's and the library's title must have the same words (brackets like "(Series, #1)" and "Book 3" ignored), and when both name an author the surname must agree. So "Twice" no longer closes on "Twice Bitten". A download finishing never closes a request; only ABS reporting the book does. Since 2026-12-08 it also skips any request whose `torrentCheck` is `pending` or `failed` (the librarian's final check, next bullet). Preview with `scripts/check_library.py`.
- `audiobooks_intake.py` (2026-11-20): private aiohttp endpoint on its own port (default 13385) for the Automated Librarian on the Ubuntu server, which files torrents into the library and knows each book's real title/author, including every book of a multi-book pack. `POST /intake/books` {torrent {hash, name}, books [{title, author, series}]}: each book matching exactly one `Requested` row (`match_title_exact`, no date check) moves it to In Progress **without an email** and stores `requests.torrentHash`; books nobody requested are ignored. Security: refuses any proxy header (nginx is on the watcher's server, so the address alone proves nothing), peer must be in `allowed_ips`, Bearer secret compared in constant time (`secret` or env `AUDIOBOOKS_INTAKE_SECRET`; no secret = does not start). Contract for the watcher side: `docs/LIBRARIAN_INTAKE.md`. **Final check (2026-12-08, branch `feature/librarian-final-check`, not merged):** the books call may carry `"check": true`, which stores `requests.torrentCheck = 'pending'` on the rows it links; `POST /intake/checked` {torrent, ok, problems} later sets `ok` or `failed` on rows promised a check (same guards; dry run changes nothing). A failed check keeps the request In Progress with a warning in the bot log listing the problems; Thea decides. Rows linked without the flag behave as before.

**DB (`audiobooks_db.py`):** emails stored lowercase; sessions last `SESSION_DAYS`; migrations: phone→email (2026-10-29, old tables kept as `*_phone_legacy`), `author` column (2026-11-09, backs up first), `torrentHash` column (2026-11-20, backs up first as `*.pre-torrenthash-*.bak`), `torrentCheck` column (2026-12-08, NULL / `pending` / `ok` / `failed`, backs up first as `*.pre-torrentcheck-*.bak`). `scripts/backfill_audiobook_titles.py` fixed old Audible-ID titles.

### 7.2 Tasks (`cogs/tasks.py`)

Full behaviour: `docs/README_tasks.md`. Classifier: `README_classifier.md` in the public `theruvial/AstraThought` repo (data and model stay local).

| Role | Channel (mcdungeons guild 1407601802827792525) | ID |
|---|---|---|
| Watched | #astra-feedback | `1568142915631325355` |
| Needs a person | #human-intervention | `1568329972928610546` |
| Task board | #todo | `1568332728573759621` |
| Personal boards | #todo-steve / -justin / -thea / -kathi | `1569493103033843822`, `1569493185946853517`, `1569493220151394517`, `1569493240896290816` |

- Each human message in #astra-feedback → classifier `127.0.0.1:13383` → split into pieces → `auto_task` / `review` / `auto_drop` each. The bot never loads the model (no PyTorch in the bot's Python).
- `auto_task` → wiki task via `/api/tasks` on the wiki backend, posted to #todo with Claim/Unclaim, In Progress, Done, Not a Task. `review` → #human-intervention with a thread and Is a task / Not a task. Every ruling is saved to `data/task_labels.jsonl` and `data/task_overrides.json` (this checkout; `TASKS_LABELS_PATH` / `TASKS_OVERRIDES_PATH`), and applies immediately: the cog re-decides each returned piece whose normalized text is in its overrides file (`auto_task`/`auto_drop`, trigger `human_override`; `Tasks._apply_overrides`, since 2026-12-12). Before that fix the cog relied on the service reading the same file, but the service reads its own `data/task_overrides.json` in the AstraThought checkout (env `TASK_OVERRIDES_PATH`, no S), so Discord rulings never took effect. The service's file still holds rulings made in the console's Decisions panel. Retrain after `RETRAIN_LABEL_COUNT` = 50 new labels (Thea trains it herself).
- Claiming moves the embed to the first claimer's personal channel (`PERSONAL_CHANNELS`: theruvial→thea, egami_rorrim→justin, _metronome→steve, kathi.exe→kathi); unclaim sends it back. Done deletes the message (fallback: grey it out).
- Every 5 minutes (`SYNC_MINUTES`) and on each change: rewrite `data/TODO.md` if changed, and delete #todo messages for tasks done on the wiki.
- Commands: `/task_add`, `/task_list`, `/task_start`, `/task_done`, `/task_edit`, `/task_delete`, `/todo` (mcdungeons only, ephemeral markdown file), `/task_stats`.
- Needs `WIKI_API_KEY`, the classifier running, and Manage Threads in #human-intervention.
- Model: SetFit `tasks-AstraThought-v2`; latest scores in the 2026-11-11 change-log entry. The service runs it on the CPU (since 2026-11-25, AstraThought branch `feat/classifier-on-cpu`; `ASTRATHOUGHT_DEVICE=cuda` puts it back on the GPU), leaving the GTX 1070 to the local LLMs. Training still uses the GPU.

### 7.3 Wiki (`cogs/wiki.py`)

`/wiki` sends `astra-wiki.html`. With `WIKI_API_KEY` set it fetches `/wiki/astra-wiki.html` from the backend (15 s timeout, header `X-Astra-Wiki-Key`); on any failure, or with no key, it sends the local `cogs/wiki.html`, or tells the caller privately that there is none. The file is untracked and git-ignored since 2026-11-30 (the team's game wiki does not belong in the public MIT-licensed repo), so a fresh clone has no fallback and an updated copy is placed by hand. The cog reads it on every call.

Backend (not in this repo): `Tools/wiki/backend/server.py` in `egamI-rorriM/Aboard-the-Astra---Remake` (`main`), host checkout `X:\codingShit\Aboard-the-Astra-Wiki`. Stdlib HTTP server on `127.0.0.1:13382`, no login; API needs the shared key (401 without, 503 if no key is configured); `/health` is public. It must never be exposed publicly (the old api.theruvial.com proxy stays disabled). Boundary from Thea: never change the game itself, only the wiki. Merging to the game repo's `main` is Justin's call.

### 7.4 Portfolio (`cogs/portfolio*.py`)

Serves theruvial.com from `0.0.0.0:13384`. Read-only page, no commands, no auth.
- Source of truth: `cv/Thea_Arcadia_CV_full.md` in the public `theruvial/theruvial` repo. Polled every 10 minutes with an unauthenticated GET + ETag.
- A changed CV must pass the publish rules in `portfolio_cv.py`; if not, the page stays as it was and the owner is DMed why. If it passes, the owner gets a DM summary of changed lines with Approve/Reject (`cv_auto_publish` skips this). Owner = `cogs/owner.py` (the app is team-owned, so `application_info().owner` is a placeholder that cannot receive DMs).
- Rendering: `portfolio_render.render_portfolio` builds nav, hero (monogram, role, contact buttons), project cards, skill chips, a timeline, and a closing contact panel inside `portfolio_page.html` (royal purple `#5b21b6`/lavender `#b48cff` and gold `#f4c85a`, works without JS, reduced-motion and print CSS). Projects come first. AI-assisted groups are tinted gold, hand-written ones purple; the footer says AI-built projects were "designed and orchestrated by Thea". All CV text is escaped first (`portfolio_cv.inline`); links limited to http/https/mailto. If rendering throws, it falls back to `render_cv`'s plain layout; before any approval it serves `portfolio.html`.
- The page is rebuilt from the approved CV on every start; live files are `data/portfolio_*`.

### 7.5 Music (`cogs/music.py`)

- `/play query [provider]`: URL or search. Providers: YouTube (default), YouTube Music, SoundCloud, Spotify. Search falls back across YouTube → YT Music → SoundCloud, trying up to 5 results each until one has a playable stream. Spotify track/album/playlist links are read with `spotipy` (needs `spotifyClientId/Secret`) and each track is searched on YouTube. Playlist links ask the requester (buttons) whether to queue the first video or the whole list.
- Per-guild queue of `Track`s; `/skip`, `/queue`, `/nowplaying`, `/volume` (0–200%), `/pause`, `/resume`, `/stop`, `/leave`. Playback is `FFmpegPCMAudio` with reconnect options.
- `TaskProgress` logs each command's stages with timings (`#N /play ...`).
- yt-dlp helpers shared with clip: `ytdl_extract_sync` tries without cookies first, then with `cookies.txt` if present. `get_js_runtimes()` uses Deno (on PATH, else the `deno` pip package), else Node. FFmpeg from PATH or `imageio_ffmpeg`. On the host (2026-11-29) neither FFmpeg nor Deno is on PATH, so both come from pip packages; Node is also installed.
- **YouTube cookies:** `scripts/export_youtube_cookies.py` copies only youtube.com/google.com cookies from a signed-in browser (Firefox by default) to `cookiesFile`, refusing if no login cookie is present, then does a test lookup. The file is read fresh on each lookup, so refreshing it needs no restart. Guide: `docs/YOUTUBE_COOKIES.md`. On 2026-11-17 ordinary videos resolved without cookies from the host IP; cookies matter for age-restricted videos and bot checks.
- Not yet tested end to end in a voice channel after the 2026-11-17 changes.

### 7.6 Clip (`cogs/clip.py`)

- `/clip url start end`: streams that section into your voice channel. `/sclip url start end name`: cuts it with FFmpeg to `Saved/<name>.mp3` and posts it to `savedClipsChannel` (or a channel named `saved-clips`). `/cplay name` (autocomplete) plays a saved clip.
- Timestamps accept `83`, `83.5`, `1:23`, `1:02:03`; max length `maxClipSeconds` (300). Names `[A-Za-z0-9_-]{1,64}`.
- Uses music.py's resolver, so the same cookies and JS runtime apply. Works with or without the Music cog loaded (`bot.get_cog("Music") or Music(bot)`).

### 7.7 Moderation (`cogs/moderation.py`)

`/kick` (Kick Members), `/purge n` (Manage Messages), `/speak`, `/reloadcog name`, `/streamlive`, `/streamended`. Also the 2 s flag watcher for `logs/reload_cog.flag` (console reloads) and `logs/watchdog_alert.flag` (owner DM). The watcher lives here, not in the reloaded cog, because a cog cannot safely reload itself.

### 7.8 Self-update (`cogs/selfupdate.py`)

With guarded console deployment enabled, the console owns Git updates. The cog's poll and Discord command leave the checkout to the launcher.

Every 15 minutes (and `/check_updates`, admin): `git fetch origin <current branch>`, `git diff --name-only HEAD FETCH_HEAD`, map changed paths to loaded extensions (a cog's own `.py` plus `cogs/<name>_*.py` helpers). If a changed file has a local edit → `conflict_skip`. Otherwise `git pull --ff-only` and `reload_extension` per affected cog (atomic: a failed reload keeps the old code). It never reloads `bot.py`, `config.json`, non-`.py` files, or other repos. Webhook-triggered updates were discussed (Cloudflare Tunnel / Discord relay); **do not build one until Thea chooses**.

### 7.9 Legacy cogs (Thea, 2019–2021; off unless listed in `"cogs"`)

| Cog | What it does | Needs |
|---|---|---|
| `roles` | Auto-roles on join (crewmate, updates), reaction roles from the `roles` table, `/maprole`, `/roles`, `/roleall` | `roles`, `crewmate`, `updates`, `rolesMessageID`, `updatesEmojiID`, `welcomeChannel`; "Team Member" role |
| `points` | 1 XP per message per minute, `/exp`, `/award` (role "Admin") | `exp`, `bucks` ledgers |
| `gambling` | `/slots` (feeds a jackpot), `/jackpot`, `/pool`, `/giftbucks` | `bucks`, `jackpot` ledgers |
| `shop` | Premium-role perks on messages (e.g. Forest Nymph flower reactions), `/addpaidrole`, buy by reaction | `botShop`, `workChannel` |
| `pet` | Pokémon-style pet tables only; never finished | pet tables |
| `house` | Fire Emblem house roles: `/assign` (Officer), `/apply`, `/broadcast` via webhooks | `be/bl/gd_webhook` |
| `test` | Helper only, no commands | |

Balances are never stored: they are sums over append-only ledgers.

### 7.10 Golurk-Agent (`cogs/golurk_agent.py`)

Carries messages between Discord and Thea's local Home Assistant agent. The agent is a separate package, `ha_agent` in `C:\codingShit\ha-agent` (not in this repo; the brief this cog follows is its `COG_GUIDE.md`, copied here as `docs/AGENT_COG_DESIGN.md` by Thea on 2026-11-25). It picks the tools, asks Qwen3.5-4B on Ollama and calls Home Assistant's REST API. Wrong replies are fixed in the agent, never here.

The attached guide from the agent's `file-tools-attachments` worktree is the reference for the next cog upgrade. Its “Cog upgrade” section describes Discord attachments and file replies, stable author and message IDs, agent-side folder grants, and persistent memory. Astrabot detects the upgraded chat interface and passes verified Discord IDs and attachments. The agent handles folder grants, deduplication and persistent memory. Thread restore can seed pre-upgrade history. The earlier agent package still handles plain text, with an upgrade notice for uploads.

The optional `approve_folder` chat callback displays the requested path, requester, access and scope. Set eligible approvers with `folder_approver_ids` in the agent config. An empty or absent list uses `HA_AGENT_FOLDER_APPROVER_IDS`. Yes or No resolves the proposal. Ask opens a Discord modal and returns the approver's question or revision within the original deadline. The agent defaults to read/write and validates and applies grants.
- **Must run on Golurk:** Ollama listens only on 127.0.0.1, on purpose. Moving the bot needs an HTTP wrapper and a network-exposure decision first; ask Thea.
- **Install:** `py -3.14 -m pip install -e C:\codingShit\ha-agent` (editable, so agent fixes apply at the next cog reload, which `/ha reload` does since 2026-11-25: `cog_unload` drops `ha_agent`, `ha_agent.*` and the dev-mode `ha_agent_fake_ha` from `sys.modules`, so reloading `cogs.golurk_agent` re-imports the agent; since 2026-11-24, before that it needed a bot restart). Done on the host 2026-11-24. Off until `"golurk_agent"` (or its legacy alias `"homeassistant"`) is in `"cogs"`; the token goes in the `HA_TOKEN` user environment variable (Thea sets it; never in config.json on the Drive if avoidable, never in docs).
- **Who and where:** `allowed_user_ids` (default Thea) in `channel_id` and the threads under it; DMs only from `dm_user_ids` (default: the bot's `owner_id`, Thea; a separate list on purpose). ID lists, never roles. Everything else is ignored silently, including @mentions in other channels; slash commands answer "I only answer in #channel" (allowed users) or "Not allowed." ephemerally. With `channel_id` unset only the DMs work. Changed 2026-11-24 at Thea's request (before: DMs and mentions anywhere for allowed users).
- **What reaches the agent:** messages from the people above in the places above (an @mention is stripped, not needed); bots never. Memory key `discord:<thread id>`, `discord:<channel id>` (only when a thread couldn't be opened) or `discord:dm:<user id>`; the agent serializes each conversation.
- **Threads (2026-11-24, branch `feature/ha-cog-threads`):** a new message in `channel_id` itself opens a thread on that message, named after its first line (max 100 chars, archives after 24 h idle), and the answer, confirm buttons and later replies go there. The thread is the conversation, so `/think` and `/ha reset` inside it act on that thread only. The agent uses `history_turns` recent exchanges (config, default 6). The upgraded agent reads recent and older exchanges from its persistent store. If `agent.has_history()` is false and no persisted Discord IDs identify an upgraded conversation, the cog seeds older thread context by re-reading up to `24 × history_turns + 10` thread messages (`4 ×` before step messages, 2026-11-26) plus the starter message from the parent channel, and hands them back with `agent.remember()`. `thread_turns` writes user turns as "Name: text" (as `chat()` stores them), drops `-#` footer lines, joins split replies, and leaves out confirm prompts, reasoning spoilers, error notices and other people. If the thread can't be read it answers without the history. If the bot lacks Create Public Threads, it logs a warning and answers in the channel. `/ha ask` doesn't open a thread.
- **Answering:** typing indicator, `speaker` = display name, `asyncio.wait_for` 180 s. Reply text plus a small-print footer per action (`✅ fan.set_percentage → Air Purifier {percentage: 40}`, `❌ … (declined)`) and seconds; split under 2000 chars; mentions never ping.
- **Confirm buttons:** the agent awaits `confirm(summary)` before risky actions. The cog posts "Allow **…**?" with Allow / Deny; only the asker can press (others get an ephemeral refusal); The cog acknowledges the first authorized click and edits the original prompt. It retries transient edit failures within the same 60-second confirmation window. An Allow reaches the agent only after the edit succeeds. Deny, a deadline, or a permanent error returns no. The deadline also covers the acknowledgement and retries.
- **Errors:** Home Assistant down or token rejected → "Home Assistant isn't responding"; Ollama down → "Start Ollama on Golurk"; timeout → "try again". Tracebacks go to the log only. If HA is down at load, the cog stays loaded and retries `start()` on the next message. No token or no package → it stays loaded and says what is missing to allowed users.
- **Thinking (required by the guide since 2026-11-24):** Qwen reasons first, about 3x slower (3.7 s vs 13.0 s measured), off by default. Per conversation, kept in the agent (resets to off on restart). `/think` flips it, `/think on|off` sets it (`agent.set_thinking`), `/think <message>` thinks for that one message only (`chat(..., think=True)`, toggle untouched). A thought-about reply has 🧠 in its footer. If live reasoning was missing or failed to post, its spoiler goes to the configured progress channel when progress is enabled.
- **Steps, like LangChat (2026-11-26, branch `feature/ha-cog-steps`; `show_steps`, default true):** Thea wants all progress in the server's configured `channel_id`, including when the request came from a DM or a thread. The message format follows Justin's LangChat (`egamI-rorriM/LangChat`, private; its `discord_bot.py` `_route`, read at `b30c5f8`). `StepFeed` posts one message per step as it happens: `💭 **Thinking**` with the reasoning (split, header repeated on each part, capped at 8000 chars per model call), `🔧 Calling: **a, b**`, a card per result (``🔧 **`name`** — `args` `` plus the first 500 chars in a code block; `❌ … failed`), `❌ … not run` for a call that never got a result, `🔁` for the agent's own notes. Quiet for 20 s → `⏳ Still working…`, then at most every 120 s (not while a confirm prompt is waiting). Posts are silent and suppress pings and link previews. Replies, file deliveries and approval prompts stay with the request. An unset or unavailable channel suppresses progress rather than sending it to the request's conversation. `add` (the agent's `on_step`) only queues; one task sends in order, so Discord rate limits never slow the agent or count against the timeout; a failed post is logged and dropped. A missing reasoning post is eligible for a spoiler in the same progress channel. The action footer stays on the reply. Thread restore skips every step message (`STEP_PREFIXES`) and reads `24 × history_turns + 10` messages. **Needs the agent's `chat(..., on_step=)`**, designed on 2026-11-26 (the brief, `docs/AGENT_STEPS_DESIGN.md`, was removed on 2026-12-12 once built; it is in git history), built by the `ha-agent` session on its branch `feature/step-events` (622bae2; not pushed or merged on 2026-11-26) and documented in `docs/AGENT_COG_DESIGN.md` ("Live steps"). The cog detects the parameter, so either side can ship first; with an agent that lacks it only "Still working" is new. The bot gets it once that branch is on `ha-agent`'s checked-out `master`, then `/ha reload`. Thinking text exists only with thinking on (off by default; `/think on`). Tool results (notes, documents, device states) are visible to everyone who can read the channel.
- **Timers (2026-11-25, branch `feature/ha-cog-timers`):** the agent's `set_timer` only works when the host gives it `on_timer(cid, text)`. The cog sets `agent.on_timer = cog.deliver_timer` after building the agent (not as a constructor argument, so older agents still build). `timer_target(cid)` reverses `conversation_id`: `discord:<id>` → channel or thread (`get_channel`, else `fetch_channel` for archived threads; sending unarchives), `discord:dm:<id>` → that user. Messages never ping. Timers are saved by the agent and re-armed by `start()`, which runs in `cog_load` before Discord is connected, so delivery first awaits `bot.wait_until_ready()` (safe: each timer is its own task). If the place is gone (thread deleted, no access), the message goes to the owner's DMs (lowest `dm_user_ids` entry, else Thea) instead of vanishing; Claude chose this on 2026-11-25. Never raises; failures are logged. Thread restore (`thread_turns`) skips timer messages, so they never come back as agent answers (2026-11-25, branch `fix/ha-timer-restore`).
- **Modes (required by the guide, 2026-11-24, branch `feature/ha-cog-threads`; updated 2026-11-25):** the agent now has `general` (default: the house, questions, web search, math, notes, documents, timers; hands coding to `code` per message, by keywords or the model) and `code` (answers only). `home` was folded into general; the name is still accepted as an alias but `MODES` no longer lists it, so `/mode` offers only general and code. Per conversation (so per thread), kept in the agent, back to general on restart. `/mode` shows it, `/mode <name>` sets it (choices from `ha_agent.MODES`), `/code <message>` uses code mode once (`chat(..., mode="code")`; the cog only passes `mode` when set, so an older agent still works). Footer's last line: mode that answered (`💻 code (auto)` when general handed it over), `⚡ fast` or `⚡ learned` when the model was skipped, 🧠 if it thought, `🔎 N tools` for tool calls that aren't house actions (web lookups, device reads), seconds. `split_message` closes an open code block at a cut with ``` and reopens it (same language) in the next part, and keeps indentation.
- **Cancellation:** `/stop` in an allowed Golurk-Agent conversation stops that caller's active requests across DMs and server threads. Queued requests can still run. The slash interaction acknowledges the stop and the cancelled turn sends no answer. Already-issued external actions cannot be undone by cancelling a turn. Outside agent conversations, `/stop` uses the music cog when enabled.
- **Commands:** `/think [message]`, `/mode [name]`, `/code message`, `/ha ask text`, `/ha reset` (forget this conversation), `/ha reload` (reloads the `cogs.golurk_agent` extension, so the cog and `ha_agent` code are re-imported, `config.json` is read again from disk (`read_config`, not `config.py`'s copy cached at bot start, so a changed `llm_url` or other setting applies), a fresh agent starts and HA's actions are re-read; reports the action count and model server, or that the old code still runs if the load failed; agent memory starts fresh, threads re-read themselves; until 2026-11-25 it only re-read the actions, so agent changes needed a bot restart). Global, but only work in the agent channel, its threads and allowed DMs.
- **Dev mode:** `fake_ha: true` loads the agent repo's `tests/fake_ha.py`, which records actions instead of running them; no token needed. Restarting HA through it is the way to try the buttons.
- **Rename verification:** tested with an offline Discord bot and the unit suite (`tests/test_golurk_agent.py`). Live Discord and Home Assistant were outside this verification.

---

## 8. Golurk Console (`astra_console.py`, `console_services.py`, `console_settings.py`, `console_terminal.py`, `console_strata.py`, `console_job.py`, `console_wiki.py`)

Details: `docs/CONSOLE.md`.
- Each pane's **Restart** button sits on its own header (since 2026-11-25); the top bar keeps only Watchdog, Pull + Restart and Settings.
- The pane area scrolls (a Canvas holding the grid, dark arrowless ttk scrollbars). Rows have minimum heights (`PANE_MIN_HEIGHT` 230, `SHORT_MIN_HEIGHT` 170, `STRATA_MIN_HEIGHT` 640 in `console_services.py`), so a short window scrolls instead of squashing panes. The wheel scrolls a log pane until it hits its end, then the page. `fit_page` runs `update_idletasks()` before reading the grid's requested height: Tk's own idle pass can come after it, and the stale height cut off the bottom of the Astrabot group when a pane was expanded (fixed 2026-11-25).
- **Strata pane** (full width under the Astrabot group, built 2026-11-25): runs the real interactive `strata.py monitor` (a Textual TUI) in a pseudo-console. `console_terminal.TerminalSession` spawns it with pywinpty (ConPTY) and feeds its output to a pyte screen on a reader thread; `TerminalView` draws only changed rows into a tk Text every 66 ms and sends keys and (when the program asks for it) SGR mouse reports back. Needs `pywinpty` and `pyte` in `py -3.14` (installed on the host); without them, or without Strata, the pane says what is missing. Font: Cascadia Mono when installed, because Consolas has no one-cell block glyphs and the monitor's sparklines broke its boxes. **Pop out** moves the same monitor process into its own window (the session moves between views, the PID stays); **Reattach** or closing that window brings it back. Closing the console stops the monitor only: Strata keeps running in its own host process.
- Strata **Start / Stop / Restart** (`console_strata.StrataControl`, one action at a time, in the background): plain `runtime start`; Stop and Restart first run `--plan --json`, then act with `--if-owner-id` / `--if-instance-id` from that plan; Restart adds `--startup-wait 600`, refuses a `source_switch` or nothing running, and allows a launch-file migration only with `--if-source-sha256` of the planned candidate. Stop asks for confirmation. Only state, readiness and API URL from the replies are shown (never IDs or tokens); messages go to the header note and `logs/strata.log`. `console.json` `"strata": {"dir", "profile"}` (defaults: `%LOCALAPPDATA%\Strata\terminal\current`, `launch-iq1_m-32k`; profile checked against a strict pattern).
- **Strata on another PC** (2026-11-25): `"strata": {"ssh": "Amethyst", "port": "8080", "tunnel_port": "18080"}`. Since 2026-11-25 the model runs on the laptop **Amethyst** (NixOS, 192.168.4.29, SSH alias `Amethyst`, called `laptop` until Thea renamed it, noticed 2026-12-01; key `id_ed25519_laptop_claude`; Strata from `~/strata-check` via `run-coder-iq1_m.sh`, not `strata.py runtime`). Strata refuses to monitor a remote server over plain HTTP, and the laptop's venv lacks the monitor's libraries (`rich`, Textual), so `console_strata.Tunnel` keeps `ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 -- Amethyst` running (BatchMode, ExitOnForwardFailure, ServerAlive 15 s x 3) and this PC's Strata runs `monitor --url http://127.0.0.1:18080`. The tunnel opens in the background before the monitor (`open_monitor` → `__monitor_tunnel__`); a failure shows ssh's last stderr line (`logs/strata_tunnel.log`). A port that already answers (an `ssh` opened by hand or left by an older console) is reused, not killed. Closed in `on_close`, before a Watchdog relaunch and at exit (`atexit`); a killed console takes it along through the job object (below). Start / Stop / Restart are left off the pane in this mode (they act on this PC's Strata only); the title is `Strata (<host>)`. `ssh` must be a plain alias or address (no leading `-`); bad ports fall back to the defaults. Renaming the SSH alias means changing `strata.ssh` too; an open tunnel keeps working, so the mismatch shows only at the next console start (§14, 2026-12-01).
- Eight built-in panes in a collapsible "Astrabot" group: bot, audiobook site (log lines from `audiobooks*`/`aiohttp*` loggers), **Golurk-Agent** (since 2026-11-28, full width under bot and site; below), absLogin, wiki backend, classifier, portfolio (from `portfolio` logger), and (since 2026-11-22, full width at the bottom) the **Automated Librarian**. Each has Start/Restart/Stop and crash handling (10 s restart, give up after 5, a 60 s run resets the streak). Built-ins cannot be removed.
- Site, Golurk-Agent and portfolio are views of the bot's one stdout (`route_line` picks the pane from the logger name); their Restart reloads one cog in the running bot. `AGENT_LINE`: `golurk_agent`, `ha_agent.*`, the old `homeassistant`, and `httpx`/`httpx2`/`primp`/`ddgs` (in the bot only the agent uses these: model server calls and web searches; if another cog starts using httpx, its lines land there too). The agent must log through `logging`: a bare `print` has no logger name and shows in the Bot pane. Lines without a header stay with the line above when they look like part of a traceback (`CONTINUATION`: indented or blank lines, `Traceback`, the two chaining sentences, exception names including dotted ones). `logs/bot.log` stays combined.
- The Automated Librarian pane does not run the librarian (it lives on the Ubuntu server): `LibrarianSupervisor` runs `ssh -o BatchMode=yes thea-server` with `systemctl --user is-active automated-librarian` then `journalctl --user -u automated-librarian -f -n 30` (`librarian_command` in `console_services.py`). It needs key login from this PC to the server (`~/.ssh/config` alias `thea-server`; works as of 2026-11-22). `console.json` `"librarian": {"host", "unit"}` changes it; a blank host turns it off; host and unit are checked against a strict pattern before going into the remote command. Its Restart button reconnects. Its reconnect policy is its own `_retry_delay`: 10, 20, 40 s ... capped at 5 min, never giving up (a lost connection is usually a reboot or a network blip; the base `Supervisor._retry_delay` hook was added for it). Not in the watchdog.
- **Classifier on another PC** (2026-12-12, branch `claude/project-thread-23bsgk`): `console.json` `"classifier": {"ssh": "Amethyst", "port": "13383", "unit": "astrathought"}` (blank `ssh` = run it on this PC as before). Then `RemoteClassifierSupervisor` (a `LibrarianSupervisor`: backs off to 5 min, never gives up) runs one `ssh -L 127.0.0.1:13383:127.0.0.1:<port> Amethyst` that also follows `journalctl --user -u astrathought -f -o cat` (`classifier_remote_command`), so the bot, the Decisions panel and `TASKS_CLASSIFIER_URL` stay on `http://127.0.0.1:13383` and the pane still sees the decision lines that refresh the panel. It keeps `ports=(13383,)`, so each (re)connect first clears whatever holds 13383 here, such as the local classifier the previous console left. The pane's Restart runs `ssh Amethyst systemctl --user restart astrathought` (loads a new model or rules), then reconnects. Host, port and unit are checked before they reach ssh. On Amethyst the service is `~/AstraThought` (code, model, uv Python 3.14 venv with `torch==2.14.0+cpu`, setup in `setup_env.sh`), loopback only; a tunnel was chosen over opening the port on the LAN because the service has no auth (Thea agreed, 2026-12-12). **Not handled:** retraining still happens on Golurk; a new model, and the labels/overrides the service writes in `~/AstraThought/data`, must be copied across by hand.
- Settings adds extra services (program, PowerShell, batch; env, working folder, stop commands, start at login), saved in `console.json`; those can be removed. The Dragonwilds dedicated server (`C:\Servers\Dragonwilds`) is one.
- "Pull + Restart" pulls Astrabot, absLogin and the wiki repo (not AstraThought; use the Classifier pane's Restart). Every start frees the service's port first.
- **Guarded deployment** is opt-in through `console.json`: `"deployment": {"enabled": true, "backup_dir": "<absolute folder outside the checkout>"}`. The parent launcher checks `origin/master` each minute, or on **Check for Updates**. A clean `master`, an exact fast-forward commit, unchanged deployment control files and dependencies, and successful compilation and offline tests in a Git snapshot are required. After the console stops, the launcher writes and verifies an external ZIP of Astrabot's mutable data (no configuration, cookies or sibling services' data). It checks that the candidate console stays responsive, the bot reaches Discord with every configured cog loaded, and the configured sites start. It retains three archives after acceptance and rolls back only code after a failed or interrupted deployment, suppressing retries of that commit. Added services wait until acceptance. See `docs/CONSOLE.md` and `logs/deployment.log`.
- Guarded deployment is live on Golurk as of 2026-12-05, with backups under the console user's local AppData.
- **Known fault, found 2026-12-09, fixed by moving Astrabot and absLogin to `X:\codingShit` (merged and pushed 2026-12-09; running from X: since 16:26 that day): a Google Drive remount of G: killed the bot's watcher thread.** Still open: the launcher's silent return on unexpected console exits and the missing error log for `pythonw`, described below. Drive for desktop unmounts and remounts G: for a few seconds now and then; every Watchdog restart since 2026-11-30 follows one. A watcher that writes its log in that window dies (inferred from the missing `bot.log` line), the Watchdog restarts the console, and on 2026-12-08 16:36 nothing came back, with no record of why: `Launcher.run` returns silently on any console exit other than 97 or 98, and neither `pythonw` process logs its uncaught errors. Details in the 2026-12-09 entry of §14.
- **Known fault, found 2026-12-08, fixed by branch `fix/console-stop-handles` (merged into master and pushed 2026-12-08; it changes launcher files, so it took effect only with the manual console restart through `startConsole.bat` on 2026-12-08 at 07:45): an update or a Watchdog restart left the console down.** The fix: every `subprocess` call in `astra_console.py`, `console_deploy.py` and `console_strata.py` passes `stdin=subprocess.DEVNULL` (a test fails on any that does not), the launcher starts the console with it too, and an unconfirmed stop now rejects that candidate and starts the old console again instead of ending the launcher (`Launcher.relaunch`). The fault as found: Started the real way (`startConsole.bat` → `pyw console_deploy.py` → `pythonw astra_console.py`), the console's `stop_console()` fails: each `Supervisor.shutdown()` dies in `_kill` with `OSError: [WinError 6] The handle is invalid`, from `subprocess.run` with no `stdin=`. `stop_console()` is then False, the console exits 1 instead of `DEPLOY_EXIT` (97), `Launcher.watch` logs "did not confirm a clean shutdown", and `Launcher.run` returns (only `WATCHDOG_EXIT` relaunches), so nothing runs until someone starts it again. The candidate is not marked rejected, so every start repeats it about 80 s later (the 60 s poll plus verification). Seen in `logs/deployment.log` on 2026-12-08 at 06:01:33, 07:19:06 and 07:29:33, and as the Watchdog restart of 2026-12-07 16:36:45 (down until 17:26:15). The same `subprocess.run` without `stdin=` is in `astra_console.py` (`_kill`, the pull action, `kill_listeners` twice) and `console_strata.py`. Under `python.exe` the same stop worked (exit 97 in about 1 s). Inferred, not shown: the exact reason the handle is invalid although `GetStdHandle` reports none at startup.
- **Wiki task list** (2026-12-01, branch `feature/wiki-tasks-location`; `console_wiki.py`, `WikiSupervisor`; user steps in `docs/CONSOLE.md`). The console finds the wiki checkout next to Astrabot via `ROOT.parent`. The live task directory is separate, reached through the `C:\codingShit\astra-wiki-data` junction to `C:\codingShit\Projects\Astra\astra-wiki-data`. The backend keeps `tasks.json` in its own checkout and reads a missing or damaged file as an empty list, which its next save then writes over the file. `console.json` `"wiki": {"tasks_file": "<full path>.json"}` (blank = off, the default) is passed to the backend as `TASKS_PATH`. On the first start the list is checked and copied there (in `_spawn`, after the port is cleared, so nothing is still writing it); the old file stays as a backup and goes stale. The move is recorded in `data/wiki_tasks_moved.json`. **Once recorded, the backend is started only against that file:** a cleared, changed or unusable setting, or a missing or damaged file, refuses the start (a `TaskListError`, shown like any program that cannot start, with how to fix it). Settings are read when the console opens, and it rewrites `console.json` from memory, so edit it with the console closed. Not covered: a backend started by hand (needs `TASKS_PATH`), and the wiki repo's `generate_wiki.py`, which still reads the list beside the backend. **On Thea's PC the setting is on since 2026-12-01:** the live list is `C:\codingShit\astra-wiki-data\tasks.json`, and the file beside the backend is a backup that no longer updates.
- Decisions panel: last 50 classifier decisions, refreshed on classifier log events, not polled.
- Watchdog (on by default; `--no-watchdog`): if a service's watcher thread is dead on two checks 15 s apart (after a 2 min grace), it restarts the whole console, at most 3 times an hour (`logs/watchdog_restarts.json`), then gives up and alerts the owner via the flag file.
- **Remote feed** (`console_remote.py`, protocol v1 in `docs/CONSOLE_REMOTE.md`, built 2026-11-25): watch-only HTTP `GET /status` and WebSocket `GET /ws?boot=&since=` for the phone app; pane states plus every pane's lines (500 per pane replayed, one `seq` per console run). Off unless `console.json` `"remote": {"bind", "port", "token"}` has one literal IP in `bind` (never `0.0.0.0`/`::`); the token comes from `GOLURK_REMOTE_TOKEN` (preferred, keeps it off the Drive) or `remote.token`, at least 32 characters, `Authorization: Bearer` only, constant-time compare, bare 401 otherwise. Why it is off (bad bind, short or missing token, address not on this PC) goes to the Bot pane. The console's line queue is a `TapQueue`, so every `(stream, line)`, also direct `lines.put` calls, reaches the hub from any thread; the server runs on its own thread and asyncio loop and never touches Tk; `__` streams and `strata` notes are never sent. Stopped in `on_close` and before a Watchdog relaunch. Port 13386; the firewall rule is Thea's to add.
  - **Screens** (2026-11-25, still protocol 1): `screen` frames mirror the Strata pane's monitor grid to the phone (watch-only, never resized for it). The console hands the hub the live `TerminalSession` from the Tk thread (`Hub.set_screen` on open/end with the header note when there is none, `Hub.screen_moved` on pop out/reattach). A server-loop task samples once a second, only while a client is connected: `sample_screen` copies every row with `screen_runs` under `session.lock` and never reads or clears `screen.dirty` (the Tk view's). Full frame after `replay_done` (the last-sent grid, so diffs line up), changed rows only after that, full again on a new size/session/view, `running: false` once when it stops. Not buffered, no seq.
- Closing the window stops everything, including a service caught mid-start: `Supervisor._run_once` checks `_closing` under `_lock` right after the spawn and stops the new process itself if `shutdown()` already ran (fixed 2026-11-24; it used to orphan that process). Do not run hand-started copies of the services alongside it.
- **Every way out of the console** (since 2026-11-28, `console_job.py`): `on_close` and the Watchdog relaunch both stop `every_service()`, one list (built-ins, Librarian, added services). A force-killed or crashed console runs no Python, so `Supervisor` also puts each program it starts in a Windows job object with kill-on-close (`console_job.tie`, right after the spawn); the console holds the only handle, so the kernel ends them, and what they started, when its process ends. The Strata tunnel is tied the same way. **Never put the console's own process in the job:** everything it starts would join, including the Strata server. Not tied: `StrataControl`'s CLI calls; added services (`CustomSupervisor.ends_with_console = False`, so a game server is never ended without its stop commands; they can still be orphaned by a killed console); the Strata monitor (a process in a pseudo-console that keeps writing, as the monitor does, ended with a force-killed host in a stand-in, a silent one did not, and no leftover monitor was seen; Strata's own server host starts without job breakaway, so tying the monitor would catch a server started from inside it, if it can start one, which was not checked). The job allows `CREATE_BREAKAWAY_FROM_JOB`, so a program that asks to leave still starts. Why only `ssh` piled up (inferred, not observed): the next console's port clearing ends whatever still holds the bot site, absLogin, wiki or classifier port, and a journal tail listens on no port.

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

Nginx on `thea-ubuntu-server` (192.168.4.74), all sites in `/etc/nginx/sites-available/default`:
- **requests.theruvial.com** → `192.168.4.80:13380` (needs the `X-Forwarded-For` line, §7.1)
- **theruvial.com / www** → `192.168.4.80:13384` (portfolio)
- **audio.theruvial.com** → Audiobookshelf `192.168.4.74:13378`; `/signup/` → absLogin `192.168.4.80:13381`
- **media.theruvial.com** → Jellyfin `:8096`; **vaultwarden.theruvial.com** → `:1337`
- **api.theruvial.com** must not expose the wiki backend.

Certbot rule learned the hard way: add only the `:80` block, `nginx -t`, reload, then `certbot --nginx -d <domain>` and let it write the `:443` block. Never reference a cert that does not exist yet.

The sites are public and get constant scanner traffic (visible in `logs/bot.log` as `aiohttp.access` 404s).

---

## 11. Testing

- Run from the repo root: `py -3.14 -m unittest discover -s tests`. Latest full run (2026-12-12, on Golurk, branch `claude/project-thread-23bsgk`): 583 passed, 1 skipped (no local `cogs/wiki.html`), 1 failed: `test_golurk_agent.StopTests.test_shared_slash_command_routes_to_agent_or_music`, a known failure since before 2026-11-28. Modules importing `config` need a `config.json` in the working directory: in a fresh worktree, copy `config.example.json` to `config.json` (git-ignored).
- `test_console_orphans` (Windows only, 2026-11-28) runs `tests/standin_console.py` as a separate process and force-kills it or trips its Watchdog. Everything it starts is a sleeping Python process with logs in a temp folder; the Watchdog case runs the real window, hidden, with port clearing and the relaunch stubbed. It does not touch a running console.
- `test_console_deploy` covers exact-revision verification, the clean checkout and backup gates, Windows process readiness, and rollback using scratch Git repos.
- Suites: `test_astra_console`, `test_golurk_console`, `test_console_deploy`, `test_console_orphans`, `test_console_remote`, `test_console_terminal`, `test_console_wiki`, `test_audiobooks`, `test_audiobooks_security`, `test_audiobook_intake`, `test_audiobook_library`, `test_audiobook_resync`, `test_audiobook_torrents`, `test_audiobook_web_check`, `test_tasks`, `test_wiki`, `test_selfupdate`, `test_guild_commands`, `test_startup_cogs`, `test_portfolio_cv`, `test_portfolio_render`, `test_portfolio_cog`, `test_export_youtube_cookies`, `test_golurk_agent`.
- The Automated Librarian has its own suites: `cd automated-librarian && python3 -m unittest discover -s tests` (64 tests, all passing on the Ubuntu server with Python 3.12 on 2026-12-08, branch `feature/librarian-final-check`). The root run above does not collect them, and they have not been run on the Windows host.
- No tests yet for `music.py`, `clip.py` (beyond imports), `moderation.py` or the legacy cogs.
- `test_manual_restart_is_not_a_crash` used to fail with a 10 s join timeout and a PermissionError on `bot.log`: tearDown's `shutdown()` landed between the bot's spawn and `_proc` being set, leaving an orphan bot. Fixed in `astra_console.py`, not the test; `test_shutdown_during_a_start_leaves_no_orphan` forces that window every run.
- Windows quirk: SQLite keeps files open, so temp dirs in tests use `ignore_cleanup_errors=True`; a rare temp-cleanup error on a full run passes on rerun.
- Test values only: tests use made-up codes and keys (`test-invite-code`, fake ABS/Transmission servers). Never put real ones in tests.

---

## 12. Security notes and known risks

- **Console remote feed** (§8): no TLS. Over Tailscale it is WireGuard-encrypted; on the plain LAN the bearer token can be sniffed (accepted risk). Watch-only by design: no commands from the client in v1.
- **Old secrets in pre-rewrite history:** the bot token and other keys in `Astrabot-old` history must be considered exposed. Bot token reset and ABS API key rotation are **not confirmed**.
- Requests site ordinary-user login is email-only (§7.1).
- `cookies.txt` is a Google login; a throwaway account is recommended.
- `config.json` holds SMTP, Transmission and invite-code values. It lived on Google Drive (synced) until 2026-12-09; it is now only on the local disk in `X:\codingShit\Astrabot`, so Drive no longer keeps a copy of it.
- This file contains Thea's Discord id and channel ids (not secret) and must never contain credentials.

---

## 13. Open items (as of 2026-11-21)

1. Verify the requests-site security behind the real nginx (X-Forwarded-For line; admin refused on mobile data, allowed at home).
2. Test `/play` and `/clip` in a voice channel with the new cookies, including an age-restricted video.
3. Confirm bot token reset and ABS API key rotation.
4. Decide whether ordinary requests-site accounts get a password or email link login.
5. Guarded console deployments use polling (§8). No webhook has been built.
6. Golurk-Agent cog (§7.10). To go live, set `HA_TOKEN`, add `"golurk_agent"` to `"cogs"`, optionally set `golurk_agent.channel_id`, and restart. The legacy config still loads. After deploying the module rename, restart the bot to register the new extension path.
7. Possible cleanups: tighten intents; add tests for music/clip/moderation; the old fallback `cogs/portfolio.html` still says "directed".
8. Two bot "web UI listening" lines 16 s apart were seen in `logs/bot.log` on 2026-11-17 09:58; not investigated (possible double start or reload).
9. Dragonwilds server build choice (newer 26419371 vs old 26161880) is open (details in `docs/CONSOLE.md`, "RuneScape: Dragonwilds server").
10. **Librarian intake (branch `feature/watcher-intake`, 2026-11-20):** bot side built, tested and merged. **Host setup 2026-11-20:** `AUDIOBOOKS_INTAKE_SECRET` set as a Windows user environment variable (random 64 hex chars); the same value is in `codingShit/intakeSecret.txt` on the Drive (next to `absAPIKey.txt`, outside the repo) for the watcher to read; host `config.json` has `audiobooks.intake` enabled with `dry_run: false` (Thea, 2026-11-20). Windows Firewall rule "Astrabot watcher intake" added by Thea (inbound TCP 13385, remote 192.168.4.74 only; verified). **Live since 2026-11-20 09:37** (intake listening, dry run off; checked in `logs/bot.log` on 2026-11-21): the Ubuntu watcher (`automated-librarian/0.1`) made 23 `POST /intake/books` calls that day, none refused; 12 requests linked to torrents (In Progress, no email), and the library watcher then closed 30 requests, so all 42 rows were Fulfilled with none open. Nothing left to do here; keep an eye on `ambiguous` results in the log.
11. **Request-time matching (decided 2026-11-20, not built):** when a request is made, look the book up in canonical metadata to fix title/author/series, and warn if it is already in Audiobookshelf or already requested. Series requests stay website-only: Thea said the Discord side is for her, so no Discord request command.
12. **Automated Librarian code (merged into master 2026-11-21):** in the repo. Renamed from "audiobook watcher" on 2026-11-22 (folder, unit, config/state paths) and migrated on the server the same day: the clone is on `master`, the user service is `automated-librarian`, the old unit is gone. Leftover on the server, safe to delete: `~/.local/state/automated-librarian.empty-run` (already merged) and `plans/hash.tsv` in the state folder (test output, see the change log). The GitHub branch `feature/audiobook-watcher` can be deleted. Also open: author-spelling variants (`ccPenaranda` vs "Chloe C. Peñaranda") can create a duplicate author folder for staged books and many-author packs; the model's author for a whole pack is not cross-checked against the catalogue; Gemini's free tier returns 503 now and then (the librarian retries three times).

13. **License contributors (branch `docs/mit-license`, 2026-11-30):** Steven Gin and Justin Wong have commits from 2020, and `git blame` still credited them with 66 and 60 lines on `a493ac2`. No agreement from them to the MIT License is recorded; Thea to confirm.

---

## 14. Change log

Newest first. One dated entry per change (finished or in progress; say which, and which branch), by the agent that did the work. Entries before 2026-11-17 were written one per working day.

### 2026-12-14 — Codex (GPT-6), wiki checkout on X: (branch `fix/wiki-on-x`, on branch, unmerged and unpushed)

- Resolve the wiki launch, startup check and pull paths beside Astrabot. The configured task-list path was missing after the folder reorganization. Keep the live list outside the checkout.
- Host move complete. All 55,856 files matched by size and time. The former checkout under `C:\codingShit\Projects\Astra` is retained as `Aboard-the-Astra-Wiki.backup-20261214`. Its original path is now a junction to X:, so the existing launcher still works. Restored the missing task directory junction and validated 154 tasks without editing the list.
- The regression test failed on the fixed C: path. After the fix, 121 tests passed across test_astra_console, test_console_wiki, test_tasks and test_wiki. One local HTML test skipped. The isolated loopback check through the old path returned HTTP 200 for health, tasks and wiki HTML with temporary data after correcting the probe to read tasks.items. No outstanding failures. Full suite and live Discord startup not run. The console and bot were stopped when checked.

### 2026-12-12 — Claude Code (Opus 5.5), docs cleanup (branch `feature/docs-cleanup`, pushed with a PR at Thea's request, not merged)

- **Why:** Thea asked for a cleanup of unneeded markdown; she saw the list first and chose to archive the old change log rather than delete it.
- **Change log:** entries from 2026-11-05 to 2026-11-30 moved unchanged to `docs/CHANGELOG-2026-11.md` (not required reading); DESIGN.md went from 167 KB to about 105 KB.
- **Deleted:** `docs/HANDOFF-2026-11-10.md` (one-day hand-off; its Dragonwilds build details moved to `docs/CONSOLE.md`, §13 item 9 points there) and `docs/AGENT_STEPS_DESIGN.md` (brief for `on_step`, built; `docs/AGENT_COG_DESIGN.md` "Live steps" is the reference, and the comments in `cogs/golurk_agent.py` and `tests/test_golurk_agent.py` now point there). Both stay in git history.
- **Trimmed:** `docs/AUDIOBOOKS.md` rewritten as a short, current description of the feature (the October branch, port, config-commit and "design doc §15" sections were stale; config is in §4.1 and §7.1). `docs/README_tasks.md`: "Enable on the host" now uses the `cogs` list instead of an unmerged branch and a `bot.py` edit; stale test count dropped. `CLAUDE.md` now only imports `AGENTS.md`. README no longer suggests the empty `startBot.sh`. `cogs/selfupdate.py` docstring points to §5 instead of AUDIOBOOKS.md.
- **Here:** §2 docs list, §7.10 (steps brief), §11 (latest test run only, full suite list), §13 item 9.
- **Tested:** `py_compile` of the three touched `.py` files (comment and docstring changes only). Unit suite not run (no discord.py in this container).
- **Open:** `console_strata.py` cites "docs/AGENT_COG_DESIGN.md section 3 (Strata's management protocol)", which does not exist there; left as is until Thea says where that protocol is documented.

### 2026-12-12 — Claude Code (Opus 5.5), Discord rulings now take effect (branch `feature/tasks-apply-own-overrides`, not pushed or merged)

- **Why:** found while moving the classifier to Amethyst: the tasks cog writes rulings to `X:\codingShit\Astrabot\data\task_overrides.json` (4480 bytes on 2026-12-12), but the classifier service reads `C:\codingShit\AstraThought\data\task_overrides.json` (37 bytes, unchanged since 2026-11-10), and the env names differ (`TASKS_OVERRIDES_PATH` in the cog, `TASK_OVERRIDES_PATH` in the service). So a piece Thea or the team had ruled on was classified again by the model. Thea asked for the fix.
- **What:** `Tasks._apply_overrides` in `cogs/tasks.py` reads the cog's overrides file fresh on each message and re-decides each matching piece before routing (§7.2). No change to the service or to where files live. Two tests in `tests/test_tasks.py` (both fail on the old code).
- **Tested:** `tests/test_tasks.py` 54 passed (Linux, Python 3.13). **Not tested:** the full suite on Golurk, a live message in #astra-feedback.

### 2026-12-12 — Claude Code (Opus 5.5), the classifier moves to Amethyst (branch `claude/project-thread-23bsgk`, squash-merged into master as dba5e96 and live on Golurk since 12:57 EST)

- **Why:** Thea asked to run the AstraThought classifier on the laptop Amethyst next to Strata, reached from Golurk by SSH tunnel (safer than opening its port: the service has no auth).
- **On Amethyst (outside this repo, done):** `~/AstraThought` with the code and `tasks-AstraThought-v2` (sha256 matches Golurk's), a uv Python 3.14.10 venv with `torch==2.14.0+cpu` and the other pins unchanged; AstraThought's `test_classifier_service.py` + `test_split_tasks.py` pass (38). Runs as the enabled user unit `~/.config/systemd/user/astrathought.service` (WorkingDirectory `%h/AstraThought`, `ASTRATHOUGHT_DEVICE=cpu`, `--host 127.0.0.1 --port 13383 --device cpu --model-dir %h/AstraThought/tasks-AstraThought-v2`, Restart=on-failure, WantedBy=default.target; linger on, so it starts at boot), ~0.7 GB RSS. Its user journal is persistent; tqdm "Batches" bars appear in it on every classify (noise in the pane). Undo: `systemctl --user disable --now astrathought` and delete the unit file. Same scores and decisions as Golurk's service on the probes; 14 ms per warm batch. Strata's processes and health unchanged.
- **Here:** console.json `classifier` block and `RemoteClassifierSupervisor` (§8). Default off, so nothing changes until `classifier.ssh` is set. Tests in `tests/test_golurk_console.py` (`RemoteClassifierTests`). On Golurk (worktree, `py -3.14`): that file 39 passed; full suite 583 passed, 1 skipped, 1 failed (the known `/stop` routing test, §11).
- **Cutover (done, Thea approved):** copied `C:\codingShit\AstraThought\data\task_overrides.json` and `task_labels.jsonl` to `~/AstraThought/data` (hashes match). Guarded deployment refused dba5e96 (it changes `CONTROL_FILES`, and a stale index entry for `automated-librarian/automated_librarian.py` made the checkout look dirty), so: console closed through its session stop file at 12:56:39 EST, `git add` on that file (staged nothing), `git merge --ff-only` 4248457 → dba5e96, `console.json` backed up to `logs\console.json.bak-2026-12-12` and given `"classifier": {"ssh": "Amethyst", "port": "13383", "unit": "astrathought"}` (nothing else changed), reopened through the Startup `Golurk Console.bat` at 12:57:11. Checked: 13383 on Golurk held by the console's `ssh.exe`, no python; `/health` there shows `/home/theruvial/AstraThought/tasks-AstraThought-v2`, device cpu; classify_batch and an override work through it; bot logged in at 12:57:19; absLogin, wiki, sites, Librarian, Strata tunnel up. Golurk's AstraThought checkout stays installed (fallback, training) but is not running. Revert: close the console, restore the backup, reopen.
- **Found, not fixed:** the console's session folder in `%TEMP%` (`astrabot-console-*`) had been deleted while it ran (likely Temp cleanup, not confirmed). The launcher's shutdown request writes `session\stop`, which would then raise FileNotFoundError, apparently uncaught in `watch()`, and the next update could leave the console unwatched. A launcher file, so a fix needs a manual deploy.

### 2026-12-09 — Claude Code (Sonnet 5.5), move Astrabot and absLogin off Google Drive to `X:\codingShit` (branch `fix/move-off-google-drive`)

- **Why:** the entry below found that Google Drive remounts of G: caused every Watchdog restart since 11-30 and the 12-08 outage. Thea: "lets move Astrabot to the codingShit folder on X:", absLogin too, and delete the G: copies once the X: copy works.
- **What (code):** `astra_console.ABSLOGIN_DIR` is now `ROOT.parent / "absLogin"` instead of a fixed G: path; `startBot.bat` uses `%~dp0..\absLogin`. This works on G: before the move and on X: after it. `docs/README_tasks.md` and §1 (host), §5 (Startup script), §8, §9 (absLogin row) and §12 (`config.json`) updated. The two documentation commits of branch `docs/console-restarted-on-fix` are carried on this branch.
- **Tests:** added `test_abslogin_is_found_next_to_astrabot_not_on_a_fixed_drive` and `test_no_console_file_names_google_drive`; both fail on master and pass here. `tests.test_astra_console` and `tests.test_console_deploy` pass. Full suite not run.
- **Cutover (done 2026-12-09, Thea: "Yes"):** the console was stopped at 16:24:50 through its session stop file (all five services stopped, no ports left). Both repos were copied with robocopy (`/E /COPY:DAT /DCOPY:DAT`, `__pycache__` left out): Astrabot 1796 files, absLogin 75, no failures; the file lists and sizes match, and `audiobooks.db`, `thi.db`, `config.json`, `console.json` and `cookies.txt` hash the same. `git worktree repair` pointed all 14 worktrees at X:. The Startup folder's `Golurk Console.bat` now points at `X:\codingShit\Astrabot` with a 30 s wait instead of 3 minutes (old copy: `logs\Golurk Console.bat.bak-2026-12-09`). That script, opened through Explorer, started the console at 16:26:35: the launcher and console run from X:, the bot connected at 16:26:42, absLogin listens on 13381 from `X:\codingShit\absLogin`, wiki, site, portfolio, the classifier (13383), the Librarian ssh and the `Amethyst` tunnel are up, Strata health 200. Claude Code's project memory was copied to the X: project folder.
- **G: copies:** deleted after this entry: `G:\My Drive\codingShit\absLogin` and everything in `G:\My Drive\codingShit\Astrabot` except the empty folder of the agent session that did the move (the app cannot move that session; delete the folder after closing it). They stay in Drive's trash for 30 days, `config.json` and `cookies.txt` included.
- **Not tested:** a reboot through the new Startup script; an update through the launcher from X:. The stale ` M` line-ending flag on `automated-librarian/automated_librarian.py` came along and may still make the launcher skip updates (inferred, not observed).
- **State:** code merged into master and pushed 2026-12-09 (`596dd13`); branch `fix/move-off-google-drive` deleted. This cutover note is on branch `docs/move-cutover`, not merged.

### 2026-12-09 — Claude Code (Sonnet 5.5), why the bot was down from 2026-12-08 16:36 (written on branch `docs/console-restarted-on-fix`, carried on `fix/move-off-google-drive`)

- **Seen:** nothing ran on 2026-12-09 at 16:09: no launcher, console or services. `crashes.log` ends with "Watchdog lost bot; restarting the console" at 2026-12-08 16:36:27, the other four services stopping at 16:36:28, and nothing started after. `deployment.log` has no line after 2026-12-08 07:29. No Windows crash event at that time.
- **Trigger (observed):** Google Drive for desktop unmounted G: at 16:36:00 and mounted it again at 16:36:07 (System log, source `googledrivefs`). The repo and its `logs/` live on G:. The bot writes "portfolio: CV check" to `bot.log` every 10 minutes at :06; the 16:36:00 line is missing, which fits the bot watcher thread dying on that write (inferred). Every Watchdog restart since 2026-11-30 follows a Drive unmount by 1-2 minutes: 11-30 15:53, 12-02 11:53, 12-04 15:53, 12-05 03:53, 12-07 16:35 and 12-08 16:36. (The 12-05 14:24 unmount was Thea's power-off.)
- **Reproduced:** on master, with the bot watcher's crash-log write made to raise, `crashes.log` shows the same lines and the console exits 98. The real launcher, in a throwaway worktree with the same fault, logged exit 98 and started a new console within a second. So the relaunch path works when G: is stable.
- **Not found:** why the relaunch did not happen on 12-08. The launcher was alive (it wrote `FETCH_HEAD` at 16:36:17). Its `run()` returns without logging whenever the console exits with a code other than 97 or 98, and uncaught errors from either `pythonw` process go nowhere. So either the console exited with another code, or the new console died at startup, or the launcher died; there is no record to tell which.
- **Done:** the console was started again through `startConsole.bat` (through Explorer, so it is not tied to an agent's shell) on 2026-12-09 at 16:14. Bot connected; ports 13382-13386 and 18080 listening; Strata health 200.
- **Proposed, not done:** the bot watcher should survive a failed log write; the launcher should log every console exit code and relaunch on unexpected ones within a budget; both `pythonw` processes should write uncaught errors to a log file.
- **State:** on branch, not merged, not pushed.

### 2026-12-08 — Claude Code (Sonnet 5.5), console restarted on the fixed code (branch `docs/console-restarted-on-fix`, documentation only, on branch)

- **Why:** Thea said "Yes, restart it" after the fix below was merged and pushed.
- **What:** The temporary stopgap console (`astra_console.py --watchdog` under a scratch wrapper, started 07:39, no update launcher) was stopped through its own stop file. At 07:45:42 the console was started through `startConsole.bat` (launched by Explorer, like a double-click). The launcher (`console_deploy.py`) and the console both run under `pythonw`. Master was checked against GitHub immediately before: both at `1783f9f`, so the upstream commits (`81bcb94`, `f1dcc94`) were already in. §8 corrected in place.
- **Seen after the start:** the bot, wiki, absLogin, classifier, the Librarian ssh and the `Amethyst` tunnel are running; ports 13382-13386 and 18080 listen; `http://127.0.0.1:18080/health` answers 200. `logs/deployment.log` has no new lines yet, because master equals GitHub and there is no candidate to try.
- **Not tested:** a real update through the launcher with the fixed code, and the Watchdog restart path, both need a new commit on GitHub or a thread death to happen. The first new commit will also show whether the stale ` M` flag on `automated-librarian/automated_librarian.py` (a line-ending artifact of `core.autocrlf`, byte-identical to the blob) blocks the launcher ("Deployment requires a clean master checkout"); this is inferred, not observed, and the file was left alone.
- **State:** on branch, not merged, not pushed.

### 2026-12-08 — Claude Code (Sonnet 5.5), fix for the console going down on an update (branch `fix/console-stop-handles`, merged into master and pushed)

- **Why:** Thea said to fix the fault described in the entry below.
- **What:** `stdin=subprocess.DEVNULL` on every `subprocess` call in `astra_console.py` (`_kill`, the pull action, `kill_listeners`, the relaunch), `console_deploy.py` (`git`, verification, `launch`, the two direct starts) and `console_strata.py`. `Launcher.watch` now saves the candidate as rejected and sets `relaunch` when the console exits without confirming a stop; `Launcher.run` then starts the console again, so the bot stays up and the commit is not retried. Tests added to `tests/test_console_deploy.py`: the launcher relaunch, a child process with an unusable stdin handle that must still stop a program and list listeners, and a check that every such call sets `stdin`. All three fail on the old code (the stdin one with the live `WinError 6`).
- **Tested:** the 10 tests in `test_console_deploy` pass. Full suite: one failure, `test_golurk_agent.StopTests.test_shared_slash_command_routes_to_agent_or_music` (the known `/stop` routing failure from §11, failing before this change); one skipped. The failing start chain (`pythonw` through `cmd start`, with the session variable) against the fixed code: the console stopped classifier, absLogin, wiki and the Librarian and exited 97 with no thread exceptions, where the old code exited 1. That run used the worktree with `config.example.json`, so its bot had already exited and the bot's own stop was not exercised there (it uses the same `_kill`). **Not tested:** a real update through the launcher with this code, and the Watchdog restart path.
- **Needs a manual step:** both changed files are in `CONTROL_FILES`, so the launcher will not deploy this; after merging, the console has to be restarted once through `startConsole.bat`.
- **State:** merged into master (fast-forward, together with the documentation commit of the entry below) and pushed 2026-12-08 at Thea's request. The running console is still the stopgap from the entry below, on the old code, until it is restarted through `startConsole.bat`.

### 2026-12-08 — Claude Code (Sonnet 5.5), why the console keeps going down (branch `docs/console-stop-handles`, documentation only)

- **Why:** Thea asked why Astrabot keeps crashing, then said it was the console.
- **Found:** the launcher's stop request fails against a console started the real way; see the "Known fault" bullet in §8 for the chain and the evidence. 2026-12-08: the console was down from about 06:01 to 07:17 (an update attempt), then again at 07:19. Other causes seen in `logs/crashes.log` and the Windows event log, **not investigated further**: Watchdog restarts for a lost `bot` watcher thread (12-02 11:54, 12-04 15:55, 12-05 03:54, 12-07 16:36; no traceback survives because `pythonw` has no stderr); the Librarian's `ssh` exit 255 every 5 minutes on 12-05 12:47-14:14 and 12-07 13:16-14:12 (server unreachable); an unexpected Windows restart on 12-05 at 16:13 (event 41) after Thea's own shutdown at 14:24; a second console starting while the first ran on 12-05 at 07:46.
- **How it was shown:** a probe that logs each service's state in `shutdown()` and the console's exit code. Started with `python.exe`: exit 97, all services stopped. Started with `pythonw` through `cmd start`: exit 1 and `WinError 6` in every stop thread. Started through the real `startConsole.bat` with a thread-exception logger: the launcher logged "Requesting shutdown" and "did not confirm" in the same second, and the console logged four `WinError 6` exceptions. Each run started and stopped the live bot and services; the real update candidate (`81bcb94`) was never applied.
- **Live state changed:** at 07:30 the console was started by a temporary script (`python.exe`, hidden window, no update launcher, session folder in the agent's scratch area, the Watchdog's exit code 98 restarts it) so the bot is up without the loop. While it runs there are no automatic updates, and a reboot goes back to the Startup `.bat` and the buggy path.
- **Not done:** no fix written (adding `stdin=subprocess.DEVNULL` to those calls, and having the launcher restart the old console after an unconfirmed stop and reject the candidate, would be the change; it touches control files, so it needs a manual restart to take effect). No tests run.
- **State:** documentation committed on `docs/console-stop-handles`, based on `origin/master` (`81bcb94`); merged into master and pushed 2026-12-08 together with the fix above.

### 2026-12-08 — Claude Code (Opus 5.5), final check before a request closes (branch `feature/librarian-final-check`, not merged)

- **Why:** five books in the library played with skips (Bobiverse 1, 4 and 5, *Brimstone*, *He Who Fights with Monsters 9*). Each verified fine when it finished downloading, but parts of the file on the NAS later no longer matched the torrent: 16 KiB blocks, the size BitTorrent writes in, most likely writes lost on the server's `soft` CIFS mount (inferred, not proven). Thea had every torrent re-verified by hand that day; Transmission re-downloaded the bad pieces and all five now decode cleanly. She then asked for a final step: decode the book and verify the files before the request is marked finished in Discord, on both the librarian and the bot (her choice over a librarian-only check, because Audiobookshelf's own folder watcher and hourly scan can list a book before the librarian checks it).
- **Librarian:** new `integrity.py` (`Checker`). For every torrent it adds (single books, packs, mixed packs) it waits for the download and any tag-check move, runs `torrent-verify`; failed pieces are re-downloaded by Transmission (a stopped torrent is started) and the check repeats, up to 3 times; then it decodes every audio file with ffmpeg on one worker thread (more than 10 error lines fails). `intake.py`: the books call carries `"check": true`; new `send_check()` → `POST /intake/checked`, retried for 3 days, never before the books call for the same torrent, dropped on 404 (older bot). `FINAL_CHECK=0` turns it off. State in `~/.local/state/automated-librarian/integrity.json`. Nothing is ever moved or deleted by the check.
- **Web UI:** the requests page and admin dashboard show the check on a held request (`public_check()`, `check` in both list APIs, yellow "checking files" / red "file problem" chip; admin note points to the bot log). Asked for by Thea after the first commit.
- **Bot:** `requests.torrentCheck` column (backup-first migration), `link_torrent(..., check)`, `set_torrent_check()`, `mark_downloading(..., check)`, `/intake/checked` endpoint (`parse_check`, same guards), library watcher skips `pending`/`failed` rows (§7.1). Contract updated in `docs/LIBRARIAN_INTAKE.md`.
- **Tested:** librarian suite 64 passing (18 new: stages, a verify not yet started is not read as clean, repair loop, give-up, stopped torrent, decode failure and tolerance, restart mid-decode, RPC errors, intake ordering/404/long retry, one real ffmpeg decode of a clean and a deliberately damaged file). Bot audiobook suites 135 passing (17 new: web `check` field for requester and admin, page labels, `public_check` rules; check flag, endpoint live/dry run/guards/bad bodies, payload validation, DB pending→failed→ok, no promise = no change, other torrent = no change, migration + backup, library hold). Full bot suite on the Ubuntu server (Python 3.12, scratch venv with aiohttp and discord.py): 537 run, the same 20 console/terminal/Golurk-Agent failures as untouched `origin/master`, none new. **Live check:** the real `Checker` against a real torrent (Bobiverse 2) with real Transmission RPC and decode and a stand-in for the bot: verify 33 s, decode 45 s, passed. **Not tested:** a new torrent end to end through the running service, the live bot on Golurk, the Windows host suite. The requests page with the new chips was rendered in headless Firefox with sample data (real CSS and script, API stubbed) and looked right; the admin table was not rendered.
- **Rollout order matters:** the bot side first (merge to `master`, Golurk pulls it), then the librarian (`update.sh` on the server). A librarian that sends `"check": true` to an old bot is harmless (the flag is ignored, the 404 drops the result); a new bot with an old librarian also behaves as before.

### 2026-12-05 — Codex (GPT-6), guarded deployment rollout (branch `codex/console-cicd`, merged into `master`)

- Carried the host's local `bot.py` diff onto the deployment branch. The `/stop` command explicitly allows server channels, DMs, and private channels. Its handler logic is unchanged. Compared the exact local diff and compiled the updated module.
- Fast-forwarded and pushed `master` at Thea's request. The original local edit is also in the pre-merge stash.
- Enabled deployment in the shared `console.json` with `~\AppData\Local\Astrabot\deployment-backups` and verified that every other setting was preserved. On Golurk, the restarted console showed **Check for Updates**, the launcher fetched and logged no eligible update at 07:48, and the requests and portfolio sites both returned HTTP 200. The bot logged in to Discord with Golurk-Agent ready, and the wiki, classifier, absLogin and Librarian supervisors were running. No production update or rollback was needed.

### 2026-12-05 — Codex (GPT-6), guarded console deployments (branch `codex/console-cicd`)

- Adapted GolurkChat's supervisor deployment from `theruvial/GolurkChat` at `8b6491b`. Astrabot's opt-in launcher verifies the exact Git snapshot locally, backs up runtime data after shutdown, and accepts or rolls back the revision based on console, Discord, and site startup.
- Tests: all seven deployment regression tests and the actual preflight on the feature Git snapshot passed. Rollback was exercised against temporary repositories and startup readiness with stand-in processes. The isolated full suite ran 558 tests: 554 passed, the untracked wiki HTML check was skipped, and the same three Golurk-Agent tests failed on both this feature and `master` (token and mode behavior without the companion package, and the known `/stop` routing failure). Live Discord startup and production rollback remain unverified.
- State: implemented in the feature worktree. The live console, checkout and host configuration were not edited. First enablement requires a clean tracked `master` checkout; the existing local `bot.py` edit is still present.

### 2026-12-01 — Claude Code (Sonnet 5.5), Strata tunnel moved to the `Amethyst` SSH alias, live (branch `docs/wiki-tasks-on`)

- **Why:** the entry below found no `laptop` alias. Thea confirmed the alias is now `Amethyst`.
- **What:** with the console closed again (its own Close prompt, nothing left running), changed only `strata.ssh` in the live `console.json` from `laptop` to `Amethyst` (every other setting compared equal), and reopened it through Explorer at 09:32. §8 updated. No code changed.
- **Checked:** before the change, `ssh -o BatchMode=yes Amethyst true` exited 0. After it, the tunnel to `Amethyst` and `strata.py monitor` were running about 40 s after the start, `http://127.0.0.1:18080/health` answered HTTP 200, `strata_tunnel.log` was empty, and the other services were running. **Not checked:** what the monitor pane shows on screen.
- **State:** live. Merged into master and pushed 2026-12-01 at Thea's request.

### 2026-12-01 — Claude Code (Sonnet 5.5), wiki task-list setting turned on, live (branch `docs/wiki-tasks-on`)

- **What:** at Thea's request, closed the console through its own Close prompt (nothing it started was left running; its ports were free), added `"wiki": {"tasks_file": "C:\\codingShit\\astra-wiki-data\\tasks.json"}` to the live `console.json` (the one added line; every other setting compared equal), and reopened it. The reopen went through Explorer, so the console did not inherit the agent shell's settings, and ran `astra_console.py --watchdog` without the `git pull` in `startConsole.bat`.
- **Checked:** the new list is byte-identical to the old one and counts 124 tasks; the old file is unchanged; `data/wiki_tasks_moved.json` names the new file. Ports 13382-13386 were listening; bot, absLogin, classifier, wiki backend and the librarian's `ssh` still had their starting PIDs 2 minutes later; the bot had an HTTPS connection open. That the backend uses the new file is inferred from the code (it starts only after the move is recorded). **Not tested:** the backend's API, `/task_*` in Discord, the pane's "Copied" note.
- **Strata monitor did not come back:** `logs/strata_tunnel.log` says `Could not resolve hostname laptop`. The laptop answers on 192.168.4.29 port 22, but `~/.ssh/config` (changed 2026-12-01 07:08; this work did not edit it) has no `Host laptop` line. Inferred: the old console's tunnel predated that change, so the restart exposed it. The file was left alone. The pane's **Monitor** button retries.
- **GitHub token, unconfirmed:** early starts in `logs/wiki.log` report a token as set. The saved user variable `GITHUB_TOKEN` is now empty, and a test launch through Explorer had no such variable. Whether the backend before or after this restart had a token was not checked (a log check was refused by the agent's permission mode). Inferred: without one, `/api/mechanics` serves its saved snapshot.
- **State:** the live setting is on. Merged into master and pushed 2026-12-01 at Thea's request.

### 2026-12-01 — Claude Code (Sonnet 5.5), a fixed place for the wiki task list (branch `feature/wiki-tasks-location`)

- **Why:** Thea wants wiki changes to stop touching the game repo's `main`, ideally with a separate wiki repo inside the game folder, and asked for the bot to be fixed so `tasks.json` is in the right place. In its checkout the list is left behind by a move and can be removed by cleaning the folder.
- **What:** `console_wiki.py`, `WikiSupervisor`, the `console.json` `wiki.tasks_file` setting (off by default), `console.example.json`, `docs/CONSOLE.md`, §2, §6, §8, §11. `tests/standin_console.py`'s stand-in factories now accept the setting. §9 corrected: the game repo is `SteveGinGames/...`.
- **Tested:** new `test_console_wiki` (20). Full suite: 551 run, 549 passed, 1 skipped, 1 failed (the `/stop` test in §11, failing before this branch). `WikiSupervisor` against a scratch copy of the real backend (wiki `034cd86a`) with made-up tasks, a spare port and a fake key: copy, add, restart, old file deleted, setting cleared (refused), damaged file (refused). The live list was only read: the check accepts it (124 tasks). **Not tested:** the real console window with the setting on, the live backend, `/task_*` in Discord.
- **Nested wiki repo, tried only in scratch copies (nothing live changed):** a separate repo in `<game>/Wiki/`, ignored through the game's `.git/info/exclude`, left the game's status and commit unchanged when committed to, survived a game branch switch and `git clean -fdx` (`-ffdx` would remove it), and built with the default paths using a layout of `Wiki/tools` and `Wiki/site`. Unity was not run. No wiki repo has been created on GitHub.
- **State:** merged into master and pushed 2026-12-01 at Thea's request. At the time of the push the live `console.json` had not been changed, so the setting was off, and a console that was already open ran the old code until reopened.

Entries from 2026-11-05 to 2026-11-30 are archived in `docs/CHANGELOG-2026-11.md`. Not required reading; search it when you need the history behind a decision.
