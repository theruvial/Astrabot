# Astrabot change log, 2026-11-05 to 2026-11-30

Archived from `DESIGN.md` §14 on 2026-12-12 (Thea chose to keep these entries in the repo but out of the required reading). Newest first, unchanged. Entries describe the project as it was on their date: paths, test counts and open items here may be out of date. `DESIGN.md` §1–13 is the current record.

### 2026-11-30 — Claude Code (Sonnet 5.5), `cogs/wiki.html` untracked (branch `docs/mit-license`)

- **What:** Thea asked to untrack the HTML; read as `cogs/wiki.html`, the file just excluded from the license (`cogs/portfolio.html` stays tracked). Removed from the index, added to `.gitignore`; README, §2, §7.3 and the `wiki.py` docstring updated. Three tests needed the tracked file: two now use a made-up one, and the content check is skipped when there is no local copy.
- **Merging, important:** any checkout that holds the tracked file loses it from disk when it merges or pulls this. On the host: copy `cogs/wiki.html` outside the repo, merge, copy it back, compare hashes.
- **Not done:** older commits, already public, still contain the file. Removing it needs a history rewrite and force push; not asked for.
- **Tested:** `test_wiki` with the file present: 6 passed. Without it: 5 passed, the content check skipped. Full suite without it: 531 run, 529 passed, 1 skipped, 1 failed (the `/stop` test in §11, failing before this branch). Not tested: `/wiki` in Discord.
- **State:** merged into master and pushed 2026-11-30 at Thea's request.

### 2026-11-30 — Claude Code (Sonnet 5.5), MIT License (branch `docs/mit-license`)

