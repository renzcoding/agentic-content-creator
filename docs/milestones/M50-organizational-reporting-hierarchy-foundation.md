# M50 — Organizational Reporting & Hierarchy Foundation

## 1. Overview

M50 introduces the organizational leadership assignment and validation
foundation on top of the Organization, Department, Division, and Agent
architecture established in M49.

The organizational structure now supports:

Organization
└── CEO (Agent)
    └── Department
        └── Department Head (Agent)
            └── Division
                └── Agents

The CEO and Department Head are references to registered Agents.
Department Head assignments are additionally constrained by Department
Division membership.

This milestone introduces a dedicated OrganizationHierarchyManager rather
than placing organizational leadership rules inside entity classes or
existing registries.

## 2. Objectives

- Introduce centralized Organization CEO assignment management.
- Introduce validated Department Head assignment management.
- Ensure leadership assignments reference registered Agents.
- Ensure Department Heads belong to Divisions assigned to their Department.
- Validate existing organizational leadership references.
- Prevent unregistering Agents while they hold active leadership assignments.
- Integrate hierarchy protection with AgentLifecycleManager.
- Require shared AgentRegistry and DivisionRegistry instances between
  lifecycle and hierarchy managers.
- Preserve existing lifecycle behavior when hierarchy integration is not used.
- Maintain modular responsibilities and backward compatibility.

## 3. Scope

### Included

- OrganizationHierarchyManager.
- Organization CEO assignment and clearing.
- Department Head assignment and clearing.
- Leadership reference validation.
- Department-to-Organization reference validation.
- Agent unregistration protection for leadership assignments.
- AgentLifecycleManager integration.
- Shared registry identity validation.
- Unit, integration, and regression tests.

### Excluded

- CEO-to-Organization Agent membership validation.
- CEO and Department Head task delegation.
- Multi-level Agent reporting hierarchy.
- Executive decision-making and approval workflows.
- Department performance management.
- Cross-department task orchestration.
- Automatic leadership selection or succession.
- Organization-level permissions and access control.

CEO-to-Organization membership validation is excluded because BaseAgent does
not currently contain an organization_id relationship.

## 4. OrganizationHierarchyManager

File:
`app/services/organization_hierarchy/organization_hierarchy_manager.py`

Package:
`app/services/organization_hierarchy/__init__.py`

OrganizationHierarchyManager coordinates leadership assignments across
existing organizational registries.

Constructor:

`OrganizationHierarchyManager(organization_registry, department_registry, division_registry, agent_registry)`

Dependencies:

- OrganizationRegistry
- DepartmentRegistry
- DivisionRegistry
- AgentRegistry

Initialization validates dependency types and verifies that the supplied
DivisionRegistry is the same instance used by DepartmentRegistry.

The manager retains references to these registries. It does not own or
duplicate their entity storage.

### 4.1 set_ceo

Signature:

`set_ceo(organization_id, agent_id) -> None`

Parameters:

- `organization_id`: registered Organization identifier.
- `agent_id`: registered Agent identifier, or None to clear the assignment.

Behavior:

1. Retrieve the Organization.
2. Reject an unknown Organization.
3. If an Agent ID is supplied, retrieve the Agent.
4. Reject an unknown Agent.
5. Store the canonical Agent ID through the Organization's internal
   validated mutator.

The operation does not create or register Agents.

### 4.2 set_department_head

Signature:

`set_department_head(department_id, agent_id) -> None`

Parameters:

- `department_id`: registered Department identifier.
- `agent_id`: registered Agent identifier, or None to clear the assignment.

Behavior:

1. Retrieve the Department.
2. Reject an unknown Department.
3. If None is supplied, clear the assignment.
4. Retrieve the Agent and reject an unknown Agent.
5. Retrieve the Divisions assigned to the Department.
6. Verify that the Agent belongs to at least one of those Divisions.
7. Store the canonical Agent ID through the Department's internal
   validated mutator.

