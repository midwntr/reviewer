from __future__ import annotations


def merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged: list[list[int]] = [list(ordered[0])]
    for start, end in ordered[1:]:
        if start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def overlaps(first: tuple[int, int], second: tuple[int, int]) -> bool:
    return first[0] < second[1] and second[0] < first[1]


def free_slots(
    busy: list[tuple[int, int]], start: int, end: int
) -> list[tuple[int, int]]:
    slots: list[tuple[int, int]] = []
    cursor = start
    for begin, finish in merge_intervals(busy):
        if begin > cursor:
            slots.append((cursor, begin))
        cursor = max(cursor, finish)
    if cursor < end:
        slots.append((cursor, end))
    return slots


def next_slot(
    busy: list[tuple[int, int]], start: int, duration: int
) -> tuple[int, int] | None:
    if duration <= 0:
        raise ValueError("duration must be positive")
    for begin, finish in free_slots(busy, start, start + 10_000):
        if finish - begin >= duration:
            return (begin, begin + duration)
    return None


def total_busy(busy: list[tuple[int, int]]) -> int:
    return sum(end - start for start, end in merge_intervals(busy))
