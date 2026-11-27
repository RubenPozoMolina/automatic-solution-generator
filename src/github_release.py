import logging
import re
import subprocess
from typing import Callable, Optional

from src.project_repository import Release
from utils.log_utils import LogUtils

GITHUB_REPOSITORY_PATTERN = re.compile(r"github\.com[:/]+([^/\s]+/[^/\s]+?)(?:\.git)?/?$")
DEFAULT_RELEASE_TIMEOUT = 120

GithubCommandRunner = Callable[[list[str], float], subprocess.CompletedProcess]


class GithubReleasePublisher:
    """Publishes a pushed release tag as a GitHub release with the GitHub CLI.

    A failure never aborts the generation: the tag is already in the repository.
    """

    def __init__(
        self,
        remote_url: str,
        logger: LogUtils,
        timeout: float = DEFAULT_RELEASE_TIMEOUT,
        run_command: Optional[GithubCommandRunner] = None
    ):
        self.repository_slug = self._extract_repository_slug(remote_url)
        self.logger = logger
        self.timeout = timeout
        self._run_command = run_command or self._run_subprocess

    def is_applicable(self) -> bool:
        return self.repository_slug is not None

    def publish(self, release: Release) -> bool:
        if not self.is_applicable():
            self.logger.log(
                logging.INFO,
                f"Release {release.tag} is a Git tag only: the remote is not hosted on GitHub"
            )
            return False
        if self._is_published(release.tag):
            self.logger.log(logging.INFO, f"GitHub release {release.tag} already exists")
            return True
        completed = self._execute([
            "gh", "release", "create", release.tag,
            "--repo", self.repository_slug,
            "--verify-tag",
            "--title", release.tag,
            "--notes", release.notes
        ])
        if completed is not None and completed.returncode == 0:
            self.logger.log(logging.INFO, f"Published GitHub release {release.tag} of {self.repository_slug}")
            return True
        detail = completed.stderr.strip() if completed is not None else "GitHub CLI unavailable or timed out"
        self.logger.log(
            logging.WARNING,
            f"Tag {release.tag} was pushed but its GitHub release was not created: {detail}"
        )
        return False

    def _is_published(self, tag: str) -> bool:
        completed = self._execute(["gh", "release", "view", tag, "--repo", self.repository_slug])
        return completed is not None and completed.returncode == 0

    def _execute(self, command: list[str]) -> Optional[subprocess.CompletedProcess]:
        try:
            return self._run_command(command, self.timeout)
        except (OSError, subprocess.TimeoutExpired):
            return None

    @staticmethod
    def _extract_repository_slug(remote_url: str) -> Optional[str]:
        match = GITHUB_REPOSITORY_PATTERN.search((remote_url or "").strip())
        return match.group(1) if match else None

    @staticmethod
    def _run_subprocess(command: list[str], timeout: float) -> subprocess.CompletedProcess:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
