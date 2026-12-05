"""Guards on the agent configuration the repository carries.

The development chain (rules, skills, subagents, hooks) must run from a clone
alone, in Claude Code, opencode and Antigravity. These checks fail when a file
starts depending on a user-level configuration again, when the per-harness
copies drift apart, or when private data slips in. See docs/agentic-workflow.md.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HARNESS_DIRS = (".claude", ".opencode", ".agents")
RULE_FILES = ("AGENTS.md", "CLAUDE.md")
WORKFLOW_DOC = "docs/agentic-workflow.md"

CHAIN_SKILLS = ("new-task", "post-impl-check", "push-pr")
OPENSPEC_STEPS = (
    "openspec-explore",
    "openspec-propose",
    "openspec-apply-change",
    "openspec-verify-change",
)
SKILLS_HOME = ".agents/skills"
CLAUDE_SKILLS = ".claude/skills"
AGENT_DIRS = (".claude/agents", ".opencode/agents", ".agents/agents")
AGENTS = ("quality-reviewer", "security-reviewer", "python-ic", "shell-ic", "project-lead")
REVIEWERS = ("quality-reviewer", "security-reviewer")
EDIT_DENIED = 'permissions:\n  - action: edit\n    resource: "*"\n    effect: deny'
HOOK_ANCHOR = '"$CLAUDE_PROJECT_DIR"/'

USER_LEVEL_PATH = re.compile(
    r"""(?:~|"?\$HOME"?|"?\$\{HOME\}"?)/\.(?:claude|gemini|agents|config/opencode)\b"""
)
PRIVATE_PATTERNS = {
    "private IPv4 address": re.compile(
        r"\b(?:10\.\d{1,3}\.\d{1,3}\.[\dx*]"
        r"|192\.168\.[\dx*]"
        r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.[\dx*]"
        r"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.[\dx*])"
    ),
    "home directory path": re.compile(
        r"/(?:Users|home)/[A-Za-z0-9_]|[A-Za-z]:\\Users\\[A-Za-z0-9_]"
    ),
    "credential-looking token": re.compile(
        r"\bsk-[A-Za-z0-9_-]{20,}"
        r"|\bgh[opsu]_[A-Za-z0-9]{10}"
        r"|\bgithub_pat_[A-Za-z0-9]{10}"
        r"|\bglpat-[A-Za-z0-9_-]{10}"
        r"|\bAKIA[0-9A-Z]{16}\b"
        r"|-----BEGIN [A-Z ]*PRIVATE KEY"
    ),
}


def _harness_files() -> list[str]:
    """Files git tracks, or would track, in the harness folders (links not followed)."""
    listing = subprocess.run(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            *HARNESS_DIRS,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return sorted(path for path in listing.split("\0") if path and os.path.lexists(ROOT / path))


HARNESS_FILES = _harness_files()
AGENT_CONFIG_FILES = [*RULE_FILES, *HARNESS_FILES]
LINKS = [path for path in HARNESS_FILES if (ROOT / path).is_symlink()]


def _read(relative: str) -> str:
    """Content of a file, or the target text of a symlink (what git stores)."""
    path = ROOT / relative
    if path.is_symlink():
        return os.readlink(path)
    return path.read_text(encoding="utf-8")


def _split_agent(relative: str) -> tuple[str, str]:
    """Return (frontmatter, body) of a Markdown agent definition."""
    text = _read(relative)
    assert text.startswith("---\n"), f"{relative} has no frontmatter"
    frontmatter, separator, body = text[4:].partition("\n---\n")
    assert separator, f"{relative} has an unterminated frontmatter"
    return frontmatter, body.strip()


@pytest.mark.parametrize("harness", HARNESS_DIRS)
def test_every_harness_folder_is_scanned(harness):
    assert any(path.startswith(f"{harness}/") for path in HARNESS_FILES)


@pytest.mark.parametrize("relative", AGENT_CONFIG_FILES)
def test_no_user_level_path(relative):
    match = USER_LEVEL_PATH.search(_read(relative))
    assert match is None, f"{relative} references a user-level path: {match.group(0)}"


@pytest.mark.parametrize("relative", [*AGENT_CONFIG_FILES, WORKFLOW_DOC])
def test_no_private_data(relative):
    text = _read(relative)
    for label, pattern in PRIVATE_PATTERNS.items():
        assert pattern.search(text) is None, f"{relative} contains a {label}"


@pytest.mark.parametrize("relative", LINKS)
def test_link_is_relative_and_stays_in_the_repository(relative):
    link = ROOT / relative
    assert not os.path.isabs(os.readlink(link)), f"{relative} is an absolute link"
    assert ROOT in link.resolve().parents, f"{relative} leaves the repository"


def test_claude_md_only_imports_agents_md():
    lines = [line for line in _read("CLAUDE.md").splitlines() if line.strip()]
    assert lines == ["@AGENTS.md"]


@pytest.mark.parametrize("step", [*CHAIN_SKILLS, *OPENSPEC_STEPS])
def test_rules_name_every_chain_step(step):
    assert f"/{step}" in _read("AGENTS.md")


@pytest.mark.parametrize("skill", [*CHAIN_SKILLS, *OPENSPEC_STEPS])
def test_skill_exists_once_in_the_shared_folder(skill):
    source = ROOT / SKILLS_HOME / skill
    definition = source / "SKILL.md"
    assert not source.is_symlink()
    assert definition.is_file() and not definition.is_symlink()


@pytest.mark.parametrize("skill", [*CHAIN_SKILLS, *OPENSPEC_STEPS])
def test_claude_code_skill_is_a_link_to_the_single_copy(skill):
    link = ROOT / CLAUDE_SKILLS / skill
    assert link.is_symlink(), f"{CLAUDE_SKILLS}/{skill} is not a symlink"
    assert link.resolve() == (ROOT / SKILLS_HOME / skill).resolve()


@pytest.mark.parametrize("agent", AGENTS)
def test_agent_body_is_identical_across_harnesses(agent):
    bodies = {directory: _split_agent(f"{directory}/{agent}.md")[1] for directory in AGENT_DIRS}
    assert bodies[".opencode/agents"] == bodies[".claude/agents"]
    assert bodies[".agents/agents"] == bodies[".claude/agents"]


def _frontmatter_value(frontmatter: str, key: str) -> str:
    for line in frontmatter.splitlines():
        if line.startswith(f"{key}:"):
            return line.partition(":")[2]
    raise AssertionError(f"frontmatter has no '{key}' key")


@pytest.mark.parametrize("agent", REVIEWERS)
def test_reviewer_cannot_edit_in_claude_code(agent):
    frontmatter, _ = _split_agent(f".claude/agents/{agent}.md")
    tools = {tool.strip() for tool in _frontmatter_value(frontmatter, "tools").split(",")}
    assert not tools & {"Edit", "Write", "MultiEdit", "NotebookEdit"}


@pytest.mark.parametrize("agent", REVIEWERS)
def test_reviewer_cannot_edit_in_opencode(agent):
    frontmatter, _ = _split_agent(f".opencode/agents/{agent}.md")
    assert EDIT_DENIED in frontmatter


@pytest.mark.parametrize("agent", REVIEWERS)
def test_reviewer_cannot_edit_in_antigravity(agent):
    frontmatter, _ = _split_agent(f".agents/agents/{agent}.md")
    tools = set(json.loads(_frontmatter_value(frontmatter, "tools")))
    assert not tools & {"edit_file", "write_file"}


@pytest.mark.parametrize("agent", AGENTS)
def test_claude_code_agent_does_not_widen_its_own_permissions(agent):
    frontmatter, _ = _split_agent(f".claude/agents/{agent}.md")
    assert "permissionMode" not in frontmatter


def _hook_commands() -> list[str]:
    settings = json.loads(_read(".claude/settings.json"))
    return [
        hook["command"]
        for groups in settings.get("hooks", {}).values()
        for group in groups
        for hook in group["hooks"]
    ]


def test_hook_commands_are_executables_of_the_repository():
    commands = _hook_commands()
    assert commands, "no hook is declared"
    for command in commands:
        assert command.startswith(HOOK_ANCHOR), f"hook is not anchored on the project: {command}"
        relative = command.removeprefix(HOOK_ANCHOR)
        assert relative in HARNESS_FILES, f"hook is not a file of the repository: {command}"
        assert os.access(ROOT / relative, os.X_OK), f"hook is not executable: {command}"


@pytest.mark.parametrize(
    "rule",
    ["git fetch", "git diff", "git log", "git show", "git add", "git commit", "git branch:"]
    + ["pytest", "black", "isort", "flake8"],
)
def test_allow_list_has_no_rule_that_can_write_or_execute(rule):
    allowed = json.loads(_read(".claude/settings.json"))["permissions"]["allow"]
    assert not [entry for entry in allowed if entry.startswith(f"Bash({rule}")]


@pytest.mark.parametrize(
    "relative",
    [
        f"{SKILLS_HOME}/new-task/SKILL.md",
        f"{SKILLS_HOME}/post-impl-check/SKILL.md",
        f"{SKILLS_HOME}/push-pr/SKILL.md",
        ".claude/agents/quality-reviewer.md",
        ".claude/agents/security-reviewer.md",
    ],
)
def test_review_scope_is_resolved_with_git_alone(relative):
    text = _read(relative)
    assert "git symbolic-ref --quiet --short refs/remotes/origin/HEAD" in text
    assert "mr-base" not in text


@pytest.mark.parametrize("skill", CHAIN_SKILLS)
def test_every_command_block_using_the_base_defines_it(skill):
    blocks = _read(f"{SKILLS_HOME}/{skill}/SKILL.md").split("```")[1::2]
    for block in blocks:
        if "$BASE" in block or "${BASE" in block:
            assert 'BASE="$(git symbolic-ref' in block, f"{skill}: block uses BASE unset:\n{block}"


def test_push_skill_refuses_the_default_branch():
    text = _read(f"{SKILLS_HOME}/push-pr/SKILL.md")
    assert "Refuse the default branch" in text
    assert "--force-with-lease --force-if-includes" in text


def test_security_reviewer_describes_private_data_by_pattern():
    _, body = _split_agent(".claude/agents/security-reviewer.md")
    assert "RFC 1918" in body
    assert "inventory" not in body.lower()


def test_local_agent_files_are_ignored():
    ignored = _read(".gitignore").splitlines()
    assert ".claude/settings.local.json" in ignored
    assert ".claude/worktrees/" in ignored


def test_prerequisites_are_documented_and_linked():
    assert f"({WORKFLOW_DOC})" in _read("README.md")
    doc = _read(WORKFLOW_DOC)
    for prerequisite in ("OpenSpec CLI", "`verify`", "`gh`", "`flake8`", "`shellcheck`"):
        assert prerequisite in doc, f"{WORKFLOW_DOC} does not mention {prerequisite}"
    assert "Claude Code only" in doc
