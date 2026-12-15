# Wiki cog

`§` numbers are sections of [DESIGN.md](../../DESIGN.md).

`/wiki` sends `astra-wiki.html`. With `WIKI_API_KEY` set it fetches `/wiki/astra-wiki.html` from the backend (15 s timeout, header `X-Astra-Wiki-Key`); on any failure, or with no key, it sends the local `cogs/wiki.html`, or tells the caller privately that there is none. The file is untracked and git-ignored since 2026-11-30 (the team's game wiki does not belong in the public MIT-licensed repo), so a fresh clone has no fallback and an updated copy is placed by hand. The cog reads it on every call.

Backend (not in this repo): `Tools/wiki/backend/server.py` in `egamI-rorriM/Aboard-the-Astra---Remake` (`main`), host checkout `X:\codingShit\Aboard-the-Astra-Wiki`. Stdlib HTTP server on `127.0.0.1:13382`, no login; API needs the shared key (401 without, 503 if no key is configured); `/health` is public. It must never be exposed publicly (the old api.theruvial.com proxy stays disabled). Boundary from Thea: never change the game itself, only the wiki. Merging to the game repo's `main` is Justin's call.
