#!/usr/bin/env python3
"""Resize a rectangular or rounded-rectangular KiCad PCB and its board-wide zones."""
# Written with the help of Kimi.
# Run as "ki resize-pcb" through the ki launcher, or directly as "python ki_resize_pcb.py".

import re
import sys
from collections import namedtuple
from decimal import Decimal, ROUND_HALF_UP

from ki_common_lib import IU_PER_MM, SIZE_UNIT, SizeArgumentParser as UnitArgumentParser
from ki_common_lib import default_board, die, ensure_kicad_python, exit_with, help_formatter
from ki_common_lib import keep_backup, note, shown, size_iu

DESCRIPTION = "Resize a rectangular or rounded-rectangular PCB and its board-wide zones."

EPILOG = """\
Dimensions

  ki resize-pcb [-w SIZE [SIZE]] [-h SIZE [SIZE]]

  One absolute SIZE sets the new width or height symmetrically about the current board center.
  One relative SIZE adds to the current dimension, splitting the change equally between the two
  boundaries. Positive relative sizes enlarge the board and negative ones shorten it. Two sizes
  set the left and right, or top and bottom, boundaries independently. Absolute boundaries are
  relative to the PCB anchor point; relative boundaries are signed offsets from the current ones.

  A size is [x][+|-]NUMBER[UNIT]. The x prefix makes it relative; without x it is absolute.
  Units are mm, um, nm, in, mil and u; without a suffix the number is millimeters. Here u means
  2.54 mm, mil means 0.001 inch, and in means inches. Thus x2 means add 2 mm to the selected
  dimension, while -10u means an absolute coordinate or dimension of -25.4 mm. Each size is one
  argument with no spaces.

  Examples:
    ki resize-pcb -w 100             Make the board 100 mm wide, keeping its center.
    ki resize-pcb -w x5              Add 5 mm to the width, 2.5 mm on each side.
    ki resize-pcb -w 10 110 -h 20 70 Set boundaries 10..110 and 20..70 mm from the anchor.
    ki resize-pcb -w x-1u x-2        Move left out 2.54 mm and right in 2 mm.
    ki resize-pcb -h x-2.5u 5.5u     Move top up 6.35 mm; put bottom 13.97 mm below the anchor.

Geometry

  Edge.Cuts must be either one rectangle or four lines joined by four equal-radius quarter
  arcs. Resizing a rounded rectangle moves its arcs without changing their radii.

  A Zone or Rule Area whose rectangular outline coincides with the board rectangle is resized
  with it. One that only shares a straight line with Edge.Cuts is left unchanged and produces
  a warning naming it. Other zones are left unchanged.

  The command acts on --pcb, or on the only .kicad_pcb in the current directory. The file it
  replaces is kept alongside as .BAK. Use --output to write a different file.
"""

Size = namedtuple("Size", "relative value")
Rect = namedtuple("Rect", "left top right bottom")


class Outline:
    def __init__(self, rect, rectangle=None, lines=None, arcs=None):
        self.rect = rect
        self.rectangle = rectangle
        self.lines = lines or []
        self.arcs = arcs or {}


SIZE_RE = re.compile(r"^(x)?([+-]?)(\d+(?:\.\d+)?)(%s)?$" % SIZE_UNIT)
TOLERANCE = 1


def parse_size(text):
    match = SIZE_RE.fullmatch(text)
    if not match:
        die("invalid size %r; expected [x][+|-]NUMBER[UNIT], for example 100, x-2.5 or 10u"
            % text)
    relative, sign, number, unit = match.groups()
    return Size(relative is not None, size_iu(sign + number + (unit or "")))


def parse_dimension(values, option):
    if len(values) not in (1, 2):
        die("%s takes one or two sizes, got %d" % (option, len(values)))
    return [parse_size(value) for value in values]


