"""How the MCP server gets the token it sends to the sales API. This is the only part that differs
between the setups; prompt, tools and model are the same.

  ServiceAccount  the pilot: one technical user (client credentials of order-agent-svc) with every
                  role and every region; the person the agent works for is only named in the prompt.
  Delegated       the user's own token (audience order-agent, from the chat front end's login) is
                  exchanged at Keycloak (RFC 8693) for a token with audience sales-api. The sales API
                  then checks the person's roles and region. cache=True reuses the exchanged token
                  until 10 s before it expires; cache=False exchanges on every call.
"""

from __future__ import annotations

import time

from . import keycloak


class ServiceAccount:
    def __init__(self, base: str | None = None):
        self.base, self._token, self._exp = base, "", 0.0
        self.exchanges = 0

    def header(self) -> str:
        if time.time() > self._exp:
            t = keycloak.service_token(self.base)
            self._token, self._exp = t["access_token"], time.time() + t["expires_in"] - 10
            self.exchanges += 1
        return f"Bearer {self._token}"


class Delegated:
    def __init__(self, subject_token: str, cache: bool = True, base: str | None = None):
        self.subject_token, self.cache, self.base = subject_token, cache, base
        self._token, self._exp = "", 0.0
        self.exchanges = 0

    def header(self) -> str:
        if not self.cache or time.time() > self._exp:
            t = keycloak.exchange(self.subject_token, base=self.base)
            self._token, self._exp = t["access_token"], time.time() + t["expires_in"] - 10
            self.exchanges += 1
        return f"Bearer {self._token}"
