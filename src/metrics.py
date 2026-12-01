from itertools import combinations, product

from src.constraints import overlaps


def flexibility(instance, assignment, year) -> tuple:
    core_courses = [
        course
        for course in instance.courses
        if course.kind == "core" and course.year == year
    ]
    choices = list(product(*(course.sections for course in core_courses)))
    clash_free = sum(
        1
        for chosen_sections in choices
        if not _any_clash(instance, assignment, chosen_sections)
    )
    return clash_free, len(choices)


def _any_clash(instance, assignment, chosen_sections):
    for a_section, b_section in combinations(chosen_sections, 2):
        # A student never takes both courses of a may_overlap pair in one term,
        # so their overlap costs nobody a combination (section 9).
        if frozenset((a_section.course, b_section.course)) in instance.may_overlap:
            continue
        for a in a_section.blocks:
            for b in b_section.blocks:
                if overlaps(assignment[a], a.length, assignment[b], b.length):
                    return True
    return False
