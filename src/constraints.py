from itertools import combinations

THESIS = "CS4490Z"
DIFFERENT_DAY = "different_day"
NO_OVERLAP = "no_overlap"


def overlaps(a, a_len, b, b_len) -> bool:
    # Back-to-back blocks touch at one instant and do not overlap.
    return a.day == b.day and a.start < b.start + b_len and b.start < a.start + a_len


def build_conflicts(instance) -> dict:
    course_by_code = {course.code: course for course in instance.courses}
    section_by_key = {
        (section.course, section.number): section
        for course in instance.courses
        for section in course.sections
    }
    streams_by_section = {}
    for stream in instance.streams:
        for section_key in stream.core_sections:
            streams_by_section.setdefault(section_key, set()).add(stream.stream_id)

    blocks = [
        block
        for course in instance.courses
        for section in course.sections
        for block in section.blocks
    ]
    conflicts = {block: {} for block in blocks}
    for a, b in combinations(blocks, 2):
        kind = _conflict_kind(
            a, b, instance, course_by_code, section_by_key, streams_by_section
        )
        if kind is not None:
            conflicts[a][b] = kind
            conflicts[b][a] = kind
    return conflicts


def _conflict_kind(a, b, instance, course_by_code, section_by_key, streams_by_section):
    a_key, b_key = (a.course, a.section), (b.course, b.section)
    if a_key == b_key:
        return DIFFERENT_DAY
    # Instructor comes before may_overlap: a prerequisite pair taught by one
    # person still cannot overlap (section 8.1).
    if section_by_key[a_key].instructors & section_by_key[b_key].instructors:
        return NO_OVERLAP
    if (
        a.course != b.course
        and streams_by_section.get(a_key, set()) & streams_by_section.get(b_key, set())
        and frozenset((a.course, b.course)) not in instance.may_overlap
    ):
        return NO_OVERLAP
    if _is_thesis_and_senior_elective(a, b, course_by_code) or (
        _is_thesis_and_senior_elective(b, a, course_by_code)
    ):
        return NO_OVERLAP
    return None


def _is_thesis_and_senior_elective(thesis_block, other_block, course_by_code):
    other = course_by_code[other_block.course]
    return (
        thesis_block.course == THESIS and other.kind == "elective" and other.year == 4
    )


def option_group_ok(instance, assignment, stream):
    if not stream.option_sections:
        return True
    blocks_by_section = {
        (section.course, section.number): section.blocks
        for course in instance.courses
        for section in course.sections
    }
    core_blocks = [
        block
        for section_key in stream.core_sections
        for block in blocks_by_section[section_key]
    ]
    core_assigned = all(block in assignment for block in core_blocks)

    option_fully_assigned = []
    option_clashes = []
    for option_key in stream.option_sections:
        option_blocks = blocks_by_section[option_key]
        option_fully_assigned.append(all(b in assignment for b in option_blocks))
        relevant_core = [
            block
            for block in core_blocks
            if frozenset((block.course, option_key[0])) not in instance.may_overlap
        ]
        option_clashes.append(
            any(
                overlaps(
                    assignment[option_block],
                    option_block.length,
                    assignment[core_block],
                    core_block.length,
                )
                for option_block in option_blocks
                if option_block in assignment
                for core_block in relevant_core
                if core_block in assignment
            )
        )

    if core_assigned and all(option_fully_assigned):
        return not all(option_clashes)
    # Early failure (section 8.2): every option section is placed and already
    # clashes, so no later core placement can clear one.
    if all(option_fully_assigned) and all(option_clashes):
        return False
    return None
