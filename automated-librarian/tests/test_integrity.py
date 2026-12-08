"""Final check (integrity.py): Transmission verify, re-download of bad pieces, full decode, then
the result goes to the bot. Fake Transmission and decoder; one real ffmpeg test if ffmpeg exists."""
import concurrent.futures
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import history
import integrity
import intake as intake_mod


class Now:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class FakeTr:
    """status: 0 stopped, 2 checking, 4 downloading, 6 seeding. `after_verify` = leftUntilDone values
    each verify ends with, in order."""
    def __init__(self, after_verify=(0,), status=6, pct=1.0):
        self.t = {"status": status, "percentDone": pct, "leftUntilDone": 0, "downloadDir": "/lib/A/B",
                  "files": [{"name": "Book.m4b"}, {"name": "cover.jpg"}], "error": 0, "errorString": ""}
        self.after = list(after_verify)
        self.calls, self.gone = [], False

    def call(self, method, **kw):
        self.calls.append(method)
        if method == "torrent-get":
            return {"torrents": [] if self.gone else [dict(self.t)]}
        if method == "torrent-verify":
            self.t["status"] = 2
        if method == "torrent-start":
            self.t["status"] = 4
        return {}

    def end_verify(self):
        left = self.after.pop(0) if self.after else 0
        self.t.update(leftUntilDone=left, percentDone=1.0 if not left else 0.9,
                      status=6 if not left else 4)

    def finish_download(self):
        self.t.update(leftUntilDone=0, percentDone=1.0, status=6)


class Sync(concurrent.futures.Executor):
    def submit(self, fn, *a, **kw):
        f = concurrent.futures.Future()
        f.set_result(fn(*a, **kw))
        return f


class RecIntake:
    def __init__(self): self.checks = []
    def send_check(self, h, name, ok, problems): self.checks.append((h, ok, list(problems)))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        history.configure(Path(self.tmp.name) / "recent.json")
        self.now, self.intake = Now(), RecIntake()

    def tearDown(self):
        self.tmp.cleanup()

    def checker(self, tr, decoder=lambda p: (0, []), busy=lambda h: False):
        c = integrity.Checker(tr, self.intake, state=Path(self.tmp.name) / "integrity.json", busy=busy,
                              decoder=decoder, executor=Sync(), now=self.now)
        c.track("h1", "Book")
        return c

    def step(self, c, n=1):
        for _ in range(n):
            self.now.t += 60
            c.tick()


