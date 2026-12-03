# chatops-notifications Specification

## Purpose
Provides a multi-channel incident notification pipeline dispatching progressive milestone status cards and handling interactive human approval callbacks over Slack Block Kit and webhooks.

## Requirements

### Requirement: Progressive incident milestone notifications
The notification engine SHALL dispatch structured milestone notifications for incident phases including triage, root-cause diagnosis, remediation proposal, verification, and resolution.

#### Scenario: Incident transition emits formatted status card
- **WHEN** the agent enters a new incident phase or completes a milestone
- **THEN** a notification payload formatted for Slack Block Kit or generic webhook is dispatched to configured endpoints

### Requirement: Interactive human-in-the-loop approval callback
When human approval is required (`REQUIRE_APPROVAL=1`), the notification engine SHALL emit an approval request with interactive buttons and pause execution until an authorized callback is received or timeout expires.

#### Scenario: Authorized human approval resumes Operator execution
- **WHEN** an operator clicks "Approve" via Slack or submits a valid approval callback to the notification endpoint
- **THEN** the approval gate validates the action token, unblocks the Operator, and executes the pending mutation

#### Scenario: Approval denial or timeout aborts remediation
- **WHEN** an operator clicks "Deny" or the approval timeout expires without a response
- **THEN** the mutation is aborted and the incident status is updated to rejected

### Requirement: ntfy push notification channel
When `NTFY_URL` is configured, the notification engine SHALL publish milestone cards via HTTP `POST` to `NTFY_URL` with a UTF-8 body (truncated on a valid UTF-8 boundary to at most 3800 bytes) and single-line printable ASCII `Title`, `Priority`, and `Tags` headers. When `NTFY_TOKEN` is set (ignoring surrounding whitespace), requests SHALL send `Authorization: Bearer <token>`. Failures SHALL log only the target hostname and error type, never the URL path or token.

#### Scenario: Milestone card published to ntfy with phase priority and tags
- **WHEN** `NTFY_URL` is set and a milestone card is emitted for `remediation_proposed`, `action_executing`, or `failed`
- **THEN** the engine sends an HTTP `POST` to `NTFY_URL` with `Priority: 4`, phase-appropriate `Tags`, a single-line ASCII `Title`, and a UTF-8 body containing the incident metadata and summary

#### Scenario: Approval-required card is elevated to urgent priority
- **WHEN** `NTFY_URL` is set and a milestone card has `requires_approval=True`
- **THEN** the engine sends `Priority: 5` and includes the `warning` tag

#### Scenario: Bearer token strips surrounding whitespace
- **WHEN** `NTFY_TOKEN` is configured with a trailing newline (as from a Kubernetes Secret file)
- **THEN** the outgoing request carries `Authorization: Bearer <trimmed-token>`

#### Scenario: Untrusted title characters cannot inject headers
- **WHEN** a milestone card title contains CR/LF newlines or non-ASCII characters
- **THEN** the outgoing `Title` header contains only single-line printable ASCII with no raw `\r` or `\n`

#### Scenario: Long report is truncated within UTF-8 inline byte budget
- **WHEN** a milestone card summary exceeds 3800 UTF-8 bytes (including multi-byte characters)
- **THEN** the outgoing request body is valid UTF-8 of at most 3800 bytes ending with an ellipsis

#### Scenario: Failed delivery logs host only without leaking topic or token
- **WHEN** posting to `NTFY_URL` raises a network error or returns a non-2xx response
- **THEN** the notifier returns `False` and logs only the hostname and error type, omitting the URL path and `NTFY_TOKEN`

### Requirement: Phase filtering for ntfy notifications
When `NTFY_PHASES` is set to a non-empty comma-separated list of phase names, the `ntfy` notifier SHALL publish only cards whose `phase` is in that set and SHALL skip other phases without making an HTTP request. When `NTFY_PHASES` is unset or blank, all phases SHALL be published.

#### Scenario: Phase filter skips excluded phase
- **WHEN** `NTFY_PHASES="hypothesis,remediation_proposed,action_executing,failed"` and a `triage` card is emitted
- **THEN** no HTTP request is sent to `NTFY_URL` for the `triage` card

#### Scenario: Phase filter allows included phase
- **WHEN** `NTFY_PHASES="hypothesis,failed"` and a `hypothesis` card is emitted
- **THEN** the card is published to `NTFY_URL`

### Requirement: Remediation milestones carry incident correlation and full outcome
When the Observer delegates a remediation, the emitted `remediation_proposed` and `action_executing` milestone cards SHALL use the active propagated incident identifier (falling back to `"incident"` when invoked without one) and SHALL include the full Operator outcome text rather than truncating at 150 characters.

#### Scenario: Propagated incident identifier appears on remediation cards
- **WHEN** the Observer handles an A2A request carrying `X-Incident-Id: fp-abc123` and invokes `request_remediation`
- **THEN** both `remediation_proposed` and `action_executing` cards carry `incident_id="fp-abc123"`

#### Scenario: Operator outcome longer than 150 characters is preserved
- **WHEN** the Operator returns a 300-character remediation result
- **THEN** the emitted `action_executing` card carries the full 300-character summary
