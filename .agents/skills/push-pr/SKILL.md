---
name: push-pr
description: Finalize the current branch and push it to GitHub as a PR. Updates the commit message and PR description from the current diff and refreshes README/docs if relevant. Use when the user invokes /push-pr or says "push", "push the PR", "open the PR", "ship it" — and automatically in the /new-task chain once /post-impl-check exits clean. It is the last link of the chain: it never archives an OpenSpec change, that happens by itself after the merge. Do NOT use to push intermediate WIP — assumes implementation is done.
---

# /push-pr — finalize and push to GitHub

This is the **last link** of the auto-run chain (see `AGENTS.md`). It is reached either by direct invocation or automatically from a clean `/post-impl-check`. Nothing follows it automatically: OpenSpec changes are archived **after merge**, by the `openspec-archive` workflow.

`BASE` is the branch's base, printed by `.claude/scripts/base-ref`: the parent branch of a stacked branch, else the default branch (see "Diff base" in `AGENTS.md`). Shell state does not carry from one command block to the next: every block below that uses `BASE` sets it itself.

## Step 0 — Refuse the default branch

```
DEFAULT="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/main)"
[ "$(git branch --show-current)" = "${DEFAULT#origin/}" ] && echo "on the default branch"
```

On the default branch, or on a detached HEAD, **stop**: this skill never commits to, amends or pushes the default branch. Tell the user to start from `/new-task`.

## Step 1 — Gate against `/post-impl-check`

```
MARKER="$(git rev-parse --absolute-git-dir)/.claude-post-impl-ok"
```

Invoke `/post-impl-check` now, and only continue if it succeeds, when any of these holds:

- `$MARKER` is missing;
- it is older than the latest commit on the branch (`git log -1 --format=%ct HEAD`);
- a modified or untracked file listed by `git status --porcelain -uall` is newer than it (`[ <file> -nt "$MARKER" ]`).

If the user explicitly says "skip the check", honor it but warn once.

## Step 2 — Doc refresh

```
BASE="$(.claude/scripts/base-ref)"
git diff "$BASE"...HEAD
```

Scan the branch diff for:

- Public CLI flags added/changed.
- HTTP/API endpoints or MCP tools added/changed.
- Configuration options added/renamed (environment variables, settings files).
- Deployment resource changes (`docker-compose.yml`, `Dockerfile`, manifests).

If any of the above touch behavior documented in `README.md`, `docs/`, `AGENTS.md` or sibling Markdown, draft and apply the doc update **in the same commit**. Be conservative — don't invent docs for code that wasn't previously documented. This step edits prose only; if it has to touch anything else, go back through `/post-impl-check`.

Before anything leaves the machine, grep that diff, the OpenSpec change folder (`openspec/changes/<change>/`) and the commit messages for private data as the "No private data in the repository" rule in `AGENTS.md` defines it: home-directory paths (`/Users/`, `/home/`), RFC 1918 addresses, machine names, key prefixes (`sk-`, `ghp_`, `github_pat_`, `glpat-`). Any hit → stop and report the file and line, never the value.

## Step 2b — Release notes

When the repository has `.github/workflows/release.yml`, choose the PR title's conventional type
for the release it cuts: `feat` → minor, `fix` → patch, `<type>!` → major, anything else → none
(a fix that only touches CI is `ci:`). While the major version is 0, never use a `!` title. A
`feat`, `fix` or breaking PR adds one-line bullets under `### Improvement` or `### Bug Fix` in
`CHANGELOG/unreleased.md`, in the same commit. Never write a version number, never tag or release
by hand.

## Step 3 — Commit / amend

Read the last 10 commits (`git log -10 --pretty=format:'%s%n%b%n---'`) to mimic the project's commit message style (conventional commits).

**Draft a fresh message** based on the full branch diff (NOT just the last commit). Format:

```
<type>: <subject in imperative, ≤72 chars>

<body: what changed, why, any non-obvious decision>
```

Check the message against the "No private data in the repository" rule in `AGENTS.md` before committing. Then:

- **If HEAD is this branch's own work-in-progress commit**: stage everything that belongs to the change and `git commit --amend` with the fresh message.
- **Otherwise**: `git commit` with the fresh message.

Pass the message through a HEREDOC (`<<'EOF'`) to preserve formatting.

## Step 4 — Push

```
git push --force-with-lease --force-if-includes -u origin <current-branch>
```

`-u` sets the upstream on the first push. `--force-with-lease` is required because amend changes the HEAD sha; `--force-if-includes` makes the lease hold even after a background fetch, by refusing when the remote tip was never integrated locally. If the remote rejects the push (someone else pushed in between), surface the error and stop — never `--force` blindly.

## Step 5 — Update the PR description

1. Draft a fresh description based on the full diff, and write it to a temporary file outside the repository:

   ```
   ## Summary
   - <2–4 bullets, what shipped>

   ## Why
   <1–2 sentences on the motivation, from the OpenSpec proposal>

   ## How to verify
   - <bullets — commands, manual checks>
   ```

2. Find the PR: `gh pr view --json number --jq '.number'`.
   - **A PR exists** → `gh pr edit <number> --body-file <file>`.
   - **No PR yet** → create it as a draft against the branch's base, with the commit subject as title (its type chosen in Step 2b):

     ```
     gh pr create --draft --base "$(.claude/scripts/base-ref --name)" --head <branch> --title "<commit subject>" --body-file <file>
     ```

   Keep the title's type in step with Step 2b on later pushes (`gh pr edit <number> --title`).
   Check the title and the description against the "No private data in the repository" rule in `AGENTS.md` first.

## Step 6 — Surface the PR URL

Say which release the merge cuts (minor, patch, major or none): the `release` workflow tags and publishes it by itself. Print the PR URL and the final commit subject as the last line of the response.

## Step 7 — Point to the post-merge archive

List the OpenSpec changes this branch adds or edits — not the merged-but-unarchived ones it inherited from the default branch:

```
BASE="$(.claude/scripts/base-ref)"
{ git diff --name-only "$(git merge-base HEAD "$BASE")" -- ':/openspec/changes/'
  git ls-files --others --exclude-standard --full-name -- ':/openspec/changes/'; } |
  sed -n 's|^openspec/changes/\([^/]*\)/.*|\1|p' | grep -vx archive | sort -u
```

Skip this step when the list is empty. Otherwise **do not run `/openspec-archive-change`** — archiving rewrites `openspec/specs/`, the one place parallel branches collide. Say in one line that when this PR merges, `.github/workflows/openspec-archive.yml` archives `<change>` onto the rolling `chore/openspec-archive` PR and merges it, once every task of the change is checked.

If that workflow reports a missing `OPENSPEC_ARCHIVE_TOKEN` secret, tell the user to create a fine-grained token with *Contents* and *Pull requests* read/write on this repository and to store it themselves, in their own terminal, with `gh secret set OPENSPEC_ARCHIVE_TOKEN` (it prompts without echoing). Never ask for the token or read it.

## Anti-patterns

- Don't `git push --force` (no `-with-lease`) — risk of overwriting collaborator commits.
- Don't run on the default branch, whatever state it is in.
- Don't update the PR title automatically unless the commit subject genuinely changed; titles are visible in code review notification streams.
- Don't add labels to the PR unless the user asks.
- Don't push if `/post-impl-check` failed and the user didn't explicitly override.
- Don't run `/openspec-archive-change` here, nor fold archived specs into a feature PR.
- Don't bundle unrelated commits into the amend; if the branch has multiple intentional commits, ask the user before squashing.
