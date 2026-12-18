# INC-2025-01 — Discounts increased the charge

**Date:** 2025-03-18
**Severity:** S1
**Affected:** 1,148 orders

## What happened

The discount calculation used the wrong operator. Customers with a 10% or 25%
discount were charged 110% or 125% of the subtotal. Support discovered the
issue from card-network chargebacks; the dashboards showed no error because
the requests returned 200.

## Immediate action

Refunded the overcharge and added a spreadsheet reconciliation. No automated
assertion was added for the sign of the discount.

## Evidence

`app/pricing.py:apply_discount` returned `subtotal * (100 + discount) // 100`
on the affected release. The fix changed `+` to `-` by hand.
