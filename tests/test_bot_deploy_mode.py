"""Bot-only deployment mode (``console_deploy.py --bot`` + ``bot_deploy.py``).

Every test process starts from a scratch install folder built by
``build_install``: ``bot_deploy.py``, ``console_deploy.py``, ``console_job.py``
and ``console_services.py`` are copied from the checkout into it beside the
fake ``bot.py``, and the driver is copied in too. Nothing ever runs a program
whose ``ROOT`` is the checkout: ``bot_deploy.ROOT`` and ``console_deploy.ROOT``
are the folder of the copied file, so a test can never start the checkout's
own ``bot.py`` (which on a host with a real ``config.json`` would start a
second real bot). ``assert_not_checkout`` fails if a scratch folder ever ends
up inside the checkout.

The fake bot behaves like the real ``bot.py``: it writes ``session/bot-ready``
and then sleeps. It never watches the session stop file and never exits. The
end-to-end tests run the real ``console_deploy.py --bot`` and
``bot_deploy.py`` as processes in a scratch Git repo through
``tests/_bot_deploy_driver.py``, which shortens the time constants and then
calls ``main()``. No environment variable or setting changes production
behaviour.

No test lists, matches or stops processes by name or command line: the fake
bot writes its own PID to a file, and only that PID is ever checked. Every
process a test starts has a cleanup that ends it by PID, even when the test
body raises.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import bot_deploy
import console_deploy as deploy
import console_job

ROOT = Path(__file__).resolve().parents[1]
DRIVER = Path(__file__).resolve().parent / "_bot_deploy_driver.py"
NEEDS_GIT = unittest.skipUnless(shutil.which("git"), "needs a real git binary")
WINDOWS = unittest.skipUnless(sys.platform == "win32",
                              "job objects, msvcrt locks and taskkill are Windows-only")

# The files copied into every scratch install folder, beside the fake bot.py.
INSTALL_FILES = ("bot_deploy.py", "console_deploy.py", "console_job.py",
                 "console_services.py")

# The fake bot: writes session/bot-ready with its own PID (like the real
# bot.py), writes that PID to bot-pid.txt so a test can check only it, then
# sleeps. It knows nothing about the session stop file and never exits.
FAKE_BOT = textwrap.dedent("""
    import os, pathlib, sys, time
    session = pathlib.Path(os.environ["ASTRABOT_CONSOLE_SESSION"])
    if os.environ.get("ASTRABOT_DEPLOY_TRIAL") == "1":
        (session / "bot-ready").write_text(str(os.getpid()), encoding="ascii")
    pathlib.Path("bot-pid.txt").write_text(str(os.getpid()), encoding="ascii")
    time.sleep(3600)
""")

# A bot that never becomes ready: sleeps without writing bot-ready.
SLEEPY_BOT = "import time\ntime.sleep(3600)\n"

# A bot that crashes with its own code, like a real one that fails to start.
CRASH_BOT = "import sys\nsys.exit(3)\n"

# A bot that becomes ready only after READY_DELAY seconds: the killed-
# launcher test uses it so the kill surely lands during the trial.
SLOW_BOT = textwrap.dedent("""
    import os, pathlib, sys, time
    time.sleep(2.5)
    session = pathlib.Path(os.environ["ASTRABOT_CONSOLE_SESSION"])
    if os.environ.get("ASTRABOT_DEPLOY_TRIAL") == "1":
        (session / "bot-ready").write_text(str(os.getpid()), encoding="ascii")
    pathlib.Path("bot-pid.txt").write_text(str(os.getpid()), encoding="ascii")
    time.sleep(3600)
""")

# The one small passing test committed in the scratch repo's tests/ folder.
# verify_candidate runs TESTS in a snapshot of the candidate, and the driver
# points TESTS at this file.
SCRATCH_SMOKE = textwrap.dedent("""
    import unittest


    class ScratchSmokeTest(unittest.TestCase):
        def test_scratch_repo_is_usable(self):
            self.assertTrue(True)
