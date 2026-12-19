import unittest
from dataclasses import replace
from datetime import datetime, timezone, timedelta

from kuro_checkout import (
    CheckoutResultCode, CheckoutState, MembershipAssistant, MembershipPlan,
)


def plans():
    checked = datetime.now(timezone.utc).isoformat()
    return [
        MembershipPlan(
            "monthly", "Monthly", "199.00", "INR", "1 month",
            "Automatically renews monthly until cancelled",
            "Cancel from account settings before the next renewal",
            "GST included in the displayed amount",
            ("HD streaming", "Two devices"),
            "https://example.com/membership",
            "https://example.com/checkout/monthly", checked,
        ),
        MembershipPlan(
            "annual", "Annual", "1999.00", "INR", "1 year",
            "Automatically renews yearly until cancelled",
            "Cancel from account settings before renewal",
            "GST included in the displayed amount",
            ("HD streaming", "Four devices", "Offline downloads"),
            "https://example.com/membership",
            "https://example.com/checkout/annual", checked,
        ),
    ]


class FakeBrowser:
    def __init__(self, succeeds=True, raises=False):
        self.succeeds = succeeds
        self.raises = raises
        self.opened = []

    def open_url(self, url):
        self.opened.append(url)
        if self.raises:
            raise RuntimeError("private browser error")
        return self.succeeds


