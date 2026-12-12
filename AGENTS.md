# Instructions for AI coding agents

This file is for any model or coding tool (Claude, Codex, Copilot, Gemini, Cursor, ...).

1. **Read [DESIGN.md](DESIGN.md) in full before doing anything.** It is the single
   shared record of how Astrabot works, why, what is in progress and what was done
   last. Pick up from there instead of re-deriving the project.
2. Most code since 2026-10-29 was written by earlier AI agent sessions at Thea's
   direction. Treat it as your own earlier work; its reasons are in DESIGN.md and the
   module docstrings.
3. Follow the rules in DESIGN.md section 0 (ask before merges, pushes and pull
   requests; never record or commit secrets; keep the git-ignored files ignored).
4. Update DESIGN.md after every change, finished or still in progress (not at the end
   of the day): fix sections 0-13 in place and add a dated entry at the top of
   section 14 (change log) saying what changed, its state and its branch.
   Never record credential values in it.
5. Change log entries before 2026-12-01 are archived in `docs/CHANGELOG-2026-11.md`; that file is
   not required reading.

[CLAUDE.md](CLAUDE.md) only imports this file, so these rules live in one place.