A registered Agent outside the Department's assigned Divisions cannot become
that Department's Head.

### 4.3 validate_hierarchy

Signature:

`validate_hierarchy() -> None`

Validates existing organizational references:

- Every assigned Organization CEO references a registered Agent.
- Every registered Department references a registered Organization.
- Every assigned Department Head references a registered Agent.
- Every Department Head belongs to at least one Division assigned to that
  Department.

Raises ValueError when an invalid reference or relationship is found.

The method validates existing state; it does not repair or modify invalid
relationships.

### 4.4 validate_agent_unregistration

Signature:

`validate_agent_unregistration(agent_id) -> None`

Checks whether an Agent is currently assigned as:

- Organization CEO.
- Department Head.

Raises ValueError when an active leadership assignment exists.

This method is called by AgentLifecycleManager before unregistering an Agent.

## 5. Entity Changes

### 5.1 BaseOrganization

File: `app/organizations/base_organization.py`

M50 adds the internal validated mutator:

`_set_ceo_agent_id(agent_id)`

The public `ceo_agent_id` property remains read-only.

OrganizationHierarchyManager uses the internal mutator after validating
the Organization and Agent references.

### 5.2 BaseDepartment

File: `app/departments/base_department.py`

M50 adds the internal validated mutator:

`_set_department_head_agent_id(agent_id)`

The public `department_head_agent_id` property remains read-only.

OrganizationHierarchyManager uses the internal mutator after validating
Agent registration and Department Division membership.

### 5.3 DepartmentRegistry

File: `app/departments/department_registry.py`

M50 exposes the associated DivisionRegistry through a read-only
`division_registry` property.

This allows OrganizationHierarchyManager to verify registry identity
without accessing or changing DepartmentRegistry's internal storage.

## 6. AgentLifecycleManager Integration

File:
`app/services/agent_lifecycle/agent_lifecycle_manager.py`

The constructor accepts an optional final parameter:

`organization_hierarchy_manager=None`

Appending the parameter preserves existing positional constructor usage.

When supplied, the manager validates:

- The dependency is an OrganizationHierarchyManager instance.
- Both managers use the same AgentRegistry.
- Both managers use the same DivisionRegistry.

If either registry differs, initialization raises ValueError.

During `unregister_agent(agent_id)`, hierarchy validation runs after
confirming that the Agent exists and before proceeding with removal.

This protects active CEO and Department Head assignments from being left
with references to an unregistered Agent.

When no hierarchy manager is supplied, the existing lifecycle behavior
remains unchanged.

## 7. Responsibilities and Architecture

The milestone maintains clear ownership boundaries:

| Component | Responsibility |
|---|---|
| BaseOrganization | Organization identity and CEO reference |
| OrganizationRegistry | Organization registration and retrieval |
| BaseDepartment | Department identity and Department Head reference |
| DepartmentRegistry | Department registration and Division ownership |
| BaseDivision | Division identity and Agent membership |
| DivisionRegistry | Division registration and retrieval |
| AgentRegistry | Agent registration and retrieval |
| OrganizationHierarchyManager | Leadership assignment and hierarchy validation |
| AgentLifecycleManager | Agent registration, assignment, and removal lifecycle |

OrganizationHierarchyManager coordinates existing components. It does not
replace their registries or take ownership of their entities.

The hierarchy manager and lifecycle manager must share the same AgentRegistry
and DivisionRegistry to prevent inconsistent validation against different
sources of state.

## 8. Lifecycle and Integrity Rules

The leadership-related restrictions are:

| Operation | Rule |
|---|---|
| Assign Organization CEO | Agent must be registered |
| Clear Organization CEO | Allowed using None |
| Assign Department Head | Agent must be registered and belong to a Division assigned to the Department |
| Clear Department Head | Allowed using None |
| Unregister Organization CEO | Blocked until CEO assignment is cleared |
| Unregister Department Head | Blocked until Department Head assignment is cleared |
| Unregister ordinary Agent | Existing lifecycle rules apply |

