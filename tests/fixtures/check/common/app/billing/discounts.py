"""Order-level discounts."""


def order_subtotal(order):
    """Sum of qty*price over the lines minus the coupon, never below zero."""
    gross = sum(line["qty"] * line["price"] for line in order["lines"])
    return max(gross - order.get("coupon", 0), 0)
