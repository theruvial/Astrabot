"""Tests for astra_console.py and the cog reload it triggers.

Run from the repo root:  python -m unittest discover -s tests -v
The supervisor tests run a small fake bot, no Discord token needed.
"""

import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import astra_console
from astra_console import BotSupervisor, Supervisor, route_line
from cogs import moderation


class RouteLineTests(unittest.TestCase):
    def test_site_loggers_go_to_site(self):
        self.assertEqual(route_line("[2026-11-05 21:00:00] [INFO    ] aiohttp.access: GET /"), "site")
        self.assertEqual(route_line("[2026-11-05 21:00:00] [WARNING ] audiobooks.web: x"), "site")
        self.assertEqual(route_line("[2026-11-05 21:00:00] [INFO    ] portfolio: CV check: unchanged"), "portfolio")

    def test_agent_chatter_goes_to_the_agent_pane(self):
        head = "[2026-11-28 11:56:34] [INFO    ] "
        for line in ("golurk_agent: HA discord:1: 2 tool calls, 0 actions, 4.0 s",
                     "ha_agent.agent: claimed a device action", "ha_agent.timers: fired",
                     "homeassistant: Home Assistant agent ready",
                     'httpx2: HTTP Request: POST http://192.168.4.29:8080/v1/chat/completions',
                     'httpx: HTTP Request: POST http://127.0.0.1:11434/api/chat',
                     "primp: response: https://html.duckduckgo.com/html/ 200",
                     "ddgs.ddgs: searching"):
            self.assertEqual(route_line(head + line), "agent", line)

    def test_names_that_only_look_like_the_agent_stay_in_the_bot_pane(self):
        head = "[2026-11-28 11:56:34] [INFO    ] "
        for line in ("discord.app_commands.tree: Ignoring exception in command 'ha reload'",
                     "golurk_agents: x", "httpxyz: x", "selfupdate: golurk_agent changed"):
            self.assertNotEqual(route_line(head + line), "agent", line)
        self.assertEqual(route_line("Loaded extension cogs.golurk_agent", "agent"), "bot")
        self.assertEqual(route_line("golurk_agent reloaded from the console", "agent"), "bot")

    def test_a_chained_agent_traceback_stays_in_one_pane(self):
        trace = ["[2026-11-28 11:00:00] [ERROR   ] golurk_agent: Golurk-Agent failed (c)",
                 "Traceback (most recent call last):",
                 '  File "agent.py", line 1, in chat',
                 "    raise TimeoutError",
                 "TimeoutError",
                 "",
                 "The above exception was the direct cause of the following exception:",
                 "",
                 "Traceback (most recent call last):",
                 '  File "agent.py", line 2, in chat',
                 "ha_agent.agent.LLMError: Model server isn't reachable",
                 "",
                 "During handling of the above exception, another exception occurred:",
                 "",
                 "discord.errors.NotFound: 404 Not Found",
                 "asyncio.exceptions.CancelledError"]
        pane, panes = "bot", []
        for line in trace:
            pane = route_line(line, pane)
            panes.append(pane)
        self.assertEqual(panes, ["agent"] * len(trace))

    def test_the_agent_panes_restart_reloads_the_agent_cog(self):
        said, tmp = [], tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        bot = BotSupervisor(lambda pane, line: said.append((pane, line)), root=tmp.name,
                            command=[sys.executable, "-c", "pass"])
        self.assertFalse(bot.reload_agent())             # no bot running
        self.assertEqual(said[-1][0], "agent")
        bot.flag.parent.mkdir(parents=True, exist_ok=True)
        bot._proc = object()
        self.assertTrue(bot.reload_agent())
        self.assertEqual(bot.flag.read_text(encoding="utf-8"), "golurk_agent")
        self.assertIn("Agent reload requested.", said[-1][1])
        bot._proc = None

    def test_other_loggers_and_prints_go_to_bot(self):
        self.assertEqual(route_line("[2026-11-05 21:00:00] [INFO    ] discord.client: x", "site"), "bot")
        self.assertEqual(route_line("Logged in as Astrabot", "site"), "bot")

    def test_traceback_follows_the_line_above(self):
        self.assertEqual(route_line("Traceback (most recent call last):", "site"), "site")
        self.assertEqual(route_line('  File "x.py", line 1', "site"), "site")
        self.assertEqual(route_line("RuntimeError: boom", "site"), "site")


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lines = []
        self.supervisor = None

    def tearDown(self):
        if self.supervisor is not None:
            self.supervisor.shutdown()
        self.tmp.cleanup()

    def run_bot(self, source):
        (self.root / "bot.py").write_text(source, encoding="utf-8")
        self.supervisor = BotSupervisor(
            lambda stream, line: self.lines.append((stream, line)),
            root=self.root, command=[sys.executable, "-u", "bot.py"], restart_delay=0)
        self.supervisor.start()

    def wait_for(self, condition, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.05)
        self.fail(f"timed out; lines: {self.lines}")

    def saw(self, text):
        return any(text in line for _, line in self.lines)

    def crash_log(self):
        path = self.root / "logs" / "crashes.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def test_output_arrives_while_running_and_emoji_survive(self):
        self.run_bot('import time\nprint("Book Club \\U0001F4DA")\ntime.sleep(60)\n')
        self.wait_for(lambda: self.saw("Book Club \U0001F4DA"))
        self.assertIn("Running", self.supervisor.status())
        log = (self.root / "logs" / "bot.log").read_text(encoding="utf-8")
        self.assertIn("Book Club \U0001F4DA", log)

    def test_clean_exit_stays_stopped(self):
        self.run_bot('print("bye")\n')
        self.wait_for(lambda: "exit code 0" in self.crash_log())
        time.sleep(0.3)
        self.assertEqual(self.crash_log().count("Starting bot"), 1)

    def test_gives_up_after_five_crashes(self):
        self.run_bot('raise SystemExit(3)\n')
        self.wait_for(lambda: "not restarting" in self.crash_log())
        self.assertEqual(self.crash_log().count("Starting bot"), 5)

    def test_manual_restart_is_not_a_crash(self):
        self.run_bot('import time\nprint("up")\ntime.sleep(60)\n')
        self.wait_for(lambda: self.saw("up"))
        self.supervisor.restart()
        self.wait_for(lambda: self.crash_log().count("Starting bot") == 2)
        self.assertFalse(self.saw("Crash 1"))

    def test_shutdown_during_a_start_leaves_no_orphan(self):
        # shutdown() landing between the spawn and _proc being set used to find
        # no process, so the new bot ran on with nothing to stop it.
        spawned = []

        class Racy(Supervisor):
            def _spawn(self, env):
                proc = super()._spawn(env)
                spawned.append(proc)
                self.shutdown_flags_only()
                return proc

            def shutdown_flags_only(self):
                with self._lock:  # what shutdown() does, minus the join
                    self._closing = True
                    self._want_running = False
                    assert self._proc is None
                self._wake.set()

        (self.root / "logs").mkdir()
        sup = Racy(lambda *_: None, "racy", self.root,
                   [sys.executable, "-c", "import time; time.sleep(60)"], self.root / "logs")
        started = time.monotonic()
        sup._run()  # returns once it sees _closing
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(len(spawned), 1)
        self.assertIsNotNone(spawned[0].poll(), "the started process is still running")
        self.assertIsNone(sup._proc)

    def test_reload_site_refused_when_bot_is_down(self):
        self.run_bot('print("bye")\n')
        self.wait_for(lambda: "exit code 0" in self.crash_log())
        self.assertFalse(self.supervisor.reload_site())
        self.assertFalse(self.supervisor.flag.exists())

    def test_reload_site_writes_cog_name(self):
        self.run_bot('import time\nprint("up")\ntime.sleep(60)\n')
        self.wait_for(lambda: self.saw("up"))
        self.assertTrue(self.supervisor.reload_site())
        self.assertEqual(self.supervisor.flag.read_text(encoding="utf-8"), "audiobooks")