class MembershipAssistantTests(unittest.TestCase):
    def setUp(self):
        self.assistant = MembershipAssistant()
        self.started = self.assistant.begin("Example Media", "https://example.com/membership", plans())
        self.session_id = self.started.session_id

    def test_begin_presents_options_without_opening_checkout(self):
        self.assertEqual(self.started.code, CheckoutResultCode.OPTIONS_PRESENTED)
        self.assertEqual(self.started.state, CheckoutState.OPTIONS_READY)
        self.assertEqual(len(self.started.available_plans), 2)

    def test_plan_selection_returns_complete_review(self):
        result = self.assistant.select_plan(self.session_id, "annual")
        self.assertEqual(result.code, CheckoutResultCode.REVIEW_PRESENTED)
        self.assertEqual(result.review.plan_name, "Annual")
        self.assertEqual(result.review.price_amount, "1999.00")
        self.assertIn("yearly", result.review.renewal_terms)
        self.assertIn("GST", result.review.tax_terms)
        self.assertIn("Offline downloads", result.review.included_features)

    def test_cannot_open_checkout_before_user_confirmation(self):
        browser = FakeBrowser()
        result = self.assistant.open_checkout(self.session_id, browser)
        self.assertEqual(result.code, CheckoutResultCode.BLOCKED)
        self.assertEqual(browser.opened, [])

    def test_membership_features_are_snapshotted_when_session_begins(self):
        features = ["HD streaming", "Offline downloads"]
        plan = replace(plans()[0], included_features=features)
        result = self.assistant.begin("Example", "https://merchant.example/plans", [plan])
        features.append("Unlimited devices")

        review = self.assistant.select_plan(result.session_id, plan.plan_id).review
        self.assertEqual(review.included_features, ("HD streaming", "Offline downloads"))

    def test_unknown_plan_is_not_selected(self):
        result = self.assistant.select_plan(self.session_id, "premium-admin")
        self.assertEqual(result.code, CheckoutResultCode.BLOCKED)
        self.assertEqual(result.state, CheckoutState.OPTIONS_READY)

    def test_user_can_decline_plan_and_cancel(self):
        self.assistant.select_plan(self.session_id, "monthly")
        result = self.assistant.confirm_plan(self.session_id, user_confirmed=False)
        self.assertEqual(result.code, CheckoutResultCode.CANCELLED)
        self.assertEqual(result.state, CheckoutState.CANCELLED)

    def test_checkout_opens_only_after_confirmation(self):
        self.assistant.select_plan(self.session_id, "monthly")
        ready = self.assistant.confirm_plan(self.session_id, user_confirmed=True)
        self.assertEqual(ready.code, CheckoutResultCode.READY_TO_OPEN)
        browser = FakeBrowser()
        opened = self.assistant.open_checkout(self.session_id, browser)
        self.assertEqual(opened.code, CheckoutResultCode.OPENED)
        self.assertEqual(opened.state, CheckoutState.CHECKOUT_OPENED)
        self.assertEqual(browser.opened, ["https://example.com/checkout/monthly"])
        self.assertIn("payment", opened.message.lower())

    def test_browser_adapter_unavailable_does_not_mark_opened(self):
        self.assistant.select_plan(self.session_id, "annual")
        self.assistant.confirm_plan(self.session_id, user_confirmed=True)
        result = self.assistant.open_checkout(self.session_id, None)
        self.assertEqual(result.code, CheckoutResultCode.ADAPTER_UNAVAILABLE)
        self.assertEqual(result.state, CheckoutState.READY_TO_OPEN)

    def test_browser_failure_does_not_claim_success(self):
        self.assistant.select_plan(self.session_id, "annual")
        self.assistant.confirm_plan(self.session_id, user_confirmed=True)
        result = self.assistant.open_checkout(self.session_id, FakeBrowser(succeeds=False))
        self.assertEqual(result.code, CheckoutResultCode.OPEN_FAILED)
        self.assertEqual(result.state, CheckoutState.READY_TO_OPEN)

    def test_browser_exception_is_sanitized(self):
        self.assistant.select_plan(self.session_id, "annual")
        self.assistant.confirm_plan(self.session_id, user_confirmed=True)
        result = self.assistant.open_checkout(self.session_id, FakeBrowser(raises=True))
        self.assertEqual(result.code, CheckoutResultCode.OPEN_FAILED)
        self.assertNotIn("private browser error", result.message)

    def test_cannot_cancel_after_handoff(self):
        self.assistant.select_plan(self.session_id, "monthly")
        self.assistant.confirm_plan(self.session_id, user_confirmed=True)
        self.assistant.open_checkout(self.session_id, FakeBrowser())
        self.assertEqual(self.assistant.cancel(self.session_id).code, CheckoutResultCode.BLOCKED)

    def test_invalid_non_https_url_is_rejected(self):
        bad = replace(plans()[0], checkout_url="http://example.com/checkout")
        with self.assertRaises(ValueError):
            MembershipAssistant().begin("Example", "https://example.com/membership", [bad])

    def test_cross_domain_checkout_is_rejected(self):
        bad = replace(plans()[0], checkout_url="https://payments.example-pay.com/checkout")
        with self.assertRaises(ValueError):
            MembershipAssistant().begin("Example", "https://example.com/membership", [bad])

    def test_embedded_credentials_are_rejected(self):
        bad = replace(plans()[0], checkout_url="https://user:pass@example.com/checkout")
        with self.assertRaises(ValueError):
            MembershipAssistant().begin("Example", "https://example.com/membership", [bad])

    def test_nonstandard_port_and_fragment_are_rejected(self):
        for url in ("https://example.com:8443/checkout", "https://example.com/checkout#pay"):
            bad = replace(plans()[0], checkout_url=url)
            with self.subTest(url=url), self.assertRaises(ValueError):
                MembershipAssistant().begin("Example", "https://example.com/membership", [bad])

    def test_missing_required_disclosures_are_rejected(self):
        for field, value in (("renewal_terms", ""), ("tax_terms", ""), ("cancellation_terms", "")):
            bad = replace(plans()[0], **{field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                MembershipAssistant().begin("Example", "https://example.com/membership", [bad])

    def test_invalid_amount_and_currency_are_rejected(self):
        for field, value in (("price_amount", "NaN"), ("price_amount", "1.999"), ("currency", "rs")):
            bad = replace(plans()[0], **{field: value})
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                MembershipAssistant().begin("Example", "https://example.com/membership", [bad])

    def test_stale_or_timezone_naive_price_quotes_are_rejected(self):
        stale = replace(plans()[0], checked_at=(datetime.now(timezone.utc) - timedelta(days=2)).isoformat())
        naive = replace(plans()[0], checked_at="2026-12-20T00:00:00")
        for plan in (stale, naive):
            with self.subTest(checked_at=plan.checked_at), self.assertRaises(ValueError):
                MembershipAssistant().begin("Example", "https://example.com/membership", [plan])

    def test_duplicate_plan_ids_are_rejected(self):
        options = plans()
        options[1] = replace(options[1], plan_id="monthly")
        with self.assertRaises(ValueError):
            MembershipAssistant().begin("Example", "https://example.com/membership", options)

    def test_unknown_session_is_rejected(self):
        with self.assertRaises(KeyError):
            self.assistant.select_plan("not-a-session", "monthly")


if __name__ == "__main__":
    unittest.main(verbosity=2)
