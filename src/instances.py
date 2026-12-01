import json
import logging
import random

from src.constraints import DIFFERENT_DAY, build_conflicts, option_group_ok, overlaps
from src.model import Block, Course, Instance, Placement, Section, Stream

TERMS = ("Fall 2025", "Winter 2026")
TERM_CODES = {"Fall 2025": "F25", "Winter 2026": "W26"}
MAX_BLOCK_HOURS = 3
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri")
DAY_STARTS = (8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5)
DAY_END = 18.5
EVENING_START = 19.0
EVENING_LENGTH = 3
PRIORITY = {"core": 3, "option": 2, "elective": 1}
BASE_SEED = 1000
GRID_LEVELS = (10, 8, 7, 5)
INSTRUCTOR_CUT_LEVELS = (0, 20, 40)
DEV_SEEDS = range(0, 100)
TEST_SEEDS = range(1000, 1200)
PLANTED_ELECTIVE_KEEP = 0.7
PLANTED_MAX_HIDDEN_TIMETABLES = 1000
PLANTED_MAX_TIMETABLE_ATTEMPTS = 1000
PLANTED_MAX_INSTRUCTOR_ATTEMPTS = 1000

logger = logging.getLogger(__name__)


def load_course_data(path) -> dict:
    with open(path, encoding="utf-8") as course_file:
        course_data = json.load(course_file)
    _check_course_data(course_data)
    return course_data


def build_term(course_data, term, seed, pinned=None) -> Instance:
    if term not in TERMS:
        raise ValueError(f"unknown term '{term}', expected one of {TERMS}")

    courses = tuple(
        _build_course(course, course["offerings"][term])
        for course in course_data["courses"]
        if term in course["offerings"]
    )
    all_blocks = {
        block
        for course in courses
        for section in course.sections
        for block in section.blocks
    }
    pinned = dict(pinned or {})
    for block in pinned:
        if block not in all_blocks:
            raise ValueError(f"pinned block {block} is not in {term}")

    instructors = sorted(
        {
            instructor
            for course in courses
            for section in course.sections
            for instructor in section.instructors
        }
    )
    return Instance(
        instance_id=f"base-{TERM_CODES[term]}-{seed}",
        family="base",
        term=term,
        seed=seed,
        split="none",
        courses=courses,
        streams=_build_streams(course_data, courses),
        day_starts=DAY_STARTS,
        may_overlap=frozenset(
            frozenset(pair["courses"]) for pair in course_data["may_overlap"]
        ),
        instructor_disliked=_draw_disliked_cells(instructors, seed),
        pinned=pinned,
    )


def domain(instance, block) -> tuple:
    # A pin wins even when congestion has removed its start from the grid (H6).
    if block in instance.pinned:
        return (instance.pinned[block],)
    daytime = tuple(
        Placement(day=day, start=start)
        for day in DAYS
        for start in instance.day_starts
        if start + block.length <= DAY_END
    )
    if block.length != EVENING_LENGTH:
        return daytime
    # Evening values come after every daytime value (section 8.2 value order).
    evening = tuple(Placement(day=day, start=EVENING_START) for day in DAYS)
    return daytime + evening


def congested_variant(base, seed, grid_starts=10, instructor_cut=0) -> Instance:
    if grid_starts not in GRID_LEVELS:
        raise ValueError(f"grid_starts must be one of {GRID_LEVELS}, got {grid_starts}")
    if instructor_cut not in INSTRUCTOR_CUT_LEVELS:
        raise ValueError(
            f"instructor_cut must be one of {INSTRUCTOR_CUT_LEVELS}, got {instructor_cut}"
        )
    if grid_starts != len(DAY_STARTS) and instructor_cut != 0:
        raise ValueError("congest either the grid or the instructors, not both")

    rng = random.Random(seed)
    courses = base.courses
    instructor_disliked = dict(base.instructor_disliked)
    if instructor_cut:
        level = f"instr={instructor_cut}"
        day_starts = base.day_starts
        courses, instructor_disliked = _merge_instructors(
            courses, instructor_disliked, instructor_cut, rng
        )
    else:
        level = f"grid={grid_starts}"
        # The evening start is not in day_starts, so it is never removed.
        day_starts = tuple(sorted(rng.sample(base.day_starts, grid_starts)))

    return Instance(
        instance_id=f"congested-{TERM_CODES[base.term]}-{seed}-{level}",
        family="congested",
        term=base.term,
        seed=seed,
        split=_split(seed),
        courses=courses,
        streams=base.streams,
        day_starts=day_starts,
        may_overlap=base.may_overlap,
        instructor_disliked=instructor_disliked,
        pinned=dict(base.pinned),
        planted_feasible=False,
        congestion_level=level,
    )


