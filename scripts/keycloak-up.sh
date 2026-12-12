#!/usr/bin/env bash
# Start Keycloak 26.8.2 (dev mode, in-memory H2) with the test realm "acme" on 127.0.0.1:${KC_PORT:-18080}.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${KC_PORT:-18080}
IMAGE=${KC_IMAGE:-quay.io/keycloak/keycloak:26.8.2}
docker rm -f ada-kc >/dev/null 2>&1 || true
docker run -d --rm --name ada-kc -p 127.0.0.1:${PORT}:8080 \
  -e KC_BOOTSTRAP_ADMIN_USERNAME=admin -e KC_BOOTSTRAP_ADMIN_PASSWORD=admin -e KC_HEALTH_ENABLED=true \
  -v "$PWD/keycloak:/opt/keycloak/data/import:ro" "$IMAGE" start-dev --import-realm >/dev/null
for i in $(seq 1 90); do
  if curl -fsS "http://127.0.0.1:${PORT}/realms/acme/.well-known/openid-configuration" >/dev/null 2>&1; then
    echo "keycloak ready on http://127.0.0.1:${PORT} after ${i}s"; exit 0
  fi
  sleep 1
done
docker logs ada-kc | tail -40
exit 1
