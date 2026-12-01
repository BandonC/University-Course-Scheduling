import copy
import json
import os
import tempfile
import unittest

from src.instances import load_course_data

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


if __name__ == "__main__":
    unittest.main()
