# INC-2025-04 — Downgraded users kept billing access

**Date:** 2025-07-02
**Severity:** S1
**Affected:** 3 users, 40 minutes

## What happened

A finance user was downgraded from billing administrator to viewer. The
`roles` table was updated, but the in-process permission cache was never
invalidated. The user retained access for 40 minutes until a deploy restarted
the worker.

## Evidence

`app/roles.py:RoleCache.set_role` updates the database and returns without
deleting the cache entry. `RoleCache.permissions` reads the cached tuple first.
