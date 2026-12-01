import os
import unittest

from src.instances import build_term, load_course_data
from src.model import Block, Course, Instance, Placement, Section, Stream
from src.penalty import WEIGHTS, PenaltyBreakdown, score
from src.solvers import solve

DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)


def _course(code, kind, section_instructors, block_lengths=(2, 1)):
    sections = tuple(
        Section(
            course=code,
            number=number,
            instructors=frozenset(instructors),
            blocks=tuple(
                Block(course=code, section=number, index=index, length=length)
                for index, length in enumerate(block_lengths)
            ),
        )
        for number, instructors in enumerate(section_instructors, start=1)
    )
    priority = {"core": 3, "option": 2, "elective": 1}[kind]
    return Course(
        code=code, year=int(code[2]), kind=kind, priority=priority, sections=sections
    )


def _instance(courses, streams=(), disliked=None):
    return Instance(
        instance_id="hand-built",
        family="base",
        term="Fall 2025",
        seed=0,
        split="none",
        courses=tuple(courses),
        streams=tuple(streams),
        day_starts=(8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5),
        may_overlap=frozenset(),
        instructor_disliked={
            instructor: frozenset(cells)
            for instructor, cells in (disliked or {}).items()
        },
    )


def _block(course, section=1, index=0, length=2):
    return Block(course=course, section=section, index=index, length=length)


class WeightsTest(unittest.TestCase):
    def test_weights_match_section_7(self):
        self.assertEqual(WEIGHTS, {"s1": 2, "s2": 3, "s3": 2, "s4": 1})


class S1Test(unittest.TestCase):
    def test_block_covering_a_disliked_cell(self):
        # 2h elective at Mon 9:30 covers the 9:30 and 10:30 cells.
        instance = _instance(
            [_course("CS3346", "elective", [["I01"]], block_lengths=(2,))],
            disliked={"I01": [("Mon", 10.5)]},
        )
        assignment = {_block("CS3346"): Placement("Mon", 9.5)}
        self.assertEqual(score(instance, assignment), PenaltyBreakdown(2, 2, 0, 0, 0))

    def test_cell_at_block_end_is_not_covered(self):
        instance = _instance(
            [_course("CS3346", "elective", [["I01"]], block_lengths=(2,))],
            disliked={"I01": [("Mon", 11.5), ("Tue", 9.5), ("Mon", 8.5)]},
        )
        assignment = {_block("CS3346"): Placement("Mon", 9.5)}
        self.assertEqual(score(instance, assignment).s1, 0)

    def test_once_per_covered_cell_and_scaled_by_priority(self):
        # Core 3h block covers two disliked cells: 2 x 2 x 3 = 12.
        instance = _instance(
            [_course("CS3305", "core", [["I01"]], block_lengths=(3,))],
            disliked={"I01": [("Wed", 13.5), ("Wed", 15.5), ("Wed", 16.5)]},
        )
        assignment = {_block("CS3305", length=3): Placement("Wed", 13.5)}
        self.assertEqual(score(instance, assignment).s1, 12)

    def test_co_taught_block_counts_each_instructor(self):
        # Option priority 2: two instructors dislike the cell, 2 x 2 x 2 = 8.
        instance = _instance(
            [_course("CS1027", "option", [["I01", "I02", "I03"]], (1,))],
            disliked={"I01": [("Fri", 12.5)], "I02": [("Fri", 12.5)]},
        )
        assignment = {_block("CS1027", length=1): Placement("Fri", 12.5)}
        self.assertEqual(score(instance, assignment).s1, 8)

    def test_other_instructors_cells_do_not_count(self):
        instance = _instance(
            [_course("CS3346", "elective", [["I01"]], block_lengths=(1,))],
            disliked={"I02": [("Mon", 9.5)]},
        )
        assignment = {_block("CS3346", length=1): Placement("Mon", 9.5)}
        self.assertEqual(score(instance, assignment).s1, 0)

    def test_evening_block_covers_no_cells(self):
        instance = _instance(
            [_course("CS4471", "elective", [["I01"]], block_lengths=(3,))],
            disliked={"I01": [("Thu", 17.5)]},
        )
        assignment = {_block("CS4471", length=3): Placement("Thu", 19.0)}
        self.assertEqual(score(instance, assignment).s1, 0)


