#!/usr/bin/env python3
"""Inspect or change the corner radius of a rounded-rectangular KiCad PCB."""
# Written with the help of Kimi.
# Run as "ki round-pcb" through the ki launcher, or directly as "python ki_round_pcb.py".

import argparse
import math
import re
from decimal import Decimal

from ki_common_lib import default_board, die, ensure_kicad_python, exit_with, help_formatter
from ki_common_lib import keep_backup, shown
from ki_resize_pcb import IU_PER_MM, Rect, board_outline, close, decimal_to_iu, vector

DESCRIPTION = "Inspect or change the common corner radius of a rounded-rectangular PCB."

EPILOG = """\
Usage

  ki round-pcb [RADIUS] [--pcb FILE.kicad_pcb] [--output FILE.kicad_pcb]

  With no RADIUS, validate that Edge.Cuts consists of four straight sides and four strict
  quarter-circle arcs of one radius, then print that radius in millimeters.

  With RADIUS, set all four arcs to that radius and adjust the tangent points of the straight
  lines. The outer board dimensions stay unchanged. Radius zero replaces the rounded outline
  with a rectangle. The largest usable radius leaves straight lines of nonzero length.

  A pure number is millimeters. Suffixes select other units: mm, um and nm are SI units, in is
  inches, mil is 0.001 inch, and u is 2.54 mm. Examples: 1.27, 500um, 1000000nm, 0.05in,
  50mil, 0.5u, 0.

  The command acts on --pcb, or on the only .kicad_pcb in the current directory. Changing a
  file keeps its previous contents alongside as .BAK. Use --output to write a different file.
"""

RADIUS_RE = re.compile(r"^(\+?(?:\d+(?:\.\d*)?|\.\d+))(mm|um|nm|in|mil|u)?$")
UNIT_SCALES = {
    None: IU_PER_MM,
    "mm": IU_PER_MM,
    "um": 1000,
    "nm": 1,
    "in": 25400000,
    "mil": 25400,
    "u": 2540000,
}


def parse_radius(text):
    match = RADIUS_RE.fullmatch(text)
    if not match:
        die("invalid radius %r; expected a nonnegative number with mm, um, nm, in, mil or u"
            % text)
    number, unit = match.groups()
    return decimal_to_iu(Decimal(number), UNIT_SCALES[unit])


def detected_outline(board):
    outline = board_outline(board)
    if not outline.arcs:
        die("Edge.Cuts has no rounded corners with a common quarter-circle radius")
    return outline


def corner_radius(board):
    outline = detected_outline(board)
    return int(round(next(iter(outline.arcs.values())).GetRadius()))


def arc_geometry(rect, radius, name):
    step = radius / math.sqrt(2)
    if name == "top-left":
        center = (rect.left + radius, rect.top + radius)
        return ((rect.left, rect.top + radius),
            (center[0] - step, center[1] - step), (rect.left + radius, rect.top))
    if name == "top-right":
        center = (rect.right - radius, rect.top + radius)
        return ((rect.right - radius, rect.top),
            (center[0] + step, center[1] - step), (rect.right, rect.top + radius))
    if name == "bottom-right":
        center = (rect.right - radius, rect.bottom - radius)
        return ((rect.right, rect.bottom - radius),
            (center[0] + step, center[1] + step), (rect.right - radius, rect.bottom))
    center = (rect.left + radius, rect.bottom - radius)
    return ((rect.left + radius, rect.bottom),
        (center[0] - step, center[1] + step), (rect.left, rect.bottom - radius))


def tangent_coordinate(value, low, high, old_radius, new_radius):
    if close(value, low + old_radius):
        return low + new_radius
    if close(value, high - old_radius):
        return high - new_radius
    return value


def adjust_line(line, rect, old_radius, new_radius):
    start = line.GetStart()
    end = line.GetEnd()
    line.SetStart(vector(
        tangent_coordinate(start.x, rect.left, rect.right, old_radius, new_radius),
        tangent_coordinate(start.y, rect.top, rect.bottom, old_radius, new_radius)))
    line.SetEnd(vector(
        tangent_coordinate(end.x, rect.left, rect.right, old_radius, new_radius),
        tangent_coordinate(end.y, rect.top, rect.bottom, old_radius, new_radius)))


def square_corners(board, outline):
    import pcbnew
    width = outline.lines[0].GetWidth()
    for shape in outline.lines + list(outline.arcs.values()):
        board.Remove(shape)
    rectangle = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    rectangle.SetLayer(pcbnew.Edge_Cuts)
    rectangle.SetWidth(width)
    rectangle.SetStart(vector(outline.rect.left, outline.rect.top))
    rectangle.SetEnd(vector(outline.rect.right, outline.rect.bottom))
    board.Add(rectangle)


def set_corner_radius(board, new_radius):
    outline = detected_outline(board)
    old_radius = int(round(next(iter(outline.arcs.values())).GetRadius()))
    rect = outline.rect
    if 2 * new_radius >= min(rect.right - rect.left, rect.bottom - rect.top):
        die("radius %.6g mm leaves no straight board edge" % (new_radius / IU_PER_MM))
    if new_radius == 0:
        square_corners(board, outline)
        return old_radius
    for name, arc in outline.arcs.items():
        start, mid, end = arc_geometry(rect, new_radius, name)
        arc.SetArcGeometry(vector(*start), vector(*mid), vector(*end))
    for line in outline.lines:
        adjust_line(line, rect, old_radius, new_radius)
    return old_radius


def round_file(path, output, new_radius=None):
    import pcbnew
    board = pcbnew.LoadBoard(path)
    if new_radius is None:
        print("Corner radius: %.6g mm." % (corner_radius(board) / IU_PER_MM))
        return
    old_radius = set_corner_radius(board, new_radius)
    destination = output or path
    keep_backup(destination)
    board.Save(destination)
    print("Corner radius: %.6g -> %.6g mm; board dimensions unchanged -> %s" % (
        old_radius / IU_PER_MM, new_radius / IU_PER_MM, shown(destination)))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="ki round-pcb", description=DESCRIPTION, epilog=EPILOG,
        formatter_class=help_formatter)
    parser.add_argument("radius", nargs="?", metavar="RADIUS",
        help="new corner radius; omit to inspect the current radius")
    parser.add_argument("--pcb", metavar="FILE.kicad_pcb",
        help="the board to act on; default: the only .kicad_pcb in the current directory")
    parser.add_argument("-o", "--output", metavar="FILE.kicad_pcb",
        help="write the changed board here instead of over the original")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    radius = parse_radius(args.radius) if args.radius is not None else None
    ensure_kicad_python(__file__)
    round_file(args.pcb or default_board(), args.output, radius)
    return 0


if __name__ == "__main__":
    exit_with(main)
