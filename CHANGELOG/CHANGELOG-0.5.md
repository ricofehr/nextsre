# v0.5.0

## Changes by Kind

### Improvement

- Add an ingestion gateway that receives Alertmanager webhooks, deduplicates alerts and dispatches investigations to the Observer
- Type remediation proposals with precomputed rollback actions, and quarantine untrusted telemetry against prompt injection
- Add a mutation circuit breaker on the write path: per-workload cooldowns and per-incident action quotas
- Send milestone notifications to the console, Slack or a webhook, with an approval callback, and tag spans with the GenAI semantic conventions
