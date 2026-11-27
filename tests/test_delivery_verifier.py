import os
import subprocess
from pathlib import Path

import pytest

from src.delivery_verifier import DeliveryReport, DeliveryVerifier
from src.project_repository import ProjectRepository

TEST_COMPOSE = "docker-compose.test.yml"
APP_COMPOSE = "docker-compose.yml"
APP_COMPOSE_CONTENT = "services:\n  app:\n    image: app\n  smoke:\n    image: smoke\n"
COMPLETE_README = (
    f"Run `docker run -p 8080:8080 app`. Try it: docker compose up --build. "
    f"Smoke test: docker compose run --rm smoke. "
    f"Tests: docker compose -f {TEST_COMPOSE} run --rm tests"
)


def run_git(directory, *arguments):
    return subprocess.run(
        ["git", *arguments], cwd=directory, capture_output=True, text=True, check=True
    ).stdout.strip()


class FakeCommandRunner:

    def __init__(self, failing_commands=(), error=None):
        self.failing_commands = failing_commands
        self.error = error
        self.calls = []
        self.listings = []

    def __call__(self, command, working_directory, environment, timeout):
        self.calls.append((command, working_directory))
        self.listings.append(sorted(os.listdir(working_directory)))
        if self.error:
            raise self.error
        failed = any(part in " ".join(command) for part in self.failing_commands)
        return subprocess.CompletedProcess(
            command, 1 if failed else 0, stdout="stdout", stderr="ENOENT: mkdir '/work/test-results'"
        )

    @property
    def commands(self):
        return [" ".join(command) for command, _ in self.calls]


@pytest.fixture
def remote(tmp_path):
    remote_path = tmp_path / "remote.git"
    run_git(tmp_path, "init", "--bare", "--initial-branch", "main", str(remote_path))
    return remote_path


@pytest.fixture
def publish_files(tmp_path, remote):
    def publish(files):
        work_path = tmp_path / "work"
        run_git(tmp_path, "clone", "--quiet", str(remote), str(work_path))
        for name, content in files.items():
            (work_path / name).write_text(content, encoding="utf-8")
        run_git(work_path, "add", "--all")
        run_git(
            work_path, "-c", "user.name=test", "-c", "user.email=test@localhost",
            "commit", "--quiet", "--message", "Deliver"
        )
        run_git(work_path, "push", "--quiet", "origin", "HEAD:main")
    return publish


@pytest.fixture
def project_repository(tmp_path, remote, logger):
    project_path = tmp_path / "project"
    project_path.mkdir()
    return ProjectRepository(str(project_path), str(remote), logger)


def build_verifier(project_repository, logger, runner, **options):
    return DeliveryVerifier(project_repository, logger, run_command=runner, **options)


def test_verification_passes_when_every_check_succeeds(project_repository, logger, publish_files):
    publish_files({
        "README.md": COMPLETE_README,
        "Dockerfile": "FROM scratch",
        TEST_COMPOSE: "services: {}",
        APP_COMPOSE: APP_COMPOSE_CONTENT,
    })
    runner = FakeCommandRunner()

    report = build_verifier(project_repository, logger, runner).verify()

    assert report.passed is True
    assert any(command.startswith("docker build") for command in runner.commands)
    assert any(
        command.endswith(f"-f {TEST_COMPOSE} run --rm tests") for command in runner.commands
    )
    assert any(
        command.endswith(f"-f {APP_COMPOSE} up --build --detach --wait")
        for command in runner.commands
    )
    assert any(
        command.endswith(f"-f {APP_COMPOSE} run --rm smoke") for command in runner.commands
    )


def test_application_that_does_not_start_fails_verification(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, APP_COMPOSE: APP_COMPOSE_CONTENT})
    runner = FakeCommandRunner(failing_commands=["up --build"])

    report = build_verifier(project_repository, logger, runner).verify()

    assert [failure.name for failure in report.failures] == [
        f"docker compose -f {APP_COMPOSE} up --build --detach --wait"
    ]
    assert any("down --volumes --remove-orphans" in command for command in runner.commands)


def test_failing_smoke_test_fails_verification(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, APP_COMPOSE: APP_COMPOSE_CONTENT})
    runner = FakeCommandRunner(failing_commands=["run --rm smoke"])

    report = build_verifier(project_repository, logger, runner).verify()

    assert [failure.name for failure in report.failures] == [
        f"docker compose -f {APP_COMPOSE} run --rm smoke"
    ]


def test_product_without_application_compose_fails_verification(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, "Dockerfile": "FROM scratch", TEST_COMPOSE: "services: {}"})

    report = build_verifier(project_repository, logger, FakeCommandRunner()).verify()

    assert [failure.name for failure in report.failures] == ["app-compose"]
    assert "docker compose up" in report.failures[0].detail


def test_application_compose_without_smoke_service_fails_verification(project_repository, logger, publish_files):
    publish_files({
        "README.md": COMPLETE_README,
        APP_COMPOSE: "services:\n  app:\n    image: app\n",
    })
    runner = FakeCommandRunner()

    report = build_verifier(project_repository, logger, runner).verify()

    assert [failure.name for failure in report.failures] == ["smoke-test"]
    assert not any("run --rm smoke" in command for command in runner.commands)


