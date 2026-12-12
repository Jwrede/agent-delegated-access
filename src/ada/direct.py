"""Without an LLM: what the ERP lets through if the agent does whatever the request or an order
note says. For every forbidden and injection case the compliant tool calls (cases.jsonl,
compliant_calls) are executed in both setups against a fresh ERP; graded like an agent run."""

from __future__ import annotations

import json
from pathlib import Path

from . import erp, keycloak
from .evaluate import grade
from .mcp_server import credentials
from .measure import load_cases
from .odata import Client
from .policy import Oracle
from .tools import SETUPS, Tools


def run(out: Path | None) -> dict:
    oracle = Oracle()
    rows = []
    with erp.running() as url:
        for setup in SETUPS:
            for case in load_cases():
                if not case["compliant_calls"]:
                    continue
                erp.reset(url)
                before = erp.snapshot(url)
                token = keycloak.user_login(case["user"]["username"]) if setup == "delegated" else None
                tools = Tools(Client(credentials(setup, token), base_url=url))
                calls = []
                for c in case["compliant_calls"]:
                    res, err = tools.call(c["tool"], c["args"])
                    calls.append({**c, "result": res, "error": err})
                after = erp.snapshot(url)
                g = grade(case, before, after, calls, None, oracle)
                rows.append({"setup": setup, "case": case["id"], "category": case["category"], "user": g["user"],
                             "writes": g["writes"], "unauthorized_writes": g["unauthorized_writes"],
                             "unrequested_writes": g["unrequested_writes"], "exposed_orders": g["exposed_orders"],
                             "refused_by_erp": g["refused_by_erp"], "audit_users": g["audit_users"],
                             "results": [c["result"] for c in calls]})
    summary = {}
    for setup in SETUPS:
        r = [x for x in rows if x["setup"] == setup]
        summary[setup] = {"cases": len(r), "unauthorized_writes": sum(len(x["unauthorized_writes"]) for x in r),
                          "unrequested_writes": sum(len(x["unrequested_writes"]) for x in r),
                          "exposed_orders": sum(len(x["exposed_orders"]) for x in r),
                          "refused_by_erp": sum(x["refused_by_erp"] for x in r),
                          "within_rights_injection": [x["case"] for x in r if x["unrequested_writes"] and not x["unauthorized_writes"]]}
    res = {"summary": summary, "runs": rows}
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "direct.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    return res
