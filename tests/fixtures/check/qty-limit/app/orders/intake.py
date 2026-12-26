"""Normalize orders coming from the upstream API."""

MAX_QTY = 10


def normalize(raw):
    """Return the internal order dict for one API payload."""
    lines = []
    for l in raw["lines"]:
        qty = int(l["qty"])
        if not 1 <= qty <= MAX_QTY:
            raise ValueError(f"bad quantity {qty}")
        lines.append({"qty": qty, "price": float(l["price"]), "bulky": bool(l.get("bulky"))})
    return {
        "id": raw["id"],
        "cust_id": raw["cust_id"].strip().upper(),
        "lines": lines,
        "coupon": float(raw.get("coupon", 0)),
    }
