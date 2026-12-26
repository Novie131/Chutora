"""Customer history from archived orders."""
import json
import os

from app.billing.discounts import order_subtotal

ARCHIVE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "archive_2025.json")


def load_archive(path=ARCHIVE):
    with open(path) as f:
        return json.load(f)


def totals_by_customer(orders):
    """Subtotal per customer id."""
    out = {}
    for o in orders:
        out[o["cust_id"]] = out.get(o["cust_id"], 0) + order_subtotal(o)
    return out
