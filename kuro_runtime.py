"""KURO Phase 3: policy-checked runtime gateway.

The runtime connects intent planning to a tiny allow-listed set of local
operations. It does not use a shell, execute arbitrary code, make network
requests, or persist user content. Platform-specific actions are injected
through explicit adapters and fail closed when an adapter is unavailable.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Protocol

from kuro_intents import (
    ActionRisk,
    AppCatalog,
    Intent,
    IntentPlan,
    IntentRouter,
    RouteStatus,
)
from kuro_tasks import TaskEngine


class ExecutionStatus(str, Enum):
    COMPLETED = "COMPLETED"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    BLOCKED = "BLOCKED"
    ADAPTER_UNAVAILABLE = "ADAPTER_UNAVAILABLE"
    FAILED = "FAILED"


class PolicyDecision(str, Enum):
    ALLOW = "ALLOW"
    CLARIFY = "CLARIFY"
    REQUIRE_CONFIRMATION = "REQUIRE_CONFIRMATION"
    DENY = "DENY"


@dataclass(frozen=True)
class PolicyResult:
    decision: PolicyDecision
    reason_code: str


@dataclass(frozen=True)
class RuntimeResult:
    status: ExecutionStatus
    intent: Intent
    reason_code: str
    task_id: str | None = None
    tasks: tuple[dict, ...] = ()
    display_target: str | None = None
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True)
class RuntimeAuditEvent:
    sequence: int
    timestamp: str
    intent: str
    status: str
    reason_code: str
    # Deliberately no utterance, task title, app label, or command payload.


class AppLauncher(Protocol):
    """Platform adapter contract; implementations must launch only app IDs."""

    def launch_app(self, app_id: str) -> bool:
        """Return True only when the platform confirms launch was accepted."""
        ...


class ExecutionPolicy:
    """Default-deny policy for the currently implemented operations."""

    def __init__(self, app_catalog: AppCatalog) -> None:
        self._apps = app_catalog

    def evaluate(self, plan: IntentPlan) -> PolicyResult:
        if not isinstance(plan, IntentPlan):
            return PolicyResult(PolicyDecision.DENY, "invalid_plan")

        if plan.status == RouteStatus.NEEDS_CLARIFICATION:
            return PolicyResult(PolicyDecision.CLARIFY, plan.reason_code)
        if plan.status == RouteStatus.UNSUPPORTED:
            return PolicyResult(PolicyDecision.DENY, "unsupported_intent")
        if plan.status != RouteStatus.READY:
            return PolicyResult(PolicyDecision.DENY, "invalid_route_status")

        if plan.requires_confirmation:
            return PolicyResult(PolicyDecision.REQUIRE_CONFIRMATION, "confirmation_required")

        # An explicit allow-list of intent + risk pairs. Unknown combinations
        # are denied; callers cannot turn an external action into a safe one
        # merely by changing a risk label.
        if plan.intent == Intent.LIST_TASKS:
            if plan.risk == ActionRisk.READ_ONLY and plan.target is None:
                return PolicyResult(PolicyDecision.ALLOW, "read_only_allowed")
            return PolicyResult(PolicyDecision.DENY, "task_list_policy_mismatch")

        if plan.intent == Intent.CREATE_TASK:
            if (
                plan.risk == ActionRisk.LOCAL_REVERSIBLE
                and isinstance(plan.target, str)
                and 1 <= len(plan.target.strip()) <= 160
            ):
                return PolicyResult(PolicyDecision.ALLOW, "local_task_create_allowed")
            return PolicyResult(PolicyDecision.DENY, "task_create_policy_mismatch")

        if plan.intent == Intent.OPEN_APP:
            if plan.risk != ActionRisk.LOCAL_REVERSIBLE:
                return PolicyResult(PolicyDecision.DENY, "app_launch_risk_mismatch")
            if not isinstance(plan.target, str) or self._apps.get_by_id(plan.target) is None:
                return PolicyResult(PolicyDecision.DENY, "app_not_allowlisted")
            return PolicyResult(PolicyDecision.ALLOW, "allowlisted_app_launch")

        return PolicyResult(PolicyDecision.DENY, "intent_not_registered")


class KuroRuntime:
    """Resolve, policy-check and dispatch supported commands.

    The runtime owns its router and app catalog so app targets are always
    validated against the same allow-list that produced the intent plan.
    """

    def __init__(
        self,
        app_catalog: AppCatalog,
        task_engine: TaskEngine | None = None,
        app_launcher: AppLauncher | None = None,
        audit_limit: int = 300,
    ) -> None:
        if not isinstance(audit_limit, int) or isinstance(audit_limit, bool) or audit_limit < 1:
            raise ValueError("audit_limit must be a positive integer")
        self._apps = app_catalog
        self._router = IntentRouter(app_catalog)
        self._policy = ExecutionPolicy(app_catalog)
        self._tasks = task_engine or TaskEngine()
        self._app_launcher = app_launcher
        self._audit_limit = audit_limit
        self._events: list[RuntimeAuditEvent] = []
        self._sequence = 0

    def handle(self, utterance: str) -> RuntimeResult:
        """Handle one command. Raw text is passed through but never retained."""
        plan = self._router.resolve(utterance)
        policy = self._policy.evaluate(plan)

        if policy.decision == PolicyDecision.CLARIFY:
            return self._finish(
                plan,
                ExecutionStatus.CLARIFICATION_REQUIRED,
                policy.reason_code,
                candidates=plan.candidates,
            )

        if policy.decision == PolicyDecision.REQUIRE_CONFIRMATION:
            return self._finish(plan, ExecutionStatus.BLOCKED, policy.reason_code)

        if policy.decision == PolicyDecision.DENY:
            return self._finish(plan, ExecutionStatus.BLOCKED, policy.reason_code)

        try:
            if plan.intent == Intent.CREATE_TASK:
                # The direct "create task" command is an explicit request for
                # this reversible, in-memory operation.
                task_id = self._tasks.create_task(plan.target)
                return self._finish(
                    plan,
                    ExecutionStatus.COMPLETED,
                    "task_created",
                    task_id=task_id,
                )

            if plan.intent == Intent.LIST_TASKS:
                rows = tuple(self._tasks.list_tasks())
                return self._finish(
                    plan,
                    ExecutionStatus.COMPLETED,
                    "tasks_listed",
                    tasks=rows,
                )

            if plan.intent == Intent.OPEN_APP:
                # The app ID has been checked against the catalog above.
                if self._app_launcher is None:
                    return self._finish(
                        plan,
                        ExecutionStatus.ADAPTER_UNAVAILABLE,
                        "platform_adapter_unavailable",
                        display_target=plan.display_target,
                    )
                accepted = self._app_launcher.launch_app(plan.target)
                if accepted is not True:
                    return self._finish(
                        plan,
                        ExecutionStatus.FAILED,
                        "app_launch_not_confirmed",
                        display_target=plan.display_target,
                    )
                return self._finish(
                    plan,
                    ExecutionStatus.COMPLETED,
                    "app_launch_accepted",
                    display_target=plan.display_target,
                )

            return self._finish(plan, ExecutionStatus.BLOCKED, "intent_not_registered")
        except Exception:
            # Do not echo exception text: platform errors may contain paths,
            # identifiers or other sensitive details.
            return self._finish(plan, ExecutionStatus.FAILED, "handler_error")

    def task_engine(self) -> TaskEngine:
        """Return the in-memory task engine for trusted application services."""
        return self._tasks

    def audit_events(self) -> tuple[RuntimeAuditEvent, ...]:
        return tuple(self._events)

    def _finish(
        self,
        plan: IntentPlan,
        status: ExecutionStatus,
        reason_code: str,
        task_id: str | None = None,
        tasks: tuple[dict, ...] = (),
        display_target: str | None = None,
        candidates: tuple[str, ...] = (),
    ) -> RuntimeResult:
        self._sequence += 1
        self._events.append(RuntimeAuditEvent(
            sequence=self._sequence,
            timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            intent=plan.intent.value,
            status=status.value,
            reason_code=reason_code,
        ))
        if len(self._events) > self._audit_limit:
            del self._events[: len(self._events) - self._audit_limit]
        return RuntimeResult(
            status=status,
            intent=plan.intent,
            reason_code=reason_code,
            task_id=task_id,
            tasks=tasks,
            display_target=display_target,
            candidates=candidates,
        )
