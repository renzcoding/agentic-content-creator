# M49 — Organizational Hierarchy & Department Management Foundation

## 1. Overview

M49 introduces the foundational Organization and Department entities and
establishes their relationships with the existing Division architecture.

The organizational structure supported by this milestone is:

Organization
└── Department
    └── Division
        └── Agents

This milestone focuses on organizational identity, registration, ownership,
and safe entity removal. It does not implement reporting hierarchy, task
planning, or cross-division workflow orchestration.

## 2. Objectives

- Introduce permanent Organization identity.
- Introduce permanent Department identity.
- Associate each Department with an existing Organization.
- Associate each Division with at most one Department.
- Protect parent entities from removal while dependent entities remain.
- Preserve the existing Agent and Division lifecycle responsibilities.
- Maintain backward compatibility with existing registry usage where possible.

## 3. Scope

### Included

- BaseOrganization.
- OrganizationRegistry.
- BaseDepartment.
- DepartmentRegistry.
- Department-to-Division ownership relationships.
- DivisionRegistry dependency checks.
- Safe unregister operations.
- Unit and regression tests.

### Excluded

- Department reporting hierarchy.
- Department Head Agent assignment validation.
- Organization CEO Agent assignment validation.
- Organization, Department, and Division templates.
- Agent Blueprint instantiation.
- Business task planning and routing.
- Cross-division workflow orchestration.
- Approval and executive control.

These capabilities belong to subsequent milestones.

## 4. Entity Responsibilities

### 4.1 BaseOrganization

File: `app/organizations/base_organization.py`

Represents an independent organizational tenant.

Constructor:

`BaseOrganization(name, description="", organization_id=None, ceo_agent_id=None)`

Responsibilities:

- Validate and normalize Organization metadata.
- Generate a UUID v4 identifier when one is not supplied.
- Validate an optional CEO Agent identifier.
- Expose read-only properties.

Properties:

- `organization_id`
- `name`
- `description`
- `ceo_agent_id`

The CEO identifier is currently a reference only. Its registration and
organizational assignment are not validated in M49.

### 4.2 OrganizationRegistry

File: `app/organizations/organization_registry.py`

Owns Organization registration and retrieval.

Methods:

- `register(organization)`
- `get(organization_id)`
- `list_organizations()`
- `unregister(organization_id)`
- `register_department_registry(registry)`

The registry tracks dependent DepartmentRegistry instances.

An Organization cannot be unregistered while any connected DepartmentRegistry
contains Departments belonging to that Organization.

### 4.3 BaseDepartment

File: `app/departments/base_department.py`

Represents a Department belonging to one Organization.

Constructor:

`BaseDepartment(organization_id, name, description="", department_id=None, department_head_agent_id=None)`

Responsibilities:

- Validate Organization and Department UUID v4 identifiers.
- Generate a permanent Department ID when one is not supplied.
- Validate optional Department Head Agent ID format.
- Normalize identifiers and metadata.
- Expose read-only properties.

Properties:

- `department_id`
- `organization_id`
- `name`
- `description`
- `department_head_agent_id`

Department Head validation is limited to identifier format in M49.
Agent registration, reporting relationships, and leadership constraints
are deferred to the organizational hierarchy milestone.

### 4.4 DepartmentRegistry

File: `app/departments/department_registry.py`

Owns Department registration and Department-to-Division relationships.

Constructor:

`DepartmentRegistry(organization_registry, division_registry=None)`

The optional DivisionRegistry parameter preserves compatibility with
construction that only supplies an OrganizationRegistry.

Methods:

- `register(department)`
- `get(department_id)`
- `list_departments(organization_id=None)`
- `unregister(department_id)`
- `register_division_registry(registry)`
- `assign_division(department_id, division_id)`
- `unregister_division(department_id, division_id)`
- `list_divisions(department_id)`
- `is_division_assigned(division_id)`

Registration requires the Department's Organization to exist.

A Division can be assigned to only one Department across connected
DepartmentRegistry instances sharing the same DivisionRegistry.

A Department cannot be unregistered while it still owns Divisions.

### 4.5 DivisionRegistry Integration

File: `app/divisions/division_registry.py`

M49 extends DivisionRegistry with Department ownership awareness.

Additional methods:

- `register_department_registry(registry)`
- `is_division_assigned(division_id)`

The unregister operation now rejects removal when:

