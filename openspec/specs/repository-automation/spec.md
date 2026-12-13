# repository-automation Specification

## Purpose
Keeps the repository maintained by GitHub itself: dependency update pull requests for every ecosystem it has a manifest for, and a lint check that runs on every pull request.

## Requirements

### Requirement: Dependency updates cover every manifest ecosystem
The repository SHALL configure Dependabot version updates, on a weekly schedule, for GitHub Actions and for every package ecosystem that has a manifest in the repository: the Python project file and the container build file.

#### Scenario: Every ecosystem is configured
- **WHEN** `.github/dependabot.yml` is read
- **THEN** it holds a weekly update entry for `github-actions`, `pip` and `docker`, each on the repository root

#### Scenario: A new manifest ecosystem is noticed
- **WHEN** a `Dockerfile` or a `pyproject.toml` / `requirements*.txt` is tracked in the repository
- **THEN** the offline test suite fails unless the matching ecosystem is configured

### Requirement: Minor and patch updates are grouped per ecosystem
Each Dependabot entry SHALL group its minor and patch updates into one pull request per ecosystem, and SHALL leave major updates as individual pull requests.

#### Scenario: Grouping is per ecosystem and excludes majors
- **WHEN** an update entry of `.github/dependabot.yml` is read
- **THEN** it has exactly one group, matching every dependency, limited to the `minor` and `patch` update types

### Requirement: Every pull request is linted
A workflow SHALL run, on every pull request and on every push to `main`, a job named `lint` that checks the Python code with `black`, `isort` and `flake8` under the repository's own configuration, and the tracked shell scripts with `shellcheck`. It SHALL have no path filter.

#### Scenario: Lint job runs the repository's linters
- **WHEN** `.github/workflows/lint.yml` is read
- **THEN** its `lint` job runs `black --check`, `isort --check-only`, `flake8` and `shellcheck`, and the workflow triggers on `pull_request` without a `paths` filter

### Requirement: Workflow actions are pinned to a commit
Every action used by the lint workflow SHALL be referenced by a full 40-character commit SHA followed by a version comment.

#### Scenario: No floating action reference
- **WHEN** the `uses:` lines of `.github/workflows/lint.yml` are read
- **THEN** each ends in `@<40 hex characters> # v<version>`
