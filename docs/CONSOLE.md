# Golurk Console

`startConsole.bat` opens the Golurk Console (`astra_console.py`, formerly the
Astrabot Console). It runs the Astrabot services and any extra programs you add,
with one pane of live output for each.

## Layout

- The eight Astrabot windows (**Bot**, **Site**, **Golurk-Agent**, **absLogin**,
  **Wiki**, **Classifier**, **Portfolio**, **Automated Librarian**) sit together in one
  **Astrabot** group. The arrow on the group header collapses all eight at once; the arrow on each window's header collapses
  just that window. Collapsed windows give their room back to the others.
- The **Decisions** panel on the right collapses the same way.
- Services you add appear below the Astrabot group, each with its own pane.
- Which windows are collapsed is remembered in `console.json`.
- **Site** and **Portfolio** show the log lines of the audiobooks and portfolio
  cogs, which run inside the bot. The **Restart** buttons on Site and Portfolio
  reload just that cog; Bot's **Restart** restarts both.
- **Golurk-Agent** (full width under Bot and Site) has the agent's chatter, which
  used to fill the Bot pane: the `golurk_agent` cog, the `ha_agent` package, and the
  request lines for the model server and web searches (`httpx`, `httpx2`, `ddgs`,
  `primp`), tracebacks included. Its **Restart** reloads the agent cog in the
  running bot, which also reloads the agent's code (like `/ha reload`); the bot
  reports the result in the Bot pane. `logs/bot.log` still has everything.
- **Automated Librarian** shows the librarian that runs on the Ubuntu server. It
  connects with `ssh thea-server` (key login, no password prompt), prints whether
  the `automated-librarian` service is active, then follows its journal live.
  Its **Restart** reconnects; it does not restart the librarian itself. To use
  another host or unit, or to turn the pane off (blank host), add to `console.json`:
  `"librarian": {"host": "thea-server", "unit": "automated-librarian"}`.
- The eight built-in windows can never be removed. Only services you added have a
  **Remove** button (and Settings only enables Remove for those).

## Restart buttons and scrolling

- Every pane has its own **Restart** button on its header. The top bar keeps
  **Watchdog**, **Pull + Restart** and **Settings**.
- The panes keep a minimum height; when the window is too short for them the
  page scrolls (mouse wheel or the scrollbar on the right). The wheel scrolls a
  log pane first, then the page once that pane reaches its end.

## Strata

- The **Strata (8080)** pane runs the real Strata monitor, the same one you get
  from `strata.py monitor`. Click it and type: keys and mouse go to the monitor.
  `q` closes the monitor without stopping Strata; **Monitor** opens it again.
- **Start**, **Restart** and **Stop** run `strata.py runtime ...`. Stop and Restart
  first ask Strata for a plan and then only act on the instance that plan named,
  so they never stop a different run by mistake. Stop asks you first. Messages
  show next to the buttons and in `logs/strata.log`.
- **Pop out** moves the monitor into its own window (the same monitor keeps
  running). **Reattach**, or closing that window, puts it back in the pane.
- Closing the console closes the monitor only; Strata keeps running.
- Needs `pywinpty` and `pyte` (`py -3.14 -m pip install pywinpty pyte`). Cascadia
  Mono is used when installed, so the monitor's charts line up.
- Another Strata folder or profile: add to `console.json`
  `"strata": {"dir": "C:\\...\\Strata\\terminal\\current", "profile": "launch-iq1_m-32k"}`.
