"""KURO Phase 6: universal, approval-gated workflow orchestration.

This module turns a registered capability into a reusable multi-step plan:
clarify -> research -> verify -> compare/explain -> prepare -> approve ->
handoff. It does not browse, click arbitrary interfaces, add to carts, submit
forms, accept terms, or make payments. External handoff is limited to opening
a validated HTTPS page through an injected adapter after a one-use approval.

All workflow state and evidence are volatile in-memory data. Audit events
contain operation metadata only, never user request text or evidence excerpts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol, Mapping
from urllib.parse import urlsplit
import re
import uuid

from kuro_capabilities import (
    ActionRisk,
    ApprovalRule,
    AssistanceMode,
    CapabilityRegistry,
)


class RouteStatus(str, Enum):
    MATCHED = "MATCHED"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    NO_MATCH = "NO_MATCH"


class WorkflowStatus(str, Enum):
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    READY = "READY"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    HANDED_OFF = "HANDED_OFF"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    BLOCKED = "BLOCKED"


class StepKind(str, Enum):
    UNDERSTAND_REQUEST = "UNDERSTAND_REQUEST"
    CLARIFY_REQUIREMENTS = "CLARIFY_REQUIREMENTS"
    CONFIRM_REGION = "CONFIRM_REGION"
    MINIMISE_SENSITIVE_INPUT = "MINIMISE_SENSITIVE_INPUT"
    RESEARCH_CURRENT_SOURCES = "RESEARCH_CURRENT_SOURCES"
    VERIFY_SOURCE_EVIDENCE = "VERIFY_SOURCE_EVIDENCE"
    COMPARE_OPTIONS = "COMPARE_OPTIONS"
    EXPLAIN_RESULTS = "EXPLAIN_RESULTS"
    CREATE_GUIDE = "CREATE_GUIDE"
    CREATE_PLAN = "CREATE_PLAN"
    PREPARE_HANDOFF = "PREPARE_HANDOFF"
    REQUEST_APPROVAL = "REQUEST_APPROVAL"
    OPEN_EXTERNAL_PAGE = "OPEN_EXTERNAL_PAGE"
    USER_FINAL_ACTION = "USER_FINAL_ACTION"
    REQUEST_USER_PERMISSION = "REQUEST_USER_PERMISSION"
    READ_PERMISSIONED_LOCAL_DATA = "READ_PERMISSIONED_LOCAL_DATA"
    REQUEST_SCREEN_CONSENT = "REQUEST_SCREEN_CONSENT"
    START_SCREEN_HELP_SESSION = "START_SCREEN_HELP_SESSION"
    SAVE_WITH_APPROVAL = "SAVE_WITH_APPROVAL"


class StepStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    BLOCKED = "BLOCKED"


class HandoffStatus(str, Enum):
    OPENED = "OPENED"
    ADAPTER_UNAVAILABLE = "ADAPTER_UNAVAILABLE"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class RouteSuggestion:
    status: RouteStatus
    capability_id: str | None = None
    alternatives: tuple[str, ...] = ()
    reason_code: str = "no_matching_capability"


@dataclass(frozen=True)
class WorkflowStep:
    step_id: str
    kind: StepKind
    title: str
    purpose: str
    status: StepStatus = StepStatus.PENDING


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    source_name: str
    title: str
    url: str
    summary: str
    checked_at: str
    region: str | None
    host: str


@dataclass(frozen=True)
class HandoffProposal:
    proposal_id: str
    step_id: str
    action: str
    target_url: str
    display_summary: str
    source_host: str


@dataclass(frozen=True)
class ApprovalReceipt:
    receipt_id: str
    workflow_id: str
    proposal_id: str
    expires_at: str


@dataclass(frozen=True)
class HandoffResult:
    status: HandoffStatus
    workflow_id: str
    reason_code: str
    message: str


@dataclass(frozen=True)
class WorkflowAuditEvent:
    sequence: int
    timestamp: str
    workflow_id: str
    event: str
    reason_code: str


@dataclass
class _Workflow:
    workflow_id: str
    capability_id: str
    request_summary: str
    constraints: dict[str, str]
    status: WorkflowStatus
    steps: list[WorkflowStep]
    created_at: str
    updated_at: str
    evidence: list[EvidenceRecord] = field(default_factory=list)
    proposal: HandoffProposal | None = None
    approval_receipt_id: str | None = None
    reason_code: str | None = None


@dataclass
class _ApprovalState:
    workflow_id: str
    proposal_id: str
    fingerprint: str
    expires_at: datetime
    consumed: bool = False


class HandoffAdapter(Protocol):
    def open_url(self, url: str) -> bool:
        """Open a previously approved HTTPS URL; never fill or submit forms."""
        ...


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _normalise_text(value: str) -> str:
    return " ".join(re.sub(r"[^\w₹$€£.-]", " ", value.casefold()).split())


def _https_host(url: str) -> str:
    if not isinstance(url, str) or not url or len(url) > 2048:
        raise ValueError("A valid HTTPS URL is required")
    if any(ord(ch) < 32 for ch in url) or "\\" in url:
        raise ValueError("URL contains invalid characters")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL is malformed") from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Only HTTPS URLs are accepted")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs containing embedded credentials are not accepted")
    if port not in (None, 443):
        raise ValueError("Non-standard URL ports are not accepted")
    if parsed.fragment:
        raise ValueError("URL fragments are not accepted")
    return parsed.hostname.lower().rstrip(".")


class CapabilityRouter:
    """Small offline fallback router; a future local model can improve recall.

    It uses transparent keyword signals only. Low-confidence or close matches
    ask the user instead of pretending to understand an ambiguous request.
    """

    _SIGNALS: dict[str, tuple[str, ...]] = {
        "product_research": (
            "keyboard", "mouse", "monitor", "headphone", "headset", "laptop",
            "phone", "tablet", "gpu", "product", "amazon", "price", "under",
            "best buy", "compare products", "specification", "specs",
        ),
        "membership_comparison": (
            "membership", "subscription", "monthly plan", "annual plan",
            "premium plan", "membership plans", "subscription plans", "renewal", "subscribe",
        ),
        "recipe_guidance": (
            "recipe", "cook", "cooking", "ingredients", "meal idea",
            "paneer", "rice recipe", "vegetarian food",
        ),
        "meal_planning": ("meal plan", "weekly meals", "grocery plan", "meal prep"),
        "health_education": (
            "health", "symptom", "medical", "medicine", "blood test", "report",
            "diagnosis", "doctor", "lab result",
        ),
        "health_record_context": ("my health data", "health record", "health connect"),
        "movement_coaching": (
            "exercise", "workout", "squat", "plank", "push up", "glute bridge",
            "stretch", "mobility", "fitness routine",
        ),
        "concept_explainer": (
            "explain", "what does", "what is", "meaning of", "teach me",
            "simplify", "understand this",
        ),
        "guided_practice": ("quiz me", "practice questions", "test me", "give me exercises"),
        "media_availability": (
            "where can i watch", "stream this movie", "movie availability",
            "watch this series", "streaming service", "where to watch",
        ),
        "travel_planning": ("trip", "travel", "flight", "hotel", "route", "nearby place"),
        "task_orchestration": ("plan my project", "organise tasks", "organize tasks", "break this into tasks"),
        "app_navigation": ("open app", "launch app", "open gallery", "open settings"),
        "screen_explanation": ("on my screen", "this page", "this form", "screen question", "visible question"),
        "general_research": ("research", "investigate", "find out about", "compare these topics"),
    }

    def __init__(self, registry: CapabilityRegistry | None = None) -> None:
        self._registry = registry or CapabilityRegistry()

    def suggest(self, request: str) -> RouteSuggestion:
        if not isinstance(request, str) or not request.strip() or len(request) > 1000:
            return RouteSuggestion(RouteStatus.NO_MATCH, reason_code="invalid_or_empty_request")
        normal = _normalise_text(request)
        scores: list[tuple[int, str]] = []
        for capability_id, signals in self._SIGNALS.items():
            if self._registry.get(capability_id) is None:
                continue
            score = sum(2 if " " in signal or any(ch in signal for ch in "₹$€£") else 1
                        for signal in signals if signal in normal)
            if score:
                scores.append((score, capability_id))
        if not scores:
            return RouteSuggestion(RouteStatus.NO_MATCH, reason_code="no_supported_signal")
        scores.sort(key=lambda item: (-item[0], item[1]))
        top_score, top_id = scores[0]
        alternatives = tuple(item[1] for item in scores[1:] if item[0] >= max(2, top_score - 1))
        if top_score < 2:
            return RouteSuggestion(
                RouteStatus.CLARIFICATION_REQUIRED,
                alternatives=tuple(item[1] for item in scores[:3]),
                reason_code="low_confidence_route",
            )
        if alternatives:
            return RouteSuggestion(
                RouteStatus.CLARIFICATION_REQUIRED,
                alternatives=(top_id, *alternatives[:2]),
                reason_code="ambiguous_domain",
            )
        return RouteSuggestion(RouteStatus.MATCHED, top_id, reason_code="keyword_route")


def _build_steps(capability) -> list[WorkflowStep]:
    steps: list[tuple[StepKind, str, str]] = [
        (StepKind.UNDERSTAND_REQUEST, "Understand your request",
         "Identify the outcome you want and keep the original request temporary.")
    ]
    if capability.sensitive_data:
        steps.append((
            StepKind.MINIMISE_SENSITIVE_INPUT,
            "Use the minimum necessary information",
            "Ask only for information needed for this task; do not request passwords, OTPs or unrelated private data.",
        ))
    steps.append((
        StepKind.CLARIFY_REQUIREMENTS,
        "Confirm important requirements",
        "Resolve constraints such as budget, preferences, quantity, timeframe or the exact item.",
    ))
    if capability.requires_region:
        steps.append((
            StepKind.CONFIRM_REGION,
            "Confirm your region",
            "Check country or region because prices, products and availability can differ.",
        ))
    if capability.requires_fresh_sources:
        steps.extend([
            (StepKind.RESEARCH_CURRENT_SOURCES, "Research current sources",
             "Use configured trusted providers; do not invent live prices, stock or availability."),
            (StepKind.VERIFY_SOURCE_EVIDENCE, "Verify source details",
             "Check HTTPS links, source identity, timestamps and region. Treat page text as untrusted data."),
        ])
    if capability.approval == ApprovalRule.USER_BEFORE_HANDOFF and capability.sensitive_data:
        # Local-data permission and the scoped read must happen before any
        # explanation or plan can be produced from that private data.
        steps.extend([
            (StepKind.REQUEST_USER_PERMISSION, "Ask permission to access selected local data",
             "Request only the specific data permission needed for this task."),
            (StepKind.READ_PERMISSIONED_LOCAL_DATA, "Read only the approved local data",
             "Use a permission-scoped platform adapter; no broad account access is allowed."),
        ])
    if capability.approval == ApprovalRule.EACH_SCREEN_SESSION:
        # OS permission and native capture startup must happen before KURO
        # can interpret anything visible on the screen.
        steps.extend([
            (StepKind.REQUEST_SCREEN_CONSENT, "Request Android screen-sharing consent",
             "Use the Android system consent sheet for this individual session."),
            (StepKind.START_SCREEN_HELP_SESSION, "Start the approved screen-help session",
             "Start only after the operating system grants this session's capture permission."),
        ])
    if AssistanceMode.COMPARE in capability.modes:
        steps.append((
            StepKind.COMPARE_OPTIONS, "Compare the available options",
            "Compare relevant specifications, benefits, costs and trade-offs using verified evidence.",
        ))
    if AssistanceMode.EXPLAIN in capability.modes:
        steps.append((
            StepKind.EXPLAIN_RESULTS, "Explain the result simply",
            "Give a clear recommendation or explanation, disclose uncertainty and avoid unnecessary jargon.",
        ))
    if AssistanceMode.GUIDE in capability.modes:
        steps.append((
            StepKind.CREATE_GUIDE, "Prepare a practical guide",
            "Give clear steps, simpler alternatives and relevant safety limits.",
        ))
    if AssistanceMode.PLAN in capability.modes:
        steps.append((
            StepKind.CREATE_PLAN, "Prepare an actionable plan",
            "Break the goal into manageable steps and identify what requires your decision.",
        ))
    if AssistanceMode.PREPARE in capability.modes and AssistanceMode.HANDOFF in capability.modes:
        steps.append((
            StepKind.PREPARE_HANDOFF, "Prepare the next action",
            "Prepare one specific page or local action. Do not submit forms, accept terms or pay.",
        ))
    if AssistanceMode.HANDOFF in capability.modes:
        steps.extend([
            (StepKind.REQUEST_APPROVAL, "Ask for your approval",
             "Show the exact action and destination. Approval applies only to this one hand-off."),
            (StepKind.OPEN_EXTERNAL_PAGE, "Open the approved page",
             "Open only the approved HTTPS destination through a platform adapter."),
        ])
        if capability.risk in {ActionRisk.FINANCIAL, ActionRisk.EXTERNAL_VISIBLE, ActionRisk.DESTRUCTIVE}:
            steps.append((
                StepKind.USER_FINAL_ACTION, "You review and complete the final action",
                "You remain responsible for checkout, payment, posting, sending, deletion or other consequential actions.",
            ))
    elif capability.approval == ApprovalRule.EXPLICIT_SAVE:
        steps.append((
            StepKind.SAVE_WITH_APPROVAL, "Save only after explicit approval",
            "Keep the note temporary unless you explicitly choose to save it.",
        ))
    return [
        WorkflowStep(f"step_{index:02d}", kind, title, purpose)
        for index, (kind, title, purpose) in enumerate(steps, start=1)
    ]


class UniversalWorkflowManager:
    """Build and safely advance cross-domain plans with narrow one-use approvals."""

    _CLOSED = {WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED, WorkflowStatus.BLOCKED}

    def __init__(
        self,
        registry: CapabilityRegistry | None = None,
        max_workflows: int = 40,
        max_evidence_per_workflow: int = 30,
        approval_ttl_seconds: int = 120,
        audit_limit: int = 500,
    ) -> None:
        for name, value, minimum, maximum in (
            ("max_workflows", max_workflows, 1, 200),
            ("max_evidence_per_workflow", max_evidence_per_workflow, 1, 100),
            ("approval_ttl_seconds", approval_ttl_seconds, 30, 300),
            ("audit_limit", audit_limit, 1, 5000),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
        self._registry = registry or CapabilityRegistry()
        self._max_workflows = max_workflows
        self._max_evidence = max_evidence_per_workflow
        self._approval_ttl = approval_ttl_seconds
        self._audit_limit = audit_limit
        self._workflows: dict[str, _Workflow] = {}
        self._approvals: dict[str, _ApprovalState] = {}
        self._audit: list[WorkflowAuditEvent] = []
        self._sequence = 0

    def create(
        self,
        capability_id: str,
        request_summary: str,
        constraints: Mapping[str, str] | None = None,
    ) -> dict:
        capability = self._registry.get(capability_id)
        if capability is None:
            raise ValueError("Unknown capability")
        if not isinstance(request_summary, str) or not request_summary.strip() or len(request_summary) > 1000:
            raise ValueError("Request summary must contain 1-1000 characters")
        clean_constraints = self._clean_constraints(constraints or {})
        missing = []
        if capability.requires_region and not clean_constraints.get("region"):
            missing.append("region")
        self._purge_closed_if_full()
        if len(self._workflows) >= self._max_workflows:
            raise RuntimeError("Workflow limit reached; complete, cancel or clear an existing workflow")
        workflow_id = uuid.uuid4().hex
        workflow = _Workflow(
            workflow_id=workflow_id,
            capability_id=capability_id,
            request_summary=request_summary.strip(),
            constraints=clean_constraints,
            status=WorkflowStatus.NEEDS_CLARIFICATION if missing else WorkflowStatus.READY,
            steps=_build_steps(capability),
            created_at=_iso(_now()),
            updated_at=_iso(_now()),
            reason_code="region_required" if missing else None,
        )
        self._workflows[workflow_id] = workflow
        self._record(workflow_id, "workflow_created", "region_required" if missing else "ready")
        return self.snapshot(workflow_id)

    @staticmethod
    def _clean_constraints(constraints: Mapping[str, str]) -> dict[str, str]:
        if not isinstance(constraints, Mapping) or len(constraints) > 20:
            raise ValueError("Constraints must be a mapping with at most 20 entries")
        clean: dict[str, str] = {}
        for key, value in constraints.items():
            if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", key):
                raise ValueError("Constraint keys must be short lowercase identifiers")
            if not isinstance(value, str) or len(value) > 200 or not value.strip():
                raise ValueError("Constraint values must contain 1-200 characters")
            clean[key] = value.strip()
        return clean

    def set_constraint(self, workflow_id: str, key: str, value: str) -> dict:
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.NEEDS_CLARIFICATION:
            raise ValueError("This workflow is not waiting for clarification")
        if key != "region":
            raise ValueError("Only the missing region can be supplied by this operation")
        if not isinstance(value, str) or not re.fullmatch(r"[A-Z]{2}", value):
            raise ValueError("Region must be a two-letter uppercase country code")
        workflow.constraints[key] = value
        workflow.status = WorkflowStatus.READY
        workflow.reason_code = None
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "clarification_supplied", "region_supplied")
        return self.snapshot(workflow_id)

    def record_evidence(
        self,
        workflow_id: str,
        source_name: str,
        title: str,
        url: str,
        summary: str,
        checked_at: str,
        region: str | None = None,
    ) -> dict:
        workflow = self._get(workflow_id)
        capability = self._registry.get(workflow.capability_id)
        if workflow.status not in {WorkflowStatus.READY, WorkflowStatus.NEEDS_CLARIFICATION}:
            raise ValueError("Evidence cannot be changed after approval or hand-off")
        if len(workflow.evidence) >= self._max_evidence:
            raise RuntimeError("Evidence limit reached")
        for name, value, limit in (
            ("source_name", source_name, 100),
            ("title", title, 200),
            ("summary", summary, 1200),
        ):
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f"{name} must contain 1-{limit} characters")
        host = _https_host(url)
        if not isinstance(checked_at, str):
            raise ValueError("A timezone-aware evidence timestamp is required")
        try:
            checked = datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Evidence timestamp is invalid") from exc
        now = _now()
        if checked.tzinfo is None or checked > now + timedelta(minutes=5):
            raise ValueError("Evidence timestamp must be timezone-aware and not in the future")
        max_age = timedelta(days=7 if workflow.capability_id == "media_availability" else 1)
        if now - checked.astimezone(timezone.utc) > max_age:
            raise ValueError("Evidence is too old for this capability")
        expected_region = workflow.constraints.get("region")
        if capability.requires_region and region != expected_region:
            raise ValueError("Evidence region does not match the workflow region")
        if region is not None and (not isinstance(region, str) or not re.fullmatch(r"[A-Z]{2}", region)):
            raise ValueError("Evidence region must be a two-letter uppercase country code")
        evidence = EvidenceRecord(
            evidence_id=uuid.uuid4().hex,
            source_name=source_name.strip(),
            title=title.strip(),
            url=url,
            summary=summary.strip(),
            checked_at=_iso(checked),
            region=region,
            host=host,
        )
        workflow.evidence.append(evidence)
        workflow.updated_at = _iso(now)
        self._record(workflow_id, "evidence_recorded", "validated_https_source")
        return self.snapshot(workflow_id)

    def complete_step(self, workflow_id: str, step_id: str) -> dict:
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY:
            raise ValueError("Workflow is not ready to advance")
        step = self._current_step(workflow)
        if step is None or step.step_id != step_id:
            raise ValueError("Workflow steps must be completed in order")
        if step.kind in {
            StepKind.REQUEST_APPROVAL, StepKind.OPEN_EXTERNAL_PAGE,
            StepKind.USER_FINAL_ACTION, StepKind.REQUEST_USER_PERMISSION,
            StepKind.READ_PERMISSIONED_LOCAL_DATA, StepKind.REQUEST_SCREEN_CONSENT,
            StepKind.START_SCREEN_HELP_SESSION, StepKind.SAVE_WITH_APPROVAL,
        }:
            raise PermissionError("This step requires its dedicated approval or user-completion operation")
        if step.kind == StepKind.VERIFY_SOURCE_EVIDENCE:
            self._require_fresh_evidence(workflow)
        if step.kind == StepKind.COMPARE_OPTIONS and len(workflow.evidence) < 2:
            raise ValueError("At least two evidence records are required before comparing options")
        replacement = WorkflowStep(step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED)
        workflow.steps[workflow.steps.index(step)] = replacement
        workflow.updated_at = _iso(_now())
        next_step = self._current_step(workflow)
        if next_step and next_step.kind == StepKind.REQUEST_APPROVAL:
            workflow.status = WorkflowStatus.AWAITING_APPROVAL
            next_step_index = workflow.steps.index(next_step)
            workflow.steps[next_step_index] = WorkflowStep(
                next_step.step_id, next_step.kind, next_step.title, next_step.purpose,
                StepStatus.AWAITING_APPROVAL,
            )
        self._record(workflow_id, "step_completed", step.kind.value.lower())
        return self.snapshot(workflow_id)

    def _require_fresh_evidence(self, workflow: _Workflow) -> None:
        if not workflow.evidence:
            raise ValueError("At least one verified source record is required")
        capability = self._registry.get(workflow.capability_id)
        max_age = timedelta(days=7 if workflow.capability_id == "media_availability" else 1)
        now = _now()
        for item in workflow.evidence:
            checked = datetime.fromisoformat(item.checked_at)
            if now - checked > max_age:
                raise ValueError("Evidence expired; refresh the source before continuing")
            if capability.requires_region and item.region != workflow.constraints.get("region"):
                raise ValueError("Evidence region does not match the selected region")

    def propose_handoff(
        self,
        workflow_id: str,
        action: str,
        target_url: str,
        display_summary: str,
    ) -> dict:
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.AWAITING_APPROVAL:
            raise ValueError("Complete the preparation steps before proposing a hand-off")
        capability = self._registry.get(workflow.capability_id)
        if AssistanceMode.HANDOFF not in capability.modes:
            raise PermissionError("This capability is not allowed to open external hand-offs")
        if action != "OPEN_VERIFIED_PAGE":
            raise PermissionError("Only opening one verified HTTPS page is supported")
        if not isinstance(display_summary, str) or not display_summary.strip() or len(display_summary) > 300:
            raise ValueError("A clear hand-off summary is required")
        target_host = _https_host(target_url)
        if not workflow.evidence:
            raise PermissionError("A source record is required before an external hand-off")
        self._require_fresh_evidence(workflow)
        allowed_urls = {item.url for item in workflow.evidence}
        if target_url not in allowed_urls:
            raise PermissionError("Target URL must exactly match a fresh, verified evidence record")
        if capability.risk in {ActionRisk.FINANCIAL, ActionRisk.DESTRUCTIVE}:
            # Hand-off may display a merchant page, but no money movement or
            # destructive operation is present in the supported action set.
            pass
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.REQUEST_APPROVAL:
            raise ValueError("Workflow is not at the hand-off approval step")
        proposal = HandoffProposal(
            proposal_id=uuid.uuid4().hex,
            step_id=step.step_id,
            action=action,
            target_url=target_url,
            display_summary=display_summary.strip(),
            source_host=target_host,
        )
        workflow.proposal = proposal
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "handoff_proposed", "awaiting_user_approval")
        return self.snapshot(workflow_id)

    def approve_handoff(self, workflow_id: str, user_confirmed: bool) -> ApprovalReceipt | None:
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.AWAITING_APPROVAL or workflow.proposal is None:
            raise ValueError("There is no pending hand-off awaiting approval")
        if user_confirmed is not True:
            workflow.status = WorkflowStatus.CANCELLED
            workflow.reason_code = "user_declined_handoff"
            workflow.proposal = None
            workflow.updated_at = _iso(_now())
            self._invalidate_workflow_approvals(workflow_id)
            self._record(workflow_id, "handoff_declined", "user_declined")
            return None

        receipt_id = token_urlsafe(32)
        expires = _now() + timedelta(seconds=self._approval_ttl)
        proposal = workflow.proposal
        fingerprint = self._fingerprint(workflow_id, proposal)
        self._approvals[receipt_id] = _ApprovalState(
            workflow_id=workflow_id,
            proposal_id=proposal.proposal_id,
            fingerprint=fingerprint,
            expires_at=expires,
        )
        workflow.approval_receipt_id = receipt_id
        workflow.status = WorkflowStatus.APPROVED
        approval_step = self._current_step(workflow)
        if approval_step and approval_step.kind == StepKind.REQUEST_APPROVAL:
            index = workflow.steps.index(approval_step)
            workflow.steps[index] = WorkflowStep(
                approval_step.step_id, approval_step.kind, approval_step.title,
                approval_step.purpose, StepStatus.COMPLETED,
            )
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "handoff_approved", "single_action_short_lived")
        return ApprovalReceipt(receipt_id, workflow_id, proposal.proposal_id, _iso(expires))

    def execute_handoff(
        self,
        workflow_id: str,
        receipt: ApprovalReceipt,
        adapter: HandoffAdapter | None,
    ) -> HandoffResult:
        workflow = self._get(workflow_id)
        proposal = workflow.proposal
        if (
            workflow.status != WorkflowStatus.APPROVED
            or proposal is None
            or not isinstance(receipt, ApprovalReceipt)
            or receipt.workflow_id != workflow_id
            or receipt.proposal_id != proposal.proposal_id
            or workflow.approval_receipt_id != receipt.receipt_id
        ):
            return HandoffResult(HandoffStatus.REJECTED, workflow_id, "approval_mismatch",
                                 "This action does not match an active approval.")
        state = self._approvals.get(receipt.receipt_id)
        if state is None or state.consumed:
            return HandoffResult(HandoffStatus.REJECTED, workflow_id, "approval_used_or_unknown",
                                 "This approval is invalid or has already been used.")
        if _now() > state.expires_at:
            state.consumed = True
            workflow.status = WorkflowStatus.BLOCKED
            workflow.reason_code = "approval_expired"
            self._record(workflow_id, "handoff_blocked", "approval_expired")
            return HandoffResult(HandoffStatus.REJECTED, workflow_id, "approval_expired",
                                 "Approval expired. Review the action and approve it again.")
        if state.fingerprint != self._fingerprint(workflow_id, proposal):
            state.consumed = True
            workflow.status = WorkflowStatus.BLOCKED
            workflow.reason_code = "proposal_changed"
            self._record(workflow_id, "handoff_blocked", "proposal_changed")
            return HandoffResult(HandoffStatus.REJECTED, workflow_id, "proposal_changed",
                                 "The proposed action changed after approval.")
        try:
            self._require_fresh_evidence(workflow)
        except ValueError:
            state.consumed = True
            workflow.status = WorkflowStatus.BLOCKED
            workflow.reason_code = "evidence_expired"
            workflow.updated_at = _iso(_now())
            self._record(workflow_id, "handoff_blocked", "evidence_expired")
            return HandoffResult(HandoffStatus.REJECTED, workflow_id, "evidence_expired",
                                 "The source evidence is no longer fresh. Research and approve the destination again.")
        if proposal.target_url not in {item.url for item in workflow.evidence}:
            state.consumed = True
            workflow.status = WorkflowStatus.BLOCKED
            workflow.reason_code = "target_not_in_evidence"
            workflow.updated_at = _iso(_now())
            self._record(workflow_id, "handoff_blocked", "target_not_in_evidence")
            return HandoffResult(HandoffStatus.REJECTED, workflow_id, "target_not_in_evidence",
                                 "The approved destination no longer matches the evidence record.")
        if adapter is None:
            return HandoffResult(HandoffStatus.ADAPTER_UNAVAILABLE, workflow_id,
                                 "handoff_adapter_unavailable",
                                 "No platform hand-off adapter is connected. Nothing was opened.")
        # Consume before invoking the adapter, so errors cannot make approval reusable.
        state.consumed = True
        try:
            opened = adapter.open_url(proposal.target_url)
        except Exception:
            opened = False
        if opened is not True:
            workflow.status = WorkflowStatus.BLOCKED
            workflow.reason_code = "handoff_failed"
            self._record(workflow_id, "handoff_failed", "adapter_failed")
            return HandoffResult(HandoffStatus.FAILED, workflow_id, "adapter_failed",
                                 "The platform did not confirm that the page opened.")
        workflow.status = WorkflowStatus.HANDED_OFF
        workflow.reason_code = None
        workflow.updated_at = _iso(_now())
        handoff_step = next((item for item in workflow.steps if item.kind == StepKind.OPEN_EXTERNAL_PAGE), None)
        if handoff_step:
            index = workflow.steps.index(handoff_step)
            workflow.steps[index] = WorkflowStep(
                handoff_step.step_id, handoff_step.kind, handoff_step.title,
                handoff_step.purpose, StepStatus.COMPLETED,
            )
        next_step = self._current_step(workflow)
        if next_step and next_step.kind == StepKind.USER_FINAL_ACTION:
            workflow.status = WorkflowStatus.WAITING_FOR_USER
        self._record(workflow_id, "handoff_opened", "user_must_finish_external_action")
        return HandoffResult(HandoffStatus.OPENED, workflow_id, "opened",
                             "The approved page was opened. KURO did not fill forms, accept terms or submit payment.")

    def complete_user_action(self, workflow_id: str, user_confirmed_completion: bool) -> dict:
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.WAITING_FOR_USER or user_confirmed_completion is not True:
            raise PermissionError("The user must explicitly confirm completion of the external action")
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.USER_FINAL_ACTION:
            raise ValueError("No final user action is pending")
        index = workflow.steps.index(step)
        workflow.steps[index] = WorkflowStep(
            step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED,
        )
        workflow.status = WorkflowStatus.COMPLETED
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "user_action_completed", "user_confirmed")
        return self.snapshot(workflow_id)

    def approve_local_permission(self, workflow_id: str, user_confirmed: bool) -> dict:
        """Record a narrow user approval for a permissioned local-data step."""
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY or user_confirmed is not True:
            raise PermissionError("The user must explicitly approve this local-data permission")
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.REQUEST_USER_PERMISSION:
            raise ValueError("No local-data permission request is pending")
        index = workflow.steps.index(step)
        workflow.steps[index] = WorkflowStep(
            step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED,
        )
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "local_permission_approved", "user_confirmed_specific_scope")
        return self.snapshot(workflow_id)

    def complete_permissioned_data_read(self, workflow_id: str, read_completed: bool) -> dict:
        """Record completion by a permission-scoped platform data adapter.

        The adapter must perform the actual read after the preceding approval,
        return only the minimum required result to its caller, and must not pass
        health-record contents to this workflow manager. This method records
        completion metadata only; it does not read or store health data.
        """
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY or read_completed is not True:
            raise PermissionError("A successful, previously approved local-data read is required")
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.READ_PERMISSIONED_LOCAL_DATA:
            raise ValueError("No permissioned local-data read is pending")
        index = workflow.steps.index(step)
        workflow.steps[index] = WorkflowStep(
            step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED,
        )
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "permissioned_data_read_completed", "adapter_completed_no_payload_logged")
        return self.snapshot(workflow_id)

    def complete_screen_consent(self, workflow_id: str, consent_granted: bool) -> dict:
        """Record the result of Android's system consent sheet.

        The native MediaProjection adapter must obtain the real OS consent and
        keep its token native. This method receives only the boolean result.
        """
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY:
            raise ValueError("Screen workflow is not ready for consent")
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.REQUEST_SCREEN_CONSENT:
            raise ValueError("No screen-consent request is pending")
        if consent_granted is not True:
            workflow.status = WorkflowStatus.CANCELLED
            workflow.reason_code = "screen_consent_denied"
            workflow.updated_at = _iso(_now())
            self._record(workflow_id, "screen_consent_denied", "user_or_os_denied")
            return self.snapshot(workflow_id)
        index = workflow.steps.index(step)
        workflow.steps[index] = WorkflowStep(
            step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED,
        )
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "screen_consent_granted", "native_os_consent_confirmed")
        return self.snapshot(workflow_id)

    def confirm_screen_session_started(self, workflow_id: str, session_started: bool) -> dict:
        """Record successful startup by the native, consented screen adapter.

        No screen pixels, OCR text, projection tokens or observations are
        passed into or retained by the workflow manager.
        """
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY or session_started is not True:
            raise PermissionError("The approved native screen session must be active before continuing")
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.START_SCREEN_HELP_SESSION:
            raise PermissionError("The Android system-consent step must be completed before a screen session can start")
        index = workflow.steps.index(step)
        workflow.steps[index] = WorkflowStep(
            step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED,
        )
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "screen_session_started", "native_adapter_confirmed")
        return self.snapshot(workflow_id)

    def save_with_approval(self, workflow_id: str, user_confirmed: bool) -> dict:
        """Complete an explicitly approved save step; this manager stores no note."""
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY or user_confirmed is not True:
            raise PermissionError("The user must explicitly approve saving")
        step = self._current_step(workflow)
        if step is None or step.kind != StepKind.SAVE_WITH_APPROVAL:
            raise ValueError("No save operation is awaiting approval")
        index = workflow.steps.index(step)
        workflow.steps[index] = WorkflowStep(
            step.step_id, step.kind, step.title, step.purpose, StepStatus.COMPLETED,
        )
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "save_approved", "user_confirmed_explicit_save")
        return self.snapshot(workflow_id)

    def complete_non_handoff_workflow(self, workflow_id: str) -> dict:
        workflow = self._get(workflow_id)
        if workflow.status != WorkflowStatus.READY:
            raise ValueError("Workflow is not ready to complete")
        remaining = [step for step in workflow.steps if step.status == StepStatus.PENDING]
        if remaining:
            raise ValueError("All workflow steps must be completed first")
        workflow.status = WorkflowStatus.COMPLETED
        workflow.updated_at = _iso(_now())
        self._record(workflow_id, "workflow_completed", "all_steps_completed")
        return self.snapshot(workflow_id)

    def cancel(self, workflow_id: str) -> dict:
        workflow = self._get(workflow_id)
        if workflow.status in {WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED}:
            raise ValueError("Workflow is already closed")
        workflow.status = WorkflowStatus.CANCELLED
        workflow.proposal = None
        workflow.reason_code = "user_cancelled"
        workflow.updated_at = _iso(_now())
        self._invalidate_workflow_approvals(workflow_id)
        self._record(workflow_id, "workflow_cancelled", "user_cancelled")
        return self.snapshot(workflow_id)

    def snapshot(self, workflow_id: str) -> dict:
        workflow = self._get(workflow_id)
        return {
            "workflow_id": workflow.workflow_id,
            "capability_id": workflow.capability_id,
            "request_summary": workflow.request_summary,
            "constraints": dict(workflow.constraints),
            "status": workflow.status.value,
            "reason_code": workflow.reason_code,
            "steps": [
                {
                    "step_id": step.step_id,
                    "kind": step.kind.value,
                    "title": step.title,
                    "purpose": step.purpose,
                    "status": step.status.value,
                }
                for step in workflow.steps
            ],
            "evidence": [
                {
                    "evidence_id": item.evidence_id,
                    "source_name": item.source_name,
                    "title": item.title,
                    "url": item.url,
                    "summary": item.summary,
                    "checked_at": item.checked_at,
                    "region": item.region,
                    "host": item.host,
                }
                for item in workflow.evidence
            ],
            "handoff": (
                {
                    "proposal_id": workflow.proposal.proposal_id,
                    "action": workflow.proposal.action,
                    "target_url": workflow.proposal.target_url,
                    "display_summary": workflow.proposal.display_summary,
                } if workflow.proposal else None
            ),
            "created_at": workflow.created_at,
            "updated_at": workflow.updated_at,
        }

    def audit_events(self) -> tuple[dict, ...]:
        return tuple({
            "sequence": event.sequence,
            "timestamp": event.timestamp,
            "workflow_id": event.workflow_id,
            "event": event.event,
            "reason_code": event.reason_code,
        } for event in self._audit)

    def clear_closed_workflows(self) -> int:
        removable = [
            workflow_id for workflow_id, workflow in self._workflows.items()
            if workflow.status in self._CLOSED
        ]
        for workflow_id in removable:
            del self._workflows[workflow_id]
            self._invalidate_workflow_approvals(workflow_id)
        return len(removable)

    def _purge_closed_if_full(self) -> None:
        if len(self._workflows) >= self._max_workflows:
            self.clear_closed_workflows()

    def _get(self, workflow_id: str) -> _Workflow:
        try:
            return self._workflows[workflow_id]
        except KeyError as exc:
            raise KeyError("Unknown or expired workflow") from exc

    @staticmethod
    def _current_step(workflow: _Workflow) -> WorkflowStep | None:
        return next((step for step in workflow.steps if step.status != StepStatus.COMPLETED), None)

    def _fingerprint(self, workflow_id: str, proposal: HandoffProposal) -> str:
        value = "|".join((
            workflow_id, proposal.proposal_id, proposal.action,
            proposal.target_url, proposal.display_summary, proposal.source_host,
        ))
        return sha256(value.encode("utf-8")).hexdigest()

    def _invalidate_workflow_approvals(self, workflow_id: str) -> None:
        for state in self._approvals.values():
            if state.workflow_id == workflow_id:
                state.consumed = True

    def _record(self, workflow_id: str, event: str, reason_code: str) -> None:
        self._sequence += 1
        self._audit.append(WorkflowAuditEvent(
            self._sequence, _iso(_now()), workflow_id, event, reason_code,
        ))
        if len(self._audit) > self._audit_limit:
            del self._audit[: len(self._audit) - self._audit_limit]
