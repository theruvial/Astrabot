"""Headless bot-only runner for guarded deployment (``console_deploy.py --bot``).

The console (``astra_console.py``) supervises the bot and its sibling
services. This runner does the same job for the bot alone, for hosts that
start Astrabot without the console window (a dashboard helper). It is
started by ``console_deploy.Launcher`` like the console is: with
``ASTRABOT_CONSOLE_SESSION`` set and ``ASTRABOT_DEPLOY_TRIAL=1`` during a
candidate trial. Everything around it is unchanged: the launcher verifies
candidates, backs up, fast-forwards, waits ``HEALTH_SECONDS`` for readiness
(``bot.py`` writes ``session/bot-ready`` itself), and owns restarts.

What it does:

* runs ``bot.py`` as a child process with its output written straight into
  ``logs/bot.log`` (no pipe, so a child the bot leaves behind cannot stall
  it) and every start/stop to ``logs/crashes.log``;
* during a trial it does what ``astra_console.deployment_tick`` does: every
  ``READY_POLL_SECONDS`` it rewrites ``session/ready`` from
  ``session/bot-ready`` while the bot that wrote it is still running, and
  removes it otherwise, until ``session/accepted`` exists;
* watches the session ``stop`` file and ends the bot's whole tree, then
  exits ``DEPLOY_EXIT`` (97) when the deployment asked for it and the bot
  is confirmed ended, whatever the bot's own exit code;
* ties the bot to a Windows job object (``console_job.tie``), so a killed
  or crashed runner takes the bot with it and leaves nothing orphaned;
* holds ``logs/console-active.lock`` for its whole life, like the console,
  so a second launcher cannot take both locks and start a second bot;
* never restarts the bot itself: an unasked exit ends the runner with the
  bot's exit code, and the launcher decides (its existing relaunch and
  rejected-candidate rules apply unchanged).

What it does not do: no Tk console, no absLogin, wiki backend, classifier,
Librarian, remote feed or added services, no port clearing, no watchdog, no
``Pull + Restart``. Those stay the console's job; this runner is only for
bot-only hosts.
"""

import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path

import console_deploy
import console_job

ROOT = Path(__file__).resolve().parent
NO_WINDOW = console_deploy.NO_WINDOW
STOP_POLL_SECONDS = 0.5
READY_POLL_SECONDS = 0.5
STOP_GRACE_SECONDS = 30
TASKKILL_TIMEOUT = 15


def _kill_tree(proc):
    """End the bot and everything it spawned, then wait for it.

    The same as ``astra_console.Supervisor._kill``: ``taskkill /F /T`` ends
    the whole tree at once (a process started with ``CREATE_NO_WINDOW``
    ignores the window message ``taskkill`` without ``/F`` sends, so a
    graceful ask never confirms), and ``proc.kill()`` is the fallback.
    Returns True when the bot is confirmed ended.
    """
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, stdin=subprocess.DEVNULL,
                       creationflags=NO_WINDOW, timeout=TASKKILL_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=STOP_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        return False
    return True


def _record(logs, text):
    with (logs / "crashes.log").open("a", encoding="utf-8") as handle:
        handle.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}\n")


@contextmanager
def _active_lock(path):
    """Hold ``logs/console-active.lock`` for the runner's whole life.

    The console takes the same lock (the bottom of ``astra_console.py``)
    through ``console_deploy.deployment_lock``, which is used here on
    Windows instead of duplicating its msvcrt logic. Elsewhere fcntl
    stands in, so the runner can be exercised in tests.
    """
    if os.name == "nt":
        with console_deploy.deployment_lock(path):
            yield
        return
    with path.open("ab") as lock:
        import fcntl
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise console_deploy.DeploymentError(
                "Another managed console or launcher is still open.") from exc
        yield


