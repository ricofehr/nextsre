# v0.8.1

## Changes by Kind

### Bug Fix

- Merge the OpenSpec archive PR through the ruleset's admin bypass, so required checks still pending no longer block it

# v0.8.0

## Changes by Kind

### Improvement

- Carry the agent configuration in the repository, so the development chain runs from a clone in Claude Code, opencode and Antigravity
- Invoke the OpenSpec steps by skill name, from a single copy of the skills shared by every agent
- Guard the agent configuration with offline tests, and document it in docs/agentic-workflow.md
