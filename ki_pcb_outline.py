"""Clockwise orthogonal Edge.Cuts outlines with optional quarter-circle corners."""
# Written with the help of Kimi.

import math

from ki_common_lib import die
from ki_resize_pcb import same_point, vector

TOLERANCE = 1


def unsupported(message):
    die("Edge.Cuts " + message)


def add(point, direction, distance=1):
    return point[0] + direction[0] * distance, point[1] + direction[1] * distance


def direction(first, second):
    dx = second[0] - first[0]
    dy = second[1] - first[1]
    if dx and dy:
        unsupported("contains a slanted line")
    if not dx and not dy:
        unsupported("contains a zero-length line")
    return (0 if dx == 0 else (1 if dx > 0 else -1),
        0 if dy == 0 else (1 if dy > 0 else -1))


def distance(first, second):
    return abs(second[0] - first[0]) + abs(second[1] - first[1])


def turn(first, second):
    return first[0] * second[1] - first[1] * second[0]


class Segment:

    def __init__(self, shape, start, end):
        import pcbnew
        self.shape = shape
        self.start = start
        self.end = end
        self.width = shape.GetWidth()
        self.kind = "arc" if shape.GetShape() == pcbnew.SHAPE_T_ARC else "line"

    @classmethod
    def from_shape(cls, shape):
        return cls(shape, (shape.GetStartX(), shape.GetStartY()),
            (shape.GetEndX(), shape.GetEndY()))

    @classmethod
    def line(cls, start, end, width):
        item = cls.__new__(cls)
        item.shape = None
        item.start = start
        item.end = end
        item.width = width
        item.kind = "line"
        return item

    def reversed(self):
        item = self.line(self.end, self.start, self.width) if self.kind == "line" else type(self)(
            self.shape, self.end, self.start)
        return item


class Corner:

    def __init__(self, point, radius, line_width, arc_width=None, line=None, arc=None):
        self.point = point
        self.radius = radius
        self.line_width = line_width
        self.arc_width = arc_width if arc_width is not None else line_width
        self.line = line
        self.arc = arc
        self.incoming = None
        self.outgoing = None
        self.outer = None


