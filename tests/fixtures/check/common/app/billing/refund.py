"""Refunds."""
from app.util.money import round_money


def refund_amount(paid, pct):
    """Refund pct percent of what was paid."""
    return round_money(paid * pct / 100)
