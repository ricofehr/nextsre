# Design

## Context

The repository was given its agent configuration by `update-agentic` before the shared baseline existed. A comparison with a baseline render (languages: Python, shell) shows the repository is already at or above the baseline in most places: a single rules file (`AGENTS.md`, imported by `CLAUDE.md`) with the tool mapping for opencode and Antigravity, richer chain skills (default-branch refusal, `--force-if-includes`, staleness checks on uncommitted files), harness-neutral agent bodies, a JSON `systemMessage` Stop hook, and an offline guard test (`tests/test_agentic_config.py`) that pins several deliberate restrictions (no `permissionMode` on subagents, no pre-approved command that can write or execute).

The gaps are: no Dependabot, no CI job running the linters, no stacked-branch base, and the Antigravity agent layout.

Manifests in the repository: `pyproject.toml` (PEP 621, exact pins), `Dockerfile` (`FROM python:3.12-slim`), `docker-compose.yml` (only `build:` entries, no `image:`), two workflows with SHA-pinned actions. Shell: `.claude/hooks/stop-lint-reminder.sh` (and the new `base-ref`).

## Goals / Non-Goals

**Goals:**
- Dependabot for `pip`, `docker`, `github-actions`; a `lint` job for Python and shell.
- Stacked-branch support through an in-repository `base-ref`.
- Antigravity agents in the baseline layout, all three formats rendered from the Claude Code source.
- Keep every repository-specific rule, skill step and restriction.

**Non-Goals:**
- Replacing the repository's richer skills and agent bodies with the leaner baseline text.
- A test job in CI (the brief scopes CI to lint gaps); the `image` workflow is untouched.
- Branch protection / rulesets (done by the maintainer after merge).

## Decisions

1. **Merge, don't replace.** The repository's skills and agent bodies stay the base; only the baseline's additions are ported: `base-ref` scope, `branch.<name>.mrbase` recording and the optional `mr new` note in `new-task`, the "`lint` job is the reference" line in `post-impl-check`, the explicit privacy grep and the `OPENSPEC_ARCHIVE_TOKEN` pointer in `push-pr`, and "email addresses beyond the git author identity" in the security reviewer. Baseline body text that is Claude Code specific (`SendMessage`, `Makefile` targets) or that names `CLAUDE.md` as the rules file is not ported: here `AGENTS.md` is the rules file.
2. **Subagent frontmatter keeps the repository's restrictions.** The baseline `python-ic` sets `permissionMode: acceptEdits` and `isolation: worktree`; the repository forbids an agent raising its own permission mode, so neither is adopted.
3. **Settings merge, minus write/execute rules.** Added: the exact command `Bash(gh repo view --json visibility -q .visibility)` (the security reviewer reads the visibility; a `gh repo view:*` prefix would also allow `--web` and requests to any host), the baseline deny forms `Bash(git push --force *)` / `Bash(git push -f *)`. Not added: `Bash(.claude/scripts/base-ref:*)` — the script runs an optional `mr-base` from `PATH` and is itself editable by the branch, so it would pre-approve running code; it prompts instead. Nor the language allow rules `black`, `isort`, `flake8`, `pytest`, `uv run pytest`, `shfmt` (they write files or run code — forbidden by the existing spec), and the Terraform denies (no Terraform here).
4. **`base-ref` replaces the default-branch-only scope.** The baseline script is copied verbatim: it asks the `mr-base` helper only if it is on `PATH`, then `branch.<name>.mrbase`, then `origin/HEAD`, then `main` — so a clone with plain `git` behaves exactly as before. `push-pr`'s default-branch refusal keeps resolving the *default* branch from `origin/HEAD` (refusing the base of a stacked branch would be wrong). This reverses `update-agentic`'s "stacked bases stay user-level" decision, as agreed for the shared baseline.
5. **Agent rendering.** All three formats are rendered from `.claude/agents/<name>.md`: Antigravity with the baseline's renderer (`render_agent` from the shared bridge), opencode in the 2.x format the repository already uses (`steps` from `maxTurns`, `permissions:` list with an `edit` deny for the reviewers). The baseline's `opencode_agent` writes the 1.x `permission: {edit: deny}` map, which opencode 2.x does not read, so it is not used here.
6. **Rules and compat docs.** `AGENTS.md` already is the single rules file that opencode and Antigravity read, and it carries the tool mapping, so the baseline's `.agents/rules/project.md` and `docs/agents/{opencode,antigravity}-compat.md` are not added: they would duplicate it. `AGENTS.md` gains "Diff base" and "Specialist agents" sections, and the style section names the `lint` job.
7. **Dependabot scope.** One entry per ecosystem on `/`: `pip` (`pyproject.toml`), `docker` (`Dockerfile`), `github-actions` (`.github/workflows/`). Excluded: `docker-compose` — `docker-compose.yml` has no `image:` reference, only builds of the `Dockerfile`, so there is nothing to bump. No vendored, generated or fixture directories exist. Each entry has one group `<eco>-minor-patch` (`patterns: ["*"]`, `update-types: [minor, patch]`). The exact pins in `pyproject.toml` are intentional; Dependabot rewrites them in place and the `image` workflow's build + smoke test checks each bump.
8. **Lint job.** `lint.yml` follows the baseline generator (no `paths:` filter, `contents: read`, 15-minute timeout, checkout pinned like `openspec-archive.yml`), but the Python step uses the repository's configuration instead of the baseline's command-line flags: `black --check .`, `isort --check-only .` (profile and length from `pyproject.toml`) and `flake8 .` (`.flake8`: length 100). Python 3.12, the runtime version. Tool pins follow the baseline (`black==26.12.0`, `isort==9.0.2`, `flake8==7.5.0`); the current tree passes with them.
9. **Guard test.** `tests/test_agentic_config.py` reads Antigravity agents from `<name>/agent.md`, asserts the flat layout is gone, checks the skills and reviewers use `base-ref`, runs `base-ref` in a scratch repository for the fallback and recorded-base cases, and checks Dependabot ecosystems/grouping and the lint job (linters, trigger, SHA pins).

## Risks / Trade-offs

- [The Antigravity layout cannot be probed here: `agy agents` prints nothing outside a session] → follow the baseline layout, the one every new repository gets; the guard test only covers this repository's side.
- [`base-ref` asks a `mr-base` on `PATH` first] → it falls back silently on any failure or empty answer; with no helper the result equals the previous behaviour.
- [Dependabot `docker` may propose a newer Python minor in the base image (`3.12-slim` → `3.13-slim`)] → it lands in the grouped PR and the `image` workflow builds and smoke-tests it before merge.
- [Pinned linter versions drift from `.[dev]`'s floors] → Dependabot does not see pins inside a `run:` step; bump them by hand with the dev extras.
