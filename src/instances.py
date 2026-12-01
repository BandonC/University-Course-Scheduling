import json

TERMS = ("Fall 2025", "Winter 2026")
MAX_BLOCK_HOURS = 3


def load_course_data(path) -> dict:
    with open(path, encoding="utf-8") as course_file:
        course_data = json.load(course_file)
    _check_course_data(course_data)
    return course_data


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
