"""KURO Phase 5: reusable capability catalogue for a universal assistant.

The catalogue describes cross-domain skills and their safety requirements.
It does not claim that a live provider or device adapter exists. Each skill
must be connected to a trusted adapter before it can return live information
or cause an external side effect.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable
import re


class AssistanceDomain(str, Enum):
    SHOPPING = "shopping"
    WEBSITES_AND_MEMBERSHIPS = "websites_and_memberships"
    FOOD_AND_NUTRITION = "food_and_nutrition"
    HEALTH_INFORMATION = "health_information"
    FITNESS_AND_MOVEMENT = "fitness_and_movement"
    LEARNING_AND_RESEARCH = "learning_and_research"
    MEDIA_DISCOVERY = "media_discovery"
    TRAVEL_AND_LOCAL = "travel_and_local"
    PRODUCTIVITY = "productivity"
    DEVICE_AND_APPS = "device_and_apps"
    SCREEN_ASSISTANCE = "screen_assistance"
    GENERAL = "general"


class AssistanceMode(str, Enum):
    RESEARCH = "research"
    COMPARE = "compare"
    EXPLAIN = "explain"
    PLAN = "plan"
    GUIDE = "guide"
    PREPARE = "prepare"
    HANDOFF = "handoff"
    SCREEN_HELP = "screen_help"


class ActionRisk(str, Enum):
    READ_ONLY = "read_only"
    LOCAL_REVERSIBLE = "local_reversible"
    EXTERNAL_VISIBLE = "external_visible"
    FINANCIAL = "financial"
    HEALTH_SENSITIVE = "health_sensitive"
    DESTRUCTIVE = "destructive"


class ApprovalRule(str, Enum):
    NONE = "none"
    USER_BEFORE_HANDOFF = "user_before_handoff"
    USER_FINAL_ACTION = "user_final_action"
    EACH_SCREEN_SESSION = "each_screen_session"
    EXPLICIT_SAVE = "explicit_save"


@dataclass(frozen=True)
class CapabilityDescriptor:
    capability_id: str
    domain: AssistanceDomain
    title: str
    purpose: str
    modes: tuple[AssistanceMode, ...]
    risk: ActionRisk
    approval: ApprovalRule
    requires_fresh_sources: bool = False
    requires_region: bool = False
    sensitive_data: bool = False
    default_retention: str = "NO_PERSISTENCE"
    examples: tuple[str, ...] = ()


def _cap(
    capability_id: str,
    domain: AssistanceDomain,
    title: str,
    purpose: str,
    modes: Iterable[AssistanceMode],
    risk: ActionRisk = ActionRisk.READ_ONLY,
    approval: ApprovalRule = ApprovalRule.NONE,
    *,
    fresh: bool = False,
    region: bool = False,
    sensitive: bool = False,
    examples: Iterable[str] = (),
) -> CapabilityDescriptor:
    if isinstance(examples, bytes):
        raise ValueError("Capability examples must be text")
    example_items = (examples,) if isinstance(examples, str) else tuple(examples)
    return CapabilityDescriptor(
        capability_id=capability_id,
        domain=domain,
        title=title,
        purpose=purpose,
        modes=tuple(modes),
        risk=risk,
        approval=approval,
        requires_fresh_sources=fresh,
        requires_region=region,
        sensitive_data=sensitive,
        examples=example_items,
    )


def default_capabilities() -> tuple[CapabilityDescriptor, ...]:
    """Return the built-in universal capability catalogue."""
    return (
        _cap("product_research", AssistanceDomain.SHOPPING, "Product research",
             "Find products that match the user's requirements and budget.",
             (AssistanceMode.RESEARCH, AssistanceMode.COMPARE, AssistanceMode.EXPLAIN,
              AssistanceMode.PREPARE, AssistanceMode.HANDOFF),
             ActionRisk.EXTERNAL_VISIBLE, ApprovalRule.USER_BEFORE_HANDOFF,
             fresh=True, region=True,
             examples=("Find a Hall-effect keyboard under ₹8,000 on Amazon.",
                       "Compare two phones by camera, battery and update support.")),
        _cap("product_shortlist", AssistanceDomain.SHOPPING, "Product shortlist",
             "Explain specifications, trade-offs and best-fit choices in simple language.",
             (AssistanceMode.COMPARE, AssistanceMode.EXPLAIN),
             fresh=True, region=True,
             examples=("Explain which keyboard is best for my use.",
                       "Show pros and cons before I decide.")),
        _cap("cart_handoff", AssistanceDomain.SHOPPING, "Shopping hand-off",
             "Prepare a user-reviewed product page or cart hand-off without placing an order.",
             (AssistanceMode.PREPARE, AssistanceMode.HANDOFF),
             ActionRisk.EXTERNAL_VISIBLE, ApprovalRule.USER_BEFORE_HANDOFF,
             fresh=True, region=True,
             examples=("Open the selected product page after I approve it.",
                       "Let me review the cart before I proceed.")),
        _cap("membership_comparison", AssistanceDomain.WEBSITES_AND_MEMBERSHIPS,
             "Membership comparison", "Compare membership tiers, benefits, renewal and cancellation terms.",
             (AssistanceMode.RESEARCH, AssistanceMode.COMPARE, AssistanceMode.EXPLAIN),
             fresh=True, region=True,
             examples=("Compare the monthly and annual plans.")),
        _cap("checkout_handoff", AssistanceDomain.WEBSITES_AND_MEMBERSHIPS,
             "Checkout hand-off", "Prepare a merchant checkout page but leave credentials, terms acceptance and payment to the user.",
             (AssistanceMode.PREPARE, AssistanceMode.HANDOFF),
             ActionRisk.FINANCIAL, ApprovalRule.USER_FINAL_ACTION,
             fresh=True, region=True,
             examples=("Show the final membership summary and open checkout after I confirm.")),
        _cap("recipe_guidance", AssistanceDomain.FOOD_AND_NUTRITION, "Recipe guidance",
             "Suggest recipes and explain ingredients, preparation and substitutions.",
             (AssistanceMode.RESEARCH, AssistanceMode.GUIDE, AssistanceMode.EXPLAIN),
             examples=("Give me a high-protein vegetarian rice recipe.",
                       "Suggest a meal using paneer and tomatoes.")),
        _cap("meal_planning", AssistanceDomain.FOOD_AND_NUTRITION, "Meal planning",
             "Create flexible meal and grocery plans from preferences and constraints.",
             (AssistanceMode.PLAN, AssistanceMode.COMPARE),
             sensitive=True,
             examples=("Make a simple weekly vegetarian meal plan.")),
        _cap("health_education", AssistanceDomain.HEALTH_INFORMATION, "Health information",
             "Explain general health information and help prepare questions for a qualified professional.",
             (AssistanceMode.RESEARCH, AssistanceMode.EXPLAIN, AssistanceMode.GUIDE),
             ActionRisk.HEALTH_SENSITIVE, ApprovalRule.NONE,
             fresh=True, sensitive=True,
             examples=("Explain this health term in simple language.",
                       "Help me prepare questions for a doctor.")),
        _cap("health_record_context", AssistanceDomain.HEALTH_INFORMATION, "Health data context",
             "Read only specifically permissioned health records when a user requests a relevant task.",
             (AssistanceMode.EXPLAIN, AssistanceMode.PLAN),
             ActionRisk.HEALTH_SENSITIVE, ApprovalRule.USER_BEFORE_HANDOFF,
             sensitive=True,
             examples=("Summarise the step count I allowed KURO to read.")),
        _cap("movement_coaching", AssistanceDomain.FITNESS_AND_MOVEMENT, "Movement coaching",
             "Explain common movements, beginner variations, form cues and general routines.",
             (AssistanceMode.GUIDE, AssistanceMode.PLAN, AssistanceMode.EXPLAIN),
             ActionRisk.HEALTH_SENSITIVE, ApprovalRule.NONE,
             sensitive=True,
             examples=("Show me how to perform a bodyweight squat.",
                       "Make a beginner-friendly mobility routine.")),
        _cap("concept_explainer", AssistanceDomain.LEARNING_AND_RESEARCH, "Concept explainer",
             "Explain unfamiliar topics using simple language, examples and step-by-step lessons.",
             (AssistanceMode.EXPLAIN, AssistanceMode.GUIDE),
             examples=("Explain Python variables like I am a beginner.",
                       "Simplify this paragraph.")),
        _cap("guided_practice", AssistanceDomain.LEARNING_AND_RESEARCH, "Guided practice",
             "Create short quizzes, worked examples and progressive exercises.",
             (AssistanceMode.PLAN, AssistanceMode.GUIDE),
             examples=("Quiz me on place values.",
                       "Give me three Python practice problems.")),
        _cap("media_availability", AssistanceDomain.MEDIA_DISCOVERY, "Media availability",
             "Find legal services that report a title as available in the selected region.",
             (AssistanceMode.RESEARCH, AssistanceMode.COMPARE),
             fresh=True, region=True,
             examples=("Where can I legally stream this movie in India?")),
        _cap("travel_planning", AssistanceDomain.TRAVEL_AND_LOCAL, "Travel and local research",
             "Compare current travel, route and local-service information.",
             (AssistanceMode.RESEARCH, AssistanceMode.COMPARE, AssistanceMode.PLAN),
             fresh=True, region=True,
             examples=("Plan a low-cost weekend trip.",
                       "Compare nearby transport options.")),
        _cap("task_orchestration", AssistanceDomain.PRODUCTIVITY, "Task orchestration",
             "Break a goal into tasks, priorities, dependencies and next steps.",
             (AssistanceMode.PLAN, AssistanceMode.GUIDE),
             ActionRisk.LOCAL_REVERSIBLE, ApprovalRule.NONE,
             examples=("Break my project into manageable steps.")),
        _cap("app_navigation", AssistanceDomain.DEVICE_AND_APPS, "App navigation",
             "Find an installed app and open it after a clear user request.",
             (AssistanceMode.GUIDE, AssistanceMode.HANDOFF),
             ActionRisk.LOCAL_REVERSIBLE, ApprovalRule.USER_BEFORE_HANDOFF,
             examples=("Open Gallery.",
                       "Show me the phone setting for Wi-Fi.")),
        _cap("screen_explanation", AssistanceDomain.SCREEN_ASSISTANCE, "Screen explanation",
             "Explain visible text, forms, questions and controls during a user-approved screen session.",
             (AssistanceMode.SCREEN_HELP, AssistanceMode.EXPLAIN, AssistanceMode.GUIDE),
             ActionRisk.HEALTH_SENSITIVE, ApprovalRule.EACH_SCREEN_SESSION,
             sensitive=True,
             examples=("Explain what this field means.",
                       "Help me understand this question on screen.")),
        _cap("screen_learning_note", AssistanceDomain.SCREEN_ASSISTANCE, "Screen learning note",
             "Turn a user-selected screen explanation into a note only after explicit save approval.",
             (AssistanceMode.SCREEN_HELP, AssistanceMode.PREPARE),
             ActionRisk.LOCAL_REVERSIBLE, ApprovalRule.EXPLICIT_SAVE,
             sensitive=True,
             examples=("Save this explanation to my learning notes.")),
        _cap("general_research", AssistanceDomain.GENERAL, "General research",
             "Research an open-ended question and distinguish verified facts from uncertainty.",
             (AssistanceMode.RESEARCH, AssistanceMode.COMPARE, AssistanceMode.EXPLAIN),
             fresh=True,
             examples=("Research the differences between two technologies.")),
    )


class CapabilityRegistry:
    """A registry of shared capabilities, not separate agents or models."""

    def __init__(self, descriptors: Iterable[CapabilityDescriptor] | None = None) -> None:
        self._items: dict[str, CapabilityDescriptor] = {}
        for descriptor in descriptors if descriptors is not None else default_capabilities():
            self.register(descriptor)

    def register(self, descriptor: CapabilityDescriptor) -> None:
        if not isinstance(descriptor, CapabilityDescriptor):
            raise TypeError("Only CapabilityDescriptor instances can be registered")
        capability_id = descriptor.capability_id
        if not isinstance(capability_id, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", capability_id):
            raise ValueError("Capability ID must be a lowercase identifier of 1-80 characters")
        if capability_id in self._items:
            raise ValueError(f"Duplicate capability ID: {capability_id}")
        if not isinstance(descriptor.domain, AssistanceDomain):
            raise ValueError("Capability domain must be a valid AssistanceDomain")
        if not isinstance(descriptor.title, str) or not descriptor.title.strip() or len(descriptor.title) > 100:
            raise ValueError("Capability title must contain 1-100 characters")
        if not isinstance(descriptor.purpose, str) or not descriptor.purpose.strip() or len(descriptor.purpose) > 500:
            raise ValueError("Capability purpose must contain 1-500 characters")
        if isinstance(descriptor.modes, (str, bytes)) or not isinstance(descriptor.modes, (tuple, list)) or not descriptor.modes:
            raise ValueError("A capability must support a collection of assistance modes")
        if any(not isinstance(mode, AssistanceMode) for mode in descriptor.modes):
            raise ValueError("Capability modes must be valid AssistanceMode values")
        if not isinstance(descriptor.risk, ActionRisk) or not isinstance(descriptor.approval, ApprovalRule):
            raise ValueError("Capability risk and approval rule must be valid enum values")
        if any(type(flag) is not bool for flag in (
            descriptor.requires_fresh_sources,
            descriptor.requires_region,
            descriptor.sensitive_data,
        )):
            raise ValueError("Capability flags must be booleans")
        if isinstance(descriptor.examples, (str, bytes)):
            raise ValueError("Capability examples must be a collection of strings, not one string")
        try:
            examples = tuple(descriptor.examples)
        except TypeError as exc:
            raise ValueError("Capability examples must be an iterable of strings") from exc
        if len(examples) > 20:
            raise ValueError("A capability can contain at most 20 examples")
        if any(not isinstance(example, str) or not example.strip() or len(example) > 300 for example in examples):
            raise ValueError("Capability examples must be non-empty strings of at most 300 characters")
        if not isinstance(descriptor.default_retention, str) or not descriptor.default_retention.strip() or len(descriptor.default_retention) > 40:
            raise ValueError("Capability retention label must be a bounded string")
        # Store tuple snapshots: frozen dataclasses can otherwise still contain
        # caller-owned mutable lists for modes or examples.
        stored = CapabilityDescriptor(
            capability_id=descriptor.capability_id,
            domain=descriptor.domain,
            title=descriptor.title,
            purpose=descriptor.purpose,
            modes=tuple(descriptor.modes),
            risk=descriptor.risk,
            approval=descriptor.approval,
            requires_fresh_sources=descriptor.requires_fresh_sources,
            requires_region=descriptor.requires_region,
            sensitive_data=descriptor.sensitive_data,
            default_retention=descriptor.default_retention,
            examples=examples,
        )
        self._items[capability_id] = stored

    def get(self, capability_id: str) -> CapabilityDescriptor | None:
        return self._items.get(capability_id)

    def for_domain(self, domain: AssistanceDomain) -> tuple[CapabilityDescriptor, ...]:
        if not isinstance(domain, AssistanceDomain):
            raise ValueError("A valid assistance domain is required")
        return tuple(item for item in self._items.values() if item.domain == domain)

    def all(self) -> tuple[CapabilityDescriptor, ...]:
        return tuple(self._items.values())

    def domains(self) -> tuple[AssistanceDomain, ...]:
        return tuple(AssistanceDomain)

    def allowed_modes(self, capability_id: str) -> tuple[AssistanceMode, ...]:
        descriptor = self.get(capability_id)
        return descriptor.modes if descriptor else ()

    def requires_user_gate(self, capability_id: str) -> bool:
        descriptor = self.get(capability_id)
        return descriptor is not None and descriptor.approval != ApprovalRule.NONE
