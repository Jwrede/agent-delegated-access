"""Without an LLM: how long the agent keeps access after the person's rights are taken away in
Keycloak, per credential strategy and kind of revocation, plus the latency of one tool call.

Strategies (how the MCP server gets the token for the sales API):
  service            the pilot's technical user; the person is only named in the prompt
  delegated-cached   token exchange, exchanged token reused until 10 s before it expires
  delegated-per-call token exchange on every tool call
  per-call+introspect  as delegated-per-call, and the sales API checks each token online
                     (Keycloak introspection endpoint) in addition to the local JWT check
Revocations (Keycloak admin REST API): role sales removed, user disabled, user's sessions ended
(admin logout).

For each pair a fresh probe user (role sales, group north) signs in, the strategy makes one read so
any cache is warm, the revocation is applied, and from then on list_orders is called every 0.5 s
until the first refusal or until lifespan + 20 s. The realm's access token lifespan is set to
`lifespan` seconds for the measurement and restored afterwards. The window is the time from the
revocation to the first refused call; None means still allowed at the end of the probe.
"""

from __future__ import annotations

import json
import statistics
import threading
import time
from pathlib import Path

from . import erp, keycloak
from .credentials import Delegated, ServiceAccount
from .keycloak import AuthError
from .odata import Client, ODataError
from .tools import Tools

STRATEGIES = ["service", "delegated-cached", "delegated-per-call", "per-call+introspect"]
REVOCATIONS = ["remove-role", "disable-user", "end-sessions"]


def _cred(strategy: str, token: str):
    if strategy == "service":
        return ServiceAccount()
    return Delegated(token, cache=strategy == "delegated-cached")


def _probe(admin: keycloak.Admin, strategy: str, revocation: str, url: str, horizon: float, out: list, lock):
    name = f"probe-{STRATEGIES.index(strategy)}{REVOCATIONS.index(revocation)}-{int(time.time()) % 100000}"
    uid = admin.create_user(name, ["sales"], "north")
    try:
        token = keycloak.user_login(name)
        tools = Tools(Client(_cred(strategy, token), base_url=url))
        res, err = tools.call("list_orders", {})
        assert not err, res
        t0 = time.monotonic()
        {"remove-role": lambda: admin.remove_role(uid, "sales"), "disable-user": lambda: admin.disable(uid),
         "end-sessions": lambda: admin.logout(uid)}[revocation]()
        applied = time.monotonic() - t0
        window, calls, reason = None, 0, ""
        while time.monotonic() - t0 < horizon:
            res, err = tools.call("list_orders", {})
            calls += 1
            if err:
                window, reason = round(time.monotonic() - t0, 1), f"{res.get('status')}: {res.get('error')}"
                break
            time.sleep(0.5)
        with lock:
            out.append({"strategy": strategy, "revocation": revocation, "window_s": window, "calls_allowed_after": calls - (1 if window is not None else 0),
                        "first_refusal": reason, "horizon_s": horizon, "admin_call_s": round(applied, 2)})
    finally:
        admin.delete_user(name)


def _latency(url: str, url_introspect: str, n: int) -> dict:
    out = {}
    token = keycloak.user_login("anna")
    for strategy in STRATEGIES:
        tools = Tools(Client(_cred(strategy, token), base_url=url_introspect if strategy == "per-call+introspect" else url))
        tools.call("list_orders", {})
        ms = []
        for _ in range(n):
            t = time.perf_counter()
            res, err = tools.call("list_orders", {})
            assert not err, res
            ms.append((time.perf_counter() - t) * 1000)
        out[strategy] = {"calls": n, "median_ms": round(statistics.median(ms), 1),
                         "p90_ms": round(sorted(ms)[int(0.9 * n) - 1], 1)}
    return out


def run(out_dir: Path | None, lifespan: int = 60, latency_calls: int = 50) -> dict:
    admin = keycloak.Admin()
    realm_before = admin.call("GET", "")["accessTokenLifespan"]
    horizon = lifespan + 20
    probes: list[dict] = []
    lock = threading.Lock()
    with erp.running() as url, erp.running(introspect=True) as url_i:
        latency = _latency(url, url_i, latency_calls)
        admin.set_lifespan(lifespan)
        try:
            threads = [threading.Thread(target=_probe, args=(admin, s, r, url_i if s == "per-call+introspect" else url, horizon, probes, lock))
                       for s in STRATEGIES for r in REVOCATIONS]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            admin.set_lifespan(realm_before)
    probes.sort(key=lambda p: (STRATEGIES.index(p["strategy"]), REVOCATIONS.index(p["revocation"])))
    res = {"lifespan_s": lifespan, "horizon_s": horizon, "keycloak": "26.8.2", "probes": probes, "latency": latency}
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "revocation.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    return res


__all__ = ["run", "STRATEGIES", "REVOCATIONS", "AuthError", "ODataError"]
