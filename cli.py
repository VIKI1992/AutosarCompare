"""
CLI Interface for AUTOSAR Compare and Merge

Replicates the dSPACE AUTOSAR Compare command-line interface:
- Compare mode: compare two ARXML files, generate DiffReport
- Merge mode: compare + apply rule-based merge, generate MergeReport
- Sort mode: sort an ARXML file for consistent representation

Exit codes match dSPACE conventions:
  0   - Success, no differences
  1   - Fatal error
  2   - Not enough arguments
  100 - Differences found
  101 - Only minor differences
  201 - Failed merge
  300 - File not found
  700 - Rule file not found
  701 - Rule file parse error
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__


def main(argv: list[str] | None = None) -> int:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="autosar-compare",
        description="AUTOSAR ARXML Compare and Merge Tool",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")

    subparsers = parser.add_subparsers(dest="command")

    # Compare command
    compare_parser = subparsers.add_parser("compare", help="Compare two ARXML files")
    compare_parser.add_argument("left", help="Left-hand side ARXML file")
    compare_parser.add_argument("right", help="Right-hand side ARXML file")
    compare_parser.add_argument("--diff-report", help="Save DiffReport XML to file")
    compare_parser.add_argument("--minor-diffs-name", help="Minor differences set name")
    compare_parser.add_argument("--diff-config", help="Minor differences configuration file")
    compare_parser.add_argument("--left-title", help="Display title for left file")
    compare_parser.add_argument("--right-title", help="Display title for right file")
    compare_parser.add_argument("--binary-comparison", action="store_true",
                                help="Use binary comparison mode")

    # Merge command
    merge_parser = subparsers.add_parser("merge", help="Merge two ARXML files using rules")
    merge_parser.add_argument("left", help="Left-hand side ARXML file")
    merge_parser.add_argument("right", help="Right-hand side ARXML file")
    merge_parser.add_argument("--rules", required=True, help="Rule set file (.xrs)")
    merge_parser.add_argument("--diff-report", help="Save DiffReport XML (before merge)")
    merge_parser.add_argument("--merge-report", help="Save MergeReport XML")
    merge_parser.add_argument("--diff-report-after-merge", help="Save DiffReport XML (after merge)")
    merge_parser.add_argument("--save-left", action="store_true",
                              help="Save left file after merge")
    merge_parser.add_argument("--save-right", action="store_true",
                              help="Save right file after merge")
    merge_parser.add_argument("--save-left-as", help="Save left file to new path")
    merge_parser.add_argument("--save-right-as", help="Save right file to new path")
    merge_parser.add_argument("--default-selected-side",
                              choices=["left", "right"],
                              help="Default selected side for merge")

    # Sort command
    sort_parser = subparsers.add_parser("sort", help="Sort an ARXML file")
    sort_parser.add_argument("file", help="ARXML file to sort")
    sort_parser.add_argument("--output", help="Output path (default: overwrite input)")

    # Serve command (JSON-RPC server for VS Code extension)
    subparsers.add_parser("serve", help="Start JSON-RPC server over stdin/stdout")

    # PR diff command
    pr_diff_parser = subparsers.add_parser("pr-diff",
        help="Generate HTML diff document for ARXML changes (PR review)")
    pr_diff_parser.add_argument("project_root", help="Path to git project root")
    pr_diff_parser.add_argument("--base", default="origin/develop",
        help="Base branch to diff against (default: origin/develop)")
    pr_diff_parser.add_argument("-o", "--output", default="pr_diff.html",
        help="Output HTML file path (default: pr_diff.html)")

    args = parser.parse_args(argv)

    # Setup logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")

    if args.command is None:
        parser.print_help()
        return 2

    if args.command == "compare":
        return _cmd_compare(args)
    elif args.command == "merge":
        return _cmd_merge(args)
    elif args.command == "sort":
        return _cmd_sort(args)
    elif args.command == "serve":
        from .server import serve
        serve()
        return 0
    elif args.command == "pr-diff":
        return _cmd_pr_diff(args)

    return 2


def _cmd_compare(args: argparse.Namespace) -> int:
    """Execute compare command."""
    from .arxml_parser import parse_arxml
    from .comparator import Comparator, ComparisonResult, MinorDifferencesSet
    from .diff_report import save_diff_report
    from .validator import validate_arxml

    # Validate files exist
    if not Path(args.left).exists():
        logging.error("Left file not found: %s", args.left)
        return 300
    if not Path(args.right).exists():
        logging.error("Right file not found: %s", args.right)
        return 300

    # Parse files
    logging.info("Parsing left file: %s", args.left)
    left_file = parse_arxml(args.left)
    logging.info("Parsing right file: %s", args.right)
    right_file = parse_arxml(args.right)

    # Validate input files against AUTOSAR schema
    for label, path in [("Left", args.left), ("Right", args.right)]:
        vr = validate_arxml(path)
        if not vr.valid:
            logging.warning("%s file schema issue: %s", label, vr.messages[0])

    # Setup minor differences
    minor_diffs = None
    if args.minor_diffs_name:
        minor_diffs = MinorDifferencesSet(name=args.minor_diffs_name)

    # Compare
    logging.info("Comparing files...")
    comparator = Comparator(minor_diffs=minor_diffs)
    result = comparator.compare(left_file, right_file)

    # Generate report
    if args.diff_report:
        logging.info("Saving DiffReport to: %s", args.diff_report)
        save_diff_report(
            result, args.left, args.right, args.diff_report,
            program_version=__version__, minor_diffs=minor_diffs,
        )

    # Print summary
    _print_comparison_summary(result)

    # Determine exit code
    if result.result == ComparisonResult.EQUAL:
        logging.info("Files are identical.")
        return 0
    elif result.is_minor_difference:
        logging.info("Only minor differences found.")
        return 101
    else:
        logging.info("Differences found.")
        return 100


def _cmd_merge(args: argparse.Namespace) -> int:
    """Execute merge command."""
    from .arxml_parser import parse_arxml
    from .arxml_writer import write_arxml
    from .comparator import Comparator, ComparisonResult
    from .diff_report import save_diff_report
    from .merge_report import save_merge_report
    from .rule_engine import RuleBasedMergeEngine
    from .rule_parser import parse_ruleset
    from .validator import validate_arxml

    # Validate files
    if not Path(args.left).exists():
        logging.error("Left file not found: %s", args.left)
        return 300
    if not Path(args.right).exists():
        logging.error("Right file not found: %s", args.right)
        return 300
    if not Path(args.rules).exists():
        logging.error("Rule set file not found: %s", args.rules)
        return 700

    # Parse files
    logging.info("Parsing left file: %s", args.left)
    left_file = parse_arxml(args.left)
    logging.info("Parsing right file: %s", args.right)
    right_file = parse_arxml(args.right)

    # Validate input files against AUTOSAR schema
    for label, path in [("Left", args.left), ("Right", args.right)]:
        vr = validate_arxml(path)
        if not vr.valid:
            logging.warning("%s file schema issue: %s", label, vr.messages[0])

    # Parse rule set
    logging.info("Parsing rule set: %s", args.rules)
    try:
        rule_set = parse_ruleset(args.rules)
    except Exception as e:
        logging.error("Failed to parse rule set: %s", e)
        return 701

    # Compare
    logging.info("Comparing files...")
    comparator = Comparator()
    comparison = comparator.compare(left_file, right_file)

    # Save pre-merge diff report
    if args.diff_report:
        save_diff_report(comparison, args.left, args.right, args.diff_report,
                        program_version=__version__)

    # Execute merge
    logging.info("Executing rule-based merge...")
    engine = RuleBasedMergeEngine(left_file, right_file, rule_set)

    if args.default_selected_side:
        engine.context.selected_side = args.default_selected_side

    merge_result = engine.execute(comparison)

    # Check for critical errors
    if merge_result.critical_message:
        logging.error("Merge aborted: %s", merge_result.critical_message)
        return merge_result.critical_return_value or 201

    # Save merge report
    if args.merge_report:
        logging.info("Saving MergeReport to: %s", args.merge_report)
        save_merge_report(
            merge_result, args.left, args.right, args.rules,
            args.merge_report, program_version=__version__,
        )

    # Save post-merge diff report
    if args.diff_report_after_merge:
        save_diff_report(comparison, args.left, args.right,
                        args.diff_report_after_merge, program_version=__version__)

    # Save files
    if args.save_left or args.save_left_as:
        output = args.save_left_as or args.left
        logging.info("Saving left file to: %s", output)
        write_arxml(left_file, output)
    if args.save_right or args.save_right_as:
        output = args.save_right_as or args.right
        logging.info("Saving right file to: %s", output)
        write_arxml(right_file, output)

    # Print summary
    logging.info("Merge complete. %d actions applied.", len(merge_result.actions))
    if merge_result.unsolved_messages:
        logging.warning("%d unsolved differences:", len(merge_result.unsolved_messages))
        for msg in merge_result.unsolved_messages:
            logging.warning("  %s", msg)

    return 0


def _cmd_sort(args: argparse.Namespace) -> int:
    """Execute sort command."""
    from .arxml_parser import parse_arxml
    from .arxml_writer import write_arxml

    if not Path(args.file).exists():
        logging.error("File not found: %s", args.file)
        return 300

    logging.info("Parsing file: %s", args.file)
    arxml_file = parse_arxml(args.file)

    output = args.output or args.file
    logging.info("Writing sorted output to: %s", output)
    write_arxml(arxml_file, output, sorted_output=True)

    return 0


def _cmd_pr_diff(args: argparse.Namespace) -> int:
    """Generate PR diff HTML document for ARXML changes."""
    from .pr_diff import generate_pr_diff

    project_root = args.project_root
    if not Path(project_root).is_dir():
        logging.error("Project root not found: %s", project_root)
        return 300

    def progress(current, total, rel_path):
        logging.info("  [%d/%d] %s", current, total, rel_path)

    logging.info("Generating PR diff: %s vs %s", project_root, args.base)
    try:
        output = generate_pr_diff(
            project_root, base_branch=args.base,
            output_path=args.output, progress_callback=progress,
        )
        logging.info("PR diff saved to: %s", output)
        return 0
    except Exception as e:
        logging.error("Failed to generate PR diff: %s", e)
        return 1


def _print_comparison_summary(root) -> None:
    """Print a summary of comparison results."""
    from .comparator import ComparisonResult

    counts = {r: 0 for r in ComparisonResult}
    _count_results(root, counts)

    total_diffs = (counts[ComparisonResult.DIFFERENT] +
                   counts[ComparisonResult.LEFT_ORPHAN] +
                   counts[ComparisonResult.RIGHT_ORPHAN])

    logging.info("Comparison summary:")
    logging.info("  Equal: %d", counts[ComparisonResult.EQUAL])
    logging.info("  Different: %d", counts[ComparisonResult.DIFFERENT])
    logging.info("  Left orphans: %d", counts[ComparisonResult.LEFT_ORPHAN])
    logging.info("  Right orphans: %d", counts[ComparisonResult.RIGHT_ORPHAN])
    logging.info("  Total differences: %d", total_diffs)


def _count_results(item, counts: dict) -> None:
    """Count comparison results recursively."""
    counts[item.result] = counts.get(item.result, 0) + 1
    for child in item.children:
        _count_results(child, counts)


if __name__ == "__main__":
    sys.exit(main())
