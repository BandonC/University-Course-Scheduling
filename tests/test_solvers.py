import os
import random
import time
import unittest

from src.constraints import build_conflicts, option_group_ok, overlaps
from src.instances import build_term, domain, load_course_data
from src.model import Block, Course, Instance, Placement, Section, Stream
from src.solvers import _Search, solve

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


def _instance(courses, streams=(), day_starts=None, may_overlap=()):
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
        instructor_disliked={},
    )


def _small_year1_instance():
    return _instance(
        [
            _course("CS1020", "core", [["I01"], ["I02"]]),
            _course("CS1026", "core", [["I03"], ["I03"]]),
            _course("CS1027", "option", [["I04"], ["I05"]]),
            _course("CS1037", "option", [["I06"], ["I06"]]),
            _course("CS3346", "elective", [["I01"]], block_lengths=(3,)),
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
        day_starts=(8.5, 9.5, 10.5),
        may_overlap=[("CS1026", "CS1027")],
    )


def _single_instructor_instance(count, day_starts):
    # Every block shares I01, so no two may overlap: at most
    # 5 x len(day_starts) one-hour blocks fit.
    return _instance(
        [
            _course(f"CS34{n:02d}", "elective", [["I01"]], block_lengths=(1,))
            for n in range(count)
        ],
        day_starts=day_starts,
    )


def _blocks(instance):
    return [
        block
        for course in instance.courses
        for section in course.sections
        for block in section.blocks
    ]


def _generated_instance(seed):
    # Small, tight instances: a Year 1 stream pair with an option group plus a
    # few third-year courses on a cut-down grid, so both SOLVED and INFEASIBLE
    # outcomes occur.
    rng = random.Random(seed)
    instructors = [f"I{n:02d}" for n in range(1, rng.randint(2, 4) + 1)]
    shapes = [(1,), (2,), (2, 1), (1, 1), (3,)]

    def pick():
        return [rng.choice(instructors)]

    courses = [
        _course("CS1020", "core", [pick(), pick()], rng.choice(shapes)),
        _course("CS1026", "core", [pick(), pick()], rng.choice(shapes)),
        _course("CS1027", "option", [pick(), pick()], rng.choice(shapes)),
    ]
    third_year = []
    for n in range(rng.randint(1, 3)):
        kind = rng.choice(["core", "elective"])
        code = f"CS33{n:02d}"
        courses.append(_course(code, kind, [pick()], rng.choice(shapes)))
        if kind == "core":
            third_year.append((code, 1))
    streams = [
        Stream("Y1-A", 1, (("CS1020", 1), ("CS1026", 1)), (("CS1027", 1),)),
        Stream("Y1-B", 1, (("CS1020", 2), ("CS1026", 2)), (("CS1027", 2),)),
    ]
    if third_year:
        streams.append(Stream("Y3", 3, tuple(third_year), ()))
    all_starts = (8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5)
    day_starts = tuple(sorted(rng.sample(all_starts, rng.randint(1, 2))))
    instance = _instance(
        courses, streams, day_starts=day_starts, may_overlap=[("CS1026", "CS1027")]
    )
    # Fewer days make infeasibility reachable in a small search.
    return instance


class SolverAssertions(unittest.TestCase):
    def assertValidTimetable(self, instance, assignment):
        blocks = _blocks(instance)
        self.assertEqual(set(assignment), set(blocks))
        for block in blocks:
            self.assertIn(assignment[block], domain(instance, block))
        for a, neighbours in build_conflicts(instance).items():
            for b, kind in neighbours.items():
                if kind == "different_day":
                    self.assertNotEqual(assignment[a].day, assignment[b].day)
                else:
                    self.assertFalse(
                        overlaps(assignment[a], a.length, assignment[b], b.length),
                        f"{a} overlaps {b}",
                    )
        for stream in instance.streams:
            self.assertIsNot(option_group_ok(instance, assignment, stream), False)


class BasicSolverTest(SolverAssertions):
    def test_solves_small_hand_built_instance(self):
        instance = _small_year1_instance()
        solver_result = solve(instance, "basic")
        self.assertEqual(solver_result.status, "SOLVED")
        self.assertValidTimetable(instance, solver_result.assignment)
        for stream in instance.streams:
            self.assertIs(
                option_group_ok(instance, solver_result.assignment, stream), True
            )

    def test_unconstrained_blocks_take_first_value_with_no_backtracks(self):
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS3357", "elective", [["I02"]], block_lengths=(1,)),
            ]
        )
        solver_result = solve(instance, "basic")
        self.assertEqual(solver_result.status, "SOLVED")
        self.assertEqual(solver_result.nodes, 2)
        self.assertEqual(solver_result.backtracks, 0)
        for placement in solver_result.assignment.values():
            self.assertEqual(placement, Placement("Mon", 8.5))

    def test_value_order_is_followed(self):
        # Same section, so block 1 must leave Monday: first value is Tue 8:30.
        instance = _instance([_course("CS3305", "core", [["I01"]])])
        assignment = solve(instance, "basic").assignment
        self.assertEqual(assignment[Block("CS3305", 1, 0, 2)], Placement("Mon", 8.5))
        self.assertEqual(assignment[Block("CS3305", 1, 1, 1)], Placement("Tue", 8.5))

    def test_infeasible_instance(self):
        instance = _single_instructor_instance(6, day_starts=(8.5,))
        solver_result = solve(instance, "basic")
        self.assertEqual(solver_result.status, "INFEASIBLE")
        self.assertIsNone(solver_result.assignment)
        self.assertGreater(solver_result.backtracks, 0)

    def test_infeasible_option_group(self):
        # With one daily start, the core's five same-section blocks fill
        # every weekday, so the only option section always clashes (H4).
        instance = _instance(
            [
                _course("CS1020", "core", [["I01"]], block_lengths=(1, 1, 1, 1, 1)),
                _course("CS1027", "option", [["I02"]], block_lengths=(1,)),
            ],
            [Stream("Y1-A", 1, (("CS1020", 1),), (("CS1027", 1),))],
            day_starts=(8.5,),
        )
        self.assertEqual(solve(instance, "basic").status, "INFEASIBLE")

    def test_limit_when_max_nodes_is_small(self):
        instance = _small_year1_instance()
        solver_result = solve(instance, "basic", max_nodes=3)
        self.assertEqual(solver_result.status, "LIMIT")
        self.assertEqual(solver_result.nodes, 3)
        self.assertIsNone(solver_result.assignment)

    def test_limit_on_infeasible_instance_before_exhausting(self):
        instance = _single_instructor_instance(6, day_starts=(8.5,))
        self.assertEqual(solve(instance, "basic", max_nodes=10).status, "LIMIT")

    def test_limit_when_time_runs_out(self):
        instance = _single_instructor_instance(6, day_starts=(8.5,))
        solver_result = solve(instance, "basic", max_seconds=0)
        self.assertEqual(solver_result.status, "LIMIT")
        self.assertEqual(solver_result.nodes, 0)

    def test_pinned_block_keeps_its_pin(self):
        instance = _single_instructor_instance(2, day_starts=(8.5,))
        pinned_block = Block("CS3400", 1, 0, 1)
        instance.pinned[pinned_block] = Placement("Wed", 8.5)
        assignment = solve(instance, "basic").assignment
        self.assertEqual(assignment[pinned_block], Placement("Wed", 8.5))
        self.assertEqual(assignment[Block("CS3401", 1, 0, 1)], Placement("Mon", 8.5))

    def test_counts_are_deterministic(self):
        instance = _small_year1_instance()
        first, second = solve(instance, "basic"), solve(instance, "basic")
        self.assertEqual(
            (first.nodes, first.backtracks, first.assignment),
            (second.nodes, second.backtracks, second.assignment),
        )

    def test_solves_base_terms(self):
        course_data = load_course_data(DATA_PATH)
        for term in ("Fall 2025", "Winter 2026"):
            instance = build_term(course_data, term, 1000)
            solver_result = solve(instance, "basic")
            self.assertEqual(solver_result.status, "SOLVED", term)
            self.assertValidTimetable(instance, solver_result.assignment)


