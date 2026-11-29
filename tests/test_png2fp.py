"""Tests for ki_png2fp.py. Run from the repository root as "python -m unittest discover tests"."""
# Written with the help of Kimi.

import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import unittest

try:
    from PIL import Image
except ImportError:
    Image = None

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

if Image is not None:
    import ki_png2fp as tool  # noqa: E402
else:
    tool = None

RECT = re.compile(
    r"\(fp_rect\s+"
    r"\(start ([-\d.]+) ([-\d.]+)\)\s+"
    r"\(end ([-\d.]+) ([-\d.]+)\)\s+"
    r"\(stroke\s+\(width ([\d.]+)\)\s+\(type solid\)\s+\)\s+"
    r"\(fill (yes|no)\)\s+"
    r"\(layer \"([^\"]+)\"\)", re.S)


def rectangles(path):
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    return [{
        "start": (float(match.group(1)), float(match.group(2))),
        "end": (float(match.group(3)), float(match.group(4))),
        "width": float(match.group(5)),
        "fill": match.group(6),
        "layer": match.group(7),
    } for match in RECT.finditer(text)]


@unittest.skipIf(Image is None, "ki png2fp needs Pillow")
class Png2FootprintTest(unittest.TestCase):
    """A 3x3 image with one dark center pixel and one-millimeter blank margins."""

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory)
        self.image = os.path.join(self.directory, "margins.png")
        image = Image.new("L", (3, 3), 255)
        image.putpixel((1, 1), 0)
        image.save(self.image, dpi=(25.4, 25.4))

    def path(self, name):
        return os.path.join(self.directory, name)

    def run_tool(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                result = tool.main(list(args))
                status = 0 if result is None else result
            except SystemExit as error:
                status = error.code
        return status, " ".join(output.getvalue().split())

    def generate(self, name, *args):
        output = self.path(name)
        status, message = self.run_tool(*args, "-o", output, self.image)
        self.assertEqual(status, 0, message)
        return rectangles(output)

    def assert_courtyard(self, rect, layer):
        self.assertEqual(rect["start"], (-1.5, -1.5))
        self.assertEqual(rect["end"], (1.5, 1.5))
        self.assertEqual(rect["width"], 0.05)
        self.assertEqual(rect["fill"], "no")
        self.assertEqual(rect["layer"], layer)

    def test_default_has_only_the_dark_pixel_on_mask(self):
        rects = self.generate("default.kicad_mod")
        self.assertEqual(len(rects), 1)
        self.assertEqual(rects[0]["start"], (-0.5, -0.5))
        self.assertEqual(rects[0]["end"], (0.5, 0.5))
        self.assertEqual(rects[0]["width"], 0.0)
        self.assertEqual(rects[0]["fill"], "yes")
        self.assertEqual(rects[0]["layer"], "F.Mask")

    def test_front_courtyard_includes_blank_margins(self):
        rects = self.generate("front.kicad_mod", "--layer", "F.SilkS", "--courtyard")
        self.assertEqual(len(rects), 2)
        self.assert_courtyard(rects[0], "F.CrtYd")
        self.assertEqual(rects[1]["start"], (-0.5, -0.5))
        self.assertEqual(rects[1]["end"], (0.5, 0.5))
        self.assertEqual(rects[1]["layer"], "F.SilkS")

    def test_back_courtyard_and_inversion_use_the_back_side(self):
        rects = self.generate(
            "back.kicad_mod", "--layer", "B.SilkS", "--invert", "--courtyard")
        self.assertEqual(len(rects), 5)
        self.assert_courtyard(rects[0], "B.CrtYd")
        self.assertTrue(all(rect["layer"] == "B.SilkS" for rect in rects[1:]))
        area = sum((rect["end"][0] - rect["start"][0])
            * (rect["end"][1] - rect["start"][1]) for rect in rects[1:])
        self.assertEqual(area, 8.0)

    def test_inversion_selects_the_blank_pixels(self):
        rects = self.generate("inverted.kicad_mod", "--invert")
        self.assertEqual(len(rects), 4)
        self.assertTrue(all(rect["layer"] == "F.Mask" for rect in rects))
        area = sum((rect["end"][0] - rect["start"][0])
            * (rect["end"][1] - rect["start"][1]) for rect in rects)
        self.assertEqual(area, 8.0)

    def test_courtyard_rejects_a_layer_without_a_pcb_side(self):
        output = self.path("invalid.kicad_mod")
        status, message = self.run_tool(
            "--layer", "User.Drawings", "--courtyard", "-o", output, self.image)
        self.assertEqual(status, 2, message)
        self.assertIn("front (F.*) or back (B.*)", message)
        self.assertFalse(os.path.exists(output))


if __name__ == "__main__":
    unittest.main()
