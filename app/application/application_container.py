"""Compose and expose shared application dependencies."""

from dataclasses import dataclass

from config.settings import IDEMPOTENCY_SQLITE_PATH, WORKFLOW_SQLITE_PATH

from app.application.content_workflow_service import ContentWorkflowService
from app.application.workflow_checkpoint_snapshot_builder import (
    WorkflowCheckpointSnapshotBuilder,
)
from app.infrastructure.observability.standard_logging_adapter import (
    StandardLoggingAdapter,
)
from app.application.workflow_database_backup_service import (
    WorkflowDatabaseBackupService,
)
from app.application.task_application_service import TaskApplicationService
from app.application.workflow_execution_persistence_service import (
    WorkflowExecutionPersistenceService,
)
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)

from app.core.agent_configuration_registry import AgentConfigurationRegistry
from app.core.agent_registry import AgentRegistry
from app.departments.department_registry import DepartmentRegistry
from app.divisions.division_registry import DivisionRegistry
from app.organizations.organization_registry import OrganizationRegistry
from app.services.agent_configuration.agent_configuration_manager import (
    AgentConfigurationManager,
)
from app.services.agent_lifecycle.agent_lifecycle_manager import (
    AgentLifecycleManager,
)
from app.services.organization_hierarchy.organization_hierarchy_manager import (
    OrganizationHierarchyManager,
)
from app.tasks.agent_capability_assignment_registry import (
    AgentCapabilityAssignmentRegistry,
)
from app.tasks.agent_capability_registry import AgentCapabilityRegistry
from app.tasks.task_execution_coordinator import TaskExecutionCoordinator
from app.tasks.task_planner import TaskPlanner
from app.tasks.task_registry import TaskRegistry
from app.tasks.task_router import TaskRouter
from app.workflows.content_workflow import execute_content_workflow
from app.workflows.content_workflow_stage_handler import (
    ContentWorkflowStageHandler,
)
from app.workflows.task_backed_workflow_stage_handler import (
    TaskBackedWorkflowStageHandler,
)
from app.workflows.workflow_lifecycle_manager_factory import (
    WorkflowLifecycleManagerFactory,
)
from app.workflows.workflow_orchestrator import WorkflowOrchestrator
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.sqlite_idempotency_repository import (
    SQLiteIdempotencyRepository,
)
from app.infrastructure.persistence.sqlite.sqlite_workflow_database_backup import (
    SQLiteWorkflowDatabaseBackup,
)


@dataclass(frozen=True)
class ApplicationContainer:
    """Hold shared application dependencies."""

    agent_registry: AgentRegistry
    agent_configuration_registry: AgentConfigurationRegistry
    agent_configuration_manager: AgentConfigurationManager

    agent_capability_registry: AgentCapabilityRegistry
    agent_capability_assignment_registry: AgentCapabilityAssignmentRegistry

    organization_registry: OrganizationRegistry
    department_registry: DepartmentRegistry
    division_registry: DivisionRegistry
    organization_hierarchy_manager: OrganizationHierarchyManager

    agent_lifecycle_manager: AgentLifecycleManager

    content_workflow_service: ContentWorkflowService
    content_workflow_stage_handler: ContentWorkflowStageHandler

    task_registry: TaskRegistry
    task_planner: TaskPlanner
    task_router: TaskRouter
    task_execution_coordinator: TaskExecutionCoordinator
    task_application_service: TaskApplicationService
    task_backed_workflow_stage_handler: TaskBackedWorkflowStageHandler
    workflow_orchestrator: WorkflowOrchestrator
    workflow_lifecycle_manager_factory: WorkflowLifecycleManagerFactory
    workflow_execution_repository: SQLiteWorkflowExecutionRepository
    idempotency_repository: SQLiteIdempotencyRepository
    workflow_checkpoint_snapshot_builder: WorkflowCheckpointSnapshotBuilder
    workflow_maintenance_coordinator: WorkflowMaintenanceCoordinator
    workflow_observability_logger: StandardLoggingAdapter
    workflow_execution_persistence_service: WorkflowExecutionPersistenceService
    workflow_database_backup_port: SQLiteWorkflowDatabaseBackup
    workflow_database_backup_service: WorkflowDatabaseBackupService


