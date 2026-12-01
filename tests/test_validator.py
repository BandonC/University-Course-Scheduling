import ast
import os
import random
import unittest

from src.instances import build_term, load_course_data, planted_variant
from src.local_search import hill_climb
from src.model import Block, Course, Instance, Placement, Section, Stream
from src.solvers import solve
from src.validator import validate

VALIDATOR_PATH = os.path.join(os.path.dirname(__file__), "..", "src", "validator.py")
DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)
SOLVER_CHECK_NODES = 20_000
FULL_GRID = (8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5)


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


def _instance(courses, streams, may_overlap=(), pinned=None, day_starts=FULL_GRID):
    return Instance(
        instance_id="hand-built",
        family="base",
        term="Fall 2025",
        seed=0,
        split="none",
        courses=tuple(courses),
        streams=tuple(streams),
        day_starts=day_starts,
        may_overlap=frozenset(frozenset(pair) for pair in may_overlap),
        instructor_disliked={},
        pinned=pinned or {},
    )


def _block(course, section=1, index=0, length=2):
    return Block(course=course, section=section, index=index, length=length)


THESIS_BLOCK = _block("CS4490Z", length=1)
Y1_STREAMS = (
    Stream("Y1-A", 1, (("CS1020", 1), ("CS1026", 1)), (("CS1027", 1),)),
    Stream("Y1-B", 1, (("CS1020", 2), ("CS1026", 2)), (("CS1027", 2),)),
    Stream("Y4", 4, (("CS4490Z", 1),), ()),
)


def _small_term(
    cs1027_instructors=(["I05"], ["I06"]),
    cs1020_instructors=(["I01"], ["I02"]),
    may_overlap=(("CS1026", "CS1027"),),
    pinned=None,
    day_starts=FULL_GRID,
):
    courses = (
        _course("CS1020", "core", cs1020_instructors),
        _course("CS1026", "core", (["I03"], ["I04"])),
        _course("CS1027", "option", cs1027_instructors),
        _course("CS3357", "elective", (["I09"],)),
        _course("CS4411", "elective", (["I08"],)),
        _course("CS4472", "elective", (["I10"],), block_lengths=(3,)),
        _course("CS4490Z", "core", (["I07"],), block_lengths=(1,)),
    )
    return _instance(courses, Y1_STREAMS, may_overlap, pinned, day_starts)


def _valid_timetable():
    return {
        _block("CS1020", 1, 0, 2): Placement("Mon", 8.5),
        _block("CS1020", 1, 1, 1): Placement("Wed", 8.5),
        _block("CS1020", 2, 0, 2): Placement("Mon", 10.5),
        _block("CS1020", 2, 1, 1): Placement("Wed", 10.5),
        _block("CS1026", 1, 0, 2): Placement("Tue", 8.5),
        _block("CS1026", 1, 1, 1): Placement("Thu", 8.5),
        _block("CS1026", 2, 0, 2): Placement("Tue", 10.5),
        _block("CS1026", 2, 1, 1): Placement("Thu", 10.5),
        _block("CS1027", 1, 0, 2): Placement("Mon", 13.5),
        _block("CS1027", 1, 1, 1): Placement("Wed", 13.5),
        _block("CS1027", 2, 0, 2): Placement("Tue", 13.5),
        _block("CS1027", 2, 1, 1): Placement("Thu", 13.5),
        _block("CS3357", 1, 0, 2): Placement("Thu", 15.5),
        _block("CS3357", 1, 1, 1): Placement("Tue", 15.5),
        _block("CS4411", 1, 0, 2): Placement("Fri", 9.5),
        _block("CS4411", 1, 1, 1): Placement("Mon", 15.5),
        _block("CS4472", 1, 0, 3): Placement("Thu", 19.0),
        THESIS_BLOCK: Placement("Fri", 8.5),
    }


def _with(assignment, block, placement):
    changed = dict(assignment)
    changed[block] = placement
    return changed


def _rules(violations):
    return [violation.rule for violation in violations]


