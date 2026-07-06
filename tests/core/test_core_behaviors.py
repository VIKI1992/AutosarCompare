from __future__ import annotations

from AutosarCompare.arxml_parser import parse_arxml
from AutosarCompare.comparator import Comparator, ComparisonResult, MinorDifferencesSet
from AutosarCompare.session import Session
from AutosarCompare.tests.helpers import (
    AutosarCompareTestCase,
    copy_fixture,
    count_results,
    find_first_item,
    fixture_path,
    temp_workspace,
)


class CoreBehaviorTests(AutosarCompareTestCase):
    def test_compare_equal_pair_is_fully_equal(self) -> None:
        left = parse_arxml(str(fixture_path("files", "compare_equal_left.arxml")))
        right = parse_arxml(str(fixture_path("files", "compare_equal_right.arxml")))

        root = Comparator().compare(left, right)
        counts = count_results(root)

        self.assertEqual(root.result, ComparisonResult.EQUAL)
        self.assertEqual(counts.get("Different", 0), 0)
        self.assertEqual(counts.get("LeftOrphan", 0), 0)
        self.assertEqual(counts.get("RightOrphan", 0), 0)

    def test_nested_difference_marks_parent_equal_below(self) -> None:
        left = parse_arxml(str(fixture_path("files", "compare_nested_left.arxml")))
        right = parse_arxml(str(fixture_path("files", "compare_nested_right.arxml")))

        root = Comparator().compare(left, right)
        alpha_item = find_first_item(
            root,
            lambda item: item.left_name == "Alpha" and item.left_property == "ITEM",
        )
        value_item = find_first_item(
            root,
            lambda item: item.left_property == "VALUE" and item.left_value == "LeftInner",
        )

        self.assertIsNotNone(alpha_item)
        self.assertIsNotNone(value_item)
        self.assertEqual(alpha_item.result, ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW)
        self.assertEqual(value_item.result, ComparisonResult.DIFFERENT)

    def test_minor_difference_propagates_when_property_marked_minor(self) -> None:
        left = parse_arxml(str(fixture_path("files", "compare_diff_left.arxml")))
        right = parse_arxml(str(fixture_path("files", "compare_diff_right.arxml")))
        minor_diffs = MinorDifferencesSet(name="minor", properties={"VALUE"})

        root = Comparator(minor_diffs=minor_diffs).compare(left, right)
        value_item = find_first_item(
            root,
            lambda item: item.left_property == "VALUE" and item.left_value == "1" and item.right_value == "2",
        )

        self.assertIsNotNone(value_item)
        self.assertTrue(value_item.is_minor_difference)
        self.assertTrue(root.is_minor_difference)

    def test_session_copy_search_save_swap_reload(self) -> None:
        with temp_workspace() as work:
            left_path = copy_fixture("files/compare_diff_left.arxml", work / "left.arxml")
            right_path = copy_fixture("files/compare_diff_right.arxml", work / "right.arxml")
            session = Session(str(left_path), str(right_path))

            self.assertIsNotNone(session.search("searchneedle", case_sensitive=False))
            self.assertIsNone(session.search("searchneedle", case_sensitive=True))

            value_item = find_first_item(
                session.comparison_root,
                lambda item: item.left_property == "VALUE" and item.left_value == "1" and item.right_value == "2",
            )
            self.assertIsNotNone(value_item)

            session.copy_element(value_item.comparison_id, "right")
            self.assertTrue(session.right_dirty)
            self.assertEqual(value_item.result, ComparisonResult.EQUAL)

            save_as_path = work / "left_copy.arxml"
            session.save_as("left", str(save_as_path))
            self.assertTrue(save_as_path.exists())

            saved = session.save("right")
            self.assertEqual(saved, [str(right_path)])
            self.assertIn("<VALUE>1</VALUE>", right_path.read_text(encoding="utf-8"))

            old_left = session.left_path
            old_right = session.right_path
            session.swap()
            self.assertEqual(session.left_path, old_right)
            self.assertEqual(session.right_path, old_left)

            session.reload()
            self.assertFalse(session.left_dirty)
            self.assertFalse(session.right_dirty)

    def test_session_bulk_copy_orphans_updates_target_file(self) -> None:
        with temp_workspace() as work:
            left_path = copy_fixture("files/compare_orphan_left.arxml", work / "left.arxml")
            right_path = copy_fixture("files/compare_orphan_right.arxml", work / "right.arxml")
            session = Session(str(left_path), str(right_path))

            copied = session.bulk_copy("right", "orphans")

            self.assertEqual(copied, 1)
            self.assertTrue(session.right_dirty)
            session.save("right")
            self.assertIn("Beta", right_path.read_text(encoding="utf-8"))