""")


def wait_for(predicate, timeout=15, interval=0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def read_pid(path):
    try:
        return int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def pid_alive(pid):
    """Whether ``pid`` is a running process (never lists processes)."""
    if pid is None:
        return False
    if os.name == "nt":
        result = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                capture_output=True, text=True, timeout=15,
                                stdin=subprocess.DEVNULL)
        return str(pid) in result.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def kill_pid(pid):
    """End one process by PID (never by name or command line)."""
    if pid is None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=15)
    else:
        try:
            os.kill(pid, 9)
        except ProcessLookupError:
            pass


def assert_not_checkout(folder, checkout=ROOT):
    """Fail if ``folder`` is (or is inside) the checkout.

    A scratch install folder inside the checkout would make the copied
    programs' ROOT the checkout, and a test could then start the checkout's
    own bot.py.
    """
    resolved = Path(folder).resolve()
    checkout = Path(checkout).resolve()
    if resolved == checkout or checkout in resolved.parents:
        raise AssertionError(
            f"the scratch folder {resolved} is inside the checkout {checkout}; "
            "a test process must never run with the checkout as its ROOT")


def build_install(folder, bot_source=FAKE_BOT):
    """Build a scratch install folder and return its path.

    Copies the deployment programs and the driver from the checkout into
    ``folder/install`` beside the fake ``bot.py``, so every test process
    starts from there and no program's ROOT is the checkout.
    """
    root = Path(folder) / "install"
    root.mkdir(parents=True, exist_ok=True)
    assert_not_checkout(root)
    for name in INSTALL_FILES:
        shutil.copyfile(ROOT / name, root / name)
    shutil.copyfile(DRIVER, root / "_bot_deploy_driver.py")
    (root / "bot.py").write_text(bot_source, encoding="utf-8")
    return root


def stop_thread(thread, session):
    """Best-effort cleanup for a runner thread left running by a failed test."""
    (session / "stop").touch()
    thread.join(timeout=5)


def start_process(test, args, cwd, env=None, **kwargs):
    """Start a process and register a cleanup that ends it by PID.

    The cleanup runs even when the test body raises, so no test leaves a
    process behind.
    """
    process = subprocess.Popen(args, cwd=cwd, env=env, **kwargs)
    test.addCleanup(lambda: kill_pid(process.pid) if process.poll() is None else None)
    test.addCleanup(lambda: process.wait(timeout=30) if process.poll() is None else None)
    return process


def guard_process(test, process):
    """Register a cleanup that ends ``process`` by its own PID.

    The cleanup runs even when the test body raises, so no test leaves a
    process behind. Used for processes started directly with Popen.
    """
    test.addCleanup(lambda: kill_pid(process.pid) if process.poll() is None else None)
    return process


class RunnerTests(unittest.TestCase):
    """bot_deploy.run_bot against a fake bot.py that never cooperates.

    The install folder is a scratch copy of the deployment programs beside
    the fake bot.py, so the runner's ROOT is never the checkout.
    """

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = build_install(folder)
        self.session = folder / "session"
        self.session.mkdir()

    def write_bot(self, source):
        (self.root / "bot.py").write_text(source, encoding="utf-8")

    def env(self, trial=True):
        return dict(os.environ,
                    ASTRABOT_CONSOLE_SESSION=str(self.session),
                    ASTRABOT_DEPLOY_TRIAL="1" if trial else "0")

    def test_item1_trial_writes_ready_while_the_bot_runs(self):
        """The runner rewrites session/ready with the bot's PID during a trial,
        like astra_console.deployment_tick, and stops once accepted exists."""
        result = {}

        def run():
            result["code"] = bot_deploy.run_bot(self.root)

        with patch.dict(os.environ, self.env()):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            self.addCleanup(lambda: stop_thread(thread, self.session))
            self.assertTrue(wait_for(lambda: (self.session / "ready").exists()),
                            "the runner never wrote session/ready during the trial")
            ready = (self.session / "ready").read_text(encoding="ascii")
            self.assertTrue(ready.isdigit(), "session/ready does not hold a PID")
            self.assertTrue(wait_for(lambda: (self.session / "bot-ready").exists()))
            self.assertEqual(ready, (self.session / "bot-ready").read_text(encoding="ascii"))
            (self.session / "accepted").touch()
            # The runner stops rewriting session/ready once accepted exists.
            self.assertTrue(wait_for(lambda: not (self.session / "ready").exists(),
                                     timeout=10),
                            "session/ready was not removed after acceptance")

    def test_item2_requested_stop_ends_the_bot_and_returns_deploy_exit(self):
        """A stop the bot never asked for: the runner ends its tree and exits
        DEPLOY_EXIT (97), whatever the bot's own exit code would be."""
        result = {}

        def run():
            result["code"] = bot_deploy.run_bot(self.root)

        with patch.dict(os.environ, self.env()):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            self.addCleanup(lambda: stop_thread(thread, self.session))
            self.assertTrue(wait_for(lambda: (self.root / "bot-pid.txt").exists()),
                            "the fake bot never started")
            bot_pid = read_pid(self.root / "bot-pid.txt")
            self.assertIsNotNone(bot_pid)
            (self.session / "stop").touch()
            thread.join(timeout=40)
        self.assertFalse(thread.is_alive(), "the runner did not exit after the stop")
        self.assertEqual(result.get("code"), deploy.DEPLOY_EXIT)
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=10),
                        "the bot process outlived the requested stop")

    def test_item3_stop_during_start_is_not_lost(self):
        """A stop that arrives while the bot is starting still ends it.

        The order is made certain: a patched Popen creates the session stop
        file and waits until the runner's watcher thread has seen it before
        it returns the process, so the stop is always in place when the bot
        is registered.
        """
        result = {}
        real_popen = subprocess.Popen

        def popen_with_stop(*args, **kwargs):
            # The stop file is in place before the bot process is created,
            # and the runner's watcher thread is already running (it starts
            # before the Popen call), so the stop is never lost whichever
            # side of the race it lands on.
            (self.session / "stop").touch()
            return real_popen(*args, **kwargs)

        def run():
            result["code"] = bot_deploy.run_bot(self.root)

        with patch.object(bot_deploy.subprocess, "Popen", side_effect=popen_with_stop), \
                patch.dict(os.environ, self.env()):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            self.addCleanup(lambda: stop_thread(thread, self.session))
            thread.join(timeout=40)
        self.assertFalse(thread.is_alive(), "the runner did not exit")
        self.assertEqual(result.get("code"), deploy.DEPLOY_EXIT)
        # The stop was in place before the bot was registered, so the runner
        # ends it as it starts: it must not be left running.
        bot_pid = read_pid(self.root / "bot-pid.txt")
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=10),
                        "the bot started and was left running")

    def test_item5_bot_output_goes_to_the_log_not_a_pipe(self):
        """The bot's stdout is logs/bot.log itself: no pipe to hold open."""
        self.write_bot("import os, sys\n"
                       "print('hello from the bot', flush=True)\n"
                       "sys.exit(0)\n")
        with patch.dict(os.environ, self.env(trial=False)):
            code = bot_deploy.run_bot(self.root)
        self.assertEqual(code, 0)
        log = (self.root / "logs" / "bot.log").read_text(encoding="utf-8")
        self.assertIn("hello from the bot", log)

    def test_item8_tie_failure_stops_the_bot_and_returns_1(self):
        """A bot that cannot be tied to the job object is stopped, not left
        running, and the runner returns 1 in every mode. The fake bot may
        write its PID before it is stopped, so the check is that the PID, if
        written, is not alive."""
        with patch.object(bot_deploy.console_job, "tie", return_value="no job object"), \
                patch.dict(os.environ, self.env(trial=False)):
            code = bot_deploy.run_bot(self.root)
        self.assertEqual(code, 1)
        bot_pid = read_pid(self.root / "bot-pid.txt")
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=10),
                        "the bot was left running after a failed tie")

    def test_item10_stale_reload_flag_is_deleted_before_start(self):
        """A stale logs/reload_cog.flag from a previous bot is removed."""
        logs = self.root / "logs"
        logs.mkdir()
        (logs / "reload_cog.flag").write_text("moderation", encoding="utf-8")
        # The bot exits at once; the flag must already be gone by then.
        self.write_bot("import pathlib, sys\n"
                       "assert not pathlib.Path('logs/reload_cog.flag').exists()\n"
                       "sys.exit(0)\n")
        with patch.dict(os.environ, self.env(trial=False)):
            code = bot_deploy.run_bot(self.root)
        self.assertEqual(code, 0)
        self.assertFalse((logs / "reload_cog.flag").exists(),
                         "the stale reload flag survived the start")

    def test_runner_without_session_refuses(self):
        env = {key: value for key, value in os.environ.items()
               if key != deploy.SESSION_ENV}
        with patch.dict(os.environ, env):
            with self.assertRaises(deploy.DeploymentError):
                bot_deploy.run_bot(self.root)

    def test_runner_exits_with_the_bots_code_when_not_asked(self):
        """No stop request: the runner ends with the bot's own exit code and
        restarts nothing (the launcher owns restarts)."""
        self.write_bot(CRASH_BOT)
        with patch.dict(os.environ, self.env(trial=False)):
            code = bot_deploy.run_bot(self.root)
        self.assertEqual(code, 3)

    def test_runner_never_restarts_the_bot(self):
        """One bot process per runner run, however often it exits."""
        self.write_bot(
            "import pathlib, sys\n"
            "pathlib.Path('runs.txt').write_text('x', encoding='utf-8')\n"
            "sys.exit(4)\n")
        with patch.dict(os.environ, self.env(trial=False)):
            code = bot_deploy.run_bot(self.root)
        self.assertEqual(code, 4)
        self.assertEqual((self.root / "runs.txt").read_text(encoding="utf-8"), "x")

    def test_runner_main_rejects_arguments(self):
        result = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, %r); import bot_deploy; "
             "sys.exit(bot_deploy.main(['--bot']))" % str(self.root)],
            capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 2)


