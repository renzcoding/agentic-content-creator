# M46 — Centralized Per-Agent Model Configuration Foundation

## 1. Overview

M46 introduces centralized, agent-specific model configuration.

Each Agent can define its preferred model, model selection strategy, required capabilities, output-token limit, and fallback behavior without modifying shared ModelRouter configuration.

The implementation extends the M45 multi-provider and intelligent model-routing foundation while preserving the existing BaseLLMProvider contract.

The primary objective is to make model behavior configurable per Agent and ensure that the selected model is actually passed to a compatible provider during generation.

This milestone focuses on the AI engine foundation. Persistent configuration, frontend management, API endpoints, and database integration are outside its scope.

## 2. Baseline and Compatibility

M45 foundation:
- Commit: `821ac3e`
- Branch: `main`
- Existing M44 stable baseline: `5705d0a`

M46 regression result before documentation:
- 417 tests passed.
- `git diff --check` completed without errors.

Backward compatibility requirements:

- Preserve `BaseLLMProvider.generate(prompt) -> str`.
- Preserve existing `ModelRouter.generate(prompt) -> str`.
- Preserve existing OllamaProvider default generation.
- Preserve ProductManagerAgent behavior when no model configuration is supplied.
- Append optional constructor parameters rather than changing existing positional argument order.
- Do not mutate shared ModelRouter settings for individual Agent requests.
- Keep model approval and budget enforcement inside ModelRouter.

## 3. Architecture

M46 introduces the following configuration and integration flow:

