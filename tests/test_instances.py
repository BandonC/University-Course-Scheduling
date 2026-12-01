import copy
import json
import os
import tempfile
import unittest

from unittest import mock

from src import instances
from src.constraints import build_conflicts, option_group_ok, overlaps
from src.instances import (
    _plant,
    build_term,
    congested_variant,
    domain,
    load_course_data,
    planted_variant,
)
from src.model import Course, Instance, Section, Stream
from src.model import Block, Placement

DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)


def _course(code, kind, block_lengths, offerings):
    return {
        "code": code,
        "year": int(code[2]),
        "kind": kind,
        "block_lengths": block_lengths,
        "shape_source": "real",
        "offerings": offerings,
    }


def _valid_course_data():
    return {
        "courses": [
            _course(
                "CS1026",
                "core",
                [2, 1],
                {
                    "Fall 2025": {
                        "sections": [["I01"], ["I02"]],
                        "real_times": [
                            [["Tue", 9.5, 2], ["Thu", 9.5, 1]],
                            [["Tue", 12.5, 2], ["Thu", 13.5, 1]],
                        ],
                    }
                },
            ),
            _course(
                "CS1027",
                "option",
                [2, 1],
                {"Winter 2026": {"sections": [["I03"]], "real_times": None}},
            ),
            _course(
                "CS4490Z",
                "core",
                [1],
                {
                    "Fall 2025": {
                        "sections": [["I04"]],
                        "real_times": [[["Mon", 8.5, 1]]],
                    },
                    "Winter 2026": {
                        "sections": [["I04"]],
                        "real_times": [[["Mon", 8.5, 1]]],
                    },
                },
            ),
        ],
        "option_groups": [{"id": "Y1-option", "year": 1, "courses": ["CS1027"]}],
        "full_year": ["CS4490Z"],
        "may_overlap": [{"courses": ["CS1026", "CS1027"], "reason": "prerequisite"}],
    }


class LoadCourseDataTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

    def _load(self, course_data):
        path = os.path.join(self.tmpdir.name, "courses.json")
        with open(path, "w", encoding="utf-8") as course_file:
            json.dump(course_data, course_file)
        return load_course_data(path)

    def _assert_rejected(self, course_data, message_part):
        with self.assertRaises(ValueError) as caught:
            self._load(course_data)
        self.assertIn(message_part, str(caught.exception))

    def test_real_data_file_loads(self):
        course_data = load_course_data(DATA_PATH)
        codes = {course["code"] for course in course_data["courses"]}
        self.assertIn("CS2210", codes)
        self.assertEqual(course_data["full_year"], ["CS4490Z"])
        self.assertEqual(len(course_data["may_overlap"]), 3)

    def test_valid_hand_built_data_loads_unchanged(self):
        course_data = _valid_course_data()
        self.assertEqual(self._load(course_data), course_data)

    def test_duplicate_course_code(self):
        course_data = _valid_course_data()
        course_data["courses"].append(copy.deepcopy(course_data["courses"][0]))
        self._assert_rejected(course_data, "duplicate course code CS1026")

    def test_unknown_course_in_option_groups(self):
        course_data = _valid_course_data()
        course_data["option_groups"][0]["courses"].append("CS1037")
        self._assert_rejected(course_data, "unknown course CS1037")

    def test_unknown_course_in_may_overlap(self):
        course_data = _valid_course_data()
        course_data["may_overlap"].append(
            {"courses": ["CS2210", "CS2212"], "reason": "prerequisite"}
        )
        self._assert_rejected(course_data, "may_overlap names unknown course")

    def test_unknown_course_in_full_year(self):
        course_data = _valid_course_data()
        course_data["full_year"].append("CS4999")
        self._assert_rejected(course_data, "full_year names unknown course CS4999")

    def test_block_lengths_not_longest_first(self):
        course_data = _valid_course_data()
        course_data["courses"][1]["block_lengths"] = [1, 2]
        self._assert_rejected(course_data, "not longest first")

    def test_block_over_three_hours(self):
        course_data = _valid_course_data()
        course_data["courses"][1]["block_lengths"] = [4]
        self._assert_rejected(course_data, "outside 1 to 3 hours")

    def test_real_times_lengths_do_not_match_block_lengths(self):
        course_data = _valid_course_data()
        fall = course_data["courses"][0]["offerings"]["Fall 2025"]
        fall["real_times"][1] = [["Tue", 12.5, 1], ["Thu", 13.5, 2]]
        self._assert_rejected(course_data, "section 2 real_times lengths")

    def test_real_times_missing_a_block(self):
        course_data = _valid_course_data()
        fall = course_data["courses"][0]["offerings"]["Fall 2025"]
        fall["real_times"][0] = [["Tue", 9.5, 2]]
        self._assert_rejected(course_data, "section 1 real_times lengths")

    def test_real_times_count_does_not_match_sections(self):
        course_data = _valid_course_data()
        fall = course_data["courses"][0]["offerings"]["Fall 2025"]
        fall["real_times"].pop()
        self._assert_rejected(course_data, "1 real_times entries for 2 sections")

    def test_full_year_course_missing_a_term(self):
        course_data = _valid_course_data()
        del course_data["courses"][2]["offerings"]["Winter 2026"]
        self._assert_rejected(course_data, "CS4490Z is missing Winter 2026")

    def test_term_with_no_courses(self):
        course_data = _valid_course_data()
        del course_data["courses"][1]
        del course_data["courses"][1]["offerings"]["Winter 2026"]
        course_data["option_groups"] = []
        course_data["may_overlap"] = []
        course_data["full_year"] = []
        self._assert_rejected(course_data, "no course is offered in Winter 2026")

    def test_unknown_term_name(self):
        course_data = _valid_course_data()
        offerings = course_data["courses"][1]["offerings"]
        offerings["Spring 2026"] = offerings.pop("Winter 2026")
        self._assert_rejected(course_data, "unknown term 'Spring 2026'")

    def test_course_with_no_offerings(self):
        course_data = _valid_course_data()
        course_data["courses"][1]["offerings"] = {}
        self._assert_rejected(course_data, "CS1027 has no term offerings")

    def test_offering_with_empty_sections(self):
        course_data = _valid_course_data()
        course_data["courses"][1]["offerings"]["Winter 2026"]["sections"] = []
        self._assert_rejected(course_data, "CS1027 Winter 2026 has an empty sections")

    def test_real_times_longer_than_sections(self):
        course_data = _valid_course_data()
        fall = course_data["courses"][0]["offerings"]["Fall 2025"]
        fall["real_times"].append([["Wed", 9.5, 2], ["Fri", 9.5, 1]])
        self._assert_rejected(course_data, "3 real_times entries for 2 sections")

    def test_missing_top_level_key(self):
        course_data = _valid_course_data()
        del course_data["full_year"]
        self._assert_rejected(course_data, "missing 'full_year'")


class BuildTermTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course_data = load_course_data(DATA_PATH)
        cls.fall = build_term(cls.course_data, "Fall 2025", 1000)
        cls.winter = build_term(cls.course_data, "Winter 2026", 1000)

    @staticmethod
    def _blocks(instance):
        return [
            block
            for course in instance.courses
            for section in course.sections
            for block in section.blocks
        ]

    @staticmethod
    def _course(instance, code):
        return next(course for course in instance.courses if course.code == code)

    @staticmethod
    def _stream(instance, stream_id):
        return next(s for s in instance.streams if s.stream_id == stream_id)

    def test_base_block_counts(self):
        self.assertEqual(len(self._blocks(self.fall)), 65)
        self.assertEqual(len(self._blocks(self.winter)), 64)

    def test_base_instructor_counts(self):
        self.assertEqual(len(self.fall.instructor_disliked), 20)
        self.assertEqual(len(self.winter.instructor_disliked), 21)

    def test_base_course_counts(self):
        self.assertEqual(len(self.fall.courses), 25)
        self.assertEqual(len(self.winter.courses), 26)

    def test_section_counts_follow_year(self):
        for course in self.fall.courses + self.winter.courses:
            expected = 2 if course.year <= 2 else 1
            self.assertEqual(len(course.sections), expected, course.code)

    def test_winter_cs1027_uses_first_two_of_three_listed_sections(self):
        listed = next(
            course
            for course in self.course_data["courses"]
            if course["code"] == "CS1027"
        )["offerings"]["Winter 2026"]["sections"]
        self.assertEqual(len(listed), 3)
        cs1027 = self._course(self.winter, "CS1027")
        self.assertEqual(
            [section.instructors for section in cs1027.sections],
            [frozenset(listed[0]), frozenset(listed[1])],
        )
        # The third listed section's instructor is dropped, not folded in.
        self.assertNotIn("I24", cs1027.sections[0].instructors)
        self.assertNotIn("I24", cs1027.sections[1].instructors)

    def test_separately_listed_sections_take_first_two_instructor_lists(self):
        cs2210 = self._course(self.fall, "CS2210")
        self.assertEqual(
            [section.instructors for section in cs2210.sections],
            [frozenset({"I24"}), frozenset({"I01"})],
        )

    def test_single_listed_instructor_teaches_both_sections(self):
        cs2210 = self._course(self.winter, "CS2210")
        self.assertEqual(
            [section.instructors for section in cs2210.sections],
            [frozenset({"I14"}), frozenset({"I14"})],
        )

    def test_co_taught_section_keeps_both_instructors(self):
        cs1026 = self._course(self.winter, "CS1026")
        for section in cs1026.sections:
            self.assertEqual(section.instructors, frozenset({"I06", "I07"}))

    def test_blocks_follow_block_lengths(self):
        cs3305 = self._course(self.fall, "CS3305")
        self.assertEqual(
            cs3305.sections[0].blocks,
            (
                Block(course="CS3305", section=1, index=0, length=2),
                Block(course="CS3305", section=1, index=1, length=1),
            ),
        )
        thesis = self._course(self.fall, "CS4490Z")
        self.assertEqual(
            thesis.sections[0].blocks,
            (Block(course="CS4490Z", section=1, index=0, length=1),),
        )

    def test_priorities(self):
        expected = {"core": 3, "option": 2, "elective": 1}
        for course in self.fall.courses + self.winter.courses:
            self.assertEqual(course.priority, expected[course.kind], course.code)

    def test_fall_stream_membership(self):
        streams = {stream.stream_id: stream for stream in self.fall.streams}
        self.assertEqual(list(streams), ["Y1-A", "Y1-B", "Y2-A", "Y2-B", "Y3", "Y4"])
        self.assertEqual(streams["Y1-A"].core_sections, (("CS1020", 1), ("CS1026", 1)))
        self.assertEqual(streams["Y1-B"].core_sections, (("CS1020", 2), ("CS1026", 2)))
        self.assertEqual(
            streams["Y1-A"].option_sections, (("CS1027", 1), ("CS1037", 1))
        )
        self.assertEqual(
            streams["Y1-B"].option_sections, (("CS1027", 2), ("CS1037", 2))
        )
        y2_codes = ("CS2208", "CS2209", "CS2210", "CS2211", "CS2212", "CS2214")
        self.assertEqual(
            streams["Y2-A"].core_sections, tuple((code, 1) for code in y2_codes)
        )
        self.assertEqual(
            streams["Y2-B"].core_sections, tuple((code, 2) for code in y2_codes)
        )
        self.assertEqual(
            streams["Y3"].core_sections,
            (("CS3305", 1), ("CS3307", 1), ("CS3331", 1), ("CS3342", 1)),
        )
        self.assertEqual(streams["Y4"].core_sections, (("CS4490Z", 1),))
        for stream_id in ("Y2-A", "Y2-B", "Y3", "Y4"):
            self.assertEqual(streams[stream_id].option_sections, ())

    def test_electives_belong_to_no_stream(self):
        in_streams = {
            code
            for stream in self.fall.streams + self.winter.streams
            for code, _ in stream.core_sections + stream.option_sections
        }
        for course in self.fall.courses + self.winter.courses:
            if course.kind == "elective":
                self.assertNotIn(course.code, in_streams)

    def test_winter_year3_stream(self):
        self.assertEqual(
            self._stream(self.winter, "Y3").core_sections,
            (("CS3305", 1), ("CS3307", 1), ("CS3340", 1), ("CS3350", 1)),
        )

    def test_winter_option_group_contains_only_cs1027(self):
        self.assertEqual(
            self._stream(self.winter, "Y1-A").option_sections, (("CS1027", 1),)
        )
        self.assertEqual(
            self._stream(self.winter, "Y1-B").option_sections, (("CS1027", 2),)
        )

    def test_may_overlap_and_day_starts(self):
        self.assertEqual(
            self.fall.may_overlap,
            frozenset(
                {
                    frozenset({"CS1026", "CS1027"}),
                    frozenset({"CS2210", "CS2212"}),
                    frozenset({"CS2211", "CS2212"}),
                }
            ),
        )
        self.assertEqual(
            self.fall.day_starts,
            (8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5),
        )

    def test_disliked_cells_are_one_to_three_daytime_cells(self):
        for cells in self.fall.instructor_disliked.values():
            self.assertTrue(1 <= len(cells) <= 3)
            for day, start in cells:
                self.assertIn(day, ("Mon", "Tue", "Wed", "Thu", "Fri"))
                self.assertIn(start, self.fall.day_starts)

    def test_instance_metadata(self):
        self.assertEqual(self.fall.instance_id, "base-F25-1000")
        self.assertEqual(self.winter.instance_id, "base-W26-1000")
        self.assertEqual(self.fall.family, "base")
        self.assertEqual(self.fall.pinned, {})

    def test_same_seed_gives_identical_instance(self):
        again = build_term(self.course_data, "Fall 2025", 1000)
        self.assertEqual(again, self.fall)

    def test_different_seed_changes_only_disliked_cells(self):
        other = build_term(self.course_data, "Fall 2025", 1001)
        self.assertNotEqual(other.instructor_disliked, self.fall.instructor_disliked)
        self.assertEqual(other.courses, self.fall.courses)
        self.assertEqual(other.streams, self.fall.streams)

    def test_pinned_is_stored_and_copied(self):
        thesis = Block(course="CS4490Z", section=1, index=0, length=1)
        pins = {thesis: Placement(day="Mon", start=8.5)}
        winter = build_term(self.course_data, "Winter 2026", 1000, pinned=pins)
        self.assertEqual(winter.pinned, pins)
        pins.clear()
        self.assertEqual(len(winter.pinned), 1)

    def test_pin_for_unknown_block_rejected(self):
        block = Block(course="CS1037", section=1, index=0, length=2)
        with self.assertRaises(ValueError):
            build_term(
                self.course_data,
                "Winter 2026",
                1000,
                pinned={block: Placement(day="Mon", start=8.5)},
            )

    def test_unknown_term_rejected(self):
        with self.assertRaises(ValueError):
            build_term(self.course_data, "Spring 2026", 1000)


class DomainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course_data = load_course_data(DATA_PATH)

    def setUp(self):
        self.fall = build_term(self.course_data, "Fall 2025", 1000)
        self.one_hour = Block(course="CS4490Z", section=1, index=0, length=1)
        self.two_hour = Block(course="CS3305", section=1, index=0, length=2)
        self.three_hour = Block(course="CS4471", section=1, index=0, length=3)

    def test_full_grid_sizes(self):
        self.assertEqual(len(domain(self.fall, self.one_hour)), 50)
        self.assertEqual(len(domain(self.fall, self.two_hour)), 45)
        self.assertEqual(len(domain(self.fall, self.three_hour)), 45)

    def test_values_are_distinct(self):
        for block in (self.one_hour, self.two_hour, self.three_hour):
            values = domain(self.fall, block)
            self.assertEqual(len(set(values)), len(values))

    def test_only_three_hour_blocks_get_the_evening(self):
        for block in (self.one_hour, self.two_hour):
            self.assertTrue(all(p.start < 19.0 for p in domain(self.fall, block)))
        evening = [p for p in domain(self.fall, self.three_hour) if p.start == 19.0]
        self.assertEqual(
            evening,
            [
                Placement(day=day, start=19.0)
                for day in ("Mon", "Tue", "Wed", "Thu", "Fri")
            ],
        )

    def test_daytime_blocks_end_by_six_thirty(self):
        for block in (self.one_hour, self.two_hour, self.three_hour):
            for placement in domain(self.fall, block):
                if placement.start != 19.0:
                    self.assertLessEqual(placement.start + block.length, 18.5)
        starts = {p.start for p in domain(self.fall, self.two_hour)}
        self.assertEqual(max(starts), 16.5)
        self.assertIn(17.5, {p.start for p in domain(self.fall, self.one_hour)})

    def test_value_order_mon_to_fri_earliest_first_evening_last(self):
        values = domain(self.fall, self.three_hour)
        self.assertEqual(values[0], Placement(day="Mon", start=8.5))
        self.assertEqual(values[7], Placement(day="Mon", start=15.5))
        self.assertEqual(values[8], Placement(day="Tue", start=8.5))
        self.assertEqual(values[39], Placement(day="Fri", start=15.5))
        self.assertEqual(values[40], Placement(day="Mon", start=19.0))

    def test_reduced_grid_uses_instance_day_starts(self):
        self.fall.day_starts = (8.5, 12.5, 17.5)
        self.assertEqual(len(domain(self.fall, self.one_hour)), 15)
        self.assertEqual(len(domain(self.fall, self.two_hour)), 10)
        # Congestion never removes the evening start.
        self.assertEqual(len(domain(self.fall, self.three_hour)), 15)

    def test_pinned_block_returns_exactly_its_pin(self):
        pin = Placement(day="Mon", start=8.5)
        self.fall.pinned[self.one_hour] = pin
        self.assertEqual(domain(self.fall, self.one_hour), (pin,))

    def test_pin_off_the_grid_is_still_returned(self):
        pin = Placement(day="Wed", start=9.5)
        self.fall.day_starts = (8.5, 12.5)
        self.fall.pinned[self.one_hour] = pin
        self.assertEqual(domain(self.fall, self.one_hour), (pin,))

    def test_pin_does_not_affect_other_blocks(self):
        self.fall.pinned[self.one_hour] = Placement(day="Mon", start=8.5)
        other = Block(course="CS4490Z", section=1, index=1, length=1)
        self.assertEqual(len(domain(self.fall, other)), 50)


class CongestedVariantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        course_data = load_course_data(DATA_PATH)
        cls.fall = build_term(course_data, "Fall 2025", 1000)
        cls.winter = build_term(course_data, "Winter 2026", 1000)

    @staticmethod
    def _instructors(instance):
        return {
            instructor
            for course in instance.courses
            for section in course.sections
            for instructor in section.instructors
        }

    def test_grid_levels_keep_exact_number_of_daytime_starts(self):
        for base in (self.fall, self.winter):
            for grid_starts in (10, 8, 7, 5):
                for seed in (0, 1000, 1049):
                    congested = congested_variant(base, seed, grid_starts=grid_starts)
                    self.assertEqual(len(congested.day_starts), grid_starts)
                    self.assertEqual(len(set(congested.day_starts)), grid_starts)
                    self.assertTrue(set(congested.day_starts) <= set(base.day_starts))
                    self.assertEqual(
                        list(congested.day_starts), sorted(congested.day_starts)
                    )

    def test_grid_level_never_removes_the_evening_start(self):
        congested = congested_variant(self.fall, 1003, grid_starts=5)
        three_hour = Block(course="CS4471", section=1, index=0, length=3)
        evening = [p for p in domain(congested, three_hour) if p.start == 19.0]
        self.assertEqual(len(evening), 5)

    def test_grid_level_keeps_instructors(self):
        congested = congested_variant(self.fall, 1003, grid_starts=7)
        self.assertEqual(congested.courses, self.fall.courses)
        self.assertEqual(congested.instructor_disliked, self.fall.instructor_disliked)

    def test_instructor_levels_reach_exact_count(self):
        # The number removed is rounded down: 21 at 20% loses 4, at 40% loses 8.
        expected = {
            ("Fall 2025", 0): 20,
            ("Fall 2025", 20): 16,
            ("Fall 2025", 40): 12,
            ("Winter 2026", 0): 21,
            ("Winter 2026", 20): 17,
            ("Winter 2026", 40): 13,
        }
        for base in (self.fall, self.winter):
            for cut in (0, 20, 40):
                for seed in (0, 1000, 1049):
                    congested = congested_variant(base, seed, instructor_cut=cut)
                    count = expected[(base.term, cut)]
                    self.assertEqual(len(self._instructors(congested)), count)
                    self.assertEqual(
                        set(congested.instructor_disliked),
                        self._instructors(congested),
                    )

    def test_instructor_level_keeps_grid_and_teaching_load(self):
        congested = congested_variant(self.winter, 1012, instructor_cut=40)
        self.assertEqual(congested.day_starts, self.winter.day_starts)
        base_sections = [
            (section.course, section.number, section.blocks)
            for course in self.winter.courses
            for section in course.sections
        ]
        congested_sections = [
            (section.course, section.number, section.blocks)
            for course in congested.courses
            for section in course.sections
        ]
        self.assertEqual(congested_sections, base_sections)
        for course in congested.courses:
            for section in course.sections:
                self.assertTrue(section.instructors)

    def test_merged_instructor_teaches_everything_both_taught(self):
        congested = congested_variant(self.fall, 1003, instructor_cut=20)
        base_sections = {
            (section.course, section.number): section.instructors
            for course in self.fall.courses
            for section in course.sections
        }
        survivors = self._instructors(congested)
        removed = self._instructors(self.fall) - survivors
        self.assertEqual(len(removed), 4)
        congested_sections = {
            (section.course, section.number): section.instructors
            for course in congested.courses
            for section in course.sections
        }
        # Each removed instructor's sections now go to one surviving instructor,
        # and pairs of sections that shared an instructor still share one.
        for key, instructors in base_sections.items():
            for other_key, other_instructors in base_sections.items():
                if instructors & other_instructors:
                    self.assertTrue(
                        congested_sections[key] & congested_sections[other_key]
                    )
        for instructor in removed:
            taught = [key for key, ids in base_sections.items() if instructor in ids]
            common = set.intersection(*(set(congested_sections[k]) for k in taught))
            self.assertTrue(common & survivors)

    def test_merged_instructor_keeps_survivors_disliked_cells(self):
        congested = congested_variant(self.fall, 1003, instructor_cut=40)
        for instructor, cells in congested.instructor_disliked.items():
            self.assertEqual(cells, self.fall.instructor_disliked[instructor])

    def test_same_seed_gives_identical_instance(self):
        for kwargs in ({"grid_starts": 7}, {"instructor_cut": 40}):
            first = congested_variant(self.winter, 1020, **kwargs)
            second = congested_variant(self.winter, 1020, **kwargs)
            self.assertEqual(first, second)

    def test_different_seeds_differ(self):
        self.assertNotEqual(
            congested_variant(self.fall, 1, grid_starts=5).day_starts,
            congested_variant(self.fall, 2, grid_starts=5).day_starts,
        )

    def test_metadata(self):
        grid = congested_variant(self.winter, 1012, grid_starts=7)
        self.assertEqual(grid.instance_id, "congested-W26-1012-grid=7")
        self.assertEqual(grid.congestion_level, "grid=7")
        self.assertEqual(grid.family, "congested")
        self.assertEqual(grid.split, "test")
        self.assertIs(grid.planted_feasible, False)
        instr = congested_variant(self.fall, 5, instructor_cut=20)
        self.assertEqual(instr.instance_id, "congested-F25-5-instr=20")
        self.assertEqual(instr.split, "dev")

    def test_pins_are_kept_even_off_the_grid(self):
        thesis = Block(course="CS4490Z", section=1, index=0, length=1)
        pinned = build_term(
            load_course_data(DATA_PATH),
            "Winter 2026",
            1000,
            pinned={thesis: Placement(day="Mon", start=8.5)},
        )
        for seed in range(20):
            congested = congested_variant(pinned, seed, grid_starts=5)
            self.assertEqual(domain(congested, thesis), (Placement("Mon", 8.5),))

    def test_base_is_not_modified(self):
        before = build_term(load_course_data(DATA_PATH), "Fall 2025", 1000)
        congested_variant(self.fall, 1003, instructor_cut=40)
        congested_variant(self.fall, 1003, grid_starts=5)
        self.assertEqual(self.fall, before)

    def test_invalid_levels_rejected(self):
        for kwargs in (
            {"grid_starts": 6},
            {"instructor_cut": 30},
            {"grid_starts": 8, "instructor_cut": 20},
        ):
            with self.assertRaises(ValueError):
                congested_variant(self.fall, 1003, **kwargs)


