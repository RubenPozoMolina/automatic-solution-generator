import logging
import os
import shlex
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

import yaml

from src.project_repository import ProjectRepository
from utils.log_utils import LogUtils

README_FILE_NAME = "README.md"
DOCKERFILE_NAME = "Dockerfile"
TEST_COMPOSE_FILE_NAMES = ("docker-compose.test.yml", "docker-compose.test.yaml", "compose.test.yml")
TEST_COMPOSE_SERVICE = "tests"
APP_COMPOSE_FILE_NAMES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")
SMOKE_COMPOSE_SERVICE = "smoke"
DEFAULT_CHECK_TIMEOUT = 1800
OUTPUT_TAIL_CHARACTERS = 4000
CLONE_CHECK_NAME = "clone"
README_CHECK_NAME = "readme"
NO_CHECKS_CHECK_NAME = "checks"
APP_COMPOSE_CHECK_NAME = "app-compose"
SMOKE_SERVICE_CHECK_NAME = "smoke-test"

CommandRunner = Callable[[list[str], str, dict[str, str], float], subprocess.CompletedProcess]


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass(frozen=True)
class DeliveryCheck:
    name: str
    command: list[str]
    cleanup_commands: tuple[list[str], ...] = ()


@dataclass
class DeliveryReport:
    results: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.results) and all(result.passed for result in self.results)

    @property
    def failures(self) -> list[CheckResult]:
        return [result for result in self.results if not result.passed]

    def describe(self) -> str:
        return "\n".join(
            f"[{'PASS' if result.passed else 'FAIL'}] {result.name}"
            + (f": {result.detail}" if result.detail and not result.passed else "")
            for result in self.results
        )


