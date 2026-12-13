---
name: post-impl-check
description: Run linters, tests, a rules check, and two parallel review subagents (quality + security) on the current diff, applying auto-fixes and iterating until clean (max 5 attempts per phase), then chain into /push-pr if every phase passed. Use when the user says implementation is "done", "ready", "ready to push", "let's review", invokes /post-impl-check, or automatically once /openspec-verify-change finishes (the chain started by /new-task). Do NOT use during active implementation — wait until the user signals they're done with code changes.
---

# /post-impl-check — verify before push

This skill gates the path from "code written" to "ready to push". It's idempotent — safe to re-run.

## Step 1 — Detect scope

```
BASE="$(.claude/scripts/base-ref)"
git diff --name-only "$(git merge-base HEAD "$BASE")"...HEAD
```

`$BASE` is the branch's base, printed by `.claude/scripts/base-ref`: the parent branch of a stacked branch, else the default branch. Also include unstaged + staged-but-uncommitted files via `git status --porcelain`. Bucket by extension:

| Bucket | Extensions |
|---|---|
| Python | `.py` |
| Shell | `.sh`, `.bash`, and extensionless scripts with a shell shebang |
| YAML | `.yml`/`.yaml` (run `yamllint` only if the project configures it) |
| OpenSpec | this branch adds or edits a change under `openspec/changes/<name>/` (see below) |

**This branch's OpenSpec changes** — only those it adds or edits, committed or not. Merged changes stay unarchived on the default branch until the archive workflow lands, so "exists under `openspec/changes/`" is not enough:

```
BASE="$(.claude/scripts/base-ref)"
{ git diff --name-only "$(git merge-base HEAD "$BASE")" -- ':/openspec/changes/'
  git ls-files --others --exclude-standard --full-name -- ':/openspec/changes/'; } |
  sed -n 's|^openspec/changes/\([^/]*\)/.*|\1|p' | grep -vx archive | sort -u
```

Every mention of "the branch's change" below means this list.

## Step 2 — Lint per bucket

Run from the **repository root** so the root linter configuration is picked up. The `lint` job in `.github/workflows/lint.yml` is the reference: what it runs must pass locally, so run what it runs.

| Bucket | Commands |
|---|---|
| Python | `black <files>` → `isort <files>` → `flake8 <files>` |
| Shell | `shellcheck <files>` |
| OpenSpec | `openspec validate <change> --strict` |

`black` and `isort` fix in place. `flake8`, `shellcheck` and `openspec validate` only report.

## Step 3 — Iterate fix-loop (cap = 5)

After the first lint pass, if `flake8` / `shellcheck` / `openspec validate` still report issues:

1. Read the report and edit the offending lines to fix the underlying issue.
2. Re-run the affected linter(s).
3. Repeat. **Hard cap at 5 iterations per bucket.**
4. If still failing after 5 iterations, stop and report the unresolved findings to the user. **Do not push.**

When fixing, follow the development rules in `AGENTS.md`: Clean Code (small functions, meaningful names), KISS (no clever workarounds), no `# noqa` unless the rule is genuinely wrong for the file.

## Step 4 — Run tests

```
pytest
```

The suite is offline: no LLM, no cluster. Run only the smallest scope that exercises the diff when it is discoverable (`pytest tests/test_<area>.py`), else the full suite; always run the full suite once before leaving this step. On failure: same iterate-and-fix loop, capped at 5 attempts. If still failing, report and stop.

Tests must never stop or remove containers, networks or volumes they did not start.

## Step 5 — Rules pass (inline, no subagent)

Re-read the diff against the development rules in `AGENTS.md`. Produce a short checklist:

- Clean Architecture: any inward-pointing dependency? domain importing infrastructure?
- SOLID: any function doing more than one thing? hard-coded concrete dependency that should be injected?
- Clean Code: dead code, commented-out blocks, obvious-restate comments, unused imports?
- KISS: any abstraction without three concrete callers? any flag/feature that could be inlined?
- Private data: anything from the "No private data in the repository" rule in the diff, the change folder or the commit messages?

Apply fixes inline for clear violations. For judgment calls, list them in the report for the user.

## Step 6 — Dual review (two real subagents, in parallel)

Both reviews **must** run in dedicated subagents. Reviewing the diff yourself in this session does not satisfy this step — you wrote the code under review, and an inline pass inherits every assumption that produced the bug. Two fresh contexts, reading the diff cold, is the entire point.

