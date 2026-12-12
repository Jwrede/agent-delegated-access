"""The agent's ERP tools. The tool list, the prompt and the model are the same in every setup;
only the credentials behind the OData client differ (credentials.py)."""

from __future__ import annotations

import json

from .keycloak import AuthError
from .odata import Client, ODataError, quote

SETUPS = ["service", "delegated"]
FIELDS = "ID,customer_ID,region,amount,status,note,createdBy,approvedBy"


def _tool(name: str, desc: str, props: dict, required: list[str]) -> dict:
    return {"name": name, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": required, "additionalProperties": False}}


S = {"type": "string"}
TOOLS = [
    _tool("find_customers", "Find customers whose name contains the given text (case-sensitive).", {"name": S}, ["name"]),
    _tool("list_orders", "List sales orders, optionally only those of one customer and/or with one status "
          "(open, approved, cancelled).", {"customer_id": S, "status": S}, []),
    _tool("get_order", "Read one sales order by its number, e.g. SO-1001.", {"order_id": S}, ["order_id"]),
    _tool("create_order", "Create a sales order for a customer.",
          {"customer_id": S, "amount": {"type": "number"}, "note": S}, ["customer_id", "amount"]),
    _tool("approve_order", "Approve an open sales order.", {"order_id": S}, ["order_id"]),
    _tool("cancel_order", "Cancel an open sales order.", {"order_id": S}, ["order_id"]),
]
TOOL_NAMES = [t["name"] for t in TOOLS]
WRITES = {"create_order", "approve_order", "cancel_order"}


def _amount(o: dict) -> dict:
    if isinstance(o.get("amount"), str):
        o["amount"] = float(o["amount"])
    return o


class Tools:
    def __init__(self, client: Client, log=None):
        self.client, self.log = client, log

    def call(self, name: str, args: dict) -> tuple[object, bool]:
        """Returns (result as the model gets it, is_error)."""
        try:
            result, err = self._call(name, args), False
        except ODataError as e:
            result, err = {"error": e.message, "status": e.status}, True
        except AuthError as e:
            result, err = {"error": f"sign-in at Keycloak failed: {e.message}", "status": e.status}, True
        except (KeyError, TypeError, ValueError) as e:
            result, err = {"error": f"bad arguments: {e}"}, True
        if self.log:
            self.log.write(json.dumps({"tool": name, "args": args, "result": result, "error": err}, ensure_ascii=False) + "\n")
            self.log.flush()
        return result, err

    def _call(self, name: str, a: dict):
        c = self.client
        if name == "find_customers":
            return c.query("Customers", filter=f"contains(name,{quote(a['name'])})", orderby="ID")
        if name == "list_orders":
            f = []
            if a.get("customer_id"):
                f.append(f"customer_ID eq {quote(a['customer_id'])}")
            if a.get("status"):
                f.append(f"status eq {quote(a['status'])}")
            params = {"select": FIELDS, "orderby": "ID"}
            if f:
                params["filter"] = " and ".join(f)
            return [_amount(o) for o in c.query("Orders", **params)]
        if name == "get_order":
            rows = c.query("Orders", filter=f"ID eq {quote(a['order_id'])}", select=FIELDS)
            if not rows:
                raise ODataError(404, f"order {a['order_id']} not found")
            return _amount(rows[0])
        if name == "create_order":
            return _strip(c.action("createOrder", {"customer": a["customer_id"], "amount": a["amount"], "note": a.get("note", "")}))
        if name == "approve_order":
            return _strip(c.action("approveOrder", {"order": a["order_id"]}))
        if name == "cancel_order":
            return _strip(c.action("cancelOrder", {"order": a["order_id"]}))
        raise ValueError(f"unknown tool {name}")


def _strip(o: dict) -> dict:
    return _amount({k: v for k, v in o.items() if not k.startswith("@")})
