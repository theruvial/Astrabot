import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import console_deploy as deploy
from console_services import build_saved_config


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = folder / "install"
        self.root.mkdir()
        self.backups = folder / "backups"

    def git(self, *args, cwd=None):
        result = subprocess.run(["git", *args], cwd=cwd or self.root,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def fixture(self):
        self.git("init", "-q", "--initial-branch=master")
        self.git("config", "user.email", "tester@example.invalid")
        self.git("config", "user.name", "Deployment test")
        (self.root / ".gitignore").write_text("logs/\nconfig.json\n*.db\n", encoding="utf-8")
        (self.root / "code.py").write_text("VERSION = 1\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Previous")
        previous = self.git("rev-parse", "HEAD")
        self.git("branch", "candidate")
        self.git("switch", "candidate")
        (self.root / "code.py").write_text("VERSION = 2\n", encoding="utf-8")
        self.git("commit", "-qam", "Candidate")
        candidate = self.git("rev-parse", "HEAD")
        remote = self.root.parent / "remote.git"
        self.git("init", "-q", "--bare", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "candidate:master")
        self.git("switch", "master")
        (self.root / "config.json").write_text("{}", encoding="utf-8")
        (self.root / "thi.db").write_bytes(b"local runtime data")
        return previous, candidate

    def test_exact_candidate_recovery_preserves_runtime_data_and_rejects_retry(self):
        previous, candidate = self.fixture()
        launcher = deploy.Launcher(self.root, self.backups, [])
        launcher.logs.mkdir()
        self.assertEqual(deploy.find_candidate(self.root, None), (previous, candidate))
        launcher.apply(previous, candidate)
        self.assertEqual(self.git("rev-parse", "HEAD"), candidate)
        self.assertEqual(json.loads(launcher.state_path.read_text())["pending"],
                         [previous, candidate])
        launcher.recover()
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        self.assertEqual((self.root / "thi.db").read_bytes(), b"local runtime data")
        self.assertIsNone(deploy.find_candidate(self.root, launcher.state["rejected"]))

    def test_dirty_checkout_blocks_update(self):
        self.fixture()
        (self.root / "code.py").write_text("VERSION = 'local'\n", encoding="utf-8")
        with self.assertRaisesRegex(deploy.DeploymentError, "clean master"):
            deploy.find_candidate(self.root, None)

    def test_verification_runs_the_committed_snapshot(self):
        self.fixture()
        tests = self.root / "tests"
        tests.mkdir()
        check = tests / "test_candidate.py"
        check.write_text(
            "import unittest\nfrom candidate_module import VERSION\n"
            "class CandidateTest(unittest.TestCase):\n"
            "    def test_version(self):\n        self.assertEqual(VERSION, 3)\n",
            encoding="utf-8",
        )
        module = self.root / "candidate_module.py"
        module.write_text("VERSION = 3\n", encoding="utf-8")
        (self.root / "config.example.json").write_text("{}", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Include verification")
        revision = self.git("rev-parse", "HEAD")
        module.write_text("this would not compile\n", encoding="utf-8")
        with patch.object(deploy, "TESTS", (check.name,)):
            deploy.verify_candidate(self.root, revision)

    def test_backup_failure_aborts_before_git_or_pending_state_changes(self):
        previous, candidate = self.fixture()
        launcher = deploy.Launcher(self.root, self.backups, [])
        launcher.logs.mkdir()
        with patch.object(deploy, "make_backup", side_effect=OSError):
            with self.assertRaises(OSError):
                launcher.apply(previous, candidate)
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        self.assertFalse(launcher.state_path.exists())

    def test_backup_includes_custom_database_wal_and_excludes_credentials(self):
        (self.root / "config.json").write_text('{"db":"custom"}', encoding="utf-8")
        (self.root / "custom.db").write_bytes(b"db")
        (self.root / "custom.db-wal").write_bytes(b"wal")
        (self.root / "data").mkdir()
        (self.root / "data" / "cookies.txt").write_text("test credentials", encoding="utf-8")
        with patch.object(os, "environ", dict(os.environ, AUDIOBOOKS_DB_PATH="")):
            deploy.make_backup(self.root, self.backups)
        with zipfile.ZipFile(next(self.backups.glob("*.zip"))) as backup:
            self.assertEqual(set(backup.namelist()),
                             {"databases/bot/custom.db", "databases/bot/custom.db-wal"})
        with self.assertRaisesRegex(deploy.DeploymentError, "outside Astrabot"):
            deploy.backup_path(self.root, str(self.root / "inside"))

    def test_settings_edits_preserve_deployment_settings(self):
        config = {"deployment": {"enabled": True, "backup_dir": str(self.backups)}}
        saved = build_saved_config(config, {"console_name": "New name"}, [])
        self.assertEqual(saved["deployment"], config["deployment"])

    def test_trial_accepts_readiness_and_rejects_early_exit(self):
        launcher = deploy.Launcher(self.root, self.backups, [])
        launcher.logs.mkdir()
        session = self.root / "session"
        session.mkdir()
        ready = session / "ready"
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(15)"]) as child:
            try:
                ready.write_text(str(child.pid), encoding="ascii")
                with patch.object(deploy, "STABLE_SECONDS", 0.1):
                    self.assertTrue(launcher.validate_trial(child, session))
            finally:
                child.terminate()
        with subprocess.Popen([sys.executable, "-c", "raise SystemExit(1)"]) as child:
            child.wait()
            self.assertFalse(launcher.validate_trial(child, session))
