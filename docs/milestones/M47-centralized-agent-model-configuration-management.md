# M47 — Centralized Agent Model Configuration Management

## 1. Overview

M47 introduces a centralized management layer for Agent-specific model configurations.

M46 established the ability for individual Agents to define model preferences and pass those preferences into ModelRouter during generation.

However, model configuration was still primarily attached to each Agent instance. There was no dedicated component responsible for centrally managing Agent configuration registration, lookup, updates, resets, and removal.

M47 addresses this gap by introducing:

- AgentConfigurationRegistry
- AgentConfigurationManager
- Internal BaseAgent configuration synchronization
- Optional AgentOrchestrator integration

The primary objective is to establish one centralized management interface for Agent model configurations while preserving the existing Agent identity, execution, and model-routing architecture.

This milestone focuses on in-memory management and runtime synchronization. Persistent configuration storage, API endpoints, frontend management, and database integration remain outside its scope.

## 2. Baseline and Compatibility

M46 baseline:

- Commit: `b457c8e`
- Branch: `main`
- Previous architecture: M44 core foundation, M45 model routing, and M46 per-Agent model configuration.

M47 full regression result before documentation:

- 458 tests passed.
- `git diff --check` completed without errors.

Backward compatibility requirements:

- Preserve the existing BaseAgent constructor and its optional model configuration.
- Preserve the read-only `BaseAgent.model_configuration` property.
- Preserve `AgentModelConfiguration` as the per-Agent model preference contract.
- Preserve `AgentRegistry` as the owner of Agent identity and registration.
- Preserve the existing `AgentOrchestrator(registry=None)` constructor usage.
- Preserve `AgentOrchestrator.execute(agent_name, task)`.
- Preserve the existing BaseLLMProvider and ModelRouter contracts.
- Keep configuration management optional when using AgentOrchestrator.
- Do not move model selection, fallback, health checks, usage tracking, or budget enforcement into the configuration manager.

## 3. Architecture

M47 introduces a dedicated management layer between Agent identity registration and runtime model configuration.

                        AgentOrchestrator
                                |
                                v
                     AgentConfigurationManager
                           /            \
                          v              v
                    AgentRegistry   AgentConfigurationRegistry
                          |              |
                          v              v
                      BaseAgent <---- AgentModelConfiguration
                          |
                          | runtime configuration mirror
                          v
                      ProductManagerAgent
                          |
                          v
                       ModelRouter
                          |
                          v
                    Provider / Model

The architecture separates three responsibilities:
1. Agent identity and registration belong to AgentRegistry.
2. Centralized Agent model configuration storage belongs to AgentConfigurationRegistry.
3. Coordination, validation, and runtime synchronization belong to AgentConfigurationManager.
AgentConfigurationManager does not execute Agent tasks or select models.

ModelRouter remains responsible for model selection and generation behavior.

## 4. AgentConfigurationRegistry

File:

app/core/agent_configuration_registry.py

### 4.1 Responsibility

AgentConfigurationRegistry stores model configuration references using permanent Agent IDs as keys.

It does not own Agent instances and does not validate whether an Agent exists. Agent existence is verified by AgentConfigurationManager through AgentRegistry.

Internal storage:
dict[str, AgentModelConfiguration | None]

This allows an Agent to be registered even when it does not have an explicit model configuration.

### 4.2 Public Methods


#### `register(agent_id, configuration)`

Registers an Agent's initial model configuration.

Validation:
- Agent ID must be a string.
- Agent ID cannot be empty or whitespace.
- Surrounding whitespace is removed.
- Configuration must be an AgentModelConfiguration instance or None.
- Duplicate Agent IDs are rejected.

#### `get(agent_id)`

Returns the configuration associated with an Agent ID.

Returns None when the ID is not present or when the registered configuration is None.

The registry does not distinguish these two cases. AgentConfigurationManager checks Agent existence through AgentRegistry before retrieving the configuration.

