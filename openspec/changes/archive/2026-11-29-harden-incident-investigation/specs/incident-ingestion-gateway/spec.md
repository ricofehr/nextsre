# Spec Delta

## ADDED Requirements

### Requirement: Workload-first target resolution from alert labels
When constructing the Observer prompt and incident notification cards from an Alertmanager payload, the gateway SHALL resolve the affected target from workload labels (`deployment`, `statefulset`, `daemonset`, `pod`, `app`) before falling back to `service` and `job`.

#### Scenario: Deployment alert selects deployment label over kube-state-metrics service label
- **WHEN** Alertmanager sends a firing `KubeDeploymentReplicasMismatch` alert with `namespace="workers"`, `deployment="runner-protected"`, and `service="prometheus-kube-state-metrics"`
- **THEN** the investigation prompt and published incident notification identify `runner-protected` (not `prometheus-kube-state-metrics`) as the target workload in namespace `workers`

#### Scenario: Pod alert selects pod label over exporter service label
- **WHEN** Alertmanager sends a firing `KubePodCrashLooping` alert with `namespace="payments"`, `pod="payments-api-0"`, and `service="prometheus-kube-state-metrics"`
- **THEN** the investigation prompt and published incident notification identify `payments-api-0` in namespace `payments`

#### Scenario: Alert with only service or job label preserves existing fallback
- **WHEN** Alertmanager sends a firing alert carrying `service="payments-api"` and `namespace="payments"` without Kubernetes workload labels
- **THEN** the investigation prompt and published incident notification identify `payments-api` in namespace `payments`
