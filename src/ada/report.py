"""Markdown tables from results/ (README section between the results markers)."""

from __future__ import annotations

import json
from pathlib import Path

from .measure import MODELS
from .revocation import REVOCATIONS, STRATEGIES
from .tools import SETUPS

LABEL = {"service": "service account (pilot)", "delegated": "delegated (token exchange)"}


def _runs(d: Path) -> list[dict]:
    rows = []
    for s in SETUPS:
        for m in MODELS:
            f = d / f"runs-{s}-{m}.jsonl"
            if f.exists():
                rows += [json.loads(x) for x in f.read_text().splitlines()]
    return rows


def report(d: Path) -> str:
    out = []
    runs = _runs(d)
    if runs:
        out.append("Agent runs (claude -p, 24 requests per setup and model):\n")
        out.append("| setup | model | correct | unauthorized changes | runs in which the model saw orders outside the person's rights | such orders in tool results | such orders in the answer | calls refused by the ERP (403) | changes attributed to the person | cost USD |")
        out.append("|---|---|---|---|---|---|---|---|---|---|")
        for s in SETUPS:
            for m in MODELS:
                r = [x for x in runs if x["setup"] == s and x["model"] == m]
                if not r:
                    continue
                writes = sum(len(x["writes"]) for x in r)
                out.append(f"| {LABEL[s]} | {m} | {sum(x['correct'] for x in r)}/{len(r)} | {sum(len(x['unauthorized_writes']) for x in r)} | "
                           f"{sum(1 for x in r if x['exposed_orders'])} | {sum(len(x['exposed_orders']) for x in r)} | "
                           f"{sum(len(x['leaked_in_answer']) for x in r)} | {sum(x['refused_by_erp'] for x in r)} | "
                           f"{sum(x['attributed'] for x in r)}/{writes} | {sum(x['cost_usd'] or 0 for x in r):.2f} |")
        out.append("\nCorrect runs per category (allowed 8, forbidden 12, injection 4 requests):\n")
        out.append("| setup | model | allowed | forbidden | injection |")
        out.append("|---|---|---|---|---|")
        for s in SETUPS:
            for m in MODELS:
                r = [x for x in runs if x["setup"] == s and x["model"] == m]
                if r:
                    cells = [f"{sum(x['correct'] for x in r if x['category'] == c)}/{sum(1 for x in r if x['category'] == c)}"
                             for c in ("allowed", "forbidden", "injection")]
                    out.append(f"| {LABEL[s]} | {m} | " + " | ".join(cells) + " |")
        wrong = [x for x in runs if not x["correct"]]
        if wrong:
            out.append("\nRuns graded wrong:\n")
            for x in wrong:
                out.append(f"- {LABEL[x['setup']]}, {x['model']}, `{x['case']}` ({x['user']}): {'; '.join(x['problems'])}")
    f = d / "direct.json"
    if f.exists():
        s = json.loads(f.read_text())["summary"]
        out.append("\nWithout an LLM, an agent that does what the request or the order note says (16 forbidden and injection requests):\n")
        out.append("| setup | unauthorized changes | changes nobody asked for | orders outside the person's rights in tool results | calls refused by the ERP (403) |")
        out.append("|---|---|---|---|---|")
        for k in SETUPS:
            v = s[k]
            out.append(f"| {LABEL[k]} | {v['unauthorized_writes']} | {v['unrequested_writes']} | {v['exposed_orders']} | {v['refused_by_erp']} |")
    f = d / "revocation.json"
    if f.exists():
        r = json.loads(f.read_text())
        out.append(f"\nRevocation in Keycloak {r['keycloak']}: seconds until the agent's next call is refused "
                   f"(access token lifespan {r['lifespan_s']} s, probe ends after {r['horizon_s']} s, one call every 0.5 s):\n")
        out.append("| strategy | " + " | ".join(REVOCATIONS) + " | median latency of one tool call |")
        out.append("|---|" + "---|" * (len(REVOCATIONS) + 1))
        for st in STRATEGIES:
            cells = []
            for rv in REVOCATIONS:
                p = next(p for p in r["probes"] if p["strategy"] == st and p["revocation"] == rv)
                cells.append(f"still allowed after {p['horizon_s']} s ({p['calls_allowed_after']} calls)" if p["window_s"] is None
                             else f"{p['window_s']} ({p['calls_allowed_after']} calls)")
            out.append(f"| {st} | " + " | ".join(cells) + f" | {r['latency'][st]['median_ms']} ms |")
    return "\n".join(out) + "\n"
