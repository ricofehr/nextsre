# AGENTS.md

Guidance for coding agents working in this repository. Claude Code loads it through
`CLAUDE.md`; opencode and Antigravity read it directly. It is the only rules file: the
project, how to work on it, and the rules every change is held to.

## Project Overview

NextSRE is a distributed SRE incident-response system that splits investigation from remediation across a hard privilege boundary. An **Observer** agent (read-only) investigates incidents and delegates write actions to an **Operator** agent over the A2A protocol. All tools are served by independent MCP servers.

## Commands

### Setup
```bash
cp .env.example .env   # configure LLM endpoint and optional harness knobs
```

### Run (Docker)
```bash
docker compose up --build
# Then trigger a synthetic incident:
python -m scripts.fire_incident
```

### Run (without Docker)
Start each service in a separate terminal — 6 MCP servers on ports 8101–8104 and 8201–8202, then Observer on 9300 and Operator on 9301. See `docker-compose.yml` for the exact commands and env vars.

### Test
```bash
pip install -e ".[dev]"
pytest                        # full suite; offline, no LLM or cluster required
python -m tests.smoke_test    # dependency-free subset
```

`tests/test_harness.py` holds the policy-harness regressions — every case there is a
command or config that the harness once accepted. `tests/test_incident_flow.py` covers
read tools, the recovery loop and the A2A round-trip. `tests/smoke_test.py` is a
pytest-free demo-flow check only; it deliberately does not assert the harness, so a
green smoke run says nothing about the security boundary. `tests/test_agentic_config.py`
guards the agent configuration itself (see `docs/agentic-workflow.md`).

### Lint / Format
```bash
black . && isort . && flake8
git ls-files -z '*.sh' '*.bash' '.claude/scripts/*' | xargs -0 -r shellcheck
```
Configured in `pyproject.toml` (`[tool.black]`, `[tool.isort]`) and `.flake8`; line
length 100. CI runs the same checks in the `lint` job of `.github/workflows/lint.yml`;
Dependabot (`.github/dependabot.yml`) opens weekly update PRs for pip, Docker and GitHub
Actions.

## Architecture

