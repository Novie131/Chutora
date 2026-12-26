"""Warehouse dispatch rules."""


def can_ship(order):
    return order.get("status") not in ("pending", "cancelled")
