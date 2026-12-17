"""Tests for ki_resize_pcb.py. Geometry tests run with KiCad's Python."""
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

import ki_resize_pcb as tool  # noqa: E402
from ki_common_lib import Failure  # noqa: E402


class SizeTest(unittest.TestCase):

    def test_absolute_relative_and_unit_sizes(self):
        self.assertEqual(tool.parse_size("100"), tool.Size(False, 100000000))
        self.assertEqual(tool.parse_size("+2.5"), tool.Size(False, 2500000))
        self.assertEqual(tool.parse_size("-10u"), tool.Size(False, -25400000))
        self.assertEqual(tool.parse_size("x1u"), tool.Size(True, 2540000))
        self.assertEqual(tool.parse_size("x-0.25"), tool.Size(True, -250000))
        self.assertEqual(tool.parse_size("5mm"), tool.Size(False, 5000000))
        self.assertEqual(tool.parse_size("2500um"), tool.Size(False, 2500000))
        self.assertEqual(tool.parse_size("3000000nm"), tool.Size(False, 3000000))
        self.assertEqual(tool.parse_size("0.05in"), tool.Size(False, 1270000))
        self.assertEqual(tool.parse_size("50mil"), tool.Size(False, 1270000))
        self.assertEqual(tool.parse_size("x0.5u"), tool.Size(True, 1270000))

    def test_invalid_sizes_are_rejected(self):
        for value in ("", ".5", "1.", "x", "1e2", "1cm", "1ft", "xx1", "1 u", "0.1nm"):
            with self.subTest(value=value), self.assertRaises(Failure):
                tool.parse_size(value)

    def test_one_absolute_size_preserves_the_board_center(self):
        rect = tool.Rect(10000000, 20000000, 110000000, 70000000)
        resized = tool.resized_rectangle(rect, tool.parse_dimension(["120"], "-w"), None)
        self.assertEqual(resized, tool.Rect(0, 20000000, 120000000, 70000000))

    def test_one_relative_size_changes_the_total_dimensions(self):
        rect = tool.Rect(10000000, 20000000, 110000000, 70000000)
        resized = tool.resized_rectangle(rect, tool.parse_dimension(["x+1u"], "-w"),
            tool.parse_dimension(["x-2"], "-h"))
        self.assertEqual(resized, tool.Rect(8730000, 21000000, 111270000, 69000000))

    def test_two_sizes_can_mix_absolute_and_relative_values(self):
        rect = tool.Rect(10000000, 20000000, 110000000, 70000000)
        resized = tool.resized_rectangle(rect, tool.parse_dimension(["5", "x-2"], "-w"),
            tool.parse_dimension(["x1", "80"], "-h"))
        self.assertEqual(resized, tool.Rect(5000000, 21000000, 108000000, 80000000))

    def test_two_boundaries_use_the_pcb_anchor(self):
        rect = tool.Rect(46910000, 57370000, 100250000, 118330000)
        resized = tool.resized_rectangle(rect, None, tool.parse_dimension(
            ["x-2.5u", "5.5u"], "-h"), (73580000, 61180000))
        self.assertEqual(resized, tool.Rect(46910000, 51020000, 100250000, 75150000))

    def test_nonpositive_dimensions_and_too_many_sizes_are_rejected(self):
        with self.assertRaises(Failure):
            tool.resized_rectangle(tool.Rect(0, 0, 10000000, 10000000),
                tool.parse_dimension(["0"], "-w"), None)
        with self.assertRaises(Failure):
            tool.parse_dimension(["1", "2", "3"], "-w")

    def test_argument_parser_accepts_negative_unit_values_and_height(self):
        args = tool.build_parser().parse_args(["-w", "-10u", "20", "-h", "x-2"])
        self.assertEqual(args.w, ["-10u", "20"])
        self.assertEqual(args.h, ["x-2"])