def resize_axis(low, high, sizes, origin=0):
    if len(sizes) == 1:
        size = sizes[0]
        dimension = high - low + size.value if size.relative else size.value
        center = Decimal(low + high) / 2
        new_low = int((center - Decimal(dimension) / 2).to_integral_value(
            rounding=ROUND_HALF_UP))
        result = (new_low, new_low + dimension)
    else:
        first, second = sizes
        new_low = low + first.value if first.relative else origin + first.value
        new_high = high + second.value if second.relative else origin + second.value
        result = (new_low, new_high)
    if result[0] >= result[1]:
        die("resized boundaries %g and %g do not enclose a positive dimension" % (
            result[0] / IU_PER_MM, result[1] / IU_PER_MM))
    return result


def resized_rectangle(rect, width, height, origin=(0, 0)):
    left, right = resize_axis(rect.left, rect.right, width, origin[0]) if width else (
        rect.left, rect.right)
    top, bottom = resize_axis(rect.top, rect.bottom, height, origin[1]) if height else (
        rect.top, rect.bottom)
    return Rect(left, top, right, bottom)


def close(first, second):
    return abs(first - second) <= TOLERANCE


def same_point(first, second):
    return close(first[0], second[0]) and close(first[1], second[1])


def same_endpoints(first, second):
    return ((same_point(first[0], second[0]) and same_point(first[1], second[1]))
        or (same_point(first[0], second[1]) and same_point(first[1], second[0])))


def point(pair):
    return pair.x, pair.y


def vector(x, y):
    import pcbnew
    return pcbnew.VECTOR2I(int(x), int(y))


def unsupported_outline():
    die("Edge.Cuts must be one rectangle or four lines with four equal-radius quarter arcs")


def rounded_outline(lines, arcs):
    import pcbnew
    vertical = [line for line in lines if close(line.GetStartX(), line.GetEndX())]
    horizontal = [line for line in lines if close(line.GetStartY(), line.GetEndY())]
    if len(vertical) != 2 or len(horizontal) != 2:
        unsupported_outline()
    xs = {line.GetStartX() for line in vertical}
    ys = {line.GetStartY() for line in horizontal}
    if len(xs) != 2 or len(ys) != 2:
        unsupported_outline()
    left, right = sorted(xs)
    top, bottom = sorted(ys)
    radii = [arc.GetRadius() for arc in arcs]
    if any(radius <= 0 or abs(radius - radii[0]) > TOLERANCE for radius in radii):
        unsupported_outline()
    radius = int(round(radii[0]))
    if 2 * radius >= right - left or 2 * radius >= bottom - top:
        unsupported_outline()
    if any(abs(abs(arc.GetArcAngle().AsDegrees()) - 90) > 1e-6 for arc in arcs):
        unsupported_outline()

    corners = {
        "top-left": ((left + radius, top + radius),
            ((left, top + radius), (left + radius, top))),
        "top-right": ((right - radius, top + radius),
            ((right - radius, top), (right, top + radius))),
        "bottom-right": ((right - radius, bottom - radius),
            ((right, bottom - radius), (right - radius, bottom))),
        "bottom-left": ((left + radius, bottom - radius),
            ((left + radius, bottom), (left, bottom - radius))),
    }
    located = {}
    for name, (center, endpoints) in corners.items():
        matches = [arc for arc in arcs if same_point(point(arc.GetCenter()), center)
            and same_endpoints((point(arc.GetStart()), point(arc.GetEnd())), endpoints)]
        if len(matches) != 1:
            unsupported_outline()
        located[name] = matches[0]

    sides = {
        "top": ((left + radius, top), (right - radius, top)),
        "right": ((right, top + radius), (right, bottom - radius)),
        "bottom": ((right - radius, bottom), (left + radius, bottom)),
        "left": ((left, bottom - radius), (left, top + radius)),
    }
    for endpoints in sides.values():
        matches = [line for line in lines if same_endpoints(
            (point(line.GetStart()), point(line.GetEnd())), endpoints)]
        if len(matches) != 1:
            unsupported_outline()
    return Outline(Rect(left, top, right, bottom), lines=lines, arcs=located)