- The model on another PC: set `"ssh"` in that block to its SSH alias (key login,
  e.g. `"laptop"` from `~/.ssh/config`). The pane, titled **Strata (laptop)**, then
  watches that server through an SSH tunnel (local port `tunnel_port`, default
  18080, to the server's `port`, default 8080), and Start / Stop / Restart are
  hidden: they only act on this PC's Strata. **Monitor** reopens the tunnel if it
  dropped; ssh's error goes to the header note and `logs/strata_tunnel.log`.

## Classifier on another PC

By default the console runs the AstraThought classifier on this PC from
`C:\codingShit\AstraThought`. To use a copy on another PC instead (since
2026-12-12, the laptop Amethyst), close the console and add to `console.json`:

```json
"classifier": {"ssh": "Amethyst", "port": "13383", "unit": "astrathought"}
```

`ssh` is an SSH alias with key login, `unit` the systemd user unit that runs
`classifier_service.py` there on `127.0.0.1:<port>`. The console then does not
start the local classifier. It keeps one `ssh` open that forwards
`127.0.0.1:13383` here to the service there and shows the unit's journal in the
Classifier pane, so the bot and the Decisions panel work unchanged. The first
connect stops a local classifier still holding 13383. A dropped connection
reconnects by itself (10 s, doubling up to 5 minutes). **Restart** restarts
the unit there (to load a new model or rules), then reconnects. Clear `ssh`
(console closed) to go back to the local classifier.

The service stays on the other PC's loopback; nothing is opened on the network.

## If the console is force-closed or crashes

Ending the console from Task Manager, `Stop-Process` or a crash runs none of its
shutdown code. Its built-in programs (bot, wiki, absLogin, classifier, the
Librarian's `ssh` log tail) and the Strata SSH tunnel still end with it: Windows
does that through a job object (`console_job.py`). So the bot goes offline too,
until you open the console again.

Two kinds of thing are left alone: the Strata server, and services you added (so
a game server is never ended without its stop commands). An added service can
therefore still be running after a force-close. Check Task Manager before you
start it again.

## Wiki checkout and task list

The console launches and updates the sibling checkout
`..\Aboard-the-Astra-Wiki` (on Golurk, `X:\codingShit\Aboard-the-Astra-Wiki`).
Keep the live task list separate. The configured path on Golurk uses the
`C:\codingShit\astra-wiki-data` junction to `C:\codingShit\Projects\Astra\astra-wiki-data`.

By default the wiki backend keeps `tasks.json` inside its own checkout
(`Tools\wiki\backend\data\`), so moving, re-cloning or cleaning that folder can
lose the list. You can give it a fixed place of its own:

1. **Close the console.** It rewrites `console.json` from memory when you collapse
   a pane or save Settings, which would undo an edit made while it is open.
2. Add to `console.json`, with a full path to a `.json` file, best kept off Google
   Drive: `"wiki": {"tasks_file": "C:\\codingShit\\astra-wiki-data\\tasks.json"}`
3. Open the console. The Wiki pane says `Copied the task list (N tasks) from ...`,
   and `Task list: ...` on later starts.

The old file is left where it was as a backup. It is **no longer updated**.

The console notes the move in `data\wiki_tasks_moved.json`. After that it will not
start the wiki backend if the setting is cleared, points somewhere else, or names a
file that is missing, because the backend would then run on an old or empty list.
The Wiki pane says which, and what to do. It also refuses a damaged list: the
backend would read it as empty and overwrite it.

- **To move the list again:** close the console, copy the current file to the new
  place, change the setting, delete `data\wiki_tasks_moved.json`, open the console.
- **To go back to the old place:** close the console, copy the current file over
  the old one, clear the setting, delete `data\wiki_tasks_moved.json`.

This applies to the backend the console starts. A backend started by hand needs
`TASKS_PATH` set to the same file. The wiki repo's `generate_wiki.py` does not
read the setting: it still looks for the list beside the backend, so after a move
a rebuild would embed the old copy if it is still there.

## Remote feed (phone)

The console can serve a watch-only feed of every pane for the phone app (no buttons:
the phone can't start or stop anything). It is off until you set it up:

1. Make a token of at least 32 characters and set it as a user environment variable,
   so it stays out of the Drive-synced `console.json`:
   `setx GOLURK_REMOTE_TOKEN "<token>"` (then reopen the console).
2. Add to `console.json`: `"remote": {"bind": "<this PC's Tailscale IP>", "port": 13386}`.
   It must be one address; `0.0.0.0` is refused.
3. Add a Windows Firewall inbound rule for TCP 13386 from the Tailscale range.

The Bot pane says "Remote feed listening on ..." when it works, or why it is off.
Use Tailscale: the feed has no TLS, so on plain Wi-Fi the token could be sniffed.
The protocol is in `docs/CONSOLE_REMOTE.md`.

## Adding a service

Press **Settings**, then **+ Add service**. For each one set:

| Field | Meaning |
|---|---|
| Name | The pane title. |
| Run as | Program (path + arguments), PowerShell command, or batch file / cmd command. |
| Command | What to run, for example `"C:\Servers\Dragonwilds\start.bat"`. Several lines run one after another. |
| Working folder | Where it runs. |
| Environment variables | `NAME=value`, one per line. |
| Stop commands | Lines typed into the program to stop it cleanly (for example `/save`, `/quit`). Empty means it is simply ended. |
| Stop wait | Seconds to wait for a clean stop before ending it. |
| Start when the console opens | Off means the pane waits for its Start button. |

Each added service pane has **Start**, **Restart**, **Stop** and **Remove**.
Stop leaves it stopped (it is not restarted behind your back). A service that
crashes restarts after 10 seconds and gives up after 5 crashes in a row, like the
built-in ones. Closing the console stops all of these services.

Added services are saved in `console.json` next to the console. That file is not
committed. `console.example.json` shows the format, including a RuneScape:
Dragonwilds entry.

## Bot-only mode (dashboard helper)

`console_deploy.py --bot` runs the same guarded deployment launcher, but starts
only the bot (`bot_deploy.py` → `bot.py`) instead of the console: no console
window, no absLogin, wiki backend, classifier, Librarian, remote feed or added
services. It is for hosts where a dashboard helper supervises the bot directly.
Everything else is unchanged: candidate verification, the 180-second trial
window, backup, rollback, rejected-candidate rules, and the 97/98 exit codes.
Neither the runner nor the launcher ever restarts the bot: a crashed bot ends
the launcher with the bot's own exit code, and the dashboard helper decides
whether to restart. To stop the bot cleanly, create `logs/bot-stop.request`
(a fixed file the dashboard can know; the session folder is a temp directory
it cannot see). The launcher removes it, asks the runner to stop, waits for
confirmation, and exits without starting anything again; the runner ends the
bot's whole tree and exits 97.
The launcher ties the runner to its own job object and the runner holds
`logs/console-active.lock`, so killing the launcher takes the runner and bot
with it. Without the flag, `console_deploy.py` and `startConsole.bat` behave
exactly as before.

## RuneScape: Dragonwilds server

From public setup guides (not Jagex documentation, so check against the official
page before relying on it):

- The dedicated server is a separate free Steam tool (app id 4019830). Installing it
  with SteamCMD's `+login anonymous` needs no Steam account.
- Settings live in `DedicatedServer.ini` under
  `RSDragonwilds\Saved\Config\WindowsServer\`, not in command-line flags. The
  server will not start or appear in the browser without an owner ID set there.
  World saves are the `.sav` files in `RSDragonwilds\Saved\SaveGames\`.
- The default game port is UDP 7777, so allow it in the Windows firewall.
- Ending the server process with no clean stop command can lose progress since
  the last save. If the server has a console command that saves and quits, put it in
  Stop commands.
- Launching the server from the Steam library's Play button counts as you playing a
  game, which logs the same account out on another PC. Start it from the console
  (which runs the `.exe` directly), or use a separate anonymous SteamCMD install so
  it never touches your library copy.

Guides: <https://hub.tcno.co/games/dragonwilds/dedicated_server/> and
<https://xgamingserver.com/docs/runescape-dragonwilds/configure-your-server>.

On Golurk (set up 2026-11-10, moved here from that day's hand-off note):

- New copy: `C:\Servers\Dragonwilds`, installed with SteamCMD (`C:\Servers\steamcmd`,
  `+login anonymous`), build 26419371 (a newer `staging` build). `start.bat` there runs
  `RSDragonwildsServer.exe -log`. `SaveGames` and `DedicatedServer.ini` were copied from
  the old copy. This is the console's entry, set not to start at login.
- Old copy: the Steam library install in
  `C:\Program Files (x86)\Steam\steamapps\common\RuneScape Dragonwilds Dedicated Server`,
  build 26161880, left untouched.
- Both load slot `World-7657` (display name "First World"; `DefaultWorldName` in the
  `.ini` is only a name, and `First World.sav` from 29 Sep is not the one loaded). The
  newer build logged three `HandleLoadedItemWithInvalidSlot` "misplaced item" errors the
  old one did not.
- Never run both copies at once (same UDP 7777 / 8888).
- Which build to keep is still Thea's call: the newer one (check players' client
  versions), the old build pinned with SteamCMD (not tried), or the Steam copy.
- SteamCMD's first run only updates itself and exits with code 7; run it again.
## Guarded Astrabot deployments

Start through `startConsole.bat`. With the console closed, enable the launcher in
the ignored `console.json` and choose a private, writable folder outside the
Astrabot checkout.

```json
"deployment": {
  "enabled": true,
  "backup_dir": "C:\\AstrabotBackups"
}
```

The launcher checks `origin/master` every 60 seconds. **Check for Updates** queues
the same check immediately. The checkout must be on `master`, have a clean tracked
tree, and be able to fast-forward. Changes to requirements or the launcher and its
control files require a manual deployment. The launcher verifies the exact commit
in a temporary Git snapshot with example config, Python compilation, and selected
offline unit suites. It uses the host's Python installation and its dependencies.

After verification passes, the console stops its services. The launcher writes
and verifies a ZIP of Astrabot's databases, task and portfolio data, and saved
clips, then fast-forwards. The new console must stay responsive and its bot must
load every configured cog, start each configured Astrabot site, and reach Discord
readiness. The launcher waits up to 180 seconds and holds added services until
acceptance. It keeps the three newest
backups after acceptance. A failed or interrupted trial restores the earlier Git
revision and blocks retries of the rejected commit. Restore data from the ZIP
manually if needed. Configuration files, cookies, and data owned by sibling
services are outside the backup. If a backup fails, the previous version reopens
and the launcher waits an hour before trying automatically. **Check for Updates**
can retry immediately.

Deployment results are in `logs/deployment.log`. While this mode is enabled,
the console owns Astrabot updates, including updates previously made by the
bot's self-update cog. absLogin and the wiki retain their own deployment paths.
With guarded deployment off, **Pull + Restart** still pulls the three repos.
Opening the console through the batch file starts from the checked-out code.
