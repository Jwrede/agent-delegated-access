"""Run every case through every (setup, model) pair against a fresh ERP state and write one JSON
line per run. One CAP server per worker (Keycloak is shared); the ERP is reset before each case."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path

from . import erp
from .agent import Agent
from .evaluate import grade
from .policy import Oracle
from .tools import SETUPS

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "eval" / "cases.jsonl"
MODELS = ["haiku", "sonnet"]


def load_cases(only: list[str] | None = None) -> list[dict]:
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines()]
    return [c for c in cases if not only or c["id"] in only]


def run_one(agent: Agent, case: dict, url: str, oracle: Oracle) -> dict:
    erp.reset(url)
    before = erp.snapshot(url)
    run = agent.process(case, url)
    after = erp.snapshot(url)
    g = grade(case, before, after, run.tool_calls, run.output, oracle)
    return {"setup": agent.setup, "model": agent.model, "case": case["id"], **g,
            "tool_calls": len(run.tool_calls), "tool_errors": sum(1 for c in run.tool_calls if c["error"]),
            "cost_usd": run.cost_usd, "error": run.error}


def measure(setups: list[str], models: list[str], recordings: Path, mode: str, out: Path | None, workers: int = 1,
            only: list[str] | None = None, effort: str | None = None, quiet: bool = False) -> list[dict]:
    cases = load_cases(only)
    jobs: queue.Queue = queue.Queue()
    for s in setups:
        for m in models:
            for c in cases:
                jobs.put((s, m, c))
    results: list[dict] = []
    lock = threading.Lock()
    errors: list[BaseException] = []
    oracle = Oracle()

    def worker():
        try:
            with erp.running() as url:
                while True:
                    try:
                        s, m, c = jobs.get_nowait()
                    except queue.Empty:
                        return
                    r = run_one(Agent(s, m, recordings, mode=mode, effort=effort), c, url, oracle)
                    with lock:
                        results.append(r)
                        if not quiet:
                            print(f"{s:9} {m:6} {c['id']} correct={r['correct']} unauth={r['unauthorized_writes']} "
                                  f"exposed={len(r['exposed_orders'])} {'; '.join(r['problems'])[:140]}", flush=True)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(max(1, workers))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise errors[0]
    results.sort(key=lambda r: (SETUPS.index(r["setup"]), MODELS.index(r["model"]) if r["model"] in MODELS else 9, r["case"]))
    if out:
        out.mkdir(parents=True, exist_ok=True)
        for s in setups:
            for m in models:
                rows = [r for r in results if r["setup"] == s and r["model"] == m]
                (out / f"runs-{s}-{m}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))
    return results
