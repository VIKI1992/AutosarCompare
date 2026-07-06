from __future__ import annotations

from AutosarCompare.arxml_parser import parse_arxml
from AutosarCompare.arxml_writer import write_arxml
from AutosarCompare.comparator import Comparator, ComparisonResult
from AutosarCompare.rule_engine import RuleBasedMergeEngine
from AutosarCompare.rule_parser import parse_ruleset
from AutosarCompare.tests.helpers import AutosarCompareTestCase, find_first_item, fixture_path, temp_workspace


class RuleMergeTests(AutosarCompareTestCase):
    def test_rule_based_merge_copies_value_to_right_and_records_action(self) -> None:
        ruleset = parse_ruleset(str(fixture_path("rulesets", "copy_value_to_right.xrs")))

        with temp_workspace() as work:
            left_path = fixture_path("files", "compare_diff_left.arxml")
            right_path = fixture_path("files", "compare_diff_right.arxml")
            left_file = parse_arxml(str(left_path))
            right_file = parse_arxml(str(right_path))
            comparison = Comparator().compare(left_file, right_file)

            result = RuleBasedMergeEngine(left_file, right_file, ruleset).execute(comparison)
            value_item = find_first_item(
                comparison,
                lambda item: item.left_property == "VALUE" and item.left_value == "1" and item.right_value == "1",
            )

            self.assertEqual(len(result.actions), 1)
            self.assertEqual(result.applied_items[0].name, "CopyValueLeaves")
            self.assertEqual(value_item.result, ComparisonResult.EQUAL)

            output_path = work / "merged-right.arxml"
            write_arxml(right_file, str(output_path))
            self.assertIn("<VALUE>1</VALUE>", output_path.read_text(encoding="utf-8"))