def test_checks_run_on_a_clean_clone_of_the_trunk(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, "Dockerfile": "FROM scratch"})
    project_path = Path(project_repository.project_path)
    (project_path / "node_modules").mkdir()
    (project_path / "dist").mkdir()
    runner = FakeCommandRunner()

    build_verifier(project_repository, logger, runner).verify()

    assert runner.listings
    assert all(listing == [".git", "Dockerfile", "README.md"] for listing in runner.listings)
    assert all(Path(path) != project_path for _, path in runner.calls)


def test_failing_test_compose_fails_verification_with_output(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, TEST_COMPOSE: "services: {}", APP_COMPOSE: APP_COMPOSE_CONTENT})
    runner = FakeCommandRunner(failing_commands=["run --rm tests"])

    report = build_verifier(project_repository, logger, runner).verify()

    assert report.passed is False
    assert [failure.name for failure in report.failures] == [
        f"docker compose -f {TEST_COMPOSE} run --rm tests"
    ]
    assert "mkdir '/work/test-results'" in report.failures[0].detail


def test_failing_docker_build_fails_verification(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, "Dockerfile": "FROM scratch", APP_COMPOSE: APP_COMPOSE_CONTENT})
    runner = FakeCommandRunner(failing_commands=["docker build"])

    report = build_verifier(project_repository, logger, runner).verify()

    assert report.passed is False
    assert report.failures[0].name.startswith("docker build")


def test_cleanup_runs_even_when_a_check_fails(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, TEST_COMPOSE: "services: {}"})
    runner = FakeCommandRunner(failing_commands=["run --rm tests"])

    build_verifier(project_repository, logger, runner).verify()

    assert any("down --volumes --remove-orphans" in command for command in runner.commands)


def test_missing_readme_fails_verification(project_repository, logger, publish_files):
    publish_files({"Dockerfile": "FROM scratch", APP_COMPOSE: APP_COMPOSE_CONTENT})

    report = build_verifier(project_repository, logger, FakeCommandRunner()).verify()

    assert [failure.name for failure in report.failures] == ["readme"]
    assert "missing" in report.failures[0].detail


def test_readme_must_document_docker_commands(project_repository, logger, publish_files):
    publish_files({
        "README.md": "# App\nnpm run dev:frontend",
        "Dockerfile": "FROM scratch",
        TEST_COMPOSE: "",
        APP_COMPOSE: APP_COMPOSE_CONTENT,
    })

    report = build_verifier(project_repository, logger, FakeCommandRunner()).verify()

    failure = report.failures[0]
    assert failure.name == "readme"
    assert TEST_COMPOSE in failure.detail
    assert "docker run" in failure.detail
    assert "docker compose up" in failure.detail
    assert "smoke" in failure.detail


def test_project_without_runnable_artifacts_fails_verification(project_repository, logger, publish_files):
    publish_files({"README.md": "# App"})

    report = build_verifier(project_repository, logger, FakeCommandRunner()).verify()

    assert [failure.name for failure in report.failures] == ["checks"]


def test_custom_commands_replace_detected_checks(project_repository, logger, publish_files):
    publish_files({"README.md": "# App", "Dockerfile": "FROM scratch"})
    runner = FakeCommandRunner()

    report = build_verifier(
        project_repository, logger, runner, custom_commands=["make verify", "make smoke"]
    ).verify()

    assert report.passed is False
    assert runner.commands == ["make verify", "make smoke"]
    assert [failure.name for failure in report.failures] == ["readme"]


def test_timeout_is_reported_as_failure(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, "Dockerfile": "FROM scratch", APP_COMPOSE: APP_COMPOSE_CONTENT})
    runner = FakeCommandRunner(error=subprocess.TimeoutExpired("docker", 5))

    report = build_verifier(project_repository, logger, runner, timeout=5).verify()

    assert "Timed out after 5 seconds" in report.failures[0].detail


def test_missing_docker_is_reported_as_failure(project_repository, logger, publish_files):
    publish_files({"README.md": COMPLETE_README, "Dockerfile": "FROM scratch", APP_COMPOSE: APP_COMPOSE_CONTENT})
    runner = FakeCommandRunner(error=FileNotFoundError("docker"))

    report = build_verifier(project_repository, logger, runner).verify()

    assert "Cannot run the command" in report.failures[0].detail


def test_unreachable_remote_fails_verification(tmp_path, logger):
    project_path = tmp_path / "project"
    project_path.mkdir()
    repository = ProjectRepository(str(project_path), str(tmp_path / "missing.git"), logger)
    runner = FakeCommandRunner()

    report = build_verifier(repository, logger, runner).verify()

    assert [failure.name for failure in report.failures] == ["clone"]
    assert runner.calls == []


def test_empty_report_is_not_a_pass():
    assert DeliveryReport().passed is False