class ValidTimetableTest(unittest.TestCase):
    def test_valid_timetable_has_no_violations(self):
        self.assertEqual(validate(_small_term(), _valid_timetable()), [])

    def test_back_to_back_blocks_do_not_overlap(self):
        # CS1020 s1 block 0 ends at 10.5, CS1020 s2 block 0 starts at 10.5, same
        # instructor: touching is allowed.
        instance = _small_term(cs1020_instructors=(["I01"], ["I01"]))
        self.assertEqual(validate(instance, _valid_timetable()), [])


class CompleteTest(unittest.TestCase):
    def test_missing_block_is_reported(self):
        assignment = _valid_timetable()
        del assignment[_block("CS4411", 1, 1, 1)]
        violations = validate(_small_term(), assignment)
        self.assertEqual(_rules(violations), ["COMPLETE"])
        self.assertEqual(violations[0].blocks, (_block("CS4411", 1, 1, 1),))

    def test_missing_option_block_skips_h4_rather_than_guessing(self):
        assignment = _valid_timetable()
        del assignment[_block("CS1027", 1, 0, 2)]
        self.assertEqual(_rules(validate(_small_term(), assignment)), ["COMPLETE"])

    def test_unknown_block_is_reported(self):
        unknown = _block("CS9999", 1, 0, 2)
        assignment = _with(_valid_timetable(), unknown, Placement("Fri", 14.5))
        violations = validate(_small_term(), assignment)
        self.assertEqual(_rules(violations), ["COMPLETE"])
        self.assertEqual(violations[0].blocks, (unknown,))

    def test_block_with_wrong_length_is_unknown(self):
        wrong_length = _block("CS4411", 1, 1, 2)
        assignment = _valid_timetable()
        del assignment[_block("CS4411", 1, 1, 1)]
        assignment[wrong_length] = Placement("Mon", 15.5)
        self.assertEqual(
            _rules(validate(_small_term(), assignment)), ["COMPLETE", "COMPLETE"]
        )


class DomainTest(unittest.TestCase):
    def assert_domain_only(self, block, placement, instance=None):
        assignment = _with(_valid_timetable(), block, placement)
        violations = validate(instance or _small_term(), assignment)
        self.assertEqual(_rules(violations), ["DOMAIN"])
        self.assertEqual(violations[0].blocks, (block,))

    def test_start_off_the_half_hour(self):
        self.assert_domain_only(_block("CS4411", 1, 1, 1), Placement("Mon", 9.0))

    def test_block_ending_after_6_30(self):
        self.assert_domain_only(_block("CS4411", 1, 0, 2), Placement("Fri", 17.5))

    def test_evening_start_for_a_2h_block(self):
        self.assert_domain_only(_block("CS4411", 1, 0, 2), Placement("Fri", 19.0))

    def test_weekend_day(self):
        self.assert_domain_only(_block("CS4411", 1, 1, 1), Placement("Sat", 9.5))

    def test_start_removed_by_congestion(self):
        instance = _small_term(day_starts=(8.5, 10.5, 13.5, 15.5, 17.5))
        self.assert_domain_only(
            _block("CS4411", 1, 0, 2), Placement("Fri", 11.5), instance
        )


class InstructorClashTest(unittest.TestCase):
    def test_two_sections_of_one_course_with_one_instructor(self):
        instance = _small_term(cs1020_instructors=(["I01"], ["I01"]))
        assignment = _with(
            _valid_timetable(), _block("CS1020", 2, 0, 2), Placement("Mon", 9.5)
        )
        violations = validate(instance, assignment)
        self.assertEqual(_rules(violations), ["H1"])
        self.assertEqual(
            set(violations[0].blocks),
            {_block("CS1020", 1, 0, 2), _block("CS1020", 2, 0, 2)},
        )

    def test_may_overlap_pair_with_shared_instructor_still_fails(self):
        # CS1026 and CS1027 may overlap (prerequisite), but not when one person
        # teaches both.
        instance = _small_term(cs1027_instructors=(["I03"], ["I06"]))
        assignment = _with(
            _valid_timetable(), _block("CS1027", 1, 0, 2), Placement("Tue", 8.5)
        )
        self.assertEqual(_rules(validate(instance, assignment)), ["H1"])

    def test_co_taught_section_blocks_both_instructors(self):
        instance = _small_term(cs1027_instructors=(["I05", "I08"], ["I06"]))
        assignment = _with(
            _valid_timetable(), _block("CS4411", 1, 1, 1), Placement("Mon", 14.5)
        )
        self.assertEqual(_rules(validate(instance, assignment)), ["H1"])


