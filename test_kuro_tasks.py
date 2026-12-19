"""Tests for KURO's deterministic task engine; no external services are used."""

import unittest

from kuro_tasks import TaskEngine, TaskPriority, TaskStatus, WorkerStatus


class TaskEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = TaskEngine()
        self.engine.register_worker("worker-general", {"research", "write"})
        self.engine.register_worker("worker-specialist", {"research", "write", "security"})

    def task(self, task_id):
        return next(item for item in self.engine.list_tasks() if item["task_id"] == task_id)

    def worker(self, worker_id):
        return next(item for item in self.engine.list_workers() if item["worker_id"] == worker_id)

    def test_task_waits_for_dependencies_then_becomes_ready(self):
        first = self.engine.create_task("Research", {"research"})
        second = self.engine.create_task("Write summary", {"write"}, dependencies=[first])
        self.assertEqual(self.task(first)["status"], TaskStatus.READY.value)
        self.assertEqual(self.task(second)["status"], TaskStatus.QUEUED.value)
        assignment = self.engine.schedule()[0]
        self.engine.start_task(assignment["task_id"], assignment["worker_id"])
        self.engine.complete_task(first, assignment["worker_id"])
        self.assertEqual(self.task(second)["status"], TaskStatus.READY.value)

    def test_priority_is_respected(self):
        normal = self.engine.create_task("Normal", {"research"}, TaskPriority.NORMAL)
        urgent = self.engine.create_task("Urgent", {"research"}, TaskPriority.URGENT)
        assignments = self.engine.schedule()
        self.assertEqual(assignments[0]["task_id"], urgent)
        self.assertNotEqual(assignments[0]["task_id"], normal)

    def test_general_worker_is_preserved_for_simple_task(self):
        task_id = self.engine.create_task("Research", {"research"})
        assignment = self.engine.schedule()[0]
        self.assertEqual(assignment, {"task_id": task_id, "worker_id": "worker-general"})

    def test_incompatible_worker_is_not_assigned(self):
        task_id = self.engine.create_task("Secure review", {"security"})
        assignments = self.engine.schedule()
        self.assertEqual(assignments, [{"task_id": task_id, "worker_id": "worker-specialist"}])

    def test_pause_resume_and_progress_are_safe(self):
        task_id = self.engine.create_task("Long task", {"research"})
        assignment = self.engine.schedule()[0]
        worker_id = assignment["worker_id"]
        self.engine.start_task(task_id, worker_id)
        self.engine.pause_task(task_id, worker_id, progress_step=2)
        self.assertEqual(self.task(task_id)["status"], TaskStatus.PAUSED.value)
        self.assertEqual(self.worker(worker_id)["status"], WorkerStatus.IDLE.value)
        with self.assertRaises(ValueError):
            self.engine.pause_task(task_id, worker_id, progress_step=1)
        self.engine.resume_task(task_id)
        self.assertEqual(self.task(task_id)["status"], TaskStatus.READY.value)

    def test_waiting_for_user_releases_worker(self):
        task_id = self.engine.create_task("Send an email", {"write"})
        assignment = self.engine.schedule()[0]
        self.engine.start_task(task_id, assignment["worker_id"])
        self.engine.wait_for_user(task_id, assignment["worker_id"], "approval_required")
        self.assertEqual(self.task(task_id)["status"], TaskStatus.WAITING_FOR_USER.value)
        self.assertEqual(self.worker(assignment["worker_id"])["status"], WorkerStatus.IDLE.value)
        self.engine.resume_after_user(task_id)
        self.assertEqual(self.task(task_id)["status"], TaskStatus.READY.value)

    def test_failed_dependency_blocks_downstream_task(self):
        first = self.engine.create_task("Prepare", {"research"})
        second = self.engine.create_task("Publish", {"write"}, dependencies=[first])
        assignment = self.engine.schedule()[0]
        self.engine.start_task(first, assignment["worker_id"])
        self.engine.fail_task(first, assignment["worker_id"])
        self.assertEqual(self.task(second)["status"], TaskStatus.BLOCKED.value)
        self.assertEqual(self.task(second)["reason_code"], "dependency_failed")

    def test_dependency_block_propagates_to_downstream_chain(self):
        first = self.engine.create_task("Stage one", {"research"})
        second = self.engine.create_task("Stage two", {"write"}, dependencies=[first])
        third = self.engine.create_task("Stage three", {"write"}, dependencies=[second])
        assignment = self.engine.schedule()[0]
        self.engine.start_task(first, assignment["worker_id"])
        self.engine.fail_task(first, assignment["worker_id"])
        self.assertEqual(self.task(second)["status"], TaskStatus.BLOCKED.value)
        self.assertEqual(self.task(third)["status"], TaskStatus.BLOCKED.value)
        self.assertEqual(self.task(third)["reason_code"], "dependency_blocked")

    def test_cancel_releases_worker_and_is_terminal(self):
        task_id = self.engine.create_task("Interrupt me", {"research"})
        assignment = self.engine.schedule()[0]
        self.engine.start_task(task_id, assignment["worker_id"])
        self.engine.cancel_task(task_id)
        self.assertEqual(self.task(task_id)["status"], TaskStatus.CANCELLED.value)
        self.assertEqual(self.worker(assignment["worker_id"])["status"], WorkerStatus.IDLE.value)
        with self.assertRaises(ValueError):
            self.engine.cancel_task(task_id)

    def test_quarantine_blocks_active_task_without_auto_retry(self):
        task_id = self.engine.create_task("Potentially interrupted", {"research"})
        assignment = self.engine.schedule()[0]
        worker_id = assignment["worker_id"]
        self.engine.start_task(task_id, worker_id)
        self.engine.quarantine_worker(worker_id)
        self.assertEqual(self.worker(worker_id)["status"], WorkerStatus.QUARANTINED.value)
        self.assertEqual(self.task(task_id)["status"], TaskStatus.BLOCKED.value)
        self.assertEqual(self.task(task_id)["assigned_worker_id"], None)
        with self.assertRaises(PermissionError):
            self.engine.restore_worker(worker_id)
        self.engine.restore_worker(worker_id, independently_verified=True)
        self.assertEqual(self.worker(worker_id)["status"], WorkerStatus.IDLE.value)
        self.assertEqual(self.task(task_id)["status"], TaskStatus.BLOCKED.value)

    def test_task_transition_audit_keeps_worker_identity_when_releasing_worker(self):
        task_id = self.engine.create_task("Audited task", {"research"})
        assignment = self.engine.schedule()[0]
        worker_id = assignment["worker_id"]
        self.engine.start_task(task_id, worker_id)
        self.engine.complete_task(task_id, worker_id)

        transition_events = [
            event for event in self.engine.audit_events()
            if event["event"] == "task_state_changed"
            and event["task_id"] == task_id
        ]
        self.assertEqual(transition_events[-1]["to_status"], TaskStatus.SUCCEEDED.value)
        self.assertEqual(transition_events[-1]["worker_id"], worker_id)
        self.assertEqual(self.worker(worker_id)["status"], WorkerStatus.IDLE.value)

    def test_audit_does_not_copy_task_title_or_prompt(self):
        private_title = "private-note-do-not-log"
        self.engine.create_task(private_title, {"research"})
        rendered_audit = repr(self.engine.audit_events())
        self.assertNotIn(private_title, rendered_audit)

    def test_audit_log_is_bounded(self):
        engine = TaskEngine(audit_limit=3)
        engine.register_worker("w1", {"research"})
        for index in range(5):
            engine.create_task(f"Task {index}", {"research"})
        self.assertEqual(len(engine.audit_events()), 3)

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.create_task("   ")
        with self.assertRaises(ValueError):
            self.engine.create_task("Bad priority", priority=99)
        with self.assertRaises(ValueError):
            self.engine.create_task("Boolean priority", priority=True)
        with self.assertRaises(ValueError):
            self.engine.create_task("Invalid capabilities", required_capabilities="research")
        with self.assertRaises(ValueError):
            self.engine.create_task("Unknown dependency", dependencies=["missing"])
        first = self.engine.create_task("Dependency target", {"research"})
        with self.assertRaises(ValueError):
            self.engine.create_task("Duplicate dependencies", dependencies=[first, first])
        task_id = self.engine.create_task("Code validation", {"write"})
        assignment = next(
            item for item in self.engine.schedule() if item["task_id"] == task_id
        )
        self.engine.start_task(task_id, assignment["worker_id"])
        with self.assertRaises(ValueError):
            self.engine.wait_for_user(task_id, assignment["worker_id"], "Contains spaces")

    def test_task_and_worker_registries_have_explicit_limits(self):
        engine = TaskEngine(max_tasks=1, max_workers=1)
        engine.register_worker("only-worker", {"research"})
        with self.assertRaises(RuntimeError):
            engine.register_worker("second-worker", {"research"})
        engine.create_task("first task", {"research"})
        with self.assertRaises(RuntimeError):
            engine.create_task("second task", {"research"})

    def test_registry_limits_must_be_bounded_integers(self):
        with self.assertRaises(ValueError):
            TaskEngine(max_tasks=True)
        with self.assertRaises(ValueError):
            TaskEngine(max_workers=0)

    def test_non_string_titles_worker_ids_and_capabilities_are_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.create_task(None)
        with self.assertRaises(ValueError):
            self.engine.register_worker(123, {"research"})
        with self.assertRaises(ValueError):
            self.engine.create_task("Bad capability", required_capabilities=["research", 42])
        with self.assertRaises(ValueError):
            self.engine.create_task("Bad dependency", dependencies=[123])

    def test_only_assigned_worker_can_complete_task(self):
        task_id = self.engine.create_task("Owned task", {"research"})
        assignment = self.engine.schedule()[0]
        self.engine.start_task(task_id, assignment["worker_id"])
        with self.assertRaises(PermissionError):
            self.engine.complete_task(task_id, "worker-specialist")


if __name__ == "__main__":
    unittest.main(verbosity=2)