class DeliveryVerifier:
    """Verifies the delivered product the way a user receives it: from a clean clone.

    Agents run the tests in a working directory that holds installed dependencies, build output
    and artifacts from earlier runs, which can hide defects. The verifier ignores what the agents
    report and executes the documented Docker commands on a fresh clone of the trunk.
    """

    def __init__(
        self,
        project_repository: ProjectRepository,
        logger: LogUtils,
        custom_commands: Optional[list[str]] = None,
        timeout: float = DEFAULT_CHECK_TIMEOUT,
        run_command: Optional[CommandRunner] = None
    ):
        self.project_repository = project_repository
        self.logger = logger
        self.custom_commands = list(custom_commands or [])
        self.timeout = timeout
        self._run_command = run_command or self._run_subprocess
        self._run_id = f"asg-delivery-{uuid.uuid4().hex[:8]}"

    def verify(self) -> DeliveryReport:
        with tempfile.TemporaryDirectory(
            prefix="asg-delivery-", ignore_cleanup_errors=True
        ) as workspace:
            clone_path = os.path.join(workspace, "project")
            if not self.project_repository.clone_trunk(clone_path):
                return DeliveryReport([CheckResult(
                    CLONE_CHECK_NAME,
                    False,
                    f"The trunk '{self.project_repository.trunk_branch}' cannot be cloned from "
                    f"'{self.project_repository.remote_url}'; the delivered product cannot be verified"
                )])
            report = self._verify_clone(clone_path)
        self._log_report(report)
        return report

    def _verify_clone(self, clone_path: str) -> DeliveryReport:
        report = DeliveryReport([self._check_readme(clone_path)])
        checks = self._build_checks(clone_path)
        if not checks:
            report.results.append(CheckResult(
                NO_CHECKS_CHECK_NAME,
                False,
                f"The project has no {DOCKERFILE_NAME}, no test compose file "
                f"({', '.join(TEST_COMPOSE_FILE_NAMES)}) and no application compose file "
                f"({', '.join(APP_COMPOSE_FILE_NAMES)}), and no delivery_checks are configured"
            ))
            return report
        report.results.extend(self._check_app_compose_contract(clone_path))
        for check in checks:
            report.results.append(self._execute_check(check, clone_path))
        return report

    def _check_readme(self, clone_path: str) -> CheckResult:
        readme_path = os.path.join(clone_path, README_FILE_NAME)
        if not os.path.isfile(readme_path):
            return CheckResult(README_CHECK_NAME, False, f"{README_FILE_NAME} is missing")
        with open(readme_path, "r", encoding="utf-8", errors="replace") as file:
            readme = file.read().lower()
        missing = [
            requirement for requirement in self._get_readme_requirements(clone_path)
            if requirement.lower() not in readme
        ]
        if missing:
            return CheckResult(
                README_CHECK_NAME,
                False,
                f"{README_FILE_NAME} does not document: {', '.join(missing)}"
            )
        return CheckResult(README_CHECK_NAME, True)

    def _check_app_compose_contract(self, clone_path: str) -> list[CheckResult]:
        """The product must be runnable and smoke-testable with docker compose, not only testable."""
        if self.custom_commands:
            return []
        app_compose = self._find_app_compose(clone_path)
        if not app_compose:
            return [CheckResult(
                APP_COMPOSE_CHECK_NAME,
                False,
                f"The project has no compose file to run the application "
                f"({', '.join(APP_COMPOSE_FILE_NAMES)}); a user must be able to start it with "
                f"'docker compose up' and try it"
            )]
        if not self._defines_service(os.path.join(clone_path, app_compose), SMOKE_COMPOSE_SERVICE):
            return [CheckResult(
                SMOKE_SERVICE_CHECK_NAME,
                False,
                f"{app_compose} defines no '{SMOKE_COMPOSE_SERVICE}' service; it must run a smoke "
                f"test of the main features against the running application"
            )]
        return []

    @staticmethod
    def _defines_service(compose_path: str, service: str) -> bool:
        try:
            with open(compose_path, "r", encoding="utf-8") as file:
                content = yaml.safe_load(file)
        except (OSError, yaml.YAMLError):
            return False
        services = content.get("services") if isinstance(content, dict) else None
        return isinstance(services, dict) and service in services

    def _get_readme_requirements(self, clone_path: str) -> list[str]:
        requirements = []
        test_compose = self._find_test_compose(clone_path)
        if test_compose:
            requirements.append(test_compose)
        if os.path.isfile(os.path.join(clone_path, DOCKERFILE_NAME)):
            requirements.append("docker run")
        if self._find_app_compose(clone_path):
            requirements.extend(["docker compose up", SMOKE_COMPOSE_SERVICE])
        return requirements

    def _build_checks(self, clone_path: str) -> list[DeliveryCheck]:
        if self.custom_commands:
            return [
                DeliveryCheck(command, shlex.split(command)) for command in self.custom_commands
            ]
        checks = []
        if os.path.isfile(os.path.join(clone_path, DOCKERFILE_NAME)):
            checks.append(self._docker_build_check())
        test_compose = self._find_test_compose(clone_path)
        if test_compose:
            checks.append(self._compose_tests_check(test_compose))
        app_compose = self._find_app_compose(clone_path)
        if app_compose:
            checks.append(self._compose_up_check(app_compose))
            if self._defines_service(os.path.join(clone_path, app_compose), SMOKE_COMPOSE_SERVICE):
                checks.append(self._compose_smoke_check(app_compose))
        return checks

    @classmethod
    def _find_test_compose(cls, clone_path: str) -> Optional[str]:
        return cls._find_file(clone_path, TEST_COMPOSE_FILE_NAMES)

    @classmethod
    def _find_app_compose(cls, clone_path: str) -> Optional[str]:
        return cls._find_file(clone_path, APP_COMPOSE_FILE_NAMES)

    @staticmethod
    def _find_file(clone_path: str, file_names: tuple[str, ...]) -> Optional[str]:
        for file_name in file_names:
            if os.path.isfile(os.path.join(clone_path, file_name)):
                return file_name
        return None

    def _docker_build_check(self) -> DeliveryCheck:
        image = self._run_id
        return DeliveryCheck(
            f"docker build -t {image} .",
            ["docker", "build", "-t", image, "."],
            (["docker", "image", "rm", "--force", image],)
        )

    def _compose_tests_check(self, compose_file: str) -> DeliveryCheck:
        compose = self._compose_command(compose_file)
        return DeliveryCheck(
            f"docker compose -f {compose_file} run --rm {TEST_COMPOSE_SERVICE}",
            [*compose, "run", "--rm", TEST_COMPOSE_SERVICE],
            ([*compose, "down", "--volumes", "--remove-orphans"],)
        )

    def _compose_up_check(self, compose_file: str) -> DeliveryCheck:
        compose = self._compose_command(compose_file)
        return DeliveryCheck(
            f"docker compose -f {compose_file} up --build --detach --wait",
            [*compose, "up", "--build", "--detach", "--wait"],
            ([*compose, "down", "--volumes", "--remove-orphans"],)
        )

    def _compose_smoke_check(self, compose_file: str) -> DeliveryCheck:
        compose = self._compose_command(compose_file)
        return DeliveryCheck(
            f"docker compose -f {compose_file} run --rm {SMOKE_COMPOSE_SERVICE}",
            [*compose, "run", "--rm", SMOKE_COMPOSE_SERVICE],
            ([*compose, "down", "--volumes", "--remove-orphans"],)
        )

    def _compose_command(self, compose_file: str) -> list[str]:
        return ["docker", "compose", "-p", self._run_id, "-f", compose_file]

    def _execute_check(self, check: DeliveryCheck, clone_path: str) -> CheckResult:
        self.logger.log(logging.INFO, f"Delivery check: {check.name}")
        try:
            completed = self._run_command(check.command, clone_path, dict(os.environ), self.timeout)
            result = self._to_result(check, completed)
        except subprocess.TimeoutExpired:
            result = CheckResult(check.name, False, f"Timed out after {self.timeout:g} seconds")
        except OSError as error:
            result = CheckResult(check.name, False, f"Cannot run the command: {error}")
        self._run_cleanup(check, clone_path)
        return result

    @staticmethod
    def _to_result(check: DeliveryCheck, completed: subprocess.CompletedProcess) -> CheckResult:
        if completed.returncode == 0:
            return CheckResult(check.name, True)
        output = f"{completed.stdout or ''}{completed.stderr or ''}"
        return CheckResult(
            check.name,
            False,
            f"Exit code {completed.returncode}. Output tail:\n{output[-OUTPUT_TAIL_CHARACTERS:]}"
        )

    def _run_cleanup(self, check: DeliveryCheck, clone_path: str) -> None:
        for command in check.cleanup_commands:
            try:
                self._run_command(command, clone_path, dict(os.environ), self.timeout)
            except (OSError, subprocess.TimeoutExpired) as error:
                self.logger.log(logging.WARNING, f"Delivery cleanup '{' '.join(command)}' failed: {error}")

    def _log_report(self, report: DeliveryReport) -> None:
        level = logging.INFO if report.passed else logging.ERROR
        self.logger.log(level, f"Delivery verification:\n{report.describe()}")

    @staticmethod
    def _run_subprocess(
        command: list[str],
        working_directory: str,
        environment: dict[str, str],
        timeout: float
    ) -> subprocess.CompletedProcess:
        return subprocess.run(
            command,
            cwd=working_directory,
            env=environment,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False
        )
