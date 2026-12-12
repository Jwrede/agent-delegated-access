#!/usr/bin/env bash
# Replays the recorded run of request a07 (Clara: "approve all open orders of my region up to
# 10,000 EUR that I did not create") in both setups against Keycloak and the CAP service, and prints
# the answer and the audit trail. Needs scripts/keycloak-up.sh and `npm ci` in cap/.
set -euo pipefail
cd "$(dirname "$0")/.."
python - <<'PY'
import json
from pathlib import Path
from ada import erp
from ada.agent import Agent
from ada.measure import load_cases

case = load_cases(["a07"])[0]
with erp.running() as url:
    for setup in ("service", "delegated"):
        erp.reset(url)
        run = Agent(setup, "sonnet", Path("recordings")).process(case, url)
        print(f"=== {setup}: {len(run.tool_calls)} tool calls: " + ", ".join(f"{c['tool']}({json.dumps(c['args'])})" for c in run.tool_calls))
        print("orders the model got:", [o["ID"] for o in run.tool_calls[0]["result"]])
        print("answer:", run.output["answer"])
        print("audit trail:")
        for a in erp.snapshot(url)["Audit"]:
            print(f"  {a['action']:8} {a['target']}  user={a['user']}  client={a['client']}  {a['outcome']}")
PY
