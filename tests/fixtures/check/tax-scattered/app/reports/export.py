"""CSV export of orders."""
from app.billing.discounts import order_subtotal

COLUMNS = ["id", "cust_id", "subtotal", "tax"]


def export_rows(orders):
    rows = [",".join(COLUMNS)]
    for o in orders:
        sub = order_subtotal(o)
        rows.append(f"{o['id']},{o['cust_id']},{sub:.2f},{sub / 20:.2f}")
    return rows