class Flow(Base):
    def test_clean_book_passes_and_tells_the_bot(self):
        tr = FakeTr()
        decoded = []
        c = self.checker(tr, decoder=lambda p: decoded.append(p.name) or (0, []))
        self.step(c)                                   # starts the verify
        self.assertIn("torrent-verify", tr.calls)
        self.step(c)                                   # still checking
        tr.end_verify(); self.step(c)                  # verify clean -> decode
        self.step(c)                                   # decode result
        self.assertEqual(decoded, ["Book.m4b"])        # audio only, not the cover
        self.assertEqual(self.intake.checks, [("h1", True, [])])
        self.assertEqual(c.jobs, {})

    def test_a_verify_that_has_not_started_yet_is_not_taken_as_clean(self):
        class Slow(FakeTr):
            def call(self, method, **kw):
                r = super().call(method, **kw)
                if method == "torrent-verify":
                    self.t["status"] = 6               # Transmission has not switched yet
                return r
        tr = Slow()
        c = self.checker(tr)
        self.step(c)                                   # asks for the verify
        self.now.t += 5; c.tick()                      # still looks "complete": must not decode yet
        self.assertEqual(c.jobs["h1"]["stage"], "verify")
        tr.t["status"] = 2; self.now.t += 5; c.tick()  # now checking
        tr.end_verify(); self.now.t += 5; c.tick()     # finished: decode
        self.assertEqual(c.jobs["h1"]["stage"], "decode")

    def test_a_verify_never_seen_running_proceeds_after_the_grace_time(self):
        class Instant(FakeTr):
            def call(self, method, **kw):
                r = super().call(method, **kw)
                if method == "torrent-verify":
                    self.t["status"] = 6               # tiny torrent: checked between two looks
                return r
        tr = Instant()
        c = self.checker(tr)
        self.step(c)
        self.now.t += integrity.VERIFY_START_SECS + 1; c.tick()
        self.assertEqual(c.jobs["h1"]["stage"], "decode")

    def test_waits_for_download_and_for_the_tag_check(self):
        tr = FakeTr(status=4, pct=0.5)
        busy = {"h1"}
        c = self.checker(tr, busy=lambda h: h in busy)
        self.step(c, 3)
        self.assertNotIn("torrent-verify", tr.calls)
        tr.finish_download(); self.step(c)
        self.assertNotIn("torrent-verify", tr.calls)   # the tag check / move still owns it
        busy.clear(); self.step(c)
        self.assertIn("torrent-verify", tr.calls)

    def test_bad_pieces_are_redownloaded_then_checked_again(self):
        tr = FakeTr(after_verify=(110_000_000, 0))
        c = self.checker(tr)
        self.step(c); tr.end_verify(); self.step(c)    # first verify finds 110 MB bad
        self.assertEqual(c.jobs["h1"]["stage"], "wait")
        self.step(c)                                   # Transmission is downloading: wait
        self.assertEqual(tr.calls.count("torrent-verify"), 1)
        tr.finish_download(); self.step(c)             # second verify
        self.assertEqual(tr.calls.count("torrent-verify"), 2)
        tr.end_verify(); self.step(c); self.step(c)
        self.assertEqual(self.intake.checks, [("h1", True, [])])

    def test_stopped_torrent_is_started_to_fetch_bad_pieces(self):
        tr = FakeTr(after_verify=(1_000_000, 0))
        c = self.checker(tr)
        self.step(c); tr.end_verify(); self.step(c)
        tr.t["status"] = 0                             # it was paused before the check
        self.step(c)
        self.assertIn("torrent-start", tr.calls)

    def test_gives_up_after_max_verifies(self):
        tr = FakeTr(after_verify=(5_000_000,) * 5)
        c = self.checker(tr)
        for _ in range(integrity.MAX_VERIFIES):
            self.step(c); tr.end_verify(); self.step(c); tr.finish_download()
        self.assertEqual(len(self.intake.checks), 1)
        h, ok, problems = self.intake.checks[0]
        self.assertFalse(ok)
        self.assertIn("still 5.0 MB bad", problems[0])

    def test_decode_errors_after_clean_verify_fail_the_check(self):
        tr = FakeTr()
        c = self.checker(tr, decoder=lambda p: (26992, ["[aac] channel element 0.0 duplicate"]))
        self.step(c); tr.end_verify(); self.step(c); self.step(c)
        h, ok, problems = self.intake.checks[0]
        self.assertFalse(ok)
        self.assertIn("Book.m4b: 26992 decode errors", problems[0])

    def test_a_few_stray_errors_are_tolerated(self):
        tr = FakeTr()
        c = self.checker(tr, decoder=lambda p: (integrity.ERROR_LINES_OK, ["odd last frame"]))
        self.step(c); tr.end_verify(); self.step(c); self.step(c)
        self.assertEqual(self.intake.checks, [("h1", True, [])])

    def test_removed_torrent_is_dropped_without_telling_the_bot(self):
        tr = FakeTr(); tr.gone = True
        c = self.checker(tr)
        self.step(c)
        self.assertEqual(c.jobs, {})
        self.assertEqual(self.intake.checks, [])

    def test_restart_mid_decode_decodes_again(self):
        tr = FakeTr()
        c = self.checker(tr)
        self.step(c); tr.end_verify(); self.step(c)
        self.assertEqual(c.jobs["h1"]["stage"], "decode")
        again = integrity.Checker(tr, self.intake, state=c.state, decoder=lambda p: (0, []),
                                  executor=Sync(), now=self.now)
        self.step(again); self.step(again)
        self.assertEqual(self.intake.checks, [("h1", True, [])])

    def test_repeated_rpc_errors_end_in_a_failure_report(self):
        class Down(FakeTr):
            def call(self, method, **kw):
                raise urllib.error.URLError("refused")
        c = self.checker(Down())
        self.step(c, integrity.MAX_ERRORS)
        self.assertEqual(len(self.intake.checks), 1)
        self.assertFalse(self.intake.checks[0][1])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class RealDecode(unittest.TestCase):
    def test_clean_file_has_no_errors_and_damaged_file_does(self):
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "good.m4a"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
                            "-c:a", "aac", "-b:a", "64k", str(good)], check=True)
            self.assertEqual(integrity.decode_errors(good)[0], 0)
            bad = Path(d) / "bad.m4a"
            data = bytearray(good.read_bytes())
            for off in range(len(data) // 4, len(data) * 3 // 4, 4096):   # scribble over the audio
                data[off:off + 512] = bytes((i * 37) & 0xFF for i in range(512))
            bad.write_bytes(bytes(data))
            self.assertGreater(integrity.decode_errors(bad)[0], 0)


class FakeBot:
    def __init__(self, missing=()):
        self.calls, self.missing, self.down = [], set(missing), False

    def __call__(self, method, path, body=None):
        if self.down:
            raise urllib.error.URLError("down")
        if path in self.missing:
            raise urllib.error.HTTPError(path, 404, "Not Found", {}, None)
        self.calls.append((path, body))
        return {"books": [], "requests": [1]} if path.endswith("checked") else {"books": []}


class IntakeQueue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.q = intake_mod.Intake("http://bot", "s", state=Path(self.tmp.name) / "intake.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_books_call_promises_a_check_and_check_call_carries_the_result(self):
        bot = FakeBot(); self.q._call = bot
        self.q.send("h1", "Book", [{"title": "T", "author": "A"}], check=True)
        self.q.send_check("h1", "Book", False, ["Book.m4b: 9 decode errors"])
        self.assertEqual(bot.calls[0], ("/intake/books", {"torrent": {"hash": "h1", "name": "Book"},
                                                          "books": [{"title": "T", "author": "A"}], "check": True}))
        self.assertEqual(bot.calls[1], ("/intake/checked", {"torrent": {"hash": "h1", "name": "Book"},
                                                            "ok": False, "problems": ["Book.m4b: 9 decode errors"]}))

    def test_without_check_the_books_call_is_unchanged(self):
        bot = FakeBot(); self.q._call = bot
        self.q.send("h1", "Book", [{"title": "T"}])
        self.assertNotIn("check", bot.calls[0][1])

    def test_check_result_waits_until_the_bot_has_the_books(self):
        bot = FakeBot(); bot.down = True; self.q._call = bot
        self.q.send("h1", "Book", [{"title": "T"}], check=True)
        bot.down = False
        self.q.send_check("h1", "Book", True)          # books still queued (retry not due yet)
        self.assertEqual(bot.calls, [])
        for item in self.q.queue:
            item["next"] = 0
        self.q.tick()                                  # books first, then the check in the same pass
        self.assertEqual([p for p, _ in bot.calls], ["/intake/books", "/intake/checked"])
        self.assertEqual(self.q.queue, [])

    def test_old_bot_without_the_endpoint_drops_the_check(self):
        bot = FakeBot(missing={"/intake/checked"}); self.q._call = bot
        self.q.send_check("h1", "Book", True)
        self.assertEqual(self.q.queue, [])

    def test_check_result_keeps_retrying_far_longer_than_books(self):
        bot = FakeBot(); bot.down = True; self.q._call = bot
        self.q.send_check("h1", "Book", True)
        for _ in range(intake_mod.MAX_TRIES + 5):
            self.q.queue[0]["next"] = 0
            self.q.tick()
        self.assertEqual(len(self.q.queue), 1)


if __name__ == "__main__":
    unittest.main()