### Agent Split
- **Observer** (`agents/observer/`) — read-only tools only; cannot mutate infrastructure directly. When remediation is required it calls `request_remediation` which sends an A2A task to the Operator.
- **Operator** (`agents/operator/`) — write tools with a three-layer policy harness. It re-evaluates the Observer's proposal against its own harness rather than blindly executing it.
- **`agents/a2a_app.py`** — shared infrastructure: Starlette app builder, `ADKExecutor` (bridges ADK's `A2aAgentExecutor` and `InMemoryRunner` with single-flight lazy initialization and sanitized failure messages), and `call_agent` A2A client helper.

### MCP Servers (`mcp_servers/`)
Six independent HTTP MCP servers provide all tools. Agents load tools via ADK `McpToolset` (`StreamableHTTPConnectionParams`).

| Server | Port | Access |
|---|---|---|
| `k8s_readonly.py` | 8101 | Observer |
| `prometheus_alerts.py` | 8102 | Observer |
| `loki_logs.py` | 8103 | Observer |
| `tempo_traces.py` | 8104 | Observer |
| `k8s_write.py` | 8201 | Operator |
| `shell_exec.py` | 8202 | Operator |

`demo_state.py` is a shared module (not a server) providing thread-safe, atomic-write JSON state used by all servers in demo mode.

### OpenTelemetry Self-Instrumentation (`common/telemetry.py`)
Setting `OTEL_EXPORTER_OTLP_ENDPOINT` (and optional `OTEL_EXPORTER_OTLP_PROTOCOL` / `OTEL_SERVICE_NAME`) enables OTLP span export across both A2A agents and all MCP servers, with W3C `traceparent` propagation across `call_agent` → `build_app` and outbound backend HTTP requests. Leaving `OTEL_EXPORTER_OTLP_ENDPOINT` unset is a strict no-op.

### Defense-in-Depth Harness (Operator)
Three independent layers prevent unsafe mutations:
1. **MCP tool hard policy** — `k8s_write.py` enforces `ALLOWED_NAMESPACES` and `MAX_REPLICAS` env vars; `shell_exec.py` checks binary allowlist, substring denylist, and per-binary verb whitelist. Both raise before any mutation.
2. **Behavioral policy** — system prompt on the Operator.
3. **Human approval gate** — ADK tool confirmation (`require_confirmation=True`), activated only when `REQUIRE_APPROVAL=1`.

### LLM Integration
Both agents use Google ADK's `OpenAILlm` (`google.adk.integrations.openai`) configured as an OpenAI-compatible client (`common/llm.py`) pointing to a local Ollama or llama-server instance — not a cloud API. Set `LLM_BASE_URL` and `LLM_MODEL` in `.env`.

### Demo Mode
`DEMO_MODE=1` enables a fully synthetic incident: `demo_state.py` maintains fake cluster state in a shared JSON file (path set by `DEMO_STATE_FILE`). All six MCP servers read/write this file so the incident progresses realistically without real infrastructure.

### A2A Protocol
Uses A2A SDK 1.x (proto-based). The `fire_incident.py` script sends a JSON-RPC task to the Observer and streams status updates until the incident is resolved. The pinned dependency versions in `pyproject.toml` are load-bearing — A2A 1.x and 0.x are not compatible.

## Development Workflow

Every non-trivial change follows one sequence, driven by **OpenSpec** (spec-driven
development). Each phase has a skill in this repository; invoke it rather than reinventing
its steps. The OpenSpec steps are the `openspec-*` skills, under the same names in the three
harnesses; the `openspec` skill is the entry point when no specific one fits.

1. **Task intake** — `/new-task`: create the local branch and record its base.
2. **Explore** — `/openspec-explore`: think the change through with the user, against the
   codebase, until the requirements are agreed. *(user gate 1)*
3. **Propose** — `/openspec-propose`: write the change and its planning artifacts (proposal,
   specs, design, tasks). The user confirms the proposal. *(user gate 2 — it replaces plan
   mode)*
4. **Apply** — `/openspec-apply-change`: implement the tasks. Once the proposal is confirmed, do not
   ask for further approval unless the scope materially changes or only the user can
   resolve a fork.
5. **Verify** — `/openspec-verify-change`: check the implementation against the change artifacts.
6. **Post-implementation check** — `/post-impl-check`: linters, tests, a rules pass, and two
   parallel review subagents (`quality-reviewer`, `security-reviewer`).
7. **Push** — `/push-pr`: commit, push with `--force-with-lease`, write the PR description,
   refresh README / docs when relevant.
8. **Archive** — after the PR merges, `.github/workflows/openspec-archive.yml` archives every
   complete change onto one rolling `chore/openspec-archive` PR and merges it. Never archive
   in a feature branch.
9. **Release** — automatic: when a `feat`, `fix` or `<type>!` PR merges,
   `.github/workflows/release.yml` tags the merge commit `vX.Y.Z`, publishes its GitHub release from
   the notes the PR added to `CHANGELOG/unreleased.md`, and merges a `chore(release)` PR that moves
   them into `CHANGELOG/CHANGELOG-X.Y.md`. After each merge, check that the tag, the release and the
   notes PR came out (`gh run list --workflow release`, `gh release view`); report a red run, and
   never tag or release by hand on top of it.

### Auto-run chain

Phases 1 → 7 run as one chain. The only interactive gates are "requirements agreed" (end of
explore) and "proposal confirmed" (after propose); everything after gate 2 is authorized by
that confirmation, so do not ask "should I run the check?" or "should I push?".

```
/new-task → /openspec-explore → [requirements agreed] → /openspec-propose → [proposal confirmed]
          → /openspec-apply-change → /openspec-verify-change → /post-impl-check → /push-pr
                          └──────── halt on failure ────────┘
```

A failed step stops the chain: do not invoke the next skill, report what failed and which
steps were skipped, and wait for the user. A halt is a stop, not a retry — each skill has
its own capped fix loop. `/push-pr` is the last link; nothing follows it automatically. The
user can opt out for a run ("just the check", "don't push", "no chain").

| Step | Halts the chain when |
|---|---|
| `/new-task` | The working tree is dirty, the current branch already carries another task, or the branch cannot be created; another branch already carries a change on the same capability and the user chooses to wait; the user rejects the requirements or the proposal; implementation hits a fork only the user can resolve. |
| `/openspec-verify-change` | A CRITICAL issue is still reported after 2 fix-and-re-verify attempts. WARNING and SUGGESTION issues go to the reviewers instead. |
| `/post-impl-check` | Linters still fail after 5 iterations; tests still fail after 5 attempts; a HIGH or MEDIUM review finding could not be fixed. Equivalently: the marker `$(git rev-parse --absolute-git-dir)/.claude-post-impl-ok` was not written. |
| `/push-pr` | It is run on the default branch; the push is rejected. |

### Diff base

Every diff and PR target follows the branch's base, printed by `.claude/scripts/base-ref`
(`--name` for the bare branch name). It asks the `mr-base` helper when one is installed,
else reads the base recorded in `git config branch.<branch>.mrbase` (`/new-task` records
it; a stacked branch records its parent), else falls back to the remote default branch.
With plain `git` it needs nothing outside the repository. `/push-pr` still refuses to run
on the default branch itself.

## Development Rules

Apply these on every code change. They are the standard the reviewers measure against.

- **Clean Architecture** — dependencies point inward only (domain → application →
  infrastructure, never the reverse). Domain code imports no infrastructure or framework
  code. Ports live in the inner layer, adapters in the outer.
- **SOLID** — one reason to change per class or function; extend by composition or new
  types, not by editing core abstractions; subtypes honour their supertype's contract;
  small, focused interfaces; depend on abstractions and inject collaborators.
- **Clean Code** — meaningful names; small functions that do one thing; no dead code, no
  commented-out blocks, no unused imports, no comments restating the code.
- **KISS** — the simplest implementation that meets the requirement. No premature
  abstraction (rule of three before extracting). No error handling, fallback or validation
  for scenarios that cannot occur.

### Coding style and linters

| Language | Style | Auto-fix | Verify |
|---|---|---|---|
| Python | PEP 8, line length 100 (`pyproject.toml`, `.flake8`) | `black`, `isort` | `flake8` |
| Shell | Google Shell Style | `shfmt` if available | `shellcheck` |
| YAML | `yamllint` only if the project configures it | — | — |

Run linters from the repository root so the root configuration applies. The `lint` job in
`.github/workflows/lint.yml` is the contract: what it runs must pass locally before a push.

### Specialist agents

Delegate scoped implementation work to the language IC agent — `python-ic` for Python,
`shell-ic` for shell scripts — and reviews to `quality-reviewer` and `security-reviewer`
(`/post-impl-check` spawns both). `project-lead` is the main agent of a long-running
session that delegates to them. Their definitions are in `.claude/agents/<name>.md`
(Claude Code), `.opencode/agents/<name>.md` (opencode) and `.agents/agents/<name>/agent.md`
(Antigravity), with the same body in the three.

### Push discipline

- Never push until linters and tests pass and both reviewers are green.
- Update the commit message and the PR description on every push, from the current diff.
- When the diff changes a public API, CLI flag, configuration option or deployment
  resource, refresh the README / docs in the same commit.
- Force-push only with `--force-with-lease --force-if-includes`. Never push to the default branch.
- Add no labels to a PR unless the user asks.
- The PR title's conventional type sets the release: `feat` → minor, `fix` → patch, `<type>!` →
  major (breaking), anything else → none. Choose it deliberately. While the major version is 0,
  never use a `!` title.
- A `feat`, `fix` or breaking PR adds its release notes as one-line bullets under `### Improvement`
  or `### Bug Fix` in `CHANGELOG/unreleased.md`. Never write a version number.
- `.github/workflows/release*.yml` and `.github/scripts/release*.sh` are verbatim copies of a shared
  source: don't edit them here.

### No private data in the repository

This repository is public. Never write private data into anything that lands in it: code,
configuration, comments, OpenSpec artifacts, docs, commit messages, branch names, PR titles
and bodies.

- **Private data** means: names and addresses of personal or internal machines, private
  network ranges and the addresses in them, SSH users and ports, hardware details of a
  specific environment, absolute paths containing a user name, e-mail addresses beyond the
  git author identity, and secrets, tokens or API keys — revoked or placeholder-looking
  ones included.
- **Write it generically**: "a worker node", `<host>`, a documentation address (RFC 5737),
  `~/…`. Keep the technical fact, drop the identity.
- **A value the code really needs** (an endpoint, a subnet) belongs in a variable, a values
  file the operator owns, or a secret — not a literal.
- **Scan before committing and before publishing**: the diff, the OpenSpec change folder
  and the PR text. `tests/test_agentic_config.py` scans the agent configuration; the
  security reviewer reports a hit as HIGH.
- **Already published?** Stop and tell the user what is exposed and where. Never rewrite
  public history on your own.

## Running in opencode or Antigravity

The skills and subagent definitions were written with Claude Code's tool names. In another
harness, use the equivalent:

| Claude Code | opencode | Antigravity |
|---|---|---|
| `Skill` tool, `/<skill-name>` | the `skill` tool with that name | the skill with that name |
| `Agent` / `Task` tool, `subagent_type: X` | the `subagent` tool with agent `X` | `invoke_subagent` with agent `X` |
| `AskUserQuestion` | the `question` tool | `ask_question` |
| `EnterPlanMode` / `ExitPlanMode` | present the plan and wait for approval; the confirmed proposal is that approval | same |
| `TodoWrite` | keep the step list in your replies | same |
| `Read`, `Edit`, `Write` | `read`, `edit`, `write` | `read_file`, `edit_file`, `write_file` |
| `Bash`, `Glob`, `Grep` | `shell`, `glob`, `grep` | `run_command` (search with `rg`, `grep`, `find`) |
| `WebFetch` | `webfetch` | `search_web` |
| `SendMessage` to a lead | report in your final answer | report in your final answer |

Subagent names are the same in the three harnesses. The permission rules and the Stop hook
in `.claude/settings.json` apply to Claude Code only. See `docs/agentic-workflow.md` for
the layout and the tools to install.
