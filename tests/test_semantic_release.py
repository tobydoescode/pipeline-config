"""Tests for the shared semantic-release workflow.

The step that chooses the release config is plain bash, so it runs for real here
against throwaway directories.
"""

import json
import os
import subprocess

import pytest

from conftest import shared, steps

CONFIG_STEP = "Use the shared release config unless the repository has its own"
STAMP_STEP = "Write the script that stamps the version"


def config_script() -> str:
    (step,) = [s for s in steps(shared()["semantic-release.yml"]) if s.get("name") == CONFIG_STEP]
    return step["run"]


def run_config_step(directory, version_files=""):
    # GitHub runs `run:` steps with `bash -e`.
    env = {**os.environ, "VERSION_FILES": version_files}
    return subprocess.run(
        ["bash", "-e", "-c", config_script()], cwd=directory, capture_output=True, text=True, env=env
    )


def step_script(name: str) -> str:
    (step,) = [s for s in steps(shared()["semantic-release.yml"]) if s.get("name") == name]
    return step["run"]


@pytest.fixture
def stamp(tmp_path):
    """Write the stamping script as the workflow does, and return a callable that runs it."""
    runner_temp = tmp_path / "runner-temp"
    runner_temp.mkdir()
    env = {**os.environ, "RUNNER_TEMP": str(runner_temp)}
    subprocess.run(["bash", "-e", "-c", step_script(STAMP_STEP)], env=env, check=True)

    def _stamp(version, files, cwd):
        return subprocess.run(
            ["bash", str(runner_temp / "stamp-version.sh"), version],
            cwd=cwd,
            env={**os.environ, "VERSION_FILES": files},
            capture_output=True,
            text=True,
        )

    return _stamp


MANIFEST = """{
  "domain": "example",
  "name": "Example",
  "codeowners": ["@someone"],
  "requirements": [],
  "version": "0.1.0"
}
"""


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


def test_without_version_files_nothing_is_written_back(tmp_path):
    run_config_step(tmp_path)

    plugins = [plugin[0] for plugin in json.loads((tmp_path / ".releaserc.json").read_text())["plugins"]]
    assert plugins == [
        "@semantic-release/commit-analyzer",
        "@semantic-release/release-notes-generator",
        "@semantic-release/github",
    ]


def test_version_files_are_stamped_and_committed_before_the_tag(tmp_path):
    result = run_config_step(tmp_path, "custom_components/example/manifest.json other.json")

    assert result.returncode == 0, result.stderr
    plugins = json.loads((tmp_path / ".releaserc.json").read_text())["plugins"]
    # Order matters: stamp, then commit, then publish. The tag is made on the commit.
    assert [plugin[0] for plugin in plugins] == [
        "@semantic-release/commit-analyzer",
        "@semantic-release/release-notes-generator",
        "@semantic-release/exec",
        "@semantic-release/git",
        "@semantic-release/github",
    ]
    options = {plugin[0]: plugin[1] for plugin in plugins}
    assert options["@semantic-release/exec"] == {
        "prepareCmd": 'bash "$RUNNER_TEMP/stamp-version.sh" ${nextRelease.version}'
    }
    assert options["@semantic-release/git"] == {
        "assets": ["custom_components/example/manifest.json", "other.json"],
        "message": "chore(release): ${nextRelease.version} [skip ci]",
    }


def test_version_files_with_the_repositorys_own_config_is_an_error(tmp_path):
    # Its own config would silently ignore the input.
    (tmp_path / ".releaserc.json").write_text("{}\n")

    result = run_config_step(tmp_path, "manifest.json")

    assert result.returncode != 0
    assert "version-files" in result.stdout + result.stderr
    assert (tmp_path / ".releaserc.json").read_text() == "{}\n"


def test_stamp_changes_only_the_version(tmp_path, stamp):
    (tmp_path / "manifest.json").write_text(MANIFEST)

    result = stamp("1.2.3", "manifest.json", tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "manifest.json").read_text() == MANIFEST.replace('"0.1.0"', '"1.2.3"')


def test_stamp_handles_several_files(tmp_path, stamp):
    (tmp_path / "a.json").write_text(MANIFEST)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.json").write_text('{"version":"9.9.9"}\n')

    result = stamp("2.0.0", "a.json sub/b.json", tmp_path)

    assert result.returncode == 0, result.stderr
    assert '"version": "2.0.0"' in (tmp_path / "a.json").read_text()
    assert (tmp_path / "sub" / "b.json").read_text() == '{"version":"2.0.0"}\n'


@pytest.mark.parametrize(
    "content",
    ['{"name": "no version here"}\n', '{"version": "1.0.0", "nested": {"version": "2.0.0"}}\n'],
    ids=["no version", "two versions"],
)
def test_stamp_refuses_a_file_without_exactly_one_version(tmp_path, stamp, content):
    (tmp_path / "manifest.json").write_text(content)

    result = stamp("1.2.3", "manifest.json", tmp_path)

    assert result.returncode != 0
    assert (tmp_path / "manifest.json").read_text() == content


def test_stamp_refuses_a_missing_file(tmp_path, stamp):
    result = stamp("1.2.3", "missing.json", tmp_path)

    assert result.returncode != 0
    assert "missing.json" in result.stderr