#### `update(agent_id, configuration)`

Updates an existing Agent configuration.

Raises KeyError if the Agent ID has not been registered.

Configuration type validation is performed before updating.

Passing None resets the stored configuration.

#### `unregister(agent_id)`

Removes an Agent configuration.

Returns the removed configuration, or None when the ID is unknown or the removed configuration was None.

#### `list_configurations()`

Returns a shallow copy of the internal configuration dictionary.

This prevents callers from directly modifying the registry's internal mapping.

The configuration objects themselves remain the same references.

## 5. BaseAgent Runtime Configuration Synchronization

File:

app/agents/base_agent.py

M46 introduced:

```python
@property
def model_configuration(self) -> AgentModelConfiguration | None:
    return self._model_configuration
```

M47 retains this read-only public property and adds the following internal method:

```python
_update_model_configuration(configuration)
```

### Responsibility

This internal method allows AgentConfigurationManager to synchronize centralized configuration changes with an Agent instance.

Validation:
- Accepts AgentModelConfiguration or None.
- Rejects unsupported configuration types with TypeError.
The method updates the internal `_model_configuration` reference.

The public property remains read-only. Callers should use AgentConfigurationManager rather than modifying Agent configuration directly.

BaseAgent does not acquire a dependency on AgentConfigurationManager or ModelRouter.

This keeps the BaseAgent abstraction independent from configuration orchestration.

## 6. AgentConfigurationManager

Files:
- app/services/agent_configuration/agent_configuration_manager.py
- app/services/agent_configuration/__init__.py

### 6.1 Responsibility

AgentConfigurationManager coordinates Agent identity registration and centralized model configuration management.

It uses two injected dependencies:
- AgentRegistry
- AgentConfigurationRegistry
Both dependencies are optional. When omitted, the manager creates its own registry instances.

Dependency injection allows the manager to share an existing AgentRegistry with AgentOrchestrator and supports isolated testing.

### 6.2 Constructor


```python
AgentConfigurationManager(
    agent_registry=None,
    configuration_registry=None,
)
```

Validation:
- A supplied Agent registry must be an AgentRegistry instance.
- A supplied configuration registry must be an AgentConfigurationRegistry instance.
Invalid dependencies raise TypeError.

### 6.3 Public Methods


#### `register_agent(agent)`

Registers a BaseAgent and synchronizes its initial model configuration.

Execution flow:
1. Validate that the object is a BaseAgent instance.
2. Register the Agent in AgentRegistry.
3. Register its permanent ID and current model configuration in AgentConfigurationRegistry.
4. If configuration registration fails, unregister the Agent from AgentRegistry.
5. Re-raise the original exception.
This rollback prevents a partially registered Agent when the second registration operation fails.

An Agent without an explicit configuration is registered with a None configuration.

#### `get_configuration(agent_id)`

Retrieves the configuration for an existing Agent.

Execution flow:
1. Resolve the Agent through AgentRegistry.
2. Raise KeyError if the Agent does not exist.
3. Retrieve its configuration from AgentConfigurationRegistry.
This prevents the manager from exposing configuration records for unknown Agents.

#### `update_configuration(agent_id, configuration)`

Updates centralized and runtime model configuration.

Execution flow:
1. Validate the optional configuration type.
2. Resolve the Agent through AgentRegistry.
3. Raise KeyError if the Agent does not exist.
4. Update AgentConfigurationRegistry.
5. Synchronize the Agent runtime configuration through _update_model_configuration().
The registry is the centralized management source, while the Agent property provides the configuration consumed by its runtime behavior.

The current implementation updates the registry first and then synchronizes the Agent runtime reference.

#### `reset_configuration(agent_id)`

Resets an Agent's model configuration to None.

This delegates to update_configuration(agent_id, None) so the same validation and synchronization path is reused.

#### `unregister_agent(agent_id)`

Removes an Agent and its centralized configuration.

