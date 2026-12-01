from dataclasses import dataclass
from itertools import combinations

from src.model import Block

# The validator re-derives every rule from the instance data on purpose, so a
# bug in instances.py or constraints.py cannot hide itself here (section 8.8).
# Constants are repeated rather than imported for the same reason.
THESIS = "CS4490Z"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri")
DAY_END = 18.5
EVENING_START = 19.0
EVENING_LENGTH = 3


@dataclass(frozen=True)
class Violation:
    rule: str  # "H1" to "H6", "COMPLETE" or "DOMAIN"
    blocks: tuple[Block, ...]
    detail: str


def validate(instance, assignment) -> list:
    sections = [section for course in instance.courses for section in course.sections]
    expected_blocks = [block for section in sections for block in section.blocks]
    violations = _completeness(expected_blocks, assignment)
    placed = {
        block: assignment[block] for block in expected_blocks if block in assignment
    }
    violations += _domain_and_pins(instance, placed)
    violations += _instructor_clashes(sections, placed)
    violations += _stream_clashes(instance, placed)
    violations += _same_day_sections(sections, placed)
    violations += _option_groups(instance, placed)
    violations += _thesis_clashes(instance, placed)
    return violations


def _completeness(expected_blocks, assignment):
    expected = set(expected_blocks)
    violations = [
        Violation("COMPLETE", (block,), "block has no placement")
        for block in expected_blocks
        if block not in assignment
    ]
    violations += [
        Violation("COMPLETE", (block,), "placement for a block not in the instance")
        for block in sorted(set(assignment) - expected, key=_block_key)
    ]
    return violations


def _domain_and_pins(instance, placed):
    violations = []
    for block, placement in placed.items():
        if block in instance.pinned:
            pin = instance.pinned[block]
            if placement != pin:
                violations.append(
                    Violation(
                        "H6",
                        (block,),
                        f"pinned to {_describe(pin)}, placed at {_describe(placement)}",
                    )
                )
        elif not _in_grid(instance, block, placement):
            violations.append(
                Violation(
                    "DOMAIN",
                    (block,),
                    f"{_describe(placement)} is not a valid "
                    f"{block.length}h start (section 4)",
                )
            )
    return violations


def _in_grid(instance, block, placement):
    if placement.day not in DAYS:
        return False
    if placement.start in instance.day_starts:
        return placement.start + block.length <= DAY_END
    return placement.start == EVENING_START and block.length == EVENING_LENGTH


def _instructor_clashes(sections, placed):
    violations = []
    for a_section, b_section in combinations(sections, 2):
        shared = a_section.instructors & b_section.instructors
        if not shared:
            continue
        for a, b in _overlapping_pairs(a_section.blocks, b_section.blocks, placed):
            violations.append(
                Violation(
                    "H1",
                    (a, b),
                    f"instructor {', '.join(sorted(shared))} double-booked",
                )
            )
    return violations


def _stream_clashes(instance, placed):
    blocks_by_section = _blocks_by_section(instance)
    streams_by_pair = {}
    for stream in instance.streams:
        for a_key, b_key in combinations(stream.core_sections, 2):
            if a_key[0] == b_key[0]:
                continue
            if frozenset((a_key[0], b_key[0])) in instance.may_overlap:
                continue
            for pair in _overlapping_pairs(
                blocks_by_section[a_key], blocks_by_section[b_key], placed
            ):
                streams_by_pair.setdefault(pair, []).append(stream.stream_id)
    # A single-section course sits in both streams of its year (section 10.1),
    # so one clash would otherwise be reported once per stream.
    return [
        Violation("H2", pair, f"overlap in stream {', '.join(stream_ids)}")
        for pair, stream_ids in streams_by_pair.items()
    ]


def _same_day_sections(sections, placed):
    violations = []
    for section in sections:
        for a, b in combinations(section.blocks, 2):
            if a in placed and b in placed and placed[a].day == placed[b].day:
                violations.append(
                    Violation("H3", (a, b), f"both blocks on {placed[a].day}")
                )
    return violations


def _option_groups(instance, placed):
    blocks_by_section = _blocks_by_section(instance)
    violations = []
    for stream in instance.streams:
        if not stream.option_sections:
            continue
        option_blocks = tuple(
            block
            for section_key in stream.option_sections
            for block in blocks_by_section[section_key]
        )
        # An incomplete timetable is already reported under COMPLETE; H4 is
        # only decidable once the whole option group and core are placed.
        core_blocks = [
            block
            for section_key in stream.core_sections
            for block in blocks_by_section[section_key]
        ]
        if not all(block in placed for block in option_blocks + tuple(core_blocks)):
            continue
        if not any(
            _option_section_clear(
                instance, blocks_by_section[section_key], core_blocks, placed
            )
            for section_key in stream.option_sections
        ):
            violations.append(
                Violation(
                    "H4",
                    option_blocks,
                    f"no option section in {stream.stream_id} is clear of its core",
                )
            )
    return violations


def _option_section_clear(instance, option_blocks, core_blocks, placed):
    option_course = option_blocks[0].course
    relevant_core = [
        block
        for block in core_blocks
        if frozenset((option_course, block.course)) not in instance.may_overlap
    ]
    return not _overlapping_pairs(option_blocks, relevant_core, placed)


def _thesis_clashes(instance, placed):
    thesis_blocks = []
    senior_elective_blocks = []
    for course in instance.courses:
        blocks = [block for section in course.sections for block in section.blocks]
        if course.code == THESIS:
            thesis_blocks += blocks
        elif course.kind == "elective" and course.year == 4:
            senior_elective_blocks += blocks
    return [
        Violation("H5", (thesis, elective), "4000-level elective overlaps the thesis")
        for thesis, elective in _overlapping_pairs(
            thesis_blocks, senior_elective_blocks, placed
        )
    ]


def _overlapping_pairs(a_blocks, b_blocks, placed):
    return [
        (a, b)
        for a in a_blocks
        for b in b_blocks
        if a in placed and b in placed and _overlaps(a, placed[a], b, placed[b])
    ]


def _overlaps(a, a_placement, b, b_placement):
    # Back-to-back blocks touch at one instant and do not overlap.
    return (
        a_placement.day == b_placement.day
        and a_placement.start < b_placement.start + b.length
        and b_placement.start < a_placement.start + a.length
    )


def _blocks_by_section(instance):
    return {
        (section.course, section.number): section.blocks
        for course in instance.courses
        for section in course.sections
    }


def _block_key(block):
    return (block.course, block.section, block.index, block.length)


def _describe(placement):
    return f"{placement.day} {placement.start}"
