# pipeline-config

Shared GitHub Actions workflows. A repository calls one from its own workflow file, pinned to
a release, so a pipeline is written once and fixed in one place.

## Workflows

| Workflow | What it does |
| --- | --- |
| [`semantic-release.yml`](.github/workflows/semantic-release.yml) | Tags a release and creates the GitHub release from the commit messages since the last tag. |
| [`hass-integration-ci.yml`](.github/workflows/hass-integration-ci.yml) | Lints, type-checks and tests a Home Assistant custom integration managed with uv, and relocks it on Renovate's pull requests. |
| [`hass-integration-validate.yml`](.github/workflows/hass-integration-validate.yml) | Validates a Home Assistant custom integration with HACS and hassfest. |

`test.yml` and `release.yml` in the same directory are this repository's own pipeline, not
for calling.

## Calling a workflow

The calling repository keeps its own triggers and names the shared workflow at a release tag:

```yaml
jobs:
  release:
    permissions:
      contents: write
    uses: tobydoescode/pipeline-config/.github/workflows/semantic-release.yml@v0.2.0
```

A shared workflow cannot have more permissions than the job that calls it. Each one starts
read-only and asks for more only in the job that needs it, so the calling job must grant
whatever that is. Each section below says what.

Renovate keeps the pinned tag up to date in the calling repository.

## semantic-release

Runs [semantic-release](https://semantic-release.gitbook.io/) with Conventional Commits:
`fix:` and `perf:` give a patch release, `feat:` a minor one, and a `!` after the type or a
`BREAKING CHANGE:` footer a major one. Other types give no release.

Call it on the release branch, after the repository's own tests. A repository whose version
lives in a file, such as a Home Assistant integration's `manifest.json`, adds
`with: version-files: path/to/manifest.json` to the `release` job. That input needs `v0.2.0`
or later.

```yaml
name: release

on:
  push:
    branches: [main]

permissions:
  contents: read

concurrency: release

jobs:
  test:
    uses: ./.github/workflows/test.yml

  release:
    needs: test
    permissions:
      contents: write
    uses: tobydoescode/pipeline-config/.github/workflows/semantic-release.yml@v0.2.0
```

- **Permissions:** the calling job must grant `contents: write`, to create the tag and the
  GitHub release, and to push the version commit when `version-files` is set.
- **Inputs:**

| Input | Required | Meaning |
| --- | --- | --- |
| `version-files` | no | Space-separated JSON files to write the new version into. Empty writes nothing. |

- **Config:** a repository with its own semantic-release config (`.releaserc*`,
  `release.config.*` or a `release` key in `package.json`) keeps it. Any other gets the shared
  one: releases from `main`, tags of the form `v1.2.3`, a GitHub release, and no comments or
  labels on issues and pull requests.
- **Version files:** for each file in `version-files`, the value of its `"version"` line is
  replaced with the new version, without the `v`, and nothing else in the file changes. A
  file must have exactly one such line. The files are committed to the release branch as
  `chore(release): 1.2.3 [skip ci]` and the tag is made on that commit, so the tag contains
  the version it names. This only works with the shared config: setting `version-files` in
  a repository that has its own semantic-release config is an error.
- **First release:** semantic-release starts at `v1.0.0` when the repository has no tag. To
  start at `v0.1.0`, tag the first commit `v0.0.0` and push the tag before the first run.

## hass-integration-ci

For a Home Assistant custom integration in `custom_components/<domain>/`, with its
dependencies in `pyproject.toml` and `uv.lock`, the Python version in `.python-version` and
tests in `tests/`. It has two jobs:

- **Test:** installs every extra, fails on a stale `uv.lock`, then runs `ruff check`,
  `ruff format --check`, `pyright` and `pytest` with coverage. The coverage table goes to the
  run summary and the reports are uploaded as the `coverage-reports` artifact.
- **Relock:** only on a pull request opened by Renovate. Runs `uv lock` and pushes the
  refreshed lockfile to the pull request's branch.

```yaml
name: CI

on:
  push:
    branches:
      - main
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  ci:
    permissions:
      contents: write
    uses: tobydoescode/pipeline-config/.github/workflows/hass-integration-ci.yml@v0.2.0
    with:
      domain: my_integration
```

- **Permissions:** the calling job must grant `contents: write`. Only the relock job uses it,
  to push the lockfile; the test job stays read-only.
- **Inputs:**

| Input | Required | Meaning |
| --- | --- | --- |
| `domain` | yes | The integration's domain: its directory name under `custom_components/`. |

## hass-integration-validate

Runs the [HACS action](https://github.com/hacs/action) and
[hassfest](https://github.com/home-assistant/actions).

```yaml
name: HACS Validation

on:
  push:
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  validate:
    uses: tobydoescode/pipeline-config/.github/workflows/hass-integration-validate.yml@v0.2.0
```

- **Permissions:** read-only, so the calling job needs to grant nothing.
- **Inputs:**

| Input | Required | Meaning |
| --- | --- | --- |
| `hacs-ignore` | no | Space-separated HACS checks to skip, for example `brands`. Empty runs every check. |

Both actions publish no version tags, so the workflow uses the branches their documentation
names (`main` and `master`). They are the only unpinned actions here.

## Development

```bash
pre-commit install   # once per clone
make test            # runs the test suite
```

The tests check every workflow starts read-only, pins its actions and never passes an input
straight into a script, that every shared workflow and input is documented here, and that the
step choosing the release config behaves. The hooks, which include `actionlint` over every
workflow, come from
[tobydoescode/pre-commit-config](https://github.com/tobydoescode/pre-commit-config), and the
Renovate policy from
[tobydoescode/renovate-config](https://github.com/tobydoescode/renovate-config).

A shared workflow can only be run for real from a repository on GitHub. This repository's own
`release.yml` calls `semantic-release.yml`, so that one runs on every push to `main`. The
Home Assistant workflows first run when an integration repository calls them.

## Releases

Every push to `main` runs the tests and then the shared semantic-release workflow.

A change to what a shared workflow does must be a `fix:` or a `feat:`, or repositories that
pin a release never see it. For the same reason Renovate commits version bumps inside the
shared workflows as `fix(deps)`, grouped into one pull request a month. The `v0.0.0` tag on
the first commit is the baseline that makes the first release `v0.1.0`.