- The Division still contains Agents.
- The Division is assigned to a Department.
- The Division still has a designated Division Head.

DivisionRegistry continues to own Division registration. DepartmentRegistry
owns the Department-to-Division relationship.

## 5. Relationship and Lifecycle Rules

The intended lifecycle restrictions are:

| Entity | Cannot be removed while |
|---|---|
| Organization | It still has registered Departments |
| Department | It still has registered Divisions |
| Division | It still has Agents, a Division Head, or Department ownership |
| Agent | Existing AgentLifecycleManager rules apply |

The normal removal sequence is:

1. Remove or reassign Agents through AgentLifecycleManager.
2. Release the Division Head designation when applicable.
3. Unregister the Division through its owning DepartmentRegistry.
4. Unregister the Department.
5. Unregister the Organization.

M49 uses a restrictive deletion policy. Parent removal never cascades into
dependent entities.

## 6. Relationship Storage

DepartmentRegistry stores the ownership relationship using two indexes:

- `_department_divisions`: Department ID to a set of Division IDs.
- `_division_departments`: Division ID to its owning Department ID.

This keeps organizational ownership separate from BaseDivision.

The Division entity remains focused on Division identity, metadata, and Agent
membership. Department ownership is managed by the registry responsible for
that relationship.

The reverse index also supports efficient ownership checks and global
uniqueness enforcement through DivisionRegistry.

## 7. Safe Division Unregistration

`DepartmentRegistry.unregister_division()` removes the ownership relationship
temporarily before calling DivisionRegistry.unregister().

This allows DivisionRegistry to verify that the Division is no longer owned
by a Department.

If Division unregistration fails, DepartmentRegistry restores the ownership
relationship before propagating the exception.

This prevents an unsuccessful removal from silently losing the
Department-to-Division relationship.

## 8. Registry Dependency Integration

OrganizationRegistry tracks dependent DepartmentRegistry instances.

DepartmentRegistry tracks its connected DivisionRegistry.

DivisionRegistry tracks DepartmentRegistry instances that participate in
ownership checks.

These dependencies allow each registry to enforce parent-child lifecycle
constraints without transferring entity registration responsibilities to
another registry.

## 9. Backward Compatibility

- Existing Division registration and lookup APIs remain available.
- DivisionRegistry retains its existing Agent-reference validation behavior.
- DepartmentRegistry accepts an optional DivisionRegistry.
- Existing OrganizationRegistry registration and retrieval APIs remain intact.
- Agent registration and lifecycle remain owned by the existing Agent
  architecture.
- Existing Division and Agent identities are not replaced by organizational
  assignment identifiers.

## 10. Testing and Validation

M49 adds tests for:

- Organization identity and metadata validation.
- Organization registration, lookup, listing, and unregistration.
- Department identity and metadata validation.
- Department registration under an existing Organization.
- Department filtering by Organization.
- Department-to-Division assignment.
- Division ownership uniqueness.
- Department removal restrictions.
- Organization removal restrictions.
- Division removal restrictions.
- Recovery of ownership relationships after failed Division removal.
- Existing Division and Agent lifecycle regression behavior.

The implementation checkpoint before documentation passed:

`584 tests passed`

The final full regression suite must be executed again after this document
is added.

## 11. Known Limitations

- Organization CEO Agent references are not yet checked against AgentRegistry.
- Department Head Agent references are not yet checked against AgentRegistry.
- Department reporting relationships are not implemented.
- Department and Organization templates are not implemented.
- Registry dependency management is in-memory.
- Persistent organizational storage is outside M49 scope.
- Cross-Department task routing is not implemented.

These limitations are intentional and should be addressed in the appropriate
future milestones rather than expanding M49 prematurely.

## 12. Next Milestones

Suggested continuation:

- M50 — Organizational Reporting & Hierarchy Foundation.
- M51 — Business Task Planning & Routing Foundation.
- M52 — Cross-Division Workflow Orchestration Foundation.
- M53 — Approval & Executive Control Foundation.

## 13. Completion Criteria

M49 is complete when:

- Organization and Department entities are available.
- Their registries enforce registration and ownership rules.
- Division ownership is unique across connected registries.
- Parent entities cannot be removed while dependent entities remain.
- Existing Agent and Division behavior remains compatible.
- The complete regression suite passes.
- Changes and documentation are committed and pushed.