class StreamClashTest(unittest.TestCase):
    def test_core_courses_in_one_stream_overlap(self):
        assignment = _with(
            _valid_timetable(), _block("CS1026", 1, 0, 2), Placement("Mon", 9.5)
        )
        violations = validate(_small_term(), assignment)
        self.assertEqual(_rules(violations), ["H2"])
        self.assertIn("Y1-A", violations[0].detail)

    def test_same_course_in_different_streams_may_overlap(self):
        assignment = _with(
            _valid_timetable(), _block("CS1026", 2, 0, 2), Placement("Tue", 9.5)
        )
        self.assertEqual(validate(_small_term(), assignment), [])

    def test_may_overlap_pair_is_exempt(self):
        instance = _small_term(may_overlap=(("CS1026", "CS1027"), ("CS1020", "CS1026")))
        assignment = _with(
            _valid_timetable(), _block("CS1026", 1, 0, 2), Placement("Mon", 9.5)
        )
        self.assertEqual(validate(instance, assignment), [])

    def test_single_section_courses_in_both_streams_report_once(self):
        courses = (
            _course("CS2209", "core", (["I01"],)),
            _course("CS2211", "core", (["I02"],)),
        )
        streams = (
            Stream("Y2-A", 2, (("CS2209", 1), ("CS2211", 1)), ()),
            Stream("Y2-B", 2, (("CS2209", 1), ("CS2211", 1)), ()),
        )
        assignment = {
            _block("CS2209", 1, 0, 2): Placement("Fri", 9.5),
            _block("CS2209", 1, 1, 1): Placement("Mon", 9.5),
            _block("CS2211", 1, 0, 2): Placement("Fri", 9.5),
            _block("CS2211", 1, 1, 1): Placement("Wed", 9.5),
        }
        violations = validate(_instance(courses, streams), assignment)
        self.assertEqual(_rules(violations), ["H2"])
        self.assertIn("Y2-A", violations[0].detail)
        self.assertIn("Y2-B", violations[0].detail)


class SameDayTest(unittest.TestCase):
    def test_two_blocks_of_one_section_on_one_day(self):
        assignment = _with(
            _valid_timetable(), _block("CS1020", 1, 1, 1), Placement("Mon", 15.5)
        )
        violations = validate(_small_term(), assignment)
        self.assertEqual(_rules(violations), ["H3"])
        self.assertEqual(
            violations[0].blocks,
            (_block("CS1020", 1, 0, 2), _block("CS1020", 1, 1, 1)),
        )


class OptionGroupTest(unittest.TestCase):
    def test_only_option_section_clashes_with_core(self):
        assignment = _with(
            _valid_timetable(), _block("CS1027", 1, 0, 2), Placement("Mon", 8.5)
        )
        violations = validate(_small_term(), assignment)
        self.assertEqual(_rules(violations), ["H4"])
        self.assertIn("Y1-A", violations[0].detail)

    def test_overlap_with_may_overlap_core_is_ignored(self):
        assignment = _with(
            _valid_timetable(), _block("CS1027", 1, 0, 2), Placement("Tue", 8.5)
        )
        self.assertEqual(validate(_small_term(), assignment), [])

    def test_one_clear_option_section_is_enough(self):
        courses = (
            _course("CS1020", "core", (["I01"],)),
            _course("CS1027", "option", (["I05"],)),
            _course("CS1037", "option", (["I06"],)),
        )
        streams = (Stream("Y1-A", 1, (("CS1020", 1),), (("CS1027", 1), ("CS1037", 1))),)
        assignment = {
            _block("CS1020", 1, 0, 2): Placement("Mon", 8.5),
            _block("CS1020", 1, 1, 1): Placement("Wed", 8.5),
            _block("CS1027", 1, 0, 2): Placement("Mon", 9.5),
            _block("CS1027", 1, 1, 1): Placement("Wed", 13.5),
            _block("CS1037", 1, 0, 2): Placement("Tue", 8.5),
            _block("CS1037", 1, 1, 1): Placement("Thu", 8.5),
        }
        instance = _instance(courses, streams)
        self.assertEqual(validate(instance, assignment), [])
        assignment[_block("CS1037", 1, 1, 1)] = Placement("Wed", 8.5)
        self.assertEqual(_rules(validate(instance, assignment)), ["H4"])


