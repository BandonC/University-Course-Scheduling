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
    return sum(_count_gaps(intervals) for intervals in by_day.values())


def _count_gaps(intervals) -> int:
    intervals = sorted(intervals)
    return sum(
        1
        for (_, previous_end), (next_start, _) in zip(intervals, intervals[1:])
        if next_start - previous_end > MAX_STREAM_GAP
    )


class MoveScorer:
    """Penalty change of moving one block, from only the terms it touches."""

    # A move changes S1 and S2 for the block itself, S3 for pairs within its
    # section, and S4 only for its streams on the old and new day. Everything
    # else cancels, so hill climbing need not rescore the whole timetable.
    def __init__(self, instance):
        self.instance = instance
        self.course_by_code = {course.code: course for course in instance.courses}
        self.section_by_key = {
            (section.course, section.number): section
            for course in instance.courses
            for section in course.sections
        }
        self.stream_blocks = {}
        self.streams_by_section = {}
        for stream in instance.streams:
            self.stream_blocks[stream.stream_id] = [
                block
                for section_key in stream.core_sections
                for block in self.section_by_key[section_key].blocks
            ]
            for section_key in stream.core_sections:
                self.streams_by_section.setdefault(section_key, []).append(
                    stream.stream_id
                )

    def delta(self, assignment, block, placement) -> int:
        original = assignment[block]
        days = {original.day, placement.day}
        before = self._local(assignment, block, days)
        assignment[block] = placement
        try:
            after = self._local(assignment, block, days)
        finally:
            assignment[block] = original
        return after - before

    def _local(self, assignment, block, days) -> int:
        course = self.course_by_code[block.course]
        section = self.section_by_key[(block.course, block.section)]
        placement = assignment[block]
        total = _disliked_cells_covered(
            self.instance, section.instructors, block, placement
        ) * (WEIGHTS["s1"] * course.priority)
        if course.kind == "core" and placement.start == EARLY_START:
            total += WEIGHTS["s2"] * course.priority
        for other in section.blocks:
            other_placement = assignment.get(other)
            if other == block or other_placement is None:
                continue
            day_distance = (
                WEEKDAY_INDEX[placement.day] - WEEKDAY_INDEX[other_placement.day]
            )
            if abs(day_distance) == 1:
                total += WEIGHTS["s3"] * course.priority
        for stream_id in self.streams_by_section.get((block.course, block.section), ()):
            for day in days:
                intervals = [
                    (assignment[b].start, assignment[b].start + b.length)
                    for b in self.stream_blocks[stream_id]
                    if b in assignment and assignment[b].day == day
                ]
                total += _count_gaps(intervals) * WEIGHTS["s4"]
        return total