class S2Test(unittest.TestCase):
    def test_core_block_at_eight_thirty(self):
        instance = _instance([_course("CS3305", "core", [["I01"]])])
        assignment = {
            _block("CS3305"): Placement("Mon", 8.5),
            _block("CS3305", index=1, length=1): Placement("Wed", 8.5),
        }
        # Two blocks at 3 x 3 each.
        self.assertEqual(score(instance, assignment), PenaltyBreakdown(18, 0, 18, 0, 0))

    def test_non_core_and_later_blocks_are_free(self):
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS1027", "option", [["I02"]], block_lengths=(1,)),
                _course("CS3305", "core", [["I03"]], block_lengths=(1,)),
            ]
        )
        assignment = {
            _block("CS3346", length=1): Placement("Mon", 8.5),
            _block("CS1027", length=1): Placement("Mon", 8.5),
            _block("CS3305", length=1): Placement("Mon", 9.5),
        }
        self.assertEqual(score(instance, assignment).s2, 0)


class S3Test(unittest.TestCase):
    def test_adjacent_weekdays_in_one_section(self):
        # Elective: 2 x 1 = 2 for the Mon-Tue pair.
        instance = _instance([_course("CS3346", "elective", [["I01"]])])
        assignment = {
            _block("CS3346"): Placement("Mon", 9.5),
            _block("CS3346", index=1, length=1): Placement("Tue", 9.5),
        }
        self.assertEqual(score(instance, assignment), PenaltyBreakdown(2, 0, 0, 2, 0))

    def test_scaled_by_priority_and_counted_per_pair(self):
        # Core with blocks Tue, Wed, Thu: pairs Tue-Wed and Wed-Thu, 2 x 6.
        instance = _instance(
            [_course("CS3305", "core", [["I01"]], block_lengths=(1, 1, 1))]
        )
        assignment = {
            _block("CS3305", index=0, length=1): Placement("Tue", 9.5),
            _block("CS3305", index=1, length=1): Placement("Wed", 9.5),
            _block("CS3305", index=2, length=1): Placement("Thu", 9.5),
        }
        self.assertEqual(score(instance, assignment).s3, 12)

    def test_friday_and_monday_are_not_adjacent(self):
        instance = _instance([_course("CS3346", "elective", [["I01"]])])
        assignment = {
            _block("CS3346"): Placement("Fri", 9.5),
            _block("CS3346", index=1, length=1): Placement("Mon", 9.5),
        }
        self.assertEqual(score(instance, assignment).s3, 0)

    def test_different_sections_are_not_paired(self):
        instance = _instance(
            [_course("CS2210", "elective", [["I01"], ["I02"]], block_lengths=(1,))]
        )
        assignment = {
            _block("CS2210", section=1, length=1): Placement("Mon", 9.5),
            _block("CS2210", section=2, length=1): Placement("Tue", 9.5),
        }
        self.assertEqual(score(instance, assignment).s3, 0)


