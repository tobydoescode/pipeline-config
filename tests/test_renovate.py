"""Tests that renovate.json still finds the versions the workflows pin."""

import json
import re

from conftest import REPO_ROOT, WORKFLOWS_DIR, python_regex, shared

CONFIG = json.loads((REPO_ROOT / "renovate.json").read_text())


def manager(description_start: str) -> dict:
    (found,) = [m for m in CONFIG["customManagers"] if m["description"].startswith(description_start)]
    return found


def captures(manager_: dict, text: str) -> dict:
    pattern = python_regex(manager_["matchStrings"][0])
    return {m["depName"]: m["currentValue"] for m in pattern.finditer(text)}


def test_semantic_release_packages_are_tracked():
    text = (WORKFLOWS_DIR / "semantic-release.yml").read_text()

    found = captures(manager("npm packages"), text)

    assert set(found) == {
        "semantic-release",
        "conventional-changelog-conventionalcommits",
        "@semantic-release/exec",
        "@semantic-release/git",
    }
    assert all(version.isdigit() for version in found.values())


def test_tool_versions_ci_downloads_are_marked_for_renovate():
    # The shared default preset reads a version from the line below a '# renovate:' comment.
    # The rule lives in tobydoescode/renovate-config; a copy here would find each one twice.
    lines = (WORKFLOWS_DIR / "test.yml").read_text().splitlines()
    versions = [i for i, line in enumerate(lines) if re.match(r"\s*\w+_VERSION:", line)]

    assert versions
    for i in versions:
        assert re.search(r"#\s*renovate:\s*datasource=\S+\s+depName=\S+", lines[i - 1]), lines[i].strip()
    assert [m["description"][:12] for m in CONFIG["customManagers"]] == ["npm packages"]


def test_updates_to_shared_workflows_cut_one_release_a_month():
    # A repository pins a release of this one, so a bump inside a shared workflow only
    # reaches it through a release: the commit must be a fix. One grouped PR a month
    # keeps that to one release a month.
    (rule,) = [r for r in CONFIG["packageRules"] if r.get("groupName") == "shared workflow pins"]

    assert sorted(rule["matchFileNames"]) == sorted(f".github/workflows/{name}" for name in shared())
    assert rule["semanticCommitType"] == "fix"
    assert rule["schedule"] == ["on the first day of the month"]
    assert rule["automerge"] is False


def test_base_policy_comes_from_the_shared_presets():
    presets = [e for e in CONFIG["extends"] if e.startswith("github>tobydoescode/renovate-config//presets/")]

    assert [p.split("//presets/")[1].split("#")[0] for p in presets] == ["default", "python"]
    assert all("#v" in p for p in presets)
