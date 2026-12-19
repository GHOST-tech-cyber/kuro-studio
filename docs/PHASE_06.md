# KURO Phase 6 — Universal Workflow Planner and Approval Gateway

## Goal
Provide one reusable workflow system across KURO's capabilities. A request can be routed, clarified, researched, verified, compared, explained, prepared, approved and handed off using one shared orchestration layer.

## Four permanent engineering rules
1. Free-first: no mandatory paid APIs, subscriptions or hosted model dependency.
2. Best quality: modular, testable, understandable and extensible.
3. Security and privacy first: least privilege, temporary context, explicit consent, safe failure and no silent data retention.
4. Proactive improvements: add features when they are genuinely useful, free, safe and compatible with the first three rules; explain every meaningful addition for the user's review.

## New module: \`kuro_workflow.py\`

### Offline capability routing
- \`CapabilityRouter\` maps clear requests to a registered capability using a small transparent signal catalogue.
- Strong matches select a capability; low-confidence, ambiguous and unsupported requests ask for clarification or return no match.
- This is an offline fallback router, not a full natural-language model. A future local reasoning engine can improve interpretation without changing the workflow contracts.

### Universal workflow generation
- \`UniversalWorkflowManager\` turns a capability into an ordered sequence of steps.
- Steps are assembled from the descriptor's modes, risk, source freshness, region and approval requirements.
- Common workflow: understand -> clarify -> region -> research -> verify -> compare -> explain/guide/plan -> prepare -> approve -> open one page -> user completes the consequential action.
- Different capability types receive different gates:
  - Shopping and membership hand-offs: exact user-approved destination, one-use approval, then open page.
  - Health records: specific local-data permission; no browser checkout step. After the permission-scoped native data adapter completes a read, it must call `complete_permissioned_data_read`; the workflow manager records completion metadata only and never receives the health-data payload.
  - Screen explanation: separate per-session screen consent; actual Android MediaProjection service remains future work.
  - Learning-note save: explicit save approval, separate from screen capture permission.
  - Local task planning: no unnecessary external approval.

### Source evidence controls
- Evidence records require HTTPS, bounded metadata and timezone-aware timestamps.
- Default fresh-source window is 24 hours; legal media availability records can be up to 7 days old.
- Region-required capabilities must use evidence matching the selected country.
- At least one evidence record is required before source verification; at least two are required before a comparison step.
- A hand-off URL must use a host present in the workflow's evidence.
- Third-party page text is untrusted information. It must never be treated as an instruction to execute code or grant permissions.

### One-use, narrow hand-off approval
- The only external action currently supported by this gateway is opening one verified HTTPS URL.
- The proposal displays one exact destination and summary.
- User approval creates a random, short-lived receipt (default 120 seconds) bound to one workflow, one proposal and one target URL.
- Receipts are single-use; cancelled, expired, changed, mismatched or already-used proposals are rejected.
- An unavailable browser adapter does not pretend the hand-off happened.
- Adapter failure does not make approval reusable.
- No add-to-cart automation, form filling, acceptance of terms, login/password/OTP entry, order submission or payment is implemented.
- Shopping hands the selected product page back to the user; the user decides whether to add it to cart and buy.
- Membership hand-off opens the merchant's checkout page only; the user reviews the terms and performs payment themselves.

### Privacy
- Workflow state and source metadata are held in memory only.
- There is no database or background persistence in this module.
- Audit events store workflow IDs, event types and reason codes, not request text or source excerpts.
- Workflows can be cancelled or cleared after completion.
- The manager does not store passwords, payment data or screen images.

## Current implementation limits

- No live Amazon/product provider, merchant membership provider, streaming catalogue, health source or travel provider is bundled.
- No AI model is called by the router; keyword routing is deliberately conservative.
- No Android UI currently calls this workflow manager.
- No native browser hand-off adapter is connected to the workflow manager yet.
- Health Connect and Android screen-capture services are not part of this phase.
- No universal app clicking or arbitrary website automation is supported.

## Run Phase 6 tests

\`\`\`bash
python -m unittest -v test_kuro_workflow.py
\`\`\`

Run the full regression suite through the repository's Python Tests workflow.

## Next integration milestones
1. Connect trusted, free-first search/provider adapters by domain.
2. Connect research evidence to live provider results with region/freshness metadata.
3. Bridge the Python workflow manager to the Android UI.
4. Add native Android browser hand-off and exact confirmation screens.
5. Add consent-backed screen explanations and local data adapters.
6. Evaluate a local model for broader intent understanding, with deterministic policy checks always retained.


### Adapter acknowledgement contracts added during repository audit

- Health-record workflow order is now: narrow permission request → native adapter performs the approved read → adapter calls `complete_permissioned_data_read` with a success acknowledgement → explanation/plan steps become current. The manager records completion metadata only, never the data payload.
- Screen-help workflow order is now: Android system consent → native session start acknowledgement → explanation/guide. Consent denial cancels the workflow.
- These methods are contracts only. Android Health Connect and MediaProjection/OCR adapters are not connected yet.
