"""CI: rerun the revocation measurement against the real Keycloak (short lifespan) and check the
qualitative result: the service account keeps access, a cached exchanged token keeps it until it
expires, an exchange per call ends it within a few seconds."""
import json
import sys

r = json.load(open(sys.argv[1]))
life = r["lifespan_s"]
bad = []
for p in r["probes"]:
    w, s = p["window_s"], p["strategy"]
    if s == "service" and w is not None:
        bad.append(p)
    if s == "delegated-cached" and (w is None or w > life):
        bad.append(p)
    if s in ("delegated-per-call", "per-call+introspect") and (w is None or w > 5):
        bad.append(p)
print(json.dumps(r["probes"], indent=1))
if bad:
    sys.exit(f"unexpected revocation windows: {bad}")
