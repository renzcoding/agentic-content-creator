# M51 — Organizational Hierarchy Integrity & Lifecycle Synchronization

## 1. Overview

M51 strengthens organizational hierarchy integrity by synchronizing
Department Head assignments with Agent lifecycle operations.

This milestone builds on the organizational hierarchy foundation from
M49 and M50 without introducing new organizational entities or changing
the existing architecture.

## 2. Problems Addressed

The previous implementation had two lifecycle integrity gaps:

1. An Agent serving as a Department Head could be removed from its
   assigned Division without checking whether the removal invalidated
   the Department Head assignment.
2. An Agent serving as a Department Head could be reassigned to a
   Division belonging to another Department.

Additionally, AgentLifecycleManager.validate_organization() did not
delegate validation to OrganizationHierarchyManager.

These gaps could leave organizational leadership references inconsistent
with actual Division membership.

## 3. Implementation

### 3.1 OrganizationHierarchyManager

File:

`app/services/organization_hierarchy/organization_hierarchy_manager.py`

Added:

`validate_agent_division_change(agent_id, target_division_id)`

Responsibilities:

- Inspect Departments with the specified Agent as Department Head.
- Retrieve the Division assignments of each relevant Department.
- Reject a Division change when the target Division is not assigned to
  a Department led by that Agent.
- Reject removal when the target Division is None and the Agent has an
  active Department Head assignment.

The method raises ValueError when the change would invalidate the
Department Head's required Division membership.

### 3.2 AgentLifecycleManager

File:

`app/services/agent_lifecycle/agent_lifecycle_manager.py`

Updated `remove_agent_from_division()`:

- Invoke hierarchy validation before removing the Agent.
- Preserve the existing removal flow when no hierarchy manager is
  configured.

Updated `reassign_agent()`:

- Validate the target Division before modifying source membership.
- Reject reassignment that would invalidate Department Head eligibility.
- Preserve valid reassignment within the Department's assigned Divisions.

Updated `validate_organization()`:

- Invoke OrganizationHierarchyManager.validate_hierarchy() after
  existing lifecycle and reporting validations when hierarchy
  integration is configured.

### 3.3 Backward Compatibility

Organization hierarchy integration remains optional.

Existing AgentLifecycleManager usage without an injected
OrganizationHierarchyManager retains its previous behavior.

No changes were made to BaseAgent, BaseDepartment, BaseDivision,
AgentRegistry, DivisionRegistry, or DepartmentRegistry.

## 4. Regression Tests

File:

`tests/test_agent_lifecycle_manager.py`

Added four tests:

1. `test_rejects_removing_department_head_from_assigned_division`
   - Verifies that removing a Department Head from its required Division
     is rejected.
   - Confirms that membership metadata remains unchanged.

2. `test_rejects_reassigning_department_head_outside_assigned_divisions`
   - Verifies that reassignment to another Department's Division is
     rejected.
   - Confirms that source and target memberships remain unchanged.

3. `test_allows_department_head_reassignment_within_assigned_divisions`
   - Verifies that reassignment to another Division assigned to the same
     Department remains valid.
   - Runs hierarchy validation after reassignment.

4. `test_validate_organization_includes_hierarchy_validation`
   - Verifies that lifecycle organization validation detects an
     unregistered Department Head reference.

## 5. Validation Results

Focused regression tests:

`python -m unittest tests.test_agent_lifecycle_manager tests.test_organization_hierarchy_manager -q`

Result: 79 tests passed.

Full regression suite:

`python -m unittest discover -s tests -q`

Result: 611 tests passed.

Whitespace validation:

`git diff --check`

Result: passed.

## 6. Architecture Decisions

- OrganizationHierarchyManager remains responsible for organizational
  leadership integrity.
- AgentLifecycleManager remains responsible for Agent lifecycle
  operations.
- Lifecycle operations delegate hierarchy-specific validation rather
  than duplicating organizational rules.
- Validation occurs before membership mutations to avoid partially
  applied invalid operations.
- Optional dependency injection preserves backward compatibility.
- No additional registry or entity-level coupling was introduced.

## 7. Scope Boundaries

M51 does not introduce:

- New organizational entities.
- New leadership roles.
- Changes to CEO or Department Head assignment APIs.
- Automatic leadership replacement.
- Persistent organizational storage.
- New Agent registration or reporting policies.

The milestone is limited to hierarchy integrity and lifecycle
synchronization.

## 8. Outcome

M51 closes the identified Department Head lifecycle integrity gaps.

The organizational hierarchy can now validate Department Head
eligibility during Division removal, reassignment, and full organization
validation.

The implementation preserves the existing modular architecture and
backward-compatible optional integration.
