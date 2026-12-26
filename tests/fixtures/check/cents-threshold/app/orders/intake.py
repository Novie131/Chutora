"""Normalize orders coming from the upstream API."""


def normalize(raw):
    """Return the internal order dict for one API payload."""
    return {
        "id": raw["id"],
        "cust_id": raw["cust_id"].strip().upper(),
        "lines": [{"qty": int(l["qty"]), "price": float(l["price"]), "bulky": bool(l.get("bulky"))}
                  for l in raw["lines"]],
        "coupon": float(raw.get("coupon", 0)),
    }
