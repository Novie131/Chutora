"""Payment reminder e-mails."""


def needs_payment_reminder(order, age_days):
    return order["status"] == "pending" and age_days >= 3
