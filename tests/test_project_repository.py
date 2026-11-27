import subprocess
from pathlib import Path

import pytest

from src.project_repository import ProjectRepository


def run_git(directory, *arguments):
    return subprocess.run(
        ["git", *arguments], cwd=directory, capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def remote(tmp_path):
    remote_path = tmp_path / "remote.git"
    run_git(tmp_path, "init", "--bare", "--initial-branch", "main", str(remote_path))
    return remote_path


@pytest.fixture
def project_path(tmp_path):
    return tmp_path / "project"


@pytest.fixture
def project_repository(project_path, remote, logger):
    return ProjectRepository(str(project_path), str(remote), logger)


def test_is_not_configured_without_remote_url(project_path, logger):
    repository = ProjectRepository(str(project_path), None, logger)

    assert repository.is_configured() is False
    assert repository.get_agent_instructions() == ""
    assert repository.prepare() is False
    assert repository.publish("TASK-001", "message") is False
    assert not project_path.exists()


def test_prepare_initializes_repository_with_remote_and_gitignore(
    project_repository, project_path, remote
):
    assert project_repository.prepare() is True

    assert run_git(project_path, "remote", "get-url", "origin") == str(remote)
    assert "node_modules/" in (project_path / ".gitignore").read_text(encoding="utf-8")


def test_prepare_is_idempotent_and_updates_remote_url(project_path, remote, logger, tmp_path):
    ProjectRepository(str(project_path), "git@example.com:old/repo.git", logger).prepare()
    ProjectRepository(str(project_path), str(remote), logger).prepare()
    ProjectRepository(str(project_path), str(remote), logger).prepare()

    assert run_git(project_path, "remote", "get-url", "origin") == str(remote)
    gitignore_lines = (project_path / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert len(gitignore_lines) == len(set(gitignore_lines))


def test_agent_instructions_mention_repository_and_skill(project_repository, remote):
    instructions = project_repository.get_agent_instructions()

    assert str(remote) in instructions
    assert "trunk-based-development" in instructions
    assert "'main'" in instructions


def write_and_publish(repository, project_path, ticket_id, file_name, integrate=False):
    repository.start_ticket(ticket_id)
    (project_path / file_name).write_text(file_name, encoding="utf-8")
    return repository.publish(ticket_id, f"{ticket_id}: add {file_name}", integrate=integrate)


def list_branches(remote):
    return run_git(remote, "branch", "--format=%(refname:short)").splitlines()


def test_get_ticket_branch_is_sanitized():
    assert ProjectRepository.get_ticket_branch("TASK-001") == "ticket/TASK-001"
    assert ProjectRepository.get_ticket_branch("TASK 1/../x") == "ticket/TASK-1-.-x"


def test_agent_instructions_for_ticket_forbid_pushing_to_trunk(project_repository):
    instructions = project_repository.get_agent_instructions("TASK-001")

    assert "'ticket/TASK-001'" in instructions
    assert "Never push to or commit on 'main'" in instructions


def test_publish_pushes_ticket_branch_and_leaves_trunk_untouched(
    project_repository, project_path, remote
):
    project_repository.prepare()

    assert write_and_publish(project_repository, project_path, "TASK-001", "index.html") is True

    assert sorted(list_branches(remote)) == ["main", "ticket/TASK-001"]
    assert run_git(remote, "ls-tree", "--name-only", "main") == ".gitignore"
    assert run_git(remote, "log", "main..ticket/TASK-001", "--format=%s") == "TASK-001: add index.html"


def test_publish_integrates_into_trunk_only_when_requested_and_deletes_branch(
    project_repository, project_path, remote
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt")
    project_repository.start_ticket("TASK-001")
    (project_path / "b.txt").write_text("b", encoding="utf-8")

    assert project_repository.publish("TASK-001", "TASK-001: add b", integrate=True) is True

    assert list_branches(remote) == ["main"]
    files = run_git(remote, "ls-tree", "--name-only", "main").splitlines()
    assert sorted(files) == [".gitignore", "a.txt", "b.txt"]
    assert run_git(project_path, "branch", "--show-current") == "main"
    assert "ticket/TASK-001" not in run_git(project_path, "branch", "--format=%(refname:short)")


def test_publish_without_changes_does_not_create_empty_commit(
    project_repository, project_path, remote
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "index.html")

    assert project_repository.publish("TASK-001", "second") is True

    assert run_git(remote, "rev-list", "--count", "main..ticket/TASK-001") == "1"


def test_tickets_work_on_separate_branches_created_from_the_trunk(
    project_repository, project_path, remote
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)

    write_and_publish(project_repository, project_path, "TASK-002", "b.txt")

    assert run_git(remote, "ls-tree", "--name-only", "ticket/TASK-002").splitlines() == [
        ".gitignore", "a.txt", "b.txt"
    ]
    assert run_git(remote, "ls-tree", "--name-only", "main").splitlines() == [".gitignore", "a.txt"]


def test_unfinished_work_is_kept_on_its_branch_when_switching_tickets(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("TASK-001")
    (project_path / "unfinished.txt").write_text("wip", encoding="utf-8")

    project_repository.start_ticket("TASK-002")

    assert not (project_path / "unfinished.txt").exists()
    assert "unfinished.txt" in run_git(project_path, "ls-tree", "--name-only", "ticket/TASK-001")


def test_integration_rebases_on_top_of_remote_trunk_changes(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)
    project_repository.start_ticket("TASK-002")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    (colleague / "b.txt").write_text("b", encoding="utf-8")
    run_git(colleague, "add", "b.txt")
    run_git(colleague, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-m", "add b")
    run_git(colleague, "push", "origin", "main")
    (project_path / "c.txt").write_text("c", encoding="utf-8")

    assert project_repository.publish("TASK-002", "add c", integrate=True) is True

    files = run_git(remote, "ls-tree", "--name-only", "main").splitlines()
    assert sorted(files) == [".gitignore", "a.txt", "b.txt", "c.txt"]
    assert run_git(remote, "rev-list", "--merges", "--count", "main") == "0"


def test_integration_with_conflict_keeps_branch_and_trunk_unchanged(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)
    project_repository.start_ticket("TASK-002")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    (colleague / "a.txt").write_text("changed by colleague", encoding="utf-8")
    run_git(colleague, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-am", "edit a")
    run_git(colleague, "push", "origin", "main")
    trunk_head = run_git(remote, "rev-parse", "main")
    (project_path / "a.txt").write_text("changed by ticket", encoding="utf-8")

    assert project_repository.publish("TASK-002", "edit a", integrate=True) is False

    assert run_git(remote, "rev-parse", "main") == trunk_head
    assert "ticket/TASK-002" in list_branches(remote)


def test_publish_returns_false_when_remote_is_unreachable(project_path, logger, tmp_path):
    repository = ProjectRepository(str(project_path), str(tmp_path / "missing.git"), logger)
    repository.prepare()

    assert write_and_publish(repository, project_path, "TASK-001", "a.txt") is False


@pytest.fixture
def remote_with_master(tmp_path):
    remote_path = tmp_path / "remote-master.git"
    run_git(tmp_path, "init", "--bare", "--initial-branch", "master", str(remote_path))
    seed = tmp_path / "seed"
    run_git(tmp_path, "clone", str(remote_path), str(seed))
    (seed / "README.md").write_text("seed", encoding="utf-8")
    run_git(seed, "add", "README.md")
    run_git(seed, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-m", "seed")
    run_git(seed, "push", "origin", "HEAD:master")
    return remote_path


def test_detect_remote_default_branch_returns_none_for_empty_remote(project_repository, remote):
    project_repository.prepare()

    assert project_repository.detect_remote_default_branch() is None
    assert project_repository.trunk_branch == "main"


def test_prepare_adopts_remote_default_branch_when_trunk_is_not_configured(
    project_path, remote_with_master, logger
):
    repository = ProjectRepository(str(project_path), str(remote_with_master), logger)

    repository.prepare()

    assert repository.detect_remote_default_branch() == "master"
    assert repository.trunk_branch == "master"
    assert "'master'" in repository.get_agent_instructions()


def test_prepare_keeps_configured_trunk_when_it_differs_from_remote_default(
    project_path, remote_with_master, logger
):
    repository = ProjectRepository(str(project_path), str(remote_with_master), logger, "develop")

    repository.prepare()

    assert repository.trunk_branch == "develop"


def test_integration_reaches_remote_default_branch_without_creating_another_trunk(
    project_path, remote_with_master, logger
):
    repository = ProjectRepository(str(project_path), str(remote_with_master), logger)
    repository.prepare()

    assert write_and_publish(repository, project_path, "TASK-001", "index.html", integrate=True)

    assert list_branches(remote_with_master) == ["master"]
    files = run_git(remote_with_master, "ls-tree", "--name-only", "master").splitlines()
    assert "index.html" in files and "README.md" in files


def create_node_modules(project_path):
    package_directory = project_path / "node_modules" / "left-pad"
    package_directory.mkdir(parents=True)
    (package_directory / "index.js").write_text("module.exports = 1", encoding="utf-8")
    nested_directory = project_path / "e2e" / "node_modules" / "nested"
    nested_directory.mkdir(parents=True)
    (nested_directory / "index.js").write_text("module.exports = 2", encoding="utf-8")


def list_tracked_files(remote, branch):
    return run_git(remote, "ls-tree", "-r", "--name-only", branch).splitlines()


def test_publish_ignores_node_modules_when_agent_rewrites_gitignore_with_a_typo(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    (project_path / ".gitignore").write_text(".node_modules/\ndist/\n", encoding="utf-8")
    create_node_modules(project_path)
    (project_path / "package.json").write_text("{}", encoding="utf-8")

    assert project_repository.publish("S-001", "S-001: scaffold") is True

    tracked_files = list_tracked_files(remote, "ticket/S-001")
    assert "package.json" in tracked_files
    assert not [path for path in tracked_files if "node_modules" in path]


def test_publish_ignores_node_modules_when_agent_deletes_gitignore(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    (project_path / ".gitignore").unlink()
    create_node_modules(project_path)

    assert project_repository.publish("S-001", "S-001: scaffold") is True

    assert not [path for path in list_tracked_files(remote, "ticket/S-001") if "node_modules" in path]


def create_orchestrator_files(project_path):
    (project_path / "tasks").mkdir()
    (project_path / "tasks" / "story-S-007.json").write_text("{}", encoding="utf-8")
    (project_path / "prd.md").write_text("# PRD", encoding="utf-8")


def test_orchestrator_files_stay_on_disk_when_switching_between_tickets(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    create_orchestrator_files(project_path)
    (project_path / "index.html").write_text("<html></html>", encoding="utf-8")

    assert project_repository.publish("S-001", "S-001: scaffold") is True
    project_repository.start_ticket("S-007")

    assert (project_path / "tasks" / "story-S-007.json").exists()
    assert (project_path / "prd.md").exists()
    tracked_files = list_tracked_files(remote, "ticket/S-001")
    assert "index.html" in tracked_files
    assert "prd.md" not in tracked_files
    assert not [path for path in tracked_files if path.startswith("tasks/")]


def test_orchestrator_files_survive_integration_when_an_agent_committed_them(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "S-001", "a.txt", integrate=True)
    project_repository.start_ticket("S-002")
    create_orchestrator_files(project_path)
    (project_path / ".gitignore").write_text("", encoding="utf-8")
    run_git(project_path, "add", "--all")
    run_git(project_path, "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-m", "track them")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    (colleague / "b.txt").write_text("b", encoding="utf-8")
    run_git(colleague, "add", "b.txt")
    run_git(colleague, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-m", "add b")
    run_git(colleague, "push", "origin", "main")
    (project_path / "c.txt").write_text("c", encoding="utf-8")

    assert project_repository.publish("S-002", "S-002: add c", integrate=True) is True

    assert (project_path / "tasks" / "story-S-007.json").read_text(encoding="utf-8") == "{}"
    assert (project_path / "prd.md").read_text(encoding="utf-8") == "# PRD"
    tracked_files = list_tracked_files(remote, "main")
    assert "c.txt" in tracked_files
    assert "prd.md" not in tracked_files


def test_publish_untracks_ignored_files_that_were_already_committed(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    create_node_modules(project_path)
    (project_path / ".gitignore").write_text("", encoding="utf-8")
    run_git(project_path, "add", "--all", "--force")
    run_git(project_path, "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-m", "oops")
    (project_path / "package.json").write_text("{}", encoding="utf-8")

    assert project_repository.publish("S-001", "S-001: fix") is True

    tracked_files = list_tracked_files(remote, "ticket/S-001")
    assert "package.json" in tracked_files
    assert not [path for path in tracked_files if "node_modules" in path]
    assert (project_path / "node_modules" / "left-pad" / "index.js").exists()


PROCESS_OUTPUT_FILES = ("app3-out.txt", "server-err.txt", "run.out", "scratch.tmp")


def create_process_output(project_path):
    for file_name in PROCESS_OUTPUT_FILES:
        (project_path / file_name).write_text("output", encoding="utf-8")


def test_publish_never_tracks_redirected_process_output(project_repository, project_path, remote):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    create_process_output(project_path)
    (project_path / "package.json").write_text("{}", encoding="utf-8")

    assert project_repository.publish("S-001", "S-001: scaffold") is True

    tracked_files = list_tracked_files(remote, "ticket/S-001")
    assert "package.json" in tracked_files
    assert not set(PROCESS_OUTPUT_FILES) & set(tracked_files)


def test_publish_untracks_process_output_that_was_already_committed(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    (project_path / ".gitignore").write_text("", encoding="utf-8")
    create_process_output(project_path)
    run_git(project_path, "add", "--all")
    run_git(project_path, "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-m", "oops")

    assert project_repository.publish("S-001", "S-001: cleanup") is True

    assert not set(PROCESS_OUTPUT_FILES) & set(list_tracked_files(remote, "ticket/S-001"))
    assert (project_path / "app3-out.txt").exists()


BUILD_OUTPUT_DIRECTORIES = ("dist", "build", "coverage")


def create_build_output(project_path):
    for directory in BUILD_OUTPUT_DIRECTORIES:
        (project_path / directory / "assets").mkdir(parents=True)
        (project_path / directory / "assets" / "index-abc123.js").write_text("1", encoding="utf-8")


def list_build_output(tracked_files):
    return [path for path in tracked_files if path.split("/")[0] in BUILD_OUTPUT_DIRECTORIES]


def test_publish_never_tracks_build_output(project_repository, project_path, remote):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    create_build_output(project_path)
    (project_path / "package.json").write_text("{}", encoding="utf-8")

    assert project_repository.publish("S-001", "S-001: scaffold") is True

    tracked_files = list_tracked_files(remote, "ticket/S-001")
    assert "package.json" in tracked_files
    assert not list_build_output(tracked_files)


def test_publish_untracks_build_output_that_was_already_committed(
    project_repository, project_path, remote
):
    project_repository.prepare()
    project_repository.start_ticket("S-001")
    create_build_output(project_path)
    (project_path / ".gitignore").write_text("", encoding="utf-8")
    run_git(project_path, "add", "--all", "--force")
    run_git(project_path, "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-m", "oops")
    (project_path / "package.json").write_text("{}", encoding="utf-8")

    assert project_repository.publish("S-001", "S-001: fix") is True

    assert not list_build_output(list_tracked_files(remote, "ticket/S-001"))
    assert (project_path / "dist" / "assets" / "index-abc123.js").exists()


def test_start_ticket_on_fresh_project_when_remote_trunk_already_has_gitignore(
    project_repository, project_path, remote, tmp_path
):
    seed_path = tmp_path / "seed"
    run_git(tmp_path, "clone", str(remote), str(seed_path))
    run_git(seed_path, "checkout", "-b", "main")
    (seed_path / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    run_git(seed_path, "add", "--all")
    run_git(seed_path, "-c", "user.name=seed", "-c", "user.email=seed@example.com", "commit", "-m", "init")
    run_git(seed_path, "push", "origin", "main")

    assert project_repository.prepare() is True
    assert project_repository.start_ticket("S-001") is True

    assert run_git(project_path, "symbolic-ref", "--short", "HEAD") == "ticket/S-001"
    gitignore = (project_path / ".gitignore").read_text(encoding="utf-8")
    assert "tasks/" in gitignore and "prd.md" in gitignore


def create_conflicting_ticket(project_repository, project_path, remote, tmp_path):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)
    project_repository.start_ticket("TASK-002")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    (colleague / "a.txt").write_text("changed by colleague\n", encoding="utf-8")
    run_git(colleague, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-am", "edit a")
    run_git(colleague, "push", "origin", "main")
    (project_path / "a.txt").write_text("changed by ticket\n", encoding="utf-8")
    (project_path / "ticket.txt").write_text("ticket", encoding="utf-8")
    assert project_repository.publish("TASK-002", "edit a", integrate=True) is False


def test_start_conflict_resolution_reports_conflicted_files_and_markers(
    project_repository, project_path, remote, tmp_path
):
    create_conflicting_ticket(project_repository, project_path, remote, tmp_path)

    conflicted_files = project_repository.start_conflict_resolution("TASK-002")

    assert conflicted_files == ["a.txt"]
    assert project_repository.find_conflict_markers(conflicted_files) == ["a.txt"]
    assert project_repository.find_conflict_markers(["ticket.txt"]) == []


def test_finish_conflict_resolution_is_refused_while_markers_remain(
    project_repository, project_path, remote, tmp_path
):
    create_conflicting_ticket(project_repository, project_path, remote, tmp_path)
    conflicted_files = project_repository.start_conflict_resolution("TASK-002")

    assert project_repository.finish_conflict_resolution("TASK-002", conflicted_files) is False

    project_repository.abort_conflict_resolution()
    assert project_repository.find_conflict_markers(["a.txt"]) == []


def test_resolved_conflicts_are_integrated_into_trunk_and_branch_is_deleted(
    project_repository, project_path, remote, tmp_path
):
    create_conflicting_ticket(project_repository, project_path, remote, tmp_path)
    conflicted_files = project_repository.start_conflict_resolution("TASK-002")
    (project_path / "a.txt").write_text("changed by colleague and ticket\n", encoding="utf-8")

    assert project_repository.finish_conflict_resolution("TASK-002", conflicted_files) is True
    assert project_repository.publish("TASK-002", "integrate", integrate=True) is True

    assert run_git(remote, "show", "main:a.txt") == "changed by colleague and ticket"
    assert "ticket.txt" in run_git(remote, "ls-tree", "--name-only", "main").splitlines()
    assert "ticket/TASK-002" not in list_branches(remote)
    assert run_git(project_path, "symbolic-ref", "--short", "HEAD") == "main"


def test_clean_merge_of_trunk_needs_no_agent(project_repository, project_path, remote, tmp_path):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)
    write_and_publish(project_repository, project_path, "TASK-002", "b.txt")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    (colleague / "c.txt").write_text("c", encoding="utf-8")
    run_git(colleague, "add", "c.txt")
    run_git(colleague, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-m", "add c")
    run_git(colleague, "push", "origin", "main")

    assert project_repository.start_conflict_resolution("TASK-002") == []
    assert project_repository.publish("TASK-002", "integrate", integrate=True) is True

    assert "ticket/TASK-002" not in list_branches(remote)


def test_get_unintegrated_branches_lists_local_and_remote_ticket_branches(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt")
    write_and_publish(project_repository, project_path, "TASK-002", "b.txt", integrate=True)
    other_clone = ProjectRepository(str(tmp_path / "other"), str(remote), project_repository.logger)
    other_clone.prepare()

    assert project_repository.get_unintegrated_branches() == ["ticket/TASK-001"]
    assert other_clone.get_unintegrated_branches() == ["ticket/TASK-001"]


def test_start_ticket_recovers_a_branch_that_only_exists_on_the_remote(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt")
    fresh_clone = ProjectRepository(str(tmp_path / "fresh"), str(remote), project_repository.logger)
    fresh_clone.prepare()

    assert fresh_clone.start_ticket("TASK-001") is True

    assert (tmp_path / "fresh" / "a.txt").exists()


def commit_forced(directory, file_name, content, message):
    (directory / file_name).parent.mkdir(parents=True, exist_ok=True)
    (directory / file_name).write_text(content, encoding="utf-8")
    run_git(directory, "add", "--force", file_name)
    run_git(directory, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-m", message)


def test_conflicts_in_ignored_build_output_are_not_left_for_the_agent(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)
    project_repository.start_ticket("TASK-002")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    commit_forced(colleague, "dist/index.html", "trunk build", "trunk build")
    run_git(colleague, "push", "origin", "main")
    commit_forced(project_path, "dist/index.html", "ticket build", "ticket build")
    (project_path / "b.txt").write_text("b", encoding="utf-8")
    assert project_repository.publish("TASK-002", "add b", integrate=True) is False

    assert project_repository.start_conflict_resolution("TASK-002") == []
    assert project_repository.finish_conflict_resolution("TASK-002", []) is True
    assert project_repository.publish("TASK-002", "integrate", integrate=True) is True

    assert "b.txt" in run_git(remote, "ls-tree", "--name-only", "main").splitlines()
    assert "dist" not in run_git(remote, "ls-tree", "--name-only", "main").splitlines()


def test_gitignore_conflicts_are_merged_without_an_agent(
    project_repository, project_path, remote, tmp_path
):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "a.txt", integrate=True)
    project_repository.start_ticket("TASK-002")
    colleague = tmp_path / "colleague"
    run_git(tmp_path, "clone", str(remote), str(colleague))
    with open(colleague / ".gitignore", "a", encoding="utf-8") as file:
        file.write("trunk-cache/\n")
    run_git(colleague, "-c", "user.name=c", "-c", "user.email=c@c", "commit", "-am", "ignore trunk cache")
    run_git(colleague, "push", "origin", "main")
    with open(project_path / ".gitignore", "a", encoding="utf-8") as file:
        file.write("ticket-cache/\n")
    (project_path / "b.txt").write_text("b", encoding="utf-8")
    assert project_repository.publish("TASK-002", "add b", integrate=True) is False

    assert project_repository.start_conflict_resolution("TASK-002") == []
    assert project_repository.finish_conflict_resolution("TASK-002", []) is True
    assert project_repository.publish("TASK-002", "integrate", integrate=True) is True

    trunk_gitignore = run_git(remote, "show", "main:.gitignore").splitlines()
    assert {"trunk-cache/", "ticket-cache/", "tasks/", "prd.md"} <= set(trunk_gitignore)
    assert "ticket/TASK-002" not in list_branches(remote)


def test_clone_trunk_downloads_only_the_committed_trunk(project_repository, project_path, remote, tmp_path):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", "index.html", integrate=True)
    (project_path / "node_modules").mkdir()
    destination = tmp_path / "clone"

    assert project_repository.clone_trunk(str(destination)) is True

    assert (destination / "index.html").is_file()
    assert not (destination / "node_modules").exists()


def test_clone_trunk_fails_when_the_remote_is_unreachable(project_path, logger, tmp_path):
    project_path.mkdir()
    repository = ProjectRepository(str(project_path), str(tmp_path / "missing.git"), logger)

    assert repository.clone_trunk(str(tmp_path / "clone")) is False


def test_clone_trunk_requires_a_configured_remote(project_path, logger, tmp_path):
    assert ProjectRepository(str(project_path), None, logger).clone_trunk(str(tmp_path / "clone")) is False


def release_trunk_with_commit(project_repository, project_path, file_name):
    project_repository.prepare()
    write_and_publish(project_repository, project_path, "TASK-001", file_name, integrate=True)


def test_release_trunk_tags_the_pushed_trunk_tip_as_first_release(
    project_repository, project_path, remote
):
    release_trunk_with_commit(project_repository, project_path, "a.txt")

    release = project_repository.release_trunk()

    assert release.tag == "v1.0.0"
    assert "TASK-001: add a.txt" in release.notes
    assert run_git(remote, "tag", "--list") == "v1.0.0"
    assert run_git(remote, "rev-parse", "v1.0.0^{commit}") == run_git(remote, "rev-parse", "main")
    assert "TASK-001: add a.txt" in run_git(remote, "tag", "--list", "--format=%(contents)", "v1.0.0")


def test_release_trunk_is_idempotent_for_an_already_released_tip(
    project_repository, project_path, remote
):
    release_trunk_with_commit(project_repository, project_path, "a.txt")
    project_repository.release_trunk()

    release = project_repository.release_trunk()

    assert release.tag == "v1.0.0"
    assert run_git(remote, "tag", "--list") == "v1.0.0"


def test_release_trunk_bumps_the_minor_version_and_lists_only_new_changes(
    project_repository, project_path, remote
):
    release_trunk_with_commit(project_repository, project_path, "a.txt")
    project_repository.release_trunk()
    write_and_publish(project_repository, project_path, "TASK-002", "b.txt", integrate=True)

    release = project_repository.release_trunk()

    assert release.tag == "v1.1.0"
    assert release.notes == "- TASK-002: add b.txt"


def test_release_trunk_uses_the_requested_version(project_repository, project_path, remote):
    release_trunk_with_commit(project_repository, project_path, "a.txt")

    assert project_repository.release_trunk("v0.1.0").tag == "v0.1.0"
    assert run_git(remote, "tag", "--list") == "v0.1.0"


def test_release_trunk_rejects_an_invalid_version(project_repository, project_path, remote):
    release_trunk_with_commit(project_repository, project_path, "a.txt")

    assert project_repository.release_trunk("first release") is None
    assert run_git(remote, "tag", "--list") == ""


def test_release_trunk_needs_a_configured_repository(project_path, logger):
    assert ProjectRepository(str(project_path), None, logger).release_trunk() is None
