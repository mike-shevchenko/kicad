"""Tests for ki_cut_pcb.py. Geometry tests run with KiCad's Python."""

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

import ki_cut_pcb as tool  # noqa: E402
from ki_common_lib import Failure  # noqa: E402
from ki_pcb_outline import Outline  # noqa: E402

MM = 1000000


def corners(board):
    return [((corner.point[0] // MM, corner.point[1] // MM), corner.radius // MM,
        corner.outer) for corner in Outline(board).corners]


@unittest.skipIf(pcbnew is None, "geometry tests need KiCad's pcbnew module")
class GeometryTest(unittest.TestCase):

    def board(self, specification=None):
        from tests.outline_geometry import NOTCHED, make_board
        return make_board(specification or NOTCHED)

    def test_flush_cut_matches_corner_numbering(self):
        board = self.board()
        outline = Outline(board)
        outline.cut(6, 4 * MM, 2 * MM, MM // 2)
        self.assertEqual([((corner.point[0] // MM, corner.point[1] // MM),
            corner.radius // MM, corner.outer) for corner in outline.corners], [
                ((0, 0), 1, True), ((20, 0), 1, True), ((20, 10), 1, True),
                ((15, 10), 1, False), ((15, 20), 1, True), ((4, 20), 1, True),
                ((4, 18), 0, False), ((0, 18), 1, True),
            ])
        outline.rebuild()
        self.assertEqual(len(corners(board)), 8)

    def test_offset_y_cut_matches_example_with_square_corners(self):
        specification = [(0, 0, 0), (20, 0, 0), (20, 10, 0), (15, 10, 0),
            (15, 20, 0), (0, 20, 0)]
        board = self.board(specification)
        outline = Outline(board)
        outline.cut(6, 4 * MM, 2 * MM, 0, (0, -2 * MM))
        self.assertEqual([(corner.point[0] // MM, corner.point[1] // MM)
            for corner in outline.corners], [
                (0, 0), (20, 0), (20, 10), (15, 10), (15, 20), (0, 20),
                (0, 18), (4, 18), (4, 16), (0, 16),
            ])
        self.assertEqual([corner.outer for corner in outline.corners],
            [True, True, True, False, True, True, True, False, False, True])

    def test_offset_x_cut_keeps_original_corner(self):
        board = self.board()
        outline = Outline(board)
        outline.cut(6, 4 * MM, 2 * MM, MM // 2, (3 * MM, 0))
        self.assertEqual([(corner.point[0] // MM, corner.point[1] // MM)
            for corner in outline.corners], [
                (0, 0), (20, 0), (20, 10), (15, 10), (15, 20),
                (7, 20), (7, 18), (3, 18), (3, 20), (0, 20),
            ])
        self.assertEqual([corner.radius // MM for corner in outline.corners],
            [1, 1, 1, 1, 1, 1, 0, 0, 1, 1])

    def test_rebuild_does_not_change_zones(self):
        board = self.board()
        zone = pcbnew.ZONE(board)
        zone.SetLayer(pcbnew.F_Cu)
        zone.Outline().NewOutline()
        for x, y in ((5, 5), (10, 5), (10, 8), (5, 8)):
            zone.Outline().Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        board.Add(zone)
        before = [(zone.Outline().Outline(0).GetPoint(index).x,
            zone.Outline().Outline(0).GetPoint(index).y)
            for index in range(zone.Outline().Outline(0).PointCount())]
        outline = Outline(board)
        outline.cut(6, 4 * MM, 2 * MM, 0)
        outline.rebuild()
        after = [(zone.Outline().Outline(0).GetPoint(index).x,
            zone.Outline().Outline(0).GetPoint(index).y)
            for index in range(zone.Outline().Outline(0).PointCount())]
        self.assertEqual(after, before)

    def test_invalid_cuts_do_not_change_corners(self):
        for number, width, height, radius, offset in (
                (4, 4, 2, 0, (0, 0)),
                (6, 30, 2, 0, (0, 0)),
                (6, 4, 2, 3, (0, 0)),
                (6, 4, 2, 0, (0, 2))):
            with self.subTest(number=number, width=width, radius=radius, offset=offset):
                board = self.board()
                before = corners(board)
                with self.assertRaises(Failure):
                    Outline(board).cut(number, width * MM, height * MM, radius * MM,
                        tuple(value * MM for value in offset))
                self.assertEqual(corners(board), before)

    def test_file_cut_defaults_to_zero_radius_and_saves_backup(self):
        board = self.board()
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "test.kicad_pcb")
            board.Save(path)
            tool.cut_file(path, None, 6, 4 * MM, 2 * MM, 0)
            self.assertTrue(os.path.isfile(path + ".BAK"))
            changed = pcbnew.LoadBoard(path)
            self.assertEqual(corners(changed)[6], ((4, 18), 0, False))


class ParserTest(unittest.TestCase):

    def test_units_zero_radius_and_negative_offset(self):
        args = tool.build_parser().parse_args(["--corner", "6", "--offset-y", "-2",
            "4u", "2u", "0"])
        self.assertEqual((args.corner, args.offset_y, args.radius), (6, "-2", "0"))
        self.assertEqual(tool.positive_size("4u", "width"), 10160000)
        self.assertEqual(tool.positive_size("2u", "height"), 5080000)

    def test_nonpositive_dimensions_are_rejected(self):
        for value in ("0", "-1"):
            with self.assertRaises(Failure):
                tool.positive_size(value, "width")


if __name__ == "__main__":
    unittest.main()