def _split(seed: int) -> str:
    if seed in DEV_SEEDS:
        return "dev"
    if seed in TEST_SEEDS:
        return "test"
    return "none"


def _instructors(courses) -> list:
    return sorted(
        {
            instructor
            for course in courses
            for section in course.sections
            for instructor in section.instructors
        }
    )


def _merge_instructors(courses, instructor_disliked, instructor_cut, rng):
    instructors = _instructors(courses)
    # The number removed is the cut rounded down: 21 instructors at 20% lose 4.
    target = len(instructors) - len(instructors) * instructor_cut // 100
    merged_into = {}
    while len(instructors) > target:
        keep, absorbed = rng.sample(instructors, 2)
        instructors.remove(absorbed)
        merged_into[absorbed] = keep
        for earlier, survivor in merged_into.items():
            if survivor == absorbed:
                merged_into[earlier] = keep

    merged_courses = _with_instructors(
        courses,
        lambda section: frozenset(
            merged_into.get(instructor, instructor)
            for instructor in section.instructors
        ),
    )
    # The merged instructor keeps the surviving ID's disliked cells.
    merged_disliked = {
        instructor: instructor_disliked[instructor] for instructor in instructors
    }
    return merged_courses, merged_disliked


def _with_instructors(courses, instructors_for) -> tuple:
    return tuple(
        Course(
            code=course.code,
            year=course.year,
            kind=course.kind,
            priority=course.priority,
            sections=tuple(
                Section(
                    course=section.course,
                    number=section.number,
                    instructors=instructors_for(section),
                    blocks=section.blocks,
                )
                for section in course.sections
            ),
        )
        for course in courses
    )


def planted_variant(base, seed) -> Instance | None:
    planted = _plant(base, seed)
    return None if planted is None else planted[0]


def _plant(base, seed):
    # Returns (instance, hidden timetable) so tests can check the hidden
    # timetable; planted_variant discards it (section 10.1).
    rng = random.Random(seed)
    courses = tuple(
        course
        for course in base.courses
        if course.kind != "elective" or rng.random() < PLANTED_ELECTIVE_KEEP
    )
    # Quotas come from the kept courses, so every quota can be filled exactly.
    quota = {}
    for course in courses:
        for section in course.sections:
            for instructor in section.instructors:
                quota[instructor] = quota.get(instructor, 0) + 1

    # H1 is guaranteed later by the instructor assignment, so the hidden
    # timetable is built against a conflict list with no instructors.
    unstaffed = Instance(
        instance_id=f"planted-{TERM_CODES[base.term]}-{seed}",
        family="planted",
        term=base.term,
        seed=seed,
        split=_split(seed),
        courses=_with_instructors(courses, lambda section: frozenset()),
        streams=base.streams,
        day_starts=base.day_starts,
        may_overlap=base.may_overlap,
        instructor_disliked={},
        pinned=dict(base.pinned),
        planted_feasible=True,
    )
    conflicts = build_conflicts(unstaffed)
    for _ in range(PLANTED_MAX_HIDDEN_TIMETABLES):
        hidden = _hidden_timetable(unstaffed, conflicts, rng)
        if hidden is None:
            break
        instructors_by_section = _assign_instructors(courses, hidden, quota, rng)
        if instructors_by_section is not None:
            unstaffed.courses = _with_instructors(
                courses,
                lambda section: instructors_by_section[
                    (section.course, section.number)
                ],
            )
            unstaffed.instructor_disliked = {
                instructor: base.instructor_disliked[instructor] for instructor in quota
            }
            return unstaffed, hidden
    logger.warning(
        "planted seed %s skipped for %s: no hidden timetable could be staffed",
        seed,
        base.term,
    )
    return None