Execution flow:
1. Unregister the Agent from AgentRegistry.
2. If an Agent was found, remove its configuration from AgentConfigurationRegistry.
3. Return the removed Agent.
Returns None when the Agent ID is unknown.

## 7. AgentOrchestrator Integration

File:

app/agents/orchestrator.py

M47 adds an optional constructor dependency:

```python
AgentOrchestrator(
    registry=None,
    configuration_manager=None,
)
```


### 7.1 Legacy Behavior

When no configuration manager is supplied:
- The Orchestrator uses the injected AgentRegistry or creates a new one.
- Agent registration continues directly through AgentRegistry.
- Existing list and execution behavior remains unchanged.

### 7.2 Managed Behavior

When AgentConfigurationManager is supplied:
- The Orchestrator uses the manager's AgentRegistry.
- Agent registration is delegated to configuration_manager.register_agent().
- Initial Agent model configuration is synchronized automatically.
If both registry and manager are supplied, the registry must be the exact same instance as the manager's AgentRegistry.

A mismatch raises ValueError.

An invalid manager raises TypeError.

This prevents the Orchestrator and configuration manager from operating on separate Agent registries.

### 7.3 Preserved Interface

The following existing interfaces remain available:
- agents
- register_agent(agent)
- list_agents()
- execute(agent_name, task)
The legacy name-keyed agents property and existing execution behavior are retained.

The Orchestrator does not become responsible for model configuration storage or model selection.

## 8. Configuration Lifecycle


### 8.1 Registration

Agent
  |
  v
AgentConfigurationManager.register_agent()
  |
  v
AgentRegistry.register()
  |
  v
AgentConfigurationRegistry.register()
  |
  v
Agent and configuration are registered

If configuration registration fails, AgentRegistry registration is rolled back.

### 8.2 Configuration Update

AgentConfigurationManager.update_configuration()
  |
  v
Validate configuration
  |
  v
Find Agent through AgentRegistry
  |
  v
AgentConfigurationRegistry.update()
  |
  v
BaseAgent._update_model_configuration()
  |
  v
Central and runtime configurations synchronized


### 8.3 Configuration Reset

AgentConfigurationManager.reset_configuration()
  |
  v
update_configuration(agent_id, None)
  |
  +--> AgentConfigurationRegistry = None
  |
  +--> BaseAgent.model_configuration = None


### 8.4 Agent Removal

AgentConfigurationManager.unregister_agent()
  |
  v
AgentRegistry.unregister()
  |
  v
AgentConfigurationRegistry.unregister()
  |
  v
Agent and centralized configuration removed


## 9. Separation of Responsibilities

M47 deliberately avoids combining configuration management with model execution.
Component	Responsibility
AgentRegistry	Agent identity, registration, and lookup
AgentConfigurationRegistry	Centralized Agent model configuration storage
AgentConfigurationManager	Registration coordination and configuration lifecycle
BaseAgent	Agent identity and runtime configuration reference
AgentOrchestrator	Agent registration coordination and task execution
AgentModelConfiguration	Per-Agent model selection preferences
ModelRouter	Model selection, fallback, health, budget, usage, and generation
ModelRegistry	Available model metadata

This separation allows future interfaces to manage configuration without coupling API or frontend code directly to Agent internals.

## 10. Testing and Regression Coverage

New test files:
- tests/test_agent_configuration_registry.py
- tests/test_agent_configuration_manager.py
Updated test files:
- tests/test_base_agent.py
- tests/test_orchestrator_registry_integration.py

### 10.1 Registry Tests

Coverage includes:
- Configuration registration and retrieval.
- Registration without an explicit configuration.
- Duplicate registration rejection.
- Configuration update and reset.
- Unknown Agent handling.
- Invalid configuration rejection.
- Unregistration.
- Independent dictionary copies.
- Agent ID type validation and normalization.

### 10.2 Manager Tests

