# v0.6.2

## Changes by Kind

### Bug Fix

- Target the workload named by an alert before exporter service or job labels, in Observer prompts and notification cards
- Return sanitized errors for Kubernetes 403 and 404 responses from the read-only server instead of opaque crashes
- Tell the Observer to treat permission errors as visibility gaps, re-verify alerts before concluding and output only its report
- Keep traces connected across the gateway's background dispatch and every MCP server call

# v0.6.1

## Changes by Kind

### Bug Fix

- Declare the A2A protocol version on the Observer and Operator agent cards, which removes the spec-compliance warning at start-up

# v0.6.0

## Changes by Kind

### Improvement

- Publish one non-root container image for every component, with the gateway, the Kubernetes client and a checksum-verified kubectl
- Add an observe-only mode (OBSERVE_ONLY=1) in which the Observer recommends a fix instead of requesting it
- Make the gateway refuse to start in real mode without WEBHOOK_AUTH_TOKEN, and publish the Observer's report through the notifiers
- Document the Kubernetes deployment contract: environment, probes, RBAC, admission policy and NetworkPolicies
