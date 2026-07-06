"""
JSON-RPC 2.0 server for AutosarCompare.

Reads requests from stdin, writes responses to stdout (newline-delimited).
Intended to be spawned by the VS Code extension as a subprocess.

Usage:
    python -m AutosarCompare serve
"""

from __future__ import annotations

import json
import logging
import sys
import traceback

from .rpc_handlers import METHODS, RpcError

logger = logging.getLogger(__name__)


def _make_response(req_id, result=None, error=None) -> dict:
    resp: dict = {"jsonrpc": "2.0", "id": req_id}
    if error is not None:
        resp["error"] = error
    else:
        resp["result"] = result
    return resp


def _handle_request(request: dict) -> dict:
    req_id = request.get("id")
    method = request.get("method", "")
    params = request.get("params", {})

    handler = METHODS.get(method)
    if handler is None:
        return _make_response(req_id, error={
            "code": -32601,
            "message": f"Method not found: {method}",
        })

    try:
        result = handler(params)
        return _make_response(req_id, result=result)
    except RpcError as e:
        return _make_response(req_id, error={
            "code": e.code,
            "message": str(e),
        })
    except Exception as e:
        logger.error("Handler error for %s: %s", method, traceback.format_exc())
        return _make_response(req_id, error={
            "code": -32603,
            "message": str(e),
        })


def serve() -> None:
    """Run the JSON-RPC server loop over stdin/stdout."""
    # Redirect logging to stderr so stdout is clean JSON
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
    )

    logger.info("AutosarCompare JSON-RPC server starting...")

    # Use binary mode for reliable line reading on Windows
    stdin = sys.stdin
    stdout = sys.stdout

    for line in stdin:
        line = line.strip()
        if not line:
            continue

        try:
            request = json.loads(line)
        except json.JSONDecodeError as e:
            response = _make_response(None, error={
                "code": -32700,
                "message": f"Parse error: {e}",
            })
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()
            continue

        response = _handle_request(request)
        stdout.write(json.dumps(response) + "\n")
        stdout.flush()

    logger.info("AutosarCompare JSON-RPC server shutting down.")
