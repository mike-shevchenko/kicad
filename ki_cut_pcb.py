#!/usr/bin/env python3
"""Subtract a rectangular notch at a numbered KiCad PCB corner."""
# Written with the help of Kimi.
# Run as "ki cut-pcb" through the ki launcher, or directly as "python ki_cut_pcb.py".

from ki_common_lib import IU_PER_MM, SizeArgumentParser, default_board, die
from ki_common_lib import ensure_kicad_python, exit_with, help_formatter, keep_backup, shown
from ki_common_lib import size_iu
from ki_pcb_outline import Outline
from ki_round_pcb import parse_radius

DESCRIPTION = "Cut a rectangular notch at an outer PCB corner, with optional inner rounding."

EPILOG = """\
Usage

  ki cut-pcb --corner N [--offset-x OFFSET | --offset-y OFFSET] WIDTH HEIGHT [RADIUS]

  Corners are numbered from 1 at the left-top corner, then clockwise. WIDTH is measured along
  the incoming adjacent edge and HEIGHT along the outgoing edge. Both include the existing
  corner arc in the available length. The selected corner must be outer.

  With no offset, the selected outer corner is replaced by two outer corners of the same radius
  and one inner corner of RADIUS, which defaults to zero. An offset moves the cut rectangle in
  KiCad coordinates before subtraction, leaving the selected corner in place and producing two
  outer and two inner corners. The offset must move the rectangle into the board along one of
  its axes.

  Sizes use mm by default. Suffixes are mm, um, nm, in, mil and u, where u means 2.54 mm.
  Zones and Rule Areas are not changed. Use --pcb to select a board and --output to write a
  different file; overwritten files are kept as .BAK.
"""


def positive_size(text, name):
    value = size_iu(text)
    if value <= 0:
        die("%s must be positive" % name)
    return value


def cut_file(path, output, number, width, height, radius, offset=(0, 0)):
    import pcbnew
    board = pcbnew.LoadBoard(path)
    outline = Outline(board)
    outline.cut(number, width, height, radius, offset)
    outline.rebuild()
    destination = output or path
    keep_backup(destination)
    board.Save(destination)
    print("Cut corner %d by %.6g x %.6g mm; inner radius %.6g mm -> %s" % (
        number, width / IU_PER_MM, height / IU_PER_MM, radius / IU_PER_MM,
        shown(destination)))


def build_parser():
    parser = SizeArgumentParser(prog="ki cut-pcb", description=DESCRIPTION, epilog=EPILOG,
        formatter_class=help_formatter)
    parser.add_argument("--corner", type=int, required=True, metavar="N",
        help="outer corner number, clockwise from 1 at left-top")
    offsets = parser.add_mutually_exclusive_group()
    offsets.add_argument("--offset-x", metavar="OFFSET",
        help="move the cut rectangle horizontally, in KiCad coordinates")
    offsets.add_argument("--offset-y", metavar="OFFSET",
        help="move the cut rectangle vertically, in KiCad coordinates")
    parser.add_argument("width", metavar="WIDTH", help="cut size along the incoming edge")
    parser.add_argument("height", metavar="HEIGHT", help="cut size along the outgoing edge")
    parser.add_argument("radius", nargs="?", metavar="RADIUS",
        help="new inner corner radius; default: 0")
    parser.add_argument("--pcb", metavar="FILE.kicad_pcb",
        help="the board to act on; default: the only .kicad_pcb in the current directory")
    parser.add_argument("-o", "--output", metavar="FILE.kicad_pcb",
        help="write the changed board here instead of over the original")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    width = positive_size(args.width, "width")
    height = positive_size(args.height, "height")
    radius = parse_radius(args.radius or "0")
    offset = (size_iu(args.offset_x), 0) if args.offset_x is not None else (
        0, size_iu(args.offset_y) if args.offset_y is not None else 0)
    ensure_kicad_python(__file__)
    cut_file(args.pcb or default_board(), args.output, args.corner, width, height, radius,
        offset)
    return 0


if __name__ == "__main__":
    exit_with(main)
