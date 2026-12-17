"""Tests for modification logging and ki_undo.py."""

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_undo as undo  # noqa: E402
from ki_common_lib import Failure, keep_backup, start_modification_log  # noqa: E402


class UndoTest(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.old_directory = os.getcwd()
        self.addCleanup(shutil.rmtree, self.directory)
        self.addCleanup(os.chdir, self.old_directory)
        os.chdir(self.directory)
        start_modification_log()

    def write(self, path, text):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def read(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def run_undo(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = undo.main([])
        self.assertEqual(status, 0)
        return output.getvalue()

    def test_backup_log_and_two_way_swap(self):
        self.write("board.kicad_pcb", "original board")
        self.write("nested/sheet.kicad_sch", "original sheet")
        keep_backup("board.kicad_pcb")
        self.write("board.kicad_pcb", "modified board")
        keep_backup("nested/sheet.kicad_sch")
        self.write("nested/sheet.kicad_sch", "modified sheet")
        self.assertEqual(self.read("ki_modified.txt"),
            "board.kicad_pcb\nnested/sheet.kicad_sch\n")

        output = self.run_undo()
        self.assertEqual(self.read("board.kicad_pcb"), "original board")
        self.assertEqual(self.read("board.kicad_pcb.BAK"), "modified board")
        self.assertEqual(self.read("nested/sheet.kicad_sch"), "original sheet")
        self.assertEqual(self.read("nested/sheet.kicad_sch.BAK"), "modified sheet")
        self.assertEqual(output, "Swapped: board.kicad_pcb\nSwapped: nested/sheet.kicad_sch\n")
        self.assertFalse(os.path.exists("board.kicad_pcb.ki-undo"))

        self.run_undo()
        self.assertEqual(self.read("board.kicad_pcb"), "modified board")
        self.assertEqual(self.read("board.kicad_pcb.BAK"), "original board")
        self.assertEqual(self.read("nested/sheet.kicad_sch"), "modified sheet")

    def test_new_invocation_replaces_the_previous_list(self):
        self.write("first.kicad_pcb", "first")
        self.write("second.kicad_pcb", "second")
        keep_backup("first.kicad_pcb")
        start_modification_log()
        keep_backup("second.kicad_pcb")
        self.assertEqual(self.read("ki_modified.txt"), "second.kicad_pcb\n")

    def test_duplicate_backups_are_listed_once(self):
        self.write("board.kicad_pcb", "board")
        keep_backup("board.kicad_pcb")
        keep_backup("board.kicad_pcb")
        self.assertEqual(self.read("ki_modified.txt"), "board.kicad_pcb\n")

    def test_missing_backup_prevents_all_swaps(self):
        self.write("first.kicad_pcb", "first now")
        self.write("first.kicad_pcb.BAK", "first before")
        self.write("second.kicad_pcb", "second now")
        self.write("ki_modified.txt", "first.kicad_pcb\nsecond.kicad_pcb\n")
        with self.assertRaises(Failure):
            undo.main([])
        self.assertEqual(self.read("first.kicad_pcb"), "first now")
        self.assertEqual(self.read("first.kicad_pcb.BAK"), "first before")
        self.assertFalse(os.path.exists("first.kicad_pcb.ki-undo"))

    def test_missing_and_empty_logs_are_rejected(self):
        with self.assertRaises(Failure):
            undo.main([])
        self.write("ki_modified.txt", "")
        with self.assertRaises(Failure):
            undo.main([])

    def test_new_files_without_backups_are_not_logged(self):
        keep_backup("new.kicad_mod")
        self.assertFalse(os.path.exists("ki_modified.txt"))


if __name__ == "__main__":
    unittest.main()
