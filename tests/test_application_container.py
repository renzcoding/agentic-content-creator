"""Test application dependency composition."""

import unittest

from app.application import (
    ApplicationContainer,
    TaskApplicationService,
    create_application_container,
)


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

    def test_container_dependency_references_are_immutable(self):
        container = create_application_container()

        with self.assertRaises(AttributeError):
            container.agent_registry = None


if __name__ == "__main__":
    unittest.main()
