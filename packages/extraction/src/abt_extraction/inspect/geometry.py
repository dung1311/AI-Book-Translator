"""Geometric helpers for page inspection."""

from collections.abc import Iterable, Sequence
from itertools import pairwise

Box = tuple[float, float, float, float]
Interval = tuple[float, float]


def clip_box(box: Box, frame: Box) -> Box | None:
    """Intersect a box with a frame.

    Args:
        box: Box as ``(x0, y0, x1, y1)``.
        frame: Clipping frame as ``(x0, y0, x1, y1)``.

    Returns:
        The intersection, or ``None`` when it has zero area.
    """
    x0, y0 = max(box[0], frame[0]), max(box[1], frame[1])
    x1, y1 = min(box[2], frame[2]), min(box[3], frame[3])
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def merge_intervals(intervals: Iterable[Interval]) -> list[Interval]:
    """Merge overlapping or touching intervals.

    Args:
        intervals: Intervals as ``(start, end)`` with ``start <= end``.

    Returns:
        Disjoint intervals sorted by start.
    """
    merged: list[Interval] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def union_area(boxes: Sequence[Box]) -> float:
    """Compute the area of the union of axis-aligned boxes.

    Args:
        boxes: Boxes as ``(x0, y0, x1, y1)``.

    Returns:
        Total covered area.
    """
    xs = sorted({x for box in boxes for x in (box[0], box[2])})
    area = 0.0
    for left, right in pairwise(xs):
        covered = merge_intervals(
            (box[1], box[3]) for box in boxes if box[0] <= left and box[2] >= right
        )
        area += (right - left) * sum(end - start for start, end in covered)
    return area


def count_columns(boxes: Sequence[Box], min_shared_height: float) -> tuple[int, list[Interval]]:
    """Count side-by-side regions within horizontal bands of a page.

    The page is split into bands at every top and bottom edge of ``boxes``.
    For each band, the boxes covering it must share a vertical overlap of at
    least ``min_shared_height``; their X intervals are merged and the number of
    disjoint groups is the column count of that band.

    Args:
        boxes: Region boxes as ``(x0, y0, x1, y1)`` with ``y`` growing downwards.
        min_shared_height: Minimum common vertical overlap in points of the boxes in a band.

    Returns:
        The maximum column count over all bands (0 when ``boxes`` is empty) and the
        gaps between groups in the band reaching it with the largest shared overlap.
    """
    if not boxes:
        return 0, []
    best_count, best_overlap, best_groups = 1, 0.0, []
    edges = sorted({y for box in boxes for y in (box[1], box[3])})
    for top, bottom in pairwise(edges):
        active = [box for box in boxes if box[1] <= top and box[3] >= bottom]
        if not active:
            continue
        overlap = min(box[3] for box in active) - max(box[1] for box in active)
        if overlap < min_shared_height:
            continue
        groups = merge_intervals((box[0], box[2]) for box in active)
        if (len(groups), overlap) > (best_count, best_overlap):
            best_count, best_overlap, best_groups = len(groups), overlap, groups
    gutters = [(left[1], right[0]) for left, right in pairwise(best_groups)]
    return best_count, gutters