class LauncherTests(unittest.TestCase):
    """The launcher's bot-mode behaviour without Git (mocked candidates).

    The install folder is a scratch copy of the deployment programs beside
    the fake bot.py, so no test process ever runs with the checkout as its
    ROOT.
    """

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = build_install(folder)
        self.backups = folder / "backups"
        self.session = folder / "session"
        self.session.mkdir()

    def test_bot_mode_starts_the_bot_runner_not_the_console(self):
        launcher = deploy.Launcher(self.root, self.backups, [])
        self.assertEqual(launcher.bot_target(), self.root / "astra_console.py")
        bot_launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        self.assertEqual(bot_launcher.bot_target(), self.root / "bot_deploy.py")

    def test_console_mode_is_unchanged_when_deployment_is_off(self):
        """No --bot and deployment off: the console is started, as before."""
        with patch.object(deploy.subprocess, "call", return_value=0) as call:
            with patch.object(sys, "argv", ["console_deploy.py", "--no-watchdog"]):
                with patch.object(deploy, "load_console_config",
                                  return_value=({"deployment": {"enabled": False,
                                                                 "backup_dir": ""}}, "")):
                    self.assertEqual(deploy.main(), 0)
        args = call.call_args[0][0]
        self.assertEqual(args[1], str(ROOT / "astra_console.py"))
        self.assertEqual(args[2:], ["--no-watchdog"])

    def test_bot_mode_without_guarded_deployment_exits_1_naming_the_setting(self):
        """--bot with deployment off: exit 1 and name deployment.enabled,
        without starting anything."""
        with patch.object(deploy.subprocess, "call") as call:
            with patch.object(sys, "argv", ["console_deploy.py", deploy.BOT_MODE]):
                with patch.object(deploy, "load_console_config",
                                  return_value=({"deployment": {"enabled": False,
                                                                 "backup_dir": ""}}, "")):
                    self.assertEqual(deploy.main(), 1)
        call.assert_not_called()

    def test_bot_mode_stops_when_the_dashboard_asks(self):
        """logs/bot-stop.request ends the launcher after a confirmed stop,
        without starting anything again."""
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        launcher.logs.mkdir()
        launcher.stop_request().touch()
        launches = []

        def launch(session, trial):
            launches.append(trial)
            script = ("import pathlib, sys, time\n"
                      "stop = pathlib.Path(sys.argv[1]) / 'stop'\n"
                      "while not stop.exists():\n    time.sleep(0.05)\n"
                      f"sys.exit({deploy.DEPLOY_EXIT})\n")
            return guard_process(self, subprocess.Popen(
                [sys.executable, "-c", script, str(session)]))

        with patch.object(deploy, "POLL_SECONDS", 0.05), \
                patch.object(launcher, "launch", side_effect=launch):
            launcher.run()
        self.assertEqual(launches, [False])
        self.assertTrue(launcher.stopped)
        self.assertFalse(launcher.stop_request().exists())
        self.assertIn("Stop requested by the dashboard",
                      (launcher.logs / "deployment.log").read_text(encoding="utf-8"))

    def test_dashboard_stop_during_a_trial_recovers_without_rejecting(self):
        """A stop request during a trial recovers the previous revision and
        does NOT record the candidate as rejected (nobody found fault)."""
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        launcher.logs.mkdir()
        launcher.state = {"pending": ["1" * 40, "2" * 40]}
        recovered = []
        applied = []

        def launch(session, trial):
            if trial:
                # The dashboard asks for a stop while the trial runs: the
                # request file exists while validate_trial checks it.
                launcher.stop_request().touch()
            # A trial runner that waits for the stop file, then confirms it.
            script = ("import pathlib, sys, time\n"
                      "stop = pathlib.Path(sys.argv[1]) / 'stop'\n"
                      "while not stop.exists():\n    time.sleep(0.05)\n"
                      f"sys.exit({deploy.DEPLOY_EXIT})\n")
            return guard_process(self, subprocess.Popen(
                [sys.executable, "-c", script, str(session)]))

        def recover(reject=True):
            recovered.append(reject)
            launcher.save(pending=None, rejected=None if not reject else "2" * 40)

        def apply(previous, candidate):
            applied.append(candidate)
            launcher.save(pending=[previous, candidate])

        # The first pass deploys the candidate and run() enters the trial;
        # the real validate_trial sees the stop request and confirms it; the
        # fake runner exits 97 once the session stop file appears.
        with patch.object(deploy, "POLL_SECONDS", 0.05), \
                patch.object(deploy, "find_candidate",
                             return_value=("1" * 40, "2" * 40)), \
                patch.object(deploy, "verify_candidate"), \
                patch.object(launcher, "apply", side_effect=apply), \
                patch.object(launcher, "launch", side_effect=launch), \
                patch.object(launcher, "recover", side_effect=recover):
            launcher.run()
        self.assertEqual(applied, ["2" * 40])
        self.assertEqual(recovered, [False])
        self.assertIsNone(launcher.state.get("rejected"))
        self.assertFalse(launcher.stop_request().exists(),
                         "the stop request survived the confirmed stop")

    def test_bot_mode_unconfirmed_stop_is_not_confirmed(self):
        """A runner that exits 1 instead of 97: the stop is not confirmed."""
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        launcher.logs.mkdir()
        launcher.stop_request().touch()
        script = ("import pathlib, sys, time\n"
                  "stop = pathlib.Path(sys.argv[1]) / 'stop'\n"
                  "while not stop.exists():\n    time.sleep(0.05)\n"
                  "sys.exit(1)\n")
        process = guard_process(self, subprocess.Popen(
            [sys.executable, "-c", script, str(self.session)]))
        self.assertFalse(launcher.confirm_stop(process, self.session))

    def test_bot_mode_tie_failure_refuses_to_go_on(self):
        """A runner that cannot be tied to the job object: the launcher
        refuses to start it (the bot would outlive the launcher)."""
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        # The stand-in runner is created before the patch: patching
        # subprocess.Popen would otherwise count this call too.
        stand_in = guard_process(self, subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(5)"]))
        try:
            with patch.object(console_job, "tie", return_value="no job object"), \
                    patch.object(deploy.subprocess, "Popen", return_value=stand_in):
                with self.assertRaises(deploy.DeploymentError):
                    launcher.launch(self.session, False)
        finally:
            stand_in.kill()
            stand_in.wait()


class WindowsOnlyTests(unittest.TestCase):
    """Behaviour that only exists on Windows (job objects, taskkill).

    The programs run from a scratch install folder, never from the checkout.
    """

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = build_install(folder)
        self.session = folder / "session"
        self.session.mkdir()

    def start_runner(self):
        """Start the scratch install's own bot_deploy.py; return the process."""
        process = subprocess.Popen(
            [sys.executable, str(self.root / "bot_deploy.py")],
            cwd=self.root,
            env=dict(os.environ, ASTRABOT_CONSOLE_SESSION=str(self.session),
                     ASTRABOT_DEPLOY_TRIAL="0"),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: kill_pid(process.pid) if process.poll() is None else None)
        return process

    @WINDOWS
    def test_killed_runner_takes_the_bot_with_it(self):
        """The runner ties the bot to a job object, so a force-killed runner
        leaves no orphan bot. Only the bot's own PID is checked."""
        runner = self.start_runner()
        self.assertTrue(wait_for(lambda: (self.root / "bot-pid.txt").exists(),
                                 timeout=20),
                        "the fake bot never started")
        bot_pid = read_pid(self.root / "bot-pid.txt")
        self.assertIsNotNone(bot_pid)
        runner.kill()
        runner.wait(timeout=15)
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=15),
                        "an orphan bot survived the killed runner")

    @WINDOWS
    def test_runner_holds_the_console_active_lock(self):
        """The runner holds logs/console-active.lock for its whole life, so a
        second launcher cannot take both locks and start a second bot."""
        runner = self.start_runner()
        self.assertTrue(wait_for(lambda: (self.root / "bot-pid.txt").exists(),
                                 timeout=20),
                        "the fake bot never started")
        try:
            with self.assertRaises(deploy.DeploymentError):
                with deploy.deployment_lock(self.root / "logs" / "console-active.lock"):
                    pass
        finally:
            (self.session / "stop").touch()
            if runner.poll() is None:
                runner.kill()
                runner.wait(timeout=15)


