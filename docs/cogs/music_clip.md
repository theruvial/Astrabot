# Music and clip cogs

`§` numbers are sections of [DESIGN.md](../../DESIGN.md).

## Music (`cogs/music.py`)

- `/play query [provider]`: URL or search. Providers: YouTube (default), YouTube Music, SoundCloud, Spotify. Search falls back across YouTube → YT Music → SoundCloud, trying up to 5 results each until one has a playable stream. Spotify track/album/playlist links are read with `spotipy` (needs `spotifyClientId/Secret`) and each track is searched on YouTube. Playlist links ask the requester (buttons) whether to queue the first video or the whole list.
- Per-guild queue of `Track`s; `/skip`, `/queue`, `/nowplaying`, `/volume` (0–200%), `/pause`, `/resume`, `/stop`, `/leave`. Playback is `FFmpegPCMAudio` with reconnect options.
- `TaskProgress` logs each command's stages with timings (`#N /play ...`).
- yt-dlp helpers shared with clip: `ytdl_extract_sync` tries without cookies first, then with `cookies.txt` if present. `get_js_runtimes()` uses Deno (on PATH, else the `deno` pip package), else Node. FFmpeg from PATH or `imageio_ffmpeg`. On the host (2026-11-29) neither FFmpeg nor Deno is on PATH, so both come from pip packages; Node is also installed.
- **YouTube cookies:** `scripts/export_youtube_cookies.py` copies only youtube.com/google.com cookies from a signed-in browser (Firefox by default) to `cookiesFile`, refusing if no login cookie is present, then does a test lookup. The file is read fresh on each lookup, so refreshing it needs no restart. Guide: `docs/YOUTUBE_COOKIES.md`. On 2026-11-17 ordinary videos resolved without cookies from the host IP; cookies matter for age-restricted videos and bot checks.
- Not yet tested end to end in a voice channel after the 2026-11-17 changes.

## Clip (`cogs/clip.py`)

- `/clip url start end`: streams that section into your voice channel. `/sclip url start end name`: cuts it with FFmpeg to `Saved/<name>.mp3` and posts it to `savedClipsChannel` (or a channel named `saved-clips`). `/cplay name` (autocomplete) plays a saved clip.
- Timestamps accept `83`, `83.5`, `1:23`, `1:02:03`; max length `maxClipSeconds` (300). Names `[A-Za-z0-9_-]{1,64}`.
- Uses music.py's resolver, so the same cookies and JS runtime apply. Works with or without the Music cog loaded (`bot.get_cog("Music") or Music(bot)`).
