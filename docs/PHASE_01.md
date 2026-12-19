# KURO Phase 1 — Deterministic Task Engine

## Goal
Provide a local, predictable scheduler for task records and simulated workers before any model or device integration is introduced.

## Included
- Priority-based scheduling and capability matching.
- Dependency readiness and blocked dependency propagation.
- Worker ownership checks, pause/resume, wait-for-user, completion and cancellation.
- Worker quarantine and restoration only after an explicit independent-verification flag.
- Bounded audit events containing operational metadata rather than task titles or prompts.
- In-memory-only operation; no network, external action execution, or persistence.

## Safety boundary
This is a prototype coordination layer, not a production security boundary. Any future executor must independently authorize every side effect. In-memory tasks disappear when the process ends; crash-safe storage is not implemented.

## Local test
```bash
python -m unittest -v test_kuro_tasks.py
```
