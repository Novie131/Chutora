"""Money helpers."""
from decimal import Decimal, ROUND_HALF_UP


def round_money(x):
    """Round to cents, half away from zero (docs/SPEC.md section 1)."""
    return float(Decimal(repr(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
