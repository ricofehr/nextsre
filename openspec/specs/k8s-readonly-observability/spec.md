# k8s-readonly-observability Specification

## Purpose
Ensures the Kubernetes read-only MCP tool server surfaces expected Kubernetes API access and lookup errors clearly to the Observer agent so missing visibility is reported accurately rather than masked as an opaque tool crash.

## Requirements

### Requirement: Sanitized Kubernetes API access and lookup errors
The Kubernetes read-only MCP tools (`list_pods`, `get_pod_logs`, `recent_warning_events`) SHALL translate Kubernetes API `403 Forbidden` and `404 Not Found` errors into concise, sanitized MCP tool errors naming the operation, namespace (and pod name when applicable), and access/lookup reason without exposing raw HTTP headers, cluster tokens, or Python tracebacks to the caller.

#### Scenario: Forbidden API call surfaces RBAC denial to the Observer
- **WHEN** `list_pods`, `recent_warning_events`, or `get_pod_logs` calls the Kubernetes API for a namespace where the service account lacks RBAC permissions (`403 Forbidden`)
- **THEN** the tool fails with an MCP tool error clearly stating that access is forbidden for that resource and namespace, rather than an opaque unexpected tool crash

#### Scenario: Missing pod or namespace surfaces not-found error to the Observer
- **WHEN** `get_pod_logs` requests logs for a pod that does not exist (`404 Not Found`)
- **THEN** the tool fails with an MCP tool error stating that the requested pod or namespace was not found
