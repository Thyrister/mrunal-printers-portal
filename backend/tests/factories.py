"""API-level builders for test data."""
from typing import Any

import httpx

ORDER_DATE = "2026-11-24T00:00:00Z"


def ok(resp: httpx.Response, status: int = 200) -> Any:
    assert resp.status_code == status, f"{resp.request.method} {resp.request.url} -> {resp.status_code}: {resp.text}"
    return resp.json() if resp.content else None


async def customer(c: httpx.AsyncClient, name: str = "Acme Pharma") -> dict:
    return ok(await c.post("/customers", json={"name": name}), 201)


async def material(c: httpx.AsyncClient, name: str = "Duplex 300", unit: str = "Sheets", stock: float = 0) -> dict:
    return ok(await c.post("/inventory", json={"name": name, "unit": unit, "current_stock": stock}), 201)


async def supplier(c: httpx.AsyncClient, material_ids: list[int], name: str = "Paper House") -> dict:
    body = {"name": name, "city": "Pune", "phone": "9876543210", "material_ids": material_ids}
    return ok(await c.post("/suppliers", json=body), 201)


def sale_payload(customer_id: int, **overrides: Any) -> dict:
    payload = {
        "order_type": "sale",
        "customer_id": customer_id,
        "order_date": ORDER_DATE,
        "job_name": "Paracetamol 10s",
        "job_description": "Blister card",
        "printing": "4+0",
        "printing_front": 4,
        "printing_back": 0,
        "surface_finishing": ["lamination"],
        "punching": ["none"],
        "pasting": ["none"],
        "hsl_coating": ["Water Based"],
        "billing_options": ["without_gst"],
        "tax_rate": 0,
        "paper_type": "Art Card",
        "gsm": 300,
        "ups": 2,
        "qty": 1000,
        "rate": 2.5,
    }
    payload.update(overrides)
    return payload


async def confirmed_sale(c: httpx.AsyncClient, **overrides: Any) -> dict:
    cust = await customer(c)
    order = ok(await c.post("/orders", json=sale_payload(cust["id"], **overrides)), 201)
    return ok(await c.post(f"/orders/{order['id']}/confirm"))


async def job(c: httpx.AsyncClient, wastage_allowance: int = 0, materials: list[dict] | None = None, **overrides: Any) -> dict:
    order = await confirmed_sale(c, **overrides)
    body: dict = {"order_id": order["id"], "date": ORDER_DATE, "wastage_allowance": wastage_allowance}
    if materials is not None:
        body["materials"] = materials
    return ok(await c.post("/jobs", json=body), 201)


async def purchase_order(c: httpx.AsyncClient, qty: float = 100, unit_price: float = 10) -> tuple[dict, dict]:
    mat = await material(c)
    sup = await supplier(c, [mat["id"]])
    po = ok(
        await c.post(
            "/orders",
            json={
                "order_type": "purchase",
                "supplier_id": sup["id"],
                "order_date": ORDER_DATE,
                "billing_options": ["without_gst"],
                "tax_rate": 0,
                "items": [{"material_id": mat["id"], "quantity": qty, "unit_price": unit_price}],
            },
        ),
        201,
    )
    return po, mat
