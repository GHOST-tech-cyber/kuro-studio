"""KURO Phase 4: user-in-the-loop membership checkout guidance.

This module prepares and reviews a membership choice, then asks an injected
browser adapter to open the merchant's HTTPS checkout page. It never submits
payment, enters credentials, stores payment details, or accepts terms for the
user. State is held in memory only.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Protocol
from urllib.parse import urlsplit
import uuid
import re


class CheckoutState(str, Enum):
    OPTIONS_READY = "OPTIONS_READY"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    READY_TO_OPEN = "READY_TO_OPEN"
    CHECKOUT_OPENED = "CHECKOUT_OPENED"
    CANCELLED = "CANCELLED"


class CheckoutResultCode(str, Enum):
    OPTIONS_PRESENTED = "OPTIONS_PRESENTED"
    REVIEW_PRESENTED = "REVIEW_PRESENTED"
    READY_TO_OPEN = "READY_TO_OPEN"
    OPENED = "OPENED"
    CANCELLED = "CANCELLED"
    BLOCKED = "BLOCKED"
    ADAPTER_UNAVAILABLE = "ADAPTER_UNAVAILABLE"
    OPEN_FAILED = "OPEN_FAILED"


@dataclass(frozen=True)
class MembershipPlan:
    plan_id: str
    name: str
    price_amount: str
    currency: str
    billing_period: str
    renewal_terms: str
    cancellation_terms: str
    tax_terms: str
    included_features: tuple[str, ...]
    source_url: str
    checkout_url: str
    checked_at: str


@dataclass(frozen=True)
class MembershipReview:
    session_id: str
    merchant_name: str
    plan_id: str
    plan_name: str
    price_amount: str
    currency: str
    billing_period: str
    renewal_terms: str
    cancellation_terms: str
    tax_terms: str
    included_features: tuple[str, ...]
    source_url: str
    checkout_url: str
    reminder: str = "Review the merchant's final amount and terms before paying. KURO will not make the payment."


@dataclass(frozen=True)
class CheckoutResult:
    code: CheckoutResultCode
    session_id: str
    state: CheckoutState
    message: str
    review: MembershipReview | None = None
    available_plans: tuple[tuple[str, str], ...] = ()


@dataclass
class _CheckoutSession:
    session_id: str
    merchant_name: str
    source_host: str
    plans: dict[str, MembershipPlan]
    state: CheckoutState = CheckoutState.OPTIONS_READY
    selected_plan_id: str | None = None


class BrowserAdapter(Protocol):
    """Android/desktop adapter. The adapter must open a URL, not auto-pay."""

    def open_url(self, url: str) -> bool:
        """Return True only when the operating system accepts the URL launch."""
        ...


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
        raise ValueError("Checkout URLs must not contain fragments")
    return parsed.hostname.lower().rstrip(".")


def _validate_plan(plan: MembershipPlan, merchant_host: str) -> None:
    if not isinstance(plan, MembershipPlan):
        raise ValueError("Membership options must be MembershipPlan records")
    if not isinstance(plan.plan_id, str) or not plan.plan_id.strip() or len(plan.plan_id) > 80:
        raise ValueError("Plan ID must contain 1-80 characters")
    if not isinstance(plan.name, str) or not plan.name.strip() or len(plan.name) > 100:
        raise ValueError("Plan name must contain 1-100 characters")
    if not isinstance(plan.price_amount, str):
        raise ValueError("Membership price must be supplied as a decimal string")
    try:
        amount = Decimal(plan.price_amount)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("Membership price must be a valid decimal amount") from exc
    if not amount.is_finite() or amount < 0 or amount > Decimal("1000000000"):
        raise ValueError("Membership price is outside the accepted range")
    if amount.as_tuple().exponent < -2:
        raise ValueError("Membership price must use no more than two decimal places")
    if not isinstance(plan.currency, str) or not re.fullmatch(r"[A-Z]{3}", plan.currency):
        raise ValueError("Currency must be a three-letter uppercase ASCII code")
    for field_name, value, maximum in (
        ("billing_period", plan.billing_period, 80),
        ("renewal_terms", plan.renewal_terms, 300),
        ("cancellation_terms", plan.cancellation_terms, 300),
        ("tax_terms", plan.tax_terms, 300),
    ):
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError(f"{field_name} must be clearly provided")
    if not isinstance(plan.included_features, (tuple, list)) or not plan.included_features or len(plan.included_features) > 30:
        raise ValueError("At least one and no more than 30 plan features must be listed")
    if any(not isinstance(item, str) or not item.strip() or len(item) > 160 for item in plan.included_features):
        raise ValueError("Plan features must be non-empty and bounded")
    if not isinstance(plan.checked_at, str):
        raise ValueError("A timezone-aware price check timestamp is required")
    try:
        checked_at = datetime.fromisoformat(plan.checked_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Price check timestamp is invalid") from exc
    if checked_at.tzinfo is None:
        raise ValueError("Price check timestamp must include a timezone")
    now = datetime.now(timezone.utc)
    if checked_at > now + timedelta(minutes=5):
        raise ValueError("Price check timestamp cannot be in the future")
    if now - checked_at.astimezone(timezone.utc) > timedelta(hours=24):
        raise ValueError("Membership price details are older than 24 hours and must be refreshed")
    source_host = _https_host(plan.source_url)
    checkout_host = _https_host(plan.checkout_url)
    if source_host != merchant_host or checkout_host != merchant_host:
        raise ValueError("Source and checkout pages must stay on the selected merchant host")


class MembershipAssistant:
    """A transparent checkout co-pilot that stops before payment."""

    def __init__(self, session_limit: int = 20) -> None:
        if isinstance(session_limit, bool) or not isinstance(session_limit, int) or session_limit < 1:
            raise ValueError("session_limit must be a positive integer")
        self._session_limit = session_limit
        self._sessions: dict[str, _CheckoutSession] = {}

    def begin(self, merchant_name: str, source_url: str,
              plans: tuple[MembershipPlan, ...] | list[MembershipPlan]) -> CheckoutResult:
        if not isinstance(merchant_name, str) or not merchant_name.strip() or len(merchant_name) > 100:
            raise ValueError("Merchant name must contain 1-100 characters")
        if not isinstance(plans, (tuple, list)) or not plans or len(plans) > 20:
            raise ValueError("Provide between 1 and 20 membership options")
        source_host = _https_host(source_url)
        checked: dict[str, MembershipPlan] = {}
        for plan in plans:
            _validate_plan(plan, source_host)
            if plan.plan_id in checked:
                raise ValueError("Duplicate plan IDs are not allowed")
            if _https_host(plan.source_url) != source_host:
                raise ValueError("All membership options must come from the same merchant host")
            # MembershipPlan is frozen, but callers may pass a mutable list
            # for included_features. Store an immutable snapshot so later
            # caller mutations cannot alter a reviewed checkout session.
            checked[plan.plan_id] = replace(
                plan,
                included_features=tuple(plan.included_features),
            )
        if len(self._sessions) >= self._session_limit:
            finished = [
                key for key, value in self._sessions.items()
                if value.state in {CheckoutState.CANCELLED, CheckoutState.CHECKOUT_OPENED}
            ]
            for key in finished:
                del self._sessions[key]
            if len(self._sessions) >= self._session_limit:
                raise RuntimeError("Too many active checkout sessions; cancel or finish one first")
        session_id = uuid.uuid4().hex
        session = _CheckoutSession(session_id, merchant_name.strip(), source_host, checked)
        self._sessions[session_id] = session
        return CheckoutResult(
            CheckoutResultCode.OPTIONS_PRESENTED, session_id, session.state,
            "Membership options are ready. Choose one to review; nothing has been purchased.",
            available_plans=tuple((item.plan_id, item.name) for item in checked.values()),
        )

    def select_plan(self, session_id: str, plan_id: str) -> CheckoutResult:
        session = self._get_session(session_id)
        if session.state != CheckoutState.OPTIONS_READY:
            return self._blocked(session, "A plan can only be selected while options are being presented.")
        plan = session.plans.get(plan_id)
        if plan is None:
            return self._blocked(session, "That plan is not in the verified options list.")
        session.selected_plan_id = plan_id
        session.state = CheckoutState.REVIEW_REQUIRED
        review = self._review(session, plan)
        return CheckoutResult(
            CheckoutResultCode.REVIEW_PRESENTED, session_id, session.state,
            "Review the price, billing period, renewal, cancellation and tax terms before confirming.",
            review=review,
        )

    def confirm_plan(self, session_id: str, user_confirmed: bool) -> CheckoutResult:
        session = self._get_session(session_id)
        if session.state != CheckoutState.REVIEW_REQUIRED or not session.selected_plan_id:
            return self._blocked(session, "There is no selected plan awaiting confirmation.")
        if user_confirmed is not True:
            session.state = CheckoutState.CANCELLED
            return CheckoutResult(CheckoutResultCode.CANCELLED, session_id, session.state,
                                  "Membership selection cancelled. No checkout was opened.")
        session.state = CheckoutState.READY_TO_OPEN
        return CheckoutResult(
            CheckoutResultCode.READY_TO_OPEN, session_id, session.state,
            "Plan confirmed. The next step only opens the merchant checkout page; payment remains yours.",
            review=self._review(session, session.plans[session.selected_plan_id]),
        )

    def open_checkout(self, session_id: str, browser: BrowserAdapter | None) -> CheckoutResult:
        session = self._get_session(session_id)
        if session.state != CheckoutState.READY_TO_OPEN or not session.selected_plan_id:
            return self._blocked(session, "Confirm the complete membership summary before opening checkout.")
        if browser is None:
            return CheckoutResult(
                CheckoutResultCode.ADAPTER_UNAVAILABLE, session_id, session.state,
                "A platform browser adapter is not installed. No page was opened.",
                review=self._review(session, session.plans[session.selected_plan_id]),
            )
        plan = session.plans[session.selected_plan_id]
        _validate_plan(plan, session.source_host)
        try:
            opened = browser.open_url(plan.checkout_url)
        except Exception:
            opened = False
        if opened is not True:
            return CheckoutResult(
                CheckoutResultCode.OPEN_FAILED, session_id, session.state,
                "The browser did not confirm that checkout was opened. No payment was made.",
                review=self._review(session, plan),
            )
        session.state = CheckoutState.CHECKOUT_OPENED
        return CheckoutResult(
            CheckoutResultCode.OPENED, session_id, session.state,
            "Merchant checkout opened. KURO will not enter payment details or submit payment; complete or cancel it yourself.",
            review=self._review(session, plan),
        )

    def cancel(self, session_id: str) -> CheckoutResult:
        session = self._get_session(session_id)
        if session.state == CheckoutState.CHECKOUT_OPENED:
            return self._blocked(session, "Checkout has already been handed to the merchant. Cancel it on the merchant page.")
        session.state = CheckoutState.CANCELLED
        return CheckoutResult(CheckoutResultCode.CANCELLED, session_id, session.state,
                              "Membership flow cancelled. No payment was made by KURO.")

    def _get_session(self, session_id: str) -> _CheckoutSession:
        try:
            return self._sessions[session_id]
        except KeyError as exc:
            raise KeyError("Unknown or expired checkout session") from exc

    @staticmethod
    def _review(session: _CheckoutSession, plan: MembershipPlan) -> MembershipReview:
        return MembershipReview(
            session_id=session.session_id, merchant_name=session.merchant_name,
            plan_id=plan.plan_id, plan_name=plan.name,
            price_amount=str(Decimal(plan.price_amount).quantize(Decimal("0.01"))),
            currency=plan.currency, billing_period=plan.billing_period,
            renewal_terms=plan.renewal_terms, cancellation_terms=plan.cancellation_terms,
            tax_terms=plan.tax_terms, included_features=tuple(plan.included_features),
            source_url=plan.source_url, checkout_url=plan.checkout_url,
        )

    @staticmethod
    def _blocked(session: _CheckoutSession, message: str) -> CheckoutResult:
        return CheckoutResult(CheckoutResultCode.BLOCKED, session.session_id, session.state, message)
