# Instructions for AI coding agents

These rules are for every model and coding tool (Claude, Codex, Copilot, Gemini, GolurkChat, ...),
and for every agent or session one of them starts. [CLAUDE.md](CLAUDE.md) imports this file.

## Branches

1. **One change, one branch, in its own worktree**, started from an up-to-date `master`:
   `git worktree add -b feature/x .claude/worktrees/x master`
2. **Name it `<type>/<short-topic>`**, lower case with hyphens. The type is one of `feature`,
   `fix`, `docs`, `chore`, `refactor`, `test`, `perf` (`job/` is only for GolurkChat's own coding
   jobs). Never use a tool's default such as `claude/...` or `codex/...`. If your tool already
   gave you one, rename it before the first commit: `git branch -m fix/login-timeout`.
3. **Ask Thea before every merge, push and pull request**, and before anything that could damage
   `master`, the live databases or host config. A yes covers that one action, not later ones. For everything else, keep
   working without asking at each step, and mention any change Thea would want to know about.
4. **After a yes to merge:** fast-forward only (`git merge --ff-only`), and push only if the yes covered it.
   If it goes through a pull request, Thea merges it. Then delete the branch (here and on GitHub) and its worktree.
5. **In a cloud container**, unpushed work is lost when the container ends. Ask to push before
   you finish.

Git hooks in `.githooks/` refuse commits and pushes to `master`, other branch names, and
git-ignored files. Turn them on once per clone: `git config core.hooksPath .githooks` (Claude Code
does it at session start). Never use `--no-verify`. When Thea has approved an action the hooks
refuse, run only that command with `git -c rules.approved=true ...`.

**If you start a subagent or another session**, tell it to read this file first. Some agent types
do not load it by themselves.

## Always

- **Never record, repeat or commit credentials** (bot token, API keys, SMTP password,
  invite code, cookies). Their names and where they live are
  fine; values never. Tests use made-up values only.
- **This repo is public.** Security gaps, secret locations and network details do not go in it;
  tell Thea instead.
- **Never commit** `config.json`, `console.json`, `cookies.txt`, `*.db`, `logs/` or `data/`.
- **Python on the host is `py -3.14`.** Plain `python` there is a different install without
  discord.py. Never suggest `pip install` into the wrong one.
- **Line endings:** Git stores LF and checks out CRLF on Windows. Keep what a file already has
  (`.githooks/` is always LF), and never commit a change that is only line endings.
- **Thea's preferences:** military time in replies; shell instructions as copyable code blocks
  (PowerShell); UIs dark by default; plain, direct wording.
- Most code since 2026-10-29 was written by earlier AI agent sessions at Thea's direction. Treat it
  as your own earlier work: the reasons are in the docs below and the module docstrings. Don't
  describe it to Thea as someone else's code.

## What to read

Read [DESIGN.md](DESIGN.md) first: it is short, and says how the bot fits together. Then read only
the docs for what you are changing:

| You are changing | Read |
|---|---|
| A cog | Its file in [docs/cogs/](docs/cogs/) (the list is in DESIGN.md §7) |
| The Golurk Console or deployment | [docs/CONSOLE_INTERNALS.md](docs/CONSOLE_INTERNALS.md), and [docs/CONSOLE.md](docs/CONSOLE.md) for how it is used |
| The phone feed | [docs/CONSOLE_REMOTE.md](docs/CONSOLE_REMOTE.md); Golurk-Agent-Mobile's `PROTOCOL.md` must match |
| The Automated Librarian or its intake | [automated-librarian/README.md](automated-librarian/README.md), [docs/LIBRARIAN_INTAKE.md](docs/LIBRARIAN_INTAKE.md) |
| Tests | DESIGN.md §11 |

## Keeping the docs right

- If your change makes a doc wrong, fix that doc on the same branch. Add to it only what the code
  can't show: a decision and its reason, a host fact, a trap.
- There is no hand-written change log any more. The commit message says what changed, why, what
  was tested and what was not; Git says which branch it is on and whether it is merged.
- Work you leave unfinished: commit it on its branch, with what is left in the commit message. Add
  it to DESIGN.md §13 only if Thea has something to decide.
- Older history is in `docs/CHANGELOG-*.md`. Search it when you need the reason behind something;
  it is not required reading.
