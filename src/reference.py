from dataclasses import replace

from src.instances import PRIORITY, TERM_CODES, build_term
from src.model import Block, Course, Placement, Section

MAX_REFERENCE_SECTIONS = 2
FALL = "Fall 2025"


def reference_instance(course_data, term, seed) -> tuple:
    # Starting from the base term keeps stream layout, may_overlap and disliked
    # cells identical to base, so E6 compares like with like.
    base = build_term(course_data, term, seed)
    courses = []
    assignment = {}
    for course_entry in course_data["courses"]:
        offering = course_entry["offerings"].get(term)
        if offering is None or offering["real_times"] is None:
            continue
        course = _reference_course(course_entry, offering)
        courses.append(course)
        for section, real_blocks in zip(course.sections, offering["real_times"]):
            for block, (day, start, _length) in zip(section.blocks, real_blocks):
                assignment[block] = Placement(day=day, start=start)

    section_counts = {course.code: len(course.sections) for course in courses}
    instructors = {
        instructor
        for course in courses
        for section in course.sections
        for instructor in section.instructors
    }
    instance = replace(
        base,
        instance_id=f"reference-{TERM_CODES[term]}-{seed}",
        family="reference",
        courses=tuple(courses),
        streams=tuple(
            replace(
                stream,
                core_sections=_sections_in_reference(
                    stream.core_sections, section_counts
                ),
                option_sections=_sections_in_reference(
                    stream.option_sections, section_counts
                ),
            )
            for stream in base.streams
        ),
        instructor_disliked={
            instructor: cells
            for instructor, cells in base.instructor_disliked.items()
            if instructor in instructors
        },
        pinned=_full_year_pins(course_data, term, courses),
    )
    return instance, assignment


def _reference_course(course_entry, offering):
    listed_sections = offering["sections"][:MAX_REFERENCE_SECTIONS]
    sections = tuple(
        Section(
            course=course_entry["code"],
            number=number,
            instructors=frozenset(instructors),
            blocks=tuple(
                Block(
                    course=course_entry["code"],
                    section=number,
                    index=index,
                    length=length,
                )
                for index, length in enumerate(course_entry["block_lengths"])
            ),
        )
        for number, instructors in enumerate(listed_sections, start=1)
    )
    return Course(
        code=course_entry["code"],
        year=course_entry["year"],
        kind=course_entry["kind"],
        priority=PRIORITY[course_entry["kind"]],
        sections=sections,
    )


def _sections_in_reference(section_keys, section_counts):
    # A course with one real section sits in every stream of its year, so
    # stream B points at section 1 (section 10.1).
    return tuple(
        (code, min(number, section_counts[code]))
        for code, number in section_keys
        if code in section_counts
    )


def _full_year_pins(course_data, term, courses):
    if term == FALL:
        return {}
    # H6: the reference always pins to Western's real Fall slot.
    codes_in_term = {course.code for course in courses}
    pins = {}
    for course_entry in course_data["courses"]:
        code = course_entry["code"]
        if code not in course_data["full_year"] or code not in codes_in_term:
            continue
        fall_times = course_entry["offerings"][FALL]["real_times"]
        for section_number, real_blocks in enumerate(fall_times, start=1):
            for index, (day, start, length) in enumerate(real_blocks):
                block = Block(
                    course=code, section=section_number, index=index, length=length
                )
                pins[block] = Placement(day=day, start=start)
    return pins
