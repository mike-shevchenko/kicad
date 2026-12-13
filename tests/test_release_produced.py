"""Tests for production records in ki_release.py. Run from the repository root."""
# Written with the help of Kimi.

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_release as tool  # noqa: E402
from ki_common_lib import Failure  # noqa: E402


class ProducedTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory)
        self.project = SimpleNamespace(
            root=self.directory, revision="V1", pcb="board.kicad_pcb")
        self.patch("fetch_tags")
        self.patch("published_tags", side_effect=lambda revision: {
            "V1": ["V1-r1", "V1-r2"],
            "V2": ["V2-r1"],
        }.get(revision, []))
        self.export_fab = self.patch("export_fab")
        self.patch("fab_hash", return_value="digest")
        self.hash_of_tag = self.patch("fab_hash_of_tag", return_value="digest")
        self.produced = os.path.join(self.directory, tool.PRODUCED_FILE)

    def patch(self, name, **kwargs):
        patcher = mock.patch.object(tool, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def record(self, release=None):
        with contextlib.redirect_stdout(io.StringIO()):
            tool.do_produced(self.project, "JLCPCB", "10", release)

    def recorded_line(self):
        with open(self.produced, encoding="utf-8") as handle:
            return handle.read().splitlines()[-1]

    def test_explicit_release_is_recorded_and_checked(self):
        self.record("V1-r1")

        self.assertTrue(self.recorded_line().endswith("from V1-r1"))
        self.hash_of_tag.assert_called_once_with(self.project, "V1-r1")

    def test_default_release_is_the_newest(self):
        self.record()

        self.assertTrue(self.recorded_line().endswith("from V1-r2"))
        self.hash_of_tag.assert_called_once_with(self.project, "V1-r2")

    def test_earlier_revision_is_recorded_without_checking_current_board(self):
        self.project.revision = "V2"

        self.record("V1-r1")

        self.assertTrue(self.recorded_line().startswith("- V1 produced "))
        self.assertTrue(self.recorded_line().endswith("from V1-r1"))
        self.export_fab.assert_not_called()
        self.hash_of_tag.assert_not_called()

    def test_release_must_be_published(self):
        with self.assertRaises(Failure) as caught:
            self.record("V1-r9")

        self.assertIn("V1-r9 is not a published release of V1", str(caught.exception))
        self.assertFalse(os.path.exists(self.produced))
        self.hash_of_tag.assert_not_called()

    def test_command_line_passes_the_optional_release(self):
        old_directory = os.getcwd()
        self.addCleanup(os.chdir, old_directory)
        with mock.patch.object(tool, "kicad_cli"), \
                mock.patch.object(tool, "Project", return_value=self.project), \
                mock.patch.object(tool, "git", return_value=".git"), \
                mock.patch.object(tool, "do_produced") as produced, \
                mock.patch.object(sys, "argv", [
                    "ki release", "--produced", "JLCPCB", "10", "V1-r1"]):
            status = tool.main()

        self.assertEqual(status, 0)
        produced.assert_called_once_with(self.project, "JLCPCB", "10", "V1-r1")


if __name__ == "__main__":
    unittest.main()
