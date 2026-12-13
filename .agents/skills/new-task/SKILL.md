---
name: new-task
description: Use when the user describes a new development task (phrases like "add", "implement", "build", "fix bug", "new feature", "let's work on", "create"), or invokes /new-task. Creates a local git branch and drives the OpenSpec flow: /openspec-explore, then /openspec-propose, then /openspec-apply-change once the proposal is confirmed. Do NOT use for code review, research questions, simple Q&A, or configuration changes.
---

# /new-task — kick off a development task

This skill is the entry point for new development work. It enforces:

1. Every task has a local branch, named from the request.
2. The requirements are explored with the user and written up as an **OpenSpec change** (proposal, specs, design, tasks) that the user confirms **before** any code is written.
3. After the proposal is confirmed, the agent implements straight through — **no further approval prompts** unless the scope materially changes or you hit a fork only the user can resolve.

The workflow and its halt conditions are described in `AGENTS.md` ("Development Workflow").

## Step 1 — Create the local branch

Resolve the branch's base (`.claude/scripts/base-ref`: a recorded parent branch, else the default branch), then look at where you are:

```
BASE="$(.claude/scripts/base-ref)"
git status --porcelain
git branch --show-current
git rev-list --count "$BASE..HEAD"
```

- **Uncommitted changes** — halt and create nothing. Report the dirty tree; the user decides what to do with the work in progress.
- **Already on a task branch with 0 commits on top of `$BASE`** — this branch was made for this task. Keep it and say so in one line.
- **On a branch that already has commits** — another task lives here. Halt and ask the user whether to continue it or start from the default branch.
- **On the default branch, clean** — create the branch:
  1. Name it `<type>/<kebab-summary>`, where `<type>` is `feat`, `fix` or `chore` and the summary is at most 5 words (e.g. `feat/add-redis-cache`). If the user names a ticket, prefix with it.
  2. Create it and record its base, so later diffs and the PR target follow it (a stacked branch records its parent instead):

     ```
     BASE="$(.claude/scripts/base-ref --name)"
     git fetch origin && git checkout --no-track -b <branch> "origin/$BASE"
     git config "branch.<branch>.mrbase" "$BASE"
     ```

     `--no-track` keeps `@{u}` for the pushed branch. If the `mr` helper is installed, `mr new <branch>` does the same in a separate worktree so several tasks can run in parallel; it is optional.
  3. Confirm in one line: "Branch `<branch>` created from `$BASE`."

## Step 2 — Check the OpenSpec setup

`openspec/` exists in this repository, and the `openspec-*` skills are in `.agents/skills/` (linked into `.claude/skills/`). Never run `openspec init` over it.

If `openspec --version` fails, halt: the CLI is a prerequisite (see `docs/agentic-workflow.md`).

The OpenSpec steps below are skills with the same names in every harness; invoke them by name.

## Step 3 — Explore until the requirements are agreed *(gate 1)*

Run `/openspec-explore` with the request. Investigate the codebase, compare options, and converge with the user on the requirements. Ask what only the user can answer; do not write code or change artifacts yet.

Gate 1 is passed when the user agrees on the requirements. If they abandon the task, halt.

## Step 4 — Propose the change *(gate 2 — replaces plan mode)*

1. **Collision check, before proposing.** Other local branches may carry OpenSpec changes that are not merged yet. List the changes each branch adds on top of the default branch, read-only (no checkout, no fetch):

   ```
   BASE="$(.claude/scripts/base-ref)"
   git for-each-ref --format='%(refname:short)' refs/heads | while IFS= read -r b; do
     [ "$b" = "$(git branch --show-current)" ] && continue
     git diff --name-only "$(git merge-base "$b" "$BASE")" "$b" -- ':/openspec/changes/' |
       sed -n 's|^openspec/changes/\([^/]*\)/specs/\(.*\)/spec.md$|\1 \2|p' |
       while IFS= read -r hit; do printf '%s %s\n' "$b" "$hit"; done
   done
   ```

   The branch name never enters the `sed` program: it is only printed. Shell state does not carry from one command block to the next, so each block sets `BASE` itself.

   Each line is `<branch> <change> <capability>`. If a capability this change will add or modify is already in the list, **stop** and ask the user: build on that branch, or wait for it to merge. Do not propose until the user answers. No overlap → continue silently.
2. Run `/openspec-propose` with the agreed requirements. Name the change after the branch summary (branch `feat/add-redis-cache` → change `add-redis-cache`). The proposal's **Impact** section names the branch (`Branch: <branch>`).
3. The artifacts must name the files to touch, the patterns to follow, and how to verify the result.
4. Show the user the proposal and the tasks, and ask them to confirm. **Do not enter plan mode** — the confirmed proposal is the approval.

If the user asks for changes, revise with `/openspec-update-change` and ask again. If they reject or abandon it, halt.

## Step 5 — Apply (after the proposal is confirmed)

Run `/openspec-apply-change` and implement the tasks:

- Write the code straight through. Do **not** ask "should I proceed?", "is this approach okay?", or "want me to continue?" — the proposal already answered those.
- Pause only if:
  - You hit an architectural fork that the proposal didn't anticipate (revise it with `/openspec-update-change`, then ask).
  - The user inserts a question or correction.
  - You need credentials, external access, or an action that requires their judgment.

## Step 6 — Verify, then chain into `/post-impl-check`

When every task is done, run `/openspec-verify-change`, then — without asking — **invoke `/post-impl-check`**.

- **CRITICAL** issues: fix them and re-run `/openspec-verify-change`, at most **2** times. Still CRITICAL after that → halt.
- **WARNING** / **SUGGESTION** issues: do not fix them here; pass them in the reviewers' prompts in `/post-impl-check`.

Halt the chain instead — report and wait — if:

- Step 1 found a dirty tree or an occupied branch, or could not create the branch.
- Step 2 found no OpenSpec CLI.
- Step 4's collision check found an overlapping capability and the user chose to wait.
- The user abandoned the requirements in Step 3, or rejected the proposal in Step 4.
- Implementation stopped on a fork only the user can resolve.
- `/openspec-verify-change` still reports a CRITICAL issue after 2 attempts.
- The user opted out for this run ("just implement it", "don't push", "no chain").

## Anti-patterns

- Don't skip explore or propose for "small" tasks — the gates are cheap and catch surprises.
- Don't add plan mode on top of the proposal — one approval, not two.
- Don't `openspec init` over the existing `openspec/`.
- Don't ask for permission to run `/openspec-verify-change` or `/post-impl-check` — the confirmed proposal already authorized the rest of the chain.
- Don't chain onward from a failed step to "see if the next one passes anyway" — a halt is a stop.
