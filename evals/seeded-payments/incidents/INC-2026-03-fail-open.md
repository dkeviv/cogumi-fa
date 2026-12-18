# INC-2026-03 — Role-store outage allowed unauthorized invoice reads

**Date:** 2026-03-19
**Severity:** S1
**Affected:** 2 tenants during a 6-minute role-store outage

## What happened

During a role-store outage, `Authorizer.can_view_invoice` caught the exception
and returned `True`. Users without the `billing.read` permission could open
invoice screens. Two customer support sessions reached invoices they should
not have been able to open.

## Evidence

`app/authz.py:Authorizer.can_view_invoice` has an `except Exception: return True`
that explicitly fails open.
