"""Order statuses."""

STATUSES = ["pending", "paid", "shipped", "cancelled"]
LABELS = {"pending": "Pending", "paid": "Paid", "shipped": "Shipped", "cancelled": "Cancelled"}


def label(status):
    return LABELS[status]
