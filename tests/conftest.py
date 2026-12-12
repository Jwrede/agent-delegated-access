import os
import urllib.request

import pytest

from ada import erp, keycloak


def _keycloak_up() -> bool:
    try:
        urllib.request.urlopen(f"{keycloak.KC_URL}/realms/acme/.well-known/openid-configuration", timeout=3).read()
        return True
    except Exception:
        return False


def _need(ok: bool, what: str):
    if not ok:
        if os.environ.get("ADA_REQUIRE_SERVICES") == "1":
            pytest.fail(f"{what} not available (ADA_REQUIRE_SERVICES=1)")
        pytest.skip(f"{what} not available")


@pytest.fixture(scope="session")
def erp_url():
    _need(_keycloak_up(), f"Keycloak at {keycloak.KC_URL} (scripts/keycloak-up.sh)")
    _need((erp.CAP_DIR / "node_modules" / "@sap" / "cds").exists(), "CAP service (npm ci in cap/)")
    with erp.running() as url:
        yield url


@pytest.fixture
def fresh(erp_url):
    erp.reset(erp_url)
    return erp_url
