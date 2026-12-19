# KURO Phase 5 — Universal Capabilities and Native Android Foundation

## The four permanent engineering rules
1. Free-first: no mandatory paid APIs or subscriptions. Use local/open-source facilities where practical.
2. Best quality: keep the architecture modular, testable, accessible and polished.
3. Security and privacy first: minimise collection, default to no persistence, request permissions only when needed, and keep consequential actions under user control.
4. Proactive improvements: add improvements when they are genuinely useful, free, safe and compatible with the first three rules. Record changes for the user's post-phase review.

## Universal capability catalogue

\`kuro_capabilities.py\` describes reusable capabilities across:
- Shopping and product comparison
- Websites and memberships
- Food, recipes and nutrition
- General health information and permissioned health context
- Fitness and movement coaching
- Learning, research and practice
- Legal media availability discovery
- Travel and local research
- Productivity and task orchestration
- Device and app navigation
- Screen explanation and user-approved learning notes
- General research

The registry describes modes, risk, source freshness, region requirements, data sensitivity and approval rules. It is a capability catalogue, not a live search engine or a collection of separate AI models. Each live service/provider and device adapter must be connected separately.

## Native Android shell

Location: \`android-app/\`

- Kotlin + Jetpack Compose dark mobile-first home screen.
- Shared assistant areas for everyday domains.
- Text input and on-device speech input when Android reports that an on-device recognizer is available.
- Speech permission is requested only after the user taps Voice.
- A voice transcript is inserted into the text field; it is never executed automatically.
- Local commands: show launchable apps, open one exact app-name match, open a valid HTTPS URL, create/list/clear temporary tasks.
- Installed-app discovery queries launcher activities only. No broad \`QUERY_ALL_PACKAGES\` permission is requested.
- No Internet permission is declared in this preview.
- No microphone capture is initiated on app startup; no voice audio is written by KURO.
- Local task state and current message state are in memory only.
- \`allowBackup=false\` and cleartext network traffic disabled.

## Android platform decisions

- Standard Android intents are used to launch an app or open an HTTPS URL. KURO does not simulate taps across other apps.
- The general assistant does not use AccessibilityService as an autonomous UI agent. Google Play policy prohibits Accessibility API use that autonomously initiates, plans and executes actions for general-purpose assistants.
- Becoming the system default assistant is not requested automatically. It requires Android role eligibility and explicit user choice.
- Screen capture is not enabled in this phase. A future MediaProjection service must use Android's system consent flow for every session, keep the projection token native, and stop immediately when the user/system ends capture.
- Health Connect permissions are not requested. A future integration must ask only for exact health data types needed for the user's current task.

## Current limits — do not imply these are finished

- Python capability catalogue is not yet connected to a live provider or to the Android UI.
- No real shopping, product-price, membership catalogue, movie availability, travel, recipe or health-information web provider is connected.
- No Android screen capture, OCR, live screen streaming or saved learning-notes UI exists yet.
- No Health Connect integration is included.
- Android package opening and HTTPS handoff are native preview actions; arbitrary UI automation and website form filling are not included.
- Android tasks are temporary and separate from the Python TaskEngine until a local bridge is designed.
- This phase adds a buildable Android source project, not a signed production APK or Play Store release.

## Build

From this directory, with Android SDK platform 36, Android build tools 36.0.0, JDK 17 and Gradle 9.6.0 installed:

\`\`\`bash
gradle assembleDebug
\`\`\`

GitHub Actions builds \`app-debug.apk\` and uploads it as the \`kuro-android-debug\` artifact when Android sources change.

## Verification

- Python capability catalogue: \`python -m unittest -v test_kuro_capabilities.py\`
- Android compile: GitHub Actions workflow \`.github/workflows/android-build.yml\`
