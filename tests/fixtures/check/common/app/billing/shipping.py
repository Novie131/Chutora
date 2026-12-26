"""Shipping fees."""
from app.billing.discounts import order_subtotal

BASE_FEE = 4.90
BULKY_FEE = 9.90
FREE_AT = 50.0


def shipping_fee(order):
    """Shipping fee for an order, per docs/SPEC.md."""
    if any(line.get("bulky") for line in order["lines"]):
        return BULKY_FEE
    return 0.0 if order_subtotal(order) >= FREE_AT else BASE_FEE
