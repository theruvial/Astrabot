import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import console_deploy as deploy
from console_services import build_saved_config

ROOT = Path(__file__).resolve().parents[1]

# The git-backed tests below need a real git binary; where there is none
# (for example a sandbox image) they skip, and are reported as skipped.
NEEDS_GIT = unittest.skipUnless(shutil.which("git"), "needs a real git binary")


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

    @NEEDS_GIT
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

    @NEEDS_GIT
    def test_dirty_checkout_blocks_update(self):
        self.fixture()
        (self.root / "code.py").write_text("VERSION = 'local'\n", encoding="utf-8")
        with self.assertRaisesRegex(deploy.DeploymentError, "clean master"):
            deploy.find_candidate(self.root, None)

    @NEEDS_GIT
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

    @NEEDS_GIT
    def test_backup_failure_aborts_before_git_or_pending_state_changes(self):
        previous, candidate = self.fixture()
        launcher = deploy.Launcher(self.root, self.backups, [])
        launcher.logs.mkdir()
        with patch.object(deploy, "make_backup", side_effect=OSError):
            with self.assertRaises(OSError):
                launcher.apply(previous, candidate)
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        self.assertFalse(launcher.state_path.exists())

    @NEEDS_GIT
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

    def test_unconfirmed_stop_rejects_the_candidate_and_relaunches_the_old_console(self):
        """2026-12-08: a console whose stop failed (exit 1, not DEPLOY_EXIT) left
        the launcher to return, so the bot stayed down and the next start
        tried the same candidate again about 80 s later."""
        previous, candidate = "1" * 40, "2" * 40
        launcher = deploy.Launcher(self.root, self.backups, [])
        launcher.logs.mkdir()
        launches = []
        asked = []

        def find(_root, rejected):
            asked.append(rejected)
            return None if rejected == candidate else (previous, candidate)

        def launch(session, trial):
            launches.append(trial)
            if len(launches) == 1:  # the stop request arrives; the stop then fails
                script = ("import pathlib, sys, time\n"
                          "stop = pathlib.Path(sys.argv[1]) / 'stop'\n"
                          "while not stop.exists():\n    time.sleep(0.05)\n"
                          "raise SystemExit(1)\n")
            else:  # the relaunched console runs long enough to be polled, then Thea closes it
                script = "import time; time.sleep(0.5)"
            return subprocess.Popen([sys.executable, "-c", script, str(session)])

        with patch.object(deploy, "POLL_SECONDS", 0.05), \
                patch.object(deploy, "find_candidate", side_effect=find), \
                patch.object(deploy, "verify_candidate"), \
                patch.object(launcher, "launch", side_effect=launch):
            launcher.run()
        self.assertEqual(launches, [False, False])
        self.assertEqual(launcher.state["rejected"], candidate)
        self.assertEqual(asked[-1], candidate)
        self.assertIn("did not confirm", (launcher.logs / "deployment.log").read_text())


class ConsoleStandardHandleTests(unittest.TestCase):
    """2026-12-08: the console runs under pythonw, which has no standard input.
    Started through the launcher its stdin handle was not usable, so every
    subprocess.run without stdin= died with WinError 6 and no service could be
    stopped (the update then left the console down)."""

    @unittest.skipUnless(os.name == "nt", "Windows standard handles")
    def test_stopping_a_program_works_with_an_unusable_inherited_stdin(self):
        script = textwrap.dedent(f"""
            import ctypes, subprocess, sys
            from ctypes import wintypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
            assert kernel.SetStdHandle(wintypes.DWORD(-10 & 0xFFFFFFFF), 0x7777)
            sys.path.insert(0, {str(ROOT)!r})
            import astra_console
            child = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            astra_console.Supervisor._kill(child)
            astra_console.kill_listeners(())
            assert child.poll() is not None, "the program is still running"
        """)
        result = subprocess.run([sys.executable, "-c", script], capture_output=True,
                                text=True, timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 0, result.stderr[-1500:])

    def test_every_console_subprocess_call_sets_stdin(self):
        """Not only the stop path: any call that inherits stdin can fail the same way."""
        offenders = []
        for name in ("astra_console.py", "console_deploy.py", "console_strata.py"):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "subprocess"
                        and node.func.attr in {"run", "Popen", "call", "check_call",
                                               "check_output"}
                        and "stdin" not in {kw.arg for kw in node.keywords}):
                    offenders.append(f"{name}:{node.lineno} subprocess.{node.func.attr}")
        self.assertEqual(offenders, [])
