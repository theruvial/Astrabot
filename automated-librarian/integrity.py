"""Final check of every torrent the librarian adds, before the bot may call a request finished.

Why (Thea, 2026-12-08): five books in the library played with skips. Each verified fine when it
finished downloading, but parts of the file on the NAS no longer matched the torrent (16 KiB
blocks, the size BitTorrent writes in), most likely writes lost on the `soft` CIFS mount. So once
a torrent is complete and any tag-check move is over, this:

  1. has TRANSMISSION re-check the data on disk (torrent-verify). Pieces that fail are downloaded
     again by Transmission itself (private tracker: never touch the files by hand), and the check
     starts over when that finishes, up to MAX_VERIFIES times;
  2. decodes every audio file with ffmpeg (`-f null`, audio only) and counts error lines;
  3. tells the bot the result (intake `POST /intake/checked`). Requests linked to this torrent
     stay In Progress until the bot hears "ok" (see docs/LIBRARIAN_INTAKE.md).

A decode that still fails after a clean verify means the torrent's own data is bad: that is
reported as a failure, and nothing is moved or deleted.

Decoding a 10-hour book over the NAS takes 1-3 minutes, so it runs on one worker thread and the
main loop only polls it.
"""
import concurrent.futures
import json
import logging
import subprocess
import time
import urllib.error
from pathlib import Path

import history
import tags as tagmod

log = logging.getLogger("automated-librarian.integrity")
STATE = Path.home() / ".local/state/automated-librarian/integrity.json"
POLL_SECS = 15
MAX_VERIFIES = 3          # verify -> re-download -> verify ... then give up and report
MAX_ERRORS = 30           # consecutive RPC/OS errors before giving up on a torrent
DECODE_TIMEOUT = 2 * 3600
# A healthy file decodes with no error lines at all. A few stray lines (one odd frame at the very
# end) are tolerated so a book is not held for nothing; the bad book that prompted this had 26,992.
ERROR_LINES_OK = 10
CHECKING = (1, 2)         # Transmission status: queued to check, checking
# After torrent-verify, the next look may come before Transmission has switched to "checking"; the
# old "complete" state must not be read as a clean verify. Wait to see it checking, at most this long
# (a tiny torrent can finish checking between two looks).
VERIFY_START_SECS = 60
DOWNLOADING = (3, 4)


