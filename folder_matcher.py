"""
Folder file matching with optional prefix stripping.

Centralizes the logic for pairing .arxml files across two directories,
with an optional mode that strips project-specific filename prefixes
before matching (e.g. ``Front_ECU_Adc_ecuc.arxml`` vs ``Rear_ECU_Adc_ecuc.arxml``).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

log = logging.getLogger(__name__)


@dataclass
class MatchedFilePair:
    """A paired (or orphan) entry produced by :func:`match_folder_files`."""

    canonical_key: str  # key after prefix stripping (used for matching/sorting)
    left_rel: str | None  # original relative path on left side
    right_rel: str | None  # original relative path on right side
    left_abs: Path | None  # absolute path on left side
    right_abs: Path | None  # absolute path on right side


def _strip_prefix(rel_path: str, prefix: str) -> str:
    """Strip *prefix* from the filename portion of *rel_path*.

    The directory part of the path is never modified.
    """
    if not prefix:
        return rel_path
    p = PurePosixPath(rel_path)
    name = p.name
    if name.startswith(prefix):
        name = name[len(prefix):]
    parent = str(p.parent)
    if parent == ".":
        return name
    return f"{parent}/{name}"


def _collect_files(root: Path, recursive: bool) -> dict[str, Path]:
    """Return ``{relative_posix_path: absolute_path}`` for all ``.arxml`` files."""
    result: dict[str, Path] = {}
    glob_iter = root.rglob("*.arxml") if recursive else root.glob("*.arxml")
    for f in glob_iter:
        rel = f.relative_to(root).as_posix()
        result[rel] = f
    return result


def match_folder_files(
    left_root: Path,
    right_root: Path,
    left_prefix: str = "",
    right_prefix: str = "",
    recursive: bool = True,
) -> list[MatchedFilePair]:
    """Collect ``.arxml`` files from both directories and match them.

    When *left_prefix* / *right_prefix* are non-empty the prefix is stripped
    from the **filename** portion of each relative path before matching.
    Files whose stripped names (canonical keys) coincide are paired together.

    Returns a sorted list of :class:`MatchedFilePair`.
    """

    left_files = _collect_files(left_root, recursive)
    right_files = _collect_files(right_root, recursive)

    # Build canonical-key → (original_rel, abs_path) maps for each side.
    # Handle collisions by keeping the first (alphabetically) and logging.
    left_by_key: dict[str, tuple[str, Path]] = {}
    left_collisions: list[tuple[str, Path]] = []
    for rel in sorted(left_files):
        key = _strip_prefix(rel, left_prefix)
        if key in left_by_key:
            log.warning(
                "Left prefix collision: '%s' and '%s' both map to key '%s'. "
                "Keeping '%s'.",
                left_by_key[key][0], rel, key, left_by_key[key][0],
            )
            left_collisions.append((rel, left_files[rel]))
        else:
            left_by_key[key] = (rel, left_files[rel])

    right_by_key: dict[str, tuple[str, Path]] = {}
    right_collisions: list[tuple[str, Path]] = []
    for rel in sorted(right_files):
        key = _strip_prefix(rel, right_prefix)
        if key in right_by_key:
            log.warning(
                "Right prefix collision: '%s' and '%s' both map to key '%s'. "
                "Keeping '%s'.",
                right_by_key[key][0], rel, key, right_by_key[key][0],
            )
            right_collisions.append((rel, right_files[rel]))
        else:
            right_by_key[key] = (rel, right_files[rel])

    # Union keys and build result list
    all_keys = sorted(set(left_by_key.keys()) | set(right_by_key.keys()))

    pairs: list[MatchedFilePair] = []
    for key in all_keys:
        left_entry = left_by_key.get(key)
        right_entry = right_by_key.get(key)
        pairs.append(MatchedFilePair(
            canonical_key=key,
            left_rel=left_entry[0] if left_entry else None,
            right_rel=right_entry[0] if right_entry else None,
            left_abs=left_entry[1] if left_entry else None,
            right_abs=right_entry[1] if right_entry else None,
        ))

    # Append collision orphans (files that lost the collision on their side)
    for rel, abs_path in left_collisions:
        pairs.append(MatchedFilePair(
            canonical_key=rel,
            left_rel=rel,
            right_rel=None,
            left_abs=abs_path,
            right_abs=None,
        ))
    for rel, abs_path in right_collisions:
        pairs.append(MatchedFilePair(
            canonical_key=rel,
            left_rel=None,
            right_rel=rel,
            left_abs=None,
            right_abs=abs_path,
        ))

    pairs.sort(key=lambda p: p.canonical_key)
    return pairs


def detect_common_prefix(directory: Path, recursive: bool = True) -> str:
    """Detect the longest common filename prefix ending with ``_``.

    Scans all ``.arxml`` files in *directory* and returns the longest
    prefix shared by every filename, truncated to the last ``_`` boundary.
    Returns ``""`` if fewer than 2 files or no common prefix is found.
    """

    files = _collect_files(directory, recursive)
    names = sorted({PurePosixPath(rel).name for rel in files})

    if len(names) < 2:
        return ""

    # Find longest common prefix of all filenames
    prefix = os.path.commonprefix(names)

    # Truncate to last underscore boundary (inclusive)
    last_us = prefix.rfind("_")
    if last_us < 0:
        return ""

    return prefix[: last_us + 1]
