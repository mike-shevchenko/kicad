"""Tests for ki_draw_outline.py. Run from the repository root as "python -m unittest"."""
# Written with the help of Kimi.

import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_draw_outline as tool  # noqa: E402


class SpecificationTest(unittest.TestCase):

    def test_comment_lines_are_ignored(self):
        specification = """
            # A comment before the expression.
            (rect J1
              # (outer 99 99)
              (outer 10 5)
                # An indented comment inside the expression.
            )
        """
        self.assertEqual(tool.sexpr(specification), ["rect", "J1", ["outer", "10", "5"]])

    def test_comment_before_file_specification_is_recognized(self):
        with tempfile.TemporaryDirectory() as directory:
            specification = os.path.join(directory, "J1.txt")
            footprint = os.path.join(directory, "J1.kicad_mod")
            with open(specification, "w", encoding="utf-8") as handle:
                handle.write("# Comment first.\n(rect J1 (outer 10 6))\n")
            with mock.patch.object(sys, "argv", ["ki draw-outline", specification, footprint]):
                with contextlib.redirect_stdout(io.StringIO()):
                    tool.main()
            with open(footprint, encoding="utf-8") as handle:
                self.assertIn('(footprint "J1"', handle.read())

    def assert_points(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for actual_point, expected_point in zip(actual, expected):
            for actual_coordinate, expected_coordinate in zip(actual_point, expected_point):
                self.assertAlmostEqual(actual_coordinate, expected_coordinate)

    def test_default_margins_outer_offset_and_pin_placement(self):
        specification = """
            (rect J1
              (outer 10 6 (offset 1 2))
              (inner 4 2)
              (pins 2 (row A1 A2))
            )
        """
        _title, shapes, pads, rect = tool.spec_picture(specification)
        self.assert_points(shapes[0][1], [
            (0.89, 1.89), (11.11, 1.89), (11.11, 8.11), (0.89, 8.11), (0.89, 1.89),
        ])
        self.assert_points(shapes[1][1], [
            (3.89, 3.89), (8.11, 3.89), (8.11, 6.11), (3.89, 6.11), (3.89, 3.89),
        ])
        self.assertEqual(rect, (4.0, 4.0, 4.0, 2.0))
        self.assertEqual([(pad[0], pad[1], pad[2]) for pad in pads], [("A1", 5.0, 5.0),
            ("A2", 7.0, 5.0)])

    def test_units_in_dimensions_notches_offsets_and_pitch(self):
        specification = """
            (rect J1
              (outer +100mil 1in 2u
                (top_notches (xwh 100mil 0.1in 250000nm))
                (offset 1u 100mil))
              (pins 100mil (row A1 A2) (offset 250um 250000nm))
            )
        """
        _title, shapes, pads, rect = tool.spec_picture(specification)
        self.assertEqual(rect, (2.54, 2.54, 25.4, 5.08))
        self.assertIn((5.08, 0.0), shapes[0][1])
        self.assertIn((5.08, 2.79), shapes[0][1])
        self.assertEqual([pad[0] for pad in pads], ["A1", "A2"])
        self.assert_points([(pad[1], pad[2]) for pad in pads], [(14.22, 5.33), (16.76, 5.33)])

    def test_signed_margin_overrides(self):
        specification = "(rect J1 (outer +0.5 10 6) (inner -0.1 4 2))"
        _title, shapes, _pads, _rect = tool.spec_picture(specification)
        self.assert_points(shapes[0][1], [
            (-0.5, -0.5), (10.5, -0.5), (10.5, 6.5), (-0.5, 6.5), (-0.5, -0.5),
        ])
        self.assert_points(shapes[1][1], [
            (3.1, 2.1), (6.9, 2.1), (6.9, 3.9), (3.1, 3.9), (3.1, 2.1),
        ])

    def test_margins_preserve_notch_positions_and_open_ends(self):
        specification = """
            (rect J1
              (outer 10 6
                (top_notches (xwh 0 1 0.5) (xwh 9 1 0.5))
                (bottom_notches (xwh 0 1 0.5) (xwh 9 1 0.5)))
            )
        """
        _title, shapes, _pads, _rect = tool.spec_picture(specification)
        self.assert_points(shapes[0][1], [
            (-0.11, 0.5), (1.0, 0.5), (1.0, -0.11), (9.0, -0.11),
            (9.0, 0.5), (10.11, 0.5), (10.11, 6.5), (9.0, 6.5),
            (9.0, 6.11), (1.0, 6.11), (1.0, 6.5), (-0.11, 6.5), (-0.11, 0.5),
        ])

    def test_courtyard_is_footprint_only_and_offset_from_outer(self):
        specification = """
            (rect J1
              (courtyard 12 8 (offset 1 2))
              (outer 10 6 (offset 1 2))
            )
        """
        _title, schematic_shapes, _pads, _rect = tool.spec_picture(specification)
        self.assertEqual(len(schematic_shapes), 1)
        _title, footprint_shapes, _pads, _rect = tool.spec_picture(
            specification, for_footprint=True)
        self.assertEqual([kind for kind, _pts in footprint_shapes], ["fp_poly", "fp_courtyard"])
        self.assert_points(footprint_shapes[1][1], [
            (0.5, 2.5), (13.5, 2.5), (13.5, 11.5), (0.5, 11.5), (0.5, 2.5),
        ])

    def test_footprint_writes_explicit_courtyard_with_standard_width(self):
        specification = "(rect J1 (courtyard +0 12 8) (outer 10 6))"
        _title, shapes, pads, rect = tool.spec_picture(specification, for_footprint=True)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "J1.kicad_mod")
            with contextlib.redirect_stdout(io.StringIO()):
                tool.write_footprint("J1", shapes, pads, rect, path)
            with open(path, encoding="utf-8") as handle:
                footprint = handle.read()
        courtyard_lines = [block for _start, block in tool.blocks(footprint, "fp_line")
            if '(layer "F.CrtYd")' in block]
        self.assertEqual(len(courtyard_lines), 4)
        self.assertTrue(all("(stroke (width 0.05) (type solid))" in block
            for block in courtyard_lines))
        self.assertNotIn('(layer "F.CrtYd")', "\n".join(
            block for _start, block in tool.blocks(footprint, "fp_rect")))


if __name__ == "__main__":
    unittest.main()
