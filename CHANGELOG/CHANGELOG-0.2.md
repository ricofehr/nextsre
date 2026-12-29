# v0.2.0

## Changes by Kind

### Improvement

- Harden the shell harness against attached short flags, case tricks and root/directory options, with explicit flag allowlists for df, free, dig and uptime
- Validate the Host header on both A2A agent servers, and run every compose service read-only with no-new-privileges
- Fix runtime races: single-flight agent start-up, cross-process locking of the demo state, URLs resolved at call time and backend clients closed after use
- Require Python 3.12 and upgrade the runtime dependencies
