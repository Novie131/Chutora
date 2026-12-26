"""Quick quotes for the storefront, in integer cents."""

TAX_BPS = 500  # basis points


def quote_cents(gross_cents):
    """Price including tax, in cents, half up."""
    return gross_cents + (gross_cents * TAX_BPS + 5_000) // 10_000
