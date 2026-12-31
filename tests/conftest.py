"""Shared helpers for the tests of the workflows in .github/workflows."""

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
REPO = "tobydoescode/pipeline-config"


def load(path: Path) -> dict:
    """A workflow as a dict. YAML 1.1 reads the `on` key as the boolean True; put it back."""
    workflow = yaml.safe_load(path.read_text())
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


def workflows() -> dict:
    """Every workflow here, by file name."""
    return {path.name: load(path) for path in sorted(WORKFLOWS_DIR.glob("*.yml"))}


def triggers(workflow: dict) -> set:
    on = workflow["on"]
    return set(on) if isinstance(on, (dict, list)) else {on}


def shared() -> dict:
    """The workflows other repositories call: those that can only be called."""
    return {name: wf for name, wf in workflows().items() if triggers(wf) == {"workflow_call"}}


def steps(workflow: dict) -> list:
    return [step for job in workflow["jobs"].values() for step in job.get("steps", [])]


def python_regex(renovate_pattern: str) -> re.Pattern:
    """Compile a Renovate matchString, which uses JavaScript's (?<name>...) group syntax."""
    return re.compile(re.sub(r"\(\?<([A-Za-z]+)>", r"(?P<\1>", renovate_pattern))