@unittest.skipIf(pcbnew is None, "geometry tests need KiCad's pcbnew module")
class GeometryTest(unittest.TestCase):

    def vector(self, x, y):
        return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))

    def add_shape(self, board, shape):
        shape.SetLayer(pcbnew.Edge_Cuts)
        board.Add(shape)
        return shape

    def add_rectangle(self, board):
        shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
        shape.SetStart(self.vector(10, 20))
        shape.SetEnd(self.vector(110, 70))
        return self.add_shape(board, shape)

    def add_line(self, board, start, end):
        shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        shape.SetStart(self.vector(*start))
        shape.SetEnd(self.vector(*end))
        return self.add_shape(board, shape)

    def add_arc(self, board, start, mid, end):
        shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        shape.SetArcGeometry(self.vector(*start), self.vector(*mid), self.vector(*end))
        return self.add_shape(board, shape)

    def add_rounded_rectangle(self, board):
        left, top, right, bottom, radius = 10, 20, 110, 70, 5
        step = radius / math.sqrt(2)
        self.add_line(board, (15, 20), (105, 20))
        self.add_line(board, (110, 25), (110, 65))
        self.add_line(board, (105, 70), (15, 70))
        self.add_line(board, (10, 65), (10, 25))
        self.add_arc(board, (10, 25), (15 - step, 25 - step), (15, 20))
        self.add_arc(board, (105, 20), (105 + step, 25 - step), (110, 25))
        self.add_arc(board, (110, 65), (105 + step, 65 + step), (105, 70))
        self.add_arc(board, (15, 70), (15 - step, 65 + step), (10, 65))

    def add_zone(self, board, name, coordinates, rule_area=False):
        zone = pcbnew.ZONE(board)
        zone.SetLayer(pcbnew.F_Cu)
        zone.SetZoneName(name)
        zone.SetIsRuleArea(rule_area)
        outline = zone.Outline()
        outline.NewOutline()
        for x, y in coordinates:
            outline.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        board.Add(zone)
        return zone

    def test_rectangle_and_matching_zone_resize_with_warnings(self):
        board = pcbnew.BOARD()
        self.add_rectangle(board)
        matching = self.add_zone(board, "Board", [(10, 20), (110, 20), (110, 70), (10, 70)])
        interior = self.add_zone(board, "Interior", [(20, 30), (30, 30), (30, 40), (20, 40)])
        partial = self.add_zone(board, "Partial", [(10, 30), (50, 30), (50, 50), (10, 50)])
        keepout = self.add_zone(board, "Keepout", [(20, 20), (40, 20), (30, 35)], True)
        original_partial = tool.chain_points(partial.Outline().Outline(0))
        original_keepout = tool.chain_points(keepout.Outline().Outline(0))
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            old, new, count = tool.resize_board(board, tool.parse_dimension(["x5"], "-w"),
                tool.parse_dimension(["110"], "-h"))
        self.assertEqual(old, tool.Rect(10000000, 20000000, 110000000, 70000000))
        self.assertEqual(new, tool.Rect(7500000, -10000000, 112500000, 100000000))
        self.assertEqual(count, 1)
        self.assertEqual(tool.rectangle_bounds(tool.chain_points(matching.Outline().Outline(0))),
            new)
        self.assertEqual(tool.rectangle_bounds(tool.chain_points(interior.Outline().Outline(0))),
            tool.Rect(20000000, 30000000, 30000000, 40000000))
        self.assertEqual(tool.chain_points(partial.Outline().Outline(0)), original_partial)
        self.assertEqual(tool.chain_points(keepout.Outline().Outline(0)), original_keepout)
        self.assertIn("Zone 'Partial'", errors.getvalue())
        self.assertIn("Rule area 'Keepout'", errors.getvalue())

    def test_two_boundaries_use_aux_origin(self):
        board = pcbnew.BOARD()
        self.add_rectangle(board)
        board.GetDesignSettings().SetAuxOrigin(self.vector(5, 10))
        _old, new, _count = tool.resize_board(board, None, tool.parse_dimension(
            ["x-2.5u", "5.5u"], "-h"))
        self.assertEqual(new, tool.Rect(10000000, 13650000, 110000000, 23970000))
        self.assertEqual(tool.board_outline(board).rect, new)

    def test_rounded_rectangle_moves_arcs_without_changing_radius(self):
        board = pcbnew.BOARD()
        self.add_rounded_rectangle(board)
        old_radii = [arc.GetRadius() for arc in board.GetDrawings()
            if arc.GetShape() == pcbnew.SHAPE_T_ARC]
        old, new, _count = tool.resize_board(board, tool.parse_dimension(["x1u"], "-w"),
            tool.parse_dimension(["x-2"], "-h"))
        self.assertEqual(new, tool.Rect(8730000, 21000000, 111270000, 69000000))
        self.assertEqual(tool.board_outline(board).rect, new)
        arcs = [arc for arc in board.GetDrawings() if arc.GetShape() == pcbnew.SHAPE_T_ARC]
        self.assertEqual([arc.GetRadius() for arc in arcs], old_radii)
        centers = sorted((arc.GetCenter().x, arc.GetCenter().y) for arc in arcs)
        self.assertEqual(centers, sorted([
            (new.left + 5000000, new.top + 5000000),
            (new.right - 5000000, new.top + 5000000),
            (new.right - 5000000, new.bottom - 5000000),
            (new.left + 5000000, new.bottom - 5000000),
        ]))

    def test_complex_outline_fails_before_changing_geometry(self):
        board = pcbnew.BOARD()
        self.add_rectangle(board)
        self.add_line(board, (10, 20), (20, 30))
        before = [(drawing.GetStartX(), drawing.GetStartY()) for drawing in board.GetDrawings()]
        with self.assertRaises(Failure):
            tool.resize_board(board, tool.parse_dimension(["120"], "-w"), None)
        after = [(drawing.GetStartX(), drawing.GetStartY()) for drawing in board.GetDrawings()]
        self.assertEqual(after, before)

    def test_file_resize_saves_zone_changes_and_backup(self):
        board = pcbnew.BOARD()
        self.add_rectangle(board)
        self.add_zone(board, "Board", [(10, 20), (110, 20), (110, 70), (10, 70)])
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "test.kicad_pcb")
            board.Save(path)
            with contextlib.redirect_stdout(io.StringIO()):
                tool.resize_file(path, None, tool.parse_dimension(["120"], "-w"), None)
            self.assertTrue(os.path.isfile(path + ".BAK"))
            resized = pcbnew.LoadBoard(path)
            self.assertEqual(tool.board_outline(resized).rect,
                tool.Rect(0, 20000000, 120000000, 70000000))
            self.assertEqual(tool.rectangle_bounds(tool.chain_points(
                resized.Zones()[0].Outline().Outline(0))), tool.board_outline(resized).rect)


if __name__ == "__main__":
    unittest.main()
