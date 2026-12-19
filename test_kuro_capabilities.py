import unittest

from kuro_capabilities import (
    ActionRisk, ApprovalRule, AssistanceDomain, AssistanceMode,
    CapabilityDescriptor, CapabilityRegistry, default_capabilities,
)


class CapabilityRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = CapabilityRegistry()

    def test_catalogue_covers_multiple_everyday_domains(self):
        domains = set(item.domain for item in self.registry.all())
        self.assertGreaterEqual(len(domains), 10)
        for domain in (
            AssistanceDomain.SHOPPING,
            AssistanceDomain.FOOD_AND_NUTRITION,
            AssistanceDomain.HEALTH_INFORMATION,
            AssistanceDomain.LEARNING_AND_RESEARCH,
            AssistanceDomain.TRAVEL_AND_LOCAL,
            AssistanceDomain.SCREEN_ASSISTANCE,
        ):
            self.assertIn(domain, domains)

    def test_shopping_is_research_compare_then_user_gated_handoff(self):
        research = self.registry.get("product_research")
        compare = self.registry.get("product_shortlist")
        handoff = self.registry.get("cart_handoff")
        self.assertIn(AssistanceMode.RESEARCH, research.modes)
        self.assertIn(AssistanceMode.COMPARE, compare.modes)
        self.assertEqual(handoff.approval, ApprovalRule.USER_BEFORE_HANDOFF)
        self.assertTrue(research.requires_fresh_sources)

    def test_financial_action_requires_user_final_action(self):
        checkout = self.registry.get("checkout_handoff")
        self.assertEqual(checkout.risk, ActionRisk.FINANCIAL)
        self.assertEqual(checkout.approval, ApprovalRule.USER_FINAL_ACTION)

    def test_health_data_is_sensitive_and_permission_gated(self):
        record = self.registry.get("health_record_context")
        self.assertTrue(record.sensitive_data)
        self.assertEqual(record.approval, ApprovalRule.USER_BEFORE_HANDOFF)

    def test_screen_capture_and_note_have_separate_approval_rules(self):
        screen = self.registry.get("screen_explanation")
        note = self.registry.get("screen_learning_note")
        self.assertEqual(screen.approval, ApprovalRule.EACH_SCREEN_SESSION)
        self.assertEqual(note.approval, ApprovalRule.EXPLICIT_SAVE)

    def test_region_sensitive_discovery_is_marked(self):
        self.assertTrue(self.registry.get("media_availability").requires_region)
        self.assertTrue(self.registry.get("product_research").requires_region)
        self.assertTrue(self.registry.get("travel_planning").requires_region)

    def test_domain_lookup_returns_only_matching_capabilities(self):
        items = self.registry.for_domain(AssistanceDomain.FOOD_AND_NUTRITION)
        self.assertTrue(items)
        self.assertTrue(all(item.domain == AssistanceDomain.FOOD_AND_NUTRITION for item in items))

    def test_lookup_returns_none_for_unknown_capability(self):
        self.assertIsNone(self.registry.get("unregistered_action"))
        self.assertEqual(self.registry.allowed_modes("unregistered_action"), ())
        self.assertFalse(self.registry.requires_user_gate("unregistered_action"))

    def test_registry_rejects_invalid_domains_and_non_boolean_flags(self):
        descriptor = default_capabilities()[0]
        with self.assertRaises(ValueError):
            self.registry.register(CapabilityDescriptor(
                **{**descriptor.__dict__, "domain": "shopping"}
            ))
        with self.assertRaises(ValueError):
            self.registry.register(CapabilityDescriptor(
                **{**descriptor.__dict__, "requires_region": 1}
            ))

    def test_single_example_string_is_kept_as_one_example(self):
        membership = self.registry.get("membership_comparison")
        checkout = self.registry.get("checkout_handoff")
        self.assertEqual(membership.examples, ("Compare the monthly and annual membership plans.",))
        self.assertEqual(checkout.examples, ("Show the final membership summary and open checkout after I confirm.",))

    def test_registry_snapshots_mutable_modes_and_examples(self):
        descriptor = default_capabilities()[0]
        modes = list(descriptor.modes)
        examples = list(descriptor.examples)
        mutable = CapabilityDescriptor(
            **{**descriptor.__dict__, "modes": modes, "examples": examples, "capability_id": "mutable_test"}
        )
        self.registry.register(mutable)
        modes.clear()
        examples.append("later mutation")
        stored = self.registry.get("mutable_test")
        self.assertTrue(stored.modes)
        self.assertNotIn("later mutation", stored.examples)

    def test_duplicate_capability_is_rejected(self):
        first = default_capabilities()[0]
        registry = CapabilityRegistry([first])
        with self.assertRaises(ValueError):
            registry.register(first)

    def test_invalid_capability_descriptor_is_rejected(self):
        invalid = CapabilityDescriptor(
            "", AssistanceDomain.GENERAL, "x", "purpose",
            (AssistanceMode.EXPLAIN,), ActionRisk.READ_ONLY, ApprovalRule.NONE,
        )
        with self.assertRaises(ValueError):
            self.registry.register(invalid)

    def test_registry_returns_immutable_collections(self):
        all_items = self.registry.all()
        self.assertIsInstance(all_items, tuple)
        self.assertIsInstance(self.registry.domains(), tuple)


if __name__ == "__main__":
    unittest.main(verbosity=2)
