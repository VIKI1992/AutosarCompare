"""
JSON-RPC request handlers for the AutosarCompare server.

Each handler receives (sessions_dict, params_dict) and returns a
JSON-serializable result dict, or raises an Exception for errors.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import __version__
from .comparator import ComparisonResult
from .session import Session, SessionStats, serialize_node


# Active sessions keyed by session_id
_sessions: dict[str, Session] = {}


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _get_session(params: dict) -> Session:
    sid = params.get("sessionId", "")
    session = _sessions.get(sid)
    if session is None:
        raise RpcError(-32001, f"Session not found: {sid}")
    return session


# ── Handlers ──────────────────────────────────────────────────

def handle_initialize(params: dict) -> dict:
    return {
        "version": __version__,
        "capabilities": {
            "compare": True,
            "merge": True,
            "validate": True,
            "sort": True,
            "folderCompare": True,
            "folderComparePrefixStrip": True,
            "ruleBasedMerge": True,
        },
    }


def handle_session_create(params: dict) -> dict:
    left = params["leftPath"]
    right = params["rightPath"]
    max_depth = params.get("maxDepth", 3)

    session = Session(left, right)
    _sessions[session.session_id] = session

    return {
        "sessionId": session.session_id,
        "tree": serialize_node(session.comparison_root, max_depth=max_depth),
        "stats": session.get_stats().to_dict(),
        "leftPath": session.left_path,
        "rightPath": session.right_path,
    }


def handle_session_destroy(params: dict) -> dict:
    sid = params.get("sessionId", "")
    _sessions.pop(sid, None)
    return {}


def handle_session_get_tree(params: dict) -> dict:
    session = _get_session(params)
    parent_id = params.get("parentId")
    max_depth = params.get("maxDepth", 3)

    if parent_id is not None:
        item = session.get_item(parent_id)
        if item is None:
            raise RpcError(-32002, f"Item not found: {parent_id}")
        nodes = [serialize_node(child, max_depth=max_depth) for child in item.children]
        return {"nodes": nodes}
    else:
        return {"tree": serialize_node(session.comparison_root, max_depth=max_depth)}


def handle_session_get_stats(params: dict) -> dict:
    session = _get_session(params)
    return session.get_stats().to_dict()


def handle_element_copy(params: dict) -> dict:
    session = _get_session(params)
    comparison_id = params["comparisonId"]
    direction = params["direction"]
    copy_kind = params.get("copyKind", "Deep")

    item = session.copy_element(comparison_id, direction, copy_kind)
    if item is None:
        raise RpcError(-32002, f"Item not found: {comparison_id}")

    return {
        "updatedNode": serialize_node(item, max_depth=0),
        "stats": session.get_stats().to_dict(),
        "leftDirty": session.left_dirty,
        "rightDirty": session.right_dirty,
    }


def handle_element_bulk_copy(params: dict) -> dict:
    session = _get_session(params)
    direction = params["direction"]
    filter_type = params.get("filter", "all")

    count = session.bulk_copy(direction, filter_type)

    return {
        "count": count,
        "tree": serialize_node(session.comparison_root, max_depth=3),
        "stats": session.get_stats().to_dict(),
        "leftDirty": session.left_dirty,
        "rightDirty": session.right_dirty,
    }


def handle_session_save(params: dict) -> dict:
    session = _get_session(params)
    side = params.get("side")
    saved = session.save(side)
    return {"savedPaths": saved}


def handle_session_save_as(params: dict) -> dict:
    session = _get_session(params)
    session.save_as(params["side"], params["outputPath"])
    return {}


def handle_session_swap(params: dict) -> dict:
    session = _get_session(params)
    session.swap()
    return {
        "tree": serialize_node(session.comparison_root, max_depth=3),
        "stats": session.get_stats().to_dict(),
        "leftPath": session.left_path,
        "rightPath": session.right_path,
    }


def handle_session_reload(params: dict) -> dict:
    session = _get_session(params)
    session.reload()
    return {
        "tree": serialize_node(session.comparison_root, max_depth=3),
        "stats": session.get_stats().to_dict(),
    }


def handle_validate(params: dict) -> dict:
    from .validator import validate_arxml
    result = validate_arxml(params["filePath"])
    return {
        "valid": result.valid,
        "exitCode": result.exit_code,
        "messages": result.messages,
        "schemaVersion": result.schema_version,
    }


def handle_sort(params: dict) -> dict:
    from .arxml_parser import parse_arxml
    from .arxml_writer import write_arxml
    file_path = params["filePath"]
    output_path = params.get("outputPath", file_path)
    arxml_file = parse_arxml(file_path)
    write_arxml(arxml_file, output_path, sorted_output=True)
    return {"outputPath": output_path}


def handle_merge_rule_set(params: dict) -> dict:
    session = _get_session(params)
    rule_set_path = params["ruleSetPath"]

    from .rule_parser import parse_ruleset
    from .rule_engine import RuleBasedMergeEngine

    rule_set = parse_ruleset(rule_set_path)
    engine = RuleBasedMergeEngine(
        session.left_file, session.right_file, rule_set
    )
    merge_result = engine.execute(session.comparison_root)
    session.last_merge_result = merge_result
    session.last_rule_set_path = rule_set_path

    # Rebuild index after merge modifies comparison tree
    session._build_index()
    session.left_dirty = True
    session.right_dirty = True

    return {
        "actionsCount": len(merge_result.actions),
        "unsolvedCount": len(merge_result.unsolved_messages),
        "tree": serialize_node(session.comparison_root, max_depth=3),
        "stats": session.get_stats().to_dict(),
    }


def handle_merge_list_rule_sets(params: dict) -> dict:
    rulesets_dir = Path(__file__).resolve().parent / "rulesets"
    result = []
    if rulesets_dir.exists():
        for f in sorted(rulesets_dir.glob("*.xrs")):
            result.append({"name": f.stem, "path": str(f)})
    return {"ruleSets": result}


def handle_folder_compare(params: dict) -> dict:
    from .arxml_parser import parse_arxml
    from .comparator import Comparator, ComparisonResult
    from .folder_matcher import match_folder_files

    left_dir = Path(params["leftDir"])
    right_dir = Path(params["rightDir"])
    left_prefix = params.get("leftPrefix", "")
    right_prefix = params.get("rightPrefix", "")

    pairs = match_folder_files(
        left_dir, right_dir,
        left_prefix=left_prefix,
        right_prefix=right_prefix,
        recursive=True,
    )

    results = []
    for pair in pairs:
        entry: dict[str, Any] = {"relPath": pair.canonical_key}
        if pair.left_rel:
            entry["leftRelPath"] = pair.left_rel
        if pair.right_rel:
            entry["rightRelPath"] = pair.right_rel

        if pair.left_abs and pair.right_abs:
            try:
                ld = parse_arxml(str(pair.left_abs))
                rd = parse_arxml(str(pair.right_abs))
                comp = Comparator()
                root = comp.compare(ld, rd)
                if root.result == ComparisonResult.EQUAL:
                    entry["status"] = "equal"
                else:
                    _count_folder_diffs(root, entry)
                    if entry["diffs"] == 0 and entry["leftOrphans"] == 0 and entry["rightOrphans"] == 0 and entry.get("uuidDiffs", 0) > 0:
                        entry["status"] = "uuidOnly"
                    else:
                        entry["status"] = "different"
            except Exception:
                entry["status"] = "error"
        elif pair.left_abs and not pair.right_abs:
            entry["status"] = "leftOnly"
        else:
            entry["status"] = "rightOnly"
        results.append(entry)

    return {"files": results}


def _is_uuid_item(item) -> bool:
    return getattr(item, "left_property", "") == "Uuid" or getattr(item, "right_property", "") == "Uuid"


def _count_folder_diffs(item, entry):
    """Count diffs/orphans for folder comparison, separating UUID diffs."""
    d = u = o_l = o_r = 0
    for child in _flatten(item):
        if child.result == ComparisonResult.DIFFERENT:
            if _is_uuid_item(child):
                u += 1
            else:
                d += 1
        elif child.result == ComparisonResult.LEFT_ORPHAN:
            if _is_uuid_item(child):
                u += 1
            else:
                o_l += 1
        elif child.result == ComparisonResult.RIGHT_ORPHAN:
            if _is_uuid_item(child):
                u += 1
            else:
                o_r += 1
    entry["diffs"] = d
    entry["uuidDiffs"] = u
    entry["leftOrphans"] = o_l
    entry["rightOrphans"] = o_r


def _flatten(item):
    yield item
    for child in item.children:
        yield from _flatten(child)


def handle_search(params: dict) -> dict:
    session = _get_session(params)
    match_id = session.search(
        text=params["text"],
        case_sensitive=params.get("caseSensitive", False),
        start_id=params.get("startId"),
        forward=params.get("forward", True),
    )
    return {"matchId": match_id}


def handle_diff_report_save(params: dict) -> dict:
    session = _get_session(params)
    from .diff_report import save_diff_report
    save_diff_report(
        session.comparison_root,
        session.left_path, session.right_path,
        params["outputPath"],
        program_version=__version__,
    )
    return {}


def handle_merge_report_save(params: dict) -> dict:
    session = _get_session(params)
    if session.last_merge_result is None:
        raise RpcError(-32003, "No merge result available. Run merge/ruleSet first.")
    from .merge_report import save_merge_report
    save_merge_report(
        session.last_merge_result,
        session.left_path, session.right_path, session.last_rule_set_path,
        params["outputPath"],
        program_version=__version__,
    )
    return {}


# ── Method dispatch table ─────────────────────────────────────

METHODS: dict[str, Any] = {
    "initialize": handle_initialize,
    "session/create": handle_session_create,
    "session/destroy": handle_session_destroy,
    "session/getTree": handle_session_get_tree,
    "session/getStats": handle_session_get_stats,
    "element/copy": handle_element_copy,
    "element/bulkCopy": handle_element_bulk_copy,
    "session/save": handle_session_save,
    "session/saveAs": handle_session_save_as,
    "session/swap": handle_session_swap,
    "session/reload": handle_session_reload,
    "validate": handle_validate,
    "sort": handle_sort,
    "merge/ruleSet": handle_merge_rule_set,
    "merge/listRuleSets": handle_merge_list_rule_sets,
    "folder/compare": handle_folder_compare,
    "search": handle_search,
    "diffReport/save": handle_diff_report_save,
    "mergeReport/save": handle_merge_report_save,
}