class WikiSupervisorTests(unittest.TestCase):
    def test_wiki_is_launched_from_the_checkout_next_to_astrabot(self):
        checkout = astra_console.ROOT.parent / "Aboard-the-Astra-Wiki"
        self.assertEqual(astra_console.WIKI_DIR, checkout)
        service = astra_console.wiki_supervisor(lambda stream, line: None)
        self.assertEqual(service.cwd, checkout / "Tools" / "wiki" / "backend")

    def test_output_goes_to_its_own_pane_and_log(self):
        lines = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "server.py").write_text(
                'print("Traceback lookalike [INFO    ] audiobooks: x")\n', encoding="utf-8")
            wiki = Supervisor(lambda stream, line: lines.append((stream, line)), "wiki",
                              root, [sys.executable, "-u", "server.py"], root / "logs")
            wiki.start()
            deadline = time.monotonic() + 30
            while not any("exit code 0" in line for _, line in lines):
                self.assertLess(time.monotonic(), deadline, lines)
                time.sleep(0.05)
            wiki.shutdown()
            self.assertEqual({stream for stream, _ in lines}, {"wiki"})
            self.assertIn("lookalike", (root / "logs" / "wiki.log").read_text(encoding="utf-8"))


class AbsLoginSupervisorTests(unittest.TestCase):
    def test_runs_app_py_from_the_abslogin_folder(self):
        service = astra_console.abslogin_supervisor(lambda stream, line: None)
        self.assertEqual(service.cwd, astra_console.ABSLOGIN_DIR)
        self.assertEqual(service.command[-1], "app.py")
        self.assertEqual(service.name, "absLogin")

    def test_abslogin_is_found_next_to_astrabot_not_on_a_fixed_drive(self):
        # 2026-12-09: both repos moved off Google Drive; a fixed G: path would
        # have kept starting the old copy.
        self.assertEqual(astra_console.ABSLOGIN_DIR,
                         astra_console.ROOT.parent / "absLogin")

    def test_no_console_file_names_google_drive(self):
        root = Path(astra_console.__file__).resolve().parent
        for name in ("astra_console.py", "console_deploy.py", "console_services.py",
                     "console_strata.py", "startBot.bat", "startConsole.bat"):
            text = (root / name).read_text(encoding="utf-8", errors="replace")
            self.assertNotIn("My Drive", text, name)

    def test_restart_is_refused_if_it_never_started(self):
        lines = []
        service = astra_console.abslogin_supervisor(lambda stream, line: lines.append(line))
        service.restart()
        self.assertTrue(any("not found" in line for line in lines))


