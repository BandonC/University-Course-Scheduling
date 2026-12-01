import os
import unittest

from src.instances import build_term, load_course_data
from src.metrics import flexibility
from src.model import Block, Course, Instance, Placement, Section
from src.solvers import solve

DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)


def _course(code, kind, section_count):
    sections = tuple(
        Section(
            course=code,
            number=number,
            instructors=frozenset({f"{code}-{number}"}),
            blocks=(
                Block(course=code, section=number, index=0, length=2),
                Block(course=code, section=number, index=1, length=1),
            ),
        )
        for number in range(1, section_count + 1)
    )
    priority = {"core": 3, "option": 2, "elective": 1}[kind]
    return Course(
        code=code, year=int(code[2]), kind=kind, priority=priority, sections=sections
    )


def _instance(courses, may_overlap=()):
    return Instance(
        instance_id="hand-built",
        family="base",
        term="Fall 2025",
        seed=0,
        split="none",
        courses=tuple(courses),
        streams=(),
        day_starts=(8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5),
        may_overlap=frozenset(frozenset(pair) for pair in may_overlap),
        instructor_disliked={},
    )


def _place(assignment, code, section, long_placement, short_placement):
    assignment[Block(code, section, 0, 2)] = long_placement
    assignment[Block(code, section, 1, 1)] = short_placement


def _year1_apart():
    # Every section on its own day and hour, so every combination works.
    assignment = {}
    _place(assignment, "CS1020", 1, Placement("Mon", 8.5), Placement("Wed", 8.5))
    _place(assignment, "CS1020", 2, Placement("Mon", 10.5), Placement("Wed", 10.5))
    _place(assignment, "CS1026", 1, Placement("Tue", 8.5), Placement("Thu", 8.5))
    _place(assignment, "CS1026", 2, Placement("Tue", 10.5), Placement("Thu", 10.5))
    return assignment


class HandBuiltFlexibilityTest(unittest.TestCase):
    def setUp(self):
        self.instance = _instance(
            [_course("CS1020", "core", 2), _course("CS1026", "core", 2)]
        )

    def test_no_clashes_gives_every_combination(self):
        self.assertEqual(flexibility(self.instance, _year1_apart(), 1), (4, 4))

    def test_one_cross_stream_clash_removes_one_combination(self):
        assignment = _year1_apart()
        # CS1020 s1 meets Mon 8:30 to 10:30; CS1026 s2 now meets Mon 9:30.
        assignment[Block("CS1026", 2, 1, 1)] = Placement("Mon", 9.5)
        self.assertEqual(flexibility(self.instance, assignment, 1), (3, 4))

    def test_back_to_back_sections_do_not_clash(self):
        assignment = _year1_apart()
        # CS1020 s2 meets Mon 10:30 to 12:30; CS1026 s2 starts as it ends.
        assignment[Block("CS1026", 2, 1, 1)] = Placement("Mon", 12.5)
        self.assertEqual(flexibility(self.instance, assignment, 1), (4, 4))

    def test_only_streams_survive_when_sections_cross_clash(self):
        assignment = _year1_apart()
        assignment[Block("CS1026", 2, 1, 1)] = Placement("Mon", 9.5)
        assignment[Block("CS1026", 1, 1, 1)] = Placement("Mon", 11.5)
        self.assertEqual(flexibility(self.instance, assignment, 1), (2, 4))

    def test_may_overlap_pair_is_not_a_clash(self):
        instance = _instance(
            [_course("CS1020", "core", 2), _course("CS1026", "core", 2)],
            may_overlap=(("CS1020", "CS1026"),),
        )
        assignment = _year1_apart()
        assignment[Block("CS1026", 2, 1, 1)] = Placement("Mon", 9.5)
        self.assertEqual(flexibility(instance, assignment, 1), (4, 4))

    def test_option_and_elective_courses_are_not_counted(self):
        instance = _instance(
            [
                _course("CS1020", "core", 2),
                _course("CS1026", "core", 2),
                _course("CS1027", "option", 2),
            ]
        )
        assignment = _year1_apart()
        _place(assignment, "CS1027", 1, Placement("Mon", 8.5), Placement("Tue", 8.5))
        _place(assignment, "CS1027", 2, Placement("Mon", 10.5), Placement("Tue", 10.5))
        self.assertEqual(flexibility(instance, assignment, 1), (4, 4))

    def test_single_section_course_contributes_a_factor_of_one(self):
        instance = _instance(
            [_course("CS1020", "core", 1), _course("CS1026", "core", 2)]
        )
        assignment = _year1_apart()
        del assignment[Block("CS1020", 2, 0, 2)]
        del assignment[Block("CS1020", 2, 1, 1)]
        self.assertEqual(flexibility(instance, assignment, 1), (2, 2))
        assignment[Block("CS1026", 2, 1, 1)] = Placement("Mon", 9.5)
        self.assertEqual(flexibility(instance, assignment, 1), (1, 2))


class BaseTermFlexibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course_data = load_course_data(DATA_PATH)

    def test_base_totals_are_4_and_64_with_streams_always_clash_free(self):
        for term in ("Fall 2025", "Winter 2026"):
            with self.subTest(term=term):
                instance = build_term(self.course_data, term, 1000)
                solver_result = solve(instance, "mrv_fc")
                self.assertEqual(solver_result.status, "SOLVED")
                y1_clash_free, y1_total = flexibility(
                    instance, solver_result.assignment, 1
                )
                y2_clash_free, y2_total = flexibility(
                    instance, solver_result.assignment, 2
                )
                self.assertEqual((y1_total, y2_total), (4, 64))
                # All section 1s and all section 2s form the two streams (section 9).
                self.assertGreaterEqual(y1_clash_free, 2)
                self.assertGreaterEqual(y2_clash_free, 2)


if __name__ == "__main__":
    unittest.main()