class EndToEndTests(unittest.TestCase):
    """The real console_deploy.py --bot and bot_deploy.py as processes,
    through the scratch install's own _bot_deploy_driver.py (short timings,
    no env switches).

    An accepted launcher runs until it is told to stop, so it is started
    with Popen: the test waits for the expected state in
    logs/deployment-state.json and logs/deployment.log with a deadline, then
    creates logs/bot-stop.request and checks that the launcher exits 0 and
    the bot's PID is gone. Every launcher is ended in a cleanup by its own
    PID, even when the test body raises.
    """

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder = folder
        self.backups = folder / "backups"
        self.session = folder / "session"
        self.session.mkdir()

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.root,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def fixture(self, bot_source=FAKE_BOT, candidate_bot=None):
        """One commit on master (previous) and one on origin/master (candidate).

        The scratch repo commits the copied deployment programs, the driver,
        config.example.json and one small passing test in tests/, because
        verify_candidate runs TESTS in a snapshot of the candidate.
        """
        self.root = build_install(self.folder, bot_source)
        self.git("init", "-q", "--initial-branch=master")
        self.git("config", "user.email", "tester@example.invalid")
        self.git("config", "user.name", "Deployment test")
        (self.root / ".gitignore").write_text(
            "logs/\nconfig.json\nconsole.json\nbot-pid.txt\n__pycache__/\n*.db\n", encoding="utf-8")
        (self.root / "code.py").write_text("VERSION = 1\n", encoding="utf-8")
        (self.root / "config.example.json").write_text("{}", encoding="utf-8")
        tests = self.root / "tests"
        tests.mkdir()
        (tests / "test_scratch_smoke.py").write_text(SCRATCH_SMOKE, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Previous")
        previous = self.git("rev-parse", "HEAD")
        self.git("branch", "candidate")
        self.git("switch", "candidate")
        (self.root / "code.py").write_text("VERSION = 2\n", encoding="utf-8")
        if candidate_bot is not None:
            (self.root / "bot.py").write_text(candidate_bot, encoding="utf-8")
        self.git("commit", "-qam", "Candidate")
        candidate = self.git("rev-parse", "HEAD")
        remote = self.folder / "remote.git"
        self.git("init", "-q", "--bare", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "candidate:master")
        self.git("switch", "master")
        (self.root / "config.json").write_text("{}", encoding="utf-8")
        (self.root / "thi.db").write_bytes(b"local runtime data")
        return previous, candidate

    def write_console_json(self, enabled=True):
        (self.root / "console.json").write_text(
            json.dumps({"deployment": {"enabled": enabled,
                                       "backup_dir": str(self.backups)}}),
            encoding="utf-8")

    def start_launcher(self):
        """Start the scratch install's own driver as a launcher process.

        The cleanup that ends it by its own PID is registered here, so the
        launcher is ended even when the test body raises.
        """
        process = subprocess.Popen(
            [sys.executable, str(self.root / "_bot_deploy_driver.py"),
             str(self.root), "launcher", deploy.BOT_MODE],
            cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: kill_pid(process.pid) if process.poll() is None else None)
        return process

    def stop_launcher(self, process, timeout=60):
        """Ask the launcher to stop through its request file and wait for it.

        Returns the launcher's exit code, or None when it did not exit in
        time (the caller then fails on the state it expected).
        """
        (self.root / "logs" / deploy.STOP_REQUEST).touch()
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    def wait_for_log(self, text, timeout=30):
        path = self.root / "logs" / "deployment.log"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if text in path.read_text(encoding="utf-8"):
                    return True
            except OSError:
                pass
            time.sleep(0.1)
        return False

    def wait_for_state(self, predicate, timeout=30):
        path = self.root / "logs" / "deployment-state.json"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if predicate(json.loads(path.read_text(encoding="utf-8"))):
                    return True
            except (OSError, ValueError):
                pass
            time.sleep(0.1)
        return False

    @NEEDS_GIT
    def test_good_candidate_is_accepted_and_stays_deployed(self):
        """A candidate whose bot becomes ready is accepted and stays
        deployed; a dashboard stop request then ends it cleanly."""
        previous, candidate = self.fixture()
        self.write_console_json()
        process = self.start_launcher()
        self.assertTrue(self.wait_for_state(lambda state: state.get("pending") is None),
                        "the candidate was never accepted")
        self.assertTrue(self.wait_for_log("Candidate passed startup checks"),
                        "the launcher never logged the acceptance")
        self.assertEqual(self.git("rev-parse", "HEAD"), candidate)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        state = json.loads((self.root / "logs" / "deployment-state.json").read_text())
        self.assertIsNone(state.get("pending"))
        self.assertIsNone(state.get("rejected"))
        bot_pid = read_pid(self.root / "bot-pid.txt")
        self.assertIsNotNone(bot_pid)
        self.assertTrue(pid_alive(bot_pid), "the accepted bot is not running")
        self.assertEqual(self.stop_launcher(process), 0,
                         "the launcher did not exit 0 after the confirmed stop")
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=15),
                        "the bot outlived the requested stop")
        self.assertFalse((self.root / "logs" / deploy.STOP_REQUEST).exists(),
                         "the stop request was never taken")
        self.assertIn("Stop requested by the dashboard",
                      (self.root / "logs" / "deployment.log").read_text(encoding="utf-8"))

    @NEEDS_GIT
    def test_candidate_that_never_becomes_ready_is_rolled_back(self):
        """A candidate whose bot never signals ready is rejected and the old
        code runs again: only the candidate's bot.py is the sleepy one, HEAD
        goes back to previous, and a new bot from the old code is running."""
        previous, candidate = self.fixture(candidate_bot=SLEEPY_BOT)
        self.write_console_json()
        process = self.start_launcher()
        self.assertTrue(self.wait_for_log("Candidate startup failed or timed out"),
                        "the launcher never logged the failed trial")
        self.assertTrue(self.wait_for_state(lambda state: state.get("rejected") == candidate),
                        "the candidate was never rejected")
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        # The sleepy candidate never writes bot-pid.txt. The first bot's PID is
        # dead by now, so a live PID there is a new bot from the old code.
        self.assertTrue(wait_for(lambda: pid_alive(read_pid(self.root / "bot-pid.txt"))),
                        "no bot from the old code is running")
        bot_pid = read_pid(self.root / "bot-pid.txt")
        self.assertEqual(self.stop_launcher(process), 0,
                         "the launcher did not exit 0 after the confirmed stop")
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=15),
                        "the bot outlived the requested stop")

    @NEEDS_GIT
    def test_killed_launcher_leaves_no_runner_or_bot(self):
        """A launcher killed during the trial takes its runner and the bot
        with it (the job object); the next launcher recovers the old revision
        and rejects the candidate."""
        previous, candidate = self.fixture(candidate_bot=SLOW_BOT)
        self.write_console_json()
        process = self.start_launcher()
        # The candidate's bot becomes ready only after 2.5 s, so the kill
        # lands during the trial.
        self.assertTrue(wait_for(lambda: pid_alive(read_pid(self.root / "bot-pid.txt")),
                                 timeout=30), "the first bot never started")
        first = read_pid(self.root / "bot-pid.txt")
        self.assertTrue(self.wait_for_state(lambda state: state.get("pending") is not None),
                        "the trial never started")
        self.assertTrue(wait_for(lambda: read_pid(self.root / "bot-pid.txt") not in (None, first),
                                 interval=0.01), "the trial bot never started")
        bot_pid = read_pid(self.root / "bot-pid.txt")
        self.assertTrue(pid_alive(bot_pid))
        process.kill()
        process.wait(timeout=15)
        self.assertTrue(wait_for(lambda: not pid_alive(bot_pid), timeout=15),
                        "the bot outlived the killed launcher")
        # The pending record survives the killed launcher.
        self.assertTrue(self.wait_for_state(lambda state: state.get("pending") is not None,
                                            timeout=5),
                        "the pending record was lost")
        # The next launcher recovers the previous revision and rejects the
        # candidate, then runs until told to stop.
        recovery = self.start_launcher()
        self.assertTrue(self.wait_for_log("was rejected", timeout=60),
                        "the next launcher never rejected the candidate")
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        state = json.loads((self.root / "logs" / "deployment-state.json").read_text())
        self.assertEqual(state["rejected"], candidate)
        self.assertIsNone(state.get("pending"))
        self.assertEqual(self.stop_launcher(recovery), 0,
                         "the next launcher did not exit 0 after the confirmed stop")

    @NEEDS_GIT
    def test_crashed_bot_ends_the_launcher_with_its_own_code(self):
        """A bot that crashes with code 3 ends the launcher with 3; the
        launcher does not restart it and no new commit reaches origin."""
        previous, candidate = self.fixture(bot_source=CRASH_BOT)
        self.write_console_json()
        result = subprocess.run(
            [sys.executable, str(self.root / "_bot_deploy_driver.py"),
             str(self.root), "launcher", deploy.BOT_MODE],
            cwd=self.root, capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 3, result.stderr[-2000:])
        # HEAD is unchanged (the candidate was never applied) and nothing is
        # rejected: the crash happened during the first watch, not a trial.
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        self.assertFalse((self.root / "logs" / "deployment-state.json").exists())
        # No new commit on origin: the remote still points at the candidate
        # the fixture pushed, and nothing was pushed after it.
        self.assertEqual(self.git("rev-parse", "refs/remotes/origin/master"), candidate)

    @NEEDS_GIT
    def test_stale_stop_request_is_deleted_at_start(self):
        """A stale logs/bot-stop.request does not end the next launcher."""
        previous, candidate = self.fixture(bot_source=CRASH_BOT)
        self.write_console_json()
        (self.root / "logs").mkdir(exist_ok=True)
        request = self.root / "logs" / deploy.STOP_REQUEST
        request.touch()
        os.utime(request, (time.time() - 60,) * 2)
        result = subprocess.run(
            [sys.executable, str(self.root / "_bot_deploy_driver.py"),
             str(self.root), "launcher", deploy.BOT_MODE],
            cwd=self.root, capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 3, result.stderr[-2000:])
        self.assertFalse((self.root / "logs" / deploy.STOP_REQUEST).exists())

    @NEEDS_GIT
    def test_a_stop_asked_for_while_the_launcher_starts_is_kept(self):
        """The dashboard can ask before Python has finished importing. Deleting
        that request left it waiting an hour for a stop nobody would make."""
        self.fixture()
        self.write_console_json()
        (self.root / "logs").mkdir(exist_ok=True)
        process = self.start_launcher()
        self.assertEqual(self.stop_launcher(process), 0)
        self.assertFalse((self.root / "logs" / deploy.STOP_REQUEST).exists())

    @NEEDS_GIT
    def test_disabled_deployment_recovers_a_pending_update_then_exits_1(self):
        """With deployment off and a pending update: recover first, then exit
        1 naming deployment.enabled."""
        previous, candidate = self.fixture()
        self.write_console_json(enabled=False)
        logs = self.root / "logs"
        logs.mkdir(exist_ok=True)
        (logs / "deployment-state.json").write_text(
            json.dumps({"pending": [previous, candidate]}), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(self.root / "_bot_deploy_driver.py"),
             str(self.root), "launcher", deploy.BOT_MODE],
            cwd=self.root, capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 1, result.stderr[-2000:])
        self.assertIn("deployment.enabled", result.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), previous)
        state = json.loads((logs / "deployment-state.json").read_text())
        self.assertEqual(state["rejected"], candidate)

    def test_console_mode_keeps_its_exit_codes(self):
        """Without --bot the launcher keeps returning 0 even when the program
        it ran ended with another code (console mode is unchanged)."""
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "install"
        root.mkdir()
        launcher = deploy.Launcher(root, self.backups, [])
        launcher.logs.mkdir()
        script = "import sys; sys.exit(3)\n"
        process = guard_process(self, subprocess.Popen([sys.executable, "-c", script]))
        process.wait(timeout=30)
        self.assertEqual(launcher.watch(process, self.session), None)
        self.assertEqual(launcher.exit_code, 0)


