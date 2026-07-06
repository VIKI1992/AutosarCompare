from __future__ import annotations

from AutosarCompare.folder_matcher import detect_common_prefix, match_folder_files
from AutosarCompare.tests.helpers import AutosarCompareTestCase, copy_fixture, temp_workspace


class FolderMatcherTests(AutosarCompareTestCase):
    def test_prefix_stripping_matches_files_by_canonical_name(self) -> None:
        with temp_workspace() as work:
            left_dir = work / "left"
            right_dir = work / "right"
            left_dir.mkdir()
            right_dir.mkdir()

            copy_fixture("files/compare_diff_left.arxml", left_dir / "Front_ECU_Module.arxml")
            copy_fixture("files/compare_equal_left.arxml", left_dir / "Front_ECU_Equal.arxml")
            copy_fixture("files/compare_diff_right.arxml", right_dir / "Rear_ECU_Module.arxml")
            copy_fixture("files/compare_equal_right.arxml", right_dir / "Rear_ECU_Equal.arxml")

            self.assertEqual(detect_common_prefix(left_dir), "Front_ECU_")
            self.assertEqual(detect_common_prefix(right_dir), "Rear_ECU_")

            pairs = match_folder_files(
                left_dir,
                right_dir,
                left_prefix="Front_ECU_",
                right_prefix="Rear_ECU_",
            )

            self.assertEqual([pair.canonical_key for pair in pairs], ["Equal.arxml", "Module.arxml"])
            self.assertEqual(pairs[1].left_rel, "Front_ECU_Module.arxml")
            self.assertEqual(pairs[1].right_rel, "Rear_ECU_Module.arxml")

    def test_prefix_collision_is_exposed_as_left_only_orphan(self) -> None:
        with temp_workspace() as work:
            left_dir = work / "left"
            right_dir = work / "right"
            left_dir.mkdir()
            right_dir.mkdir()

            copy_fixture("files/compare_diff_left.arxml", left_dir / "Front_ECU_Module.arxml")
            copy_fixture("files/compare_equal_left.arxml", left_dir / "Module.arxml")
            copy_fixture("files/compare_diff_right.arxml", right_dir / "Rear_ECU_Module.arxml")

            pairs = match_folder_files(
                left_dir,
                right_dir,
                left_prefix="Front_ECU_",
                right_prefix="Rear_ECU_",
            )

            self.assertEqual(len(pairs), 2)
            matched = [pair for pair in pairs if pair.right_rel]
            orphaned = [pair for pair in pairs if pair.right_rel is None]
            self.assertEqual(len(matched), 1)
            self.assertEqual(len(orphaned), 1)
            self.assertEqual(matched[0].left_rel, "Front_ECU_Module.arxml")
            self.assertEqual(orphaned[0].left_rel, "Module.arxml")
