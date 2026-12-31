"""Tests for the shared semantic-release workflow.

The step that chooses the release config is plain bash, so it runs for real here
against throwaway directories.
"""

import json
import subprocess

import pytest

from conftest import shared, steps

CONFIG_STEP = "Use the shared release config unless the repository has its own"


def config_script() -> str:
    (step,) = [s for s in steps(shared()["semantic-release.yml"]) if s.get("name") == CONFIG_STEP]
    return step["run"]


def run_config_step(directory):
    # GitHub runs `run:` steps with `bash -e`.
    return subprocess.run(
        ["bash", "-e", "-c", config_script()], cwd=directory, capture_output=True, text=True
    )


def test_repository_without_a_config_gets_the_shared_one(tmp_path):
    result = run_config_step(tmp_path)

    assert result.returncode == 0, result.stderr
    config = json.loads((tmp_path / ".releaserc.json").read_text())
    assert config["branches"] == ["main"]
    # Not expanded by the shell: semantic-release fills in the version.
    assert config["tagFormat"] == "v${version}"
    plugins = {plugin[0]: plugin[1] for plugin in config["plugins"]}
    assert plugins["@semantic-release/commit-analyzer"] == {"preset": "conventionalcommits"}
    assert plugins["@semantic-release/release-notes-generator"] == {"preset": "conventionalcommits"}
    assert plugins["@semantic-release/github"] == {
        "successComment": False,
        "failComment": False,
        "releasedLabels": False,
    }


@pytest.mark.parametrize("own", [".releaserc", ".releaserc.yaml", ".releaserc.json", "release.config.mjs"])
def test_repository_with_its_own_config_keeps_it(tmp_path, own):
    (tmp_path / own).write_text("mine\n")

    result = run_config_step(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / own).read_text() == "mine\n"
    assert sorted(path.name for path in tmp_path.iterdir()) == [own]


def test_release_key_in_package_json_counts_as_own_config(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "x", "release": {"branches": ["main"]}}\n')

    result = run_config_step(tmp_path)

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / ".releaserc.json").exists()


def test_package_json_without_a_release_key_gets_the_shared_config(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "x"}\n')

    result = run_config_step(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / ".releaserc.json").exists()


def test_release_job_is_the_only_one_and_it_can_write():
    jobs = shared()["semantic-release.yml"]["jobs"]

    assert list(jobs) == ["release"]
    assert jobs["release"]["permissions"] == {"contents": "write"}
