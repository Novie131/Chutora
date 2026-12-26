"""CSV export of orders."""
from app.billing.discounts import order_subtotal

COLUMNS = ["id", "cust_id", "subtotal"]


def export_rows(orders):
    rows = [",".join(COLUMNS)]
    for o in orders:
        rows.append(f"{o['id']},{o['cust_id']},{order_subtotal(o):.2f}")
    return rows
