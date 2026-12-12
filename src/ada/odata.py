"""Small OData V4 client for the CAP sales service (stdlib only). The bearer token comes from a
credential object (see credentials.py) and is fetched per request."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_URL = "http://127.0.0.1:4004/odata/v4/sales"


class ODataError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


class Client:
    def __init__(self, credentials, base_url: str | None = None, timeout: float = 30):
        self.base = (base_url or os.environ.get("ADA_ODATA_URL") or DEFAULT_URL).rstrip("/")
        self.credentials, self.timeout = credentials, timeout

    def request(self, method: str, path: str, params: dict | None = None, body: dict | None = None):
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        headers = {"Authorization": self.credentials.header(), "Accept": "application/json", "Content-Type": "application/json"}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                payload = r.read()
        except urllib.error.HTTPError as e:
            payload = e.read()
            try:
                msg = json.loads(payload)["error"]["message"]
            except Exception:
                msg = payload.decode(errors="replace")[:300]
            raise ODataError(e.code, msg) from None
        return json.loads(payload) if payload else {}

    def query(self, entity: str, **params) -> list[dict]:
        return self.request("GET", f"/{entity}", {f"${k}": v for k, v in params.items()}).get("value", [])

    def action(self, name: str, body: dict) -> dict:
        return self.request("POST", f"/{name}", body=body)


class Basic:
    def __init__(self, user: str, password: str):
        self._h = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def header(self) -> str:
        return self._h


def quote(s: str) -> str:
    """OData string literal."""
    return "'" + str(s).replace("'", "''") + "'"
