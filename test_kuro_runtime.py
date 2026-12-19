import unittest

from kuro_intents import (
    ActionRisk,
    AppCatalog,
    AppEntry,
    Intent,
    IntentPlan,
    RouteStatus,
)
from kuro_runtime import (
    ExecutionPolicy,
    ExecutionStatus,
    KuroRuntime,
    PolicyDecision,
)
from kuro_tasks import TaskEngine


class FakeLauncher:
    def __init__(self, accepted=True):
        self.accepted = accepted
        self.calls = []

    def launch_app(self, app_id):
        self.calls.append(app_id)
        return self.accepted


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.catalog = AppCatalog([
            AppEntry("android.gallery", "Gallery", ("photos",)),
            AppEntry("android.settings", "Settings"),
        ])
        self.engine = TaskEngine()
        self.runtime = KuroRuntime(self.catalog, task_engine=self.engine)

    def test_create_task_command_reaches_task_engine(self):
        result = self.runtime.handle("create task: Finish Python lesson")
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertEqual(result.reason_code, "task_created")
        self.assertIsNotNone(result.task_id)
        rows = self.engine.list_tasks()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Finish Python lesson")

    def test_list_tasks_reads_from_same_engine(self):
        self.engine.create_task("Existing task")
        result = self.runtime.handle("show my tasks")
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertEqual(len(result.tasks), 1)
        self.assertEqual(result.tasks[0]["title"], "Existing task")

    def test_open_app_fails_closed_without_platform_adapter(self):
        result = self.runtime.handle("open Gallery")
        self.assertEqual(result.status, ExecutionStatus.ADAPTER_UNAVAILABLE)
        self.assertEqual(result.reason_code, "platform_adapter_unavailable")

    def test_open_app_calls_adapter_only_with_allowlisted_app_id(self):
        launcher = FakeLauncher()
        runtime = KuroRuntime(self.catalog, app_launcher=launcher)
        result = runtime.handle("open Gallery")
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertEqual(launcher.calls, ["android.gallery"])

    def test_failed_launcher_is_not_reported_as_success(self):
        launcher = FakeLauncher(accepted=False)
        runtime = KuroRuntime(self.catalog, app_launcher=launcher)
        result = runtime.handle("open Settings")
        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertEqual(result.reason_code, "app_launch_not_confirmed")

    def test_ambiguous_or_unknown_app_does_not_call_adapter(self):
        launcher = FakeLauncher()
        runtime = KuroRuntime(self.catalog, app_launcher=launcher)
        result = runtime.handle("open unknown app")
        self.assertEqual(result.status, ExecutionStatus.CLARIFICATION_REQUIRED)
        self.assertEqual(launcher.calls, [])

    def test_unsupported_side_effect_is_blocked(self):
        result = self.runtime.handle("delete all files")
        self.assertEqual(result.status, ExecutionStatus.BLOCKED)
        self.assertEqual(result.reason_code, "unsupported_intent")
        self.assertEqual(self.engine.list_tasks(), [])

    def test_external_and_destructive_plans_are_denied(self):
        policy = ExecutionPolicy(self.catalog)
        for risk in (ActionRisk.EXTERNAL, ActionRisk.DESTRUCTIVE, ActionRisk.UNKNOWN):
            plan = IntentPlan(
                Intent.OPEN_APP,
                RouteStatus.READY,
                risk,
                target="android.gallery",
            )
            self.assertEqual(policy.evaluate(plan).decision, PolicyDecision.DENY)

    def test_unregistered_app_id_is_denied_even_if_plan_is_forged(self):
        policy = ExecutionPolicy(self.catalog)
        plan = IntentPlan(
            Intent.OPEN_APP,
            RouteStatus.READY,
            ActionRisk.LOCAL_REVERSIBLE,
            target="os.system",
        )
        result = policy.evaluate(plan)
        self.assertEqual(result.decision, PolicyDecision.DENY)
        self.assertEqual(result.reason_code, "app_not_allowlisted")

    def test_confirmation_flag_blocks_dispatch(self):
        policy = ExecutionPolicy(self.catalog)
        plan = IntentPlan(
            Intent.CREATE_TASK,
            RouteStatus.READY,
            ActionRisk.LOCAL_REVERSIBLE,
            target="Do something",
            requires_confirmation=True,
        )
        self.assertEqual(
            policy.evaluate(plan).decision,
            PolicyDecision.REQUIRE_CONFIRMATION,
        )

    def test_policy_rejects_risk_intent_mismatch(self):
        policy = ExecutionPolicy(self.catalog)
        plan = IntentPlan(
            Intent.CREATE_TASK,
            RouteStatus.READY,
            ActionRisk.READ_ONLY,
            target="Task",
        )
        self.assertEqual(policy.evaluate(plan).decision, PolicyDecision.DENY)

    def test_runtime_audit_does_not_store_user_command_or_task_title(self):
        private_phrase = "secret phrase should not be copied into runtime audit"
        self.runtime.handle("create task: " + private_phrase)
        rendered = repr(self.runtime.audit_events())
        self.assertNotIn(private_phrase, rendered)

    def test_runtime_audit_is_bounded(self):
        runtime = KuroRuntime(self.catalog, audit_limit=2)
        runtime.handle("show my tasks")
        runtime.handle("open unknown")
        runtime.handle("delete all files")
        self.assertEqual(len(runtime.audit_events()), 2)

    def test_adapter_exception_is_sanitized(self):
        class BrokenLauncher:
            def launch_app(self, app_id):
                raise RuntimeError("private path /home/user/secret")

        runtime = KuroRuntime(self.catalog, app_launcher=BrokenLauncher())
        result = runtime.handle("open Gallery")
        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertEqual(result.reason_code, "handler_error")
        self.assertNotIn("private path", repr(runtime.audit_events()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
