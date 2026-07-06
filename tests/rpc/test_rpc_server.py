from __future__ import annotations

from pathlib import Path

from AutosarCompare.tests.helpers import (
    AutosarCompareTestCase,
    PACKAGE_ROOT,
    RpcServer,
    copy_fixture,
    fixture_path,
    temp_workspace,
)


def _find_serialized_node(node: dict, predicate):
    if predicate(node):
        return node
    for child in node.get("children", []):
        found = _find_serialized_node(child, predicate)
        if found is not None:
            return found
    return None


class RpcServerTests(AutosarCompareTestCase):
    def setUp(self) -> None:
        self.server = RpcServer()

    def tearDown(self) -> None:
        self.server.close()

    def test_protocol_and_session_lifecycle(self) -> None:
        self.server.send_raw("{not json")
        parse_error = self.server.read_response()
        self.assertEqual(parse_error["error"]["code"], -32700)

        initialize = self.server.request("initialize")
        self.assertTrue(initialize["result"]["capabilities"]["compare"])

        unknown = self.server.request("does/not/exist")
        self.assertEqual(unknown["error"]["code"], -32601)

        with temp_workspace() as work:
            left_path = copy_fixture("files/compare_diff_left.arxml", work / "left.arxml")
            right_path = copy_fixture("files/compare_diff_right.arxml", work / "right.arxml")

            created = self.server.request(
                "session/create",
                {"leftPath": str(left_path), "rightPath": str(right_path), "maxDepth": 8},
            )
            session_id = created["result"]["sessionId"]
            tree = created["result"]["tree"]

            self.assertGreater(created["result"]["stats"]["different"], 0)

            root_children = self.server.request(
                "session/getTree",
                {"sessionId": session_id, "parentId": tree["id"], "maxDepth": 1},
            )
            self.assertGreater(len(root_children["result"]["nodes"]), 0)

            stats = self.server.request("session/getStats", {"sessionId": session_id})
            self.assertGreater(stats["result"]["different"], 0)

            search_hit = self.server.request(
                "search",
                {"sessionId": session_id, "text": "searchneedle", "caseSensitive": False},
            )
            search_miss = self.server.request(
                "search",
                {"sessionId": session_id, "text": "searchneedle", "caseSensitive": True},
            )
            self.assertIsNotNone(search_hit["result"]["matchId"])
            self.assertIsNone(search_miss["result"]["matchId"])

            self.server.request("session/destroy", {"sessionId": session_id})
            missing = self.server.request("session/getStats", {"sessionId": session_id})
            self.assertEqual(missing["error"]["code"], -32001)

    def test_copy_save_swap_reload_save_as_and_bulk_copy(self) -> None:
        with temp_workspace() as work:
            left_path = copy_fixture("files/compare_diff_left.arxml", work / "left.arxml")
            right_path = copy_fixture("files/compare_diff_right.arxml", work / "right.arxml")
            created = self.server.request(
                "session/create",
                {"leftPath": str(left_path), "rightPath": str(right_path), "maxDepth": 8},
            )
            session_id = created["result"]["sessionId"]
            tree = created["result"]["tree"]
            value_node = _find_serialized_node(
                tree,
                lambda node: node.get("leftProperty") == "VALUE" and node.get("leftValue") == "1" and node.get("rightValue") == "2",
            )

            copy_result = self.server.request(
                "element/copy",
                {"sessionId": session_id, "comparisonId": value_node["id"], "direction": "right"},
            )
            self.assertTrue(copy_result["result"]["rightDirty"])
            self.assertEqual(copy_result["result"]["updatedNode"]["result"], "Equal")

            save_as_path = work / "left-copy.arxml"
            self.server.request(
                "session/saveAs",
                {"sessionId": session_id, "side": "left", "outputPath": str(save_as_path)},
            )
            self.assertTrue(save_as_path.exists())

            save_result = self.server.request("session/save", {"sessionId": session_id, "side": "right"})
            self.assertEqual(save_result["result"]["savedPaths"], [str(right_path)])
            self.assertIn("<VALUE>1</VALUE>", right_path.read_text(encoding="utf-8"))

            swapped = self.server.request("session/swap", {"sessionId": session_id})
            self.assertEqual(swapped["result"]["leftPath"], str(right_path))
            self.assertEqual(swapped["result"]["rightPath"], str(left_path))

            reloaded = self.server.request("session/reload", {"sessionId": session_id})
            self.assertIn("tree", reloaded["result"])

        with temp_workspace() as work:
            left_path = copy_fixture("files/compare_orphan_left.arxml", work / "left.arxml")
            right_path = copy_fixture("files/compare_orphan_right.arxml", work / "right.arxml")
            created = self.server.request(
                "session/create",
                {"leftPath": str(left_path), "rightPath": str(right_path), "maxDepth": 8},
            )
            session_id = created["result"]["sessionId"]
            bulk = self.server.request(
                "element/bulkCopy",
                {"sessionId": session_id, "direction": "right", "filter": "orphans"},
            )
            self.assertEqual(bulk["result"]["count"], 1)
            self.assertTrue(bulk["result"]["rightDirty"])
            self.server.request("session/save", {"sessionId": session_id, "side": "right"})
            self.assertIn("Beta", right_path.read_text(encoding="utf-8"))

    def test_folder_compare_validate_sort_reports_and_rule_merge(self) -> None:
        with temp_workspace() as work:
            left_dir = work / "left-dir"
            right_dir = work / "right-dir"
            left_dir.mkdir()
            right_dir.mkdir()

            copy_fixture("files/compare_equal_left.arxml", left_dir / "Equal.arxml")
            copy_fixture("files/compare_equal_right.arxml", right_dir / "Equal.arxml")
            copy_fixture("files/compare_diff_left.arxml", left_dir / "Diff.arxml")
            copy_fixture("files/compare_diff_right.arxml", right_dir / "Diff.arxml")
            copy_fixture("files/compare_uuid_left.arxml", left_dir / "Uuid.arxml")
            copy_fixture("files/compare_uuid_right.arxml", right_dir / "Uuid.arxml")
            copy_fixture("files/compare_orphan_left.arxml", left_dir / "LeftOnly.arxml")
            copy_fixture("files/compare_orphan_right.arxml", right_dir / "RightOnly.arxml")

            folder_result = self.server.request(
                "folder/compare",
                {"leftDir": str(left_dir), "rightDir": str(right_dir)},
            )
            statuses = {entry["relPath"]: entry["status"] for entry in folder_result["result"]["files"]}
            self.assertEqual(statuses["Equal.arxml"], "equal")
            self.assertEqual(statuses["Diff.arxml"], "different")
            self.assertEqual(statuses["Uuid.arxml"], "uuidOnly")
            self.assertEqual(statuses["LeftOnly.arxml"], "leftOnly")
            self.assertEqual(statuses["RightOnly.arxml"], "rightOnly")

            pref_left = work / "pref-left"
            pref_right = work / "pref-right"
            pref_left.mkdir()
            pref_right.mkdir()
            copy_fixture("files/compare_diff_left.arxml", pref_left / "Front_ECU_Module.arxml")
            copy_fixture("files/compare_diff_right.arxml", pref_right / "Rear_ECU_Module.arxml")
            prefixed = self.server.request(
                "folder/compare",
                {
                    "leftDir": str(pref_left),
                    "rightDir": str(pref_right),
                    "leftPrefix": "Front_ECU_",
                    "rightPrefix": "Rear_ECU_",
                },
            )
            self.assertEqual(prefixed["result"]["files"][0]["relPath"], "Module.arxml")

            validate_result = self.server.request(
                "validate",
                {"filePath": str(fixture_path("files", "valid_minimal.arxml"))},
            )
            self.assertEqual(validate_result["result"]["exitCode"], 0)

            sort_input = copy_fixture("files/sort_unsorted.arxml", work / "sort-input.arxml")
            sort_output = work / "sort-output.arxml"
            self.server.request(
                "sort",
                {"filePath": str(sort_input), "outputPath": str(sort_output)},
            )
            self.assertTextInOrder(
                sort_output.read_text(encoding="utf-8"),
                [
                    "<ADMIN-DATA/>",
                    "<AR-PACKAGES>",
                    "<SHORT-NAME>Alpha</SHORT-NAME>",
                    "<SHORT-NAME>Zulu</SHORT-NAME>",
                ],
            )

            left_path = copy_fixture("files/compare_diff_left.arxml", work / "merge-left.arxml")
            right_path = copy_fixture("files/compare_diff_right.arxml", work / "merge-right.arxml")
            created = self.server.request(
                "session/create",
                {"leftPath": str(left_path), "rightPath": str(right_path), "maxDepth": 8},
            )
            session_id = created["result"]["sessionId"]
            diff_report = work / "rpc-diff-report.xml"
            self.server.request(
                "diffReport/save",
                {"sessionId": session_id, "outputPath": str(diff_report)},
            )
            self.assertXmlValid(diff_report, PACKAGE_ROOT / "schemas" / "DiffReport_1-0-0.xsd")

            listed_rules = self.server.request("merge/listRuleSets")
            names = {entry["name"] for entry in listed_rules["result"]["ruleSets"]}
            self.assertIn("MergeFromTargetLink", names)

            merge_result = self.server.request(
                "merge/ruleSet",
                {
                    "sessionId": session_id,
                    "ruleSetPath": str(fixture_path("rulesets", "copy_value_to_right.xrs")),
                },
            )
            self.assertEqual(merge_result["result"]["actionsCount"], 1)

            merge_report = work / "rpc-merge-report.xml"
            self.server.request(
                "mergeReport/save",
                {"sessionId": session_id, "outputPath": str(merge_report)},
            )
            self.assertXmlValid(merge_report, PACKAGE_ROOT / "schemas" / "RuleBasedMergeReport_1-0-0.xsd")
