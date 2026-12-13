# Proposal

## Why

The repository already carries its own agent configuration (change `update-agentic`), but it predates the shared baseline that new repositories now get, and it has two gaps that baseline closes: nothing keeps the dependencies current, and no CI job runs the linters that the push gate relies on. Bringing it to the baseline also gives the chain stacked-branch support and the Antigravity agent layout the baseline uses.

## What Changes

- **Dependabot**: add `.github/dependabot.yml` covering every ecosystem that has a manifest here — `pip` (`pyproject.toml`), `docker` (`Dockerfile`) and `github-actions` — weekly, with minor and patch updates grouped per ecosystem and majors left as separate PRs.
- **Lint CI**: add a `lint` workflow whose `lint` job runs `black --check`, `isort --check-only` and `flake8` with the repository's own configuration, and `shellcheck` on the tracked shell scripts. Every action is pinned to a full commit SHA. The existing `image` and `openspec-archive` workflows are kept unchanged.
- **Diff base**: add `.claude/scripts/base-ref`, which prints the branch's base — a recorded parent branch for a stacked branch, else the remote default branch — using `git` alone when no helper is installed. The chain skills and the reviewers compute their scope and the PR target with it; `push-pr` still refuses to run on the default branch. This reverses the earlier "stacked bases stay user-level" decision: the script is inside the repository and needs nothing from the user's home.
- **Antigravity agents** move from `.agents/agents/<name>.md` to `.agents/agents/<name>/agent.md`, rendered with the baseline's renderer; bodies stay identical across the three harnesses.
- **Chain skills** gain the baseline's additions: recorded base on branch creation (`new-task`), the `lint` job named as the reference (`post-impl-check`), an explicit privacy scan and the archive-token pointer (`push-pr`).
- **Rules** (`AGENTS.md`): a "Diff base" section and a "Specialist agents" section; the coding-style section names the `lint` job as the contract.
- **Settings**: allow the exact visibility query `gh repo view --json visibility -q .visibility`; add the baseline's force-push deny forms. `base-ref` is not pre-approved: it can run a helper from `PATH`. Formatter and test-runner allow rules stay out (the repository forbids pre-approving commands that write or execute).
- **`.gitignore`**: add the baseline lines (editor/OS files, `.claude/agent-memory/`, `.env.*` with `.env.example` kept, Python build outputs).
- **Docs**: `docs/agentic-workflow.md` and the README describe the new layout, CI and Dependabot.
- **Guard test** follows the new agent layout and diff base, and checks Dependabot coverage and the lint job.

## Capabilities

### New Capabilities

- `repository-automation`: automated upkeep of the repository by GitHub — dependency update PRs for every manifest ecosystem and a lint check on every pull request.

### Modified Capabilities

- `agentic-workflow`: review scope follows the branch's recorded base instead of always the default branch; Antigravity subagents live in one folder per agent.

## Impact

- Branch: `chore/agentic-baseline-dependabot`.
- New files: `.github/dependabot.yml`, `.github/workflows/lint.yml`, `.claude/scripts/base-ref`. Moved: `.agents/agents/*.md` → `.agents/agents/*/agent.md`. Changed: `AGENTS.md`, `.agents/skills/{new-task,post-impl-check,push-pr}/SKILL.md`, the agents of the three harnesses, `.claude/settings.json`, `.gitignore`, `docs/agentic-workflow.md`, `README.md`, `tests/test_agentic_config.py`.
- No runtime code, container image or dependency change. Dependabot starts opening PRs once merged; the `lint` check can then be made required.
