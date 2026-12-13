# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Review scope is the default branch`
- TO: `### Requirement: Review scope is the branch's base`

## MODIFIED Requirements

### Requirement: Subagents are defined consistently for every harness
The subagents `quality-reviewer`, `security-reviewer`, `python-ic`, `shell-ic` and `project-lead` SHALL be defined for Claude Code (`.claude/agents/<name>.md`), opencode (`.opencode/agents/<name>.md`) and Antigravity (`.agents/agents/<name>/agent.md`), each in the harness's own frontmatter format, with the same instruction body in all three. The two reviewers SHALL be denied file-editing tools in every harness.

#### Scenario: Bodies match across harnesses
- **WHEN** the text after the frontmatter of an agent file is compared across `.claude/agents/<name>.md`, `.opencode/agents/<name>.md` and `.agents/agents/<name>/agent.md`
- **THEN** the three bodies are identical

#### Scenario: Antigravity agents use one folder per agent
- **WHEN** `.agents/agents/` is listed
- **THEN** it holds one folder per subagent with an `agent.md` inside, and no Markdown file at its top level

#### Scenario: Reviewers cannot edit
- **WHEN** the frontmatter of `quality-reviewer` or `security-reviewer` is read in any of the three harness folders
- **THEN** it grants no edit or write tool

### Requirement: Review scope is the branch's base
The chain skills and reviewers SHALL compute the change under review, and `push-pr` its PR target, against the branch's base printed by the tracked script `.claude/scripts/base-ref`: the branch's recorded base (its parent when stacked), else the remote default branch. The script SHALL work with `git` alone, name no file outside the repository, and not be pre-approved by the shared allow list.

#### Scenario: Diff base needs no external tool
- **WHEN** the scope commands in the chain skills and the reviewer agents are read
- **THEN** they resolve the base with `.claude/scripts/base-ref`, and name no helper under a user-level directory

#### Scenario: The base script falls back to the default branch
- **WHEN** `.claude/scripts/base-ref` runs on a branch with no recorded base and no helper installed
- **THEN** it prints the remote default branch

#### Scenario: A recorded base wins
- **WHEN** `git config branch.<branch>.mrbase <parent>` is set and no helper is installed
- **THEN** `.claude/scripts/base-ref --name` prints `<parent>`

#### Scenario: The base script is not pre-approved
- **WHEN** the allow list of `.claude/settings.json` is read
- **THEN** it holds no rule for `.claude/scripts/base-ref` nor for any other repository script

#### Scenario: Each command block resolves the base itself
- **WHEN** a command block of a chain skill uses the base variable
- **THEN** the same block assigns it

#### Scenario: The push step refuses the default branch
- **WHEN** the `push-pr` skill is read
- **THEN** it stops before committing or pushing when the current branch is the remote default branch
