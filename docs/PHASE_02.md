# KURO Phase 2 — Intent Router and Safety Gate

## Goal
Convert a short natural-language command or voice transcript into a typed intent plan without executing the action.

## Included
- Allow-listed app resolution through a platform-provided app catalog.
- Exact alias matching; ambiguous and unknown app requests ask for clarification.
- Initial task commands: create a task and list tasks.
- Refusal to route potentially destructive or external side-effect verbs.
- Risk classification and reason codes for the future policy/execution layer.
- No raw utterance history, filesystem access, shell execution, network calls, or persistence.

## Deliberate limits
This is a deterministic starter grammar, not a full natural-language model. Voice transcription, installed-app discovery, OS app launching, durable task storage, and AI-backed interpretation belong in later phases. An intent plan is not authorization to execute. Android and Windows adapters must independently check permissions and require approval before consequential side effects.

## Local test
```bash
python -m unittest -v test_kuro_intents.py
```
