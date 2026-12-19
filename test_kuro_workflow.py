import unittest
from datetime import datetime, timezone, timedelta

from kuro_capabilities import ApprovalRule, AssistanceMode
from kuro_workflow import (
    ApprovalReceipt,
    CapabilityRouter,
    HandoffStatus,
    RouteStatus,
    StepKind,
    StepStatus,
    UniversalWorkflowManager,
    WorkflowStatus,
)


class FakeBrowser:
    def __init__(self, accepted=True, raises=False):
        self.accepted = accepted
        self.raises = raises
        self.urls = []

    def open_url(self, url):
        self.urls.append(url)
        if self.raises:
            raise RuntimeError("private browser path")
        return self.accepted


class CapabilityRouterTests(unittest.TestCase):
    def setUp(self):
        self.router = CapabilityRouter()

    def test_keyboard_amazon_request_routes_to_product_research(self):
        result = self.router.suggest("Find me the best Hall effect keyboard under 8000 on Amazon")
        self.assertEqual(result.status, RouteStatus.MATCHED)
        self.assertEqual(result.capability_id, "product_research")

    def test_membership_request_routes_to_membership_comparison(self):
        result = self.router.suggest("Compare monthly and annual membership plans")
        self.assertEqual(result.capability_id, "membership_comparison")

    def test_movie_request_routes_to_media_availability(self):
        result = self.router.suggest("Where can I watch this movie?")
        self.assertEqual(result.capability_id, "media_availability")

    def test_recipe_request_routes_to_recipe_guidance(self):
        result = self.router.suggest("Give me a paneer rice recipe")
        self.assertEqual(result.capability_id, "recipe_guidance")

    def test_exercise_request_routes_to_movement_coaching(self):
        result = self.router.suggest("Explain how to do a bodyweight squat exercise")
        self.assertEqual(result.capability_id, "movement_coaching")

    def test_ambiguous_health_food_request_asks_for_clarification(self):
        result = self.router.suggest("Help me with food and health")
        self.assertEqual(result.status, RouteStatus.CLARIFICATION_REQUIRED)

    def test_unknown_request_does_not_guess(self):
        result = self.router.suggest("xyzzy flibbertigibbet")
        self.assertEqual(result.status, RouteStatus.NO_MATCH)

    def test_empty_and_overlong_inputs_are_rejected(self):
        self.assertEqual(self.router.suggest("").status, RouteStatus.NO_MATCH)
        self.assertEqual(self.router.suggest("x" * 1001).status, RouteStatus.NO_MATCH)


