"""Happy-path tests. They do not exercise the seeded failure paths."""

from app.pricing import apply_discount


def test_zero_percent_discount_is_a_no_op():
    assert apply_discount(1000, 0) == 1000
