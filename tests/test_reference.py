import os
import unittest

from src.instances import build_term, domain, load_course_data
from src.model import Block, Placement
from src.reference import reference_instance

DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)
FALL = "Fall 2025"
WINTER = "Winter 2026"


class ReferenceInstanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course_data = load_course_data(DATA_PATH)
        cls.fall, cls.fall_assignment = reference_instance(cls.course_data, FALL, 1000)
        cls.winter, cls.winter_assignment = reference_instance(
            cls.course_data, WINTER, 1000
        )
        cls.entries = {entry["code"]: entry for entry in cls.course_data["courses"]}

    def _course(self, instance, code):
        return next(course for course in instance.courses if course.code == code)

    def test_identity_fields(self):
        self.assertEqual(self.fall.instance_id, "reference-F25-1000")
        self.assertEqual(self.winter.instance_id, "reference-W26-1000")
        self.assertEqual(self.fall.family, "reference")
        self.assertEqual(self.fall.split, "none")

    def test_only_courses_with_real_times_are_included(self):
        fall_codes = {course.code for course in self.fall.courses}
        winter_codes = {course.code for course in self.winter.courses}
        for code in ("CS2208", "CS3331", "CS3342", "CS4481", "CS4482"):
            self.assertNotIn(code, fall_codes)
        for code in ("CS2208", "CS3340", "CS4433"):
            self.assertNotIn(code, winter_codes)
        self.assertIn("CS2209", fall_codes)
        self.assertIn("CS4490Z", winter_codes)

    def test_real_section_counts_capped_at_two(self):
        self.assertEqual(len(self._course(self.fall, "CS1020").sections), 1)
        self.assertEqual(len(self._course(self.fall, "CS1026").sections), 2)
        # Winter CS1027 lists three sections; the first two are kept.
        winter_cs1027 = self._course(self.winter, "CS1027")
        self.assertEqual(
            [section.instructors for section in winter_cs1027.sections],
            [frozenset({"I04"}), frozenset({"I04"})],
        )

    def test_sections_keep_their_real_instructors(self):
        fall_cs2211 = self._course(self.fall, "CS2211")
        self.assertEqual(
            [section.instructors for section in fall_cs2211.sections],
            [frozenset({"I28"}), frozenset({"I07"})],
        )

    def test_placements_are_the_real_times_longest_block_first(self):
        for term, instance, assignment in (
            (FALL, self.fall, self.fall_assignment),
            (WINTER, self.winter, self.winter_assignment),
        ):
            for course in instance.courses:
                real_times = self.entries[course.code]["offerings"][term]["real_times"]
                for section, real_blocks in zip(course.sections, real_times):
                    for block, (day, start, length) in zip(section.blocks, real_blocks):
                        with self.subTest(term=term, block=block):
                            self.assertEqual(block.length, length)
                            self.assertEqual(assignment[block], Placement(day, start))
                    lengths = [block.length for block in section.blocks]
                    self.assertEqual(lengths, sorted(lengths, reverse=True))

    def test_assignment_covers_exactly_the_instance_blocks(self):
        for instance, assignment in (
            (self.fall, self.fall_assignment),
            (self.winter, self.winter_assignment),
        ):
            blocks = {
                block
                for course in instance.courses
                for section in course.sections
                for block in section.blocks
            }
            self.assertEqual(set(assignment), blocks)

    def test_every_real_placement_fits_the_time_grid(self):
        for instance, assignment in (
            (self.fall, self.fall_assignment),
            (self.winter, self.winter_assignment),
        ):
            for block, placement in assignment.items():
                with self.subTest(instance=instance.instance_id, block=block):
                    self.assertIn(placement, domain(instance, block))

    def test_single_section_core_course_is_in_both_streams(self):
        streams = {stream.stream_id: stream for stream in self.winter.streams}
        for stream_id in ("Y2-A", "Y2-B"):
            self.assertIn(("CS2209", 1), streams[stream_id].core_sections)
            self.assertIn(("CS2211", 1), streams[stream_id].core_sections)
        fall_streams = {stream.stream_id: stream for stream in self.fall.streams}
        self.assertIn(("CS1026", 2), fall_streams["Y1-B"].core_sections)
        self.assertIn(("CS1020", 1), fall_streams["Y1-B"].core_sections)

    def test_single_section_option_course_is_in_both_option_groups(self):
        streams = {stream.stream_id: stream for stream in self.fall.streams}
        self.assertIn(("CS1027", 1), streams["Y1-A"].option_sections)
        self.assertIn(("CS1027", 1), streams["Y1-B"].option_sections)

    def test_courses_without_real_times_leave_streams(self):
        for stream in self.fall.streams:
            self.assertNotIn("CS2208", [code for code, _ in stream.core_sections])

    def test_winter_pins_thesis_to_the_real_fall_slot(self):
        self.assertEqual(self.fall.pinned, {})
        self.assertEqual(
            self.winter.pinned,
            {Block("CS4490Z", 1, 0, 1): Placement("Mon", 8.5)},
        )

    def test_disliked_cells_match_the_base_instance(self):
        base = build_term(self.course_data, WINTER, 1000)
        for instructor, cells in self.winter.instructor_disliked.items():
            self.assertEqual(cells, base.instructor_disliked[instructor])
        instructors = {
            instructor
            for course in self.winter.courses
            for section in course.sections
            for instructor in section.instructors
        }
        self.assertEqual(set(self.winter.instructor_disliked), instructors)

    def test_same_seed_gives_identical_reference(self):
        instance, assignment = reference_instance(self.course_data, WINTER, 1000)
        self.assertEqual(instance, self.winter)
        self.assertEqual(assignment, self.winter_assignment)


if __name__ == "__main__":
    unittest.main()
