# Proposal

## Why

The development workflow of this repository (task intake, OpenSpec gates, the lint / test / dual-review gate, the push) is driven by rules, skills, agents and scripts that live in the maintainer's user-level agent configuration (`~/.claude`). A fresh clone only carries the generated OpenSpec skills, so nobody else, and no clean machine, can run the same chain. The repository should carry everything its own workflow needs.

## What Changes

- Add a root `AGENTS.md` as the single rules file: the project guidance now in `CLAUDE.md`, plus the workflow phases, the auto-run chain and its halt conditions, the development rules, coding style, linter mapping (Python and shell), push discipline, a generic no-private-data rule, and a table mapping Claude Code tool names to their opencode and Antigravity equivalents. `CLAUDE.md` becomes an import of `AGENTS.md`.
- Add the chain skills `new-task`, `post-impl-check` and `push-pr` to `.agents/skills/` (read by opencode and Antigravity), exposed to Claude Code through relative symlinks in `.claude/skills/`.
- Add the subagents `quality-reviewer`, `security-reviewer`, `python-ic`, `shell-ic` and `project-lead` for the three harnesses (`.claude/agents/`, `.opencode/agents/`, `.agents/agents/`): per-harness frontmatter, identical bodies.
- Regenerate the OpenSpec skills with `openspec update` (CLI 2.x), which adds the `openspec` router skill, moves the skills to a single copy in `.agents/skills/`, and removes the `/opsx:<name>` command files: the steps are invoked by skill name (`openspec-explore`, `openspec-propose`, …).
- Add `.claude/settings.json` (a narrow allow list of read-only commands, deny and ask rules for pushes, a Stop hook) and `.claude/hooks/stop-lint-reminder.sh`; ignore `.claude/settings.local.json` and `.claude/worktrees/`.
- Add an offline guard test, `tests/test_agentic_config.py`, and a contributor document, `docs/agentic-workflow.md`, linked from the README.
- The copied skills and reviewers diff against the default branch. Parallel-MR tooling (worktree cockpit, recorded stacked bases) is **not** brought in; it stays a user-level concern.
- Everything is rewritten on the way in so that it references no user-level path and contains no private data.

Not included: skills and agents that do not serve this repository's stack or its chain.

## Capabilities

### New Capabilities

- `agentic-workflow`: the repository-contained agent configuration (rules, skills, subagents, settings) that lets Claude Code, opencode and Antigravity run the development chain from a clone alone, and the guarantees that keep it self-contained and free of private data.

### Modified Capabilities

None. No product behaviour changes.

## Impact

- Branch: `update-agentic`.
- New or changed files: `AGENTS.md`, `CLAUDE.md`, `.claude/{skills,agents,hooks,settings.json}`, `.opencode/agents`, `.agents/{skills,agents}`, `tests/test_agentic_config.py`, `docs/agentic-workflow.md`, `README.md`. Removed: `.claude/commands/`, `.opencode/commands/`, `.opencode/skills/`, `.agents/workflows/` (superseded by the skills).
- No runtime code, container image, or dependency changes. The test suite gains one offline module.
- Prerequisites that remain outside the repository: the OpenSpec CLI with a profile that includes `verify`, the `gh` CLI, `black` / `isort` / `flake8`, `shellcheck`.
- On a machine whose user-level configuration defines skills of the same name, Claude Code keeps using the user-level ones; the repository copies serve clones without such a configuration.
- The repository is public: every added file is checked for private addresses, home paths and credentials before commit.
