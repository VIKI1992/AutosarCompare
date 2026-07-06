from __future__ import annotations

from AutosarCompare.arxml_parser import parse_arxml
from AutosarCompare.comparator import Comparator
from AutosarCompare.diff_report import save_diff_report
from AutosarCompare.merge_report import save_merge_report
from AutosarCompare.rule_engine import RuleBasedMergeEngine
from AutosarCompare.rule_parser import parse_ruleset
from AutosarCompare.tests.helpers import AutosarCompareTestCase, PACKAGE_ROOT, fixture_path, temp_workspace
from AutosarCompare.validator import validate_arxml


class ValidationAndReportTests(AutosarCompareTestCase):
    def test_validator_exit_codes_cover_success_and_failures(self) -> None:
        valid = validate_arxml(str(fixture_path("files", "valid_minimal.arxml")))
        missing = validate_arxml(str(fixture_path("files", "missing.arxml")))
        malformed = validate_arxml(str(fixture_path("files", "malformed.arxml")))
        wrong_ns = validate_arxml(str(fixture_path("files", "wrong_namespace.arxml")))
        no_schema = validate_arxml(str(fixture_path("files", "valid_no_schema_location.arxml")))

        self.assertTrue(valid.valid)
        self.assertEqual(valid.exit_code, 0)
        self.assertEqual(missing.exit_code, 300)
        self.assertEqual(malformed.exit_code, 300)
        self.assertEqual(wrong_ns.exit_code, 300)
        self.assertEqual(no_schema.exit_code, 301)

    def test_diff_report_and_merge_report_validate_against_shipped_xsds(self) -> None:
        left = parse_arxml(str(fixture_path("files", "compare_diff_left.arxml")))
        right = parse_arxml(str(fixture_path("files", "compare_diff_right.arxml")))
        comparison = Comparator().compare(left, right)
        ruleset = parse_ruleset(str(fixture_path("rulesets", "copy_value_to_right.xrs")))
        merge_result = RuleBasedMergeEngine(left, right, ruleset).execute(comparison)

        with temp_workspace() as work:
            diff_report = work / "diff-report.xml"
            merge_report = work / "merge-report.xml"
            save_diff_report(comparison, "left.arxml", "right.arxml", str(diff_report))
            save_merge_report(
                merge_result,
                "left.arxml",
                "right.arxml",
                str(fixture_path("rulesets", "copy_value_to_right.xrs")),
                str(merge_report),
            )

            self.assertXmlValid(diff_report, PACKAGE_ROOT / "schemas" / "DiffReport_1-0-0.xsd")
            self.assertXmlValid(merge_report, PACKAGE_ROOT / "schemas" / "RuleBasedMergeReport_1-0-0.xsd")

