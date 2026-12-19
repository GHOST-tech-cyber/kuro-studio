# KURO Product and Engineering Roadmap

## Product direction

KURO should become one personal assistant with a shared core, specialised software engines and replaceable providers. Engines are modules with different tools and policies, not 50 independent models or 50 paid subscriptions.

Permanent engineering rules:
- Free-first; no mandatory paid API or subscription.
- Privacy-first, ephemeral by default, minimum permissions and no hidden retention.
- Show sources and uncertainty; never invent a completed search or action.
- Require explicit approval for external or consequential actions.
- Build Android mobile-first, while keeping shared logic portable for a future Windows companion.
- Keep deterministic safety checks independent from whichever reasoning model is plugged in.

## Recommended sequence

### P0 — Stabilise the foundation

- Keep Python and Android regression suites green on every code change.
- Add dependency vulnerability scanning and automated dependency-update review.
- Keep input, workflow, task, report and audit retention bounded.
- Preserve a clear boundary between the Python workflow manager and Kotlin Android orchestrator until a versioned bridge is designed.
- Add end-to-end contract tests for complex requests, permission denial, adapter failure, expiry and app hand-off.

### P1 — Shared intelligence bridge

- Design a versioned request/response contract for Android and Python workflow states.
- Use one source of truth for approval, cancellation, expiry and final action status.
- Add a transport adapter that works on-device first; do not assume a cloud server or paid API.
- Keep a deterministic fallback when a reasoning provider is unavailable.
- Add session-scoped context with visible clear controls, redaction and size limits.

### P2 — Real research capabilities

- Define provider interfaces for web research, products, media availability, local information and travel.
- Start with read-only providers and free/public sources where reliable.
- Each result should carry source URL, publisher, retrieval time, region and freshness status.
- Treat page text and search results as untrusted input, not instructions.
- Compare only after enough evidence exists; distinguish verified facts, estimates and missing data.
- Keep Amazon search hand-off as a fallback until a trustworthy read-only product provider is connected.

### P3 — Full Coding Engine

- Add read-only GitHub repository import with explicit repository selection and bounded file count/size.
- Exclude secrets, binary assets, generated folders and dependency caches by default; warn about possible credentials.
- Build a project map: languages, entry points, dependencies, build commands, tests and cross-file references.
- Connect an optional reasoning provider behind a provider interface. Free/local options first; a bring-your-own-key option only if needed.
- Produce reviewable patch/diff proposals; never silently alter a repository.
- Run tests in an isolated, resource-limited environment. Never execute untrusted repository code directly inside the Android app process.
- Require a separate approval for branch creation, file writes, commits or pull requests.

### P4 — KURO identity and interface

- Design an original KURO logo, app icon, splash screen and consistent visual language.
- Improve dashboard hierarchy, engine/status cards, workflow progress and result/source cards.
- Add accessible typography, contrast, touch targets, responsive layouts, subtle animation and clear empty/error/loading states.
- Keep a focused command screen; do not crowd the home screen with every engine.
- Add inspectable workflow history only when the user chooses to keep it; ephemeral remains the default.

### P5 — Voice, screen and device integration

- Add push-to-talk and local speech first; let the user review transcripts before execution.
- Integrate Android MediaProjection with fresh system consent for every session, clear start/stop controls and no capture after revocation.
- Add on-device OCR where feasible; never send screenshots or extracted text to an external provider without separate visible approval.
- Add Health Connect only after a purpose-specific permission screen and narrow read adapter are implemented.
- Keep arbitrary taps, sending messages, deleting files, purchases and payments outside autonomous action scope.

### P6 — Windows companion

- Reuse portable request schemas, workflow rules and provider contracts.
- Build a Windows shell only after the shared core and consent model are stable.
- Separate OS-specific actions into adapters, with permissions checked again at the moment of action.

## Engine strategy

Start with a practical specialist set:
1. General reasoning and clarification
2. Research and evidence
3. Shopping and product comparison
4. Coding and project understanding
5. Learning and guided practice
6. Productivity and task planning
7. Device and screen assistance
8. Safety and approval policy

One orchestrator selects the relevant specialist module. Providers/models are replaceable and optional. The safety gate is not replaceable by a model.

## Quality gates before calling a capability live

A feature is not complete just because a button or route exists. It must have:
- A working provider or platform adapter.
- Unit tests and a representative end-to-end test.
- Source, permission, region and freshness handling appropriate to the domain.
- Failure, cancellation, timeout and retry behaviour.
- Clear output about what KURO did and did not do.
- A privacy and retention statement.
- A successful CI build and, for Android OS features, a physical-device test.

## Current state

- Central Android orchestrator and eight replaceable software engine modules exist.
- Coding workspace imports selected source files and creates a local structural inventory.
- Shopping prepares an Amazon search hand-off after user approval.
- Python Phase 6 has bounded evidence, one-use approvals and local-data/screen-session workflow contracts.
- No AI reasoning provider, live research provider, Python/Android bridge, syntax-aware code analysis, isolated code runner, Health Connect adapter, MediaProjection/OCR service or Windows client is connected yet.
