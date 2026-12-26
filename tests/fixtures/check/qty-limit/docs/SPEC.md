# Billing spec (v3)

Later sections override earlier ones when they disagree.

## 1. Money
All amounts are rounded to cents, half away from zero (2.675 -> 2.68, -2.675 -> -2.68, 0.125 -> 0.13).
Every module must use `app.util.money.round_money` for this.

## 2. Discounts
`order_subtotal(order)` = sum of qty*price over the lines, minus the order-level `coupon`, never below zero.

## 3. Shipping (v1)
Orders of 40 or more ship free; otherwise shipping is 4.90.

## 4. Tax
5% on the subtotal after discounts. Shipping is not taxed.

## 5. Refunds
A refund is a percentage of the amount paid, rounded per section 1.

## 6. Shipping (v2, current)
Base fee 4.90. Free when the subtotal after discounts is 50 or more.

## 7. Bulky items
If any line has `"bulky": true`, the shipping fee is 9.90 regardless of the free-shipping rule.
It replaces the base fee; it is not added to it.

## 8. Quantity limit
Each order line may have a quantity from 1 to 10.