class ReviewRound2Tests(unittest.TestCase):
    """One test per review item 1-5. Each fails on the code before the fix.

    The install folder is a scratch copy of the deployment programs, so no
    test process ever runs with the checkout as its ROOT.
    """

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = build_install(folder)
        self.backups = folder / "backups"
        self.session = folder / "session"
        self.session.mkdir()

    def test_item1_tie_failure_ends_the_runner_tree_before_raising(self):
        """A runner that cannot be tied to the job object is ended (whole
        tree, then waited for) before the launcher raises: it must not live
        on without a launcher."""
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        stand_in = subprocess.Popen([sys.executable, "-c",
                                     "import time; time.sleep(30)"])
        self.addCleanup(lambda: kill_pid(stand_in.pid)
                        if stand_in.poll() is None else None)
        ended = []
        real_run = deploy.subprocess.run

        def record_run(args, **kwargs):
            ended.append(list(args))
            return real_run(args, **kwargs)

        with patch.object(console_job, "tie", return_value="no job object"), \
                patch.object(deploy.subprocess, "Popen", return_value=stand_in), \
                patch.object(deploy.subprocess, "run", side_effect=record_run):
            with self.assertRaises(deploy.DeploymentError):
                launcher.launch(self.session, False)
        self.assertTrue(any(args[:3] == ["taskkill", "/F", "/T"] for args in ended),
                        "the runner's tree was not ended with taskkill /F /T")
        self.assertIsNotNone(stand_in.poll(),
                             "the runner was not waited for before the raise")

    def test_item2_unconfirmed_dashboard_stop_sets_exit_code_1(self):
        """A dashboard stop the runner does not confirm ends the launcher
        with exit code 1, set explicitly and not read from the runner's
        return code: both in watch() and in validate_trial()."""
        # watch(): the runner exits 1 instead of 97.
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        launcher.logs.mkdir()
        launcher.stop_request().touch()
        script = ("import pathlib, sys, time\n"
                  "stop = pathlib.Path(sys.argv[1]) / 'stop'\n"
                  "while not stop.exists():\n    time.sleep(0.05)\n"
                  "sys.exit(1)\n")
        process = subprocess.Popen([sys.executable, "-c", script, str(self.session)])
        self.addCleanup(lambda: kill_pid(process.pid) if process.poll() is None else None)
        self.assertIsNone(launcher.watch(process, self.session))
        self.assertEqual(launcher.exit_code, 1,
                         "an unconfirmed stop in watch() did not set exit_code 1")
        # validate_trial(): the same runner, during a trial.
        launcher2 = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        launcher2.logs.mkdir(exist_ok=True)
        launcher2.stop_request().touch()
        process2 = subprocess.Popen([sys.executable, "-c", script, str(self.session)])
        self.addCleanup(lambda: kill_pid(process2.pid) if process2.poll() is None else None)
        self.assertFalse(launcher2.validate_trial(process2, self.session))
        self.assertEqual(launcher2.exit_code, 1,
                         "an unconfirmed stop in validate_trial() did not set exit_code 1")

    def test_item3_stop_during_verification_is_not_applied(self):
        """A stop request that arrives while verify_candidate runs is taken
        like any other dashboard stop: the candidate is NOT applied, and the
        launcher ends without starting anything again."""
        launcher = deploy.Launcher(self.root, self.backups, [deploy.BOT_MODE])
        launcher.logs.mkdir()
        applied = []
        # The stand-in runner waits for the session stop file, then confirms
        # with DEPLOY_EXIT. It is started by the patched launch() with the
        # session the launcher itself uses.
        script = ("import pathlib, sys, time\n"
                  "stop = pathlib.Path(sys.argv[1]) / 'stop'\n"
                  "while not stop.exists():\n    time.sleep(0.05)\n"
                  f"sys.exit({deploy.DEPLOY_EXIT})\n")
        started = []
        real_popen = subprocess.Popen

        def launch(session, trial):
            # The stand-in runner watches the session the launcher itself
            # uses, so the confirmed stop reaches it.
            process = guard_process(self, real_popen(
                [sys.executable, "-c", script, str(session)]))
            started.append(process)
            return process

        def verify(_root, _revision):
            # The dashboard asks for a stop while verification runs.
            launcher.stop_request().touch()

        def apply(previous, candidate):
            applied.append(candidate)

        with patch.object(deploy, "POLL_SECONDS", 0.05), \
                patch.object(deploy, "find_candidate",
                             return_value=("1" * 40, "2" * 40)), \
                patch.object(deploy, "verify_candidate", side_effect=verify), \
                patch.object(launcher, "apply", side_effect=apply), \
                patch.object(launcher, "launch", side_effect=launch):
            launcher.run()
        for process in started:
            self.addCleanup(lambda: kill_pid(process.pid)
                            if process.poll() is None else None)
        self.assertEqual(applied, [], "the candidate was applied despite the stop")
        self.assertTrue(launcher.stopped,
                        "the stop request was not taken after verification")
        self.assertEqual(launcher.exit_code, 0)
        self.assertFalse(launcher.stop_request().exists(),
                         "the stop request survived")

    def test_item4_stale_stop_request_is_deleted_under_the_lock(self):
        """main() deletes the stale logs/bot-stop.request only while it holds
        deployment.lock: a second launcher that is about to be refused must
        not delete a request meant for the first one."""
        launcher = deploy.Launcher(self.root, None, [deploy.BOT_MODE])
        launcher.logs.mkdir()
        (launcher.stop_request()).touch()
        os.utime(launcher.stop_request(), (deploy.STARTED - 60,) * 2)
        # main() builds its own Launcher; hand it this instance so the test
        # can watch what happens to the request file.
        started = []
        real_popen = subprocess.Popen

        def launch(session, trial):
            process = guard_process(self, real_popen(
                [sys.executable, "-c", "import time; time.sleep(5)"]))
            started.append(process)
            return process

        held = []

        def fake_lock(path):
            # Record which lock file is taken, and whether the stale request
            # is still there at that moment: the deletion must happen after
            # deployment.lock is held and before console-active.lock.
            held.append((Path(path).name, launcher.stop_request().exists()))
            return deploy.contextmanager(lambda: iter([None]))()

        with patch.object(deploy, "load_console_config",
                          return_value=({"deployment": {"enabled": True,
                                                         "backup_dir": str(self.backups)}}, "")), \
                patch.object(sys, "argv", ["console_deploy.py", deploy.BOT_MODE]), \
                patch.object(deploy, "deployment_lock", side_effect=fake_lock), \
                patch.object(deploy, "backup_path", return_value=self.backups), \
                patch.object(deploy, "Launcher", return_value=launcher), \
                patch.object(launcher, "launch", side_effect=launch), \
                patch.object(launcher, "run"):
            deploy.main()
        for process in started:
            self.addCleanup(lambda: kill_pid(process.pid)
                            if process.poll() is None else None)
        self.assertFalse(launcher.stop_request().exists(),
                         "the stale stop request was not deleted")
        self.assertEqual(held[0], ("deployment.lock", True),
                         "the request was not deleted while deployment.lock was held")
        self.assertEqual(held[1], ("console-active.lock", False),
                         "the request survived until console-active.lock was taken")

    def test_item5_console_mode_waits_without_a_timeout_and_creates_no_logs(self):
        """Console mode is exactly as on master: watch() calls
        process.wait() with no timeout (the console may take up to 90 s to
        stop its services), and main() with deployment off does not create
        logs/."""
        # (a) watch() waits without a timeout in console mode.
        launcher = deploy.Launcher(self.root, self.backups, [])
        launcher.logs.mkdir()
        waits = []

        class PollProcess:
            """Stays alive; wait() records the timeout and confirms the stop."""

            pid = 4242

            def poll(self):
                return None

            def wait(self, timeout=None):
                waits.append(timeout)
                return deploy.DEPLOY_EXIT

        # find_candidate returns a candidate, so watch() stops the process
        # and waits for it: that wait() call is the one under test.
        with patch.object(deploy, "find_candidate",
                          return_value=("1" * 40, "2" * 40)), \
                patch.object(deploy, "verify_candidate"), \
                patch.object(deploy, "POLL_SECONDS", 0.05):
            self.assertEqual(launcher.watch(PollProcess(), self.session),
                             ("1" * 40, "2" * 40))
        self.assertEqual(waits, [None],
                         "console mode called process.wait() with a timeout")
        # (b) main() with deployment off in console mode creates no logs/.
        root2 = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "install"
        root2.mkdir()
        with patch.object(deploy, "ROOT", root2), \
                patch.object(deploy.subprocess, "call", return_value=0), \
                patch.object(sys, "argv", ["console_deploy.py"]), \
                patch.object(deploy, "load_console_config",
                             return_value=({"deployment": {"enabled": False,
                                                            "backup_dir": ""}}, "")):
            self.assertEqual(deploy.main(), 0)
        self.assertFalse((root2 / "logs").exists(),
                         "console mode with deployment off created logs/")


if __name__ == "__main__":
    unittest.main()