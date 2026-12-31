"""Checks every workflow must pass, and the shared ones in particular."""

import re

import pytest

from conftest import REPO, REPO_ROOT, shared, steps, workflows

README = (REPO_ROOT / "README.md").read_text()

# Actions that publish no version tags: their documentation says to use these branches.
UNVERSIONED = {"hacs/action@main", "home-assistant/actions/hassfest@master"}


def test_the_shared_workflows_are_the_expected_ones():
    assert sorted(shared()) == [
        "hass-integration-ci.yml",
        "hass-integration-validate.yml",
        "semantic-release.yml",
    ]


@pytest.mark.parametrize("name", list(shared()))
def test_shared_workflow_is_documented(name):
    assert f"{REPO}/.github/workflows/{name}@" in README


def test_readme_only_references_workflows_that_exist():
    referenced = set(re.findall(rf"{REPO}/\.github/workflows/([^@\s]+)@", README))

    assert referenced
    assert referenced <= set(shared())


@pytest.mark.parametrize("name", list(shared()))
def test_every_input_is_described_and_documented(name):
    inputs = shared()[name]["on"]["workflow_call"] or {}

    for input_name, spec in (inputs.get("inputs") or {}).items():
        assert spec.get("description"), input_name
        assert f"`{input_name}`" in README, input_name


@pytest.mark.parametrize("name", list(workflows()))
def test_workflow_defaults_to_read_only(name):
    # A job that needs more asks for it itself, so the reason sits next to the grant.
    assert workflows()[name]["permissions"] == {"contents": "read"}


@pytest.mark.parametrize("name", list(workflows()))
def test_actions_are_pinned_to_a_version(name):
    for step in steps(workflows()[name]):
        uses = step.get("uses")
        if uses and not uses.startswith("./") and uses not in UNVERSIONED:
            assert re.search(r"@v\d+(\.\d+){0,2}$", uses), uses


@pytest.mark.parametrize("name", list(shared()))
def test_inputs_never_reach_a_shell_unquoted(name):
    # An input interpolated into a script is run as code. Pass it through `env` instead.
    for step in steps(shared()[name]):
        assert "${{" not in step.get("run", ""), step.get("name")


@pytest.mark.parametrize("name", list(shared()))
def test_writing_jobs_say_why(name):
    text = (REPO_ROOT / ".github" / "workflows" / name).read_text().splitlines()

    for number, line in enumerate(text):
        if line.strip() == "contents: write":
            assert text[number - 1].strip().startswith("#"), f"{name}:{number + 1}"
