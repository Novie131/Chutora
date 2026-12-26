"""Invoices."""
from app.billing.discounts import order_subtotal
from app.util.money import round_money

TAX_RATE = 0.05


def invoice_total(order):
    """Subtotal after discounts plus tax, rounded to cents."""
    subtotal = order_subtotal(order)
    return round_money(subtotal * (1 + TAX_RATE))
