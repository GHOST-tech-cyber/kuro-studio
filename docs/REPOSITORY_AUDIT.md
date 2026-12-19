# KURO repository audit — 20 December 2026

## Scope and method

Audited the current `kuro/mobile-alpha-foundation` branch in `GHOST-tech-cyber/kuro-studio`. The repository tree contains 67 tracked files across the Python core, Streamlit Creator Studio, native Android app, tests, Gradle configuration, GitHub Actions and phase documentation.

The review covered the source modules for Phases 1–7, the Android command and hand-off paths, the Creator Studio request/upload paths, security-sensitive workflow gates, test coverage and CI configuration. Existing Python and Android test workflows were used as executable regression checks. This is a repository code review and test pass, not a formal penetration test, Android-device test, malware scan or proof of production security.

## Fixes made during this audit

### Phase 1 — task engine and workforce

- Fixed task transition audit events losing the assigned worker ID when the worker was released immediately before the status event was recorded. Pausing, waiting, completing, failing, cancelling and quarantining now record the worker before the reservation is cleared.
- Added regression coverage for the worker ID in the completion event.
- The scheduler remains deterministic and in-memory; it reserves work but does not execute real-world actions.

### Phase 2 — intent routing and app catalogue

- Made app-catalog registration atomic. Previously, an invalid later alias could raise an exception after the app had already been inserted into the app registry, leaving partial state.
- Added input-type checks for app IDs, labels and alias collections.
- Added tests proving invalid registrations do not mutate the catalogue.
- Fixed a built-in catalogue tuple mistake: one-example descriptors used a parenthesised string without a trailing comma, which Python treats as a string. The `_cap` builder now normalises a single string to one example and the registry snapshots the result.

### Phase 3 — runtime gateway

- Reviewed default-deny intent/risk matching, app-ID allow-list enforcement, adapter failure handling and audit redaction. No code change was required in this pass.
- The Python runtime still uses an injected launcher adapter; it is separate from the native Android command handler.

### Phase 4 — memberships, learning and screen help

- Reviewed HTTPS/host validation, price freshness, explicit selection confirmation, stop-before-payment behaviour, exercise guidance and screen-session receipt lifecycle.
- No live membership, media-availability or screen-capture provider is connected. The screen module is a lifecycle contract, not a pixel-capture implementation.

### Phase 5 — capability catalogue and Android foundation

- Fixed a file-type inconsistency: `Program.cs` was listed as a likely entry point but `.cs` was not accepted or identified as C#. The Coding workspace now recognises C# and has a regression test.
- The Android app continues to request only microphone permission after an explicit tap; project files are selected through Android's document picker, not broad storage permission.
- No Internet permission is declared in the Android preview.

### Phase 6 — universal workflow manager

- Fixed a workflow dead-end: health-record workflows could receive local-data permission but had no operation to complete the following permissioned-read step. Added `complete_permissioned_data_read`, which records adapter completion metadata only. The actual platform adapter must do the read after approval and must not pass the health payload into the workflow manager.
- Tightened external hand-offs. Previously, a target URL only needed to share a host with an evidence record. It must now exactly match a fresh evidence URL.
- Evidence freshness is rechecked when a hand-off is proposed and again immediately before execution. Expired evidence blocks the hand-off and consumes the approval rather than silently proceeding.
- Added regression tests for unverified same-host destinations, evidence expiry and the complete local-data workflow.

### Phase 7 — Android app and Creator Studio

- Reviewed case-insensitive command extraction, Amazon Shopping alias selection, explicit-app URL hand-off, fallback behaviour and query parsing from the recent 0.7.1 fix.
- Improved Creator Studio API handling: error paths no longer echo raw request exceptions that may contain API-key query strings.
- YouTube statistics enrichment is now optional; a failure in the second API call no longer discards otherwise valid search results.
- YouTube response structures and video IDs are validated before use, and result titles are rendered as plain text rather than interpolated into Markdown links.
- Clip processing now allow-lists input extensions, rejects empty or over-200-MB inputs, runs FFmpeg without stdin interaction, and reports generic processing errors rather than exposing temporary paths or raw FFmpeg output.
- Creator Studio chat context is bounded to the latest 12 valid messages, 12,000 characters per message and 40,000 characters total. Model responses are checked before text is displayed.
- Thumbnail headlines are bounded to 120 characters.

### Documentation and CI

- Repaired literal newline escape sequences in the README that had rendered multiple rows and bullets as one malformed line.
- Added a repository-wide Python compile step to CI so entry points such as `app.py` are syntax-checked even when not imported by unit tests.
- Added regression coverage alongside each logic change above.

## Remaining limitations — not bugs silently fixed

1. **No connected reasoning model in Android.** The specialist engines currently route requests and return honest provider-unavailable states. They do not yet reason over requests like a full AI assistant.
2. **No live shopping or general research provider.** The Amazon flow prepares and opens a search; it does not scrape listings, verify stock/prices or compare products.
3. **No Python-to-Android workflow bridge.** `kuro_workflow.py` and the Kotlin orchestrator are separate implementations until a reviewed transport contract is added.
4. **No code execution sandbox or patch application.** The Coding workspace imports selected files and makes a local structural inventory. It does not run code, parse whole projects, generate verified patches or write to GitHub.
5. **Health and screen integrations are contracts only.** Health Connect, native permission-scoped data readers, Android MediaProjection and OCR are not connected. The new health workflow completion method is only an adapter acknowledgement.
6. **PRIDE is simulated workforce logic.** Its in-memory agent IDs and rank checks are not authentication or a production security boundary. Never expose those methods as remotely authorized controls without a real identity/permission design.
7. **Creator Studio API integrations are optional.** Gemini and YouTube keys are external provider credentials; quotas, availability and terms depend on those providers. No private YouTube analytics or automatic publishing is included.
8. **No formal security certification.** Tests do not prove absence of vulnerabilities. Dependencies, operating-system behaviour, third-party provider output and Android device-specific link handling still require ongoing review.

## Verification checklist

- Python syntax compilation: added to GitHub Actions; result is pending for this audit commit.
- Full Python unittest suite: runs in GitHub Actions; result is pending for this audit commit.
- Android unit tests and debug APK build: run in GitHub Actions; result is pending for this audit commit.
- Physical Android test: not performed by the audit. The user previously confirmed that KURO 0.7.1's two Amazon commands worked on their phone; the new C# file-type and Python workflow changes still need CI/device regression checks.
