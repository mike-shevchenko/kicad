"""Tests for ki_round_pcb.py. Geometry tests run with KiCad's Python."""
# Written with the help of Kimi.

import contextlib
import io
import math
import os
import sys
import tempfile
import unittest

try:
    import pcbnew
except ImportError:
    pcbnew = None

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_round_pcb as tool  # noqa: E402
from ki_common_lib import Failure  # noqa: E402


class RadiusTest(unittest.TestCase):

    def test_all_units(self):
        expected = {
            "1": 1000000,
            "1mm": 1000000,
            "1um": 1000,
            "1nm": 1,
            "1in": 25400000,
            "1mil": 25400,
            "1u": 2540000,
            "0": 0,
            "+.5mm": 500000,
        }
        for text, value in expected.items():
            with self.subTest(text=text):
                self.assertEqual(tool.parse_radius(text), value)

    def test_invalid_radii(self):
        for text in ("", "-1", "1cm", "nan", "1 mm", "mm", "0.1nm"):
            with self.subTest(text=text), self.assertRaises(Failure):
                tool.parse_radius(text)


@unittest.skipIf(pcbnew is None, "geometry tests need KiCad's pcbnew module")
class GeometryTest(unittest.TestCase):

    def vector(self, x, y):
        return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))

    def add_shape(self, board, shape):
        shape.SetLayer(pcbnew.Edge_Cuts)
        board.Add(shape)
        return shape

    def add_line(self, board, start, end):
        shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        shape.SetStart(self.vector(*start))
        shape.SetEnd(self.vector(*end))
        return self.add_shape(board, shape)

    def add_arc(self, board, start, mid, end):
        shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        shape.SetArcGeometry(self.vector(*start), self.vector(*mid), self.vector(*end))
        return self.add_shape(board, shape)

    def rounded_board(self):
        board = pcbnew.BOARD()
        step = 5 / math.sqrt(2)
        self.add_line(board, (15, 20), (105, 20))
        self.add_line(board, (110, 25), (110, 65))
        self.add_line(board, (105, 70), (15, 70))
        self.add_line(board, (10, 65), (10, 25))
        self.add_arc(board, (10, 25), (15 - step, 25 - step), (15, 20))
        self.add_arc(board, (105, 20), (105 + step, 25 - step), (110, 25))
        self.add_arc(board, (110, 65), (105 + step, 65 + step), (105, 70))
        self.add_arc(board, (15, 70), (15 - step, 65 + step), (10, 65))
        return board

    def test_detect_common_radius(self):
        self.assertEqual(tool.corner_radius(self.rounded_board()), 5000000)

    def test_plain_rectangle_has_no_rounded_radius(self):
        board = pcbnew.BOARD()
        rectangle = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
        rectangle.SetStart(self.vector(10, 20))
        rectangle.SetEnd(self.vector(110, 70))
        self.add_shape(board, rectangle)
        with self.assertRaises(Failure):
            tool.corner_radius(board)

    def test_change_radius_preserves_dimensions_and_adjusts_lines(self):
        board = self.rounded_board()
        self.assertEqual(tool.set_corner_radius(board, 2000000), 5000000)
        outline = tool.board_outline(board)
        self.assertEqual(outline.rect, tool.Rect(10000000, 20000000, 110000000, 70000000))
        self.assertEqual(tool.corner_radius(board), 2000000)
        endpoints = sorted((line.GetStart().x, line.GetStart().y, line.GetEnd().x, line.GetEnd().y)
            for line in outline.lines)
        self.assertIn((12000000, 20000000, 108000000, 20000000), endpoints)
        self.assertIn((110000000, 22000000, 110000000, 68000000), endpoints)

    def test_zero_radius_becomes_rectangle_with_backup(self):
        board = self.rounded_board()
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "test.kicad_pcb")
            board.Save(path)
            with contextlib.redirect_stdout(io.StringIO()):
                tool.round_file(path, None, 0)
            self.assertTrue(os.path.isfile(path + ".BAK"))
            changed = pcbnew.LoadBoard(path)
            outline = tool.board_outline(changed)
            self.assertIsNotNone(outline.rectangle)
            self.assertEqual(outline.rect, tool.Rect(10000000, 20000000, 110000000, 70000000))

    def test_oversized_radius_fails_without_changing_arcs(self):
        board = self.rounded_board()
        before = [arc.GetRadius() for arc in board.GetDrawings()
            if arc.GetShape() == pcbnew.SHAPE_T_ARC]
        with self.assertRaises(Failure):
            tool.set_corner_radius(board, 30000000)
        after = [arc.GetRadius() for arc in board.GetDrawings()
            if arc.GetShape() == pcbnew.SHAPE_T_ARC]
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
