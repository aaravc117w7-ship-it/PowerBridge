"""Expose the running local PowerBridge instance to stdio-only MCP clients."""

import argparse
import json
from pathlib import Path
import sys

import httpx


def exchange(http, message, headers):
    if not isinstance(message, dict):
        return None
    try:
        response = http.post("http://127.0.0.1:8765/mcp", json=message, headers=headers)
        response.raise_for_status()
        if response.status_code == 202:
            return None
        result = response.json()
        if message.get("method") == "initialize" and "result" in result:
            headers["MCP-Protocol-Version"] = result["result"]["protocolVersion"]
        return result
    except (httpx.HTTPError, ValueError, KeyError):
        if "id" in message:
            return {
                "jsonrpc": "2.0", "id": message["id"],
                "error": {"code": -32000, "message": "Local PowerBridge MCP endpoint is unavailable."},
            }
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=Path(__file__).resolve().parent / ".powerbridge" / "state")
    args = parser.parse_args()
    key = (args.state / "local.key").read_text(encoding="ascii").strip()
    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json, text/event-stream",
    }
    with httpx.Client(trust_env=False, timeout=10) as http:
        for line in sys.stdin.buffer:
            try:
                request = json.loads(line)
            except ValueError:
                continue
            response = exchange(http, request, headers)
            if response is not None:
                print(json.dumps(response, ensure_ascii=True, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
