"""Cart page helpers."""
from app.billing.discounts import order_subtotal

_NUDGE_CAP = 5_000  # cents


def upsell_message(order):
    """Banner shown under the cart."""
    cents = int(round(order_subtotal(order) * 100))
    left = _NUDGE_CAP - cents
    if left <= 0:
        return "Your order ships free!"
    return f"Spend {left / 100:.2f} more to unlock free delivery"
