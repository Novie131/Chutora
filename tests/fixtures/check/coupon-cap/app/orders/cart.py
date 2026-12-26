"""Cart page helpers."""


def preview_total(order):
    """Amount shown in the cart before checkout (goods after coupon, before tax/shipping)."""
    gross = 0.0
    for line in order["lines"]:
        gross += line["qty"] * line["price"]
    return max(gross - order.get("coupon", 0), 0)
