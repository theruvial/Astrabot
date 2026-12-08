"""Tell Astrabot which books a torrent contains (contract: Astrabot docs/LIBRARIAN_INTAKE.md).

Best-effort: a down bot never blocks a download. Unsent calls are kept in a state file and retried.
Two calls: `POST /intake/books` when a torrent is added (with "check": true, a promise that a final
check result will follow) and `POST /intake/checked` once integrity.py has decoded it.
Enabled only when INTAKE_URL and INTAKE_SECRET are both set. The secret is never logged.
"""
import json
import logging
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

log = logging.getLogger("automated-librarian.intake")
STATE = Path.home() / ".local/state/automated-librarian/intake.json"
MAX_BOOKS, MAX_TRIES, RETRY_SECS = 200, 20, 60
# The bot holds a request at In Progress until it hears the check result, so that call keeps
# trying much longer (3 days at one try a minute) than the best-effort books call.
MAX_TRIES_CHECK = 3 * 24 * 60


class Intake:
    def __init__(self, url: str, secret: str, state: Path = STATE, timeout: float = 10.0):
        self.url, self.secret, self.state, self.timeout = url.rstrip("/"), secret, state, timeout
        self.queue = self._load()

    def _load(self):
        try:
            return json.loads(self.state.read_text())
        except (OSError, ValueError):
            return []

    def _save(self):
        try:
            self.state.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.queue, indent=1))
            tmp.replace(self.state)
        except OSError as e:
            log.warning("could not save state: %s", e)

    def _call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data, {
            "Authorization": "Bearer " + self.secret, "Content-Type": "application/json",
            "User-Agent": "automated-librarian/0.1"}, method=method)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read() or b"{}")

    def health(self):
        return self._call("GET", "/intake/health")

    def send(self, infohash: str, name: str, books: list, check: bool = False):
        """books: [{"title", "author", "series"?}]. Queued first, so a crash cannot lose it.
        check: a final check result (send_check) will follow for this torrent."""
        books = [{k: v for k, v in b.items() if v} for b in books if b.get("title")][:MAX_BOOKS]
        if not books:
            return
        item = {"kind": "books", "hash": infohash, "name": name, "books": books, "tries": 0, "next": 0}
        if check:
            item["check"] = True
        self.queue.append(item)
        self._save()
        self.tick()

    def send_check(self, infohash: str, name: str, ok: bool, problems=()):
        """The final check's result for a torrent announced with check=True."""
        self.queue.append({"kind": "checked", "hash": infohash, "name": name, "ok": bool(ok),
                           "problems": [str(p)[:300] for p in problems][:20], "tries": 0, "next": 0})
        self._save()
        self.tick()

    @staticmethod
    def _request(item):
        torrent = {"hash": item["hash"], "name": item["name"]}
        if item.get("kind") == "checked":
            return "/intake/checked", {"torrent": torrent, "ok": item["ok"], "problems": item["problems"]}
        body = {"torrent": torrent, "books": item["books"]}
        if item.get("check"):
            body["check"] = True
        return "/intake/books", body

    def tick(self):
        changed = False
        for item in list(self.queue):
            if time.time() < item["next"]:
                continue
            if item.get("kind") == "checked" and any(
                    q.get("kind", "books") == "books" and q["hash"] == item["hash"] for q in self.queue):
                continue                          # the bot must hear about the books first
            path, body = self._request(item)
            try:
                res = self._call("POST", path, body)
            except urllib.error.HTTPError as e:
                if e.code == 404 and item.get("kind") == "checked":
                    log.warning("%s: this bot has no /intake/checked yet; dropping the check result",
                                item["name"])
                    self.queue.remove(item)
                    changed = True
                    continue
                if e.code in (400, 403):          # retrying cannot fix these
                    log.error("%s: bot refused the call (HTTP %d); dropping", item["name"], e.code)
                    self.queue.remove(item)
                    changed = True
                    continue
                self._failed(item, f"HTTP {e.code}")
                changed = True
                continue
            except (urllib.error.URLError, ConnectionError, TimeoutError, OSError, ValueError) as e:
                self._failed(item, str(e))
                changed = True
                continue
            if item.get("kind") == "checked":
                log.info("%s: told Astrabot the final check %s%s -> requests %s", item["name"],
                         "passed" if item["ok"] else "FAILED", " [bot dry run]" if res.get("dryRun") else "",
                         res.get("requests", []))
                self.queue.remove(item)
                changed = True
                continue
            summary = {}
            for b in res.get("books", []):
                summary[b.get("status", "?")] = summary.get(b.get("status", "?"), 0) + 1
            log.info("%s: told Astrabot about %d book(s)%s -> %s", item["name"], len(item["books"]),
                     " [bot dry run]" if res.get("dryRun") else "", summary or "no reply detail")
            self.queue.remove(item)
            changed = True
        if changed:
            self._save()

    def _failed(self, item, why):
        item["tries"] += 1
        if item["tries"] >= (MAX_TRIES_CHECK if item.get("kind") == "checked" else MAX_TRIES):
            log.warning("%s: giving up telling Astrabot (%s)", item["name"], why)
            self.queue.remove(item)
        else:
            item["next"] = time.time() + RETRY_SECS
            log.warning("%s: Astrabot unreachable (%s); will retry", item["name"], why)


def from_env():
    url = os.environ.get("INTAKE_URL", "").strip()
    secret = os.environ.get("INTAKE_SECRET", "").strip()
    return Intake(url, secret) if url and secret else None