Recommended leadership removal sequence:

1. Clear the Organization CEO assignment or Department Head assignment.
2. Confirm that the Agent has no other lifecycle dependencies.
3. Unregister the Agent through AgentLifecycleManager.

The system uses restrictive validation. It does not automatically clear
leadership assignments during Agent removal.

## 9. Error Handling

The manager uses TypeError for invalid dependency types.

ValueError is used for invalid operations and relationships, including:

- Unknown Organization.
- Unknown Department.
- Unknown CEO Agent.
- Unknown Department Head Agent.
- Department Head outside the Department's assigned Divisions.
- Invalid existing hierarchy references.
- Attempted Agent removal while leadership assignments remain active.
- Mismatched registry instances between managers.

These checks make invalid state transitions explicit and prevent silent
organizational inconsistency.

## 10. Tests and Verification

Test files:

- `tests/test_organization_hierarchy_manager.py`
- `tests/test_agent_lifecycle_manager.py`

Coverage includes:

- Dependency type validation.
- DivisionRegistry identity validation.
- CEO assignment and clearing.
- Unknown Organization and Agent rejection.
- Department Head assignment and clearing.
- Department Division membership enforcement.
- Valid hierarchy validation.
- Invalid CEO and Department Head reference detection.
- Department Organization reference validation.
- CEO unregistration protection.
- Department Head unregistration protection.
- Ordinary Agent unregistration allowance.
- Lifecycle and hierarchy manager AgentRegistry consistency.
- Lifecycle and hierarchy manager DivisionRegistry consistency.
- Preservation of Agent registration and Division membership when
  leadership-protected unregistration is rejected.

Verification commands:

`python -m unittest tests.test_organization_hierarchy_manager -v`

`python -m unittest tests.test_agent_lifecycle_manager -q`

`python -m unittest tests.test_agent_lifecycle_manager tests.test_organization_hierarchy_manager -q`

`python -m unittest discover -s tests -q`

Final full-suite result for M50:

- 607 tests run.
- 607 tests passed.
- 0 failures.
- 0 errors.

Whitespace validation:

`git diff --check`

## 11. Backward Compatibility

M50 preserves existing public entity properties and registry ownership.

Compatibility measures:

- Existing BaseOrganization and BaseDepartment read-only properties remain
  available.
- Leadership changes are coordinated through OrganizationHierarchyManager.
- AgentLifecycleManager receives an optional final constructor parameter.
- Existing lifecycle behavior remains available without hierarchy integration.
- No existing AgentRegistry registration or retrieval API is replaced.
- No organization_id field is added to BaseAgent.

## 12. Known Limitations and Future Work

The current model does not associate an Agent directly with an Organization.
Consequently, CEO assignment currently verifies Agent registration but cannot
verify Organization membership.

Department Head membership is validated against the Divisions assigned to
the Department. It does not yet model additional organization-wide leadership
policies.

Potential future capabilities include:

- Explicit Agent-to-Organization membership.
- Multi-level reporting relationships.
- Executive delegation and approval workflows.
- Leadership permissions and role policies.
- Organization-wide reporting and analytics.
- Department performance and operational reporting.

These capabilities should be introduced through separate services and
milestones without moving registry ownership or lifecycle responsibilities
into OrganizationHierarchyManager.

## 13. Milestone Completion

M50 establishes the first centralized organizational leadership management
layer while preserving the M49 entity and registry architecture.

The milestone is considered complete when:

- Organization CEO assignment is validated.
- Department Head assignment is validated.
- Existing hierarchy references can be checked.
- Leadership assignments protect Agents from premature unregistration.
- Lifecycle integration validates shared registry identity.
- Existing project regression tests pass.

Final verification: 607 tests passed.
