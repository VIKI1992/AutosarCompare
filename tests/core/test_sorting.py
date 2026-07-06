from __future__ import annotations

from AutosarCompare.arxml_parser import parse_arxml
from AutosarCompare.arxml_writer import write_arxml
from AutosarCompare.tests.helpers import AutosarCompareTestCase, copy_fixture, temp_workspace


class SortingTests(AutosarCompareTestCase):
    def test_sorted_output_reorders_root_and_items_and_is_idempotent(self) -> None:
        with temp_workspace() as work:
            input_path = copy_fixture("files/sort_unsorted.arxml", work / "input.arxml")
            sorted_path = work / "sorted.arxml"
            sorted_again_path = work / "sorted-again.arxml"

            write_arxml(parse_arxml(str(input_path)), str(sorted_path), sorted_output=True)
            first_text = sorted_path.read_text(encoding="utf-8")

            self.assertTextInOrder(
                first_text,
                [
                    "<ADMIN-DATA/>",
                    "<AR-PACKAGES>",
                    "<SHORT-NAME>Alpha</SHORT-NAME>",
                    "<SHORT-NAME>Zulu</SHORT-NAME>",
                ],
            )

            write_arxml(parse_arxml(str(sorted_path)), str(sorted_again_path), sorted_output=True)
            self.assertEqual(first_text, sorted_again_path.read_text(encoding="utf-8"))
