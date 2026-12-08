"""The requests site shows the librarian's final check on a held request
(2026-12-08): "pending" while the files are checked, "failed" when the check
failed, nothing once it passed or the request is closed.

The test client connects from 127.0.0.1; visitors are simulated with the proxy
header a real nginx adds, as in test_audiobooks_security.py.
"""

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiohttp.test_utils import TestClient, TestServer

from cogs.audiobooks_db import AudiobooksDB
from cogs.audiobooks_web import COOKIE, AudiobooksWeb, public_check

ADMIN = "admin@example.com"
USER = "reader@example.com"
HOME = "192.168.4.20"
OUTSIDE = "203.0.113.9"
HASH = "abc123def456"


class PublicCheckTests(unittest.TestCase):
    def test_only_open_held_requests_show_a_check(self):
        cases = [
            ("In Progress", "pending", "pending"),
            ("In Progress", "failed", "failed"),
            ("In Progress", "ok", None),
            ("In Progress", None, None),
            ("Fulfilled", "failed", None),
            ("Requested", "pending", None),
        ]
        for status, check, shown in cases:
            self.assertEqual(public_check({"status": status, "torrentCheck": check}), shown,
                             (status, check))


class WebCheckTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        db = AudiobooksDB(os.path.join(self.tmp.name, "a.db"))
        self.addCleanup(db.close)
        self.cog = SimpleNamespace(
            db=db, config={"trusted_proxies": ["127.0.0.1"], "admin_networks": ["192.168.4.0/24"]},
            is_dashboard_admin=lambda email: bool(email) and email.lower() == ADMIN)
        self.client = TestClient(TestServer(AudiobooksWeb(self.cog).build_app()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        db.get_or_create_user(USER, "Reader")
        db.get_or_create_user(ADMIN, "Admin")
        self.row = db.create_requests(USER, [
            {"bookName": "We Are Legion", "author": "Dennis E. Taylor", "linkToBook": "https://x"}])[0]

    async def cookies(self, email, ip):
        r = await self.client.post("/api/login", json={"email": email}, headers={"X-Forwarded-For": ip})
        self.assertEqual(r.status, 200)
        return {COOKIE: r.cookies[COOKIE].value}

    async def listed(self, path, email, ip):
        r = await self.client.get(path, cookies=await self.cookies(email, ip),
                                  headers={"X-Forwarded-For": ip})
        self.assertEqual(r.status, 200)
        return {x["id"]: x for x in (await r.json())["requests"]}[self.row["id"]]

    async def test_requester_sees_checking_then_failed_then_nothing(self):
        db = self.cog.db
        self.assertIsNone((await self.listed("/api/requests", USER, OUTSIDE))["check"])
        db.link_torrent(self.row["id"], HASH, check=True)
        self.assertEqual((await self.listed("/api/requests", USER, OUTSIDE))["check"], "pending")
        db.set_torrent_check(HASH, False)
        self.assertEqual((await self.listed("/api/requests", USER, OUTSIDE))["check"], "failed")
        db.set_torrent_check(HASH, True)
        self.assertIsNone((await self.listed("/api/requests", USER, OUTSIDE))["check"])

    async def test_admin_dashboard_lists_the_check(self):
        self.cog.db.link_torrent(self.row["id"], HASH, check=True)
        self.cog.db.set_torrent_check(HASH, False)
        self.assertEqual((await self.listed("/api/admin/requests", ADMIN, HOME))["check"], "failed")

    async def test_pages_carry_the_check_labels(self):
        user_page = await self.client.get("/requests", cookies=await self.cookies(USER, OUTSIDE),
                                          headers={"X-Forwarded-For": OUTSIDE})
        text = await user_page.text()
        self.assertIn("checking files", text)
        admin_page = await self.client.get("/admin/requests", cookies=await self.cookies(ADMIN, HOME),
                                           headers={"X-Forwarded-For": HOME})
        self.assertIn("File check failed", await admin_page.text())


if __name__ == "__main__":
    unittest.main()
