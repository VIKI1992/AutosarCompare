from __future__ import annotations

import json
import shutil
import subprocess
import sys

import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path

from lxml import etree


REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = PACKAGE_ROOT / "tests" / "fixtures"
TMP_ROOT = PACKAGE_ROOT / "tests" / ".tmp"
TMP_ROOT.mkdir(parents=True, exist_ok=True)


def fixture_path(*parts: str) -> Path:
    return FIXTURE_ROOT.joinpath(*parts)


@contextmanager
def temp_workspace(prefix: str = "autosarcompare-"):
    temp_dir = TMP_ROOT / f"{prefix}{uuid.uuid4().hex[:8]}"
    temp_dir.mkdir(parents=True, exist_ok=False)
    try:
        yield temp_dir
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def copy_fixture(src: str | Path, destination: Path) -> Path:
    source_path = Path(src)
    if not source_path.is_absolute():
        source_path = fixture_path(*Path(src).parts)

    destination.parent.mkdir(parents=True, exist_ok=True)
    if source_path.is_dir():
        shutil.copytree(source_path, destination)
    else:
        shutil.copy2(source_path, destination)
    return destination


def write_text(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def validate_xml_against_xsd(xml_path: Path, xsd_path: Path) -> tuple[bool, list[str]]:
    schema_doc = etree.parse(str(xsd_path))
    schema = etree.XMLSchema(schema_doc)
    xml_doc = etree.parse(str(xml_path))
    valid = schema.validate(xml_doc)
    return valid, [str(err) for err in schema.error_log]


def run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    workdir = cwd or REPO_ROOT
    return subprocess.run(
        [sys.executable, "-m", "AutosarCompare.cli", *args],
        cwd=str(workdir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def find_first_item(item, predicate):
    if predicate(item):
        return item
    for child in item.children:
        found = find_first_item(child, predicate)
        if found is not None:
            return found
    return None


def count_results(item) -> dict[str, int]:
    counts: dict[str, int] = {}

    def walk(node) -> None:
        key = node.result.value
        counts[key] = counts.get(key, 0) + 1
        for child in node.children:
            walk(child)

    walk(item)
    return counts


class AutosarCompareTestCase(unittest.TestCase):
    maxDiff = None

    def assertXmlValid(self, xml_path: Path, xsd_path: Path) -> None:
        valid, errors = validate_xml_against_xsd(xml_path, xsd_path)
        self.assertTrue(valid, "\n".join(errors))

    def assertTextInOrder(self, text: str, snippets: list[str]) -> None:
        start = 0
        for snippet in snippets:
            index = text.find(snippet, start)
            self.assertNotEqual(index, -1, f"Missing snippet: {snippet}")
            start = index + len(snippet)


class RpcServer:
    def __init__(self) -> None:
        self._next_id = 1
        self.process = subprocess.Popen(
            [sys.executable, "-m", "AutosarCompare.cli", "serve"],
            cwd=str(REPO_ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

    def close(self) -> None:
        if self.process.stdin and not self.process.stdin.closed:
            self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        finally:
            if self.process.stdout and not self.process.stdout.closed:
                self.process.stdout.close()
            if self.process.stderr and not self.process.stderr.closed:
                self.process.stderr.close()

    def request(self, method: str, params: dict | None = None) -> dict:
        req_id = self._next_id
        self._next_id += 1
        self.send_raw(json.dumps({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {},
        }))
        response = self.read_response()
        if response.get("id") == req_id:
            return response
        raise AssertionError(f"Unexpected response id: {response}")

    def send_raw(self, payload: str) -> None:
        if self.process.stdin is None:
            raise RuntimeError("stdin not available")
        self.process.stdin.write(payload + "\n")
        self.process.stdin.flush()

    def read_response(self) -> dict:
        if self.process.stdout is None:
            raise RuntimeError("stdout not available")
        line = self.process.stdout.readline()
        if not line:
            stderr = ""
            if self.process.stderr is not None:
                stderr = self.process.stderr.read()
            raise AssertionError(f"No RPC response received. stderr:\n{stderr}")
        return json.loads(line)



