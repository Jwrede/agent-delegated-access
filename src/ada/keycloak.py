"""Keycloak (realm acme) as the identity provider: user login, OAuth 2.0 Token Exchange (RFC 8693),
client credentials, and the admin REST calls the revocation measurement uses. Stdlib only."""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

KC_URL = os.environ.get("ADA_KEYCLOAK_URL", "http://127.0.0.1:18080").rstrip("/")
REALM = "acme"
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN = "urn:ietf:params:oauth:token-type:access_token"

# Test realm keycloak/acme-realm.json; these secrets exist only there.
CLIENTS = {
    "order-agent": os.environ.get("ADA_AGENT_SECRET", "order-agent-dev-secret"),
    "order-agent-svc": os.environ.get("ADA_SVC_SECRET", "order-agent-svc-dev-secret"),
}


class AuthError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def _post(path: str, data: dict, base: str | None = None) -> dict:
    url = f"{base or KC_URL}/realms/{REALM}/protocol/openid-connect/{path}"
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            msg = json.loads(body).get("error_description") or json.loads(body).get("error")
        except Exception:
            msg = body[:200]
        raise AuthError(e.code, msg) from None


def claims(token: str) -> dict:
    p = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


def user_login(username: str, password: str | None = None, base: str | None = None) -> str:
    """Access token of a person signed in at the chat front end (client agent-chat, audience order-agent).
    In the test realm via the password grant; a real front end uses the authorization code flow with PKCE."""
    pw = password if password is not None else f"{username}-dev-pw"
    return _post("token", {"grant_type": "password", "client_id": "agent-chat", "username": username, "password": pw,
                           "scope": "openid"}, base)["access_token"]


def exchange(subject_token: str, audience: str = "sales-api", base: str | None = None) -> dict:
    """RFC 8693: the MCP server (client order-agent) trades the user's token for one the sales API accepts.
    The new token carries the user's identity and roles, azp=order-agent, aud=sales-api."""
    return _post("token", {"grant_type": TOKEN_EXCHANGE, "client_id": "order-agent", "client_secret": CLIENTS["order-agent"],
                           "subject_token": subject_token, "subject_token_type": ACCESS_TOKEN, "audience": audience,
                           "requested_token_type": ACCESS_TOKEN}, base)


def service_token(base: str | None = None) -> dict:
    """Client credentials of the pilot's technical user order-agent-svc."""
    return _post("token", {"grant_type": "client_credentials", "client_id": "order-agent-svc",
                           "client_secret": CLIENTS["order-agent-svc"]}, base)


class Admin:
    """Admin REST API (master realm admin from the dev container)."""

    def __init__(self, base: str | None = None, user: str = "admin", password: str = "admin"):
        self.base = base or KC_URL
        self.user, self.password = user, password
        self._token, self._exp = "", 0.0

    def _auth(self) -> str:
        if time.time() > self._exp:
            req = urllib.request.Request(f"{self.base}/realms/master/protocol/openid-connect/token", method="POST",
                                         data=urllib.parse.urlencode({"grant_type": "password", "client_id": "admin-cli",
                                                                      "username": self.user, "password": self.password}).encode())
            with urllib.request.urlopen(req, timeout=15) as r:
                t = json.loads(r.read())
            self._token, self._exp = t["access_token"], time.time() + t["expires_in"] - 10
        return self._token

    def call(self, method: str, path: str, body=None):
        req = urllib.request.Request(f"{self.base}/admin/realms/{REALM}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {self._auth()}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            loc = r.headers.get("Location")
        return json.loads(raw) if raw else loc

    def user_id(self, username: str) -> str:
        return self.call("GET", f"/users?exact=true&username={urllib.parse.quote(username)}")[0]["id"]

    def create_user(self, username: str, roles: list[str], group: str) -> str:
        self.call("POST", "/users", {"username": username, "enabled": True, "email": f"{username}@acme.example",
                                     "emailVerified": True, "firstName": username, "lastName": "Probe",
                                     "credentials": [{"type": "password", "value": f"{username}-dev-pw", "temporary": False}]})
        uid = self.user_id(username)
        self.call("POST", f"/users/{uid}/role-mappings/realm", [self.call("GET", f"/roles/{r}") for r in roles])
        gid = next(g["id"] for g in self.call("GET", "/groups") if g["name"] == group)
        self.call("PUT", f"/users/{uid}/groups/{gid}")
        return uid

    def delete_user(self, username: str) -> None:
        try:
            self.call("DELETE", f"/users/{self.user_id(username)}")
        except (IndexError, urllib.error.HTTPError):
            pass

    def remove_role(self, uid: str, role: str) -> None:
        self.call("DELETE", f"/users/{uid}/role-mappings/realm", [self.call("GET", f"/roles/{role}")])

    def disable(self, uid: str) -> None:
        u = self.call("GET", f"/users/{uid}")
        u["enabled"] = False
        self.call("PUT", f"/users/{uid}", u)

    def logout(self, uid: str) -> None:
        self.call("POST", f"/users/{uid}/logout")

    def set_lifespan(self, seconds: int) -> None:
        r = self.call("GET", "")
        r["accessTokenLifespan"] = seconds
        self.call("PUT", "", r)
