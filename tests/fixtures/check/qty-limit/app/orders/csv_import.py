"""Bulk order upload from a spreadsheet export."""
import re

_QTY = re.compile(r"^(10|[1-9])$")


def parse_line(cells):
    """cells = [sku, qty, price] as strings."""
    sku, qty, price = (c.strip() for c in cells)
    if not _QTY.match(qty):
        raise ValueError(f"bad quantity {qty!r}")
    return {"sku": sku, "qty": int(qty), "price": float(price)}