class ThesisTest(unittest.TestCase):
    def test_senior_elective_overlaps_thesis(self):
        assignment = _with(
            _valid_timetable(), _block("CS4411", 1, 0, 2), Placement("Fri", 8.5)
        )
        violations = validate(_small_term(), assignment)
        self.assertEqual(_rules(violations), ["H5"])
        self.assertEqual(
            violations[0].blocks, (THESIS_BLOCK, _block("CS4411", 1, 0, 2))
        )

    def test_3000_level_elective_may_overlap_thesis(self):
        assignment = _with(
            _valid_timetable(), _block("CS3357", 1, 0, 2), Placement("Fri", 8.5)
        )
        self.assertEqual(validate(_small_term(), assignment), [])


class PinTest(unittest.TestCase):
    def test_thesis_moved_off_its_pin(self):
        instance = _small_term(pinned={THESIS_BLOCK: Placement("Mon", 8.5)})
        violations = validate(instance, _valid_timetable())
        self.assertEqual(_rules(violations), ["H6"])
        self.assertEqual(violations[0].blocks, (THESIS_BLOCK,))

    def test_pinned_value_outside_grid_is_valid(self):
        # Congestion can remove 8:30 from the grid; the pin still holds (section 5).
        instance = _small_term(
            day_starts=(13.5, 15.5),
            pinned={THESIS_BLOCK: Placement("Fri", 8.5)},
        )
        violations = validate(instance, _valid_timetable())
        self.assertNotIn(THESIS_BLOCK, [b for v in violations for b in v.blocks])
        self.assertIn("DOMAIN", _rules(violations))


class IndependenceTest(unittest.TestCase):
    def test_imports_only_model_from_src(self):
        with open(VALIDATOR_PATH) as source:
            tree = ast.parse(source.read())
        src_imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            src_imports.update(name for name in names if name.startswith("src"))
        self.assertEqual(src_imports, {"src.model"})


if __name__ == "__main__":
    unittest.main()


def _generated_term(seed):
    # Small random terms with a tight grid and few instructors, so the solvers
    # meet real conflicts, H4 and the occasional infeasible case.
    rng = random.Random(seed)
    instructors = [f"I{number:02d}" for number in range(1, rng.randint(3, 5) + 1)]
    shapes = ((2, 1), (3,), (1,), (2,))

    def teachers():
        return [rng.sample(instructors, rng.choice((1, 1, 2)))]

    year1_core = [
        _course(code, "core", teachers() + teachers(), rng.choice(shapes))
        for code in ("CS1020", "CS1026")
    ]
    options = [
        _course(code, "option", teachers() + teachers(), rng.choice(shapes))
        for code in rng.sample(("CS1027", "CS1037"), rng.randint(1, 2))
    ]
    electives = [
        _course(code, "elective", teachers(), rng.choice(shapes))
        for code in rng.sample(("CS3357", "CS4411", "CS4472"), rng.randint(1, 3))
    ]
    thesis = _course("CS4490Z", "core", teachers(), (1,))
    courses = sorted(
        year1_core + options + electives + [thesis], key=lambda course: course.code
    )
    option_codes = sorted(course.code for course in options)
    streams = (
        Stream(
            "Y1-A",
            1,
            (("CS1020", 1), ("CS1026", 1)),
            tuple((code, 1) for code in option_codes),
        ),
        Stream(
            "Y1-B",
            1,
            (("CS1020", 2), ("CS1026", 2)),
            tuple((code, 2) for code in option_codes),
        ),
        Stream("Y4", 4, (("CS4490Z", 1),), ()),
    )
    day_starts = tuple(sorted(rng.sample(FULL_GRID, rng.randint(2, 4))))
    may_overlap = (("CS1026", "CS1027"),) if rng.random() < 0.5 else ()
    return _instance(courses, streams, may_overlap, day_starts=day_starts)


