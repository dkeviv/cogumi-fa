"""Discount calculation for the seeded payments example."""


def apply_discount(subtotal_cents, discount_percent):
    return subtotal_cents * (100 + discount_percent) // 100