class MrvSolverTest(SolverAssertions):
    def _search(self, instance):
        return _Search(instance, "mrv", 1_000_000, 10.0, time.perf_counter_ns())

    def test_fewest_consistent_values_first(self):
        instance = _single_instructor_instance(3, day_starts=(8.5, 9.5))
        search = self._search(instance)
        # Wed 8:30 removes one value from each neighbour; a pin is smaller still.
        search.assignment[Block("CS3400", 1, 0, 1)] = Placement("Wed", 8.5)
        instance.pinned[Block("CS3402", 1, 0, 1)] = Placement("Fri", 9.5)
        search.domains[Block("CS3402", 1, 0, 1)] = (Placement("Fri", 9.5),)
        self.assertEqual(search._select_block(), Block("CS3402", 1, 0, 1))

    def test_tie_prefers_higher_priority(self):
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS3357", "option", [["I02"]], block_lengths=(1,)),
                _course("CS3399", "core", [["I03"]], block_lengths=(1,)),
            ]
        )
        self.assertEqual(
            self._search(instance)._select_block(), Block("CS3399", 1, 0, 1)
        )

    def test_tie_prefers_longer_block(self):
        # 2h and 3h blocks both have 45 values on the full grid.
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(2,)),
                _course("CS3357", "elective", [["I02"]], block_lengths=(3,)),
            ]
        )
        self.assertEqual(
            self._search(instance)._select_block(), Block("CS3357", 1, 0, 3)
        )

    def test_tie_prefers_more_neighbours(self):
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS3357", "elective", [["I02"]], block_lengths=(1,)),
                _course("CS3388", "elective", [["I02"]], block_lengths=(1,)),
            ]
        )
        self.assertEqual(
            self._search(instance)._select_block(), Block("CS3357", 1, 0, 1)
        )

    def test_tie_falls_back_to_course_section_index(self):
        instance = _instance(
            [
                _course("CS3357", "elective", [["I01"]], block_lengths=(1,)),
                _course("CS3346", "elective", [["I02"]], block_lengths=(1,)),
            ]
        )
        self.assertEqual(
            self._search(instance)._select_block(), Block("CS3346", 1, 0, 1)
        )

    def test_tie_order_is_priority_then_length_then_neighbours(self):
        # The elective 3h block has more neighbours and is longer, but the
        # 1h core block wins on priority; a 1h block has more values (50 vs
        # 45), so the comparison is made with equal counts via pins.
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]], block_lengths=(3,)),
                _course("CS3357", "elective", [["I01"]], block_lengths=(3,)),
                _course("CS3399", "core", [["I02"]], block_lengths=(1,)),
            ]
        )
        search = self._search(instance)
        for block in search.blocks:
            search.domains[block] = (Placement("Mon", 8.5), Placement("Tue", 8.5))
        self.assertEqual(search._select_block(), Block("CS3399", 1, 0, 1))
        search.domains[Block("CS3399", 1, 0, 1)] = (
            Placement("Mon", 8.5),
            Placement("Tue", 8.5),
            Placement("Wed", 8.5),
        )
        self.assertEqual(search._select_block(), Block("CS3346", 1, 0, 3))

    def test_mrv_ignores_h4_when_counting(self):
        # Every CS1027 value breaks H4 once the core is placed, but MRV still
        # counts them as consistent, so CS1027 is not chosen as a dead end.
        instance = _instance(
            [
                _course("CS1020", "core", [["I01"]], block_lengths=(1, 1, 1, 1, 1)),
                _course("CS1027", "option", [["I02"]], block_lengths=(1,)),
            ],
            [Stream("Y1-A", 1, (("CS1020", 1),), (("CS1027", 1),))],
            day_starts=(8.5,),
        )
        search = self._search(instance)
        for index, day in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri")):
            search.assignment[Block("CS1020", 1, index, 1)] = Placement(day, 8.5)
        self.assertEqual(search._consistent_count(Block("CS1027", 1, 0, 1)), 5)

    def test_solves_small_hand_built_instance(self):
        instance = _small_year1_instance()
        solver_result = solve(instance, "mrv")
        self.assertEqual(solver_result.status, "SOLVED")
        self.assertValidTimetable(instance, solver_result.assignment)

    def test_infeasible_and_limit(self):
        instance = _single_instructor_instance(6, day_starts=(8.5,))
        self.assertEqual(solve(instance, "mrv").status, "INFEASIBLE")
        self.assertEqual(solve(instance, "mrv", max_nodes=2).status, "LIMIT")

    def test_agrees_with_basic_on_generated_instances(self):
        # A LIMIT run proves nothing either way, so only runs where both
        # solvers finish are compared; the cap keeps the test fast.
        statuses = []
        for seed in range(40):
            instance = _generated_instance(seed)
            basic = solve(instance, "basic", max_nodes=20_000)
            mrv = solve(instance, "mrv", max_nodes=20_000)
            if "LIMIT" in (basic.status, mrv.status):
                continue
            self.assertEqual(basic.status, mrv.status, f"seed {seed}")
            if mrv.status == "SOLVED":
                self.assertValidTimetable(instance, mrv.assignment)
            statuses.append(mrv.status)
        self.assertGreaterEqual(len(statuses), 35)
        self.assertEqual(set(statuses), {"SOLVED", "INFEASIBLE"})

    def test_solves_base_terms(self):
        course_data = load_course_data(DATA_PATH)
        for term in ("Fall 2025", "Winter 2026"):
            instance = build_term(course_data, term, 1000)
            solver_result = solve(instance, "mrv")
            self.assertEqual(solver_result.status, "SOLVED", term)
            self.assertValidTimetable(instance, solver_result.assignment)


class SolveArgumentsTest(unittest.TestCase):
    def test_unknown_method_rejected(self):
        with self.assertRaises(ValueError):
            solve(_small_year1_instance(), "dfs")


if __name__ == "__main__":
    unittest.main()
