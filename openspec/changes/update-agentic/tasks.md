# Tasks

## 1. Guard test first

- [x] 1.1 Add `tests/test_agentic_config.py` with the checks of design D7 (user-level paths, private patterns, `CLAUDE.md` import, chain skills named in `AGENTS.md`, mirrored skill links, agent body equality, reviewer tools, hook paths); verify `pytest tests/test_agentic_config.py` runs and fails only on the not-yet-created files

## 2. Rules

- [x] 2.1 Create `AGENTS.md`: move the current `CLAUDE.md` content, then add workflow phases, auto-run chain, halt table, development rules, coding style, linter mapping (Python, shell), push discipline, generic private-data rule, tool-mapping table for opencode and Antigravity, and the note on user-level worktree tooling; verify the rules tests pass
- [x] 2.2 Reduce `CLAUDE.md` to the `@AGENTS.md` import; verify the import test passes

## 3. Skills

- [x] 3.1 Add `.agents/skills/{new-task,post-impl-check,push-pr}/SKILL.md`, rewritten per design D4 and D5 (default-branch base, no helper script, no ticketing, no archive fallback, references to `AGENTS.md`); verify the path and privacy scans pass on them
- [x] 3.2 Create the relative symlinks in `.claude/skills/` for the three skills; verify the link tests pass and `git ls-files -s` shows mode `120000`
- [x] 3.3 Run `openspec update`, review the generated diff, refer to the OpenSpec steps by skill name in rules, skills and test, and align the OpenSpec version pin in `.github/workflows/openspec-archive.yml` only if the generated formats require it; verify `.claude/skills/openspec/SKILL.md` resolves and `openspec validate update-agentic --strict` passes

## 4. Subagents

- [x] 4.1 Add the five agents to `.claude/agents/` with scrubbed, harness-neutral bodies (security reviewer per design D5); verify the scans pass
- [x] 4.2 Add the five agents to `.opencode/agents/` with opencode frontmatter; verify with `opencode debug agents` from the repository that the five are listed and the reviewers have edit denied
- [x] 4.3 Add the five agents to `.agents/agents/` with Antigravity frontmatter; verify the body-equality and reviewer-tools tests pass, and that an Antigravity print-mode prompt lists the five subagents

## 5. Claude Code settings and hook

- [x] 5.1 Add `.claude/hooks/stop-lint-reminder.sh` (executable) and `.claude/settings.json` (permissions, Stop hook); verify `shellcheck` is clean, the JSON parses, and the hook-path test passes

## 6. Documentation

- [x] 6.1 Write `docs/agentic-workflow.md` (layout per harness, prerequisites, how to check which skill copy is active, limits, probed harness versions) and link it from `README.md`; verify the privacy scan covers it and passes

## 7. Integration

- [x] 7.1 Run `black`, `isort`, `flake8` on the new test and the full `pytest` suite; verify all green
- [x] 7.2 Grep the branch diff and this change folder for personal host names, private subnets, home paths and key prefixes; verify no hit

## Workflow follow-up

- After merge, the `openspec-archive` workflow archives this change and creates `openspec/specs/agentic-workflow/`.
