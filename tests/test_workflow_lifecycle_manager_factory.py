import unittest

from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_lifecycle_manager import WorkflowLifecycleManager
from app.workflows.workflow_status import WorkflowStatus
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)


class TestWorkflowLifecycleManagerFactory(unittest.TestCase):
    def setUp(self):
        from app.workflows.workflow_lifecycle_manager_factory import (
            WorkflowLifecycleManagerFactory,
        )

        self.factory_class = WorkflowLifecycleManagerFactory

    def test_creates_lifecycle_manager_for_context(self):
        context = WorkflowContext()

        manager = self.factory_class().create(context)

        self.assertIsInstance(manager, WorkflowLifecycleManager)
        self.assertEqual(manager.workflow_id, context.workflow_id)
        self.assertEqual(manager.status, WorkflowStatus.PENDING)

    def test_creates_new_manager_for_each_call(self):
        factory = self.factory_class()
        context = WorkflowContext()

        first = factory.create(context)
        second = factory.create(context)

        self.assertIsNot(first, second)

    def test_created_managers_have_isolated_lifecycle_state(self):
        factory = self.factory_class()
        context = WorkflowContext()

        first = factory.create(context)
        second = factory.create(context)

        first.start()
        first.complete()

        self.assertEqual(first.status, WorkflowStatus.COMPLETED)
        self.assertEqual(second.status, WorkflowStatus.PENDING)

    def test_uses_injected_transition_policy(self):
        policy = WorkflowStatusTransitionPolicy()
        factory = self.factory_class(transition_policy=policy)

        manager = factory.create(WorkflowContext())

        self.assertIs(manager._transition_policy, policy)

    def test_rejects_invalid_context(self):
        factory = self.factory_class()

        with self.assertRaises(TypeError):
            factory.create("invalid")

    def test_rejects_invalid_transition_policy(self):
        with self.assertRaises(TypeError):
            self.factory_class(transition_policy=object())


if __name__ == "__main__":
    unittest.main()
