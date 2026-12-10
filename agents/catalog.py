"""Helper to read catalog.json, search products, and calculate order totals."""

import json
from pathlib import Path

from agents.config import BASE_DIR, DELIVERY_DHAKA, DELIVERY_OUTSIDE

CATALOG_PATH = BASE_DIR / "catalog.json"


def load_catalog() -> dict:
    """Load the live catalog.json file."""
    if not CATALOG_PATH.exists():
        return {
            "delivery": {
                "inside_dhaka": int(DELIVERY_DHAKA),
                "outside_dhaka": int(DELIVERY_OUTSIDE),
            },
            "products": [],
        }
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def get_catalog_summary(query: str = "") -> str:
    """Return formatted product list (optionally filtered by query) for the AI agent."""
    data = load_catalog()
    q = query.strip().lower()
    lines = []
    for p in data.get("products", []):
        searchable = f"{p.get('id', '')} {p.get('name_bn', '')} {p.get('name_en', '')} {p.get('category', '')}".lower()
        if q and q not in searchable:
            continue
        variants_str = ", ".join(f"{v['size']}: {v['price']} টাকা" for v in p.get("variants", []))
        lines.append(f"- {p['name_bn']} ({p['id']}): {variants_str} | {p.get('description', '')}")

    if not lines and q:
        return get_catalog_summary("")

    delivery = data.get("delivery", {})
    lines.append(
        f"ডেলিভারি চার্জ: ঢাকার ভেতরে {delivery.get('inside_dhaka', 80)} টাকা, "
        f"ঢাকার বাইরে {delivery.get('outside_dhaka', 150)} টাকা।"
    )
    return "\n".join(lines)


def calculate_quote(product_id: str, size: str, quantity: int = 1, area: str = "dhaka") -> dict:
    """Calculate exact subtotal, delivery fee, and grand total from catalog.json."""
    data = load_catalog()
    product = next((p for p in data.get("products", []) if p["id"] == product_id), None)
    if not product:
        return {"error": f"Product '{product_id}' not found in catalog."}

    variant = next(
        (v for v in product.get("variants", []) if v["size"].lower() == size.strip().lower()),
        None,
    )
    if not variant:
        available = ", ".join(v["size"] for v in product.get("variants", []))
        return {"error": f"Size '{size}' not available. Available: {available}"}

    qty = max(1, int(quantity))
    subtotal = int(variant["price"]) * qty
    delivery_cfg = data.get("delivery", {})
    is_dhaka = "dhaka" in area.lower() or "ঢাকা" in area
    delivery_fee = int(delivery_cfg.get("inside_dhaka", 80) if is_dhaka else delivery_cfg.get("outside_dhaka", 150))

    return {
        "product": product["name_bn"],
        "size": variant["size"],
        "unit_price": variant["price"],
        "quantity": qty,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": subtotal + delivery_fee,
        "area": "ঢাকার ভেতরে" if is_dhaka else "ঢাকার বাইরে",
    }
