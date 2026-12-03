# Spec Delta

## ADDED Requirements

### Requirement: Triage notification on alert dispatch
When the gateway accepts a new (non-deduplicated) firing alert and dispatches an Observer investigation, the gateway SHALL emit a `triage` milestone notification carrying the incident identifier, resolved workload target, namespace, alert name, severity, and sanitized summary before awaiting the Observer result.

#### Scenario: Accepted firing alert emits triage before Observer finishes
- **WHEN** Alertmanager posts a new firing alert to `/api/v1/alerts`
- **THEN** the gateway emits a `triage` milestone notification with the alert's fingerprint, workload target, namespace, alert name, and sanitized summary prior to publishing the final `hypothesis` or `failed` card

#### Scenario: Deduplicated alert does not emit a duplicate triage notification
- **WHEN** a repeated alert firing is deduplicated by the gateway
- **THEN** no `triage` milestone notification is emitted

### Requirement: Incident identifier propagation to Observer
When dispatching an investigation to the Observer over A2A, the gateway SHALL send the alert's incident identifier in the `X-Incident-Id` HTTP header so downstream remediation milestones correlate to the same incident.

#### Scenario: Gateway forwards incident identifier header on A2A call
- **WHEN** the gateway dispatches an alert with fingerprint `fp-42` to the Observer
- **THEN** the outgoing A2A request includes `X-Incident-Id: fp-42`

## MODIFIED Requirements

### Requirement: Investigation report published through notifiers
When an Observer investigation dispatched by the gateway completes, the gateway SHALL publish the Observer's final report through the configured notifiers (console always, plus Slack, `ntfy`, and the generic webhook when configured), carrying the alert's service and namespace. When the dispatch fails or times out, the gateway SHALL publish a failure notification instead.

#### Scenario: Completed investigation is published
- **WHEN** the Observer returns a report for a dispatched alert
- **THEN** the notifiers receive an incident card containing that report, the alert's service and its namespace

#### Scenario: Failed investigation is published as a failure
- **WHEN** the Observer call raises or exceeds its timeout
- **THEN** the notifiers receive an incident card in the failed phase naming the error
