"""Tests for shared size suffixes in command-line arguments."""
# Written with the help of Kimi.

import argparse
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_change_font as change_font  # noqa: E402
import ki_draw_outline as draw_outline  # noqa: E402
import ki_justify as justify  # noqa: E402
import ki_move_pcb as move_pcb  # noqa: E402
import ki_resize_pcb as resize_pcb  # noqa: E402
import ki_round_pcb as round_pcb  # noqa: E402
from ki_common_lib import Failure, size_iu, size_mm  # noqa: E402


class CommonSizeTest(unittest.TestCase):

    def test_all_units_in_millimeters_and_nanometers(self):
        expected = {
            "1": (1.0, 1000000),
            "1mm": (1.0, 1000000),
            "1um": (0.001, 1000),
            "1nm": (0.000001, 1),
            "1in": (25.4, 25400000),
            "1mil": (0.0254, 25400),
            "1u": (2.54, 2540000),
            "-0.5u": (-1.27, -1270000),
            "+.5mm": (0.5, 500000),
        }
        for text, (millimeters, nanometers) in expected.items():
            with self.subTest(text=text):
                self.assertAlmostEqual(size_mm(text), millimeters)
                self.assertEqual(size_iu(text), nanometers)

    def test_unknown_units_and_fractional_nanometers_are_rejected(self):
        for text in ("1m", "1cm", "1ft", "1thou", "0.1nm", "0.0000001mm"):
            with self.subTest(text=text), self.assertRaises(Failure):
                size_iu(text)
            with self.subTest(text=text), self.assertRaises(Failure):
                size_mm(text)

    def test_every_changed_command_documents_the_u_unit(self):
        for module in (resize_pcb, round_pcb, move_pcb, draw_outline, change_font, justify):
            with self.subTest(module=module.__name__):
                self.assertIn("u means 2.54 mm", " ".join(module.EPILOG.split()))


class CommandParserTest(unittest.TestCase):

    def test_move_distances_coordinates_and_centering_sizes(self):
        args = move_pcb.build_parser().parse_args(["--shift", "-1in", "500um"])
        self.assertEqual(args.shift, [-25.4, 0.5])
        args = move_pcb.build_parser().parse_args(["--to", "1u", "100mil"])
        self.assertEqual(args.to, [2.54, 2.54])
        args = move_pcb.build_parser().parse_args(["--center", "--margin", "1000000nm",
            "--title-block", "0.5in", "--snap", "1u"])
        self.assertEqual((args.margin, args.title_block, args.snap), (1.0, 12.7, 2.54))

    def test_outline_options(self):
        args = draw_outline.build_parser().parse_args(["--at", "1u,100mil", "--font-size",
            "500um", "--row-name-offset", "0.1in", "--stroke-width", "250000nm"])
        self.assertEqual(args.at, (2.54, 2.54))
        self.assertEqual(args.font_size, 0.5)
        self.assertEqual(args.row_name_offset, 2.54)
        self.assertEqual(args.stroke_width, 0.25)

    def test_font_width_height_and_thickness(self):
        font = change_font.parse_spec("Arial@0.5ux100mil+250um")
        self.assertEqual(font.name, "Arial")
        self.assertEqual((font.width, font.height, font.thickness), (1.27, 2.54, 0.25))
        font = change_font.parse_spec("@1in")
        self.assertEqual((font.width, font.height), (25.4, 25.4))
        with self.assertRaises(argparse.ArgumentTypeError):
            change_font.parse_spec("@1cm")

    def test_justify_snap_and_negative_suffixed_argument(self):
        args = justify.build_parser().parse_args(["TEXT", "left", "center", "--snap", "100mil"])
        self.assertEqual(args.snap, 2.54)
        args = justify.build_parser().parse_args(["TEXT", "left", "center", "--snap", "-1in"])
        self.assertEqual(args.snap, -25.4)


if __name__ == "__main__":
    unittest.main()
