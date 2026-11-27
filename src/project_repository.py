import functools
import logging
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterator, Optional

from utils.log_utils import LogUtils

DEFAULT_TRUNK_BRANCH = "main"
DEFAULT_GIT_TIMEOUT = 120
REMOTE_NAME = "origin"
GITIGNORE_FILE_NAME = ".gitignore"
RELEASE_TAG_PREFIX = "v"
RELEASE_TAG_PATTERN = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?")
INITIAL_RELEASE_VERSION = (1, 0, 0)
MAX_RELEASE_NOTES = 50
BRANCH_MERGE_STAGE = 2
TRUNK_MERGE_STAGE = 3
HEAD_REFERENCE_PREFIX = "ref: refs/heads/"
TICKET_BRANCH_PREFIX = "ticket/"
GITIGNORE_ENTRIES = (
    "tasks/",
    "prd.md",
    ".prd-interview.sha256",
    ".generator-contract.sha256",
    "uat-report.json",
    "node_modules/",
    "*.log",
    "*.pid",
    "*-out.txt",
    "*-err.txt",
    "*.out",
    "*.tmp",
    "*.deb",
    ".ticket-*.json",
    "test-results/",
    "qa-artifacts/",
    "dist/",
    "build/",
    "coverage/",
)
ORCHESTRATOR_PATHS = (
    "tasks",
    "prd.md",
    ".prd-interview.sha256",
    ".generator-contract.sha256",
    "uat-report.json",
)
GIT_IDENTITY = ("-c", "user.name=ASG", "-c", "user.email=asg@localhost")
GIT_ENVIRONMENT = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new",
}


def protecting_orchestrator_files(method: Callable) -> Callable:
    """Restores the orchestrator files after a Git operation that may rewrite the working tree."""

    @functools.wraps(method)
    def wrapper(self: "ProjectRepository", *arguments, **keyword_arguments):
        with self._preserved_orchestrator_files():
            return method(self, *arguments, **keyword_arguments)

    return wrapper


@dataclass(frozen=True)
class Release:
    tag: str
    notes: str