class SolverOutputTest(unittest.TestCase):
    # R2.4: every timetable a solver returns must pass the validator.
    METHODS = ("basic", "mrv", "mrv_fc")

    def assert_valid(self, instance, solver_result):
        self.assertIsNotNone(solver_result.assignment)
        self.assertEqual(validate(instance, solver_result.assignment), [])

    def assert_returned_timetable_valid(self, instance, solver_result):
        if solver_result.status == "SOLVED":
            self.assert_valid(instance, solver_result)
        else:
            self.assertIsNone(solver_result.assignment)

    def test_base_terms_with_winter_pinned_from_fall(self):
        course_data = load_course_data(DATA_PATH)
        fall = build_term(course_data, "Fall 2025", 1000)
        fall_results = {
            method: solve(fall, method, max_nodes=SOLVER_CHECK_NODES)
            for method in self.METHODS
        }
        for method, solver_result in fall_results.items():
            with self.subTest(term="Fall 2025", method=method):
                self.assert_returned_timetable_valid(fall, solver_result)
        self.assertEqual(fall_results["mrv_fc"].status, "SOLVED")
        # H6: the Winter pin comes from Fall Solver C (section 6).
        pinned = {
            block: placement
            for block, placement in fall_results["mrv_fc"].assignment.items()
            if block.course == THESIS_BLOCK.course
        }
        winter = build_term(course_data, "Winter 2026", 1000, pinned=pinned)
        for method in self.METHODS:
            with self.subTest(term="Winter 2026", method=method):
                # Solver A reaches the pinned thesis last in its fixed order and
                # hits the limit, so only returned timetables are checked here.
                solver_result = solve(winter, method, max_nodes=SOLVER_CHECK_NODES)
                self.assert_returned_timetable_valid(winter, solver_result)
                if method == "mrv_fc":
                    self.assertEqual(solver_result.status, "SOLVED")

    def test_small_generated_instances(self):
        solved = 0
        for seed in range(30):
            instance = _generated_term(seed)
            for method in self.METHODS:
                with self.subTest(seed=seed, method=method):
                    solver_result = solve(
                        instance, method, max_nodes=SOLVER_CHECK_NODES
                    )
                    solved += solver_result.status == "SOLVED"
                    self.assert_returned_timetable_valid(instance, solver_result)
        # Most seeds must solve, or this test validates almost nothing.
        self.assertGreater(solved, 60)


class HillClimbAndPlantedOutputTest(unittest.TestCase):
    # R2.5: hill climbing results and Solver C on planted instances must validate.
    @classmethod
    def setUpClass(cls):
        course_data = load_course_data(DATA_PATH)
        cls.fall = build_term(course_data, "Fall 2025", 1000)
        fall_solver_result = solve(cls.fall, "mrv_fc")
        pinned = {
            block: placement
            for block, placement in fall_solver_result.assignment.items()
            if block.course == THESIS_BLOCK.course
        }
        cls.winter = build_term(course_data, "Winter 2026", 1000, pinned=pinned)

    def test_hill_climbing_on_base_terms(self):
        for instance in (self.fall, self.winter):
            with self.subTest(term=instance.term):
                climb = hill_climb(instance, restarts=10, seed=instance.seed)
                self.assertIsNotNone(climb.assignment)
                self.assertEqual(validate(instance, climb.assignment), [])
                self.assertLessEqual(climb.penalty_final, climb.penalty_initial)

    def test_solver_c_on_planted_development_instances(self):
        for base in (self.fall, self.winter):
            for seed in range(20):
                with self.subTest(term=base.term, seed=seed):
                    planted = planted_variant(base, seed)
                    if planted is None:
                        continue
                    solver_result = solve(planted, "mrv_fc")
                    # Planted instances are solvable by construction (10.1).
                    self.assertEqual(solver_result.status, "SOLVED")
                    self.assertEqual(validate(planted, solver_result.assignment), [])
