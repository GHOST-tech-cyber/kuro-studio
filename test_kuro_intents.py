import unittest
from kuro_intents import (
    ActionRisk, AppCatalog, AppEntry, Intent, IntentRouter, RouteStatus,
)


class IntentRouterTests(unittest.TestCase):
    def setUp(self):
        self.catalog = AppCatalog([
            AppEntry("android.gallery", "Gallery", ("photos", "images")),
            AppEntry("android.settings", "Settings", ("system settings",)),
            AppEntry("android.camera", "Camera", ("take photos",)),
        ])
        self.router = IntentRouter(self.catalog)

    def test_invalid_alias_does_not_partially_register_app(self):
        catalog = AppCatalog()
        with self.assertRaises(ValueError):
            catalog.register(AppEntry("broken.app", "Broken App", ("valid alias", "   ")))
        self.assertEqual(catalog.names(), ())
        self.assertIsNone(catalog.resolve("valid alias")[0])

    def test_aliases_must_be_a_collection_of_strings(self):
        catalog = AppCatalog()
        with self.assertRaises(ValueError):
            catalog.register(AppEntry("broken.app", "Broken App", "photos"))
        with self.assertRaises(ValueError):
            catalog.register(AppEntry("broken.app", "Broken App", ("photos", 42)))

    def test_exact_app_name_resolves_to_allowlisted_id(self):
        plan = self.router.resolve("Open Gallery")
        self.assertEqual(plan.intent, Intent.OPEN_APP)
        self.assertEqual(plan.status, RouteStatus.READY)
        self.assertEqual(plan.target, "android.gallery")
        self.assertEqual(plan.risk, ActionRisk.LOCAL_REVERSIBLE)
        self.assertFalse(plan.requires_confirmation)

    def test_alias_resolves(self):
        self.assertEqual(self.router.resolve("launch photos").target, "android.gallery")

    def test_unknown_app_needs_clarification_not_shell_fallback(self):
        plan = self.router.resolve("open some unknown app")
        self.assertEqual(plan.status, RouteStatus.NEEDS_CLARIFICATION)
        self.assertEqual(plan.reason_code, "app_not_in_allow_list")
        self.assertIsNone(plan.target)

    def test_ambiguous_alias_requires_clarification(self):
        catalog = AppCatalog([
            AppEntry("a", "Photo Gallery", ("photos",)),
            AppEntry("b", "Photo Editor", ("photos",)),
        ])
        plan = IntentRouter(catalog).resolve("open photos")
        self.assertEqual(plan.status, RouteStatus.NEEDS_CLARIFICATION)
        self.assertEqual(set(plan.candidates), {"Photo Gallery", "Photo Editor"})

    def test_create_task_returns_bounded_volatile_payload(self):
        plan = self.router.resolve("create task: Review my Python lesson")
        self.assertEqual(plan.intent, Intent.CREATE_TASK)
        self.assertEqual(plan.target, "Review my Python lesson")
        self.assertEqual(plan.risk, ActionRisk.LOCAL_REVERSIBLE)

    def test_list_tasks_is_read_only(self):
        plan = self.router.resolve("show my tasks")
        self.assertEqual(plan.intent, Intent.LIST_TASKS)
        self.assertEqual(plan.risk, ActionRisk.READ_ONLY)

    def test_external_or_destructive_verbs_are_not_routed(self):
        for command in ("delete all files", "send a message", "pay my bill", "uninstall Gallery"):
            plan = self.router.resolve(command)
            self.assertEqual(plan.status, RouteStatus.UNSUPPORTED)
            self.assertEqual(plan.intent, Intent.UNKNOWN)
            self.assertIsNone(plan.target)

    def test_empty_and_non_string_input_are_safe(self):
        self.assertEqual(self.router.resolve("").reason_code, "empty_input")
        self.assertEqual(self.router.resolve(None).reason_code, "invalid_input")

    def test_overlong_input_is_rejected(self):
        self.assertEqual(self.router.resolve("x" * 241).reason_code, "input_too_long")

    def test_router_does_not_keep_utterance_history(self):
        self.router.resolve("open Gallery; private phrase")
        self.assertFalse(hasattr(self.router, "history"))
        self.assertFalse(hasattr(self.router, "utterances"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
