"""Opt-in local verification, backup and deployment for the Windows console."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from console_services import load_console_config, write_json_atomic

ROOT = Path(__file__).resolve().parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SESSION_ENV = "ASTRABOT_CONSOLE_SESSION"
TRIAL_ENV = "ASTRABOT_DEPLOY_TRIAL"
DEPLOY_EXIT = 97
WATCHDOG_EXIT = 98
POLL_SECONDS = 60
BACKUP_RETRY_SECONDS = 3600
HEALTH_SECONDS = 180
STABLE_SECONDS = 5
REVISION = re.compile(r"[0-9a-f]{40}")
BACKUP_NAME = re.compile(r"astrabot-pre-update-\d{8}-\d{6}-\d{6}\.zip")
CONTROL_FILES = (
    "requirements.txt", "console_deploy.py", "console_services.py", "console_job.py",
    "astra_console.py", "startConsole.bat", "startBot.bat",
)
TESTS = (
    "test_startup_cogs.py", "test_selfupdate.py", "test_audiobooks.py",
    "test_audiobooks_security.py", "test_portfolio_cv.py", "test_tasks.py",
    "test_portfolio_cog.py", "test_golurk_console.py", "test_console_deploy.py",
)
TASK_DATA = {
    "TASKS_LABELS_PATH": "task_labels.jsonl",
    "TASKS_OVERRIDES_PATH": "task_overrides.json",
    "TASKS_STATE_PATH": "tasks_state.json",
    "TASKS_TODO_MARKDOWN_PATH": "TODO.md",
    "TASKS_RETRAIN_MARKER_PATH": "task_labels_last_retrain.json",
}


class DeploymentError(Exception):
    """Safe to display without dumping Git, environment or config values."""


def session_path():
    value = os.environ.get(SESSION_ENV)
    return Path(value) if value else None


def signal_bot_ready():
    session = session_path()
    if session is not None and os.environ.get(TRIAL_ENV) == "1":
        try:
            (session / "bot-ready").write_text(str(os.getpid()), encoding="ascii")
        except OSError:
            pass  # The launcher will reject an instance that cannot report readiness.


@contextmanager
def deployment_lock(path):
    """Exclusive Windows file lock, released even if the process crashes."""
    import msvcrt

    with path.open("ab") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise DeploymentError("Another managed console or launcher is still open.") from exc
        yield


def git(root, *args):
    # stdin is set on every call here, and on the console it starts: under
    # pythonw the inherited one can be unusable (WinError 6, 2026-12-08).
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120, creationflags=NO_WINDOW,
        stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
    )


def require_git(root, *args):
    result = git(root, *args)
    if result.returncode:
        raise DeploymentError(f"Git {args[0]} failed.")
    return result.stdout.strip()


def require_checkout(root, revision):
    if (require_git(root, "symbolic-ref", "--short", "HEAD") != "master"
            or require_git(root, "rev-parse", "HEAD") != revision
            or require_git(root, "status", "--porcelain", "--untracked-files=no")):
        raise DeploymentError("Deployment requires a clean master checkout at the expected revision.")


def find_candidate(root, rejected):
    require_git(root, "fetch", "--no-tags", "origin",
                "refs/heads/master:refs/remotes/origin/master")
    previous = require_git(root, "rev-parse", "HEAD")
    candidate = require_git(root, "rev-parse", "refs/remotes/origin/master")
    if candidate in (previous, rejected):
        return None
    require_checkout(root, previous)
    if git(root, "merge-base", "--is-ancestor", previous, candidate).returncode:
        raise DeploymentError("The candidate does not fast-forward master.")
    if git(root, "diff", "--quiet", previous, candidate, "--", *CONTROL_FILES).returncode:
        raise DeploymentError("Launcher, deployment controller or dependency changes require a manual deployment.")
    return previous, candidate


def verify_candidate(root, revision):
    """Test a Git snapshot with example configuration and a reduced environment."""
    with tempfile.TemporaryDirectory(prefix="astrabot-check-") as temp:
        archive = Path(temp) / "candidate.zip"
        folder = Path(temp) / "snapshot"
        folder.mkdir()
        require_git(root, "archive", "--format=zip", f"--output={archive}", revision)
        with zipfile.ZipFile(archive) as snapshot:
            snapshot.extractall(folder)
        shutil.copyfile(folder / "config.example.json", folder / "config.json")
        allowed = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATH", "PATHEXT",
                   "COMSPEC", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "USERPROFILE")
        env = {key: os.environ[key] for key in allowed if key in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   PYTHONIOENCODING="utf-8")
        commands = [["-m", "compileall", "-q", "."],
                    *[["-m", "unittest", "discover", "-s", "tests", "-p", pattern]
                      for pattern in TESTS]]
        executable = Path(sys.executable)
        if executable.name.lower() == "pythonw.exe":
            executable = executable.with_name("python.exe")
        for args in commands:
            result = subprocess.run([str(executable), *args], cwd=folder, env=env,
                                    capture_output=True, timeout=180, stdin=subprocess.DEVNULL,
                                    creationflags=NO_WINDOW)
            if result.returncode or (args[1] == "unittest" and b"Ran 0 tests" in result.stderr):
                raise DeploymentError(f"Candidate verification failed ({args[-1]}).")


def backup_path(root, setting):
    if not setting or not Path(setting).expanduser().is_absolute():
        raise DeploymentError("Set deployment.backup_dir to an absolute path outside Astrabot.")
    destination = Path(setting).expanduser().resolve()
    if destination == root or root in destination.parents:
        raise DeploymentError("The deployment backup directory must be outside Astrabot.")
    return destination


def backup_sources(root):
    """Astrabot state. Configuration files and cookies may contain credentials."""
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    bot_db = config.get("db", "thi.db")
    if not bot_db.endswith(".db"):
        bot_db += ".db"
    books_db = (os.environ.get("AUDIOBOOKS_DB_PATH")
                or config.get("audiobooks", {}).get("db_path", "audiobooks.db"))
    for name, value in (("bot", bot_db), ("audiobooks", books_db)):
        path = root / value
        for suffix in ("", "-wal", "-shm", "-journal"):
            yield path.with_name(path.name + suffix), f"databases/{name}/{path.name}{suffix}"
    for key, filename in TASK_DATA.items():
        override = os.environ.get(key)
        path = root / override if override else root / "data" / filename
        name = f"task-overrides/{key}/{path.name}" if override else f"data/{filename}"
        yield path, name
    portfolio_dir = config.get("portfolio", {}).get("data_dir") or "data"
    for name in ("portfolio_live.html", "portfolio_cv_approved.md",
                 "portfolio_cv_pending.md", "portfolio_state.json"):
        yield root / portfolio_dir / name, f"portfolio/{name}"
    yield root / "data" / "wiki_tasks_moved.json", "data/wiki_tasks_moved.json"
    for path in (root / "Saved").glob("*.mp3"):
        if path.resolve().is_relative_to(root) and not path.is_symlink():
            yield path, f"Saved/{path.name}"


def make_backup(root, destination):
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f"astrabot-pre-update-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
    temporary = archive.with_suffix(".tmp")
    try:
        with zipfile.ZipFile(temporary, "x", zipfile.ZIP_DEFLATED,
                             strict_timestamps=False) as output:
            for path, name in backup_sources(root):
                if (path.is_file() and path.name.lower() not in
                        {"config.json", "console.json", "cookies.txt"}):
                    output.write(path, name)
        with zipfile.ZipFile(temporary) as output:
            if not output.namelist() or output.testzip() is not None:
                raise DeploymentError("The pre-deployment backup was empty or failed verification.")
        temporary.replace(archive)
    finally:
        temporary.unlink(missing_ok=True)


def prune_backups(destination):
    archives = sorted(path for path in destination.iterdir()
                      if BACKUP_NAME.fullmatch(path.name) and path.is_file())
    for path in archives[:-3]:
        path.unlink()


class Launcher:
    def __init__(self, root, destination, flags):
        self.root = root
        self.destination = destination
        self.flags = flags
        self.logs = root / "logs"
        self.state_path = self.logs / "deployment-state.json"
        self.state = {}
        self.retry_at = 0
        # Set by watch() when the console exited without confirming a stop it
        # was asked for: run() then starts the old code again.
        self.relaunch = False

    def log(self, message):
        with (self.logs / "deployment.log").open("a", encoding="utf-8") as file:
            file.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}\n")

    def save(self, **changes):
        state = dict(self.state, **changes)
        write_json_atomic(self.state_path, state)
        self.state = state

    def recover(self):
        previous, candidate = self.state["pending"]
        if not all(isinstance(ref, str) and REVISION.fullmatch(ref)
                   for ref in (previous, candidate)):
            raise DeploymentError("Invalid pending deployment record.")
        current = require_git(self.root, "rev-parse", "HEAD")
        require_checkout(self.root, current)
        if current == candidate:
            require_git(self.root, "reset", "--keep", previous)
        elif current != previous:
            raise DeploymentError("Deployment recovery found an unexpected checkout revision.")
        self.save(pending=None, rejected=candidate)
        self.log(f"Recovered code to {previous[:12]}. Candidate {candidate[:12]} was rejected.")

    def apply(self, previous, candidate):
        require_checkout(self.root, previous)
        make_backup(self.root, self.destination)
        require_checkout(self.root, previous)
        self.save(pending=[previous, candidate])
        require_git(self.root, "merge", "--ff-only", "--no-overwrite-ignore", candidate)
        self.log(f"Starting candidate {candidate[:12]} after verifying its backup.")

    def launch(self, session, trial):
        env = dict(os.environ, **{SESSION_ENV: str(session), TRIAL_ENV: str(int(trial))})
        return subprocess.Popen([sys.executable, str(self.root / "astra_console.py"), *self.flags],
                                cwd=self.root, env=env, stdin=subprocess.DEVNULL)

    def watch(self, process, session):
        next_check = max(time.monotonic() + POLL_SECONDS, self.retry_at)
        last_error = None
        while process.poll() is None:
            request = session / "check"
            manual = request.exists()
            if manual or time.monotonic() >= next_check:
                request.unlink(missing_ok=True)
                next_check = time.monotonic() + POLL_SECONDS
                try:
                    candidate = find_candidate(self.root, self.state.get("rejected"))
                    if candidate is None:
                        if manual:
                            self.log("No eligible Astrabot update found.")
                        continue
                    verify_candidate(self.root, candidate[1])
                    last_error = None
                except (DeploymentError, OSError, subprocess.SubprocessError) as exc:
                    reason = str(exc) if isinstance(exc, DeploymentError) else type(exc).__name__
                    if reason != last_error:
                        self.log(f"Update skipped. {reason}")
                    last_error = reason
                    continue
                if process.poll() is not None:
                    break
                self.log(f"Candidate {candidate[1][:12]} passed verification. Requesting shutdown.")
                (session / "stop").touch()
                result = process.wait()
                if result == DEPLOY_EXIT:
                    return candidate
                if result:
                    # 2026-12-08: this used to end the launcher, leaving the bot down, and
                    # the same candidate was tried again at the next start. Reject it and
                    # start the old console again.
                    self.save(rejected=candidate[1])
                    self.relaunch = True
                    self.log("The console did not confirm a clean shutdown. Update aborted. "
                             "This candidate will not be tried again; restarting the console.")
                return None
            time.sleep(0.5)
        return None

    def validate_trial(self, process, session):
        deadline = time.monotonic() + HEALTH_SECONDS
        stable_since = time.monotonic()
        ready_pid = ""
        while process.poll() is None and time.monotonic() < deadline:
            try:
                ready = session / "ready"
                pid = ready.read_text(encoding="ascii")
                if time.time() - ready.stat().st_mtime > 2:
                    pid = ""
            except OSError:
                pid = ""
            now = time.monotonic()
            if not pid or pid != ready_pid:
                ready_pid, stable_since = pid, now
            elif now - stable_since >= STABLE_SECONDS:
                return True
            time.sleep(0.5)
        self.log("Candidate startup failed or timed out.")
        if process.poll() is None:
            (session / "stop").touch()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                # Custom services are held until acceptance. The console job
                # ends the built-ins if the GUI cannot process the stop request.
                process.kill()
                process.wait()
        return False

    def run(self):
        trial = False
        while True:
            with tempfile.TemporaryDirectory(prefix="astrabot-console-") as temp:
                session = Path(temp)
                try:
                    process = self.launch(session, trial)
                except OSError:
                    if not trial:
                        raise
                    self.log("The candidate console could not start.")
                    self.recover()
                    trial = False
                    continue
                if trial:
                    if not self.validate_trial(process, session):
                        self.recover()
                        trial = False
                        continue
                    self.save(pending=None, rejected=None)
                    (session / "accepted").touch()
                    self.log("Candidate passed startup checks.")
                    try:
                        prune_backups(self.destination)
                    except OSError:
                        self.log("Could not prune old deployment backups.")
                candidate = self.watch(process, session)
                if candidate is None:
                    if process.returncode == WATCHDOG_EXIT or self.relaunch:
                        self.relaunch = False
                        trial = False
                        continue
                    return
            try:
                self.apply(*candidate)
                trial = True
            except (DeploymentError, OSError, ValueError, subprocess.SubprocessError) as exc:
                reason = str(exc) if isinstance(exc, DeploymentError) else type(exc).__name__
                self.log(f"Update aborted. {reason}")
                if self.state.get("pending"):
                    self.recover()
                else:
                    self.retry_at = time.monotonic() + BACKUP_RETRY_SECONDS
                trial = False


def main():
    config, note = load_console_config()
    settings = config["deployment"]
    if "--check-standalone" in sys.argv:
        return int(settings["enabled"] or bool(note))
    flags = sys.argv[1:]
    if not settings["enabled"] and not (ROOT / "logs" / "deployment-state.json").exists():
        return subprocess.call([sys.executable, str(ROOT / "astra_console.py"), *flags],
                               cwd=ROOT, stdin=subprocess.DEVNULL)
    launcher = Launcher(ROOT, None, flags)
    launcher.logs.mkdir(exist_ok=True)
    try:
        with deployment_lock(launcher.logs / "deployment.lock"):
            # A GUI can outlive a force-closed launcher. It must stop before
            # the next launcher recovers a pending update or starts services.
            with deployment_lock(launcher.logs / "console-active.lock"):
                if launcher.state_path.exists():
                    launcher.state = json.loads(launcher.state_path.read_text(encoding="utf-8"))
                if launcher.state.get("pending"):
                    launcher.recover()
            if not settings["enabled"]:
                return subprocess.call([sys.executable, str(ROOT / "astra_console.py"), *flags],
                                       cwd=ROOT, stdin=subprocess.DEVNULL)
            launcher.destination = backup_path(ROOT, settings["backup_dir"])
            launcher.run()
    except (DeploymentError, OSError, ValueError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, DeploymentError) else type(exc).__name__
        launcher.log(f"Deployment launcher stopped. {reason}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
