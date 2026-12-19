"""Test application dependency composition."""

import unittest

from app.agents.base_agent import BaseAgent
from app.tasks import AgentCapability, TaskStatus
from app.workflows import (
    WorkflowContext,
    TaskBackedWorkflowStageHandler,
    WorkflowOrchestrator,
    WorkflowStatus,
)

from app.application import (
    ApplicationContainer,
    ContentWorkflowService,
    TaskApplicationService,
    create_application_container,
)
from app.workflows import ContentWorkflowStageHandler


class TestApplicationContainer(unittest.TestCase):
    def test_factory_returns_application_container(self):
        container = create_application_container()

        self.assertIsInstance(container, ApplicationContainer)

    def test_shared_agent_dependencies_use_same_registry(self):
        container = create_application_container()

        self.assertIs(
            container.agent_configuration_manager.agent_registry,
            container.agent_registry,
        )
        self.assertIs(
            container.agent_configuration_manager.configuration_registry,
            container.agent_configuration_registry,
        )
        self.assertIs(
            container.agent_capability_assignment_registry.agent_registry,
            container.agent_registry,
        )
        self.assertIs(
            container.agent_capability_assignment_registry.capability_registry,
            container.agent_capability_registry,
        )

    def test_organization_dependencies_use_shared_registries(self):
        container = create_application_container()

        self.assertIs(
            container.department_registry.division_registry,
            container.division_registry,
        )
        self.assertIs(
            container.organization_hierarchy_manager.organization_registry,
            container.organization_registry,
        )
        self.assertIs(
            container.organization_hierarchy_manager.department_registry,
            container.department_registry,
        )
        self.assertIs(
            container.organization_hierarchy_manager.division_registry,
            container.division_registry,
        )
        self.assertIs(
            container.organization_hierarchy_manager.agent_registry,
            container.agent_registry,
        )

    def test_lifecycle_manager_uses_shared_dependencies(self):
        container = create_application_container()
        lifecycle_manager = container.agent_lifecycle_manager

        self.assertIs(lifecycle_manager.agent_registry, container.agent_registry)
        self.assertIs(
            lifecycle_manager.division_registry,
            container.division_registry,
        )
        self.assertIs(
            lifecycle_manager.configuration_manager,
            container.agent_configuration_manager,
        )
        self.assertIs(
            lifecycle_manager.organization_hierarchy_manager,
            container.organization_hierarchy_manager,
        )
        self.assertIs(
            lifecycle_manager.capability_assignment_registry,
            container.agent_capability_assignment_registry,
        )

    def test_each_container_has_independent_dependencies(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(first.agent_registry, second.agent_registry)
        self.assertIsNot(
            first.agent_capability_registry,
            second.agent_capability_registry,
        )
        self.assertIsNot(first.task_registry, second.task_registry)
        self.assertIsNot(
            first.task_application_service,
            second.task_application_service,
        )
        self.assertIsNot(
            first.organization_registry,
            second.organization_registry,
        )
        self.assertIsNot(
            first.workflow_database_backup_service,
            second.workflow_database_backup_service,
        )
        self.assertIsNot(
            first.workflow_database_backup_port,
            second.workflow_database_backup_port,
        )


    def test_task_components_use_shared_dependencies(self):
        container = create_application_container()

        planner = container.task_planner
        router = container.task_router
        coordinator = container.task_execution_coordinator

        self.assertIs(planner._agent_registry, container.agent_registry)
        self.assertIs(
            planner._capability_registry,
            container.agent_capability_registry,
        )
        self.assertIs(
            planner._assignment_registry,
            container.agent_capability_assignment_registry,
        )

        self.assertIs(router._agent_registry, container.agent_registry)

        self.assertIs(coordinator._task_router, router)
        self.assertIs(coordinator._agent_registry, container.agent_registry)
        self.assertIs(coordinator._task_registry, container.task_registry)
        self.assertIs(
            coordinator._idempotency_repository,
            container.idempotency_repository,
        )

    def test_task_application_service_uses_shared_dependencies(self):
        container = create_application_container()
        service = container.task_application_service

        self.assertIsInstance(service, TaskApplicationService)
        self.assertIs(service._task_registry, container.task_registry)
        self.assertIs(service._task_planner, container.task_planner)
        self.assertIs(
            service._task_execution_coordinator,
            container.task_execution_coordinator,
        )

    def test_workflow_components_use_shared_dependencies(self):
        container = create_application_container()

        handler = container.task_backed_workflow_stage_handler
        orchestrator = container.workflow_orchestrator

        self.assertIsInstance(handler, TaskBackedWorkflowStageHandler)
        self.assertIs(
            handler._task_application_service,
            container.task_application_service,
        )
        self.assertIsInstance(orchestrator, WorkflowOrchestrator)
        self.assertEqual(len(orchestrator._stage_handlers), 1)
        self.assertIs(orchestrator._stage_handlers[0][0], handler)
        self.assertIs(
            orchestrator._lifecycle_manager_factory,
            container.workflow_lifecycle_manager_factory,
        )

    def test_container_exposes_workflow_lifecycle_manager_factory(self):
        from app.workflows import WorkflowLifecycleManagerFactory

        container = create_application_container()

        self.assertIsInstance(
            container.workflow_lifecycle_manager_factory,
            WorkflowLifecycleManagerFactory,
        )

    def test_each_container_has_independent_lifecycle_manager_factory(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(
            first.workflow_lifecycle_manager_factory,
            second.workflow_lifecycle_manager_factory,
        )

    def test_each_container_has_independent_workflow_dependencies(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(
            first.task_backed_workflow_stage_handler,
            second.task_backed_workflow_stage_handler,
        )
        self.assertIsNot(
            first.workflow_orchestrator,
            second.workflow_orchestrator,
        )
        self.assertIsNot(
            first.workflow_orchestrator._stage_handlers[0][0],
            second.workflow_orchestrator._stage_handlers[0][0],
        )

    def test_executes_registered_task_through_composed_workflow(self):
        class StubAgent(BaseAgent):
            def __init__(self):
                super().__init__(name="Workflow Executor", role="executor")
                self.received_tasks = []

            def run(self, task):
                self.received_tasks.append(task)
                return "Workflow task completed"

        container = create_application_container()
        capability = AgentCapability(
            name="Workflow Execution",
            description="Execute workflow tasks",
        )
        container.agent_capability_registry.register(capability)

        agent = StubAgent()
        container.agent_registry.register(agent)
        container.agent_capability_assignment_registry.assign(
            agent.agent_id,
            capability.capability_id,
        )

        task = container.task_application_service.create_task(
            "Execute through composed workflow"
        )
        context = WorkflowContext(
            inputs={
                "task_id": task.task_id,
                "required_capability_ids": [capability.capability_id],
            }
        )

        result = container.workflow_orchestrator.execute(context)

        self.assertIs(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(len(result.stage_results), 1)
        self.assertEqual(
            result.stage_results[0].stage_name,
            "task_execution",
        )
        self.assertEqual(
            result.stage_results[0].output,
            "Workflow task completed",
        )
        self.assertIs(task.status, TaskStatus.COMPLETED)
        self.assertEqual(
            agent.received_tasks,
            ["Execute through composed workflow"],
        )
        self.assertIn("task_plan", context.artifacts)
        self.assertIn("task_execution_result", context.artifacts)

    def test_preserves_not_routed_workflow_failure(self):
        container = create_application_container()
        capability = AgentCapability(
            name="Unassigned Workflow Capability",
            description="A registered capability without an assigned Agent",
        )
        container.agent_capability_registry.register(capability)

        task = container.task_application_service.create_task(
            "Execute workflow task without an eligible Agent"
        )
        context = WorkflowContext(
            inputs={
                "task_id": task.task_id,
                "required_capability_ids": [capability.capability_id],
            }
        )

        result = container.workflow_orchestrator.execute(context)

        self.assertIs(result.status, WorkflowStatus.FAILED)
        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertIn("could not be routed", result.error)

    def test_database_backup_service_uses_shared_maintenance_coordinator(self):
        from app.application import WorkflowDatabaseBackupService
        from app.infrastructure.persistence.sqlite.sqlite_workflow_database_backup import (
            SQLiteWorkflowDatabaseBackup,
        )

        container = create_application_container()

        self.assertIsInstance(
            container.workflow_database_backup_service,
            WorkflowDatabaseBackupService,
        )
        self.assertIsInstance(
            container.workflow_database_backup_port,
            SQLiteWorkflowDatabaseBackup,
        )
        self.assertIs(
            container.workflow_database_backup_service._maintenance_coordinator,
            container.workflow_maintenance_coordinator,
        )
        self.assertIs(
            container.workflow_database_backup_service._backup_port,
            container.workflow_database_backup_port,
        )

    def test_content_workflow_components_use_shared_dependencies(self):
        container = create_application_container()

        service = container.content_workflow_service
        handler = container.content_workflow_stage_handler
        orchestrator = container.workflow_orchestrator

        self.assertIsInstance(service, ContentWorkflowService)
        self.assertIsInstance(handler, ContentWorkflowStageHandler)
        self.assertIs(handler._content_workflow_service, service)

        # Content workflow remains independently invokable.
        # The task orchestrator must not execute it implicitly.
        self.assertEqual(len(orchestrator._stage_handlers), 1)
        self.assertIs(
            orchestrator._stage_handlers[0][0],
            container.task_backed_workflow_stage_handler,
        )

    def test_each_container_has_independent_content_workflow_dependencies(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(
            first.content_workflow_service,
            second.content_workflow_service,
        )
        self.assertIsNot(
            first.content_workflow_stage_handler,
            second.content_workflow_stage_handler,
        )

    def test_container_exposes_workflow_execution_repository(self):
        from app.workflows.sqlite_workflow_execution_repository import (
            SQLiteWorkflowExecutionRepository,
        )

        container = create_application_container()

        self.assertIsInstance(
            container.workflow_execution_repository,
            SQLiteWorkflowExecutionRepository,
        )

    def test_each_container_has_independent_workflow_execution_repository(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(
            first.workflow_execution_repository,
            second.workflow_execution_repository,
        )

    def test_container_exposes_idempotency_repository(self):
        from app.workflows.sqlite_idempotency_repository import (
            SQLiteIdempotencyRepository,
        )

        container = create_application_container()

        self.assertIsInstance(
            container.idempotency_repository,
            SQLiteIdempotencyRepository,
        )

    def test_idempotency_repository_uses_configured_database_path(self):
        from pathlib import Path
        from config.settings import IDEMPOTENCY_SQLITE_PATH

        container = create_application_container()

        self.assertEqual(
            container.idempotency_repository.database_path,
            Path(IDEMPOTENCY_SQLITE_PATH),
        )

    def test_each_container_has_independent_idempotency_repository(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(
            first.idempotency_repository,
            second.idempotency_repository,
        )

    def test_workflow_execution_persistence_service_uses_shared_dependencies(self):
        from app.application import WorkflowExecutionPersistenceService

        container = create_application_container()
        service = container.workflow_execution_persistence_service

        self.assertIsInstance(
            service,
            WorkflowExecutionPersistenceService,
        )
        self.assertIs(
            service._workflow_orchestrator,
            container.workflow_orchestrator,
        )
        self.assertIs(
            service._workflow_execution_repository,
            container.workflow_execution_repository,
        )
        self.assertIs(
            service._maintenance_coordinator,
            container.workflow_maintenance_coordinator,
        )
        self.assertIs(
            service._snapshot_builder,
            container.workflow_checkpoint_snapshot_builder,
        )

    def test_each_container_has_independent_workflow_execution_persistence_service(self):
        first = create_application_container()
        second = create_application_container()

        self.assertIsNot(
            first.workflow_execution_persistence_service,
            second.workflow_execution_persistence_service,
        )
        self.assertIsNot(
            first.workflow_maintenance_coordinator,
            second.workflow_maintenance_coordinator,
        )
        self.assertIsNot(
            first.workflow_execution_persistence_service._workflow_orchestrator,
            second.workflow_execution_persistence_service._workflow_orchestrator,
        )
        self.assertIsNot(
            first.workflow_checkpoint_snapshot_builder,
            second.workflow_checkpoint_snapshot_builder,
        )

    def test_container_dependency_references_are_immutable(self):
        container = create_application_container()

        with self.assertRaises(AttributeError):
            container.agent_registry = None


if __name__ == "__main__":
    unittest.main()
