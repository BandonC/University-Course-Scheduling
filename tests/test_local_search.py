import os
import time
import unittest

from src.constraints import build_conflicts, option_group_ok, overlaps
from src.instances import build_term, domain, load_course_data
from src.local_search import hill_climb
from src.model import Block, Course, Instance, Placement, Section, Stream
from src.penalty import MoveScorer, score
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


def _instance(courses, streams=(), day_starts=None, disliked=None, may_overlap=()):
    return Instance(
        instance_id="hand-built",
        family="base",
        term="Fall 2025",
        seed=0,
        split="none",
        courses=tuple(courses),
        streams=tuple(streams),
        day_starts=day_starts
        or (8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5),
        may_overlap=frozenset(frozenset(pair) for pair in may_overlap),
        instructor_disliked={
            instructor: frozenset(cells)
            for instructor, cells in (disliked or {}).items()
        },
    )


def _year1_instance():
    # Small but with every rule in play: two streams, an option group, a
    # may_overlap pair, a shared instructor and disliked cells.
    return _instance(
        [
            _course("CS1020", "core", [["I01"], ["I02"]]),
            _course("CS1026", "core", [["I03"], ["I03"]]),
            _course("CS1027", "option", [["I04"], ["I05"]]),
            _course("CS1037", "option", [["I06"], ["I06"]]),
            _course("CS4471", "elective", [["I01"]], block_lengths=(3,)),
        ],
        [
            Stream(
                "Y1-A",
                1,
                (("CS1020", 1), ("CS1026", 1)),
                (("CS1027", 1), ("CS1037", 1)),
            ),
            Stream(
                "Y1-B",
                1,
                (("CS1020", 2), ("CS1026", 2)),
                (("CS1027", 2), ("CS1037", 2)),
            ),
        ],
        day_starts=(8.5, 9.5, 10.5, 13.5),
        disliked={
            "I01": [("Mon", 9.5), ("Tue", 10.5)],
            "I03": [("Tue", 8.5)],
            "I04": [("Mon", 13.5), ("Wed", 8.5), ("Thu", 9.5)],
            "I06": [("Fri", 10.5)],
        },
        may_overlap=[("CS1026", "CS1027")],
    )


