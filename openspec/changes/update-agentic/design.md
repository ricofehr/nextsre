# Design

## Context

See proposal.md for motivation. The repository already carries what `openspec init` generates for three harnesses: `.claude/{commands,skills}`, `.opencode/{commands,skills}`, `.agents/{workflows,skills}`. Everything else the chain needs is user-level today.

Project-level loading was probed in a scratch repository against opencode 2.4 and Antigravity 1.5:

| | Rules | Skills | Subagents |
|---|---|---|---|
| Claude Code | `CLAUDE.md` (with `@` imports) | `.claude/skills/` | `.claude/agents/` |
| opencode | root `AGENTS.md` | `.opencode/skills/` | `.opencode/agents/`; `.claude/agents/` is not read |
| Antigravity | root `AGENTS.md`; `.agents/rules/` is not read | `.agents/skills/` only | `.agents/agents/`, own frontmatter |

Neither opencode nor Antigravity reads `CLAUDE.md`. The repository is public.

## Goals / Non-Goals

**Goals:**

- A clone plus the documented CLI prerequisites runs the whole chain in any of the three harnesses.
- One copy of each rule and each skill; the unavoidable per-harness agent files are kept in step by a test.
- Nothing private enters the repository, and a test keeps it so.

**Non-Goals:**

- Parallel-MR tooling (worktree cockpit, stacked bases, port slots).
- Project-level hooks and permission rules for opencode and Antigravity.
- A mechanism to synchronise the copies with any user-level configuration.
- Vendoring the OpenSpec CLI or the linters.

## Decisions

### D1 — `AGENTS.md` is the only rules file; `CLAUDE.md` imports it

`AGENTS.md` is the one file all three harnesses can reach: opencode and Antigravity read it natively, Claude Code through `@AGENTS.md`. The current `CLAUDE.md` content moves into it unchanged, followed by the workflow and rule sections and the tool-mapping table.

*Alternative:* `.claude/rules/*.md` plus a separate `AGENTS.md`. Rejected: two rule sets to keep equal, and Antigravity ignores rule folders.

### D2 — Skills live once in `.agents/skills/`, linked into `.claude/skills/`

Revised during implementation. `openspec update` with CLI 2.x no longer writes three copies and no longer writes command files: it keeps one copy of each `openspec-*` skill in `.agents/skills/`, links it from `.claude/skills/`, and writes nothing under `.opencode/` because opencode reads `.agents/skills` (and `.claude/skills`) itself. The `/opsx:<name>` commands are gone; the steps are the skills `openspec-explore`, `openspec-propose`, `openspec-apply-change`, `openspec-verify-change`, `openspec-update-change`, `openspec-archive-change`.

The three chain skills follow the same convention: the real folder is `.agents/skills/<name>`, and `.claude/skills/<name>` is a symlink to `../../.agents/skills/<name>`. One convention for every skill in the repository; rules, skills and the guard test refer to the OpenSpec steps by skill name.

*Alternative:* keep the chain skills under `.claude/skills/` with links from the other folders, as first proposed. Rejected: two opposite link directions in the same folder. *Alternative:* revert `openspec update` and keep the 1.x copies and commands. Rejected: the router skill was asked for, and the installed CLI regenerates this layout on any later update.

The cost of symlinks is a checkout that must support them; documented.

### D3 — Agents are written per harness, bodies kept equal by test

Frontmatter differs too much to share a file: Claude Code (`tools`, `model`, `effort`, `maxTurns`, `color`; no `permissionMode` and no `isolation`, which are not safe defaults for a configuration any clone loads), opencode (`description`, `mode: subagent`, tool permissions), Antigravity (`tools` list of native tool names, `subagent: true`, `mainAgent: false`, `model: inherit`). The body is the same text. Fifteen files are written by hand; the guard test compares bodies.

*Alternative:* a generator script rendering the two derived formats. Rejected for now: five agents do not justify a tool to maintain, and the test already catches drift.

opencode's edit denial is the V2 `permissions` list (`action: edit`, `resource: "*"`, `effect: deny`), confirmed with `opencode debug agents`, which prints the resolved permissions.

Agent bodies are harness-neutral: they refer to `AGENTS.md`, not to `CLAUDE.md`, and to "the lead" generically.

### D4 — Diff base is the default branch, resolved inline

Skills and reviewers use:

```
BASE="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/main)"
git diff "$(git merge-base HEAD "$BASE")"...HEAD
```

