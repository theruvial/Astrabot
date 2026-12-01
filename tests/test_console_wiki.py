"""Tests for console_wiki.py and the console's wiki backend supervisor.

Everything is made up and lives in temp folders. The supervisor tests run a
stand-in program, never the real backend, and clear no ports.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import astra_console
import console_services
import console_wiki

TWO_TASKS = b'[{"title": "Made-up task"}, {"title": "Another made-up task"}]\n'
ONE_TASK = b'[{"title": "Newer made-up task"}]\n'
# A stand-in backend: says which task list it was handed, then exits cleanly.
STAND_IN = [sys.executable, "-c",
            "import os; print('TASKS_PATH=' + os.environ.get('TASKS_PATH', '(unset)'))"]


class FolderCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.old = self.folder / "checkout" / "data" / "tasks.json"
        self.new = self.folder / "kept" / "tasks.json"
        self.record = self.folder / "state" / "moved.json"
        self.old.parent.mkdir(parents=True)

    def prepare(self, tasks_file=None):
        setting = {"tasks_file": str(self.new) if tasks_file is None else tasks_file}
        return console_wiki.prepare_task_list(setting, self.old, self.record)


class PrepareTaskListTests(FolderCase):
    def test_a_blank_setting_leaves_everything_alone(self):
        self.old.write_bytes(TWO_TASKS)
        self.assertEqual(self.prepare(""), (None, ""))
        self.assertFalse(self.new.exists())
        self.assertFalse(self.record.exists())

    def test_the_first_start_copies_the_list_and_keeps_the_original(self):
        self.old.write_bytes(TWO_TASKS)
        target, note = self.prepare()
        self.assertEqual(target, self.new)
        self.assertEqual(self.new.read_bytes(), TWO_TASKS)
        self.assertEqual(self.old.read_bytes(), TWO_TASKS)
        self.assertIn("2 tasks", note)
        self.assertEqual(list(self.new.parent.iterdir()), [self.new])  # no temp files

    def test_an_existing_new_list_is_never_overwritten_by_the_old_one(self):
        self.old.write_bytes(TWO_TASKS)
        self.new.parent.mkdir()
        self.new.write_bytes(ONE_TASK)
        target, note = self.prepare()
        self.assertEqual(target, self.new)
        self.assertEqual(self.new.read_bytes(), ONE_TASK)
        self.assertIn("1 task", note)

    def test_a_damaged_old_list_stops_the_start_instead_of_being_copied(self):
        for damaged in (b"", b"{not json", b'{"tasks": []}', b"\xef\xbb\xbf[]"):
            with self.subTest(damaged=damaged):
                self.old.write_bytes(damaged)
                with self.assertRaises(console_wiki.TaskListError):
                    self.prepare()
                self.assertFalse(self.new.exists())
                self.assertEqual(self.old.read_bytes(), damaged)

    def test_a_damaged_new_list_stops_the_start_and_is_left_as_it_is(self):
        self.old.write_bytes(TWO_TASKS)
        self.new.parent.mkdir()
        self.new.write_bytes(b"{cut off")
        with self.assertRaises(console_wiki.TaskListError):
            self.prepare()
        self.assertEqual(self.new.read_bytes(), b"{cut off")

    def test_no_list_anywhere_starts_empty_and_says_so(self):
        target, note = self.prepare()
        self.assertEqual(target, self.new)
        self.assertIn("empty", note)

    def test_a_moved_list_that_disappears_is_not_replaced_by_the_old_copy(self):
        self.old.write_bytes(TWO_TASKS)
        self.prepare()
        self.new.unlink()
        with self.assertRaises(console_wiki.TaskListError):
            self.prepare()
        self.assertFalse(self.new.exists())

    def test_pointing_somewhere_else_after_the_move_does_not_copy_the_old_list(self):
        self.old.write_bytes(TWO_TASKS)
        self.prepare()
        elsewhere = self.folder / "elsewhere" / "tasks.json"
        with self.assertRaises(console_wiki.TaskListError) as refused:
            self.prepare(str(elsewhere))
        self.assertIn(str(self.new), str(refused.exception))
        self.assertFalse(elsewhere.exists())

    def test_clearing_the_setting_after_the_move_does_not_go_back_to_the_old_copy(self):
        self.old.write_bytes(TWO_TASKS)
        self.prepare()
        for cleared in ("", "relative.json"):
            with self.subTest(cleared=cleared), self.assertRaises(console_wiki.TaskListError):
                self.prepare(cleared)

    def test_a_list_put_there_by_hand_is_protected_the_same_way(self):
        self.new.parent.mkdir()
        self.new.write_bytes(ONE_TASK)
        self.prepare()
        self.old.write_bytes(TWO_TASKS)
        with self.assertRaises(console_wiki.TaskListError):
            self.prepare("")

    def test_a_record_that_cannot_be_read_still_counts_as_a_move(self):
        self.old.write_bytes(TWO_TASKS)
        self.record.parent.mkdir()
        self.record.write_bytes(b"{damaged")
        for setting in ("", str(self.new)):
            with self.subTest(setting=setting), self.assertRaises(console_wiki.TaskListError):
                self.prepare(setting)
        self.assertFalse(self.new.exists())

    def test_bad_paths_are_skipped_with_a_warning_not_fatal(self):
        self.old.write_bytes(TWO_TASKS)
        for bad in ("tasks.json", "kept\\tasks.json", str(self.folder / "tasks.txt")):
            with self.subTest(bad=bad):
                target, note = self.prepare(bad)
                self.assertIsNone(target)
                self.assertIn("ignored", note)


class SettingsTests(unittest.TestCase):
    def test_the_task_list_setting_is_off_by_default(self):
        self.assertEqual(console_services.merge_config({})["wiki"], {"tasks_file": ""})

    def test_saving_from_the_settings_window_keeps_the_task_list_setting(self):
        raw = {"wiki": {"tasks_file": " C:\\made-up\\tasks.json "}}
        saved = console_services.build_saved_config(raw, {}, [])
        self.assertEqual(saved["wiki"], {"tasks_file": "C:\\made-up\\tasks.json"})

    def test_a_wiki_entry_of_the_wrong_type_is_replaced_by_the_default(self):
        self.assertEqual(console_services.merge_config({"wiki": "yes"})["wiki"],
                         {"tasks_file": ""})


class WikiSupervisorTests(FolderCase):
    def run_once(self, tasks_file):
        lines = []
        supervisor = astra_console.WikiSupervisor(
            lambda _stream, line: lines.append(line), {"tasks_file": tasks_file},
            backend=self.folder / "checkout", command=STAND_IN,
            log_dir=self.folder / "logs", record=self.record)
        self.assertEqual(supervisor.ports, ())  # never the real wiki port
        (self.folder / "logs").mkdir(exist_ok=True)
        code = supervisor._run_once()
        return code, "\n".join(lines)

    def test_the_backend_is_handed_the_new_list(self):
        self.old.write_bytes(TWO_TASKS)
        with mock.patch.dict(os.environ):
            os.environ.pop("TASKS_PATH", None)
            code, output = self.run_once(str(self.new))
        self.assertEqual(code, 0)
        self.assertIn(f"TASKS_PATH={self.new}", output)
        self.assertEqual(self.new.read_bytes(), TWO_TASKS)

    def test_a_blank_setting_hands_the_backend_nothing_new(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("TASKS_PATH", None)
            _code, output = self.run_once("")
        self.assertIn("TASKS_PATH=(unset)", output)

    def test_a_list_already_named_by_TASKS_PATH_is_the_one_copied(self):
        inherited = self.folder / "inherited.json"
        inherited.write_bytes(ONE_TASK)
        self.old.write_bytes(TWO_TASKS)
        with mock.patch.dict(os.environ, {"TASKS_PATH": str(inherited)}):
            self.run_once(str(self.new))
        self.assertEqual(self.new.read_bytes(), ONE_TASK)

    def test_a_damaged_list_means_the_backend_is_never_run(self):
        self.old.write_bytes(b"{cut off")
        code, output = self.run_once(str(self.new))
        self.assertEqual(code, 1)
        self.assertIn("Could not start Wiki", output)
        self.assertNotIn("TASKS_PATH=", output)

    def test_the_real_wiki_supervisor_still_runs_the_backend_on_its_port(self):
        supervisor = astra_console.wiki_supervisor(lambda *_: None)
        self.assertEqual(supervisor.ports, (13382,))
        self.assertEqual(supervisor.cwd, astra_console.WIKI_BACKEND)
        self.assertEqual(supervisor.command[1:], ["-u", "server.py"])


if __name__ == "__main__":
    unittest.main()
