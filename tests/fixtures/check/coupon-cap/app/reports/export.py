"""CSV export of orders."""
from app.billing.discounts import order_subtotal

COLUMNS = ["id", "cust_id", "subtotal", "discount"]


def export_rows(orders):
    rows = [",".join(COLUMNS)]
    for o in orders:
        goods = sum(l["qty"] * l["price"] for l in o["lines"])
        discount = min(o.get("coupon", 0), goods)
        rows.append(f"{o['id']},{o['cust_id']},{order_subtotal(o):.2f},{discount:.2f}")
    return rows
