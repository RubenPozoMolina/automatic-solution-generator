import subprocess
from unittest.mock import MagicMock

import pytest

from src.github_release import GithubReleasePublisher
from src.project_repository import Release

RELEASE = Release("v1.0.0", "- Add tables")


def completed(returncode=0, stderr=""):
    return subprocess.CompletedProcess([], returncode, "", stderr)


def create_publisher(logger, remote_url, run_command):
    return GithubReleasePublisher(remote_url, logger, run_command=run_command)


@pytest.mark.parametrize("remote_url", [
    "git@github.com:RubenPozoMolina/database-diagram-webapp.git",
    "https://github.com/RubenPozoMolina/database-diagram-webapp.git",
    "https://github.com/RubenPozoMolina/database-diagram-webapp",
])
def test_repository_slug_is_extracted_from_github_remotes(logger, remote_url):
    publisher = create_publisher(logger, remote_url, MagicMock())

    assert publisher.repository_slug == "RubenPozoMolina/database-diagram-webapp"


def test_remote_outside_github_is_not_published(logger):
    run_command = MagicMock()
    publisher = create_publisher(logger, "/tmp/remote.git", run_command)

    assert publisher.publish(RELEASE) is False
    run_command.assert_not_called()


def test_release_is_created_with_the_notes(logger):
    run_command = MagicMock(side_effect=[completed(1), completed(0)])
    publisher = create_publisher(logger, "git@github.com:user/app.git", run_command)

    assert publisher.publish(RELEASE) is True

    command = run_command.call_args_list[1].args[0]
    assert command[:4] == ["gh", "release", "create", "v1.0.0"]
    assert command[command.index("--repo") + 1] == "user/app"
    assert command[command.index("--notes") + 1] == "- Add tables"
    assert "--verify-tag" in command


def test_existing_github_release_is_not_created_again(logger):
    run_command = MagicMock(return_value=completed(0))
    publisher = create_publisher(logger, "git@github.com:user/app.git", run_command)

    assert publisher.publish(RELEASE) is True
    assert run_command.call_count == 1


def test_failure_of_the_github_cli_is_reported_without_raising(logger):
    run_command = MagicMock(side_effect=[completed(1), completed(1, "not logged in")])
    publisher = create_publisher(logger, "git@github.com:user/app.git", run_command)

    assert publisher.publish(RELEASE) is False


def test_missing_github_cli_is_reported_without_raising(logger):
    publisher = create_publisher(
        logger, "git@github.com:user/app.git", MagicMock(side_effect=FileNotFoundError("gh"))
    )

    assert publisher.publish(RELEASE) is False
