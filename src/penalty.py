from dataclasses import dataclass
from itertools import combinations

# Section 7. S1 to S3 are multiplied by the block's priority; S4 is flat.
WEIGHTS = {"s1": 2, "s2": 3, "s3": 2, "s4": 1}
EARLY_START = 8.5
MAX_STREAM_GAP = 2
WEEKDAY_INDEX = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4}


@dataclass(frozen=True)
class PenaltyBreakdown:
    total: int
    s1: int
    s2: int
    s3: int
    s4: int


def score(instance, assignment) -> PenaltyBreakdown:
    s1 = s2 = s3 = s4 = 0
    for course in instance.courses:
        for section in course.sections:
            placed = [
                (block, assignment[block])
                for block in section.blocks
                if block in assignment
            ]
            for block, placement in placed:
                s1 += _disliked_cells_covered(
                    instance, section.instructors, block, placement
                ) * (WEIGHTS["s1"] * course.priority)
                if course.kind == "core" and placement.start == EARLY_START:
                    s2 += WEIGHTS["s2"] * course.priority
            for (_, first), (_, second) in combinations(placed, 2):
                if abs(WEEKDAY_INDEX[first.day] - WEEKDAY_INDEX[second.day]) == 1:
                    s3 += WEIGHTS["s3"] * course.priority
    s4 = (
        sum(_stream_gaps(instance, stream, assignment) for stream in instance.streams)
        * WEIGHTS["s4"]
    )
    return PenaltyBreakdown(total=s1 + s2 + s3 + s4, s1=s1, s2=s2, s3=s3, s4=s4)


def _disliked_cells_covered(instance, instructors, block, placement) -> int:
    # A co-taught block counts once per instructor who dislikes the cell.
    # Evening blocks start after the last daytime cell, so they cover none.
    covered = 0
    for instructor in instructors:
        for day, cell_start in instance.instructor_disliked.get(instructor, ()):
            if (
                day == placement.day
                and placement.start <= cell_start < placement.start + block.length
            ):
                covered += 1
    return covered


def _stream_gaps(instance, stream, assignment) -> int:
    blocks_by_section = {
        (section.course, section.number): section.blocks
        for course in instance.courses
        for section in course.sections
    }
    by_day = {}
    for section_key in stream.core_sections:
        for block in blocks_by_section[section_key]:
            placement = assignment.get(block)
            if placement is not None:
                by_day.setdefault(placement.day, []).append(
                    (placement.start, placement.start + block.length)
                )
    gaps = 0
    for intervals in by_day.values():
        intervals.sort()
        for (_, previous_end), (next_start, _) in zip(intervals, intervals[1:]):
            if next_start - previous_end > MAX_STREAM_GAP:
                gaps += 1
    return gaps
