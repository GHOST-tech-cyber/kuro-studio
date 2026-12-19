# KURO repository audit — 20 December 2026

## Scope and method

Reviewed the `kuro/mobile-alpha-foundation` branch of `GHOST-tech-cyber/kuro-studio`. The repository tree contained 67 tracked files across Python core modules, the Streamlit Creator Studio, native Android sources, tests, Gradle configuration, GitHub Actions and phase documentation.

The review covered Phases 1–7 source modules, Android command and shopping hand-off paths, Creator Studio API and upload processing, permissions and approval flows, storage bounds, tests and CI. This was a source review with executable regression testing. It was not a formal penetration test, malware scan, dependency vulnerability assessment or physical-device retest of every Android feature.

## Fixes made during this audit

### Phase 1 — task engine and scheduler

- Corrected task transition audit ordering so the assigned worker ID is captured before its reservation is released.
- Added strict type checks for task titles, worker IDs, dependency IDs and capability names. Invalid values are rejected rather than silently stringified.
- Added capacity limits to task and worker registries, alongside the existing bounded operational audit log.
- Added regression tests for audit attribution, invalid inputs and capacity limits.

### PRIDE simulated workforce

- Report submission now checks the declared `reports.submit` permission and current system/agent state. An ordinary employee cannot submit a report merely because it knows an agent ID.
- Kernel rank reassignment checks `workforce.reassign` and the actor's current status.
- Recovery cannot restore a quarantined agent directly; the agent must first enter RECOVERY and pass the verification step.
- The simulated system returns to NORMAL only after all agents have left restricted states.
- Report storage and audit history now have explicit capacity limits.
- Added tests for denied reporting, lockdown, quarantine recovery and storage limits.

### Phase 2 — intent router and app catalogue

- Made app-catalog registration atomic. Previously, an invalid later alias could raise after the app had been inserted, leaving partial registry state.
- Added input-type checks for app IDs, display names and alias collections.
- Added tests proving invalid registrations do not mutate the catalogue.

### Phase 3 — policy-checked runtime gateway

- Reviewed default-deny intent/risk matching, app allow-list enforcement, adapter failure handling and audit redaction. No additional source change was required in this pass.
- The Python runtime still uses an injected platform adapter. It remains separate from the native Android command handler.

### Phase 4 — membership, learning and screen help

- Membership plan feature lists are copied into immutable session snapshots. A caller cannot mutate an already reviewed plan by changing its original list.
- Checkout sessions already have a capacity limit; the flow still stops before credentials, terms acceptance or payment.
- Reviewed source URL validation, price freshness, explicit plan confirmation, exercise guidance, screen-session receipt expiry and ephemeral observation handling.
- Screen note storage and consent-receipt use already have explicit limits.

### Phase 5 — capability catalogue and Android foundation

- Fixed a built-in descriptor bug: some one-example entries were written as a parenthesised string without a trailing comma. Python treated each string as an iterable of characters. The catalogue builder now normalises a single string into one example.
- Capability descriptors validate identifiers, domains, titles, purposes, flags, modes, examples and retention labels; mutable mode/example collections are stored as tuple snapshots.
- Fixed a file-type mismatch where `Program.cs` was listed as a likely entry file but `.cs` was not accepted or identified as C#. Added a C# regression test.
- Android requests microphone permission only after an explicit tap. Project files use Android's system document picker; there is no broad storage permission.
- The Android preview has no Internet permission; Amazon search hand-off is delegated to Android/browser apps.

### Phase 6 — universal workflow manager

- Added completion for the permissioned local-data read step. The adapter reports only that the scoped read completed; health data itself is never passed into or retained by the workflow manager.
- Moved local-data permission and read steps before health explanation/planning. KURO must not produce a result from private data before the approved read.
- Added explicit screen-consent and screen-session-start acknowledgement methods. Consent denial cancels the workflow; session start cannot be confirmed before consent. The workflow manager receives no Android projection token, screenshot or OCR payload.
- Tightened external hand-offs: the approved destination must exactly match a fresh evidence URL, not merely share its host.
- Source freshness is checked when a hand-off is proposed and again immediately before execution. Expired or changed evidence blocks the hand-off.
- Added regression tests for same-host unverified URLs, evidence expiry, completed health reads and screen-consent sequencing.

### Phase 7 — Android app and Creator Studio

- Reviewed the 0.7.1 case-insensitive app command extraction, Amazon Shopping alias resolution and Amazon-first URL hand-off with generic browser fallback. The user had already confirmed those two Amazon workflows worked on their phone.
- Creator Studio network errors no longer echo raw request exception strings that could contain API-key query URLs.
- YouTube statistics are optional enrichment; a failure in the second request no longer discards successful search results.
- YouTube response shapes and video IDs are validated before use. Titles are rendered as plain text rather than interpolated into Markdown links.
- Clip processing allow-lists supported extensions, rejects empty and over-200-MB uploads, invokes FFmpeg without stdin interaction, catches process-start failures and avoids exposing raw stderr/temp paths.
- Creator Studio chat context is limited to the latest 12 valid messages, 12,000 characters per message and 40,000 characters total. Model responses are validated before display; thumbnail headlines are bounded.
- Repaired literal newline escapes in the README and added repository-wide Python compilation to CI so the Streamlit entry point is syntax-checked.

## Verification

- **Python compile check:** passed.
- **Full Python regression suite:** **175 tests passed**.
- [KURO Python Tests — run 176](https://github.com/GHOST-tech-cyber/kuro-studio/actions/runs/50553015351).
- **Android unit tests and debug APK packaging:** passed for KURO 0.7.2 sources.
- [KURO Android Build — run 55](https://github.com/GHOST-tech-cyber/kuro-studio/actions/runs/50552130542).
- **APK:** version 0.7.2 debug build, 29,408,033 bytes; SHA-256 `75f0fa90488a13d6b72c8e366d75e6fbbe638e85c8cc16941dc3619ec71cff80`.
- **Physical-device note:** the user confirmed 0.7.1's Amazon app launch and search hand-off worked. Version 0.7.2 passed CI but was not installed and retested on the phone during this audit.

## Remaining limitations — deliberately not described as completed

1. **No connected reasoning model in Android.** Specialist engines route requests and return honest provider-unavailable states; they are not yet a full AI assistant.
2. **No live shopping or general research provider.** Amazon search is a user-approved hand-off. KURO does not yet read listings, verify stock/prices or compare products automatically.
3. **No Python-to-Android workflow bridge.** `kuro_workflow.py` and the Kotlin orchestrator remain separate until a reviewed, versioned transport contract is implemented.
4. **Coding is not yet an autonomous coding agent.** The local workspace imports selected files and makes a structural inventory. It does not provide model reasoning, AST/language-server diagnostics, patch generation, isolated execution or GitHub writes.
5. **Health and screen integrations remain contracts.** Health Connect, native permission-scoped data readers, Android MediaProjection and OCR are not connected. The new completion methods only define what a future native adapter must acknowledge.
6. **PRIDE remains simulated workforce logic.** In-memory agent IDs and permission checks are not production authentication. Do not expose them as a remotely authorized control plane.
7. **Creator Studio API integrations are optional.** Gemini and YouTube keys are external credentials; quotas, availability and terms depend on those providers. No private YouTube analytics or automatic publishing is included.
8. **No formal security certification.** Unit tests do not prove vulnerabilities are absent. Dependencies, OS behaviour, provider output and device-specific deep links require ongoing review.
