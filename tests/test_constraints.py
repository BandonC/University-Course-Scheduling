import os
import unittest

from src.constraints import build_conflicts, overlaps
from src.instances import build_term, load_course_data
from src.model import Block, Course, Instance, Placement, Section, Stream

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


def _instance(courses, streams, may_overlap=()):
    return Instance(
        instance_id="hand-built",
        family="base",
        term="Fall 2025",
        seed=0,
        split="none",
        courses=tuple(courses),
        streams=tuple(streams),
        day_starts=(8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5),
        may_overlap=frozenset(frozenset(pair) for pair in may_overlap),
        instructor_disliked={},
    )


def _block(course, section=1, index=0, length=2):
    return Block(course=course, section=section, index=index, length=length)


class OverlapsTest(unittest.TestCase):
    def test_same_day_intersecting_intervals_overlap(self):
        self.assertTrue(overlaps(Placement("Mon", 9.5), 2, Placement("Mon", 10.5), 1))
        self.assertTrue(overlaps(Placement("Mon", 10.5), 1, Placement("Mon", 9.5), 2))

    def test_containment_overlaps(self):
        self.assertTrue(overlaps(Placement("Tue", 8.5), 3, Placement("Tue", 9.5), 1))

    def test_identical_placements_overlap(self):
        self.assertTrue(overlaps(Placement("Wed", 9.5), 1, Placement("Wed", 9.5), 1))

    def test_back_to_back_does_not_overlap(self):
        self.assertFalse(overlaps(Placement("Mon", 8.5), 2, Placement("Mon", 10.5), 1))
        self.assertFalse(overlaps(Placement("Mon", 10.5), 1, Placement("Mon", 8.5), 2))

    def test_different_days_do_not_overlap(self):
        self.assertFalse(overlaps(Placement("Mon", 9.5), 2, Placement("Tue", 9.5), 2))

    def test_evening_block(self):
        self.assertFalse(overlaps(Placement("Thu", 19.0), 3, Placement("Thu", 17.5), 1))
        self.assertTrue(overlaps(Placement("Thu", 19.0), 3, Placement("Thu", 21.0), 1))


