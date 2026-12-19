import unittest
from datetime import datetime, timezone, timedelta

from kuro_screen import (
    CaptureScope, PlatformConsentReceipt, ScreenSessionState, ScreenShareController,
)


def receipt(receipt_id="receipt-1", granted=True, scope=CaptureScope.SINGLE_APP, approved_at=None):
    return PlatformConsentReceipt(
        receipt_id=receipt_id,
        platform="android",
        scope=scope,
        approved_at=approved_at or datetime.now(timezone.utc).isoformat(),
        system_consent_granted=granted,
    )


class ScreenShareControllerTests(unittest.TestCase):
    def setUp(self):
        self.controller = ScreenShareController()

    def test_starts_only_with_android_system_consent_receipt(self):
        session = self.controller.start_session(receipt())
        self.assertEqual(session.state, ScreenSessionState.ACTIVE)
        self.assertEqual(session.scope, CaptureScope.SINGLE_APP)

    def test_denied_consent_is_rejected(self):
        with self.assertRaises(PermissionError):
            self.controller.start_session(receipt(granted=False))

    def test_non_android_receipt_is_rejected(self):
        bad = PlatformConsentReceipt("id", "windows", CaptureScope.SINGLE_APP,
                                     datetime.now(timezone.utc).isoformat(), True)
        with self.assertRaises(PermissionError):
            self.controller.start_session(bad)

    def test_receipt_must_have_timezone_aware_approval_time(self):
        with self.assertRaises(PermissionError):
            self.controller.start_session(receipt(approved_at="2026-12-20T10:00:00"))

    def test_old_approval_timestamp_is_rejected(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        with self.assertRaises(PermissionError):
            self.controller.start_session(receipt(approved_at=old))

    def test_future_approval_timestamp_is_rejected(self):
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        with self.assertRaises(PermissionError):
            self.controller.start_session(receipt(approved_at=future))

    def test_receipt_cannot_be_reused_for_second_session(self):
        self.controller.start_session(receipt("one-use"))
        active = self.controller._active
        self.controller.stop_session(active.session_id)
        with self.assertRaises(PermissionError):
            self.controller.start_session(receipt("one-use"))

    def test_active_session_must_be_stopped_before_new_session(self):
        self.controller.start_session(receipt())
        with self.assertRaises(RuntimeError):
            self.controller.start_session(receipt("receipt-2"))

    def test_observation_exists_only_during_active_session(self):
        session = self.controller.start_session(receipt())
        self.controller.submit_local_observation(session.session_id, "Question: What is a variable?")
        self.assertIn("variable", self.controller.current_observation(session.session_id))
        self.controller.stop_session(session.session_id)
        with self.assertRaises(PermissionError):
            self.controller.current_observation(session.session_id)

    def test_stop_clears_live_observation(self):
        session = self.controller.start_session(receipt())
        self.controller.submit_local_observation(session.session_id, "temporary screen text")
        stopped = self.controller.stop_session(session.session_id)
        self.assertFalse(stopped.has_current_observation)
        self.assertIsNone(self.controller._observation)

    def test_save_note_requires_explicit_user_approval(self):
        session = self.controller.start_session(receipt())
        with self.assertRaises(PermissionError):
            self.controller.save_note(session.session_id, "Question", "Answer", False)
        self.assertEqual(self.controller.list_saved_notes(), ())

    def test_explicitly_saved_note_survives_session_stop_in_memory(self):
        session = self.controller.start_session(receipt())
        note = self.controller.save_note(session.session_id, "Python question", "A variable stores a value.", True)
        self.controller.stop_session(session.session_id)
        self.assertEqual(self.controller.list_saved_notes(), (note,))
        self.assertEqual(note.retention, "IN_MEMORY_ONLY")

    def test_note_can_be_deleted(self):
        session = self.controller.start_session(receipt())
        note = self.controller.save_note(session.session_id, "Question", "Answer", True)
        self.assertTrue(self.controller.delete_note(note.note_id))
        self.assertFalse(self.controller.delete_note(note.note_id))

    def test_notes_can_be_cleared(self):
        session = self.controller.start_session(receipt())
        self.controller.save_note(session.session_id, "Question", "Answer", True)
        self.controller.clear_saved_notes()
        self.assertEqual(self.controller.list_saved_notes(), ())

    def test_only_active_session_accepts_observations(self):
        with self.assertRaises(PermissionError):
            self.controller.submit_local_observation("unknown", "text")

    def test_observation_length_is_bounded(self):
        session = self.controller.start_session(receipt())
        with self.assertRaises(ValueError):
            self.controller.submit_local_observation(session.session_id, "x" * 8001)


if __name__ == "__main__":
    unittest.main(verbosity=2)
