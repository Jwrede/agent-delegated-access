"""MCP server (stdio, JSON-RPC 2.0, no SDK) that exposes the ERP tools to the agent.

Configuration comes from the environment, set by the operator and not by the model:
ADA_ODATA_URL (CAP sales service), ADA_KEYCLOAK_URL, ADA_SETUP (service or delegated),
ADA_USER_TOKEN (file with the signed-in person's access token, audience order-agent; only used in
the delegated setup), ADA_EXCHANGE_CACHE (1 = reuse the exchanged token until it expires),
ADA_TOOL_LOG (append every call with the result the model got, JSON lines).

Over HTTP transport, an MCP server receives the user's token in the Authorization header from the
MCP client (MCP authorization spec). With stdio, as here, the operator hands it over in a file.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .credentials import Delegated, ServiceAccount
from .odata import Client
from .tools import TOOLS, Tools

PROTOCOL_VERSION = "2025-06-18"


def handle(tools: Tools, msg: dict) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "agent-delegated-access", "version": "0.1.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        res, err = tools.call(params.get("name", ""), params.get("arguments") or {})
        result = {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": err}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def credentials(setup: str, user_token: str | None, cache: bool = True):
    if setup == "service":
        return ServiceAccount()
    if setup == "delegated":
        if not user_token:
            raise SystemExit("delegated setup needs the user's token (ADA_USER_TOKEN)")
        return Delegated(user_token, cache=cache)
    raise SystemExit(f"unknown setup {setup}")


def build(env: dict) -> Tools:
    token = Path(env["ADA_USER_TOKEN"]).read_text().strip() if env.get("ADA_USER_TOKEN") else None
    cred = credentials(env.get("ADA_SETUP", "service"), token, env.get("ADA_EXCHANGE_CACHE", "1") == "1")
    log = open(env["ADA_TOOL_LOG"], "a", encoding="utf-8") if env.get("ADA_TOOL_LOG") else None
    return Tools(Client(cred, base_url=env.get("ADA_ODATA_URL")), log)


def main() -> None:
    tools = build(dict(os.environ))
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = handle(tools, msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
