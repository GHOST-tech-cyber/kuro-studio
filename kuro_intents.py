"""KURO Phase 2: stateless intent resolution and safety classification.

This module only converts a short natural-language command into a typed plan.
It never launches apps, calls a shell, contacts a network, or stores utterances.
Platform adapters and the execution layer are deliberately out of scope.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
import unicodedata
from typing import Iterable


class Intent(str, Enum):
    OPEN_APP = "OPEN_APP"
    CREATE_TASK = "CREATE_TASK"
    LIST_TASKS = "LIST_TASKS"
    UNKNOWN = "UNKNOWN"


class RouteStatus(str, Enum):
    READY = "READY"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    UNSUPPORTED = "UNSUPPORTED"


class ActionRisk(str, Enum):
    READ_ONLY = "READ_ONLY"
    LOCAL_REVERSIBLE = "LOCAL_REVERSIBLE"
    EXTERNAL = "EXTERNAL"
    DESTRUCTIVE = "DESTRUCTIVE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class AppEntry:
    app_id: str
    display_name: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class IntentPlan:
    intent: Intent
    status: RouteStatus
    risk: ActionRisk
    target: str | None = None
    display_target: str | None = None
    candidates: tuple[str, ...] = ()
    requires_confirmation: bool = False
    reason_code: str = "ok"


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    value = re.sub(r"[^\w\s-]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


class AppCatalog:
    """An allow-list of installed apps supplied by a platform adapter."""

    def __init__(self, apps: Iterable[AppEntry] = ()) -> None:
        self._apps: dict[str, AppEntry] = {}
        self._aliases: dict[str, set[str]] = {}
        for app in apps:
            self.register(app)

    def register(self, app: AppEntry) -> None:
        if not isinstance(app, AppEntry):
            raise TypeError("Only AppEntry records can be registered")
        if not isinstance(app.app_id, str) or not isinstance(app.display_name, str):
            raise ValueError("App ID and display name must be strings")
        app_id = app.app_id.strip()
        name = app.display_name.strip()
        if not app_id or len(app_id) > 100 or not name or len(name) > 80:
            raise ValueError("App ID and display name must be valid and bounded")
        if app_id in self._apps:
            raise ValueError(f"App already registered: {app_id}")
        if isinstance(app.aliases, (str, bytes)):
            raise ValueError("App aliases must be a collection of strings")
        try:
            aliases = tuple(app.aliases)
        except TypeError as exc:
            raise ValueError("App aliases must be a collection of strings") from exc
        if any(not isinstance(label, str) for label in aliases):
            raise ValueError("App aliases must contain only strings")

        # Validate every label before mutating either registry. A bad alias
        # must not leave behind a partially registered app.
        entry = AppEntry(app_id, name, aliases)
        alias_keys = []
        for label in (name, *aliases):
            key = _normalise(label)
            if not key or len(key) > 80:
                raise ValueError("App aliases must be non-empty and at most 80 characters")
            alias_keys.append(key)

        self._apps[app_id] = entry
        for key in alias_keys:
            self._aliases.setdefault(key, set()).add(app_id)

    def resolve(self, label: str) -> tuple[AppEntry | None, tuple[AppEntry, ...]]:
        ids = self._aliases.get(_normalise(label), set())
        entries = tuple(self._apps[item] for item in sorted(ids))
        if len(entries) == 1:
            return entries[0], entries
        return None, entries

    def get_by_id(self, app_id: str) -> AppEntry | None:
        """Return an allow-listed app by its platform ID, without fuzzy matching."""
        return self._apps.get(str(app_id))

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(app.display_name for app in self._apps.values()))


class IntentRouter:
    """Resolve a small safe command vocabulary without retaining user input."""

    _OPEN_RE = re.compile(r"^(?:please\s+)?(?:open|launch|start)\s+(.+?)\s*[.!?]*$", re.I)
    _CREATE_TASK_RE = re.compile(r"^(?:please\s+)?(?:create|add|make)\s+(?:a\s+)?task(?:\s*:\s*|\s+)(.+?)\s*[.!?]*$", re.I)
    _LIST_TASKS = {
        "show tasks", "list tasks", "show my tasks", "list my tasks",
        "what are my tasks", "what tasks do i have",
    }

    def __init__(self, app_catalog: AppCatalog) -> None:
        self._apps = app_catalog

    def resolve(self, utterance: str) -> IntentPlan:
        """Return a plan only. The original utterance is never retained."""
        if not isinstance(utterance, str):
            return self._unknown("invalid_input")
        clean = " ".join(utterance.strip().split())
        if not clean:
            return self._unknown("empty_input")
        if len(clean) > 240:
            return self._unknown("input_too_long")

        normal = _normalise(clean)
        if normal in self._LIST_TASKS:
            return IntentPlan(Intent.LIST_TASKS, RouteStatus.READY,
                              ActionRisk.READ_ONLY, reason_code="task_list_requested")

        match = self._OPEN_RE.fullmatch(clean)
        if match:
            requested = match.group(1).strip()
            app, matches = self._apps.resolve(requested)
            if app is not None:
                return IntentPlan(Intent.OPEN_APP, RouteStatus.READY,
                                  ActionRisk.LOCAL_REVERSIBLE, target=app.app_id,
                                  display_target=app.display_name,
                                  reason_code="app_exact_match")
            if matches:
                return IntentPlan(Intent.OPEN_APP, RouteStatus.NEEDS_CLARIFICATION,
                                  ActionRisk.LOCAL_REVERSIBLE,
                                  candidates=tuple(item.display_name for item in matches),
                                  reason_code="ambiguous_app_alias")
            return IntentPlan(Intent.OPEN_APP, RouteStatus.NEEDS_CLARIFICATION,
                              ActionRisk.LOCAL_REVERSIBLE,
                              reason_code="app_not_in_allow_list")

        match = self._CREATE_TASK_RE.fullmatch(clean)
        if match:
            title = match.group(1).strip()
            if not title or len(title) > 160:
                return self._unknown("invalid_task_title")
            return IntentPlan(Intent.CREATE_TASK, RouteStatus.READY,
                              ActionRisk.LOCAL_REVERSIBLE, target=title,
                              display_target=title, reason_code="task_creation_requested")

        # Potentially risky verbs are explicitly not mapped to an executable plan.
        risky = re.search(r"\b(delete|remove|send|pay|purchase|post|share|install|uninstall|format|wipe)\b", normal)
        if risky:
            return IntentPlan(Intent.UNKNOWN, RouteStatus.UNSUPPORTED,
                              ActionRisk.UNKNOWN, requires_confirmation=True,
                              reason_code="unsupported_side_effect")
        return self._unknown("no_supported_intent")

    @staticmethod
    def _unknown(reason: str) -> IntentPlan:
        return IntentPlan(Intent.UNKNOWN, RouteStatus.NEEDS_CLARIFICATION,
                          ActionRisk.UNKNOWN, reason_code=reason)