No helper script is vendored. `new-task` creates a branch from that base in the current checkout and halts on a dirty tree; its worktree cases, the cross-branch collision loop that depended on recorded bases, and the port-slot guidance are dropped. The collision check is kept in a simpler form that compares each local branch with the default branch.

`AGENTS.md` states that a user-level configuration may layer worktree tooling on top. Where user-level skills of the same name exist, Claude Code prefers them, so such a user keeps stacked-MR behaviour.

*Alternative:* vendor the base resolver. Rejected: it exists to serve the parallel-MR tooling that stays out.

### D5 — Scrub rules applied to every copied file

- Paths under the user-level directory become repo-relative or disappear.
- The security reviewer's private-data check is rewritten by pattern (RFC 1918 ranges, home paths, token prefixes, machine-specific names) with no host list, no inventory lookup and no repository exemption.
- Ticketing and documentation-service clauses are removed, including the commented-out blocks.
- The commit template drops the hard-coded co-author line and the ticket prefix.
- The archive fallback in `push-pr` is removed: the repository has the `openspec-archive` workflow, so the skill only states that the archive lands after merge.
- Stack sentences about Terraform and Ansible are removed from rules and reviewers; linter mapping keeps Python and shell.

### D6 — Claude Code settings: permissions and one soft hook

`.claude/settings.json` allows only commands that can neither write a file nor run a program through an option: exact `git status` / `git branch --show-current` / `git symbolic-ref` forms, `git rev-parse`, `rev-list`, `merge-base`, `ls-files`, `gh` reads, `shellcheck` and `openspec` reads. Prefix rules for `git diff` / `log` / `show` (`--output`), `git fetch` (`--upload-pack`), `flake8` (`--output-file`), `pytest`, `black`, `git add` and `git commit` are deliberately absent: a contributor is prompted, or allows them in their own local settings. Deny rules cover plain force-push and `git branch -D`; push, PR creation and merge ask. The Stop hook is `"$CLAUDE_PROJECT_DIR"/.claude/hooks/stop-lint-reminder.sh`, which only warns and always exits 0. No model, UI, telemetry or experimental-feature setting is included; those are personal.

### D7 — Guard test

`tests/test_agentic_config.py`, standard library only, parametrised over the agent files (the three harness folders walked from the repository root without following links, generated `openspec-*` content included for the path and privacy scans):

- no `~/.claude` / `$HOME/.claude`;
- no RFC 1918 address, `/Users/<name>` or `/home/<name>` path, or token prefix (`sk-ant`, `ghp_`, `github_pat_`);
- `CLAUDE.md` is an import of `AGENTS.md`; `AGENTS.md` names the chain skills;
- each chain skill and OpenSpec step skill is a single copy in `.agents/skills/`, linked relatively from `.claude/skills/`;
- agent bodies equal across harnesses; reviewer frontmatter grants no edit or write tool;
- each hook command in `.claude/settings.json` resolves to an executable file in the repository;
- the allow list holds no rule that can write or execute, no Claude Code agent sets `permissionMode`, local agent files are ignored;
- every command block of a chain skill that uses `BASE` assigns it, and `push-pr` refuses the default branch.

The file list comes from `git ls-files --cached --others --exclude-standard`, so ignored local files are skipped and a symlink is scanned as its target text.

The test file is outside the scanned set, so its own patterns need no disguise.

## Risks / Trade-offs

- [The copies drift from the maintainer's user-level versions] → Accepted. The document says so; the guard test protects the properties that matter, not equality with an outside source.
- [User-level skills shadow the repository ones on a configured machine, so the repository copies get less day-to-day exercise] → The guard test covers structure; the document tells contributors how to check which copy is active.
- [`openspec update` rewrites generated files with a newer CLI than the archive workflow pins] → Compare the generated diff before committing; the archive workflow only runs `archive`, and its pin is updated in the same change if the formats require it.
- [Symlinks are checked out as plain files on a Windows git without symlink support] → Documented limit; WSL, macOS and Linux are fine. The guard test fails clearly there.
- [opencode or Antigravity change their project-folder conventions] → The layout was probed against the current releases; versions are recorded in the document.
- [A privacy pattern false-positive in generated OpenSpec text] → The scan uses anchored patterns (address ranges, not bare numbers); adjust the pattern, never the allowlist of files.

## Migration Plan

Additive; no runtime impact. Rollback is reverting the commit. On a machine with a user-level configuration nothing changes in practice, apart from the lint reminder appearing twice.
