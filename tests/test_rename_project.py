"""Tests for ki_rename_project.py. Run from the repository root."""
# Written with the help of Kimi.

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_rename_project as tool  # noqa: E402
from ki_common_lib import Failure  # noqa: E402


class RenameProjectTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.old_directory = os.getcwd()
        self.addCleanup(shutil.rmtree, self.directory)
        self.addCleanup(os.chdir, self.old_directory)
        os.chdir(self.directory)

    def write(self, name, text=""):
        with open(name, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def metadata(self, filename):
        return ('{\r\n  "meta": {\r\n    "filename": "%s",\r\n'
            '    "version": 1\r\n  }\r\n}\r\n' % filename)

    def run_tool(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                status = tool.main(list(args)) or 0
            except Failure as error:
                status = error.code
                print(error)
        return status, output.getvalue()

    def test_renames_project_files_and_updates_metadata(self):
        for suffix in tool.SUFFIXES:
            text = suffix
            if suffix.endswith(("_pro", "_prl")):
                text = self.metadata("old" + suffix)
            self.write("old" + suffix, text)
        self.write("other.kicad_sch", "leave me alone")

        status, output = self.run_tool("new")

        self.assertEqual(status, 0, output)
        self.assertEqual(sorted(os.listdir()), [
            "new.kicad_dru",
            "new.kicad_pcb",
            "new.kicad_prl",
            "new.kicad_pro",
            "new.kicad_sch",
            "new.kicad_sym",
            "new.kicad_wks",
            "other.kicad_sch",
        ])
        for suffix in (".kicad_pro", ".kicad_prl"):
            with open("new" + suffix, encoding="utf-8", newline="") as handle:
                text = handle.read()
            self.assertEqual(json.loads(text)["meta"]["filename"], "new" + suffix)
            self.assertIn("\r\n", text)
            self.assertNotIn("\n", text.replace("\r\n", ""))
        with open("other.kicad_sch", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "leave me alone")

    def test_renames_libraries_and_updates_kicad_references(self):
        self.write("old.kicad_pro", json.dumps({
            "meta": {"filename": "old.kicad_pro"},
            "sheet": {"filename": "old.kicad_sch"},
        }))
        self.write("old.kicad_sch",
            '(company "http://example.test/old")\n'
            '(symbol "old:Part")\n'
            '(lib_id "old:Part")\n'
            '(project "old")\n'
            '(sheetfile "old.kicad_sch")\n')
        self.write("old.kicad_pcb",
            '(footprint "old:Part"\n  (sheetfile "old.kicad_sch"))\n')
        self.write("old.kicad_sym", '(property "Footprint" "old:Part")\n')
        os.mkdir("old.pretty")
        self.write("old.pretty/part.kicad_mod",
            '(sheetfile "old.kicad_sch")\n(model "${KIPRJMOD}/old.pretty/part.step")\n')
        self.write("nested.kicad_sch", '(lib_id "old:Part")\n')
        self.write("fp-lib-table", '(lib (name "old") (uri "${KIPRJMOD}/old.pretty"))\n')
        self.write("sym-lib-table", '(lib (name "old") (uri "${KIPRJMOD}/old.kicad_sym"))\n')
        self.write("README.md", "old and old: should stay in this report\n")

        status, output = self.run_tool("new")

        self.assertEqual(status, 0, output)
        self.assertTrue(os.path.isfile("new.kicad_sym"))
        self.assertTrue(os.path.isfile("new.pretty/part.kicad_mod"))
        self.assertFalse(os.path.exists("old.kicad_sym"))
        self.assertFalse(os.path.exists("old.pretty"))
        with open("new.kicad_pro", encoding="utf-8") as handle:
            project = json.load(handle)
        self.assertEqual(project["meta"]["filename"], "new.kicad_pro")
        self.assertEqual(project["sheet"]["filename"], "new.kicad_sch")

        expected = {
            "new.kicad_sch": [
                '(company "http://example.test/old")',
                '(symbol "new:Part")',
                '(lib_id "new:Part")',
                '(project "new")',
                '(sheetfile "new.kicad_sch")',
            ],
            "new.kicad_pcb": ['(footprint "new:Part"', '(sheetfile "new.kicad_sch")'],
            "new.kicad_sym": ['(property "Footprint" "new:Part")'],
            "new.pretty/part.kicad_mod": [
                '(sheetfile "new.kicad_sch")',
                '(model "${KIPRJMOD}/new.pretty/part.step")',
            ],
            "nested.kicad_sch": ['(lib_id "new:Part")'],
            "fp-lib-table": ['(lib (name "new") (uri "${KIPRJMOD}/new.pretty"))'],
            "sym-lib-table": ['(lib (name "new") (uri "${KIPRJMOD}/new.kicad_sym"))'],
            "README.md": ["old and old: should stay in this report"],
        }
        for path, lines in expected.items():
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            for line in lines:
                self.assertIn(line, text, path)

    def test_reports_other_matching_filenames_and_content(self):
        self.write("old.kicad_pro", self.metadata("old.kicad_pro"))
        self.write("old-notes.txt", "old in the notes\n")
        os.mkdir("sub")
        self.write("sub/old.kicad_sch", "old nested project file name\n")
        self.write("sub/references.txt", "before old after\nold again\nno match\n")
        self.write("sub/case.txt", "OLD uppercase\nOld capitalized\n")
        with open("sub/binary.bin", "wb") as handle:
            handle.write(b"\0OLD")

        status, output = self.run_tool("new")

        self.assertEqual(status, 0, output)
        rename = "old.kicad_pro -> new.kicad_pro"
        self.assertLess(output.index(rename), output.index("Other files with 'old'"))
        names = output.split("Other files with 'old' in their names:", 1)[1]
        names = names.split("Occurrences of 'old':", 1)[0]
        self.assertIn("  old-notes.txt\n", names)
        self.assertIn("  sub/old.kicad_sch\n", names)
        self.assertNotIn("old.kicad_pro", names)

        occurrences = output.split("Occurrences of 'old':", 1)[1]
        self.assertNotIn("old.kicad_pro:3:", occurrences)
        self.assertIn("  old-notes.txt:1:old in the notes\n", occurrences)
        self.assertIn("  sub/references.txt:1:before old after\n", occurrences)
        self.assertIn("  sub/references.txt:2:old again\n", occurrences)
        self.assertIn("  sub/case.txt:1:OLD uppercase\n", occurrences)
        self.assertIn("  sub/case.txt:2:Old capitalized\n", occurrences)
        self.assertIn("  Binary file sub/binary.bin matches\n", occurrences)
        self.assertIn("  sub/old.kicad_sch:1:old nested project file name\n", occurrences)
        self.assertTrue(os.path.exists("old-notes.txt"))
        self.assertTrue(os.path.exists("sub/old.kicad_sch"))
        self.assertTrue(os.path.exists("sub/references.txt"))

    def test_existing_destination_stops_the_whole_rename(self):
        self.write("old.kicad_pro", self.metadata("old.kicad_pro"))
        self.write("old.kicad_pcb", "old board")
        self.write("new.kicad_pcb", "keep this board")

        status, output = self.run_tool("new")

        self.assertEqual(status, 2)
        self.assertIn("destination already exists: new.kicad_pcb", output)
        self.assertTrue(os.path.exists("old.kicad_pro"))
        self.assertTrue(os.path.exists("old.kicad_pcb"))
        self.assertFalse(os.path.exists("new.kicad_pro"))
        with open("new.kicad_pcb", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "keep this board")
        with open("old.kicad_pro", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["meta"]["filename"], "old.kicad_pro")

    def test_requires_exactly_one_project(self):
        status, output = self.run_tool("new")
        self.assertEqual(status, 2)
        self.assertIn("no .kicad_pro file", output)

        self.write("one.kicad_pro")
        self.write("two.kicad_pro")
        status, output = self.run_tool("new")
        self.assertEqual(status, 2)
        self.assertIn("more than one .kicad_pro file", output)
        self.assertEqual(sorted(os.listdir()), ["one.kicad_pro", "two.kicad_pro"])

    def test_rejects_a_path_instead_of_a_project_name(self):
        self.write("old.kicad_pro")

        status, output = self.run_tool("elsewhere/new")

        self.assertEqual(status, 2)
        self.assertIn("invalid project name", output)
        self.assertEqual(os.listdir(), ["old.kicad_pro"])

    def test_same_name_is_a_no_op(self):
        self.write("old.kicad_pro", self.metadata("old.kicad_pro"))

        status, output = self.run_tool("old")

        self.assertEqual(status, 0, output)
        self.assertIn("already named old", output)
        self.assertEqual(os.listdir(), ["old.kicad_pro"])


if __name__ == "__main__":
    unittest.main()
