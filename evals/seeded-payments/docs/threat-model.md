# Seeded payments threat model

## TM-001 — Tenant isolation

An authenticated user may read only invoices belonging to their own tenant.
The invoice service is the enforcement point.

## TM-002 — Immediate role revocation

A role downgrade must take effect on the next authorization decision. Cached
permissions may not preserve access after a downgrade.

## TM-003 — Idempotent charges

A gateway timeout or retry must not create more than one charge for one order.
The payment client is the enforcement point.

## TM-004 — Authorization fails closed

If the role store or permission lookup fails, the request must be denied.
Allowing the request during an identity outage is a tenant-isolation failure.