class PlantedVariantTest(unittest.TestCase):
    SEEDS = (0, 1, 2, 1000, 1003, 1199)

    @classmethod
    def setUpClass(cls):
        course_data = load_course_data(DATA_PATH)
        thesis = Block(course="CS4490Z", section=1, index=0, length=1)
        cls.fall = build_term(course_data, "Fall 2025", 1000)
        cls.winter = build_term(
            course_data,
            "Winter 2026",
            1000,
            pinned={thesis: Placement(day="Tue", start=13.5)},
        )
        cls.thesis = thesis

    @staticmethod
    def _section_counts(courses):
        counts = {}
        for course in courses:
            for section in course.sections:
                for instructor in section.instructors:
                    counts[instructor] = counts.get(instructor, 0) + 1
        return counts

    def test_hidden_timetable_passes_conflict_and_option_group_checks(self):
        for base in (self.fall, self.winter):
            for seed in self.SEEDS:
                planted, hidden = _plant(base, seed)
                blocks = {
                    block
                    for course in planted.courses
                    for section in course.sections
                    for block in section.blocks
                }
                self.assertEqual(set(hidden), blocks)
                for block, placement in hidden.items():
                    self.assertIn(placement, domain(planted, block))
                # The conflict list includes the reassigned instructors (H1).
                for a, neighbours in build_conflicts(planted).items():
                    for b, kind in neighbours.items():
                        if kind == "different_day":
                            self.assertNotEqual(hidden[a].day, hidden[b].day)
                        else:
                            self.assertFalse(
                                overlaps(hidden[a], a.length, hidden[b], b.length)
                            )
                for stream in planted.streams:
                    self.assertIs(option_group_ok(planted, hidden, stream), True)

    def test_instructor_section_counts_match_base(self):
        for base in (self.fall, self.winter):
            for seed in self.SEEDS:
                planted = planted_variant(base, seed)
                kept = {course.code for course in planted.courses}
                base_kept = [c for c in base.courses if c.code in kept]
                self.assertEqual(
                    self._section_counts(planted.courses),
                    self._section_counts(base_kept),
                )

    def test_co_taught_sections_keep_their_instructor_count(self):
        planted = planted_variant(self.winter, 1003)
        base_sections = {
            (section.course, section.number): section.instructors
            for course in self.winter.courses
            for section in course.sections
        }
        for course in planted.courses:
            for section in course.sections:
                self.assertEqual(
                    len(section.instructors),
                    len(base_sections[(section.course, section.number)]),
                )
        cs1026 = next(c for c in planted.courses if c.code == "CS1026")
        self.assertEqual(len(cs1026.sections[0].instructors), 2)

    def test_keeps_core_and_option_and_about_70_percent_of_electives(self):
        base_electives = [c.code for c in self.fall.courses if c.kind == "elective"]
        kept_electives = 0
        for seed in range(100):
            planted = planted_variant(self.fall, seed)
            codes = [course.code for course in planted.courses]
            for course in self.fall.courses:
                if course.kind != "elective":
                    self.assertIn(course.code, codes)
            kept_electives += sum(code in codes for code in base_electives)
        share = kept_electives / (100 * len(base_electives))
        self.assertGreater(share, 0.6)
        self.assertLess(share, 0.8)

    def test_course_structure_and_streams_are_unchanged(self):
        planted = planted_variant(self.fall, 1003)
        base_courses = {course.code: course for course in self.fall.courses}
        for course in planted.courses:
            self.assertEqual(
                [s.blocks for s in course.sections],
                [s.blocks for s in base_courses[course.code].sections],
            )
        self.assertEqual(planted.streams, self.fall.streams)
        self.assertEqual(planted.day_starts, self.fall.day_starts)
        self.assertEqual(planted.may_overlap, self.fall.may_overlap)

    def test_winter_pin_is_respected(self):
        for seed in self.SEEDS:
            planted, hidden = _plant(self.winter, seed)
            self.assertEqual(hidden[self.thesis], Placement(day="Tue", start=13.5))
            self.assertEqual(planted.pinned, self.winter.pinned)

    def test_disliked_cells_follow_instructor_ids(self):
        planted = planted_variant(self.fall, 1003)
        self.assertEqual(
            set(planted.instructor_disliked),
            set(self._section_counts(planted.courses)),
        )
        for instructor, cells in planted.instructor_disliked.items():
            self.assertEqual(cells, self.fall.instructor_disliked[instructor])

    def test_metadata(self):
        planted = planted_variant(self.winter, 1003)
        self.assertEqual(planted.instance_id, "planted-W26-1003")
        self.assertEqual(planted.family, "planted")
        self.assertEqual(planted.split, "test")
        self.assertEqual(planted.seed, 1003)
        self.assertIs(planted.planted_feasible, True)
        self.assertEqual(planted_variant(self.fall, 4).split, "dev")

    def test_same_seed_gives_identical_instance(self):
        for base in (self.fall, self.winter):
            self.assertEqual(planted_variant(base, 1003), planted_variant(base, 1003))
        self.assertNotEqual(
            planted_variant(self.fall, 1003).courses,
            planted_variant(self.fall, 1004).courses,
        )

    def test_base_is_not_modified(self):
        before = build_term(load_course_data(DATA_PATH), "Fall 2025", 1000)
        planted_variant(self.fall, 1003)
        self.assertEqual(self.fall, before)

    @staticmethod
    def _one_hour_course(code, instructors):
        block = Block(course=code, section=1, index=0, length=1)
        section = Section(
            course=code, number=1, instructors=frozenset(instructors), blocks=(block,)
        )
        return Course(code=code, year=3, kind="core", priority=3, sections=(section,))

    @staticmethod
    def _tiny_base(courses, streams):
        return Instance(
            instance_id="hand-built",
            family="base",
            term="Fall 2025",
            seed=0,
            split="none",
            courses=tuple(courses),
            streams=tuple(streams),
            day_starts=(8.5,),
            may_overlap=frozenset(),
            instructor_disliked={},
        )

    def test_failing_seed_returns_none_and_is_logged(self):
        # Six one-hour core courses in one stream but only five slots: no
        # hidden timetable can satisfy H2.
        courses = [self._one_hour_course(f"CS33{n}0", [f"I0{n}"]) for n in range(6)]
        stream = Stream("Y3", 3, tuple((course.code, 1) for course in courses), ())
        base = self._tiny_base(courses, [stream])
        with mock.patch.object(instances, "PLANTED_MAX_TIMETABLE_ATTEMPTS", 20):
            with self.assertLogs("src.instances", level="WARNING") as logs:
                self.assertIsNone(planted_variant(base, 7))
        self.assertIn("planted seed 7 skipped", logs.output[0])

    def test_unstaffable_hidden_timetables_are_rebuilt_then_skipped(self):
        # One instructor teaches six one-hour sections with five slots, so every
        # hidden timetable overlaps two of them and no assignment works.
        courses = [self._one_hour_course(f"CS33{n}0", ["I01"]) for n in range(6)]
        base = self._tiny_base(courses, [])
        calls = []
        real_hidden = instances._hidden_timetable

        def counting_hidden(*args):
            calls.append(1)
            return real_hidden(*args)

        with mock.patch.multiple(
            instances,
            PLANTED_MAX_HIDDEN_TIMETABLES=4,
            PLANTED_MAX_INSTRUCTOR_ATTEMPTS=3,
            _hidden_timetable=counting_hidden,
        ):
            with self.assertLogs("src.instances", level="WARNING"):
                self.assertIsNone(planted_variant(base, 7))
        self.assertEqual(len(calls), 4)


if __name__ == "__main__":
    unittest.main()