class S4Test(unittest.TestCase):
    def setUp(self):
        self.instance = _instance(
            [
                _course("CS3305", "core", [["I01"]], block_lengths=(1,)),
                _course("CS3307", "core", [["I02"]], block_lengths=(1,)),
                _course("CS3331", "core", [["I03"]], block_lengths=(2,)),
                _course("CS3346", "elective", [["I04"]], block_lengths=(1,)),
            ],
            [Stream("Y3", 3, (("CS3305", 1), ("CS3307", 1), ("CS3331", 1)), ())],
        )

    def _assign(self, cs3305, cs3307, cs3331):
        return {
            _block("CS3305", length=1): cs3305,
            _block("CS3307", length=1): cs3307,
            _block("CS3331", length=2): cs3331,
        }

    def test_gap_over_two_hours(self):
        # 9:30-10:30 then 13:30: a 3h gap.
        assignment = self._assign(
            Placement("Mon", 9.5), Placement("Mon", 13.5), Placement("Tue", 9.5)
        )
        self.assertEqual(
            score(self.instance, assignment), PenaltyBreakdown(1, 0, 0, 0, 1)
        )

    def test_gap_of_exactly_two_hours_is_free(self):
        assignment = self._assign(
            Placement("Mon", 9.5), Placement("Mon", 12.5), Placement("Tue", 9.5)
        )
        self.assertEqual(score(self.instance, assignment).s4, 0)

    def test_each_consecutive_pair_counts(self):
        # Assigned out of order; blocks are sorted by start before pairing.
        assignment = self._assign(
            Placement("Mon", 8.5), Placement("Mon", 17.5), Placement("Mon", 12.5)
        )
        # 8:30-9:30 -> 12:30 (3h gap), 12:30-14:30 -> 17:30 (3h gap).
        self.assertEqual(score(self.instance, assignment).s4, 2)

    def test_electives_are_ignored(self):
        assignment = self._assign(
            Placement("Mon", 9.5), Placement("Tue", 9.5), Placement("Wed", 9.5)
        )
        assignment[_block("CS3346", length=1)] = Placement("Mon", 16.5)
        self.assertEqual(score(self.instance, assignment).s4, 0)

    def test_streams_are_separate(self):
        instance = _instance(
            [
                _course("CS2208", "core", [["I01"], ["I02"]], block_lengths=(1,)),
                _course("CS2210", "core", [["I03"], ["I04"]], block_lengths=(1,)),
            ],
            [
                Stream("Y2-A", 2, (("CS2208", 1), ("CS2210", 1)), ()),
                Stream("Y2-B", 2, (("CS2208", 2), ("CS2210", 2)), ()),
            ],
        )
        assignment = {
            _block("CS2208", 1, length=1): Placement("Mon", 9.5),
            _block("CS2210", 2, length=1): Placement("Mon", 16.5),
            _block("CS2208", 2, length=1): Placement("Tue", 9.5),
            _block("CS2210", 1, length=1): Placement("Wed", 9.5),
        }
        self.assertEqual(score(instance, assignment).s4, 0)


class BreakdownTest(unittest.TestCase):
    def test_all_rules_together(self):
        instance = _instance(
            [
                _course("CS3305", "core", [["I01"]]),
                _course("CS3307", "core", [["I02"]], block_lengths=(1,)),
            ],
            [Stream("Y3", 3, (("CS3305", 1), ("CS3307", 1)), ())],
            disliked={"I01": [("Mon", 9.5)]},
        )
        assignment = {
            # S1: covers I01's Mon 9:30 cell, 2 x 3 = 6. S2: 8:30 core, 9.
            _block("CS3305"): Placement("Mon", 8.5),
            # S3: Mon and Tue, 2 x 3 = 6.
            _block("CS3305", index=1, length=1): Placement("Tue", 12.5),
            # S4: Mon 8:30-10:30 then 14:30, a 4h gap, 1.
            _block("CS3307", length=1): Placement("Mon", 14.5),
        }
        self.assertEqual(score(instance, assignment), PenaltyBreakdown(22, 6, 9, 6, 1))

    def test_breakdown_sums_to_total_on_base_terms(self):
        course_data = load_course_data(DATA_PATH)
        for term in ("Fall 2025", "Winter 2026"):
            instance = build_term(course_data, term, 1000)
            assignment = solve(instance, "mrv_fc").assignment
            breakdown = score(instance, assignment)
            self.assertEqual(
                breakdown.total,
                breakdown.s1 + breakdown.s2 + breakdown.s3 + breakdown.s4,
            )
            self.assertGreater(breakdown.total, 0)

    def test_empty_assignment_scores_zero(self):
        instance = _instance([_course("CS3305", "core", [["I01"]])])
        self.assertEqual(score(instance, {}), PenaltyBreakdown(0, 0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
