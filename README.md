# KURO Studio — Free-first Personal AI Project

KURO is being developed as an independent, security-first personal assistant. Development is incremental: deterministic local foundations first, followed by optional AI reasoning and platform adapters. The current core modules do not require an AI API key.

## Current foundation

| Module | Purpose | Current limit |
|---|---|---|
| `kuro_core.py` | PRIDE Kernel prototype: agent registry, explicit permissions, reporting and containment | Simulated agents; not a production security boundary |
| `kuro_tasks.py` | Deterministic in-memory task registry, dependencies, priorities and worker scheduling | No persistence and no external task execution |
| `kuro_intents.py` | Stateless command-to-intent planning, app allow-list resolution and risk classification | Small deterministic grammar; no voice capture |
| `kuro_runtime.py` | Policy-checked gateway connecting supported intents to the task engine and optional app-launch adapter | No real Android/Windows adapter yet; unsupported and risky actions are denied |
| `kuro_checkout.py` | User-confirmed membership selection and safe merchant checkout hand-off | No live merchant offer provider or Android browser adapter yet; payment remains manual |
| `kuro_learning.py` | Simple exercise guides and provider-backed content availability contract | Starter exercise library only; no live streaming catalogue provider yet |
| `kuro_screen.py` | Fresh-consent screen-help session lifecycle and explicitly saved in-memory learning notes | No pixel capture, OCR or Android MediaProjection service yet |

### Phase documentation

- [Phase 1 — Deterministic Task Engine](docs/PHASE_01.md)
- [Phase 2 — Intent Router and Safety Gate](docs/PHASE_02.md)
- [Phase 3 — Policy-Checked Runtime Gateway](docs/PHASE_03.md)
- [Phase 4 — Guided Actions, Learning and Screen Help](docs/PHASE_04.md)
- [Phase 5 — Universal Capabilities and Android Foundation](docs/PHASE_05.md)
- [Phase 6 — Universal Workflow Planner and Approval Gateway](docs/PHASE_06.md)
- [Phase 7A — Shopping Command Routing and Approved Search Hand-off](docs/PHASE_07A.md)
- [Phase 7B — Central Orchestrator and Specialist Engine Foundation](docs/PHASE_07B.md)
- [Phase 7C — Coding Workspace and Local Project Inventory](docs/PHASE_07C.md)
- [Phase 7D — App Launch and Amazon Hand-off Reliability](docs/PHASE_07D.md)
- [Repository-wide audit — findings, fixes and remaining limitations](docs/REPOSITORY_AUDIT.md)

## Run the core tests

The core modules use the Python standard library:

```bash
python -m unittest -v test_kuro_core.py test_kuro_stress.py test_kuro_tasks.py test_kuro_intents.py test_kuro_runtime.py
```

## Security and privacy principles

- Core modules do not contact external services or execute operating-system commands.
- Task coordination is in memory only. Task titles are not copied into the bounded operational audit events.
- Intent resolution produces plans; the runtime applies a default-deny policy before dispatch.
- Only an explicit allow-list of low-risk local operations is currently supported.
- Unknown or ambiguous app requests require clarification.
- Potentially destructive or externally visible commands are not routed for execution.
- Future platform adapters must enforce permissions again at the point of action and obtain explicit approval for consequential side effects.
- These prototypes are not production security boundaries. Do not put passwords, API keys, tokens, or private notes in source files or GitHub.

## Existing Creator Studio prototype

The repository also retains the earlier Streamlit Gaming & YouTube Studio prototype in `app.py`. Its existing functionality is intentionally preserved as a separate prototype:

- Optional KURO chat using Gemini API (`GEMINI_API_KEY`)
- Optional public YouTube search (`YOUTUBE_API_KEY`)
- Thumbnail design from uploaded screenshots with text overlay
- Locally created abstract thumbnail backgrounds
- Basic MP4 normalization using FFmpeg when available
- Video blueprint generator and editor-aware instructions

### Run the Creator Studio locally

Install Python 3.10+ and FFmpeg, make sure `ffmpeg` is on PATH, then:

```bash
pip install -r requirements.txt
streamlit run app.py
```

For Streamlit Community Cloud, use `app.py` as the entry file and add optional secrets only when those integrations are needed. Never commit real keys to GitHub.

## Known limitations

- The native Android app in `android-app/` routes commands through a central Kotlin orchestrator and eight specialist engine modules. The Coding area can import up to 25 user-selected source files into a bounded, temporary, on-device workspace and produce a structural inventory; model-based reasoning, patch generation and code execution are not connected yet. Device actions still use the native Android gateway; the Python Phase 6 workflow manager remains separate and is not embedded or bridged into Android yet.
- Phase 6 adds a Python universal workflow planner and narrow one-use approval gateway. Phase 7 adds an Android-side intent router, safety gate, engine registry and specialist engine contracts. Live research providers, a coding model/runtime, a Python-to-Android workflow bridge, screen capture/OCR, Health Connect, and Windows adapters remain future integrations.
- Membership guidance requires a trusted current-offer provider and a native browser adapter; it stops before payment.
- Content availability requires a current region-aware provider; no provider is bundled yet.
- Screen-help has a consent lifecycle only; Android MediaProjection and on-device OCR are future work.
- AI-backed natural-language understanding is not implemented in the core.
- Task storage is in memory and is lost when the process exits.
- The Creator Studio's cloud FFmpeg availability and free API quotas depend on external services and may change.
- Private YouTube analytics require a future authorized OAuth integration.
