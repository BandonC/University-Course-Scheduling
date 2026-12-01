import unittest

from src.model import Block, Course, Instance, Placement, Section, Stream


class ModelTest(unittest.TestCase):
    def test_frozen_dataclasses_work_as_dictionary_keys(self):
        block = Block(course="CS2210", section=1, index=0, length=2)
        placement = Placement(day="Mon", start=8.5)
        assignment = {block: placement}
        self.assertEqual(
            assignment[Block(course="CS2210", section=1, index=0, length=2)],
            Placement(day="Mon", start=8.5),
        )

    def test_frozen_dataclasses_reject_mutation(self):
        block = Block(course="CS2210", section=1, index=0, length=2)
        with self.assertRaises(AttributeError):
            block.length = 3

    def test_instances_do_not_share_pinned_dictionaries(self):
        block = Block(course="CS4490Z", section=1, index=0, length=1)
        section = Section(
            course="CS4490Z", number=1, instructors=frozenset({"I01"}), blocks=(block,)
        )
        course = Course(
            code="CS4490Z", year=4, kind="core", priority=3, sections=(section,)
        )
        stream = Stream(
            stream_id="Y4", year=4, core_sections=(("CS4490Z", 1),), option_sections=()
        )

        def make(instance_id):
            return Instance(
                instance_id=instance_id,
                family="base",
                term="Winter 2026",
                seed=1000,
                split="none",
                courses=(course,),
                streams=(stream,),
                day_starts=(8.5,),
                may_overlap=frozenset(),
                instructor_disliked={},
            )

        first, second = make("a"), make("b")
        first.pinned[block] = Placement(day="Mon", start=8.5)
        self.assertEqual(second.pinned, {})


if __name__ == "__main__":
    unittest.main()
