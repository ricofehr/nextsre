# v0.1.2

## Changes by Kind

### Bug Fix

- Turn on Host/Origin validation on every MCP server, which the SDK left off when no transport security was passed
- Refuse scaling a deployment to zero replicas unless ALLOW_SCALE_TO_ZERO=1 is set
- Read real Alertmanager alerts as firing from their status instead of labelling every alert resolved
- Report a pod's phase and its container waiting reason separately, so a crash-looping pod looks the same in demo and real mode

# v0.1.1

## Changes by Kind

### Bug Fix

- Pin the kubectl verb in the shell harness and deny mutating subcommands, Secret reads and server redirection, which closed a route around the write agent's namespace allowlist
- Fail closed on DEMO_MODE and ALLOWED_NAMESPACES typos instead of silently arming real backends or matching nothing
- Stop publishing the Operator port, bind every service to loopback by default and run the containers as non-root with only /data writable
- Move demo and real backends behind ports and adapters, and update all dependencies

# v0.1.0

## Changes by Kind

### Improvement

- Replace the Postgres alerts MCP server with a Prometheus alerts server that reads active alerts from Alertmanager and metric snapshots from PromQL
- Replace the db_health tool with a general query_metric(query, minutes) tool, and rename PG_ALERTS_URL to PROMETHEUS_ALERTS_URL
