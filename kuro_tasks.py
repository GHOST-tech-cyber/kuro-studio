"""KURO's deterministic, in-memory task registry and scheduler.

This module deliberately does not execute tasks, call external services, or
persist user content. It manages task state and worker reservations only.

The engine is a foundation/prototype, not a security boundary. A production
executor must independently authorize every side effect and must use durable,
transactional storage before it supports crash-safe execution.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum
from typing import Iterable
import re
import uuid


class TaskPriority(IntEnum):
    """Lower numeric values are scheduled first."""

    CRITICAL = 0
    URGENT = 1
    NORMAL = 2
    BACKGROUND = 3


class TaskStatus(str, Enum):
    CREATED = "CREATED"
    QUEUED = "QUEUED"
    READY = "READY"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    BLOCKED = "BLOCKED"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class WorkerStatus(str, Enum):
    IDLE = "IDLE"
    BUSY = "BUSY"
    UNAVAILABLE = "UNAVAILABLE"
    QUARANTINED = "QUARANTINED"
    RECOVERY = "RECOVERY"


TERMINAL_TASK_STATES = {
    TaskStatus.SUCCEEDED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
}

_ALLOWED_TRANSITIONS = {
    TaskStatus.CREATED: {TaskStatus.QUEUED, TaskStatus.READY, TaskStatus.CANCELLED},
    TaskStatus.QUEUED: {TaskStatus.READY, TaskStatus.BLOCKED, TaskStatus.CANCELLED},
    TaskStatus.READY: {
        TaskStatus.RUNNING,
        TaskStatus.QUEUED,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.RUNNING: {
        TaskStatus.PAUSED,
        TaskStatus.BLOCKED,
        TaskStatus.WAITING_FOR_USER,
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.PAUSED: {TaskStatus.QUEUED, TaskStatus.CANCELLED},
    TaskStatus.BLOCKED: {TaskStatus.QUEUED, TaskStatus.CANCELLED},
    TaskStatus.WAITING_FOR_USER: {TaskStatus.QUEUED, TaskStatus.CANCELLED},
    TaskStatus.SUCCEEDED: set(),
    TaskStatus.FAILED: set(),
    TaskStatus.CANCELLED: set(),
}

_SAFE_CODE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalise_capabilities(values: Iterable[str]) -> frozenset[str]:
    if isinstance(values, (str, bytes)):
        raise ValueError("Capabilities must be a collection of strings, not one string")
    try:
        raw_values = tuple(values)
    except TypeError as exc:
        raise ValueError("Capabilities must be an iterable of strings") from exc
    if any(not isinstance(value, str) for value in raw_values):
        raise ValueError("Capabilities must contain only strings")
    capabilities = frozenset(value.strip().lower() for value in raw_values)
    if any(not value or len(value) > 64 for value in capabilities):
        raise ValueError("Capabilities must be non-empty strings of at most 64 characters")
    return capabilities


def _validate_code(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    value = value.strip().lower()
    if not _SAFE_CODE.fullmatch(value):
        raise ValueError(f"{field_name} must be a short lowercase code (letters, digits, underscores)")
    return value


@dataclass
class TaskRecord:
    task_id: str
    title: str
    required_capabilities: frozenset[str]
    priority: TaskPriority
    dependencies: tuple[str, ...]
    status: TaskStatus = TaskStatus.CREATED
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    assigned_worker_id: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    progress_step: int = 0
    reason_code: str | None = None
    sequence: int = 0


@dataclass
class WorkerRecord:
    worker_id: str
    capabilities: frozenset[str]
    status: WorkerStatus = WorkerStatus.IDLE
    current_task_id: str | None = None


@dataclass(frozen=True)
class AuditEvent:
    """Minimal operational event: deliberately excludes task titles and prompts."""

    sequence: int
    timestamp: str
    event: str
    task_id: str | None = None
    worker_id: str | None = None
    from_status: str | None = None
    to_status: str | None = None
    reason_code: str | None = None


class TaskEngine:
    """In-memory task coordination with deterministic scheduling.

    No external action is performed here. Integrations must sit behind
    separate, permission-checked adapters and require explicit approval for
    consequential actions.
    """

    def __init__(self, audit_limit: int = 500, max_tasks: int = 5000, max_workers: int = 200):
        for name, value, minimum, maximum in (
            ("audit_limit", audit_limit, 1, 10000),
            ("max_tasks", max_tasks, 1, 50000),
            ("max_workers", max_workers, 1, 1000),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
        self._tasks: dict[str, TaskRecord] = {}
        self._workers: dict[str, WorkerRecord] = {}
        self._audit: list[AuditEvent] = []
        self._audit_limit = audit_limit
        self._max_tasks = max_tasks
        self._max_workers = max_workers
        self._sequence = 0

    def register_worker(self, worker_id: str, capabilities: Iterable[str]) -> None:
        if not isinstance(worker_id, str):
            raise ValueError("worker_id must be a string")
        worker_id = worker_id.strip()
        if not worker_id or len(worker_id) > 64:
            raise ValueError("worker_id must contain 1-64 characters")
        if worker_id in self._workers:
            raise ValueError(f"Worker already exists: {worker_id}")
        if len(self._workers) >= self._max_workers:
            raise RuntimeError("Worker registry limit reached")
        self._workers[worker_id] = WorkerRecord(
            worker_id=worker_id,
            capabilities=_normalise_capabilities(capabilities),
        )
        self._record("worker_registered", worker_id=worker_id)

    def create_task(
        self,
        title: str,
        required_capabilities: Iterable[str] = (),
        priority: TaskPriority | int = TaskPriority.NORMAL,
        dependencies: Iterable[str] = (),
    ) -> str:
        """Create a task and return its opaque ID.

        Task titles stay in memory only. They are not copied into the audit log.
        """
        if not isinstance(title, str):
            raise ValueError("Task title must be a string")
        if len(self._tasks) >= self._max_tasks:
            raise RuntimeError("Task registry limit reached; clear or archive terminal tasks before adding more")
        title = title.strip()
        if not title or len(title) > 160:
            raise ValueError("Task title must contain 1-160 characters")
        if isinstance(priority, bool):
            raise ValueError("Invalid task priority")
        try:
            priority = TaskPriority(priority)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid task priority") from exc

        if isinstance(dependencies, (str, bytes)):
            raise ValueError("dependencies must be a collection of task IDs")
        raw_dependencies = tuple(dependencies)
        if any(not isinstance(item, str) for item in raw_dependencies):
            raise ValueError("dependencies must contain only task ID strings")
        dependency_ids = tuple(dict.fromkeys(raw_dependencies))
        if len(dependency_ids) != len(raw_dependencies):
            raise ValueError("Duplicate task dependencies are not allowed")
        for dependency_id in dependency_ids:
            if dependency_id not in self._tasks:
                raise ValueError(f"Unknown dependency: {dependency_id}")

        task_id = uuid.uuid4().hex
        self._sequence += 1
        task = TaskRecord(
            task_id=task_id,
            title=title,
            required_capabilities=_normalise_capabilities(required_capabilities),
            priority=priority,
            dependencies=dependency_ids,
            sequence=self._sequence,
        )
        self._tasks[task_id] = task
        self._record("task_created", task_id=task_id)
        self.refresh_readiness()
        return task_id

    def refresh_readiness(self) -> None:
        """Move dependency-satisfied queued tasks to READY; block failed chains."""
        for task in sorted(self._tasks.values(), key=lambda item: item.sequence):
            if task.status not in {TaskStatus.CREATED, TaskStatus.QUEUED}:
                continue
            dependencies = [self._tasks[item] for item in task.dependencies]
            if any(dep.status in {TaskStatus.FAILED, TaskStatus.CANCELLED} for dep in dependencies):
                self._transition(task, TaskStatus.BLOCKED, reason_code="dependency_failed")
            elif any(dep.status == TaskStatus.BLOCKED for dep in dependencies):
                self._transition(task, TaskStatus.BLOCKED, reason_code="dependency_blocked")
            elif all(dep.status == TaskStatus.SUCCEEDED for dep in dependencies):
                self._transition(task, TaskStatus.READY)
            elif task.status == TaskStatus.CREATED:
                self._transition(task, TaskStatus.QUEUED)

    def schedule(self) -> list[dict[str, str]]:
        """Reserve ready tasks on compatible idle workers, without executing them.

        General-purpose workers are preferred over highly specialised workers
        when both can perform the task, preserving specialised capacity.
        """
        self.refresh_readiness()
        idle_workers = [
            worker for worker in self._workers.values()
            if worker.status == WorkerStatus.IDLE and worker.current_task_id is None
        ]
        idle_workers.sort(key=lambda worker: worker.worker_id)
        ready_tasks = [
            task for task in self._tasks.values()
            if task.status == TaskStatus.READY and task.assigned_worker_id is None
        ]
        ready_tasks.sort(key=lambda task: (task.priority, task.sequence))

        assignments: list[dict[str, str]] = []
        for task in ready_tasks:
            compatible = [
                worker for worker in idle_workers
                if task.required_capabilities.issubset(worker.capabilities)
            ]
            if not compatible:
                continue
            worker = min(
                compatible,
                key=lambda item: (len(item.capabilities - task.required_capabilities), item.worker_id),
            )
            idle_workers.remove(worker)
            worker.status = WorkerStatus.BUSY
            worker.current_task_id = task.task_id
            task.assigned_worker_id = worker.worker_id
            task.updated_at = _now()
            self._record("task_assigned", task_id=task.task_id, worker_id=worker.worker_id)
            assignments.append({"task_id": task.task_id, "worker_id": worker.worker_id})
        return assignments

    def start_task(self, task_id: str, worker_id: str) -> None:
        task = self._require_task(task_id)
        worker = self._require_worker(worker_id)
        if task.status != TaskStatus.READY or task.assigned_worker_id != worker_id:
            raise ValueError("Task is not reserved for this worker")
        if worker.status != WorkerStatus.BUSY or worker.current_task_id != task_id:
            raise ValueError("Worker reservation does not match task")
        self._transition(task, TaskStatus.RUNNING)
        if task.started_at is None:
            task.started_at = _now()

    def pause_task(self, task_id: str, worker_id: str, progress_step: int | None = None) -> None:
        task = self._require_task(task_id)
        worker = self._require_worker(worker_id)
        self._require_owner(task, worker)
        if progress_step is not None:
            if isinstance(progress_step, bool) or not isinstance(progress_step, int) or progress_step < task.progress_step:
                raise ValueError("progress_step must be an integer that never moves backwards")
            task.progress_step = progress_step
        self._transition(task, TaskStatus.PAUSED)
        self._release_worker(task)

    def resume_task(self, task_id: str) -> None:
        task = self._require_task(task_id)
        if task.status != TaskStatus.PAUSED:
            raise ValueError("Only paused tasks can be resumed")
        task.assigned_worker_id = None
        self._transition(task, TaskStatus.QUEUED)
        self.refresh_readiness()

    def wait_for_user(self, task_id: str, worker_id: str, reason_code: str = "approval_required") -> None:
        task = self._require_task(task_id)
        worker = self._require_worker(worker_id)
        self._require_owner(task, worker)
        reason_code = _validate_code(reason_code, "reason_code")
        self._transition(task, TaskStatus.WAITING_FOR_USER, reason_code=reason_code)
        self._release_worker(task)

    def resume_after_user(self, task_id: str) -> None:
        task = self._require_task(task_id)
        if task.status != TaskStatus.WAITING_FOR_USER:
            raise ValueError("Task is not waiting for the user")
        task.reason_code = None
        self._transition(task, TaskStatus.QUEUED)
        self.refresh_readiness()

    def complete_task(self, task_id: str, worker_id: str) -> None:
        task = self._require_task(task_id)
        worker = self._require_worker(worker_id)
        self._require_owner(task, worker)
        self._transition(task, TaskStatus.SUCCEEDED)
        self._release_worker(task)
        task.finished_at = _now()
        self.refresh_readiness()

    def fail_task(self, task_id: str, worker_id: str, reason_code: str = "execution_failed") -> None:
        task = self._require_task(task_id)
        worker = self._require_worker(worker_id)
        self._require_owner(task, worker)
        reason_code = _validate_code(reason_code, "reason_code")
        self._transition(task, TaskStatus.FAILED, reason_code=reason_code)
        self._release_worker(task)
        task.finished_at = _now()
        self.refresh_readiness()

    def cancel_task(self, task_id: str, reason_code: str = "user_cancelled") -> None:
        task = self._require_task(task_id)
        if task.status in TERMINAL_TASK_STATES:
            raise ValueError("Terminal tasks cannot be cancelled again")
        reason_code = _validate_code(reason_code, "reason_code")
        self._transition(task, TaskStatus.CANCELLED, reason_code=reason_code)
        self._release_worker(task)
        task.finished_at = _now()
        self.refresh_readiness()

    def quarantine_worker(self, worker_id: str, reason_code: str = "security_review") -> None:
        """Contain a worker and block its active task instead of auto-retrying it."""
        worker = self._require_worker(worker_id)
        reason_code = _validate_code(reason_code, "reason_code")
        if worker.status == WorkerStatus.QUARANTINED:
            return
        if worker.current_task_id:
            task = self._require_task(worker.current_task_id)
            self._transition(task, TaskStatus.BLOCKED, reason_code="worker_quarantined")
            task.assigned_worker_id = None
            worker.current_task_id = None
        worker.status = WorkerStatus.QUARANTINED
        self._record("worker_quarantined", worker_id=worker_id, reason_code=reason_code)

    def restore_worker(self, worker_id: str, independently_verified: bool = False) -> None:
        worker = self._require_worker(worker_id)
        if worker.status not in {WorkerStatus.QUARANTINED, WorkerStatus.RECOVERY}:
            raise ValueError("Worker is not in a restricted state")
        if independently_verified is not True:
            raise PermissionError("Independent recovery verification is required")
        worker.status = WorkerStatus.IDLE
        worker.current_task_id = None
        self._record("worker_restored", worker_id=worker_id, reason_code="verified")

    def list_tasks(self) -> list[dict]:
        return [self._task_snapshot(task) for task in sorted(self._tasks.values(), key=lambda item: item.sequence)]

    def list_workers(self) -> list[dict]:
        return [
            {
                "worker_id": worker.worker_id,
                "capabilities": sorted(worker.capabilities),
                "status": worker.status.value,
                "current_task_id": worker.current_task_id,
            }
            for worker in sorted(self._workers.values(), key=lambda item: item.worker_id)
        ]

    def audit_events(self) -> list[dict]:
        return [
            {
                "sequence": event.sequence,
                "timestamp": event.timestamp,
                "event": event.event,
                "task_id": event.task_id,
                "worker_id": event.worker_id,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "reason_code": event.reason_code,
            }
            for event in self._audit
        ]

    def _task_snapshot(self, task: TaskRecord) -> dict:
        return {
            "task_id": task.task_id,
            "title": task.title,
            "required_capabilities": sorted(task.required_capabilities),
            "priority": task.priority.name,
            "dependencies": list(task.dependencies),
            "status": task.status.value,
            "created_at": task.created_at,
            "updated_at": task.updated_at,
            "assigned_worker_id": task.assigned_worker_id,
            "started_at": task.started_at,
            "finished_at": task.finished_at,
            "progress_step": task.progress_step,
            "reason_code": task.reason_code,
        }

    def _transition(self, task: TaskRecord, new_state: TaskStatus, reason_code: str | None = None) -> None:
        if new_state not in _ALLOWED_TRANSITIONS[task.status]:
            raise ValueError(f"Invalid task transition: {task.status.value} -> {new_state.value}")
        previous = task.status
        task.status = new_state
        task.updated_at = _now()
        task.reason_code = reason_code
        self._record(
            "task_state_changed",
            task_id=task.task_id,
            worker_id=task.assigned_worker_id,
            from_status=previous.value,
            to_status=new_state.value,
            reason_code=reason_code,
        )

    def _release_worker(self, task: TaskRecord) -> None:
        worker_id = task.assigned_worker_id
        if worker_id is None:
            return
        worker = self._require_worker(worker_id)
        if worker.current_task_id == task.task_id:
            worker.current_task_id = None
            if worker.status == WorkerStatus.BUSY:
                worker.status = WorkerStatus.IDLE
        task.assigned_worker_id = None

    def _require_owner(self, task: TaskRecord, worker: WorkerRecord) -> None:
        if task.status != TaskStatus.RUNNING:
            raise ValueError("Task is not running")
        if task.assigned_worker_id != worker.worker_id or worker.current_task_id != task.task_id:
            raise PermissionError("Worker does not own this task")

    def _require_task(self, task_id: str) -> TaskRecord:
        try:
            return self._tasks[task_id]
        except KeyError as exc:
            raise KeyError(f"Unknown task: {task_id}") from exc

    def _require_worker(self, worker_id: str) -> WorkerRecord:
        try:
            return self._workers[worker_id]
        except KeyError as exc:
            raise KeyError(f"Unknown worker: {worker_id}") from exc

    def _record(
        self,
        event: str,
        task_id: str | None = None,
        worker_id: str | None = None,
        from_status: str | None = None,
        to_status: str | None = None,
        reason_code: str | None = None,
    ) -> None:
        self._sequence += 1
        self._audit.append(AuditEvent(
            sequence=self._sequence,
            timestamp=_now(),
            event=event,
            task_id=task_id,
            worker_id=worker_id,
            from_status=from_status,
            to_status=to_status,
            reason_code=reason_code,
        ))
        if len(self._audit) > self._audit_limit:
            del self._audit[: len(self._audit) - self._audit_limit]
