"""Build orthogonal test outlines from (x, y, radius) corners in millimeters."""

import math

import pcbnew


def direction(first, second):
    dx = second[0] - first[0]
    dy = second[1] - first[1]
    return (0 if dx == 0 else (1 if dx > 0 else -1),
        0 if dy == 0 else (1 if dy > 0 else -1))


def add(point, direction, distance=1):
    return point[0] + direction[0] * distance, point[1] + direction[1] * distance


def make_board(specification):
    board = pcbnew.BOARD()
    corners = [((x, y), radius) for x, y, radius in specification]
    for index, (point, radius) in enumerate(corners):
        previous = corners[index - 1]
        following = corners[(index + 1) % len(corners)]
        incoming = direction(previous[0], point)
        outgoing = direction(point, following[0])
        if radius:
            start = add(point, incoming, -radius)
            end = add(point, outgoing, radius)
            center = add(start, outgoing, radius)
            mid = (center[0] + (start[0] + end[0] - 2 * center[0]) / math.sqrt(2),
                center[1] + (start[1] + end[1] - 2 * center[1]) / math.sqrt(2))
            arc = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
            arc.SetLayer(pcbnew.Edge_Cuts)
            arc.SetArcGeometry(pcbnew.VECTOR2I(pcbnew.FromMM(start[0]), pcbnew.FromMM(start[1])),
                pcbnew.VECTOR2I(pcbnew.FromMM(mid[0]), pcbnew.FromMM(mid[1])),
                pcbnew.VECTOR2I(pcbnew.FromMM(end[0]), pcbnew.FromMM(end[1])))
            board.Add(arc)
        start = add(point, outgoing, radius)
        end = add(following[0], outgoing, -following[1])
        line = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        line.SetLayer(pcbnew.Edge_Cuts)
        line.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(start[0]), pcbnew.FromMM(start[1])))
        line.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(end[0]), pcbnew.FromMM(end[1])))
        board.Add(line)
    return board


NOTCHED = [(0, 0, 1), (20, 0, 1), (20, 10, 1), (15, 10, 1), (15, 20, 1), (0, 20, 1)]