- **What:** Thea chose MIT. Added `LICENSE` (standard text, "2019-2026 Thea Arcadia and Astrabot contributors") and a README "License" section. Also corrected the README's setup step, which still said there was no requirements file.
- **Thea's choice, for the record:** earlier in the same conversation Thea said they did not want the work sold or used in closed source. MIT allows both; this was pointed out before the file was added.
- **Excluded:** `cogs/wiki.html` (the team's game wiki). The agent's call, to be confirmed by Thea; it is stated in the README so the MIT text stays unchanged. The exclusion does not change rights anyone may already have in that file. Everything else tracked is covered, including the bundled CV page `cogs/portfolio.html`.
- **Checked:** the repo is public on GitHub and had no detected license. A text search found no third-party license headers, and no images, audio or fonts are tracked. That does not prove no code was copied from elsewhere.
- **Open:** contributor agreement (§13 item 13). Documentation only; no tests run.
- **State:** merged into master and pushed 2026-11-30 at Thea's request.

### 2026-11-29 — Claude Code, requirements.txt (branch `chore/requirements-txt`)

- **What:** added `requirements.txt` (§5), from every third-party import in the tracked `.py` files plus what is only needed at run time (voice libraries, yt-dlp's `default` and `deno` extras, `imageio-ffmpeg`). Corrected §7.5 (JS runtime and FFmpeg on the host) and the `ha-agent` row in §9.
- **Checked** with `pip install --dry-run` (nothing installed): on the host's `py -3.14` it would change nothing; with `--ignore-installed` it resolves (33 packages) and provides every third-party import except `ha_agent`. A fresh install gets newer versions than the host for some, including `davey` 0.2.0 (host 0.1.7) and yt-dlp. Not done: a real install into a clean environment, and a voice test.
- **State:** merged into master and pushed 2026-11-29 at Thea's request.

### 2026-11-28 — Claude Code (Sonnet 5.5), Golurk Console left `ssh` processes running (branch `fix/console-orphan-ssh`)

- **Seen:** nine `ssh.exe` Librarian journal tails on the host, eight with dead parents (started 11-22 to 11-27). `logs/crashes.log` has exactly eight `Starting librarian` lines with no `Librarian stopped`, at the same times to the second.
- **Cause 1 (one of the eight, 11-23):** `restart_console` (Watchdog relaunch) stopped `all_services` and the added services; the Librarian is in neither. `on_close` had its own, complete list.
- **Cause 2 (the other seven):** the console ended with no service logging a stop, so no shutdown code ran, and Windows leaves children running. **What ended those consoles is not known:** no reboot and no Python crash event in the Windows logs for those times (a forced end of `pythonw` alone would look like this).
- **Fix:** one `every_service()` list for both ways out; new `console_job.py` ties the built-in programs and the tunnel to the console process (§8). Behaviour change: a killed or crashed console now takes the bot and the other built-ins down at once; before, they ran on unread until the next console cleared their ports.
- **Tested:** `test_console_orphans` (5 tests): four failed on the old code, all pass now. Undoing only the list fix fails the Watchdog test; turning off only the supervisors' tie fails the force-kill tests. One-off stand-ins on the host: the real `ssh.exe` (to a silent listener on 127.0.0.1), and the classifier venv's launcher with its child process, ended with a force-killed host. Full suite: §11. **Not tested:** the real running console (left alone), a real force-kill of it, or a live Strata start/stop (only a stand-in for the CLI's detached host).
- **Not done:** the eight leftover processes were not touched (Thea's call). Added services can still be orphaned by a killed console.
- **State:** merged into master and pushed 2026-11-28 at Thea's request. Takes effect after the console is restarted.

### 2026-11-28 — Claude Code, Golurk-Agent console pane (branch `feature/console-agent-pane`)

- **What:** the agent's log lines moved out of the Bot pane into their own **Golurk-Agent** pane (key `agent`, full width under Bot and Site) with a Restart that reloads the `golurk_agent` cog (§8). The phone feed gets a new pane `agent` that follows `bot` (`docs/CONSOLE_REMOTE.md`; still protocol 1). `CONTINUATION` also keeps blank lines, chained-traceback sentences and dotted exception names with their traceback, which used to fall back to the Bot pane.
- **Checked:** replaying the host's `logs/bot.log` through `route_line` (counts only) moved 1023 lines to the new pane; the only headerless lines going from it to Bot were the bot's `Loaded …`/`Logged …` prints. The real console, with other services stubbed and a stand-in bot printing made-up lines, showed them in the right panes (screenshot checked) and the pane's Restart wrote `golurk_agent` to a temporary reload flag. Not done: a reload against the live bot. Tests: §11.
- **State:** merged into master and pushed 2026-11-28 at Thea's request. The running console shows the pane only after it is restarted.

### 2026-11-27 — Codex (GPT-6), progress routing and stop merged locally

- Fast-forwarded `codex/golurk-agent` into local `master` at Thea's request. All progress uses the configured Discord channel, and `/stop` cancels the caller's active Golurk-Agent turns.
- Verified before merging with 522 tests and the companion agent's stop API. A restart is needed to register `/stop` on the running bot. Live Discord verification remains pending.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent stop command (branch `codex/golurk-agent`)

- Added a shared `/stop`. In the agent's allowed conversations it interrupts the caller's active requests, clears their queued progress and cancels pending approval prompts. It calls the companion agent's scoped stop API when present. For older agents the cog cancels its own pending chat tasks. Elsewhere in servers it keeps the music stop behavior if that cog is enabled.
- All 522 Astrabot tests passed across two processes. An offline check with the companion agent verified that `/stop` in the server can cancel the caller's DM turn and that a new turn can run afterward. Astrabot registers one stop command with or without music. Live Discord verification is pending. State: local feature worktree.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent progress channel (branch `codex/golurk-agent`)

- Send live thinking, tool updates, heartbeats and any reasoning spoiler exclusively to the configured `channel_id`. DMs, threads and slash commands share the same destination. Final replies, files and interactive prompts still use the requesting conversation.
- Verified offline with DM, thread and slash requests, including a missing destination and an older agent's fallback reasoning. Live Discord verification is pending. State: local feature worktree.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent approvers in config.json

- Added `folder_approver_ids` to the example and the cog. The cog passes configured IDs to agent versions that support the setting. A blank list preserves the environment fallback.
- Added the blank list to the ignored live config's existing agent block for Thea to fill in. Verified all other config values stayed the same. The 120 cog tests pass. An offline check with the upgraded agent verified JSON precedence and the blank-list environment fallback.
- All 514 Astrabot tests passed across two processes. Fast-forwarded the config reader into local master at Thea's request.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent merged locally

- Fast-forwarded `codex/golurk-agent` into local `master` at Thea's request. The changes include the cog rename, reply footer, confirmation retries, attachment and memory integration, and folder approval modal.
- Verified before the merge with 513 Astrabot tests and a live Discord DM using an isolated grant store. The remote and running bot were left alone. Activate the renamed extension with an Astrabot restart and use the companion `ha_agent` version to enable its new features.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent folder approval (branch `codex/golurk-agent`)

- Added a Discord folder approval embed for the companion agent's `approve_folder` callback. Yes approves the displayed proposal, No declines, and Ask opens a text box for a question or revision. The cog returns the actual approver's ID and waits for modal submission within the confirmation window.
- All 513 Astrabot tests passed across two processes. An offline run with the companion agent verified the default read/write proposal, a separate configured approver, Ask without a grant, and a separate Yes producing the revised thread-scoped read-only grant.
- Live Discord DM verified with a temporary grant store and scripted model. The Ask modal submission reached the same agent turn without creating a grant. Yes on the revised card saved only the read-only grant. The test session closed and its temporary folder and grant store were removed.
- State: local feature worktree.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent file and memory integration (branch `codex/golurk-agent`)

- Connected the upgraded agent API for attachment input, Discord identity and replay IDs, file replies and persistent memory. The cog keeps text routing with earlier agent versions. Folder grants are still configured in the agent package.
- All 506 Astrabot tests passed across two processes. An offline run against the feature agent verified attachment-only requests, full-file editing and return, per-file notices, replay suppression, read-only folder access, private memory isolation, and earlier thread recall after restart.
- The work is local. Live Discord and Home Assistant verification is pending. Deploy the upgraded agent package alongside the cog to enable the new features.

### 2026-11-27 — Codex (GPT-6), updated Golurk-Agent guide (branch `codex/golurk-agent`)

- Synced `docs/AGENT_COG_DESIGN.md` with the attached `COG_GUIDE.md` from the agent's `file-tools-attachments` worktree. Its upgrade section is the reference for attachment handling, file replies, folder grants, and persistent memory.
- Verified: the copied text matches the attachment and the new API is present in the agent feature worktree. State: local feature worktree. This update changes documentation only.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent confirmation retries (branch `codex/golurk-agent`)

- Discord confirmation edits retry transient failures within the existing deadline. A successful prompt edit is required before an approval reaches the agent.
- Verified: all 498 tests pass across two processes, including 104 Golurk-Agent tests. Offline coverage checks a transient edit retry, approval only after the edit succeeds, a permanent Discord error, and the confirmation deadline. Live Discord and Home Assistant were outside this verification.
- State: local feature worktree.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent footer routes (branch `codex/golurk-agent`)

- The Discord reply footer shows `⚡ fast` for a rule-based answer and `⚡ learned` for a learned phrasing. Both identify replies that skipped the model. Automatic mode handoffs keep `(auto)`.
- Verified: all 101 Golurk-Agent tests pass, including the rendered footer for both routes. State: local feature worktree.

### 2026-11-27 — Codex (GPT-6), Golurk-Agent cog (branch `codex/golurk-agent`)

- Renamed Astrabot's Discord cog to Golurk-Agent. The extension and preferred settings key are now `golurk_agent`. Startup and manual reload resolve the old extension name to the same cog. An existing `homeassistant` settings block is used when the new block is absent. `/ha`, `/think`, `/mode`, `/code` and the external `ha_agent` package retain their existing interfaces.
- Verified: 494 tests pass across two processes (489 bot tests and 5 self-update tests). A single-process discovery run lost a Windows `GIT_CONFIG_VALUE_0` override before the self-update tests set up their temporary repositories. An offline Discord bot registered the existing commands and successfully ran `/ha reload`. The legacy `/reloadcog` name also resolved to the renamed extension.
- State: local feature worktree. After deploying, restart Astrabot to register the renamed extension.

### 2026-11-26 — Claude Code (Sonnet 5.5), the agent's `on_step` checked against the cog (branch `feature/ha-cog-steps`, merged into master and pushed 2026-11-26)

- **What:** the `Golurk-Agent` session reported `on_step` done on `ha-agent` `feature/step-events` (622bae2): the brief's interface unchanged, plus one extra `note` (a mode that doesn't exist) and the emit helper on `Turn`. No cog change was needed. It also copied its updated `COG_GUIDE.md` to `docs/AGENT_COG_DESIGN.md` in the main checkout (uncommitted there); the same text, `on_step` documentation only, is now committed on this branch. **When merging:** the main checkout's uncommitted copy blocks the merge; after checking it is still the same as the branch's, restore it (`git checkout -- docs/AGENT_COG_DESIGN.md`) and merge.
- **Checked:** read the diff; its suite passes (154; the `Event loop is closed` noise in the output also appears on its `master`, 143 tests). This cog ran on that branch's real code against Strata on the laptop with a fake Home Assistant: a thinking request posted 8 step messages in order with no repeated spoiler; "Unlock the front door" put the Allow prompt between `Calling: use` and its result card, and Deny ran nothing. **Still not tried in Discord.**

### 2026-11-26 — Claude Code (Sonnet 5.5), Home Assistant cog: thinking and tool calls in the thread, like LangChat (branch `feature/ha-cog-steps`, merged into master and pushed 2026-11-26)

- **Why:** Thea asked to see the thought process and tool calls in the Discord channel she types prompts into, then to outline a design change for the agent session where one is needed, then that it "work like LangChat does". The cog only got the finished `Reply` (house actions only, reasoning joined at the end), so live steps need an agent change.
- **What:** `StepFeed`, `step_messages`, `thinking_messages`, `args_summary`, `accepts_steps`, `show_steps` (also in `config.example.json`); formats and timing follow LangChat's Discord bot (§7.10). `docs/AGENT_STEPS_DESIGN.md` is the brief for the `ha-agent` session: `chat(..., on_step=)` with `model` / `tool` / `note` events. `ha-agent` was not edited. The first version (one growing small-print message) was replaced when Thea asked for LangChat's behaviour.
- **Tested:** unit tests (fake agent and Discord); full suite 491 passing. The proposed middleware was prototyped in a scratch folder over the unchanged agent: against its fake model (shows validation errors, unknown tools and `error:` results; a call refused by the tool limit never reaches the hook) and end to end against Strata on the laptop with thinking on and a fake Home Assistant, with the real cog code printing the messages. **Not tried in Discord**, and nothing shows live until the agent has `on_step`.
- **State:** merged into master (076cc5a) and pushed; the main checkout's uncommitted copy of `docs/AGENT_COG_DESIGN.md` was identical (same blob) and was restored before the merge. The running bot needs `/ha reload`, or a restart. The brief was sent to the `Golurk-Agent` session (the one working in `ha-agent`) on 2026-11-26 at Thea's word; its change had not come back when this was written.

### 2026-11-25 — Claude Code (Opus 5.5), Golurk Console remote feed: Strata monitor screens for the phone (branch `feature/console-remote-screen`, merged into master and pushed 2026-11-25)

- **Why:** hand-over from the Golurk Console Mobile session: the app (branch `feature/strata-screen` of the mobile repo) shows the Strata monitor; its PROTOCOL.md "Screens" section is the contract.
- **What:** `console_remote`: `sample_screen`, `screen_message`, `Hub.set_screen` / `screen_moved` / `screen_initial` / `screen_frames` / `push_screens`, a once-a-second sampling task in `build_app` (`screen_every`), the full frame queued right after `replay_done`. `astra_console`: hands the session to the hub when the monitor opens, ends, pops out or reattaches, and the "not opened yet" / missing note at startup. `docs/CONSOLE_REMOTE.md` has the Screens section and the server-side notes (the session comes through `set_screen`, not `monitor_view()` read from the server thread). 10 new tests (fake session on a real `pyte.Screen`, no Tk or pty); full suite 469 passing. Smoke run against the real console and the laptop's monitor: one full 35x119 frame, every row's runs add up to `cols`, then partial frames with only the changed rows.
- **State:** merged into master (82d9ac3) and pushed.

### 2026-11-25 — Claude Code (Opus 5.5), Golurk Console: Strata pane monitors the laptop's server (branch `feature/strata-remote-monitor`, merged into master and pushed 2026-11-25)

- **Why:** Thea moved the model server to the laptop (192.168.4.29) and asked for the console's Strata monitor to show that one. `strata.py monitor --url http://192.168.4.29:8080` refuses: "remote monitoring requires HTTPS or a local SSH tunnel".
- **What:** `console_strata`: `remote_of`, `tunnel_argv`, `port_open`, `Tunnel`, and `monitor_argv(folder, url=None)`. `console_services`: `strata` gains `ssh`, `port`, `tunnel_port`. `astra_console`: the tunnel opens before the monitor, the title says the host, Start / Stop / Restart are hidden in remote mode, and the tunnel closes on close, relaunch and exit. CONSOLE.md has the setup. 8 new tests; full suite 459 passing. Checked live: the tunnel opens in about 1 s, the embedded pane shows the laptop's monitor (RTX 3060 Laptop GPU, model READY), the port is free after exit. Thea's `console.json` now has `"strata": {"ssh": "laptop"}` (ignored by master's code until this merges).
- **State:** merged into master and pushed. The running console picks it up on its next start.

### 2026-11-25 — Claude Code (Opus 5.5), Home Assistant cog: `/ha reload` re-reads config.json (branch `fix/ha-reload-config`, merged into master and pushed 2026-11-25)

- **Why:** Thea moved the model server to another PC (`homeassistant.llm_url` is now `http://192.168.4.29:8080/v1`). `/ha reload` re-imported the cog and agent but took its settings from `from config import config`, the dict `config.py` loaded once at bot start, so the new URL needed a full restart.
- **What:** `read_config(path="config.json")` reads the file from disk; `HomeAssistant.__init__` uses it when no settings are passed. A file that doesn't parse raises, so the reload fails and the old cog keeps running. `reload_report` now names the model server (`llm_url`, or "the agent's default"). Other cogs still use the cached `config`. 2 new tests and a wider report test (76 in `test_homeassistant`); full suite 451 passing.
- **State:** merged into master and pushed. The running bot needs one restart to get this code; after that `/ha reload` picks up config changes.

### 2026-11-25 — Claude Code (Opus 5.5), Golurk Console remote feed, protocol v1 (branch `feature/console-remote`, merged into master and pushed 2026-11-25)

- **Why:** Thea wrote the v1 contract for a watch-only phone app (pane states, live lines, replay, heartbeat for a dead-man alert).
- **What:** new `console_remote.py` (settings check, bearer auth, `Hub` ring buffers and seq, `TapQueue`, aiohttp app, `RemoteFeed` thread); `console.json` `remote` block (`console_services.py`, blank bind = off); `astra_console.py` taps the line queue, builds `remote_status()`, starts the feed after startup and stops it in `on_close` and `restart_console`. The protocol is in `docs/CONSOLE_REMOTE.md` (§8). 25 tests in `test_console_remote` (aiohttp test server, no Tk); full suite 449 passing.
- **Checked:** the real console window with services stubbed and the feed on 127.0.0.1 with a throwaway token: 401 without the token, `/status` lists the seven built-ins, the WebSocket sent hello, status, replay, replay_done, a live line emitted from a worker thread (ANSI stripped), then a heartbeat status.
- **Not done:** not merged; off on the host until Thea sets `GOLURK_REMOTE_TOKEN`, the `remote.bind` address and the firewall rule. The 1001 close on console exit is wired but only exercised through `runner.cleanup`, not watched from a client.

### 2026-11-25 — Claude Code (Opus 5.5), Home Assistant cog: `/ha reload` reloads the agent's code (branch `fix/ha-reload-code`, merged into master and pushed)

- **Why:** Thea found that only a full bot restart picked up agent changes. `/ha reload` only called `agent.reload_catalog()` (re-read HA's actions); the 2026-11-24 module-dropping in `cog_unload` was in master, but nothing in normal use ever reloaded `cogs.homeassistant` (the console's reload flag only covers the site and portfolio cogs, self-update only reacts to Astrabot pulls, and `/reloadcog` needs the guild Admin role).
- **What:** `/ha reload` now calls `bot.reload_extension("cogs.homeassistant")` and reports from the new cog (`reload_report`: action count, agent off with the reason, or HA not reachable yet). A failed load keeps the old code (discord.py rollback) and says so. 4 new tests (74 in `test_homeassistant`); full suite 424 passing. Checked with a real, unconnected `commands.Bot`: after the command the cog is a new object, `ha_agent` is a new module, the cog's `HAAgent` is the new class, `/ha` is still registered; it read 293 actions from the real HA (read-only).
- **Not done:** not tried on the running bot. Config changes (`config.json`) still need a restart: `config` is imported once.

### 2026-11-25 — Claude Code (Opus 5.5), `docs/AGENT_COG_DESIGN.md` committed (master)

- **What:** Thea's brief for the Home Assistant agent cog (how the Discord cog talks to the `ha_agent` package in `C:\codingShit\ha-agent`), which the cog in §7.10 was checked against, is now tracked. Environment variable names only, no values.

### 2026-11-25 — Claude Code (Opus 5.5), Golurk Console: expanded Librarian pane cut off (branch `fix/console-librarian-height`, merged into master and pushed)

- **Why:** Thea saw that expanding the Automated Librarian with the Strata pane open left it a sliver.
- **What:** the scrolling page read the grid's requested height before Tk had recomputed it, so the page kept the old, smaller height and clipped the bottom of the Astrabot group. `fit_page` now calls `update_idletasks()` first. Smoke run (collapse, then expand the Librarian): group height 800 of 800 needed, against 664 before the fix. Full suite 420 passing; no unit test, since it is Tk layout timing.

### 2026-11-25 — Claude Code (Opus 5.5), Golurk Console: Strata monitor pane, per-pane Restart, scrolling, pop-out (branch `feature/console-strata`, merged into master and pushed)

- **Why:** Thea asked for the restart buttons next to their panes, the whole interactive Strata monitor inside the console with start/stop/restart, a scrollable window that looks good, and a pop-out with a reattach button.
- **What:** new `console_terminal.py` (ConPTY + pyte terminal widget) and `console_strata.py` (plan-guarded Strata runtime calls); Strata pane, header Restart buttons, scrollable page with row minimum heights and dark scrollbars, Pop out / Reattach in `astra_console.py`; layout helpers in `console_services.py` (§8). 25 new tests in `test_console_terminal`, layout tests updated; full suite 420 passing.
- **Checked:** smoke runs of the real window with service starts stubbed: the monitor renders, follows resizes, quits on `q`; pop-out and reattach keep the same monitor PID; nothing left running after close. Strata start/stop/restart were only exercised with `--plan` and scripted replies, never live.
- **Not done:** first live use of Stop/Restart should be watched. Seen once in a smoke run: the page opened scrolled ~20% down (probably a stray wheel event while the test window sat over Thea's screen); not reproduced.

### 2026-11-25 — Claude Code (Opus 5.5), Home Assistant cog: timer messages left out of thread restore (branch `fix/ha-timer-restore`, merged into master and pushed)

- **Why:** found while re-checking the cog against `docs/AGENT_COG_DESIGN.md`: after a restart, `thread_turns` would have turned a "⏰ Timer done" message into an assistant turn, glued onto the previous answer. The brief says to hand back only the conversation.
- **What:** `_bot_noise` also matches the agent's "⏰ Timer done" prefix. 1 new test (70 in `test_homeassistant`); full suite 392 passing.
- **Not done:** not tried live.

### 2026-11-25 — Claude Code (Opus 5.5), AstraThought classifier on the CPU (AstraThought branch `feat/classifier-on-cpu`, commit ba50926, merged into main and pushed)

- **Why:** Thea asked to move AstraThought off the GPU.
- **What (in `C:\codingShit\AstraThought`, not this repo):** `classifier_service.py` takes `--device` / `ASTRATHOUGHT_DEVICE` (default `cpu`) and passes it to `SetFitModel.from_pretrained`; `/health` and the startup log show the device. 3 new tests (51 passing). Checked with the real model: loads on the CPU in about 18 s, scores two messages in 0.28 s, 0 MB of GPU memory. No console change needed. Training is unchanged.
- **Not done:** takes effect after a Restart Classifier in the Golurk Console.

### 2026-11-25 — Claude Code (Opus 5.5), Home Assistant cog: timers, llm_url, two modes (branch `feature/ha-cog-timers`, merged into master and pushed)

- **Why:** Thea added the agent's updated brief as `docs/AGENT_COG_DESIGN.md`. Compared with master, the cog was missing timers (`on_timer`), had no `llm_url` setting, and still expected a `home` mode the agent folded into general.
- **What:** `timer_target` + `HomeAssistant.deliver_timer` (waits for Discord, fetches archived threads, falls back to the owner's DMs when the place is gone, never pings or raises); `agent.on_timer` set in `_build_agent`; `llm_url` config key; `MODE_NAMES` fallback without `home`; the mode-names test follows `MODE_NAMES`. 12 new tests (69 in `test_homeassistant`); full suite 391 passing. See §7.10. The brief itself (`docs/AGENT_COG_DESIGN.md`) is in the main checkout, untracked; not part of this branch.
- **Not done:** not tried live.

### 2026-11-24 — Claude Code (Opus 5.5), Home Assistant cog: reloading the cog reloads ha_agent (branch `feature/ha-agent-reload`, merged into master)

- **Why:** Thea asked whether agent fixes need a bot restart. They did: `import ha_agent` in a reloaded cog reused the cached package from `sys.modules`, so §7.10's "applies at the next cog reload" was wrong.
- **What:** `_forget_agent_modules()` in `cogs/homeassistant.py`, called at the end of `cog_unload` (also when `agent.close()` fails). If the new load fails, discord.py's rollback re-runs the old `setup`, which still holds the old classes. 2 new tests and the existing unload test no longer purges the real package (57 in `test_homeassistant`); full suite 379 passing. Also checked once with a real `commands.Bot` (not connected): after `reload_extension` the cog's `HAAgent` is the newly imported class.
- **Not done:** not tried on the running bot.

### 2026-11-24 — Claude Code (Opus 5.5), Home Assistant cog: modes (branch `feature/ha-cog-threads`, merged into master and pushed)

- **Why:** `COG_GUIDE.md` §9 makes modes required; Thea asked for them.
- **What:** `/mode [name]` (show/set, choices from `ha_agent.MODES`), `/code <message>` (code mode once), `answer(..., mode=)`, `footer_bits` (mode icon and "(auto)", 🧠, `🔎 N tools`, seconds), code-block-aware `split_message`. 8 more tests (55); full suite 377 passing. See §7.10.
- **Not done:** not tried live (no HA token on the host, cog not in `"cogs"`).

### 2026-11-24 — Claude Code (Opus 5.5), Home Assistant cog: channel-only, dm_user_ids, thread context restored (branch `feature/ha-cog-threads`, merged into master and pushed)

- **Why:** Thea wants the agent to read and answer only in its channel (and threads), plus DMs from a configurable `dm_user_ids`. The ha-agent review session (commit 006ddb2 in `C:\codingShit\ha-agent`, now a git repo) added `has_history` / `remember`, so a thread's context can be rebuilt after a restart.
- **What:** `usable_here` decides for messages and slash commands. Mentions outside the channel no longer reach the agent. New `dm_user_ids` setting (default `owner_id`). `thread_turns` + `_restore_thread` rebuild a forgotten thread from Discord. 7 more tests (47); full suite 369 passing. See §7.10.
- **Agent changes the cog now relies on (from 006ddb2):** confirm must return exactly True (ours returns a bool); more actions ask (cover toggle/position, `homeassistant.turn_on/toggle` on locks, covers, alarms); HA timeouts are `HAError`, so they show "Home Assistant isn't responding". No cog change needed for those.
- **Not done:** modes (COG_GUIDE §9). Not tried live.

### 2026-11-24 — Claude Code (Opus 5.5), Home Assistant cog: one thread per request (branch `feature/ha-cog-threads`, merged into master and pushed)

- **Why:** Thea wants each request in the agent channel to get its own thread, with the thread as the agent's context.
- **What:** `agent_place` / `thread_name` helpers; `on_message` opens a thread for top-level messages in `channel_id` and answers there (falling back to the channel if thread creation fails); threads under the channel route without a mention; new `history_turns` setting passed to `HAAgent`. 8 new tests (40 in `test_homeassistant`); full suite 362 passing. See §7.10.
- **Not done:** restoring a thread's context after a bot restart (needs the `ha_agent` API from the parallel ha-agent review session); modes (COG_GUIDE §9, required) aren't in the cog yet. Not tried live.

### 2026-11-24 — Claude Code (Opus 5.5), Golurk Console shutdown race fixed (branch `fix/console-restart-race`, merged into master and pushed)

- **Why:** `test_manual_restart_is_not_a_crash` was failing on master and on feature branches. Thea asked for the real cause, fixed in the console.
- **What:** `Supervisor._run_once` sets `_proc` only after the spawn. A `shutdown()` in that window saw no process, so the new bot ran on unwatched. The window close could leave an orphan bot that way, and the test's tearDown hit it every run. Now `_run_once` takes `_lock` after the spawn: if `_closing` is set it stops and reaps the process and returns, otherwise it publishes `_proc`. One of the two sides always sees the other. New regression test `test_shutdown_during_a_start_leaves_no_orphan` (fails on the old code after 60 s, passes in 0.3 s). Full suite 322/322, three runs.
- **Still open:** `restart()` has a similar window (a restart request landing mid-spawn may be lost; harmless, the bot just isn't restarted). Not changed.

### 2026-11-24 — Claude Code (Opus 5.5), thinking toggle for the Home Assistant cog (branch `feature/ha-agent-cog`, merged into master and pushed)
- The agent's `COG_GUIDE.md` gained a required thinking section. Added `/think [message]` (toggle, on/off, or think once), `think=` passed through to `agent.chat`, 🧠 in the footer and the reasoning as a truncated spoiler message (§7.10). The guide also moved HA's default URL to port 80; the cog leaves that to the agent, only §1.2 changed.
- Tests: 8 more in `tests/test_homeassistant.py` (32). Full suite 353, all passing except `test_manual_restart_is_not_a_crash`, which failed the same way on untouched `master`; fixed the same day by the shutdown race entry above.
- Not tested live (no HA token on the host, cog not in `"cogs"`).

### 2026-11-24 — Claude Code (Opus 5.5), Home Assistant agent cog (branch `feature/ha-agent-cog`, merged into master and pushed)
- New `cogs/homeassistant.py` from the ha-agent repo's `COG_GUIDE.md`: allowlisted DMs / channel / mentions go to `ha_agent`, replies with an action footer, Allow/Deny confirm buttons only the asker can press (60 s, never auto-approve), friendly errors, `/ha ask|reset|reload`, `fake_ha` dev mode. Details in §7.10.
- `ha_agent` installed editable into `py -3.14` on the host. `config.example.json` gained a `homeassistant` block. Not in `DEFAULT_COGS`.
- Tests: `tests/test_homeassistant.py` (24, fake agent, no Discord/HA/Ollama); full suite 345 passing. Found while testing: a View's own timeout never fires unless discord.py registered the view through a real send, so the confirm deadline uses `asyncio.wait_for`.
- Not tested live: no HA token on the host yet, cog not in the host's `"cogs"`.

### 2026-11-22 — Claude Code (Opus 5.5), audiobook watcher renamed to Automated Librarian (branch `feature/automated-librarian`, merged into master, pushed and migrated)

- **Why:** Thea asked to rename the watcher feature to Automated Librarian, and chose the full rename (folder, unit and paths, not just the names people see).
- **What:** `audiobook-watcher/` → `automated-librarian/`, `audiobook_watcher.py` → `automated_librarian.py`, unit `automated-librarian.service` (Description "Automated Librarian"), env `~/.config/automated-librarian/env`, state `~/.local/state/automated-librarian/`, loggers and User-Agent `automated-librarian`. `docs/WATCHER_INTAKE.md` → `docs/LIBRARIAN_INTAKE.md`; "watcher intake" → "librarian intake" in prose and the bot's two log lines (config keys `audiobooks.intake` and env `AUDIOBOOKS_INTAKE_SECRET` unchanged). Console: pane key, `console.json` key and button are now `librarian` / "Restart Librarian"; `LibrarianSupervisor`, `librarian_command`. The bot's own torrent watcher and library watcher, and the console's thread watcher, keep their names. Change-log entries and `docs/HANDOFF-2026-11-10.md` were left as written.
- **Server move:** new `automated-librarian/migrate.sh` (tests first, idempotent). Checked read-only beforehand: nothing else on the server names the old folder (env file paths, cron, shell rc). The old `update.sh` on the server cannot half-apply this: it tests `audiobook-watcher/` in the incoming code, which no longer exists, so it stops with nothing changed.
- **Migration (2026-11-22, run over SSH at Thea's request):** clone switched to `master`, `migrate.sh` ran: tests passed, old unit removed, env folder moved, new unit enabled and active. **The state folder was not moved**: the new folder already existed, so `move` skipped it and the new service started with an empty state and filed one torrent (He Who Fights with Monsters 7, intake `no_request`). Fixed by hand: stopped the service, merged the new `recent.json` / `verify.json` entries (dicts keyed by infohash) into the old files, checked `plans/hash.tsv` identical and both intake queues empty, moved the merged folder into place, restarted. `--recent` shows all 13 books.
- **Root cause, fixed:** `tests/test_mixed_pack.py` set `packs.STATE_DIR` to a temp folder but not `packs.PLANS` (computed at import), so every test run, including `update.sh`'s and `migrate.sh`'s, wrote `plans/hash.tsv` (fake infohash "hash") into the real `~/.local/state/...`. No real plan was overwritten. The test now patches both with `mock.patch.object` and restores them. Removed the same junk from the Windows home.
- **State:** rename merged and pushed (a973772); test fix (7df4535 before this note) pushed and pulled onto the server with `update.sh` the same day. Bot suite 321 and librarian suite 46 passing.

### 2026-11-22 — Claude Code (Opus 5.5), watcher pane in the Golurk Console (branch `feature/console-watcher-pane`, merged into master and pushed)

- **Why:** Thea asked to see the audiobook watcher's status in the Golurk Console.
- **What:** seventh built-in pane "Audiobook watcher (Ubuntu server)" (full width under classifier/portfolio) following the watcher's journal over SSH, plus a "Restart Watcher" button and the watcher in the status bar. `Supervisor` gained `_retry_delay` / `_retry_message` hooks (behaviour of the existing services unchanged). `console.json` accepts an optional `watcher` section. Checked by hand: the pane's exact ssh command streams the state line and journal from `thea-server` through a pipe.
- **Reconnect policy:** doubles from 10 s to a 5-minute cap and never gives up (Thea asked Claude to choose).
- **State:** merged into master and pushed (2026-11-22); no server-side change needed (the pane only reads the journal). Bot suite 321 passing (5 new watcher tests; layout tests updated for the new row). Not yet opened in the real console.

### 2026-11-21 — Claude Code (Opus 5.5), audiobook watcher merged into master

- Thea asked to merge `feature/audiobook-watcher` (the server session's two commits). Fast-forward, no bot code changed. Before merging, on the Windows host: bot suite 316 passing, the watcher's own suite (`audiobook-watcher/tests`) 46 passing with Python 3.14. Scanned for committed secrets: none.
- That branch also holds the fix for the 2026-11-20 Gena Showalter misfiling: *The Immortal Who Loved Me* (Lynsay Sands, no author in the torrent name) was filed under `genaShowalter/theImmortal` because the title starts with Showalter's folder name; `series_scan` no longer counts that (`tests/test_series_scan.py`). The book is now in `lynsaySands/Argeneau`.
- Seen while checking, not fixed (Audiobookshelf metadata, Thea's call): `lynsaySands/Argeneau/The Gift` carries *The Reluctant Vampire*'s ASIN B0051WU9O4. *The Gift* (Argeneau 15.5) has no ASIN of its own; it is Sands' half of the anthology *The Bite Before Christmas* (B005V2HFL4).
- §13: item 12 updated (merged; the server clone still needs `git checkout master`) and moved after item 11.
- State: merged into master and pushed (2026-11-21).

### 2026-11-21 — Claude Code (Sonnet 5.5), watcher service now runs from a clone (branch `feature/audiobook-watcher`)

- **What:** the user service on the Ubuntu server runs `~/repos/Astrabot/audiobook-watcher/audiobook_watcher.py` instead of a loose copy, so changes are made by commit and push and brought to the server with `audiobook-watcher/update.sh` (fetch, test the incoming code in a scratch worktree, then pull and restart; nothing changes if the tests fail). The unit file's `ExecStart` and the README were updated to match. The code run is byte-identical to before; only the path changed.
- **State:** on this branch, not merged. The old copy was renamed `~/audiobook-watcher.old` and can be deleted.
- **Tested:** the service restarted and logged all features on; `update.sh` was not run against a real incoming change yet.

### 2026-11-21 — Claude Code (Sonnet 5.5), audiobook watcher added to the repo (branch `feature/audiobook-watcher`)

- **What:** new folder `audiobook-watcher/` (nine modules, the systemd unit, a README and five test files). It was written on the Ubuntu server on 2026-11-20 and 2026-11-21 and has run there from a plain folder; this change only adds the code to the repo. **No bot code changed.** The bot's side of the contract is `docs/WATCHER_INTAKE.md`.
- **Behaviour in short:** places each torrent as `Author/Series/Title` (name heuristics, Open Library, then a Gemini fallback whose answer is cross-checked against the Audible catalogue through Audiobookshelf); keeps multi-book torrents whole in staging and symlinks each book into the library over SSH; reads the downloaded file's tags and, only for torrents added from now on, moves a misfiled book through Transmission's `torrent-set-location`; asks Audiobookshelf to scan and match after downloads go quiet; tells the bot's intake which books a torrent holds; keeps a log of the last 30 books (`--recent`). Every limit and guard is documented in the code and the folder's README.
- **State:** committed on this branch, not merged to `master`. The service on the server now runs from a clone of the repo (see the next entry).
- **Tested:** 46 tests pass on the server (Python 3.12). Not run on the Windows host. No real Transmission move or many-author pack has run live yet; the tag check was only run against fakes, and read-only over the whole library (422 books, nothing moved).
- **Secrets:** none in the folder. The env file with the keys stays on the server.

### 2026-11-21 — Claude Code (Opus 5.5), watcher intake confirmed live (branch `docs/intake-live`)

- Checked the host instead of assuming: port 13385 is listening, and `logs/bot.log` shows the intake started 2026-11-20 09:37 with dry run off, 23 watcher calls (all 200), 12 requests linked and 30 closed by the library watcher. The live database has 42 requests, all Fulfilled. The in-place channel resync also already ran (09:41). §13 item 10 and the earlier entries corrected; the earlier "restart still to do" notes were wrong.
- State: docs only, on branch `docs/intake-live`.

### 2026-11-20 — Claude Code (Opus 5.5), requests channel synced in place (branch `feature/resync-in-place`)

- **Why:** Thea asked why the audiobook channel was still wiped and re-posted on every cog load (including self-update hot reloads) when the buttons already survive restarts. Now it works like the tasks board: posts stay.
- `cogs/audiobooks.py`: pure `plan_resync(message_ids, rows, channel_id)` → (delete, check, post); `embed_signature`, `message_buttons`, `view_buttons` to skip edits when nothing changed; `resync_channel` rewritten to keep, edit, post and delete. `docs/AUDIOBOOKS.md` updated.
- Tests: new `tests/test_audiobook_resync.py`. Not tested against real Discord yet (first real run is the next restart; its log line gives kept/updated/posted/deleted counts).
- State: merged into master and pushed (2026-11-20). Live: the 09:41 load on 2026-11-20 logged "24 kept, 0 updated, 0 posted, 0 deleted".

### 2026-11-20 — Claude Code (Opus 5.5), retroactive request check, ASIN titles, camelCase authors (branch `fix/camelcase-authors`)

- **Retroactive check (read-only):** all 24 open requests (Jolee's Lynsay Sands Argeneau requests, 2026-11-19) against all 403 library books, ignoring dates: none are in the library. The pack added 2026-11-20 12:35 holds the early Argeneau books; the requested ones are later entries. Nothing closed.
- **Data fix on the host `audiobooks.db`** (backup `audiobooks.db.pre-asin-titles-20261120-092844.bak` first): requests #17, #36–40 had bare Audible IDs as titles because the Audnexus lookup failed at request time. Set from Audnexus: Vampire Valentine (12.5), The Trouble With Vampires (29), Immortal Born (30), Immortal Angel (31), Meant to Be Immortal (32), Mile High with a Vampire (33), author Lynsay Sands. Their Discord posts show the new titles after the next restart's resync.
- **Tightened (same branch, Thea asked):** new `match_title_exact` for sources with a clean title and author (library, intake): same title words on both sides, brackets and series numbers ignored, surname must agree when both sides have an author. Torrent names stay on the looser `match_torrent` (names carry series, narrator and format words). Checked read-only against the live data: all 18 Fulfilled requests still find their library book under the new rule; still 0 of 24 open ones in the library. Tests: 309 passing.
- **Code (`audiobooks_torrents.tokens`):** camelCase split, so `lynsaySands` gives the surname `sands`; the bare-ID guard now also catches ISBN-10-shaped ASINs. Used by the torrent, library and intake matchers. Tests: 305 passing (2 new, 1 extended).
- State: merged into `master` and pushed (2026-11-20); the database fix is live. Takes effect on the next bot restart.

### 2026-11-20 — Claude Code (Opus 5.5), intake secret on the host

- Generated the watcher intake secret and stored it as the user environment variable `AUDIOBOOKS_INTAKE_SECRET` and in `codingShit/intakeSecret.txt` on the Drive for the Ubuntu watcher (value never printed or recorded). Added `audiobooks.intake` to the host `config.json` (backup `config.json.bak`), then turned dry run off at Thea's request. Thea added the firewall rule "Astrabot watcher intake" (inbound TCP 13385 from 192.168.4.74 only; checked). Console restart: done the same morning (see the 2026-11-21 entry).
- State: merged into `master` and pushed (2026-11-20).

### 2026-11-20 — Claude Code (Opus 5.5), watcher intake (branch `feature/watcher-intake`)

- **Why:** the Ubuntu-server session reported that a request for one book of a multi-book torrent never matched (the pack's name has no book titles), so it stayed `Requested` forever. Thea chose: the server's watcher sends the real titles to the bot, the bot links them to requests and the torrent, Audiobookshelf closes them; one email only (Fulfilled); books nobody requested are ignored; private port plus secret.
- **New `cogs/audiobooks_intake.py`:** `POST /intake/books` and `GET /intake/health` on port 13385 (§7.1). `check_caller` (no proxy headers, allowed IPs, constant-time Bearer secret), `parse_payload`, `plan_links` (unique matches only, resend-safe), `build_intake` (off unless enabled with a secret and allowed IPs).
- `audiobooks_db.py`: `requests.torrentHash` column with a backup-first migration, `link_torrent()`. `audiobooks.py`: `mark_downloading()` (In Progress, no email, embed updated), `admin_fulfilled(allow_requested=)`, intake server started/stopped with the cog. `audiobooks_library.py`: closes `Requested` rows too. `config.example.json`: `audiobooks.intake`. New `docs/WATCHER_INTAKE.md` for the server side.
- Tests: 303 passing (20 new in `tests/test_audiobook_intake.py`, 1 new and 2 updated in `test_audiobook_library.py`). Not tested: the real watcher calling in, the firewall, a live database migration.
- **State:** merged into `master` and pushed (2026-11-20). Not deployed: the intake is off until configured, and the server's watcher does not call it yet.

### 2026-11-20 — Claude Code (Opus 5.5), ignore all of `data/`

- `.gitignore`: `data/portfolio_*` replaced by `data/`, so the whole runtime data folder (tasks state, training labels, overrides, `TODO.md`, portfolio files, test torrents) is ignored, as §0 already said. Before this, everything in `data/` except the portfolio files showed as untracked and could be committed by a stray `git add .`.
- State: merged into `master` and pushed (2026-11-20). No code changed.

### 2026-11-17 — Claude Code (Opus 5.5), full design review

- **Rewrote §0–13 of this file after reading every file in the repo.** New: an agents' read-me-first section with the authorship note (agents wrote most code since 2026-10-29, so treat it as your own), a file-by-file authorship table, a repo map, the startup sequence, a full config and env reference, a data-store table, a section for every cog including music, clip and each legacy cog, and current open items. Removed stale Muse-era notes (the `~/workspace` staging paths, the snapshot-push GitHub flow, the host `bot.py` divergence, the old known-failing tests, which now pass). Section numbers changed: the change log is now §14.
- Added `AGENTS.md` (for non-Claude tools) pointing at this file, updated `CLAUDE.md` to match, and corrected the README's cog list (music and clip are loaded; cogs are chosen in `config.json`).
- Tests: 282 passing. No code changed.
- **Update rule changed (Thea):** this file is now updated after every change, finished or in progress, instead of at the end of each day (§0, `CLAUDE.md`, `AGENTS.md`).

### 2026-11-17 — Claude Code (Sonnet 5.5), YouTube cookies for music/clip

- **`scripts/export_youtube_cookies.py`** copies only the YouTube and Google cookies from a signed-in browser (Firefox by default) into `cookies.txt` (`cookiesFile` in `config.json`), then does a test lookup. Guide: `docs/YOUTUBE_COOKIES.md`. `cookies.txt` is now git-ignored (it was not before). The music cog reads it fresh on every lookup, so no restart is needed after a refresh.
- `cogs/music.py` now falls back to Node when Deno is not installed (this host has Node, no Deno).
- Checked 2026-11-17: normal videos already resolved without cookies from the host's IP; cookies matter for age-restricted videos and bot checks. Not tested: playing audio in a voice channel.

### 2026-11-16 — Claude Code (Sonnet 5.5), cogs chosen by config

- **Loaded cogs now come from `config.json`** (`"cogs"` list) via new `startup_cogs.py`; the hard-coded `startup_extensions` list in `bot.py` is gone. Turning a cog on or off is a config edit, not a commit. New key in `config.example.json`; tests in `tests/test_startup_cogs.py`; full suite 279 passing.
- **Host needs:** add a `"cogs"` list to its `config.json` (without one it gets the repo defaults, which include `clip`, currently off on the host), then restart. After that, the host's local `bot.py` edit can be discarded (`git checkout bot.py`) so the self-updater can pull it.

### 2026-11-14 — Claude Code (Sonnet 5.5), requests site security

- **Admin only from the home network** and **invite code to create an account** on the requests site (see §4, "Public-site security"). New `cogs/audiobooks_access.py` (pure rules), changes in `cogs/audiobooks_web.py`, new keys in `config.example.json`. The invite code is read only from `config.json`; nothing in the repo contains it.
- **Same invite code on the Audiobookshelf signup** in the separate absLogin repo (branch `feature/invite-code`).
- **Tests:** `tests/test_audiobooks_security.py` (19 tests); full suite 271 passing. **Not tested:** behind the real nginx. Check that nginx sends `X-Forwarded-For`, then try the admin page from a phone on mobile data (should be refused) and from home (should work).

### 2026-11-11 — Claude Code (Sonnet 5.5), portfolio redesign

- **Redesigned theruvial.com** so it reads as a portfolio: a hero (monogram, role, location, summary, contact buttons), project cards in a grid with tech chips, dates and link buttons, skills as chips, and a timeline for experience and education. Projects come first on the page whatever order the CV uses. AI-assisted groups and chips are tinted differently from hand-written work so the honesty rules stay visible.
- **New module `cogs/portfolio_render.py`** reads the CV's shape (`##` sections, `###` groups, `**Title** — details` entries) and lays it out; all text still goes through `portfolio_cv.inline` (escape first). If the layout code ever fails, the page falls back to the old plain layout. The cog now calls `render_portfolio`; `render_cv` stays as the fallback.
- **Template rewritten** (`cogs/portfolio_page.html`): sticky blurred nav, animated gradient background, scroll-reveal, mobile and reduced-motion handling, new footer wording. The page works without JavaScript.
- **Tests:** `tests/test_portfolio_render.py` (new) plus the full suite, 252 tests passing. A local preview built from the real CV was checked in the browser pane. **Not tested:** the live site after deploy and phone screens on real devices. The change goes live when the host pulls it and the portfolio cog reloads.

### 2026-11-11 — Claude Code (Opus 5.5), history rewrite

- **Rewrote the whole git history** with `git filter-repo` before making the repo public. Removed from every commit: `config.json`, `console.json`, `trelloConfig.json`, `taskConfig.json`, all `.db`, `.csv`, `.pyc` and notebook files, and `nohup.out`. Scrubbed any leftover copies of the old tokens, webhook URLs and API keys, and set all of Thea's older commits to `Thea Arcadia <theruvial237@gmail.com>`.
- **Every commit ID changed.** Commit IDs in this file and the 2026-11-10 hand-off now point at the new commits. IDs from other repos or local stashes are unchanged. Any old clone must be deleted and cloned fresh; never push from an old clone.
- **The current files are unchanged.** The Discord bot token that was in history must be reset in the Discord Developer Portal; the rewrite hides it but does not revoke it.
- **Thea's local copy now follows the public history** (`master` at `b4a52a1`). Her databases, `config.json`, `console.json`, `logs/` and `data/` are untracked and were not touched. The 10 old worktrees, all old branches, the backup tag and 9 old stashes were deleted (the stashes were lost by mistake and Thea said they were not needed), and the old objects pruned.
- **AstraThought got the same treatment:** its history was also rewritten, the repo made public, and `*.jsonl` gitignored, so training and eval data stay local (with a local backup copy). The model folder `tasks-AstraThought-v2` is gitignored too. The local clone was repointed with a mixed reset so the data files survived; a hard reset would have deleted them. Old history is in the private `AstraThought-old`.
- **New held-out test set** `eval_stress.jsonl` in AstraThought: 100 AI-written rows, all reviewed by Thea. Final scores at the 0.5 line: real #astra-feedback set 98% precision and 92% recall (60 pieces), stress set 94% and 98%.

### 2026-11-10 — Claude Code (Sonnet 5.5), branches `console/watchdog` and `master`

- **Dragonwilds server (host only, not in the repo) and hand-off:** an anonymous SteamCMD copy of the RuneScape: Dragonwilds dedicated server was installed at `C:\Servers\Dragonwilds` with Thea's world and `.ini` copied from the Steam library install; a console service for it exists in the untracked `console.json`. Build choice (newer 26419371 vs old 26161880) is open. Full day summary, machine state and open items: `docs/HANDOFF-2026-11-10.md`.
- **Golurk Console (branch `console/golurk`):** renamed from Astrabot Console; the five built-in windows are grouped under one collapsible "Astrabot" header and each is collapsible; Settings adds removable services (adapted from the Service Console zip: run as program/PowerShell/batch, env, working folder, stop commands, start at login), used for the Dragonwilds server. A run-as-another-Windows-user option was built and then removed the same day (Thea wanted a Steam anonymous login instead, not a Windows guest account). `tests/test_golurk_console.py` added. **Not tested:** the Dragonwilds server itself.
- **Repo cleanup:** `AUDIOBOOKS.md` and `README_tasks.md` moved to `docs/` (links updated); removed the tracked root `__pycache__/`, the empty `nohup.out` and the unused `taskConfig.py` / `taskConfig.json`. Cogs, `bot.py`, `config.py` and `astra_console.py` stay where they are on purpose: moving them changes import paths, the launchers and the self-update watcher. `Saved/.keepfolder.txt` and `startBot.sh` were left alone.

- **Decisions box fixed, watchdog default on (later the same day):** see section 5a. `/todo` (mcdungeons only) serves the live `TODO.md` privately to the requester.

- **Console Watchdog and port clearing:** overnight the console's watcher threads for the classifier and wiki died (logs on the Drive stopped between 00:02 and 01:41; cause not proven), so "Restart Classifier" said "was not found at startup" while the services kept running with nothing watching them. `Supervisor.is_lost()` now reports a started service whose thread is dead, and a **Watchdog** button (off by default, or start with `--watchdog`) checks every 15 seconds after a 2 minute grace period; two bad checks in a row stop everything it can find, free the ports, close the console and open a new one with the watchdog on. Every service start (buttons, crash restarts, first start) first stops anything listening on its port: 13380 bot site, 13381 absLogin, 13382 wiki, 13383 classifier. A bot started with a custom command (the tests) does not clear 13380. The thread dying is still unfixed: a failed log write on the Drive is the leading guess.
- **`cogs.tasks` is now loaded in `bot.py` on master** (it had been an uncommitted line on the host).
- **AstraThought (separate repo, main):** the classifier now trains on `train.jsonl` plus Muse's 1,000 invented rows (`synthetic/synthetic_all.jsonl`): 46 of 50 real #astra-feedback tasks found, 1 false alarm. Requirement statements ("Modules should have 2 to 3 hp") now count as tasks for the regex check. The splitter splits "X and fix Y", also/then, statement pairs and one-line numbered lists. Press Restart Classifier to load the new model and rules. Details are in AstraThought's `README_classifier.md`.

### 2026-11-09 — Claude Code (Sonnet 5.5), branch `docs/wiki-branch-note`

- **Wiki checkout moved to `main`:** Pull + Restart was failing on the wiki step with "no such ref was fetched", because `feature/wiki-mechanics-site` had been merged and deleted on GitHub. `C:\codingShit\Aboard-the-Astra-Wiki` was switched to `main` and fast-forwarded (it had no commits `main` lacked, and `Tools/wiki` was unchanged). The old local branch was kept. If a console pull ever says "no such ref was fetched" for a repo, that repo's branch was deleted upstream: check `git ls-remote --heads origin` and switch to a branch that exists.
- Corrected the wiki repo owner and branch in the wiki backend notes above.

### 2026-11-09 — Claude Code (Opus 5.5), branch `feature/audiobook-titles`

- **Titles and authors:** Audible links are looked up on Audnexus, and requests store `author` next to `bookName`. The migration backs the database up first. `scripts/backfill_audiobook_titles.py` fixes old rows. Emails and embeds say "Title by Author"; the admin request row has an Author box.
- **Fulfil deletes the post:** Request Fulfilled (Discord or dashboard) deletes the Discord message, and restarts no longer re-post Fulfilled requests.
- Merged 2026-11-09. After the restart, run `py -3.14 scriptsackfill_audiobook_titles.py --apply` once to rename the four existing requests.

### 2026-11-09 — Claude Code (Sonnet 5.5), branch `feature/torrent-matching`

- **Transmission matching (off by default):** `cogs/audiobooks_torrents.py` reads torrents from Transmission's RPC (the desktop app on the Ubuntu server, port 9092, basic auth) and marks matching `Requested` audiobook requests In Progress via `admin_fulfill`. `audiobooks.torrents` in `config.json` holds `enabled`, `dry_run` (default true), `url`, `username`, `password`, `interval_seconds`; the credentials stay in the untracked `config.json`. `scripts/check_torrents.py` previews matches read-only.
- **Server notes:** Transmission is not in Docker. A `transmission-daemon` service was also running and held port 9091, so the desktop app's API was moved to 9092 and the daemon was stopped. The app's API only exists while the app is running.

### 2026-11-09 — Claude Code (Sonnet 5.5), branch `fix/review-thread-type`

- **Review threads work again:** `Message.create_thread` takes no `type` option (only `TextChannel.create_thread` does), so every "Needs review" post in #human-intervention was logging `Could not create review thread` and going up without its thread. The `type` argument was removed. The test fake now has the real signature, and a test binds the call to the installed discord.py's signature, so this cannot drift again.

### 2026-11-09 — Claude Code (Sonnet 5.5), branch `feature/personal-task-channels`

- **Personal task channels:** the four channels under Task Tracking were renamed #todo-steve, #todo-justin, #todo-thea and #todo-kathi (ids unchanged). Claiming a task moves its embed to the claimer's channel; Done deletes it there. Mapping: theruvial to thea, egami_rorrim to justin, _metronome to steve, kathi.exe to kathi. Other members (e.g. twocanpeacan, Peachblight) have no channel yet.
- Embeds rebuilt on Claim and In Progress now keep their Source field and footer (they used to lose them).

### 2026-11-09 — Claude Code (Sonnet 5.5), branch `feature/tasks-cleanup-and-markdown`

- **Done deletes the task message:** marking a task done in #todo (button or `/task_done`) deletes its message instead of greying it out. If the delete fails, it falls back to the old greyed embed.
- **Live `data/TODO.md`:** the tasks cog keeps a markdown list of open and in-progress tasks, rewritten on every task change and every 5 minutes, and only when the list changed. The 5-minute sync also deletes #todo messages for tasks done on the wiki.
- State records now remember the message's channel (`channel_id`), so links and deletes work for the rare task that stayed in #human-intervention.

### 2026-11-06 — Claude Code (Opus 5.5), task channel split

- **Changed task channels:** the cog now reads #astra-feedback, sends review items to #human-intervention, and posts tasks to #todo. It no longer reads #general.
- **"Is a task" rulings** now move the item to #todo and keep its source link, instead of editing the review post in place.
- **Docs:** rewrote `README.md`, added a channels section to `README_tasks.md`, and added §5a here.

### 2026-11-05 — Claude Code (Opus 5.5), branch `claude/astrabot-startbot-crash-logs-4b6db3`

- **Fixed missing bot output:** piped Python buffered `print()` in memory. Also fixed the cp1252 emoji crash, UTF-16 `bot.log`, and `NativeCommandError` noise. `cd` now uses the bat's own folder (`C:\Coding\Astrabot` does not exist on the host).
- **Removed** the startup process kill; made startup `git pull`s quiet.
- **Added** the Astrabot Console and `startConsole.bat` (§2), including the wiki backend.
- **Added** INFO logging in `bot.py` and the reload-flag watcher in `cogs/moderation.py`.
- **Replaced** the per-guild command filter with cog-declared scope; `/email_user` is private-guild only (§3). `/reloadcog` no longer copies global commands into the guild.
- **Added this document to the repo** as `DESIGN.md`, with `CLAUDE.md` pointing agents to it.
- **Restored `audiobooks.db`** (3 users, 3 sessions, 4 requests) from stash `7c01756` and stopped tracking both databases (§2).
- **Tested:** unit tests; the launcher and the real console window against fake bot and wiki processes. **Not tested:** live Discord sync, a real cog reload on the host, or the real wiki backend.
