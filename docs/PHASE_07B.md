# KURO Phase 7B — Central Orchestrator and Specialist Engine Foundation

## Goal

Introduce one central Android-side orchestration layer with replaceable specialist engines. This is a deterministic, offline foundation; it does not claim to be an AI model or a live provider.

## Architecture

- `KuroCommandRequest`: bounded, per-command input plus the selected domain.
- `KuroIntentRouter`: transparent priority routing for app navigation, shopping, coding, research, learning, productivity and everyday domains.
- A dedicated Coding area is available in the Android domain selector; selecting it routes open-ended development requests to the Coding Engine.
- `KuroSafetyGate`: checks consequential actions before any specialist receives a request.
- `KuroEngineRegistry`: unique engine IDs and exactly one registered owner for each supported intent.
- `KuroOrchestrator`: applies validation, safety, routing and engine dispatch in one path.
- Specialist engines: Device, Shopping, Coding, Research, Learning, Productivity, Everyday Guidance and General.

## Safety and privacy

- The core processes one command at a time and stores no request history.
- No engine can perform an external side effect by itself.
- Shopping results that prepare an Amazon search remain an explicit, separate user-approved Android hand-off.
- Cart additions, purchases, payments, terms acceptance, destructive device actions and money transfers are blocked in this preview.
- Device side effects remain in the native Android action gateway.
- Unknown requests ask for clarification instead of guessing.

## Current engine capability

- Device and Productivity engines return control to the existing native app/task handlers.
- Shopping can prepare the existing Amazon India/US search hand-off; live listing research and comparisons are not connected.
- Coding recognises code-generation, review, refactoring and debugging requests, but no reasoning model or isolated code runner is connected yet.
- Research, Learning and Everyday Guidance have routing contracts but no live reasoning/provider adapters yet.
- The existing Python Phase 6 workflow manager remains a separate module; this milestone does not embed Python into Android or claim a Python-to-Kotlin bridge.

## Verification

Run the Android unit suite with:

```bash
gradle --no-daemon -p android-app testDebugUnitTest
```

The tests cover exact multi-step shopping routing, plain app launches, domain selection, coding/research/learning routing, safety blocks, clarification and engine registration.

## Next work

1. Add free-first, source-backed research adapters behind provider interfaces.
2. Add a coding workflow with structured context, generated patch proposals, isolated tests and explicit approval before repository writes.
3. Add a verified transport contract to align Android workflow states with the Python Phase 6 workflow manager without silently duplicating authority.
4. Design the new KURO visual identity and richer dashboard.