class ProjectRepository:
    """Prepares the generated project as a trunk-based Git repository and publishes it.

    Each ticket works on a short-lived branch that is merged into the trunk once it is done.
    """

    def __init__(
        self,
        project_path: str,
        remote_url: Optional[str],
        logger: LogUtils,
        trunk_branch: Optional[str] = None,
        timeout: float = DEFAULT_GIT_TIMEOUT
    ):
        self.project_path = project_path
        self.remote_url = (remote_url or "").strip()
        self.logger = logger
        self.trunk_branch = trunk_branch or DEFAULT_TRUNK_BRANCH
        self.is_trunk_configured = bool(trunk_branch)
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.remote_url)

    def prepare(self) -> bool:
        """Initializes the repository and its remote. Returns False when it cannot be used."""
        if not self.is_configured():
            return False
        os.makedirs(self.project_path, exist_ok=True)
        if not self._is_initialized() and not self._run("init", "--initial-branch", self.trunk_branch):
            return False
        self._ensure_gitignore()
        if not self._ensure_remote():
            return False
        self._adopt_remote_default_branch()
        return True

    def get_agent_instructions(self, ticket_id: Optional[str] = None) -> str:
        if not self.is_configured():
            return ""
        instructions = (
            f"Version control: the project is the Git repository {self.remote_url} and "
            f"follows trunk-based development with the trunk branch '{self.trunk_branch}'. "
            f"Follow the trunk-based-development skill. "
        )
        if ticket_id is None:
            return instructions + "Integrate small commits and push them as soon as your phase is complete."
        branch = self.get_ticket_branch(ticket_id)
        return (
            f"{instructions}The project is already checked out on the short-lived branch '{branch}' "
            f"for this ticket: commit small, meaningful changes on it and do not switch branches. "
            f"Never push to or commit on '{self.trunk_branch}': the orchestrator pushes '{branch}' "
            f"after each phase and merges it into '{self.trunk_branch}' only when the ticket is done."
        )

    @staticmethod
    def get_ticket_branch(ticket_id: str) -> str:
        safe_id = re.sub(r"[^A-Za-z0-9._-]+", "-", str(ticket_id))
        safe_id = re.sub(r"\.{2,}", ".", safe_id).strip("-.") or "ticket"
        return f"{TICKET_BRANCH_PREFIX}{safe_id}"

    @protecting_orchestrator_files
    def start_ticket(self, ticket_id: str) -> bool:
        """Checks out the short-lived branch of the ticket, creating it from the trunk."""
        if not self.is_configured():
            return False
        if not self._is_initialized() and not self.prepare():
            return False
        return self._switch_to_branch(self.get_ticket_branch(ticket_id))

    @protecting_orchestrator_files
    def publish(self, ticket_id: str, message: str, integrate: bool = False) -> bool:
        """Commits pending changes to the ticket branch and pushes it. Never raises.

        With `integrate`, the branch is then rebased onto the trunk, fast-forwarded into it and
        deleted. The trunk only ever receives finished tickets.
        """
        if not self.is_configured():
            return False
        if not self._is_initialized() and not self.prepare():
            return False
        branch = self.get_ticket_branch(ticket_id)
        if not self._switch_to_branch(branch) or not self._commit(message):
            return False
        if not self._push_branch(branch):
            return False
        return self._integrate_into_trunk(branch) if integrate else True

    def _switch_to_branch(self, branch: str) -> bool:
        current_branch = self._read("symbolic-ref", "--short", "HEAD")
        if current_branch == branch:
            return True
        if current_branch and current_branch != self.trunk_branch:
            self._commit(f"WIP: unfinished work left on {current_branch}")
        if self._ref_exists(f"refs/heads/{branch}"):
            return self._run("checkout", branch)
        if self._has_remote_branch(branch) and self._run("fetch", REMOTE_NAME, branch):
            start_point = f"{REMOTE_NAME}/{branch}"
        else:
            start_point = self._get_trunk_start_point()
        self._discard_untracked_gitignore()
        created = self._run("checkout", "-b", branch, *([start_point] if start_point else []))
        self._ensure_gitignore()
        return created

    def _get_trunk_start_point(self) -> Optional[str]:
        if self._has_remote_branch() and self._run("fetch", REMOTE_NAME, self.trunk_branch):
            return f"{REMOTE_NAME}/{self.trunk_branch}"
        if not self._ref_exists(f"refs/heads/{self.trunk_branch}"):
            self._bootstrap_trunk()
        if self._ref_exists(f"refs/heads/{self.trunk_branch}"):
            return self.trunk_branch
        return None

    def _bootstrap_trunk(self) -> None:
        """Creates the first trunk commit (only `.gitignore`) so every ticket branches from it."""
        if self._read("symbolic-ref", "--short", "HEAD") != self.trunk_branch:
            return
        if not self._run("add", GITIGNORE_FILE_NAME, log_failure=False):
            return
        if self._run(*GIT_IDENTITY, "commit", "--message", "Initialize trunk"):
            self._run("push", "--set-upstream", REMOTE_NAME, self.trunk_branch)

    @contextmanager
    def _preserved_orchestrator_files(self) -> Iterator[None]:
        """Keeps the tickets and the PRD safe from branches that track them.

        When an agent commits them and a later commit untracks them, switching or rebasing
        replays the deletion on disk, and the orchestrator loses its state.
        """
        with tempfile.TemporaryDirectory(prefix="asg-orchestrator-files-") as backup_path:
            saved_paths = [
                name for name in ORCHESTRATOR_PATHS
                if self._copy(os.path.join(self.project_path, name), os.path.join(backup_path, name))
            ]
            try:
                yield
            finally:
                for name in saved_paths:
                    self._copy(os.path.join(backup_path, name), os.path.join(self.project_path, name))

    @staticmethod
    def _copy(source: str, destination: str) -> bool:
        if os.path.isdir(source):
            shutil.copytree(source, destination, dirs_exist_ok=True)
            return True
        if os.path.isfile(source):
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.copy2(source, destination)
            return True
        return False

    def _ref_exists(self, reference: str) -> bool:
        return self._run("rev-parse", "--verify", "--quiet", reference, log_failure=False)

    def _commit(self, message: str) -> bool:
        self._ensure_gitignore()
        self._untrack_ignored_files()
        if not self._run("add", "--all"):
            return False
        if self._run("diff", "--cached", "--quiet", log_failure=False):
            self.logger.log(logging.DEBUG, "No changes to commit in the project repository")
            return True
        return self._run(*GIT_IDENTITY, "commit", "--message", message)

    def _push_branch(self, branch: str) -> bool:
        if not self._ref_exists(f"refs/heads/{branch}"):
            self.logger.log(logging.DEBUG, f"Branch '{branch}' has no commits to push yet")
            return True
        pushed = self._run("push", "--set-upstream", REMOTE_NAME, branch)
        if pushed:
            self.logger.log(logging.INFO, f"Pushed branch '{branch}' to {self.remote_url}")
        return pushed

    def _integrate_into_trunk(self, branch: str) -> bool:
        if not self._ref_exists(f"refs/heads/{branch}"):
            return True
        if self._has_remote_branch() and not self._rebase_onto_remote_trunk():
            return False
        if not self._run("push", REMOTE_NAME, f"{branch}:{self.trunk_branch}"):
            return False
        self._run("checkout", "-B", self.trunk_branch, branch)
        self._run("branch", "--set-upstream-to", f"{REMOTE_NAME}/{self.trunk_branch}", log_failure=False)
        self._run("branch", "-D", branch, log_failure=False)
        self._run("push", REMOTE_NAME, "--delete", branch, log_failure=False)
        self.logger.log(
            logging.INFO,
            f"Merged '{branch}' into trunk '{self.trunk_branch}' of {self.remote_url}"
        )
        return True

    def _rebase_onto_remote_trunk(self) -> bool:
        if not self._run("fetch", REMOTE_NAME, self.trunk_branch):
            return False
        remote_trunk = f"{REMOTE_NAME}/{self.trunk_branch}"
        if self._run("merge-base", "--is-ancestor", remote_trunk, "HEAD", log_failure=False):
            return True
        if self._run("rebase", remote_trunk):
            return True
        self._run("rebase", "--abort", log_failure=False)
        return False

    def get_unintegrated_branches(self) -> list[str]:
        """Lists the ticket branches, local or remote, that still exist because they were not merged."""
        if not self.is_configured() or not self._is_initialized():
            return []
        self._run("fetch", "--prune", REMOTE_NAME, log_failure=False)
        references = self._read(
            "for-each-ref", "--format=%(refname)",
            f"refs/heads/{TICKET_BRANCH_PREFIX}", f"refs/remotes/{REMOTE_NAME}/{TICKET_BRANCH_PREFIX}"
        )
        branches = set()
        for reference in (references or "").splitlines():
            branches.add(re.sub(rf"^refs/(heads|remotes/{REMOTE_NAME})/", "", reference))
        return sorted(branches)

    @protecting_orchestrator_files
    def start_conflict_resolution(self, ticket_id: str) -> Optional[list[str]]:
        """Merges the remote trunk into the ticket branch and leaves the conflicts for an agent.

        Returns the conflicted files (empty when the merge was clean) or None when git failed.
        """
        if not self.is_configured():
            return None
        if not self._is_initialized() and not self.prepare():
            return None
        self._run("rebase", "--abort", log_failure=False)
        self._run("merge", "--abort", log_failure=False)
        branch = self.get_ticket_branch(ticket_id)
        if not self._switch_to_branch(branch) or not self._commit(f"WIP: unfinished work left on {branch}"):
            return None
        if not self._run("fetch", REMOTE_NAME, self.trunk_branch):
            return None
        merged = self._run(
            *GIT_IDENTITY, "merge", "--no-edit", f"{REMOTE_NAME}/{self.trunk_branch}",
            log_failure=False
        )
        if merged:
            return []
        conflicted_files = self._read("diff", "--name-only", "--diff-filter=U")
        if not conflicted_files:
            self._run("merge", "--abort", log_failure=False)
            self.logger.log(logging.WARNING, f"Could not merge trunk into '{branch}'")
            return None
        conflicted_paths = self._merge_gitignore_conflict(conflicted_files.splitlines())
        return self._drop_ignored_conflicts(conflicted_paths)

    def _merge_gitignore_conflict(self, conflicted_files: list[str]) -> list[str]:
        """Resolves a `.gitignore` conflict by keeping the entries of both sides.

        The orchestrator owns this file, so an agent is never asked to merge it.
        """
        if GITIGNORE_FILE_NAME not in conflicted_files:
            return conflicted_files
        branch_entries = self._read_merge_stage(GITIGNORE_FILE_NAME, BRANCH_MERGE_STAGE)
        trunk_entries = self._read_merge_stage(GITIGNORE_FILE_NAME, TRUNK_MERGE_STAGE)
        if branch_entries is None or trunk_entries is None:
            return conflicted_files
        merged_entries = [*trunk_entries, *(entry for entry in branch_entries if entry not in trunk_entries)]
        with open(os.path.join(self.project_path, GITIGNORE_FILE_NAME), "w", encoding="utf-8") as file:
            file.write("\n".join(merged_entries) + "\n")
        self._ensure_gitignore()
        if not self._run("add", GITIGNORE_FILE_NAME):
            return conflicted_files
        return [path for path in conflicted_files if path != GITIGNORE_FILE_NAME]

    def _read_merge_stage(self, path: str, stage: int) -> Optional[list[str]]:
        completed = self._execute(("show", f":{stage}:{path}"))
        if completed is None or completed.returncode != 0:
            return None
        return completed.stdout.splitlines()

    def _drop_ignored_conflicts(self, conflicted_files: list[str]) -> list[str]:
        """Untracks conflicting files that `.gitignore` excludes (build output) instead of merging them."""
        completed = self._execute(
            ("check-ignore", "-z", "--no-index", "--stdin"),
            input_text="\0".join(conflicted_files)
        )
        ignored_files = [path for path in (completed.stdout.split("\0") if completed else []) if path]
        if ignored_files:
            self._execute(
                ("rm", "--cached", "--quiet", "--force", "--ignore-unmatch", "--", *ignored_files)
            )
        return [path for path in conflicted_files if path not in ignored_files]

    def find_conflict_markers(self, files: list[str]) -> list[str]:
        """Returns the files that still contain Git conflict markers."""
        if not files:
            return []
        output = self._read(
            "grep", "--no-index", "-lE", "-e", r"^(<{7}|>{7})( |$)", "--", *files
        )
        return output.splitlines() if output else []

    @protecting_orchestrator_files
    def finish_conflict_resolution(self, ticket_id: str, files: list[str]) -> bool:
        """Concludes the merge started by `start_conflict_resolution` once no markers remain."""
        remaining = self.find_conflict_markers(files)
        if remaining:
            self.logger.log(
                logging.WARNING,
                f"Conflict markers remain in {', '.join(remaining)} for ticket {ticket_id}"
            )
            return False
        self._ensure_gitignore()
        self._untrack_ignored_files()
        if not self._run("add", "--all"):
            return False
        if self._run("rev-parse", "--quiet", "--verify", "MERGE_HEAD", log_failure=False):
            return self._run(*GIT_IDENTITY, "commit", "--no-edit")
        return self._commit(f"{ticket_id}: resolve conflicts with {self.trunk_branch}")

    @protecting_orchestrator_files
    def abort_conflict_resolution(self) -> None:
        self._run("merge", "--abort", log_failure=False)

    def clone_trunk(self, destination: str) -> bool:
        """Clones the trunk from the remote, as anyone downloading the project would."""
        if not self.is_configured():
            return False
        return self._run(
            "clone", "--quiet", "--branch", self.trunk_branch, "--single-branch",
            self.remote_url, destination
        )

    def detect_remote_default_branch(self) -> Optional[str]:
        """Returns the default branch of the remote, or None when it has none or is unreachable."""
        output = self._read("ls-remote", "--symref", REMOTE_NAME, "HEAD")
        for line in (output or "").splitlines():
            if line.startswith(HEAD_REFERENCE_PREFIX):
                return line[len(HEAD_REFERENCE_PREFIX):].split("\t")[0].strip() or None
        return None

    def release_trunk(self, version: Optional[str] = None) -> Optional[Release]:
        """Tags the remote trunk tip as a release and pushes the tag. Never raises.

        The tag lands on the commit that delivery verification cloned. Without `version`, the
        first release is 1.0.0 and later ones bump the minor number. A trunk tip that is already
        released keeps its tag, so repeated runs do not create duplicate releases.
        """
        if not self.is_configured() or not self._is_initialized():
            return None
        if not self._run("fetch", "--tags", REMOTE_NAME, self.trunk_branch):
            return None
        commit = self._read("rev-parse", f"{REMOTE_NAME}/{self.trunk_branch}")
        if commit is None:
            return None
        released_tag = self._find_release_tag_at(commit)
        if released_tag:
            self.logger.log(logging.INFO, f"Trunk '{self.trunk_branch}' is already released as {released_tag}")
            previous_tag = self._find_previous_release_tag(released_tag)
            return Release(released_tag, self._build_release_notes(commit, previous_tag))
        previous_tag = self._find_previous_release_tag()
        tag = self._resolve_release_tag(version, previous_tag)
        if tag is None:
            return None
        notes = self._build_release_notes(commit, previous_tag)
        if not self._run(*GIT_IDENTITY, "tag", "--annotate", "--message", f"Release {tag}\n\n{notes}", tag, commit):
            return None
        if not self._run("push", REMOTE_NAME, tag):
            self._run("tag", "--delete", tag, log_failure=False)
            return None
        self.logger.log(logging.INFO, f"Released {tag} on trunk '{self.trunk_branch}' of {self.remote_url}")
        return Release(tag, notes)

    def _resolve_release_tag(
        self, version: Optional[str], previous_tag: Optional[str]
    ) -> Optional[str]:
        if version:
            tag = version if version.startswith(RELEASE_TAG_PREFIX) else f"{RELEASE_TAG_PREFIX}{version}"
            if RELEASE_TAG_PATTERN.fullmatch(tag):
                return tag
            self.logger.log(logging.WARNING, f"Invalid release version '{version}'; expected X.Y.Z")
            return None
        if previous_tag is None:
            major, minor, patch = INITIAL_RELEASE_VERSION
        else:
            major, minor, _ = self._parse_release_tag(previous_tag)
            minor, patch = minor + 1, 0
        return f"{RELEASE_TAG_PREFIX}{major}.{minor}.{patch}"

    @staticmethod
    def _parse_release_tag(tag: str) -> tuple[int, int, int]:
        match = RELEASE_TAG_PATTERN.fullmatch(tag)
        return int(match.group(1)), int(match.group(2)), int(match.group(3))

    def _list_release_tags(self, *arguments: str) -> list[str]:
        output = self._read("tag", "--list", f"{RELEASE_TAG_PREFIX}[0-9]*", "--sort=-version:refname", *arguments)
        return [tag for tag in (output or "").splitlines() if RELEASE_TAG_PATTERN.fullmatch(tag)]

    def _find_release_tag_at(self, commit: str) -> Optional[str]:
        return next(iter(self._list_release_tags("--points-at", commit)), None)

    def _find_previous_release_tag(self, excluded_tag: Optional[str] = None) -> Optional[str]:
        tags = [tag for tag in self._list_release_tags() if tag != excluded_tag]
        return tags[0] if tags else None

    def _build_release_notes(self, commit: str, previous_tag: Optional[str]) -> str:
        revision_range = f"{previous_tag}..{commit}" if previous_tag else commit
        subjects = self._read(
            "log", "--no-merges", f"--max-count={MAX_RELEASE_NOTES}", "--format=- %s", revision_range
        )
        return subjects or "Initial release."

    def _adopt_remote_default_branch(self) -> None:
        remote_default_branch = self.detect_remote_default_branch()
        if remote_default_branch is None:
            self.logger.log(
                logging.DEBUG,
                f"Remote has no default branch yet; using trunk '{self.trunk_branch}'"
            )
            return
        if remote_default_branch == self.trunk_branch:
            return
        if self.is_trunk_configured:
            self.logger.log(
                logging.WARNING,
                f"Remote default branch is '{remote_default_branch}' but the configured trunk is "
                f"'{self.trunk_branch}'; keeping the configured trunk"
            )
            return
        self.logger.log(
            logging.INFO,
            f"Using the remote default branch '{remote_default_branch}' as trunk"
        )
        self.trunk_branch = remote_default_branch

    def _has_remote_branch(self, branch: Optional[str] = None) -> bool:
        return self._run(
            "ls-remote", "--exit-code", "--heads", REMOTE_NAME, branch or self.trunk_branch,
            log_failure=False
        )

    def _is_initialized(self) -> bool:
        return os.path.isdir(os.path.join(self.project_path, ".git"))

    def _ensure_remote(self) -> bool:
        current_url = self._read("remote", "get-url", REMOTE_NAME)
        if current_url is None:
            return self._run("remote", "add", REMOTE_NAME, self.remote_url)
        if current_url != self.remote_url:
            return self._run("remote", "set-url", REMOTE_NAME, self.remote_url)
        return True

    def _discard_untracked_gitignore(self) -> None:
        """Removes the generated `.gitignore` when the trunk brings its own, which would clash on checkout."""
        path = os.path.join(self.project_path, GITIGNORE_FILE_NAME)
        is_tracked = self._run("ls-files", "--error-unmatch", GITIGNORE_FILE_NAME, log_failure=False)
        if os.path.isfile(path) and not is_tracked:
            os.remove(path)

    def _ensure_gitignore(self) -> None:
        path = os.path.join(self.project_path, GITIGNORE_FILE_NAME)
        existing_entries = set()
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as file:
                existing_entries = {line.strip() for line in file}
        missing_entries = [entry for entry in GITIGNORE_ENTRIES if entry not in existing_entries]
        if not missing_entries:
            return
        with open(path, "a", encoding="utf-8") as file:
            file.write("\n".join(missing_entries) + "\n")

    def _untrack_ignored_files(self) -> None:
        """Removes from the index the files that are tracked although `.gitignore` excludes them."""
        ignored_files = self._read("ls-files", "-z", "--cached", "--ignored", "--exclude-standard")
        if not ignored_files:
            return
        self.logger.log(
            logging.WARNING,
            f"Untracking {len(ignored_files.strip(chr(0)).split(chr(0)))} ignored files "
            f"(for example node_modules) from the project repository"
        )
        self._execute(
            ("rm", "--cached", "--quiet", "--ignore-unmatch", "--pathspec-from-file=-", "--pathspec-file-nul"),
            input_text=ignored_files
        )

    def _run(self, *arguments: str, log_failure: bool = True) -> bool:
        completed = self._execute(arguments)
        if completed is not None and completed.returncode == 0:
            return True
        if log_failure:
            detail = completed.stderr.strip() if completed is not None else "timeout or git missing"
            self.logger.log(
                logging.WARNING,
                f"git {' '.join(arguments[:3])} failed in {self.project_path}: {detail}"
            )
        return False

    def _read(self, *arguments: str) -> Optional[str]:
        completed = self._execute(arguments)
        if completed is None or completed.returncode != 0:
            return None
        return completed.stdout.strip()

    def _execute(
        self,
        arguments: tuple[str, ...],
        input_text: Optional[str] = None
    ) -> Optional[subprocess.CompletedProcess]:
        try:
            return subprocess.run(
                ["git", *arguments],
                cwd=self.project_path,
                env={**os.environ, **GIT_ENVIRONMENT},
                input=input_text,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
