# KURO Phase 3 — Policy-Checked Runtime Gateway

## Goal
Connect natural-language intent plans to the task engine through a small, default-deny gateway.

## Supported operations
- `create task: ...` creates an in-memory task record.
- `show my tasks` / `list tasks` returns task records.
- `open <allow-listed app>` can call an explicitly injected platform launcher adapter. Without an adapter, it returns `ADAPTER_UNAVAILABLE` and does not try another method.

## Security controls
- Every plan is checked against an explicit intent + risk allow-list.
- Ambiguous requests require clarification.
- Unknown, external, destructive, unsupported and mismatched plans are denied.
- App launches must use an exact app ID present in the app catalog.
- The runtime never invokes a shell, evaluates code, or attempts a fallback launch method.
- Handler exception details are not returned or recorded.
- Bounded runtime audit events store intent/status/reason codes only; raw commands and task titles are excluded.
- The app launcher is an injected interface. The current repository does not yet include a real Android or Windows launcher.

## Privacy and limitations
- Task records and runtime events are in memory and disappear when the process exits.
- This is a prototype policy gateway, not a production security boundary. A future Android/Windows adapter must enforce OS permissions and re-check authorization at the point of action.
- High-impact external or destructive operations are not supported. A confirmation flag alone does not make an unsupported action executable.

## Local tests
```bash
python -m unittest -v test_kuro_runtime.py
```
