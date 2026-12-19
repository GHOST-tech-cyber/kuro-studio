# KURO Phase 4 — Guided Actions, Learning and Screen Help

## Purpose
Add user-in-the-loop workflows for memberships and web navigation, simple exercise help, provider-backed content availability, and a privacy-gated screen-help lifecycle.

## Included modules

### \`kuro_checkout.py\` — membership checkout co-pilot
- Presents a bounded list of membership plans supplied by a trusted provider adapter.
- Requires price, currency, billing period, renewal, cancellation, tax disclosure and included features.
- Rejects stale quotes (older than 24 hours), non-HTTPS URLs, embedded URL credentials, unusual ports and cross-domain checkout redirects.
- Shows a full review before accepting the user's explicit plan confirmation.
- Opens the merchant's checkout URL only through an injected browser adapter.
- Stops before payment: it never enters card/bank details, passwords, OTPs, accepts merchant terms or submits payment.
- Membership session data is in memory only.

### \`kuro_learning.py\` — learning and content discovery
- Includes plain-language starter guides for bodyweight squats, forearm planks, push-ups, glute bridges and wall glute bridges.
- Explains setup, movement steps, form cues, common mistakes and basic stop signals.
- Creates a YouTube search link for the user to inspect and choose from; it does not claim that a particular video was vetted.
- Defines a provider contract for region-specific movie/streaming availability.
- Never invents where a movie is available. Availability records must be region-matched, HTTPS-linked and checked within the last 7 days. Without a live provider, the result explicitly says provider unavailable.

### \`kuro_screen.py\` — screen-help consent lifecycle
- Requires a fresh Android platform-consent receipt (no older than 5 minutes) for each session and rejects reuse.
- Rejects reused receipts and simultaneous sessions.
- Accepts recognised text only during an active session.
- Clears live screen text when the session stops.
- Saves a learning note only after explicit user approval; notes remain in memory only and can be deleted.
- This module does not capture pixels or run OCR. The native Android MediaProjection adapter is a future phase.

## Platform and store-policy constraints

Android's MediaProjection API requires user consent before each capture session. The native implementation must keep the real projection token inside the Android service, use the required foreground service type, and stop capture when the system or user revokes the session.

For external pages, the intended Android adapter uses standard HTTPS URL intents/App Links rather than hidden UI manipulation. KURO does not rely on AccessibilityService as a general-purpose autonomous clicker. Google Play's current Accessibility policy restricts autonomous initiation/planning/execution by general apps and limits automation to narrow, clearly understood deterministic behavior.

## Not implemented yet

- No live merchant catalogue/scraper. A future trusted merchant adapter must provide current offers and their source details.
- No Android browser-opening adapter yet.
- No real movie/streaming availability provider yet.
- No Android MediaProjection capture, on-device OCR or screen streaming yet.
- No persistent learning-note storage yet; notes disappear when the app process exits.
- No payment execution, checkout form filling, password/OTP entry, or unattended purchase.
- No forced closing of a browser or merchant app. Android controls app lifecycle; the user returns to KURO when finished.

## Test

\`\`\`bash
python -m unittest -v test_kuro_checkout.py test_kuro_learning.py test_kuro_screen.py
\`\`\`
