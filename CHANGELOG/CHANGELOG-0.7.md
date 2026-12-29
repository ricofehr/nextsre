# v0.7.0

## Changes by Kind

### Improvement

- Add an ntfy notifier, configured with NTFY_URL, an optional NTFY_TOKEN and an NTFY_PHASES filter
- Notify a triage milestone as soon as the gateway dispatches a firing alert
- Propagate the incident ID from the gateway to the Observer, so remediation milestones carry the real alert fingerprint