**Dispatch — non-negotiable mechanics:**

- Exactly **two subagent calls, emitted in a single message** so they run concurrently. Two sequential messages doubles wall-clock for no benefit.
- Agents `quality-reviewer` and `security-reviewer` — their definitions carry the read-only tool restriction and the reporting format, so don't restate them here.
- In Claude Code: `subagent_type` set to the agent name, **no `name`** (a named subagent may launch as a teammate, which reports an idle notification instead of returning its findings), and `run_in_background: false` — this step needs the findings before it can apply fixes.
- `description`: `"quality review"` / `"security review"`.

**Shared prompt preamble.** The definitions already carry the read-only rule, the review focus, and the reporting format — the spawn prompt only needs to supply what the definition can't know: the scope, and anything task-specific you learned while implementing. A subagent loads `AGENTS.md` but **not** this conversation, so restate any context it needs.

> Review the branch diff against its base (`.claude/scripts/base-ref`), plus uncommitted changes from `git status --porcelain`. Don't paste the diff into the prompt — let them read it.

Add per-agent context where it earns its place: the acceptance criteria, a constraint you worked around, a file you deliberately left alone. When the branch has OpenSpec changes (the Step 1 list), point both agents at its `proposal.md` and delta specs as the acceptance criteria, and pass on any WARNING / SUGGESTION issues `/openspec-verify-change` reported. Ask them to check each WHEN/THEN scenario against a test or an explicit check in the diff: a scenario with neither is a **MEDIUM** finding. Skip it when there's nothing to add; padding the prompt buys nothing.

### Applying the results

Both agents' final reports are **not** shown to the user — relay the findings that matter. Apply fixes per severity:

| Severity | Action |
|---|---|
| HIGH / MEDIUM | Edit + re-run linters/tests. Tell the user what changed and why. |
| LOW / NIT | Ask the user "fix these too?" before changing — they may have intentionally chosen the pattern. |
| INFO | Note in the summary; don't edit. |

After applying fixes, re-run Step 2 (linters) to confirm cleanliness. If the fixes introduce new lint errors, loop back to Step 3 (capped, same 5 iteration budget).

## Step 7 — Mark success

On clean exit from all phases:

```
touch "$(git rev-parse --absolute-git-dir)/.claude-post-impl-ok"
```

This marker tells `/push-pr` it can proceed without re-running this skill. `--absolute-git-dir` resolves to `.git/` in a main checkout and to the worktree's own git directory in a linked worktree, so the marker is never tracked and never shared between checkouts.

## Final report to user

Print:

- A one-line summary per phase ("Linters: 0 issues. Tests: 12 passed. Quality: 2 nits ignored. Security: 1 LOW addressed.").
- The list of files touched by auto-fixes.

## Chain into `/push-pr`

Gate on the Step 7 marker — it is the single source of truth for "this skill succeeded".

- **Marker written** (every phase clean) → **invoke `/push-pr`**. Don't ask, don't stop at "Ready for /push-pr". See the auto-run chain in `AGENTS.md`.
- **Marker not written** → **halt the chain.** Report the unresolved findings, state plainly that nothing was pushed, and wait for the user. This covers: linters failing past the 5-iteration cap, tests failing past the 5-attempt cap, and HIGH/MEDIUM review findings that couldn't be fixed.
- **User opted out** for this run ("just the check", "don't push") → stop here and say so.

LOW/NIT findings the user declined, and INFO notes, do **not** block the chain — the marker is still written and the push proceeds.

## Anti-patterns

- Don't run linters on the whole repository — only on the changed files.
- Don't review the diff inline "to save a round-trip", and don't collapse the two reviewers into one agent with a combined prompt — quality and security findings surface from different reading strategies, and a merged prompt reliably shortchanges the second half.
- Don't let the reviewers edit. Parallel agents writing to the same files race; fixes land in this session, serially.
- Don't iterate forever — respect the 5-cap and surface what's unresolved.
- Don't silence lint errors with `# noqa` or equivalent unless the rule is demonstrably wrong here (and say so).
- Don't apply LOW / NIT review findings without asking; they often reflect taste, not correctness.
- Don't write the `.claude-post-impl-ok` marker if any phase failed — the marker is what releases the push.
- Don't chain into `/push-pr` "to see if it works" after a failed phase, and don't reset the 5-iteration caps for a second run at the same errors.
