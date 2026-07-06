from __future__ import annotations

import unittest

from AutosarCompare.tests.helpers import (
    AutosarCompareTestCase,
    PACKAGE_ROOT,
    copy_fixture,
    fixture_path,
    run_cli,
    temp_workspace,
)


class CliCommandTests(AutosarCompareTestCase):
    def test_compare_exit_codes_and_diff_report(self) -> None:
        equal = run_cli(
            "compare",
            str(fixture_path("files", "compare_equal_left.arxml")),
            str(fixture_path("files", "compare_equal_right.arxml")),
        )
        self.assertEqual(equal.returncode, 0)

        with temp_workspace() as work:
            diff_report = work / "compare-diff-report.xml"
            different = run_cli(
                "compare",
                str(fixture_path("files", "compare_diff_left.arxml")),
                str(fixture_path("files", "compare_diff_right.arxml")),
                "--diff-report",
                str(diff_report),
            )
            missing = run_cli(
                "compare",
                str(fixture_path("files", "missing.arxml")),
                str(fixture_path("files", "compare_diff_right.arxml")),
            )

            self.assertEqual(different.returncode, 100)
            self.assertEqual(missing.returncode, 300)
            self.assertTrue(diff_report.exists())
            self.assertXmlValid(diff_report, PACKAGE_ROOT / "schemas" / "DiffReport_1-0-0.xsd")

    @unittest.skip("CLI minor-difference properties are not wired in the current implementation.")
    def test_compare_minor_difference_exit_code_101(self) -> None:
        raise AssertionError("Not reachable with current CLI options")

    def test_merge_success_and_failure_codes(self) -> None:
        with temp_workspace() as work:
            left_path = copy_fixture("files/compare_diff_left.arxml", work / "left.arxml")
            right_path = copy_fixture("files/compare_diff_right.arxml", work / "right.arxml")
            rules_path = fixture_path("rulesets", "copy_value_to_right.xrs")
            critical_rules_path = fixture_path("rulesets", "critical_failure.xrs")
            invalid_rules_path = fixture_path("rulesets", "invalid_rules.xrs")
            diff_report = work / "before.xml"
            merge_report = work / "merge.xml"
            after_report = work / "after.xml"
            saved_right = work / "merged-right.arxml"

            success = run_cli(
                "merge",
                str(left_path),
                str(right_path),
                "--rules",
                str(rules_path),
                "--diff-report",
                str(diff_report),
                "--merge-report",
                str(merge_report),
                "--diff-report-after-merge",
                str(after_report),
                "--save-right-as",
                str(saved_right),
            )
            missing = run_cli(
                "merge",
                str(left_path),
                str(right_path),
                "--rules",
                str(work / "missing-rules.xrs"),
            )
            parse_failure = run_cli(
                "merge",
                str(left_path),
                str(right_path),
                "--rules",
                str(invalid_rules_path),
            )
            critical = run_cli(
                "merge",
                str(left_path),
                str(right_path),
                "--rules",
                str(critical_rules_path),
            )

            self.assertEqual(success.returncode, 0)
            self.assertEqual(missing.returncode, 700)
            self.assertEqual(parse_failure.returncode, 701)
            self.assertEqual(critical.returncode, 201)
            self.assertTrue(saved_right.exists())
            self.assertIn("<VALUE>1</VALUE>", saved_right.read_text(encoding="utf-8"))
            self.assertXmlValid(diff_report, PACKAGE_ROOT / "schemas" / "DiffReport_1-0-0.xsd")
            self.assertXmlValid(after_report, PACKAGE_ROOT / "schemas" / "DiffReport_1-0-0.xsd")
            self.assertXmlValid(merge_report, PACKAGE_ROOT / "schemas" / "RuleBasedMergeReport_1-0-0.xsd")

    def test_sort_output_and_missing_file(self) -> None:
        with temp_workspace() as work:
            input_path = copy_fixture("files/sort_unsorted.arxml", work / "input.arxml")
            output_path = work / "sorted.arxml"
            success = run_cli("sort", str(input_path), "--output", str(output_path))
            missing = run_cli("sort", str(work / "missing.arxml"))

            self.assertEqual(success.returncode, 0)
            self.assertEqual(missing.returncode, 300)
            self.assertTrue(output_path.exists())
            self.assertTextInOrder(
                output_path.read_text(encoding="utf-8"),
                [
                    "<ADMIN-DATA/>",
                    "<AR-PACKAGES>",
                    "<SHORT-NAME>Alpha</SHORT-NAME>",
                    "<SHORT-NAME>Zulu</SHORT-NAME>",
                ],
            )
