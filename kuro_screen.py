"""KURO Phase 4: consent-gated, ephemeral screen-help session controller.

This is the platform-independent lifecycle and privacy policy only. It does
not capture pixels. The future Android adapter must request Android's official
MediaProjection consent for every session and provide an OS-issued receipt.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum
import uuid


class CaptureScope(str, Enum):
    SINGLE_APP = "SINGLE_APP"
    ENTIRE_SCREEN = "ENTIRE_SCREEN"


class ScreenSessionState(str, Enum):
    WAITING_FOR_CONSENT = "WAITING_FOR_CONSENT"
    ACTIVE = "ACTIVE"
    STOPPED = "STOPPED"
    DENIED = "DENIED"


@dataclass(frozen=True)
class PlatformConsentReceipt:
    """Receipt supplied by a trusted native adapter after OS consent succeeds.

    The receipt is an integration contract, not a cryptographic security token.
    The Android implementation must keep the real MediaProjection token inside
    the native service and never put it in Python or persistent storage.
    """

    receipt_id: str
    platform: str
    scope: CaptureScope
    approved_at: str
    system_consent_granted: bool


@dataclass(frozen=True)
class ScreenSession:
    session_id: str
    state: ScreenSessionState
    scope: CaptureScope
    started_at: str | None
    stopped_at: str | None
    has_current_observation: bool


@dataclass(frozen=True)
class LearningNote:
    note_id: str
    title: str
    content: str
    created_at: str
    retention: str = "IN_MEMORY_ONLY"


class ScreenShareController:
    """Tracks a single approved screen-help session without retaining images."""

    def __init__(self, max_note_count: int = 100) -> None:
        if isinstance(max_note_count, bool) or not isinstance(max_note_count, int) or max_note_count < 1:
            raise ValueError("max_note_count must be a positive integer")
        self._max_note_count = max_note_count
        self._active: ScreenSession | None = None
        self._used_receipts: set[str] = set()
        self._observation: str | None = None
        self._notes: list[LearningNote] = []

    def start_session(self, receipt: PlatformConsentReceipt) -> ScreenSession:
        if self._active and self._active.state == ScreenSessionState.ACTIVE:
            raise RuntimeError("Stop the current screen session before starting another")
        if not isinstance(receipt, PlatformConsentReceipt):
            raise PermissionError("A native platform consent receipt is required")
        if receipt.platform != "android" or receipt.system_consent_granted is not True:
            raise PermissionError("Android system screen-capture consent was not granted")
        if not isinstance(receipt.receipt_id, str) or not receipt.receipt_id or len(receipt.receipt_id) > 128:
            raise PermissionError("Invalid consent receipt")
        if receipt.receipt_id in self._used_receipts:
            raise PermissionError("A screen-capture consent receipt can only be used once")
        try:
            approved = datetime.fromisoformat(receipt.approved_at.replace("Z", "+00:00"))
        except (ValueError, AttributeError) as exc:
            raise PermissionError("Consent receipt timestamp is invalid") from exc
        now = datetime.now(timezone.utc)
        if approved.tzinfo is None or approved > now or now - approved.astimezone(timezone.utc) > timedelta(minutes=5):
            raise PermissionError("Consent receipt must be recent and have a valid timezone-aware approval timestamp")
        if not isinstance(receipt.scope, CaptureScope):
            raise PermissionError("Capture scope is invalid")
        if len(self._used_receipts) >= 1000:
            raise RuntimeError("Consent receipt safety limit reached; restart the application session")

        self._used_receipts.add(receipt.receipt_id)
        self._observation = None
        self._active = ScreenSession(
            session_id=uuid.uuid4().hex,
            state=ScreenSessionState.ACTIVE,
            scope=receipt.scope,
            started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            stopped_at=None,
            has_current_observation=False,
        )
        return self._active

    def submit_local_observation(self, session_id: str, recognised_text: str) -> None:
        session = self._require_active(session_id)
        if not isinstance(recognised_text, str) or not recognised_text.strip() or len(recognised_text) > 8000:
            raise ValueError("Recognised text must contain 1-8000 characters")
        self._observation = recognised_text.strip()
        self._active = ScreenSession(
            session.session_id, session.state, session.scope,
            session.started_at, session.stopped_at, True,
        )

    def current_observation(self, session_id: str) -> str | None:
        self._require_active(session_id)
        return self._observation

    def save_note(self, session_id: str, title: str, content: str, user_confirmed_save: bool) -> LearningNote:
        self._require_active(session_id)
        if user_confirmed_save is not True:
            raise PermissionError("The user must explicitly approve saving this learning note")
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ValueError("Note title must contain 1-120 characters")
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            raise ValueError("Note content must contain 1-4000 characters")
        if len(self._notes) >= self._max_note_count:
            raise RuntimeError("In-memory learning-note limit reached")
        note = LearningNote(
            note_id=uuid.uuid4().hex,
            title=title.strip(),
            content=content.strip(),
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        self._notes.append(note)
        return note

    def stop_session(self, session_id: str) -> ScreenSession:
        session = self._require_active(session_id)
        self._observation = None
        self._active = ScreenSession(
            session.session_id,
            ScreenSessionState.STOPPED,
            session.scope,
            session.started_at,
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            False,
        )
        return self._active

    def list_saved_notes(self) -> tuple[LearningNote, ...]:
        return tuple(self._notes)

    def delete_note(self, note_id: str) -> bool:
        before = len(self._notes)
        self._notes = [item for item in self._notes if item.note_id != note_id]
        return len(self._notes) != before

    def clear_saved_notes(self) -> None:
        self._notes.clear()

    def _require_active(self, session_id: str) -> ScreenSession:
        if self._active is None or self._active.session_id != session_id or self._active.state != ScreenSessionState.ACTIVE:
            raise PermissionError("There is no active approved screen-help session")
        return self._active
