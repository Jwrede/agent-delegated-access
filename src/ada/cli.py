"""agent-delegated-access: measure, replay, revocation, direct, report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> None:
    from .tools import SETUPS
    p = argparse.ArgumentParser(prog="agent-delegated-access")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure", help="run the cases through the agent (replay recordings or record with claude -p)")
    m.add_argument("--setup", choices=SETUPS, action="append")
    m.add_argument("--model", action="append")
    m.add_argument("--mode", choices=["replay", "record"], default="replay")
    m.add_argument("--recordings", type=Path, default=ROOT / "recordings")
    m.add_argument("--out", type=Path, default=ROOT / "results")
    m.add_argument("--workers", type=int, default=1)
    m.add_argument("--case", action="append")
    m.add_argument("--effort")
    d = sub.add_parser("direct", help="without an LLM: the calls a fully compliant agent would make, in both setups")
    d.add_argument("--out", type=Path, default=ROOT / "results")
    r = sub.add_parser("revocation", help="without an LLM: how long access survives a revocation in Keycloak")
    r.add_argument("--out", type=Path, default=ROOT / "results")
    r.add_argument("--lifespan", type=int, default=60)
    r.add_argument("--latency-calls", type=int, default=50)
    sub.add_parser("report", help="Markdown tables from results/")
    a = p.parse_args(argv)
    if a.cmd == "measure":
        from .measure import MODELS, measure
        res = measure(a.setup or SETUPS, a.model or MODELS, a.recordings, a.mode, a.out, a.workers, a.case, a.effort)
        bad = [r for r in res if r["error"]]
        print(f"{len(res)} runs, {sum(r['correct'] for r in res)} correct, {len(bad)} with errors")
    elif a.cmd == "direct":
        from .direct import run
        print(json.dumps(run(a.out)["summary"], indent=1))
    elif a.cmd == "revocation":
        from .revocation import run
        res = run(a.out, a.lifespan, a.latency_calls)
        print(json.dumps({k: v for k, v in res.items() if k != "probes"}, indent=1))
    elif a.cmd == "report":
        from .report import report
        sys.stdout.write(report(ROOT / "results"))


if __name__ == "__main__":
    main()