class BuildConflictsTest(unittest.TestCase):
    def test_same_section_is_different_day(self):
        instance = _instance([_course("CS3305", "core", [["I01"]])], [])
        conflicts = build_conflicts(instance)
        long, short = _block("CS3305"), _block("CS3305", index=1, length=1)
        self.assertEqual(conflicts[long], {short: "different_day"})
        self.assertEqual(conflicts[short], {long: "different_day"})

    def test_same_section_beats_shared_instructor(self):
        instance = _instance([_course("CS3305", "core", [["I01", "I02"]])], [])
        conflicts = build_conflicts(instance)
        self.assertEqual(
            conflicts[_block("CS3305")][_block("CS3305", index=1, length=1)],
            "different_day",
        )

    def test_shared_instructor_is_no_overlap(self):
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]]),
                _course("CS4411", "elective", [["I02", "I01"]]),
            ],
            [],
        )
        conflicts = build_conflicts(instance)
        self.assertEqual(conflicts[_block("CS3346")][_block("CS4411")], "no_overlap")

    def test_two_sections_with_one_instructor_cannot_overlap(self):
        instance = _instance([_course("CS2210", "core", [["I01"], ["I01"]])], [])
        conflicts = build_conflicts(instance)
        self.assertEqual(
            conflicts[_block("CS2210", 1)][_block("CS2210", 2)], "no_overlap"
        )

    def test_unrelated_blocks_have_no_entry(self):
        instance = _instance(
            [
                _course("CS3346", "elective", [["I01"]]),
                _course("CS3357", "elective", [["I02"]]),
                _course("CS2210", "core", [["I03"], ["I04"]]),
            ],
            [],
        )
        conflicts = build_conflicts(instance)
        self.assertNotIn(_block("CS3357"), conflicts[_block("CS3346")])
        self.assertNotIn(_block("CS2210", 2), conflicts[_block("CS2210", 1)])

    def test_stream_clash_is_no_overlap(self):
        instance = _instance(
            [
                _course("CS2208", "core", [["I01"], ["I02"]]),
                _course("CS2210", "core", [["I03"], ["I04"]]),
            ],
            [
                Stream("Y2-A", 2, (("CS2208", 1), ("CS2210", 1)), ()),
                Stream("Y2-B", 2, (("CS2208", 2), ("CS2210", 2)), ()),
            ],
        )
        conflicts = build_conflicts(instance)
        self.assertEqual(
            conflicts[_block("CS2208", 1)][_block("CS2210", 1)], "no_overlap"
        )
        self.assertEqual(
            conflicts[_block("CS2208", 2)][_block("CS2210", 2)], "no_overlap"
        )
        # Different streams: section 1 may overlap section 2 of another course.
        self.assertNotIn(_block("CS2210", 2), conflicts[_block("CS2208", 1)])

    def test_option_sections_are_not_stream_clashes(self):
        # Core against option is H4, checked separately, not a pairwise rule.
        instance = _instance(
            [
                _course("CS1020", "core", [["I01"], ["I02"]]),
                _course("CS1027", "option", [["I03"], ["I04"]]),
                _course("CS1037", "option", [["I05"], ["I06"]]),
            ],
            [
                Stream("Y1-A", 1, (("CS1020", 1),), (("CS1027", 1), ("CS1037", 1))),
                Stream("Y1-B", 1, (("CS1020", 2),), (("CS1027", 2), ("CS1037", 2))),
            ],
        )
        conflicts = build_conflicts(instance)
        self.assertEqual(
            conflicts[_block("CS1027", 1)], {_block("CS1027", 1, 1, 1): "different_day"}
        )
        self.assertNotIn(_block("CS1037", 1), conflicts[_block("CS1020", 1)])

    def test_may_overlap_exempts_stream_clash(self):
        instance = _instance(
            [
                _course("CS2210", "core", [["I01"], ["I02"]]),
                _course("CS2212", "core", [["I03"], ["I04"]]),
            ],
            [
                Stream("Y2-A", 2, (("CS2210", 1), ("CS2212", 1)), ()),
                Stream("Y2-B", 2, (("CS2210", 2), ("CS2212", 2)), ()),
            ],
            may_overlap=[("CS2210", "CS2212")],
        )
        conflicts = build_conflicts(instance)
        self.assertNotIn(_block("CS2212", 1), conflicts[_block("CS2210", 1)])

    def test_shared_instructor_overrides_may_overlap(self):
        instance = _instance(
            [
                _course("CS2210", "core", [["I01"], ["I02"]]),
                _course("CS2212", "core", [["I01"], ["I04"]]),
            ],
            [
                Stream("Y2-A", 2, (("CS2210", 1), ("CS2212", 1)), ()),
                Stream("Y2-B", 2, (("CS2210", 2), ("CS2212", 2)), ()),
            ],
            may_overlap=[("CS2210", "CS2212")],
        )
        conflicts = build_conflicts(instance)
        self.assertEqual(
            conflicts[_block("CS2210", 1)][_block("CS2212", 1)], "no_overlap"
        )
        self.assertNotIn(_block("CS2212", 2), conflicts[_block("CS2210", 2)])

    def test_thesis_and_fourth_year_elective_cannot_overlap(self):
        instance = _instance(
            [
                _course("CS4490Z", "core", [["I01"]], block_lengths=(1,)),
                _course("CS4471", "elective", [["I02"]], block_lengths=(3,)),
                _course("CS3346", "elective", [["I03"]]),
            ],
            [Stream("Y4", 4, (("CS4490Z", 1),), ())],
        )
        conflicts = build_conflicts(instance)
        thesis = _block("CS4490Z", length=1)
        self.assertEqual(conflicts[thesis][_block("CS4471", length=3)], "no_overlap")
        self.assertEqual(conflicts[_block("CS4471", length=3)][thesis], "no_overlap")
        # H5 covers 4000-level electives only.
        self.assertNotIn(_block("CS3346"), conflicts[thesis])

    def test_every_block_is_a_key_and_entries_are_symmetric(self):
        fall = build_term(load_course_data(DATA_PATH), "Fall 2025", 1000)
        conflicts = build_conflicts(fall)
        self.assertEqual(len(conflicts), 65)
        for a, neighbours in conflicts.items():
            self.assertNotIn(a, neighbours)
            for b, kind in neighbours.items():
                self.assertEqual(conflicts[b][a], kind)

    def test_base_fall_has_every_kind(self):
        fall = build_term(load_course_data(DATA_PATH), "Fall 2025", 1000)
        conflicts = build_conflicts(fall)
        thesis = _block("CS4490Z", length=1)
        self.assertEqual(conflicts[thesis][_block("CS4471", length=3)], "no_overlap")
        self.assertEqual(
            conflicts[_block("CS2208", 1)][_block("CS2214", 1)], "no_overlap"
        )
        self.assertEqual(
            conflicts[_block("CS3305")][_block("CS3305", index=1, length=1)],
            "different_day",
        )


if __name__ == "__main__":
    unittest.main()