def create_application_container() -> ApplicationContainer:
    """Build an application container with shared dependencies."""
    agent_registry = AgentRegistry()

    agent_configuration_registry = AgentConfigurationRegistry()
    agent_configuration_manager = AgentConfigurationManager(
        agent_registry=agent_registry,
        configuration_registry=agent_configuration_registry,
    )

    agent_capability_registry = AgentCapabilityRegistry()
    agent_capability_assignment_registry = (
        AgentCapabilityAssignmentRegistry(
            agent_registry=agent_registry,
            capability_registry=agent_capability_registry,
        )
    )

    organization_registry = OrganizationRegistry()
    division_registry = DivisionRegistry()
    department_registry = DepartmentRegistry(
        organization_registry=organization_registry,
        division_registry=division_registry,
    )

    organization_hierarchy_manager = OrganizationHierarchyManager(
        organization_registry=organization_registry,
        department_registry=department_registry,
        division_registry=division_registry,
        agent_registry=agent_registry,
    )

    agent_lifecycle_manager = AgentLifecycleManager(
        agent_registry=agent_registry,
        division_registry=division_registry,
        configuration_manager=agent_configuration_manager,
        organization_hierarchy_manager=organization_hierarchy_manager,
        capability_assignment_registry=agent_capability_assignment_registry,
    )

    content_workflow_service = ContentWorkflowService(
        run_content_workflow=execute_content_workflow,
    )
    content_workflow_stage_handler = ContentWorkflowStageHandler(
        content_workflow_service=content_workflow_service,
    )

    task_registry = TaskRegistry()
    task_planner = TaskPlanner(
        agent_registry=agent_registry,
        capability_registry=agent_capability_registry,
        assignment_registry=agent_capability_assignment_registry,
    )
    idempotency_repository = SQLiteIdempotencyRepository(
        database_path=IDEMPOTENCY_SQLITE_PATH,
    )
    task_router = TaskRouter(agent_registry=agent_registry)
    task_execution_coordinator = TaskExecutionCoordinator(
        task_router=task_router,
        agent_registry=agent_registry,
        task_registry=task_registry,
        idempotency_repository=idempotency_repository,
    )
    task_application_service = TaskApplicationService(
        task_registry=task_registry,
        task_planner=task_planner,
        task_execution_coordinator=task_execution_coordinator,
    )

    task_backed_workflow_stage_handler = TaskBackedWorkflowStageHandler(
        task_application_service=task_application_service,
    )
    workflow_lifecycle_manager_factory = WorkflowLifecycleManagerFactory()
    workflow_execution_repository = SQLiteWorkflowExecutionRepository(
        database_path=WORKFLOW_SQLITE_PATH,
    )
    workflow_checkpoint_snapshot_builder = (
        WorkflowCheckpointSnapshotBuilder()
    )

    workflow_orchestrator = WorkflowOrchestrator(
        stage_handlers=(task_backed_workflow_stage_handler,),
        lifecycle_manager_factory=workflow_lifecycle_manager_factory,
    )

    workflow_maintenance_coordinator = WorkflowMaintenanceCoordinator()
    workflow_observability_logger = StandardLoggingAdapter()
    workflow_execution_persistence_service = (
        WorkflowExecutionPersistenceService(
            workflow_orchestrator=workflow_orchestrator,
            workflow_execution_repository=workflow_execution_repository,
            maintenance_coordinator=workflow_maintenance_coordinator,
            observability_logger=workflow_observability_logger,
            snapshot_builder=workflow_checkpoint_snapshot_builder,
        )
    )

    workflow_database_backup_port = SQLiteWorkflowDatabaseBackup(
        database_path=WORKFLOW_SQLITE_PATH,
    )
    workflow_database_backup_service = WorkflowDatabaseBackupService(
        backup_port=workflow_database_backup_port,
        maintenance_coordinator=workflow_maintenance_coordinator,
        observability_logger=workflow_observability_logger,
    )

    return ApplicationContainer(
        agent_registry=agent_registry,
        agent_configuration_registry=agent_configuration_registry,
        agent_configuration_manager=agent_configuration_manager,
        agent_capability_registry=agent_capability_registry,
        agent_capability_assignment_registry=(
            agent_capability_assignment_registry
        ),
        organization_registry=organization_registry,
        department_registry=department_registry,
        division_registry=division_registry,
        organization_hierarchy_manager=organization_hierarchy_manager,
        agent_lifecycle_manager=agent_lifecycle_manager,
        content_workflow_service=content_workflow_service,
        content_workflow_stage_handler=content_workflow_stage_handler,
        task_registry=task_registry,
        task_planner=task_planner,
        task_router=task_router,
        task_execution_coordinator=task_execution_coordinator,
        task_application_service=task_application_service,
        task_backed_workflow_stage_handler=(
            task_backed_workflow_stage_handler
        ),
        workflow_orchestrator=workflow_orchestrator,
        workflow_lifecycle_manager_factory=workflow_lifecycle_manager_factory,
        workflow_execution_repository=workflow_execution_repository,
        idempotency_repository=idempotency_repository,
        workflow_checkpoint_snapshot_builder=(
            workflow_checkpoint_snapshot_builder
        ),
        workflow_maintenance_coordinator=workflow_maintenance_coordinator,
        workflow_observability_logger=workflow_observability_logger,
        workflow_execution_persistence_service=(
            workflow_execution_persistence_service
        ),
        workflow_database_backup_port=workflow_database_backup_port,
        workflow_database_backup_service=workflow_database_backup_service,
    )
