# Spec Delta

## MODIFIED Requirements

### Requirement: Recommendation instead of delegation
With `OBSERVE_ONLY` true, the Observer's instructions SHALL state that it cannot request any change, and SHALL ask it to return only a concise final incident report containing the symptom, the root-cause hypothesis with its evidence, and a recommended remediation (action, target resource and namespace, rollback) for a human to apply, without intermediate reasoning prose or scratchpad preamble.

#### Scenario: Report carries a recommendation, not an action
- **WHEN** the Observer completes an investigation in observe-only mode
- **THEN** its instructions direct a final report with symptom, root cause, evidence and a recommended remediation, and never claim that an action was taken

#### Scenario: Final report omits reasoning preamble
- **WHEN** the Observer formats its final response in observe-only mode
- **THEN** its instructions direct returning only the structured incident report without intermediate scratchpad or chain-of-thought preamble

## ADDED Requirements

### Requirement: Resilient investigation discipline
The Observer's investigation instructions SHALL direct the agent to treat tool permission errors as missing visibility rather than evidence of health, re-check active alerts or key metrics before concluding multi-step investigations, and verify a component's actual namespace before recommending an action against it.

#### Scenario: Instructions guard against RBAC blind spots, stale metrics, and wrong namespaces
- **WHEN** the Observer agent is built (in either standard or observe-only mode)
- **THEN** its system instructions require reporting permission errors as visibility gaps, re-checking current alert/metric state before concluding, and confirming the actual namespace of any targeted component