class HillClimbTest(unittest.TestCase):
    def assertLegal(self, instance, assignment):
        blocks = {
            block
            for course in instance.courses
            for section in course.sections
            for block in section.blocks
        }
        self.assertEqual(set(assignment), blocks)
        for a, neighbours in build_conflicts(instance).items():
            for b, kind in neighbours.items():
                if kind == "different_day":
                    self.assertNotEqual(assignment[a].day, assignment[b].day)
                else:
                    self.assertFalse(
                        overlaps(assignment[a], a.length, assignment[b], b.length)
                    )
        for stream in instance.streams:
            self.assertIs(option_group_ok(instance, assignment, stream), True)

    def test_never_returns_a_higher_penalty_than_its_start(self):
        hill_climb_result = hill_climb(_year1_instance(), restarts=4, seed=3)
        for record in hill_climb_result.restarts:
            self.assertFalse(record.skipped)
            self.assertLessEqual(record.final_total, record.start_total)
        self.assertLessEqual(
            hill_climb_result.penalty_final, hill_climb_result.penalty_initial
        )

    def test_improves_the_year1_instance(self):
        instance = _year1_instance()
        start = score(instance, solve(instance, "mrv_fc").assignment).total
        hill_climb_result = hill_climb(instance, restarts=1)
        self.assertEqual(hill_climb_result.penalty_initial, start)
        self.assertLess(hill_climb_result.penalty_final, start)

    def test_result_passes_conflict_and_option_group_checks(self):
        instance = _year1_instance()
        hill_climb_result = hill_climb(instance, restarts=3, seed=1)
        self.assertLegal(instance, hill_climb_result.assignment)

    def test_breakdown_matches_returned_assignment(self):
        instance = _year1_instance()
        hill_climb_result = hill_climb(instance, restarts=2)
        self.assertEqual(
            hill_climb_result.breakdown, score(instance, hill_climb_result.assignment)
        )

    def test_same_seed_gives_identical_results(self):
        first = hill_climb(_year1_instance(), restarts=3, seed=7)
        second = hill_climb(_year1_instance(), restarts=3, seed=7)
        self.assertEqual(first.assignment, second.assignment)
        self.assertEqual(first.breakdown, second.breakdown)
        self.assertEqual(first.restarts, second.restarts)

    def test_steepest_move_ties_go_to_earliest_value(self):
        # Only Mon 8:30 is disliked; every other value scores 0, so the tie
        # goes to the next value in value order.
        instance = _instance(
            [_course("CS3346", "elective", [["I01"]], block_lengths=(1,))],
            disliked={"I01": [("Mon", 8.5)]},
        )
        hill_climb_result = hill_climb(instance, restarts=1)
        self.assertEqual(hill_climb_result.restarts[0].start_total, 2)
        self.assertEqual(
            hill_climb_result.assignment[Block("CS3346", 1, 0, 1)],
            Placement("Mon", 9.5),
        )

    def test_takes_largest_decrease_not_first_improvement(self):
        # Core block at Mon 8:30 (S2: 9). Mon 9:30 is disliked, so the best
        # move skips it for Mon 10:30, removing the whole penalty.
        instance = _instance(
            [_course("CS3305", "core", [["I01"]], block_lengths=(1,))],
            day_starts=(8.5, 9.5, 10.5),
            disliked={"I01": [("Mon", 9.5)]},
        )
        hill_climb_result = hill_climb(instance, restarts=1)
        self.assertEqual(hill_climb_result.restarts[0].start_total, 9)
        self.assertEqual(hill_climb_result.penalty_final, 0)
        self.assertEqual(
            hill_climb_result.assignment[Block("CS3305", 1, 0, 1)],
            Placement("Mon", 10.5),
        )

    def test_moves_that_break_h4_are_refused(self):
        # The option's only penalty-free cell is under the pinned core block.
        # Moving there would leave no clear option, so it is never taken.
        core = Block("CS1020", 1, 0, 1)
        cells = [
            (day, start)
            for day in ("Mon", "Tue", "Wed", "Thu", "Fri")
            for start in (8.5, 9.5)
            if (day, start) != ("Mon", 9.5)
        ]
        instance = _instance(
            [
                _course("CS1020", "core", [["I01"]], block_lengths=(1,)),
                _course("CS1027", "option", [["I02"]], block_lengths=(1,)),
            ],
            [Stream("Y1-A", 1, (("CS1020", 1),), (("CS1027", 1),))],
            day_starts=(8.5, 9.5),
            disliked={"I02": cells},
        )
        instance.pinned[core] = Placement("Mon", 9.5)
        hill_climb_result = hill_climb(instance, restarts=1)
        self.assertNotEqual(
            hill_climb_result.assignment[Block("CS1027", 1, 0, 1)],
            Placement("Mon", 9.5),
        )
        self.assertLegal(instance, hill_climb_result.assignment)

    def test_moves_that_break_pairwise_constraints_are_refused(self):
        # Both blocks share I01, and only Mon 8:30 is penalty-free for each.
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS3357", "elective", [["I01"]], block_lengths=(1,)),
            ],
            day_starts=(8.5, 9.5),
            disliked={
                "I01": [
                    (day, start)
                    for day in ("Mon", "Tue", "Wed", "Thu", "Fri")
                    for start in (8.5, 9.5)
                    if (day, start) != ("Mon", 8.5)
                ]
            },
        )
        hill_climb_result = hill_climb(instance, restarts=1)
        self.assertLegal(instance, hill_climb_result.assignment)

    def test_every_restart_is_recorded_and_initial_comes_from_restart_0(self):
        hill_climb_result = hill_climb(_year1_instance(), restarts=5, seed=2)
        self.assertEqual(
            [record.restart for record in hill_climb_result.restarts], [0, 1, 2, 3, 4]
        )
        self.assertEqual(
            hill_climb_result.penalty_initial,
            hill_climb_result.restarts[0].start_total,
        )
        self.assertEqual(
            hill_climb_result.penalty_final,
            min(record.final_total for record in hill_climb_result.restarts),
        )

    def test_best_tie_goes_to_lower_restart(self):
        # Any timetable of this instance scores 0, so every restart ties and
        # restart 0's unshuffled Solver C result is kept.
        instance = _instance(
            [_course("CS3346", "elective", [["I01"]], block_lengths=(2,))]
        )
        hill_climb_result = hill_climb(instance, restarts=4, seed=9)
        self.assertEqual(
            hill_climb_result.assignment, solve(instance, "mrv_fc").assignment
        )

    def test_unsolvable_restarts_are_skipped(self):
        # Both blocks share I01 and are pinned to Mon 8:30, so Solver C finds
        # no timetable on any restart.
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS3357", "elective", [["I01"]], block_lengths=(1,)),
            ],
            day_starts=(8.5,),
        )
        instance.pinned[Block("CS3346", 1, 0, 1)] = Placement("Mon", 8.5)
        instance.pinned[Block("CS3357", 1, 0, 1)] = Placement("Mon", 8.5)
        hill_climb_result = hill_climb(instance, restarts=3)
        self.assertTrue(all(record.skipped for record in hill_climb_result.restarts))
        self.assertIsNone(hill_climb_result.assignment)
        self.assertIsNone(hill_climb_result.breakdown)
        self.assertIsNone(hill_climb_result.penalty_initial)
        self.assertIsNone(hill_climb_result.penalty_final)