def _hidden_timetable(instance, conflicts, rng):
    blocks = sorted(conflicts, key=lambda b: (b.course, b.section, b.index))
    option_streams = {}
    for stream in instance.streams:
        if stream.option_sections:
            for section_key in stream.core_sections + stream.option_sections:
                option_streams.setdefault(section_key, []).append(stream)

    for _ in range(PLANTED_MAX_TIMETABLE_ATTEMPTS):
        order = list(blocks)
        rng.shuffle(order)
        hidden = {}
        for block in order:
            candidates = []
            for placement in domain(instance, block):
                if not all(
                    _compatible(kind, block, placement, other, hidden[other])
                    for other, kind in conflicts[block].items()
                    if other in hidden
                ):
                    continue
                hidden[block] = placement
                if all(
                    option_group_ok(instance, hidden, stream) is not False
                    for stream in option_streams.get((block.course, block.section), ())
                ):
                    candidates.append(placement)
                del hidden[block]
            if not candidates:
                break
            hidden[block] = rng.choice(candidates)
        else:
            return hidden
    return None


def _compatible(kind, block, placement, other, other_placement) -> bool:
    if kind == DIFFERENT_DAY:
        return placement.day != other_placement.day
    return not overlaps(placement, block.length, other_placement, other.length)


def _assign_instructors(courses, hidden, quota, rng):
    sections = [section for course in courses for section in course.sections]
    for _ in range(PLANTED_MAX_INSTRUCTOR_ATTEMPTS):
        rng.shuffle(sections)
        # Stable sort keeps the shuffle as the random tie order.
        ordered = sorted(sections, key=lambda section: -len(section.blocks))
        remaining = dict(quota)
        busy = {instructor: [] for instructor in quota}
        instructors_by_section = {}
        for section in ordered:
            chosen = []
            for _ in range(len(section.instructors)):
                candidates = [
                    instructor
                    for instructor in sorted(remaining)
                    if remaining[instructor] > 0
                    and instructor not in chosen
                    and not any(
                        overlaps(
                            hidden[block], block.length, taught, taught_block.length
                        )
                        for block in section.blocks
                        for taught_block, taught in busy[instructor]
                    )
                ]
                if not candidates:
                    break
                chosen.append(rng.choice(candidates))
            else:
                for instructor in chosen:
                    remaining[instructor] -= 1
                    busy[instructor].extend(
                        (block, hidden[block]) for block in section.blocks
                    )
                instructors_by_section[(section.course, section.number)] = frozenset(
                    chosen
                )
                continue
            break
        else:
            return instructors_by_section
    return None


def _section_count(year: int) -> int:
    return 2 if year <= 2 else 1


def _build_course(course: dict, offering: dict) -> Course:
    listed_sections = offering["sections"]
    sections = []
    for number in range(1, _section_count(course["year"]) + 1):
        # With fewer listed sections than we schedule, the last listed
        # instructors teach the rest (section 3.4: one instructor teaches both).
        listed = listed_sections[min(number, len(listed_sections)) - 1]
        blocks = tuple(
            Block(course=course["code"], section=number, index=index, length=length)
            for index, length in enumerate(course["block_lengths"])
        )
        sections.append(
            Section(
                course=course["code"],
                number=number,
                instructors=frozenset(listed),
                blocks=blocks,
            )
        )
    return Course(
        code=course["code"],
        year=course["year"],
        kind=course["kind"],
        priority=PRIORITY[course["kind"]],
        sections=tuple(sections),
    )