def board_outline(board):
    import pcbnew
    edges = [drawing for drawing in board.GetDrawings() if drawing.GetLayer() == pcbnew.Edge_Cuts]
    if len(edges) == 1 and edges[0].GetShape() == pcbnew.SHAPE_T_RECT:
        rectangle = edges[0]
        start, end = point(rectangle.GetStart()), point(rectangle.GetEnd())
        left, right = sorted((start[0], end[0]))
        top, bottom = sorted((start[1], end[1]))
        if left == right or top == bottom:
            unsupported_outline()
        return Outline(Rect(left, top, right, bottom), rectangle=rectangle)
    lines = [edge for edge in edges if edge.GetShape() == pcbnew.SHAPE_T_SEGMENT]
    arcs = [edge for edge in edges if edge.GetShape() == pcbnew.SHAPE_T_ARC]
    if len(edges) != 8 or len(lines) != 4 or len(arcs) != 4:
        unsupported_outline()
    return rounded_outline(lines, arcs)


def resize_coordinate(value, old_low, old_high, new_low, new_high, radius=0):
    if close(value, old_low):
        return new_low
    if close(value, old_high):
        return new_high
    if radius and close(value, old_low + radius):
        return new_low + radius
    if radius and close(value, old_high - radius):
        return new_high - radius
    return value


def resize_point_coordinates(x, y, old, new, radius=0):
    x = resize_coordinate(x, old.left, old.right, new.left, new.right, radius)
    y = resize_coordinate(y, old.top, old.bottom, new.top, new.bottom, radius)
    return x, y


def apply_outline(outline, new):
    old = outline.rect
    if outline.rectangle:
        outline.rectangle.SetStart(vector(new.left, new.top))
        outline.rectangle.SetEnd(vector(new.right, new.bottom))
        return
    radius = int(round(next(iter(outline.arcs.values())).GetRadius()))
    for name, arc in outline.arcs.items():
        dx = (new.left - old.left) if "left" in name else (new.right - old.right)
        dy = (new.top - old.top) if "top" in name else (new.bottom - old.bottom)
        arc.Move(vector(dx, dy))
    for line in outline.lines:
        start = resize_point_coordinates(line.GetStartX(), line.GetStartY(), old, new, radius)
        end = resize_point_coordinates(line.GetEndX(), line.GetEndY(), old, new, radius)
        line.SetStart(vector(*start))
        line.SetEnd(vector(*end))


def chain_points(chain):
    return [(chain.GetPoint(index).x, chain.GetPoint(index).y)
        for index in range(chain.PointCount())]


def rectangle_bounds(points):
    points = list(points)
    if len(points) > 1 and same_point(points[0], points[-1]):
        points.pop()
    deduplicated = []
    for item in points:
        if not deduplicated or not same_point(item, deduplicated[-1]):
            deduplicated.append(item)
    points = deduplicated
    while len(points) > 4:
        for index, current in enumerate(points):
            previous = points[index - 1]
            following = points[(index + 1) % len(points)]
            first = (current[0] - previous[0], current[1] - previous[1])
            second = (following[0] - current[0], following[1] - current[1])
            cross = first[0] * second[1] - first[1] * second[0]
            dot = first[0] * second[0] + first[1] * second[1]
            if cross == 0 and dot >= 0:
                points.pop(index)
                break
        else:
            return None
    if len(points) != 4:
        return None
    for index, first in enumerate(points):
        second = points[(index + 1) % 4]
        if not (close(first[0], second[0]) ^ close(first[1], second[1])):
            return None
    xs = {item[0] for item in points}
    ys = {item[1] for item in points}
    if len(xs) != 2 or len(ys) != 2:
        return None
    left, right = sorted(xs)
    top, bottom = sorted(ys)
    return Rect(left, top, right, bottom)


def same_rectangle(first, second):
    return all(close(a, b) for a, b in zip(first, second))