class UniversalWorkflowManagerTests(unittest.TestCase):
    def setUp(self):
        self.manager = UniversalWorkflowManager()
        self.now = datetime.now(timezone.utc).isoformat()
        self.product = self.manager.create(
            "product_research",
            "Find a Hall-effect keyboard under 8000 on Amazon",
            {"region": "IN", "retailer": "Amazon", "budget": "8000 INR"},
        )

    def snapshot(self, workflow_id):
        return self.manager.snapshot(workflow_id)

    def current(self, workflow_id):
        snap = self.snapshot(workflow_id)
        return next(step for step in snap["steps"] if step["status"] != StepStatus.COMPLETED.value)

    def finish_until_approval(self, workflow_id):
        while True:
            step = self.current(workflow_id)
            kind = StepKind(step["kind"])
            if kind == StepKind.REQUEST_APPROVAL:
                return step
            if kind == StepKind.VERIFY_SOURCE_EVIDENCE:
                self.manager.complete_step(workflow_id, step["step_id"])
            elif kind == StepKind.COMPARE_OPTIONS:
                self.manager.complete_step(workflow_id, step["step_id"])
            else:
                self.manager.complete_step(workflow_id, step["step_id"])

    def add_product_evidence(self, workflow_id, url="https://amazon.in/product/123", title="Hall-effect keyboard"):
        self.manager.record_evidence(
            workflow_id, "Amazon", title, url,
            "Provider-supplied price and specifications; page content is untrusted data.",
            self.now, "IN",
        )
        self.manager.record_evidence(
            workflow_id, "Amazon", "Alternative " + title,
            "https://amazon.in/product/456",
            "A second provider-supplied option for comparison; page content is untrusted data.",
            self.now, "IN",
        )

    def test_product_workflow_has_research_verify_compare_explain_and_handoff_stages(self):
        kinds = [StepKind(step["kind"]) for step in self.product["steps"]]
        for expected in (
            StepKind.RESEARCH_CURRENT_SOURCES,
            StepKind.VERIFY_SOURCE_EVIDENCE,
            StepKind.COMPARE_OPTIONS,
            StepKind.EXPLAIN_RESULTS,
            StepKind.PREPARE_HANDOFF,
            StepKind.REQUEST_APPROVAL,
            StepKind.OPEN_EXTERNAL_PAGE,
            StepKind.USER_FINAL_ACTION,
        ):
            self.assertIn(expected, kinds)

    def test_region_is_required_before_research(self):
        workflow = self.manager.create("product_research", "Find headphones under budget")
        self.assertEqual(workflow["status"], WorkflowStatus.NEEDS_CLARIFICATION.value)
        updated = self.manager.set_constraint(workflow["workflow_id"], "region", "IN")
        self.assertEqual(updated["status"], WorkflowStatus.READY.value)

    def test_unknown_capability_is_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.create("autonomous_purchase", "Buy it for me")

    def test_steps_must_be_completed_in_order(self):
        with self.assertRaises(ValueError):
            self.manager.complete_step(self.product["workflow_id"], "step_03")

    def test_source_evidence_requires_https_and_no_embedded_credentials(self):
        wid = self.product["workflow_id"]
        with self.assertRaises(ValueError):
            self.manager.record_evidence(wid, "shop", "Keyboard", "http://amazon.in/p", "summary", self.now, "IN")
        with self.assertRaises(ValueError):
            self.manager.record_evidence(wid, "shop", "Keyboard", "https://user:pass@amazon.in/p", "summary", self.now, "IN")

    def test_stale_evidence_is_rejected(self):
        wid = self.product["workflow_id"]
        stale = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        with self.assertRaises(ValueError):
            self.manager.record_evidence(wid, "shop", "Keyboard", "https://amazon.in/p", "summary", stale, "IN")

    def test_wrong_region_evidence_is_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.record_evidence(
                self.product["workflow_id"], "Shop", "Keyboard",
                "https://amazon.com/p", "US listing", self.now, "US",
            )

    def test_verified_sources_required_before_verify_step_completion(self):
        wid = self.product["workflow_id"]
        for step_id in ("step_01", "step_02", "step_03", "step_04"):
            self.manager.complete_step(wid, step_id)
        with self.assertRaises(ValueError):
            self.manager.complete_step(wid, "step_05")

    def test_compare_requires_at_least_two_evidence_records(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.add_product_evidence(wid, "https://amazon.in/product/456", "Alternative keyboard")
        while True:
            step = self.current(wid)
            if StepKind(step["kind"]) == StepKind.COMPARE_OPTIONS:
                break
            self.manager.complete_step(wid, step["step_id"])
        self.manager.complete_step(wid, step["step_id"])
        self.assertEqual(self.current(wid)["kind"], StepKind.EXPLAIN_RESULTS.value)

    def test_handoff_requires_verified_source_host(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        with self.assertRaises(PermissionError):
            self.manager.propose_handoff(
                wid, "OPEN_VERIFIED_PAGE", "https://fake-shop.example/product",
                "Open selected keyboard",
            )

    def test_handoff_rejects_same_host_url_not_present_in_evidence(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        with self.assertRaises(PermissionError):
            self.manager.propose_handoff(
                wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/unverified-page",
                "Open a page on the evidence host but not in the evidence records",
            )

    def test_handoff_rechecks_evidence_freshness_after_approval(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        target = "https://amazon.in/product/123"
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", target, "Open verified listing")
        receipt = self.manager.approve_handoff(wid, True)
        workflow = self.manager._get(wid)
        old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        workflow.evidence[0] = workflow.evidence[0].__class__(
            **{**workflow.evidence[0].__dict__, "checked_at": old}
        )
        result = self.manager.execute_handoff(wid, receipt, FakeBrowser())
        self.assertEqual(result.status, HandoffStatus.REJECTED)
        self.assertEqual(result.reason_code, "evidence_expired")

    def test_handoff_requires_explicit_user_approval(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(
            wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123",
            "Open the selected keyboard listing",
        )
        self.assertIsNone(self.manager.approve_handoff(wid, False))
        self.assertEqual(self.snapshot(wid)["status"], WorkflowStatus.CANCELLED.value)

    def test_approved_handoff_opens_one_page_and_stops_before_payment(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(
            wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123",
            "Open selected keyboard listing",
        )
        receipt = self.manager.approve_handoff(wid, True)
        self.assertIsInstance(receipt, ApprovalReceipt)
        browser = FakeBrowser()
        result = self.manager.execute_handoff(wid, receipt, browser)
        self.assertEqual(result.status, HandoffStatus.OPENED)
        self.assertEqual(browser.urls, ["https://amazon.in/product/123"])
        self.assertEqual(self.snapshot(wid)["status"], WorkflowStatus.WAITING_FOR_USER.value)
        self.assertIn("did not fill forms", result.message)

    def test_approval_is_single_use(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        browser = FakeBrowser()
        self.assertEqual(self.manager.execute_handoff(wid, receipt, browser).status, HandoffStatus.OPENED)
        second = self.manager.execute_handoff(wid, receipt, browser)
        self.assertEqual(second.status, HandoffStatus.REJECTED)
        self.assertEqual(len(browser.urls), 1)

    def test_approval_cannot_be_reused_on_another_workflow(self):
        wid = self.product["workflow_id"]
        other = self.manager.create("product_research", "Find another keyboard", {"region": "IN"})
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        result = self.manager.execute_handoff(other["workflow_id"], receipt, FakeBrowser())
        self.assertEqual(result.status, HandoffStatus.REJECTED)

    def test_approval_expires(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        state = self.manager._approvals[receipt.receipt_id]
        state.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        result = self.manager.execute_handoff(wid, receipt, FakeBrowser())
        self.assertEqual(result.status, HandoffStatus.REJECTED)
        self.assertEqual(result.reason_code, "approval_expired")

    def test_missing_adapter_does_not_consume_or_claim_opened(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        result = self.manager.execute_handoff(wid, receipt, None)
        self.assertEqual(result.status, HandoffStatus.ADAPTER_UNAVAILABLE)
        # No action happened, so the short-lived approval remains usable.
        retry_browser = FakeBrowser()
        retry = self.manager.execute_handoff(wid, receipt, retry_browser)
        self.assertEqual(retry.status, HandoffStatus.OPENED)
        self.assertEqual(retry_browser.urls, ["https://amazon.in/product/123"])

    def test_browser_failure_does_not_claim_success_or_reuse_approval(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        result = self.manager.execute_handoff(wid, receipt, FakeBrowser(accepted=False))
        self.assertEqual(result.status, HandoffStatus.FAILED)
        self.assertEqual(self.manager.execute_handoff(wid, receipt, FakeBrowser()).status, HandoffStatus.REJECTED)

    def test_payment_and_add_to_cart_actions_are_not_supported(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        for action in ("PAY_NOW", "ADD_TO_CART", "SUBMIT_ORDER", "ACCEPT_TERMS"):
            with self.subTest(action=action), self.assertRaises(PermissionError):
                self.manager.propose_handoff(wid, action, "https://amazon.in/product/123", "Continue")

    def test_final_external_action_requires_user_completion_confirmation(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        self.manager.execute_handoff(wid, receipt, FakeBrowser())
        with self.assertRaises(PermissionError):
            self.manager.complete_user_action(wid, False)
        done = self.manager.complete_user_action(wid, True)
        self.assertEqual(done["status"], WorkflowStatus.COMPLETED.value)

    def test_audit_never_contains_request_summary_or_evidence_excerpt(self):
        wid = self.product["workflow_id"]
        private_text = "private personal instruction and secret note"
        self.manager.record_evidence(wid, "Shop", "Keyboard", "https://amazon.in/p", private_text, self.now, "IN")
        rendered = repr(self.manager.audit_events())
        self.assertNotIn(private_text, rendered)
        self.assertNotIn(self.product["request_summary"], rendered)

    def test_cancel_invalidates_existing_approval(self):
        wid = self.product["workflow_id"]
        self.add_product_evidence(wid)
        self.finish_until_approval(wid)
        self.manager.propose_handoff(wid, "OPEN_VERIFIED_PAGE", "https://amazon.in/product/123", "Open listing")
        receipt = self.manager.approve_handoff(wid, True)
        self.manager.cancel(wid)
        self.assertEqual(self.manager.execute_handoff(wid, receipt, FakeBrowser()).status, HandoffStatus.REJECTED)


    def test_health_record_workflow_uses_local_permission_not_browser_handoff(self):
        workflow = self.manager.create("health_record_context", "Summarise my permitted step count")
        wid = workflow["workflow_id"]
        kinds = [StepKind(step["kind"]) for step in workflow["steps"]]
        self.assertIn(StepKind.REQUEST_USER_PERMISSION, kinds)
        self.assertIn(StepKind.READ_PERMISSIONED_LOCAL_DATA, kinds)
        self.assertNotIn(StepKind.OPEN_EXTERNAL_PAGE, kinds)
        self.assertLess(kinds.index(StepKind.REQUEST_USER_PERMISSION), kinds.index(StepKind.EXPLAIN_RESULTS))
        self.assertLess(kinds.index(StepKind.READ_PERMISSIONED_LOCAL_DATA), kinds.index(StepKind.EXPLAIN_RESULTS))
        while StepKind(self.current(wid)["kind"]) != StepKind.REQUEST_USER_PERMISSION:
            step = self.current(wid)
            self.manager.complete_step(wid, step["step_id"])
        with self.assertRaises(PermissionError):
            self.manager.approve_local_permission(wid, False)
        self.manager.approve_local_permission(wid, True)
        next_step = self.current(wid)
        self.assertEqual(next_step["kind"], StepKind.READ_PERMISSIONED_LOCAL_DATA.value)
        with self.assertRaises(PermissionError):
            self.manager.complete_permissioned_data_read(wid, False)
        completed = self.manager.complete_permissioned_data_read(wid, True)
        self.assertEqual(completed["status"], WorkflowStatus.READY.value)
        self.assertEqual(self.current(wid)["kind"], StepKind.EXPLAIN_RESULTS.value)
        while True:
            pending = [step for step in self.snapshot(wid)["steps"] if step["status"] == StepStatus.PENDING.value]
            if not pending:
                break
            self.manager.complete_step(wid, pending[0]["step_id"])
        finished = self.manager.complete_non_handoff_workflow(wid)
        self.assertEqual(finished["status"], WorkflowStatus.COMPLETED.value)

    def test_screen_help_workflow_requests_session_consent_not_checkout(self):
        workflow = self.manager.create("screen_explanation", "Explain a question on screen")
        kinds = [StepKind(step["kind"]) for step in workflow["steps"]]
        self.assertIn(StepKind.REQUEST_SCREEN_CONSENT, kinds)
        self.assertIn(StepKind.START_SCREEN_HELP_SESSION, kinds)
        self.assertNotIn(StepKind.REQUEST_APPROVAL, kinds)
        self.assertNotIn(StepKind.OPEN_EXTERNAL_PAGE, kinds)

    def test_screen_workflow_requires_os_consent_before_explanation(self):
        workflow = self.manager.create("screen_explanation", "Explain the question currently on screen")
        wid = workflow["workflow_id"]
        self.assertEqual(self.current(wid)["kind"], StepKind.UNDERSTAND_REQUEST.value)
        while self.current(wid)["kind"] != StepKind.REQUEST_SCREEN_CONSENT.value:
            step = self.current(wid)
            self.manager.complete_step(wid, step["step_id"])
        self.assertEqual(self.current(wid)["kind"], StepKind.REQUEST_SCREEN_CONSENT.value)
        with self.assertRaises(PermissionError):
            self.manager.confirm_screen_session_started(wid, True)
        denied = self.manager.complete_screen_consent(wid, False)
        self.assertEqual(denied["status"], WorkflowStatus.CANCELLED.value)

        second = self.manager.create("screen_explanation", "Explain a form field on screen")
        second_id = second["workflow_id"]
        while self.current(second_id)["kind"] != StepKind.REQUEST_SCREEN_CONSENT.value:
            step = self.current(second_id)
            self.manager.complete_step(second_id, step["step_id"])
        self.manager.complete_screen_consent(second_id, True)
        self.assertEqual(self.current(second_id)["kind"], StepKind.START_SCREEN_HELP_SESSION.value)
        self.manager.confirm_screen_session_started(second_id, True)
        self.assertEqual(self.current(second_id)["kind"], StepKind.EXPLAIN_RESULTS.value)
        while True:
            pending = [s for s in self.snapshot(second_id)["steps"] if s["status"] == StepStatus.PENDING.value]
            if not pending:
                break
            self.manager.complete_step(second_id, pending[0]["step_id"])
        done = self.manager.complete_non_handoff_workflow(second_id)
        self.assertEqual(done["status"], WorkflowStatus.COMPLETED.value)

    def test_learning_note_workflow_uses_explicit_save_gate(self):
        workflow = self.manager.create("screen_learning_note", "Save the explanation I selected")
        wid = workflow["workflow_id"]
        kinds = [StepKind(step["kind"]) for step in workflow["steps"]]
        self.assertIn(StepKind.SAVE_WITH_APPROVAL, kinds)
        self.assertNotIn(StepKind.OPEN_EXTERNAL_PAGE, kinds)
        while True:
            step = self.current(wid)
            if StepKind(step["kind"]) == StepKind.SAVE_WITH_APPROVAL:
                break
            self.manager.complete_step(wid, step["step_id"])
        with self.assertRaises(PermissionError):
            self.manager.save_with_approval(wid, False)
        self.manager.save_with_approval(wid, True)
        final = self.snapshot(wid)
        self.assertTrue(all(step["status"] == StepStatus.COMPLETED.value for step in final["steps"]))

    def test_local_task_planning_does_not_create_unnecessary_external_approval(self):
        workflow = self.manager.create("task_orchestration", "Break my study goal into tasks")
        kinds = [StepKind(step["kind"]) for step in workflow["steps"]]
        self.assertNotIn(StepKind.REQUEST_APPROVAL, kinds)
        self.assertNotIn(StepKind.OPEN_EXTERNAL_PAGE, kinds)

    def test_non_handoff_guide_workflow_can_complete(self):
        workflow = self.manager.create("concept_explainer", "Explain Python variables")
        wid = workflow["workflow_id"]
        while True:
            snap = self.snapshot(wid)
            pending = [step for step in snap["steps"] if step["status"] == StepStatus.PENDING.value]
            if not pending:
                break
            self.manager.complete_step(wid, pending[0]["step_id"])
        result = self.manager.complete_non_handoff_workflow(wid)
        self.assertEqual(result["status"], WorkflowStatus.COMPLETED.value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