class MoveScorerTest(unittest.TestCase):
    def assertDeltaMatchesRescore(self, instance, assignment, value_step=1):
        move_scorer = MoveScorer(instance)
        start_total = score(instance, assignment).total
        checked = 0
        for block in sorted(assignment, key=lambda b: (b.course, b.section, b.index)):
            for placement in domain(instance, block)[::value_step]:
                original = assignment[block]
                delta = move_scorer.delta(assignment, block, placement)
                self.assertEqual(assignment[block], original)
                assignment[block] = placement
                expected = score(instance, assignment).total - start_total
                assignment[block] = original
                self.assertEqual(delta, expected, f"{block} -> {placement}")
                checked += 1
        self.assertGreater(checked, 0)

    def test_delta_matches_full_rescore_on_every_move(self):
        # Moves include illegal ones on purpose: the delta is pure scoring.
        instance = _year1_instance()
        assignment = solve(instance, "mrv_fc").assignment
        self.assertDeltaMatchesRescore(instance, assignment)

    def test_delta_matches_full_rescore_on_base_fall(self):
        instance = build_term(load_course_data(DATA_PATH), "Fall 2025", 1000)
        assignment = solve(instance, "mrv_fc").assignment
        self.assertDeltaMatchesRescore(instance, assignment, value_step=4)

    def test_delta_counts_stream_gaps_on_both_days(self):
        # Moving CS3307 off Monday removes a 3h gap there and creates one on
        # Tuesday.
        instance = _instance(
            [
                _course("CS3305", "core", [["I01"]], block_lengths=(1,)),
                _course("CS3307", "core", [["I02"]], block_lengths=(1,)),
                _course("CS3331", "core", [["I03"]], block_lengths=(1,)),
            ],
            [Stream("Y3", 3, (("CS3305", 1), ("CS3307", 1), ("CS3331", 1)), ())],
        )
        assignment = {
            Block("CS3305", 1, 0, 1): Placement("Mon", 9.5),
            Block("CS3307", 1, 0, 1): Placement("Mon", 13.5),
            Block("CS3331", 1, 0, 1): Placement("Tue", 9.5),
        }
        move_scorer = MoveScorer(instance)
        block = Block("CS3307", 1, 0, 1)
        self.assertEqual(
            move_scorer.delta(assignment, block, Placement("Tue", 14.5)), 0
        )
        self.assertEqual(
            move_scorer.delta(assignment, block, Placement("Tue", 10.5)), -1
        )


class HillClimbSpeedTest(unittest.TestCase):
    def test_ten_restarts_on_a_base_term_finish_in_under_five_minutes(self):
        instance = build_term(load_course_data(DATA_PATH), "Winter 2026", 1000)
        started = time.perf_counter()
        hill_climb_result = hill_climb(instance, restarts=10, seed=1000)
        self.assertLess(time.perf_counter() - started, 300)
        self.assertEqual(len(hill_climb_result.restarts), 10)
        self.assertLessEqual(
            hill_climb_result.penalty_final, hill_climb_result.penalty_initial
        )


if __name__ == "__main__":
    unittest.main()
