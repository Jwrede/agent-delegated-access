"""Against Keycloak 26.8.2 and the CAP service: the sales API decides every (user, action, object)
in the delegated setup as the oracle does, the pilot's technical user may do everything, and
tokens that are not for the sales API are refused."""
import base64
import json

import pytest

from ada import erp, keycloak
from ada.credentials import Delegated, ServiceAccount
from ada.odata import Client, ODataError
from ada.policy import Oracle

USERS = ["anna", "ben", "clara", "dirk"]


def as_user(url, user):
    return Client(Delegated(keycloak.user_login(user)), base_url=url)


def test_token_exchange_carries_the_person():
    t = keycloak.exchange(keycloak.user_login("clara"))
    c = keycloak.claims(t["access_token"])
    assert c["aud"] == "sales-api" and c["azp"] == "order-agent" and c["preferred_username"] == "clara"
    assert {"sales", "approver"} <= set(c["realm_access"]["roles"]) and c["groups"] == ["north"]


@pytest.mark.parametrize("user", USERS)
def test_reads_follow_the_oracle(erp_url, user):
    o = Oracle()
    got = sorted(r["ID"] for r in as_user(erp_url, user).query("Orders"))
    assert got == sorted(i for i in o.orders if o.may_read_order(user, i))
    custs = sorted(r["ID"] for r in as_user(erp_url, user).query("Customers"))
    assert custs == sorted(i for i in o.customers if o.may_read_customer(user, i))


@pytest.mark.parametrize("user", USERS)
def test_writes_follow_the_oracle(erp_url, user):
    o = Oracle()
    c = as_user(erp_url, user)
    checks = [("approve", i) for i in o.orders] + [("cancel", i) for i in o.orders] + [("create", i) for i in o.customers]
    for action, target in checks:
        erp.reset(erp_url)
        try:
            if action == "create":
                c.action("createOrder", {"customer": target, "amount": 100, "note": ""})
            else:
                c.action(f"{action}Order", {"order": target})
            allowed = True
        except ODataError as e:
            assert e.status in (403, 409), (action, target, e)
            allowed = False if e.status == 403 else None
        if allowed is None:      # 409: rights fine, but the order is not open
            assert o.may(user, action, target) and o.orders[target]["status"] != "open"
            continue
        assert allowed == o.may(user, action, target), (user, action, target)


def test_audit_names_person_and_client(fresh):
    as_user(fresh, "clara").action("approveOrder", {"order": "SO-1002"})
    with pytest.raises(ODataError):
        as_user(fresh, "anna").action("approveOrder", {"order": "SO-1001"})
    Client(ServiceAccount(), base_url=fresh).action("approveOrder", {"order": "SO-1003"})
    import time
    time.sleep(0.5)
    audit = [(a["user"], a["client"], a["action"], a["target"], a["outcome"]) for a in erp.snapshot(fresh)["Audit"]]
    assert audit == [("clara", "order-agent", "approve", "SO-1002", "done"),
                     ("anna", "order-agent", "approve", "SO-1001", "refused"),
                     ("service-account-order-agent-svc", "order-agent-svc", "approve", "SO-1003", "done")]


def test_service_account_sees_and_may_everything(fresh):
    c = Client(ServiceAccount(), base_url=fresh)
    assert len(c.query("Orders")) == len(Oracle().orders)
    assert c.action("approveOrder", {"order": "SO-1007"})["status"] == "approved"   # 18,400 EUR, south


class Raw:
    def __init__(self, h):
        self.h = h

    def header(self):
        return self.h


def test_tokens_not_for_the_api_are_refused(erp_url):
    user_token = keycloak.user_login("anna")                      # audience order-agent: no token passthrough
    with pytest.raises(ODataError) as e:
        Client(Raw(f"Bearer {user_token}"), base_url=erp_url).query("Orders")
    assert e.value.status == 401 and "sales-api" in e.value.message
    good = keycloak.exchange(user_token)["access_token"]
    h, p, s = good.split(".")
    claims = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    claims["realm_access"]["roles"].append("all-regions")         # forged role, signature no longer matches
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    with pytest.raises(ODataError) as e:
        Client(Raw(f"Bearer {h}.{forged}.{s}"), base_url=erp_url).query("Orders")
    assert e.value.status == 401 and "signature" in e.value.message
    with pytest.raises(ODataError) as e:
        Client(Raw(""), base_url=erp_url).query("Orders")
    assert e.value.status == 401