def _build_streams(course_data: dict, courses: tuple) -> tuple:
    option_codes_by_year = {}
    for option_group in course_data["option_groups"]:
        option_codes_by_year.setdefault(option_group["year"], set()).update(
            option_group["courses"]
        )

    streams = []
    for year in sorted({course.year for course in courses if course.kind == "core"}):
        core_codes = [c.code for c in courses if c.year == year and c.kind == "core"]
        option_codes = [
            c.code
            for c in courses
            if c.kind == "option" and c.code in option_codes_by_year.get(year, ())
        ]
        section_count = _section_count(year)
        for number in range(1, section_count + 1):
            stream_id = (
                f"Y{year}" if section_count == 1 else f"Y{year}-{'AB'[number - 1]}"
            )
            streams.append(
                Stream(
                    stream_id=stream_id,
                    year=year,
                    core_sections=tuple((code, number) for code in core_codes),
                    option_sections=tuple((code, number) for code in option_codes),
                )
            )
    return tuple(streams)


def _draw_disliked_cells(instructors: list, seed: int) -> dict:
    cells = [(day, start) for day in DAYS for start in DAY_STARTS]
    rng = random.Random(seed)
    disliked = {}
    for instructor in instructors:
        count = rng.randint(1, 3)
        disliked[instructor] = frozenset(rng.sample(cells, count))
    return disliked


def _check_course_data(course_data: dict) -> None:
    for key in ("courses", "option_groups", "full_year", "may_overlap"):
        if key not in course_data:
            raise ValueError(f"course data is missing '{key}'")

    codes = set()
    terms_offered = set()
    for course in course_data["courses"]:
        code = course["code"]
        if code in codes:
            raise ValueError(f"duplicate course code {code}")
        codes.add(code)
        _check_block_lengths(code, course["block_lengths"])
        if not course["offerings"]:
            raise ValueError(f"{code} has no term offerings")
        for term, offering in course["offerings"].items():
            if term not in TERMS:
                raise ValueError(f"{code} has unknown term '{term}'")
            terms_offered.add(term)
            if not offering["sections"]:
                raise ValueError(f"{code} {term} has an empty sections list")
            _check_real_times(code, term, course["block_lengths"], offering)

    for term in TERMS:
        if term not in terms_offered:
            raise ValueError(f"no course is offered in {term}")

    for option_group in course_data["option_groups"]:
        for code in option_group["courses"]:
            if code not in codes:
                raise ValueError(
                    f"option group {option_group['id']} names unknown course {code}"
                )

    for pair in course_data["may_overlap"]:
        for code in pair["courses"]:
            if code not in codes:
                raise ValueError(f"may_overlap names unknown course {code}")

    offerings_by_code = {
        course["code"]: course["offerings"] for course in course_data["courses"]
    }
    for code in course_data["full_year"]:
        if code not in codes:
            raise ValueError(f"full_year names unknown course {code}")
        # A full-year course is pinned in Winter to its Fall slot (H6), so it
        # needs an offering in both terms.
        for term in TERMS:
            if term not in offerings_by_code[code]:
                raise ValueError(f"full-year course {code} is missing {term}")


def _check_block_lengths(code: str, block_lengths: list) -> None:
    if not block_lengths:
        raise ValueError(f"{code} has no blocks")
    if any(length < 1 or length > MAX_BLOCK_HOURS for length in block_lengths):
        raise ValueError(
            f"{code} has a block outside 1 to {MAX_BLOCK_HOURS} hours: {block_lengths}"
        )
    if list(block_lengths) != sorted(block_lengths, reverse=True):
        raise ValueError(f"{code} block_lengths are not longest first: {block_lengths}")


def _check_real_times(code: str, term: str, block_lengths: list, offering: dict):
    real_times = offering["real_times"]
    if real_times is None:
        return
    if len(real_times) != len(offering["sections"]):
        raise ValueError(
            f"{code} {term} has {len(real_times)} real_times entries "
            f"for {len(offering['sections'])} sections"
        )
    for section_number, real_blocks in enumerate(real_times, start=1):
        real_lengths = [length for _day, _start, length in real_blocks]
        if real_lengths != list(block_lengths):
            raise ValueError(
                f"{code} {term} section {section_number} real_times lengths "
                f"{real_lengths} do not match block_lengths {block_lengths}"
            )