class DecisionLineTests(unittest.TestCase):
    def test_real_classifier_log_lines_trigger_a_fetch(self):
        for line in (
            "2026-11-10 00:02:07,325 INFO   #1 [review 0.76 model_regex_disagreement] Modules should have 2 to 3 hp -- leans task",
            "2026-11-10 00:02:07,325 INFO   #12 [auto_task 0.99 none] Add HP bar",
            "2026-11-10 00:02:07,325 INFO   #3 [auto_drop 0.01 below_review_floor] lol",
            "  #4 [review 0.5 x] y",
            "[11:57:33] Starting classifier.",
            "2026-11-10 11:57:50,100 INFO Classifier service listening on 127.0.0.1:13383, model C:\\x, loaded=True",
        ):
            self.assertTrue(astra_console.should_fetch_decisions(line), line)

    def test_other_lines_do_not(self):
        for line in (
            "2026-11-10 00:02:07,326 INFO     reason: model says task",
            "2026-11-10 00:02:07,325 INFO classify: 'x' -> 1 piece(s)",
            "127.0.0.1 - \"POST /classify HTTP/1.1\" 200 -",
            "Batches: 100%|##########| 1/1 [00:00<00:00, 7.10it/s]",
        ):
            self.assertFalse(astra_console.should_fetch_decisions(line), line)


class WatchdogAlertTests(unittest.IsolatedAsyncioTestCase):
    def test_the_console_leaves_a_dm_for_the_bot(self):
        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "watchdog_alert.flag"
            astra_console.write_watchdog_alert(flag, ["classifier", "wiki"])
            text = flag.read_text(encoding="utf-8")
            self.assertIn("classifier, wiki", text)
            self.assertIn("3 times in the last hour", text)
            self.assertFalse(flag.with_suffix(".tmp").exists())

    async def test_the_bot_dms_its_owner_once_and_deletes_the_flag(self):
        sent = []

        class Owner:
            async def send(self, text):
                sent.append(text)

        class Bot:
            def __init__(self):
                self.asked = []

            async def fetch_user(self, user_id):
                self.asked.append(user_id)
                return Owner()

        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "watchdog_alert.flag"
            flag.write_text("the watchdog gave up", encoding="utf-8")
            bot = Bot()
            cog = moderation.Moderation(bot)
            with mock.patch.object(moderation, "ALERT_FLAG", flag):
                await cog._check_alert_flag()
                await cog._check_alert_flag()
            self.assertEqual(sent, ["the watchdog gave up"])
            # The configured person, never the application's (team) owner.
            self.assertEqual(bot.asked, [151408413744693248])
            self.assertFalse(flag.exists())


