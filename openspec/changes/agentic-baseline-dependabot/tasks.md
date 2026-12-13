# Tasks

## 1. Repository automation

- [x] 1.1 Add `.github/dependabot.yml` with weekly `github-actions`, `pip` and `docker` entries on `/`, each grouping minor + patch updates (`<eco>-minor-patch`); verify with `actionlint`-free YAML parse and the guard test (task 4.1)
- [x] 1.2 Add `.github/workflows/lint.yml` with a `lint` job (SHA-pinned checkout and setup-python, Python 3.12, `black --check .`, `isort --check-only .`, `flake8 .`, `shellcheck` on tracked `*.sh`/`*.bash`), no `paths:` filter; verify with `actionlint` and by running the same commands locally (all clean)

## 2. Diff base and chain skills

- [x] 2.1 Add `.claude/scripts/base-ref` (baseline copy, executable); verify it prints `origin/main` here and `--name` prints `main`
- [x] 2.2 Point the scope commands of `new-task`, `post-impl-check`, `push-pr` and both reviewers at `.claude/scripts/base-ref`; keep `push-pr`'s default-branch refusal on `origin/HEAD`; verify with `grep` (no `refs/remotes/origin/HEAD` left except the refusal) and the guard test
- [x] 2.3 Port the baseline additions: `new-task` records `branch.<name>.mrbase` and mentions the optional `mr new`; `post-impl-check` names the `lint` job as the reference; `push-pr` gets an explicit privacy grep step and the `OPENSPEC_ARCHIVE_TOKEN` pointer; security reviewer lists e-mail addresses beyond the git author identity; verify by reading the diff

## 3. Agents, settings, ignore rules, docs

- [x] 3.1 Re-render the opencode and Antigravity agents from `.claude/agents/*.md` (Antigravity with the shared bridge's `render_agent` into `.agents/agents/<name>/agent.md`, opencode in the repository's 2.x format), removing the flat `.agents/agents/*.md`; verify bodies identical with the guard test
- [x] 3.2 Merge `.claude/settings.json`: allow the exact `gh repo view --json visibility -q .visibility` (no `base-ref` rule: it can run code), deny `git push --force *` / `git push -f *`; verify JSON parses and the guard test's allow-list checks pass
- [x] 3.3 Merge `.gitignore` with the baseline lines (editor/OS, `.claude/agent-memory/`, `.env.*` + `!.env.example`, Python outputs), dropping nothing; verify `git check-ignore .env.example` reports nothing and `git status` shows no newly ignored tracked file
- [x] 3.4 Update `AGENTS.md` (Diff base, Specialist agents, `lint` job as contract), `docs/agentic-workflow.md` (layout, base-ref, CI, Dependabot, archive token) and the README development section; verify by reading and the guard test's doc checks

## 4. Guard test and checks

- [x] 4.1 Update `tests/test_agentic_config.py`: Antigravity agents at `<name>/agent.md` and no flat files, `base-ref` scope, `base-ref` behaviour in a scratch repository (fallback and recorded base), Dependabot ecosystems + grouping + manifest coverage, lint job linters/trigger/SHA pins; verify `pytest` passes in full
- [x] 4.2 Run `openspec validate agentic-baseline-dependabot --strict` and the privacy scan on the diff and change folder; verify both clean