```text
BaseAgent
   |
   | model_configuration
   v
AgentModelConfiguration
   |
   v
ProductManagerAgent
   |
   | generate_with_configuration()
   v
ModelRouter
   |
   +--> ModelSelectionPolicy
   |
   +--> ModelHealthChecker
   |
   +--> ModelBudgetManager
   |
   +--> Provider resolution
            |
            v
       OllamaProvider
            |
            | generate_with_model()
            v
       OllamaService
            |
            v
       Selected Ollama model
3.1 AgentModelConfiguration
File:

app/services/llm/agent_model_configuration.py

Defines model preferences and constraints belonging to one Agent.

Constructor:
AgentModelConfiguration(    preferred_model_id=None,    selection_strategy="auto",    required_capabilities=(),    max_output_tokens=None,    fallback_enabled=True,)



Configuration fields:
Field	Type	Responsibility
preferred_model_id	str or None	Preferred or manually selected model ID
selection_strategy	str	Selection behavior: auto, preferred, or manual
required_capabilities	tuple or list	Capabilities required by the Agent
max_output_tokens	int or None	Agent-specific output-token limit
fallback_enabled	bool	Controls whether another eligible model may be attempted

Validation rules:
- Model identifiers must be non-empty strings.
- Selection strategy must be auto, preferred, or manual.
- preferred and manual require a preferred model ID.
- Required capabilities must be a tuple or list of valid identifiers.
- Maximum output tokens must be a positive integer when supplied.
- Boolean values are rejected as integer token limits.
- Fallback configuration must be boolean.
- Manual selection cannot enable fallback.
- Capabilities are normalized and stored as an immutable tuple.
The class exposes read-only properties for its configuration values.

The configuration is immutable by interface; it does not provide public setters.
3.2 Selection Strategy
M46 supports three strategies.
Auto
- Uses eligible models selected by ModelSelectionPolicy.
- Retains local-first model ordering.
- Ignores preferred_model_id.
- Can use fallback according to fallback_enabled.
Preferred
- Attempts the configured preferred model first.
- Requires the preferred model to satisfy capability, enabled, and approval rules.
- When fallback is enabled, other eligible models can be attempted if the preferred model is ineligible or generation fails.
- When fallback is disabled, only the preferred model is attempted.
- An ineligible preferred model is rejected when fallback is disabled.
Manual
- Requires preferred_model_id.
- Selects only the requested model.
- Retains ModelSelectionPolicy approval and capability checks.
- Cannot enable fallback.
- Does not silently substitute another model.
3.3 BaseAgent Integration
File:

app/agents/base_agent.py

BaseAgent now accepts an optional model configuration:
model_configuration: AgentModelConfiguration | None = None



The parameter is appended to the constructor to preserve existing positional compatibility.

Responsibilities:
- Validate the configuration type.
- Store the configuration as _model_configuration.
- Expose it through the read-only model_configuration property.
- Keep model-routing execution outside BaseAgent.
BaseAgent does not directly depend on ModelRouter or execute LLM requests.

This keeps Agent identity and model execution responsibilities separated.
3.4 ProductManagerAgent Integration
File:

app/agents/product_manager.py

ProductManagerAgent accepts the optional model configuration and passes it to BaseAgent.

Generation behavior:

When no model configuration exists:
response = self.provider.generate(prompt)



When an Agent model configuration exists:
response = self.provider.generate_with_configuration(    prompt,    self.model_configuration,)



A provider that does not support this explicit configuration method raises a clear TypeError.

This prevents an Agent from silently claiming to use its requested configuration while executing through an unrelated legacy generation path.

Existing prompt construction, memory, conversation session, history management, and prompt-token budgeting remain unchanged.
3.5 ModelRouter Request-Scoped Configuration
File:

app/services/llm/model_router.py

ModelRouter retains its existing provider contract:
response = model_router.generate(prompt)



M46 adds:
response = model_router.generate_with_configuration(    prompt,    configuration,)



The new method validates AgentModelConfiguration and delegates to the shared internal generation flow.

The internal flow is separated into:
- _select_configurations()
- _generate()
_select_configurations() resolves eligible model candidates according to the Agent strategy.

_generate() executes the selected candidates while retaining existing routing responsibilities.
Capability resolution
Agent-required capabilities are combined with globally required router capabilities.

Duplicate requirements are removed while preserving their order.

The resulting requirements are passed to ModelSelectionPolicy.
Preferred model resolution
For preferred selection, ModelRouter first obtains eligible candidates, then places the configured preferred model at the beginning of the candidate list.

If the preferred model is not eligible:
- Fallback enabled: other eligible candidates remain available.
- Fallback disabled: a ValueError is raised.
Manual selection delegates exact model selection to ModelSelectionPolicy.
Request isolation
Agent configuration is passed as a request-scoped argument.

ModelRouter does not overwrite:
- Global preferred model ID.
- Global required capabilities.
- Global approved model IDs.
- Global maximum output-token setting.
This prevents one Agent request from changing routing behavior for another Agent.
3.6 Provider Model-Aware Generation
The original BaseLLMProvider interface remains unchanged:
generate(prompt) -> str



M46 introduces an optional provider capability:
generate_with_model(    prompt,    model_name,    max_output_tokens=None,) -> str



This is an explicit capability implemented by compatible providers. It is not added as a new abstract method to BaseLLMProvider.

When Agent configuration is supplied, ModelRouter requires the selected provider to implement this method.

A legacy provider that only implements generate() remains compatible with ordinary routing but cannot silently execute an explicitly configured Agent request.
3.7 OllamaProvider and OllamaService
Files:
- app/services/llm/ollama_provider.py
- app/services/ollama_service.py
OllamaProvider preserves its existing method:
generate(prompt)



It also supports:
generate_with_model(    prompt,    model_name,    max_output_tokens=None,)



The model-aware method delegates to OllamaService with the selected model name and optional token limit.

OllamaService now accepts:
generate_response(    prompt,    model_name=None,    max_output_tokens=None,)



Backward-compatible defaults:
- Model name: existing OLLAMA_MODEL setting.
- Output-token limit: 160.
The Ollama API request includes:
- Selected model name.
- Prompt.
- Non-streaming response setting.
- options.num_predict output-token limit.
This closes an important M45 integration gap: selected model metadata is now passed to the actual Ollama generation request instead of always relying on the global default model.
4. Generation and Fallback Flow
For an Agent-configured request, ModelRouter performs the following operations:
1. Validate prompt and AgentModelConfiguration.
2. Reset previous selected-model metadata.
3. Resolve eligible models using the configured strategy.
4. Combine global and Agent capability requirements.
5. Check model health.
6. Resolve the provider registered for the selected model.
7. Perform budget preflight when a budget manager is configured.
8. Require model-aware generation support.
9. Pass the selected model name and Agent output-token limit to the provider.
10. Validate the provider response.
11. Retry generation within the configured retry limit.
12. Attempt another eligible model only when fallback is enabled.
13. Record successful usage.
14. Expose the successful model ID through last_selected_model_id.
Failed generation attempts are not recorded as successful usage.

Usage-tracking failures do not trigger another model-generation attempt.
5. Output Token and Budget Behavior
M46 separates the provider output-token limit from the budget-estimation limit.

Provider output-token behavior:
- An Agent-specific max_output_tokens value is passed to the model-aware provider.
- When no Agent-specific value is supplied, None is passed to preserve the provider's own default behavior.
- OllamaService retains its default output-token limit of 160.
Budget behavior:
- An Agent-specific output-token limit is used for budget estimation when supplied.
- Otherwise, ModelRouter uses its existing global maximum output-token estimate.
- Budget checks remain inside ModelRouter.
- Agent configuration cannot bypass an exceeded budget.
The budget check is an estimate and not an atomic reservation. Existing M45 budget limitations remain applicable.
6. Approval and Safety Boundaries
Agent configuration does not grant model approval.

ModelSelectionPolicy continues to enforce:
- Model enabled status.
- Required capabilities.
- Local-model eligibility.
- Explicit approval for non-local or approval-required models.
ModelRouter continues to enforce budget checks, health checks, bounded retries, fallback behavior, and usage tracking.

Manual selection cannot bypass approval requirements.

An Agent cannot force an unapproved cloud model to execute by setting preferred_model_id.
7. Tests and Regression Coverage
New test coverage includes:
AgentModelConfiguration
File:

tests/test_agent_model_configuration.py

Coverage:
- Default configuration.
- Normalized configuration.
- Manual strategy validation.
- Preferred and manual model ID requirements.
- Invalid identifiers.
- Invalid selection strategies.
- Invalid capabilities.
- Invalid output-token limits.
- Invalid fallback settings.
- Immutable capability collection.
BaseAgent
File:

tests/test_base_agent.py

Coverage:
- Default model configuration.
- Accepting a valid configuration.
- Rejecting an invalid configuration.
- Read-only configuration property.
ModelRouter
File:

tests/test_model_router.py

Coverage includes:
- Agent-specific model generation.
- Preferred model selection.
- Fallback after generation failure.
- Fallback after model ineligibility.
- Disabled fallback behavior.
- Auto strategy ignoring preferred_model_id.
- Manual model selection.
- Cloud approval enforcement.
- Legacy provider incompatibility for explicit Agent configuration.
- Request-scoped configuration isolation.
- Agent output-token budget estimation.
- Budget enforcement.
- Capability filtering.
- Existing router budget defaults.
ProductManagerAgent
File:

tests/test_product_manager.py

Coverage:
- Delegating Agent configuration to a model-aware provider.
- Rejecting providers without explicit configuration support.
- Preserving legacy generation behavior without Agent configuration.
Ollama
File:

tests/test_ollama_service.py

Coverage:
- Selected model name in the API request.
- Custom output-token limit.
- Legacy default model behavior.
- Default output-token behavior.
- Invalid model and token-limit validation.
Integration
File:

tests/test_model_router_integration.py

Verifies the end-to-end path:
ProductManagerAgent
    -> ModelRouter
    -> ModelSelectionPolicy
    -> OllamaProvider-compatible model-aware provider
    -> Usage tracking


The integration test verifies that the selected model name and output-token limit reach the provider.
Regression Result
The full test suite completed successfully before documentation:
Ran 417 tests
OK


git diff --check also completed without errors.

These tests use controlled test providers and mocks. They do not constitute a live Ollama deployment test.
8. Scope and Limitations
M46 intentionally does not implement:
- Database persistence for Agent model settings.
- Frontend model configuration screens.
- FastAPI configuration endpoints.
- User-level or organization-level model settings.
- Division-level model configuration management.
- Dynamic provider installation.
- Cloud provider implementations.
- Distributed routing or microservices.
- Persistent usage analytics.
The current configuration is an in-memory Python object supplied when an Agent is initialized.

ModelRouter and OllamaProvider support explicit model-aware execution, while other providers must implement the same optional capability before they can serve explicitly configured Agent requests.
9. Architecture Decisions
The following decisions preserve the project's modular architecture:
1. AgentModelConfiguration is separate from ModelConfiguration.
2. ModelConfiguration continues to represent metadata for one registered model.
3. AgentModelConfiguration represents the preferences and constraints of one Agent.
4. BaseAgent stores configuration but does not execute model selection.
5. ModelRouter remains the owner of model selection and execution.
6. Provider-specific model execution remains inside provider implementations.
7. BaseLLMProvider is not expanded with a new abstract method.
8. Per-request configuration does not mutate shared router state.
9. Approval and budget enforcement cannot be bypassed by Agent preferences.
10. Persistence and frontend management are deferred until their architectural layer is ready.
This approach supports future configuration management through an API and dashboard without prematurely introducing database or UI dependencies into the core Agent layer.
10. Next Milestone Direction
Potential next steps include:
- Integrating model configuration into additional production Agents.
- Defining a centralized configuration-loading boundary.
- Preparing configuration serialization and validation for future API use.
- Expanding provider capability contracts as additional providers are introduced.
- Adding configuration management through the future backend and frontend.
These steps should preserve the current local-first execution path and backward compatibility.

The immediate priority remains the AI Content Creator Version 1. Broader business-sector SaaS functionality remains a later product direction and is not part of M46 implementation.
11. Completion Checklist
- [x] Introduce AgentModelConfiguration.
- [x] Add Agent-specific model selection strategies.
- [x] Integrate optional model configuration into BaseAgent.
- [x] Integrate ProductManagerAgent with configured generation.
- [x] Add request-scoped ModelRouter configuration.
- [x] Preserve BaseLLMProvider compatibility.
- [x] Add model-aware Ollama generation.
- [x] Enforce approval and budget boundaries.
- [x] Add unit and integration regression tests.
- [x] Full regression suite passed: 417 tests.
- [x] Initial diff whitespace check passed.
- [ ] Final source and documentation review.
- [ ] Final regression run.
- [ ] Commit and push M46.
  EOF