def run_bot(root=ROOT):
    """Run the bot until the deployment asks for a stop or the bot exits.

    Returns the process exit code: ``console_deploy.DEPLOY_EXIT`` (97) when
    the session ``stop`` file asked for it and the bot is confirmed ended,
    whatever the bot's own exit code; the bot's own exit code otherwise.
    Never restarts the bot: the launcher owns restarts (exactly one owner).
    """
    root = Path(root)
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    session = console_deploy.session_path()
    if session is None:
        raise console_deploy.DeploymentError(
            "The bot-only runner needs a launcher session (ASTRABOT_CONSOLE_SESSION).")
    trial = os.environ.get(console_deploy.TRIAL_ENV) == "1"

    with _active_lock(logs / "console-active.lock"):
        stop_asked = threading.Event()
        lock = threading.Lock()
        state = {"proc": None, "closing": False}

        def request_stop():
            """The deployment asked for a stop: end the bot now.

            Like ``astra_console.Supervisor._run_once``: the flag is set
            under the same lock the start takes, so a stop that arrives
            before, during or after ``Popen`` is never lost — whoever gets
            the lock second stops the bot.
            """
            stop_asked.set()
            with lock:
                proc = state["proc"]
                closing = state["closing"]
                state["closing"] = True
            if proc is not None:
                _kill_tree(proc)
            return closing

        def watch_stop():
            while not stop_asked.wait(STOP_POLL_SECONDS):
                if (session / "stop").exists():
                    request_stop()
                    return

        def ready_tick():
            """What ``astra_console.deployment_tick`` does during a trial.

            While the bot that wrote ``session/bot-ready`` is still running,
            keep ``session/ready`` fresh (the launcher checks the PID and a
            modification time under 2 s old); remove it otherwise. Stops once
            ``session/accepted`` exists.
            """
            while not stop_asked.wait(READY_POLL_SECONDS):
                if (session / "accepted").exists():
                    with suppress(PermissionError):
                        (session / "ready").unlink(missing_ok=True)
                    return
                proc = state["proc"]
                try:
                    pid = (session / "bot-ready").read_text(encoding="ascii")
                except OSError:
                    pid = ""
                # The launcher reads this file at the same moment. A refused
                # write must not end this thread and fail a healthy candidate.
                with suppress(PermissionError):
                    if (proc is not None and proc.poll() is None
                            and pid and pid == str(proc.pid)):
                        (session / "ready").write_text(pid, encoding="ascii")
                    else:
                        (session / "ready").unlink(missing_ok=True)

        watcher = threading.Thread(target=watch_stop, daemon=True)
        watcher.start()
        if trial:
            ready = threading.Thread(target=ready_tick, daemon=True)
            ready.start()

        # A stale reload request from a previous bot would be acted on by the
        # new one (as BotSupervisor._before_start does in the console).
        (logs / "reload_cog.flag").unlink(missing_ok=True)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        _record(logs, "Starting bot (bot-only runner)")
        try:
            # The bot's output goes straight into logs/bot.log: no pipe, so a
            # child the bot leaves behind cannot hold the runner open.
            with (logs / "bot.log").open("ab") as log:
                proc = subprocess.Popen([sys.executable, "-u", "bot.py"], cwd=root,
                                        env=env, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=NO_WINDOW)
                problem = console_job.tie(proc)
                if problem:
                    # The bot would outlive the runner: stop it and fail, in
                    # every mode (the console does this during a trial).
                    _record(logs, f"The bot cannot be tied to the runner: {problem}")
                    _kill_tree(proc)
                    code = 1
                else:
                    with lock:
                        orphan = state["closing"]
                        if orphan:
                            _kill_tree(proc)
                        else:
                            state["proc"] = proc
                    if orphan:
                        proc.wait()
                        _record(logs, "The bot was stopped as it started (stop requested).")
                        code = console_deploy.DEPLOY_EXIT
                    else:
                        code = proc.wait()
        except OSError as exc:
            _record(logs, f"The bot could not start: {exc}")
            code = 1
        _record(logs, f"Bot stopped, exit code {code}")
        stop_asked.set()  # let the watcher and ready threads end
        watcher.join(timeout=5)
        if trial:
            ready.join(timeout=5)
        if (session / "stop").exists():
            # The deployment asked for the stop: confirm it, like the console.
            # 97 when the bot is confirmed ended (however it exited), 1 only
            # when it could not be confirmed ended.
            proc = state["proc"]
            if proc is not None and proc.poll() is None:
                return console_deploy.DEPLOY_EXIT if _kill_tree(proc) else 1
            return console_deploy.DEPLOY_EXIT
        return code


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        print(f"Usage: {Path(sys.argv[0]).name} (no arguments; started by "
              "console_deploy.py --bot)", file=sys.stderr)
        return 2
    try:
        return run_bot()
    except console_deploy.DeploymentError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())