class Outline:

    def __init__(self, board):
        import pcbnew
        self.board = board
        self.originals = [drawing for drawing in board.GetDrawings()
            if drawing.GetLayer() == pcbnew.Edge_Cuts]
        if not self.originals:
            unsupported("is empty")
        segments = self.segments()
        self.corners = self.corner_list(segments)
        self.refresh()
        self.validate_source()
        self.rotate_to_top_left()

    def segments(self):
        import pcbnew
        if len(self.originals) == 1 and self.originals[0].GetShape() == pcbnew.SHAPE_T_RECT:
            rectangle = self.originals[0]
            first = (rectangle.GetStartX(), rectangle.GetStartY())
            second = (rectangle.GetEndX(), rectangle.GetEndY())
            left, right = sorted((first[0], second[0]))
            top, bottom = sorted((first[1], second[1]))
            if left == right or top == bottom:
                unsupported("has a degenerate rectangle")
            points = [(left, top), (right, top), (right, bottom), (left, bottom)]
            return [Segment.line(points[index], points[(index + 1) % 4], rectangle.GetWidth())
                for index in range(4)]
        if any(shape.GetShape() not in (pcbnew.SHAPE_T_SEGMENT, pcbnew.SHAPE_T_ARC)
                for shape in self.originals):
            unsupported("must contain only horizontal or vertical lines and quarter arcs")
        remaining = [Segment.from_shape(shape) for shape in self.originals]
        if len(remaining) < 4:
            unsupported("has fewer than four segments")
        ordered = [remaining.pop(0)]
        start = ordered[0].start
        current = ordered[0].end
        while not same_point(current, start):
            matches = []
            for item in remaining:
                if same_point(current, item.start):
                    matches.append((item, False))
                elif same_point(current, item.end):
                    matches.append((item, True))
            if len(matches) != 1:
                unsupported("is broken or branches at (%g, %g) mm" % (
                    current[0] / 1000000, current[1] / 1000000))
            item, reverse = matches[0]
            remaining.remove(item)
            ordered.append(item.reversed() if reverse else item)
            current = ordered[-1].end
        if remaining:
            unsupported("contains more than one closed loop")
        area = sum(item.start[0] * item.end[1] - item.end[0] * item.start[1]
            for item in ordered)
        if area == 0:
            unsupported("encloses no area")
        if area < 0:
            ordered = [item.reversed() for item in reversed(ordered)]
        return ordered

    @staticmethod
    def corner_list(segments):
        corners = []
        for index, outgoing in enumerate(segments):
            if outgoing.kind != "line":
                continue
            previous = segments[index - 1]
            if previous.kind == "arc":
                incoming = segments[index - 2]
                if incoming.kind != "line":
                    unsupported("contains consecutive arcs")
                arc = previous
            else:
                incoming = previous
                arc = None
            first = direction(incoming.start, incoming.end)
            second = direction(outgoing.start, outgoing.end)
            if turn(first, second) == 0:
                unsupported("contains collinear adjacent lines")
            vertical = incoming if first[0] == 0 else outgoing
            horizontal = outgoing if first[0] == 0 else incoming
            point = vertical.start[0], horizontal.start[1]
            corners.append(Corner(point, int(round(arc.shape.GetRadius())) if arc else 0,
                outgoing.width, arc.width if arc else None, outgoing, arc))
        if len(corners) < 4:
            unsupported("has fewer than four corners")
        return corners

    def refresh(self):
        for index, corner in enumerate(self.corners):
            previous = self.corners[index - 1]
            following = self.corners[(index + 1) % len(self.corners)]
            corner.incoming = direction(previous.point, corner.point)
            corner.outgoing = direction(corner.point, following.point)
            corner.outer = turn(corner.incoming, corner.outgoing) > 0
            if turn(corner.incoming, corner.outgoing) == 0:
                unsupported("contains collinear adjacent lines")

    def validate_dimensions(self):
        self.refresh()
        for corner in self.corners:
            following = self.corners[(self.corners.index(corner) + 1) % len(self.corners)]
            available = distance(corner.point, following.point)
            if corner.radius < 0:
                unsupported("contains a negative radius")
            if corner.radius + following.radius >= available:
                die("corner radius leaves no straight line at (%g, %g) mm" % (
                    corner.point[0] / 1000000, corner.point[1] / 1000000))

    @staticmethod
    def arc_geometry(corner):
        radius = corner.radius
        start = add(corner.point, corner.incoming, -radius)
        end = add(corner.point, corner.outgoing, radius)
        center = add(start, corner.outgoing, radius)
        diagonal = (start[0] + end[0] - 2 * center[0],
            start[1] + end[1] - 2 * center[1])
        mid = (int(round(center[0] + diagonal[0] / math.sqrt(2))),
            int(round(center[1] + diagonal[1] / math.sqrt(2))))
        return start, mid, end, center

    def validate_source(self):
        self.validate_dimensions()
        for index, corner in enumerate(self.corners):
            following = self.corners[(index + 1) % len(self.corners)]
            start = add(corner.point, corner.outgoing, corner.radius)
            end = add(following.point, following.incoming, -following.radius)
            if not same_point(start, corner.line.start) or not same_point(end, corner.line.end):
                unsupported("has a line that does not meet its corner tangents")
            if not corner.radius:
                if corner.arc is not None:
                    unsupported("has a zero-radius arc")
                continue
            if corner.arc is None:
                unsupported("has a missing corner arc")
            shape = corner.arc.shape
            if abs(abs(shape.GetArcAngle().AsDegrees()) - 90) > 1e-6:
                unsupported("has an arc that is not a strict quarter circle")
            arc_start, _mid, arc_end, center = self.arc_geometry(corner)
            if not same_point(arc_start, corner.arc.start) or not same_point(
                    arc_end, corner.arc.end):
                unsupported("has an arc with invalid tangent points")
            actual_center = shape.GetCenter().x, shape.GetCenter().y
            if not same_point(center, actual_center):
                unsupported("has an arc with an invalid center")

    def rotate_to_top_left(self):
        first = min(range(len(self.corners)), key=lambda index: (
            self.corners[index].point[1], self.corners[index].point[0]))
        self.corners = self.corners[first:] + self.corners[:first]

    def corner(self, number):
        if not 1 <= number <= len(self.corners):
            die("corner %d is out of range 1..%d" % (number, len(self.corners)))
        return self.corners[number - 1]

    def set_radius(self, number, radius):
        corner = self.corner(number)
        previous = self.corners[number - 2]
        following = self.corners[number % len(self.corners)]
        if previous.radius + radius >= distance(previous.point, corner.point) or (
                radius + following.radius >= distance(corner.point, following.point)):
            die("radius at corner %d would eliminate an adjacent straight line" % number)
        old_radius = corner.radius
        corner.radius = radius
        return old_radius

    def cut(self, number, width, height, radius, offset=(0, 0)):
        if width <= 0 or height <= 0:
            die("cut width and height must be positive")
        corner = self.corner(number)
        if not corner.outer:
            die("corner %d is inner; cut-pcb requires an outer corner" % number)
        previous = self.corners[number - 2]
        following = self.corners[number % len(self.corners)]
        available_in = distance(previous.point, corner.point) - previous.radius
        available_out = distance(corner.point, following.point) - following.radius
        a = -corner.incoming[0], -corner.incoming[1]
        b = corner.outgoing
        old_radius = corner.radius

        def new_corner(point, new_radius, original_arc=False):
            arc_width = corner.arc_width if original_arc and old_radius else None
            return Corner(point, new_radius, corner.line_width, arc_width)

        if offset == (0, 0):
            if width > available_in or height > available_out:
                die("cut exceeds an adjacent line and its corner arc")
            first = add(corner.point, a, width)
            inner = add(first, b, height)
            last = add(corner.point, b, height)
            replacement = [new_corner(first, old_radius, True), new_corner(inner, radius),
                new_corner(last, old_radius, True)]
            self.corners[number - 1:number] = replacement
        else:
            axis = ((1 if offset[0] > 0 else -1), 0) if offset[0] else (
                0, (1 if offset[1] > 0 else -1))
            shift = abs(offset[0] or offset[1])
            if axis not in (a, b):
                die("offset moves the cut rectangle away from the PCB")
            if axis == a and width + shift > available_in:
                die("offset cut exceeds the incoming line and its corner arc")
            if axis == b and height + shift > available_out:
                die("offset cut exceeds the outgoing line and its corner arc")
            origin = add(corner.point, axis, shift)
            first = add(origin, a, width)
            inner = add(first, b, height)
            last = add(origin, b, height)
            if axis == a:
                inserted = [new_corner(first, old_radius, True), new_corner(inner, radius),
                    new_corner(last, radius), new_corner(origin, old_radius, True)]
                self.corners[number - 1:number - 1] = inserted
            else:
                inserted = [new_corner(origin, old_radius, True), new_corner(first, radius),
                    new_corner(inner, radius), new_corner(last, old_radius, True)]
                self.corners[number:number] = inserted
        self.validate_dimensions()
        self.rotate_to_top_left()

    def rebuild(self):
        import pcbnew
        self.validate_dimensions()
        for shape in self.originals:
            self.board.Remove(shape)
        for corner in self.corners:
            following = self.corners[(self.corners.index(corner) + 1) % len(self.corners)]
            if corner.radius:
                start, mid, end, _center = self.arc_geometry(corner)
                arc = pcbnew.PCB_SHAPE(self.board, pcbnew.SHAPE_T_ARC)
                arc.SetLayer(pcbnew.Edge_Cuts)
                arc.SetWidth(corner.arc_width)
                arc.SetArcGeometry(vector(*start), vector(*mid), vector(*end))
                self.board.Add(arc)
            start = add(corner.point, corner.outgoing, corner.radius)
            end = add(following.point, following.incoming, -following.radius)
            line = pcbnew.PCB_SHAPE(self.board, pcbnew.SHAPE_T_SEGMENT)
            line.SetLayer(pcbnew.Edge_Cuts)
            line.SetWidth(corner.line_width)
            line.SetStart(vector(*start))
            line.SetEnd(vector(*end))
            self.board.Add(line)
