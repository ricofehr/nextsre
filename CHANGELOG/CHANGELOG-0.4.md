# v0.4.0

## Changes by Kind

### Improvement

- Replace the Elasticsearch logs server with a Grafana Loki server, with escaped LogQL, optional basic auth and trace_id extraction
- Add a Grafana Tempo traces server with search_traces and get_trace
- Export OpenTelemetry spans over OTLP when configured, and propagate the W3C trace context across agents and MCP tools without recording tool arguments