def shares_edge(points, rect):
    if len(points) < 2:
        return False
    for index, first in enumerate(points):
        second = points[(index + 1) % len(points)]
        if close(first[1], second[1]) and not close(first[0], second[0]) and (
                close(first[1], rect.top) or close(first[1], rect.bottom)):
            return True
        if close(first[0], second[0]) and not close(first[1], second[1]) and (
                close(first[0], rect.left) or close(first[0], rect.right)):
            return True
    return False


def zone_chains(outline):
    for outline_index in range(outline.OutlineCount()):
        yield outline.Outline(outline_index)
        for hole_index in range(outline.HoleCount(outline_index)):
            yield outline.Hole(outline_index, hole_index)


def zone_description(zone, index):
    kind = "Rule area" if zone.GetIsRuleArea() else "Zone"
    name = zone.GetZoneName() or zone.GetNetname()
    if name:
        return "%s %r" % (kind, name)
    return "%s #%d (UUID %s)" % (kind, index, zone.m_Uuid.AsString())


def resize_zones(board, old, new):
    resized = 0
    for index, zone in enumerate(board.Zones(), 1):
        outline = zone.Outline()
        chains = list(zone_chains(outline))
        points = chain_points(chains[0]) if chains else []
        bounds = rectangle_bounds(points) if len(chains) == 1 else None
        if bounds and same_rectangle(bounds, old):
            for point_index, (x, y) in enumerate(points):
                x, y = resize_point_coordinates(x, y, old, new)
                chains[0].SetPoint(point_index, vector(x, y))
            resized += 1
        elif any(shares_edge(chain_points(chain), old) for chain in chains):
            note("Warning: %s shares an Edge.Cuts line but is not the board rectangle; skipped"
                % zone_description(zone, index))
    return resized


def resize_board(board, width, height):
    outline = board_outline(board)
    anchor = board.GetDesignSettings().GetAuxOrigin()
    new = resized_rectangle(outline.rect, width, height, (anchor.x, anchor.y))
    apply_outline(outline, new)
    zones = resize_zones(board, outline.rect, new)
    return outline.rect, new, zones


def resize_file(path, output, width, height):
    import pcbnew
    board = pcbnew.LoadBoard(path)
    old, new, zones = resize_board(board, width, height)
    destination = output or path
    keep_backup(destination)
    board.Save(destination)
    print("Resized %.6g x %.6g to %.6g x %.6g mm; %d board-wide zone(s) -> %s" % (
        (old.right - old.left) / IU_PER_MM, (old.bottom - old.top) / IU_PER_MM,
        (new.right - new.left) / IU_PER_MM, (new.bottom - new.top) / IU_PER_MM,
        zones, shown(destination)))


class SizeArgumentParser(UnitArgumentParser):
    def _parse_optional(self, arg_string):
        # A negative size with a unit suffix is a value, even though it starts with a dash.
        if SIZE_RE.fullmatch(arg_string):
            return None
        return super()._parse_optional(arg_string)


def build_parser():
    parser = SizeArgumentParser(
        prog="ki resize-pcb", description=DESCRIPTION, epilog=EPILOG,
        formatter_class=help_formatter, add_help=False)
    parser.add_argument("--help", action="help", help="show this help message and exit")
    parser.add_argument("-w", nargs="+", metavar="SIZE",
        help="new width, or left and right boundaries; one or two sizes")
    parser.add_argument("-h", nargs="+", metavar="SIZE",
        help="new height, or top and bottom boundaries; one or two sizes")
    parser.add_argument("--pcb", metavar="FILE.kicad_pcb",
        help="the board to act on; default: the only .kicad_pcb in the current directory")
    parser.add_argument("-o", "--output", metavar="FILE.kicad_pcb",
        help="write the resized board here instead of over the original")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.w and not args.h:
        if argv is not None or len(sys.argv) > 1:
            die("nothing to resize; give -w or -h")
        parser.print_help()
        return 0
    width = parse_dimension(args.w, "-w") if args.w else None
    height = parse_dimension(args.h, "-h") if args.h else None
    ensure_kicad_python(__file__)
    resize_file(args.pcb or default_board(), args.output, width, height)
    return 0


if __name__ == "__main__":
    exit_with(main)