Coverage includes:
- Default and injected dependencies.
- Invalid dependency rejection.
- Agent registration with and without initial configuration.
- Non-Agent and duplicate registration rejection.
- Rollback when configuration registration fails.
- Configuration lookup.
- Unknown Agent lookup rejection.
- Central and runtime configuration synchronization.
- Configuration reset.
- Invalid update rejection.
- Unknown Agent update rejection.
- Agent and configuration removal.

### 10.3 BaseAgent Tests

Coverage includes:
- Internal configuration updates.
- Internal configuration reset.
- Invalid internal configuration rejection.
- Preservation of the read-only public property.

### 10.4 Orchestrator Integration Tests

Coverage includes:
- Manager registry reuse.
- Matching registry and manager acceptance.
- Invalid manager rejection.
- Mismatched registry rejection.
- Configuration synchronization during Agent registration.
- Preserved Agent execution.
- Preserved legacy Agent lookup and listing behavior.

### 10.5 Full Regression Result

Command:

```bash
python -m unittest discover -s tests -v
```

Result before documentation:

```text
Ran 458 tests in 1.134s

OK
```

All 458 tests passed, covering the M47 implementation and existing M02-M46 functionality.

## 11. Architecture Decisions


### 11.1 Keep AgentRegistry and AgentConfigurationRegistry Separate

Agent identity and model configuration have different responsibilities and lifecycles.

Keeping separate registries avoids turning AgentRegistry into a general-purpose storage component.

### 11.2 Use AgentConfigurationManager as the Coordination Layer

Callers use one manager interface for Agent registration and configuration lifecycle operations.

This avoids requiring API, frontend, or application code to coordinate multiple registries manually.

### 11.3 Preserve the Agent Runtime Configuration Reference

The centralized registry stores the management configuration, while BaseAgent retains a runtime reference.

AgentConfigurationManager is responsible for keeping the two synchronized.

This avoids introducing a global singleton or making BaseAgent depend on management services.

### 11.4 Keep Orchestrator Integration Optional

Existing applications can continue using AgentOrchestrator without a configuration manager.

New application composition can inject AgentConfigurationManager when centralized configuration management is required.

### 11.5 Keep Model Execution Inside ModelRouter

AgentConfigurationManager does not select providers, choose models, perform health checks, enforce budgets, or track usage.

Those responsibilities remain within the M45-M46 model-routing architecture.

## 12. Scope Boundaries

Included in M47:
- Centralized in-memory Agent model configuration registry.
- Agent configuration lifecycle manager.
- Runtime configuration synchronization.
- Optional Orchestrator integration.
- Backward compatibility and regression testing.
Not included:
- Persistent configuration storage.
- SQL database integration.
- FastAPI endpoints.
- Frontend configuration management.
- User and tenant authorization.
- Agent timeout, memory, execution, or business configuration.
- Provider or model routing changes.
These areas can be introduced in later milestones when required by the application.

## 13. Future Integration

The M47 management interface establishes a foundation for future application layers.

A future API can call AgentConfigurationManager to:
- List registered Agents.
- Retrieve an Agent's model configuration.
- Update model preferences.
- Reset model preferences.
- Register or remove Agents through controlled application workflows.
A future frontend can consume those API operations without directly accessing AgentRegistry or AgentConfigurationRegistry.

Persistent storage can later replace or extend the in-memory registry implementation, provided the management contract and runtime synchronization behavior remain stable.

## 14. Completion Criteria

M47 is considered complete when:
- AgentConfigurationRegistry manages Agent model configuration records.
- AgentConfigurationManager coordinates Agent registration and configuration lifecycle.
- Runtime Agent configuration remains synchronized after updates and resets.
- Agent registration rollback prevents partial registration.
- AgentOrchestrator optionally integrates with the manager.
- Legacy Agent registration and execution behavior remains compatible.
- All regression tests pass.
- Documentation is committed with the implementation.