class RestartBudgetTests(unittest.TestCase):
    def test_allows_three_restarts_an_hour_then_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.json"
            for step in range(3):
                self.assertTrue(astra_console.restart_allowed(path, now=1000 + step, record=True))
            self.assertFalse(astra_console.restart_allowed(path, now=1010, record=True))

    def test_old_restarts_stop_counting_after_an_hour(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.json"
            for step in range(3):
                astra_console.restart_allowed(path, now=1000 + step, record=True)
            self.assertTrue(astra_console.restart_allowed(path, now=1000 + 3601, record=True))

    def test_a_missing_or_broken_history_file_means_allowed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.json"
            self.assertTrue(astra_console.restart_allowed(path, record=True))
            path.write_text("not json", encoding="utf-8")
            self.assertTrue(astra_console.restart_allowed(path, record=True))


class WatchdogTests(unittest.TestCase):
    class Fake:
        def __init__(self, name, lost=False):
            self.name, self.lost = name, lost

        def is_lost(self):
            return self.lost

    def test_trips_after_two_bad_checks_in_a_row_with_the_lost_names(self):
        seen = []
        services = [self.Fake("bot"), self.Fake("wiki", lost=True)]
        dog = astra_console.Watchdog(services, seen.append)
        dog.check()
        self.assertEqual(seen, [])
        dog.check()
        self.assertEqual(seen, [["wiki"]])

    def test_one_bad_check_then_a_good_one_does_not_trip(self):
        seen = []
        wiki = self.Fake("wiki", lost=True)
        dog = astra_console.Watchdog([wiki], seen.append)
        dog.check()
        wiki.lost = False
        dog.check()
        wiki.lost = True
        dog.check()
        self.assertEqual(seen, [])

    def test_trips_only_once(self):
        seen = []
        dog = astra_console.Watchdog([self.Fake("bot", lost=True)], seen.append)
        for _ in range(5):
            dog.check()
        self.assertEqual(len(seen), 1)

    def test_a_supervisor_is_lost_only_when_started_and_its_thread_died(self):
        sup = Supervisor(lambda *a: None, "classifier", ".", ["x"], tempfile.gettempdir())
        self.assertFalse(sup.is_lost())  # never started: not lost, just absent
        sup._started = True
        sup._thread = types.SimpleNamespace(is_alive=lambda: False)
        self.assertTrue(sup.is_lost())
        sup._closing = True  # a deliberate shutdown is not a loss
        self.assertFalse(sup.is_lost())

    def test_listening_pids_reads_netstat_for_any_local_address(self):
        output = (
            "  TCP    127.0.0.1:13383        0.0.0.0:0              LISTENING       54292\n"
            "  TCP    127.0.0.1:13382        0.0.0.0:0              LISTENING       100888\n"
            "  TCP    127.0.0.1:13383        127.0.0.1:50000        ESTABLISHED     54292\n"
            "  TCP    0.0.0.0:13380          0.0.0.0:0              LISTENING       777\n"
            "  TCP    0.0.0.0:8080           0.0.0.0:0              LISTENING       999\n")
        self.assertEqual(astra_console.listening_pids(output, (13383, 13382, 13380)),
                         [777, 54292, 100888])

    def test_relaunch_command_waits_then_starts_with_the_watchdog_on(self):
        command = astra_console.relaunch_command("C:/py/pythonw.exe", "C:/bot/astra_console.py", delay=7)
        self.assertIn("ping -n 8", command)
        self.assertIn("--watchdog", command)
        self.assertIn("astra_console.py", command)


class PortClearingTests(unittest.TestCase):
    def run_once(self, **kwargs):
        with tempfile.TemporaryDirectory() as folder:
            said = []
            sup = Supervisor(lambda stream, line: said.append(line), "svc", folder,
                             [sys.executable, "-c", "print('hi')"], folder, **kwargs)
            return sup, said

    def test_every_start_clears_the_service_port_first(self):
        with tempfile.TemporaryDirectory() as folder:
            sup = Supervisor(lambda *a: None, "classifier", folder,
                             [sys.executable, "-c", "print('hi')"], folder, ports=(13383,))
            with mock.patch.object(astra_console, "kill_listeners", return_value=[4242]) as kill:
                sup._run_once()
            kill.assert_called_once_with((13383,))

    def test_a_service_without_ports_checks_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            sup = Supervisor(lambda *a: None, "x", folder,
                             [sys.executable, "-c", "print('hi')"], folder)
            with mock.patch.object(astra_console, "kill_listeners") as kill:
                sup._run_once()
            kill.assert_not_called()

    def test_a_failing_port_check_does_not_stop_the_start(self):
        said = []
        with tempfile.TemporaryDirectory() as folder:
            sup = Supervisor(lambda stream, line: said.append(line), "wiki", folder,
                             [sys.executable, "-c", "print('hi')"], folder, ports=(13382,))
            with mock.patch.object(astra_console, "kill_listeners", side_effect=OSError("no netstat")):
                code = sup._run_once()
        self.assertEqual(code, 0)
        self.assertTrue(any("Could not check ports" in line for line in said))

    def test_each_service_owns_its_port(self):
        emit = lambda *a: None
        self.assertEqual(astra_console.classifier_supervisor(emit).ports, (13383,))
        self.assertEqual(astra_console.wiki_supervisor(emit).ports, (13382,))
        self.assertEqual(astra_console.abslogin_supervisor(emit).ports, (13381,))
        self.assertEqual(BotSupervisor(emit).ports, (13380, 13384))


class PullTests(unittest.TestCase):
    def pull(self, returncode):
        result = types.SimpleNamespace(returncode=returncode, stdout="ok", stderr="")
        lines = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(astra_console, "ABSLOGIN_DIR", Path(tmp)), \
                mock.patch.object(astra_console, "WIKI_DIR", Path(tmp)), \
                mock.patch.object(astra_console.subprocess, "run", return_value=result) as run:
            supervisor = BotSupervisor(lambda stream, line: lines.append(line), root=tmp)
            return supervisor.pull_latest(), run, lines

    def test_pulls_all_three_repos_fast_forward_only(self):
        ok, run, _ = self.pull(0)
        self.assertTrue(ok)
        self.assertEqual(run.call_count, 3)
        for call in run.call_args_list:
            self.assertIn("--ff-only", call.args[0])

    def test_reports_failure(self):
        ok, _, lines = self.pull(1)
        self.assertFalse(ok)
        self.assertTrue(any("Pull failed" in line for line in lines))


class PullAndRestartTests(unittest.TestCase):
    def run_with(self, pulled):
        bot = mock.Mock()
        bot.pull_latest.return_value = pulled
        wiki = mock.Mock()
        return astra_console.pull_and_restart(bot, [bot, wiki]), bot, wiki

    def test_restarts_everything_after_a_good_pull(self):
        ok, bot, wiki = self.run_with(True)
        self.assertTrue(ok)
        bot.restart.assert_called_once()
        wiki.restart.assert_called_once()

    def test_failed_pull_restarts_nothing(self):
        ok, bot, wiki = self.run_with(False)
        self.assertFalse(ok)
        bot.restart.assert_not_called()
        wiki.restart.assert_not_called()


class ReloadFlagTests(unittest.IsolatedAsyncioTestCase):
    async def test_flag_reloads_the_named_cog_once(self):
        calls = []

        async def reload_extension(name):
            calls.append(name)

        bot = types.SimpleNamespace(reload_extension=reload_extension)
        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "reload_cog.flag"
            flag.write_text("audiobooks", encoding="utf-8")
            with mock.patch.object(moderation, "RELOAD_FLAG", flag):
                cog = moderation.Moderation(bot)
                await cog._check_reload_flag()
                await cog._check_reload_flag()  # flag consumed: no second reload
            self.assertFalse(flag.exists())
        self.assertEqual(calls, ["cogs.audiobooks"])


if __name__ == "__main__":
    unittest.main()