def decode_errors(path: Path, timeout=DECODE_TIMEOUT) -> tuple:
    """(error line count, first few lines) from a full ffmpeg decode of the audio in `path`."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace", timeout=timeout)
    lines = [l for l in p.stderr.splitlines() if l.strip()]
    if p.returncode != 0 and not lines:
        lines = [f"ffmpeg exited with code {p.returncode}"]
    return len(lines), lines[:3]


class Checker:
    def __init__(self, tr, intake=None, state=STATE, busy=lambda h: False, decoder=decode_errors,
                 executor=None, now=time.time):
        """busy(hash) -> True while another step (the tag check / move) still owns this torrent."""
        self.tr, self.intake, self.state, self.busy = tr, intake, Path(state), busy
        self.decoder, self.now = decoder, now
        self.pool = executor or concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.running = {}                  # hash -> Future of the decode (not persisted)
        self.jobs = self._load()

    # -- persistence ------------------------------------------------------
    def _load(self):
        try:
            return json.loads(self.state.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self):
        try:
            self.state.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.jobs, indent=1))
            tmp.replace(self.state)
        except OSError as e:
            log.warning("could not save state: %s", e)

    # -- API --------------------------------------------------------------
    def track(self, infohash, name):
        self.jobs[infohash] = {"hash": infohash, "name": name, "stage": "wait", "verifies": 0,
                               "errs": 0, "next": 0}
        self._save()

    def tick(self):
        changed = False
        for h in list(self.jobs):
            j = self.jobs[h]
            if self.now() < j.get("next", 0):
                continue
            history.focus(h)
            before = dict(j)
            try:
                verdict = self._advance(h, j)
                j["errs"] = 0
            except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
                j["errs"] = j.get("errs", 0) + 1
                j["next"] = self.now() + 30
                if j["errs"] < MAX_ERRORS:
                    log.warning("%s: %s (will retry the final check)", j["name"], e)
                    changed = True
                    continue
                verdict = self._finish(h, j, False, [f"gave up after repeated errors: {e}"])
            except Exception as e:
                log.error("%s: unexpected error in the final check: %s", j["name"], e)
                verdict = self._finish(h, j, False, [f"unexpected error: {e}"])
            if verdict == "done":
                del self.jobs[h]
                self.running.pop(h, None)
            if verdict == "done" or j != before:
                changed = True
        if changed:
            self._save()

    # -- the work ---------------------------------------------------------
    def _torrent(self, h):
        got = self.tr.call("torrent-get", ids=[h], fields=["status", "percentDone", "leftUntilDone",
                                                          "downloadDir", "files", "error", "errorString"])
        return got["torrents"][0] if got["torrents"] else None

    def _advance(self, h, j):
        t = self._torrent(h)
        if t is None:
            log.warning("%s is no longer in Transmission; final check skipped", j["name"])
            return self._finish(h, j, False, ["torrent removed from Transmission before the check"], tell=False)
        stage = j["stage"]
        if stage == "wait":                                  # download, then any tag-check move
            if t["percentDone"] < 1 and t["status"] == 0 and j["verifies"]:
                self.tr.call("torrent-start", ids=[h])       # stopped torrent: let it fetch the bad pieces
                log.info("%s: started it so Transmission can fetch the pieces that failed", j["name"])
            if t["percentDone"] < 1 or t["status"] in CHECKING + DOWNLOADING or self.busy(h):
                j["next"] = self.now() + POLL_SECS
                return "keep"
            return self._start_verify(h, j)
        if stage == "verify":
            if t["status"] in CHECKING:
                j["seen_check"] = True
                j["next"] = self.now() + POLL_SECS / 3
                return "keep"
            if not j.get("seen_check") and self.now() - j.get("verify_at", 0) < VERIFY_START_SECS:
                j["next"] = self.now() + POLL_SECS / 3
                return "keep"
            if t["leftUntilDone"] > 0 or t["percentDone"] < 1:
                bad = t["leftUntilDone"] / 1e6
                history.record(h, j["name"], "integrity", f"Transmission found {bad:.1f} MB that did not match the "
                               "torrent; it is downloading those pieces again", verify=j["verifies"])
                log.warning("%s: %.1f MB on disk did not match the torrent; Transmission is re-downloading it",
                            j["name"], bad)
                if j["verifies"] >= MAX_VERIFIES:
                    return self._finish(h, j, False, [f"still {bad:.1f} MB bad after {j['verifies']} checks"])
                j["stage"], j["next"] = "wait", self.now() + POLL_SECS
                return "keep"
            if t.get("error"):
                return self._finish(h, j, False, [f"Transmission error: {t.get('errorString', '')}"])
            return self._start_decode(h, j, t)
        if stage == "decode":
            fut = self.running.get(h)
            if fut is None:                                  # restarted mid-decode: run it again
                return self._start_decode(h, j, t)
            if not fut.done():
                j["next"] = self.now() + POLL_SECS
                return "keep"
            results = fut.result()                           # [(file, errors, sample)]
            bad = [(f, n, s) for f, n, s in results if n > ERROR_LINES_OK]
            history.record(h, j["name"], "integrity", "decode " + ("FAILED" if bad else "clean"),
                           files=len(results), errors={f: n for f, n, _ in results if n})
            if bad:
                problems = [f"{f}: {n} decode errors ({'; '.join(s)[:200]})" for f, n, s in bad[:10]]
                log.error("%s: the data matches the torrent but %d file(s) do not decode cleanly, so the "
                          "torrent itself is bad: %s", j["name"], len(bad), "; ".join(problems))
                return self._finish(h, j, False, problems)
            return self._finish(h, j, True, [])
        return self._finish(h, j, False, [f"unknown stage {stage!r}"])

    def _start_verify(self, h, j):
        self.tr.call("torrent-verify", ids=[h])
        j["verifies"] += 1
        j["stage"], j["next"], j["verify_at"], j["seen_check"] = "verify", self.now() + 3, self.now(), False
        log.info("%s: final check %d: Transmission is re-reading the data on disk", j["name"], j["verifies"])
        return "keep"

    def _start_decode(self, h, j, t):
        base = Path(t["downloadDir"])
        files = sorted(f["name"] for f in t["files"] if f["name"].lower().endswith(tagmod.AUDIO_EXT))
        if not files:
            return self._finish(h, j, True, [], note="no audio files to decode")
        self.running[h] = self.pool.submit(lambda: [(f, *self.decoder(base / f)) for f in files])
        j["stage"], j["next"] = "decode", self.now() + POLL_SECS
        log.info("%s: data matches the torrent; decoding %d audio file(s)", j["name"], len(files))
        return "keep"

    def _finish(self, h, j, ok, problems, tell=True, note=""):
        if ok:
            log.info("%s: final check passed%s", j["name"], f" ({note})" if note else "")
        history.record(h, j["name"], "integrity", ("passed" + (f" ({note})" if note else "")) if ok
                       else "FAILED: " + "; ".join(problems)[:400])
        if tell and self.intake:
            self.intake.send_check(h, j["name"], ok, problems)
        return "done"
