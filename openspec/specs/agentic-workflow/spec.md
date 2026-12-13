# agentic-workflow Specification

## Purpose
Defines the agent configuration the repository carries so that Claude Code, opencode and Antigravity can run its development chain from a clone alone, and the guarantees that keep that configuration self-contained and free of private data.

## Requirements

### Requirement: Agent configuration is self-contained
Every agent configuration file tracked in the repository (rules, skills, subagents, hooks, settings, commands) SHALL work without any file from a user-level agent configuration directory. No such file SHALL reference a path under the user's home agent configuration.

#### Scenario: No user-level path is referenced
- **WHEN** the files under `.claude/`, `.opencode/`, `.agents/` and the root `AGENTS.md` and `CLAUDE.md` are scanned
- **THEN** none contains `~/.claude` or `$HOME/.claude`

#### Scenario: Hook commands resolve inside the repository
- **WHEN** the hook commands declared in `.claude/settings.json` are resolved against the repository root
- **THEN** each points to a tracked, executable file inside the repository

### Requirement: One rules file serves the three harnesses
The repository SHALL hold its agent rules in a root `AGENTS.md` covering the project guidance, the workflow phases and their halt conditions, the development rules, the coding style and linter mapping, the push discipline, the private-data rule, and the mapping from Claude Code tool names to their opencode and Antigravity equivalents. `CLAUDE.md` SHALL import that file and SHALL NOT duplicate its content.

#### Scenario: Claude Code loads the shared rules
- **WHEN** `CLAUDE.md` is read
- **THEN** it contains an `@AGENTS.md` import line and no rule text of its own

#### Scenario: Rules name every chain step
- **WHEN** `AGENTS.md` is read
- **THEN** it names the `new-task`, `post-impl-check` and `push-pr` skills and the OpenSpec explore, propose, apply and verify skills

### Requirement: Chain skills are available to every harness
The chain skills `new-task`, `post-impl-check` and `push-pr`, and the OpenSpec step skills they invoke, SHALL each exist once, in the skills folder that opencode and Antigravity read (`.agents/skills/`), and SHALL be reachable under the same names from `.claude/skills/` through relative links that stay inside the repository.

#### Scenario: Skill exists once
- **WHEN** `.agents/skills/<name>/SKILL.md` is looked up for a chain skill or an OpenSpec step skill
- **THEN** it is a regular file, not a link

#### Scenario: Claude Code link resolves to the single copy
- **WHEN** `.claude/skills/<name>` is inspected for the same skills
- **THEN** it is a relative link that resolves to `.agents/skills/<name>`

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

### Requirement: Shared permission rules cannot write or execute
The permission rules the repository shares with every clone SHALL pre-approve only commands that can neither write a file nor run a program through one of their options, and no subagent definition SHALL raise its own permission mode. Files an agent harness writes for one user only SHALL be ignored by git.

#### Scenario: No pre-approved command can write or execute
- **WHEN** the allow list of `.claude/settings.json` is read
- **THEN** it holds no prefix rule for `git fetch`, `git diff`, `git log`, `git show`, `git add`, `git commit`, `git branch`, `pytest`, `black`, `isort` or `flake8`

#### Scenario: Subagents keep the default permission mode
- **WHEN** the Claude Code definition of any subagent is read
- **THEN** it sets no `permissionMode`

#### Scenario: Local agent files are ignored
- **WHEN** `.gitignore` is read
- **THEN** it lists `.claude/settings.local.json` and `.claude/worktrees/`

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

### Requirement: No private data in agent configuration
The agent configuration and documentation files SHALL NOT contain private network addresses, absolute home-directory paths, credential-looking strings, or the names of personal machines. The security reviewer SHALL report such content added by a change, as HIGH on a public repository and MEDIUM on a private one.

#### Scenario: Private patterns are absent
- **WHEN** the agent configuration files and `docs/agentic-workflow.md` are scanned for RFC 1918 addresses, `/Users/<name>` or `/home/<name>` paths, and common token prefixes
- **THEN** no match is found

#### Scenario: Reviewer carries the rule without a host list
- **WHEN** the `security-reviewer` definition is read
- **THEN** it describes the private-data check by pattern and names no specific host, subnet or external inventory file

### Requirement: Self-containment is enforced by the offline test suite
The repository's offline test suite SHALL fail when any guarantee above is broken, so that drift is caught before a push without network access or an LLM.

#### Scenario: Guard runs with the suite
- **WHEN** `pytest` is run on a clean checkout with no network
- **THEN** the agent-configuration checks run and pass

#### Scenario: A reintroduced user-level reference fails the suite
- **WHEN** a tracked agent configuration file gains a `$HOME/.claude` reference
- **THEN** `pytest` reports a failure naming that file

### Requirement: External prerequisites are documented
The repository SHALL document, in `docs/agentic-workflow.md` linked from the README, the layout of the agent configuration, the tools a contributor must install that the repository cannot carry, and the known limits per harness.

#### Scenario: Contributor finds the prerequisites
- **WHEN** a contributor follows the README link to the agentic workflow document
- **THEN** it lists the OpenSpec CLI and its required workflow profile, the `gh` CLI and the linters, and states which features apply to Claude Code only
