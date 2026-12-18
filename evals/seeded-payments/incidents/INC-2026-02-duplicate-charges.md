# INC-2026-02 — Gateway retries double-charged customers

**Date:** 2026-02-05
**Severity:** S1
**Affected:** 312 customers

## What happened

The payment gateway returned a 503 after accepting a charge. `PaymentGateway.charge`
retried the same request without an idempotency key and without backoff.
Some retries created a second charge. The gateway's 503 looked transient to
the client even though the first request had committed.

## Evidence

`app/payments.py:PaymentGateway.charge` posts the same payload up to five
times and has no idempotency key, delay, or jitter. The incident review found
no test that dropped the first response and asserted a single charge.
