# INC-2025-09 — Confirmations returned success without receipts

**Date:** 2025-09-11
**Severity:** S3
**Affected:** 80 orders

## What happened

The receipt mailer returned 500s for 80 orders. `OrderService.confirm` marked
the order confirmed, swallowed the mail exception, and returned success. The
orders were otherwise correct, but customers did not receive receipts and
support had no alert for receipt failures.

## Evidence

`app/orders.py:OrderService.confirm` wraps `send_receipt` in a bare
`except Exception: pass` and still returns `{"status": "confirmed"}`.
