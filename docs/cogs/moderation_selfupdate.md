# Moderation and self-update cogs

`§` numbers are sections of [DESIGN.md](../../DESIGN.md).

## Moderation (`cogs/moderation.py`)

`/kick` (Kick Members), `/purge n` (Manage Messages), `/speak`, `/reloadcog name`, `/streamlive`, `/streamended`. Also the 2 s flag watcher for `logs/reload_cog.flag` (console reloads) and `logs/watchdog_alert.flag` (owner DM). The watcher lives here, not in the reloaded cog, because a cog cannot safely reload itself.

## Self-update (`cogs/selfupdate.py`)

With guarded console deployment enabled, the console owns Git updates. The cog's poll and Discord command leave the checkout to the launcher.

Every 15 minutes (and `/check_updates`, admin): `git fetch origin <current branch>`, `git diff --name-only HEAD FETCH_HEAD`, map changed paths to loaded extensions (a cog's own `.py` plus `cogs/<name>_*.py` helpers). If a changed file has a local edit → `conflict_skip`. Otherwise `git pull --ff-only` and `reload_extension` per affected cog (atomic: a failed reload keeps the old code). It never reloads `bot.py`, `config.json`, non-`.py` files, or other repos. Webhook-triggered updates were discussed (Cloudflare Tunnel / Discord relay); **do not build one until Thea chooses**.
