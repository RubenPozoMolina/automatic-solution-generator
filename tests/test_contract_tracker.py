import pytest

from src.contract_tracker import FINGERPRINT_FILE_NAME, ContractTracker


@pytest.fixture
def generator_root(tmp_path):
    agent = tmp_path / "generator" / ".opencode" / "agents" / "agent.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("first version", encoding="utf-8")
    skill = tmp_path / "generator" / ".opencode" / "skills" / "skill" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("first version", encoding="utf-8")
    return tmp_path / "generator"


@pytest.fixture
def tracker(generator_root, tmp_path, logger):
    return ContractTracker(str(tmp_path / "project"), logger, str(generator_root))


def test_unrecorded_contract_counts_as_changed(tracker):
    assert tracker.has_changed() is True


def test_recorded_contract_is_not_changed(tracker):
    tracker.record()

    assert tracker.has_changed() is False


def test_modified_agent_changes_the_contract(tracker, generator_root):
    tracker.record()
    (generator_root / ".opencode" / "agents" / "agent.md").write_text("second", encoding="utf-8")

    assert tracker.has_changed() is True


def test_modified_skill_changes_the_contract(tracker, generator_root):
    tracker.record()
    (generator_root / ".opencode" / "skills" / "skill" / "SKILL.md").write_text("second", encoding="utf-8")

    assert tracker.has_changed() is True


def test_new_skill_changes_the_contract(tracker, generator_root):
    tracker.record()
    new_skill = generator_root / ".opencode" / "skills" / "other" / "SKILL.md"
    new_skill.parent.mkdir()
    new_skill.write_text("new", encoding="utf-8")

    assert tracker.has_changed() is True


def test_fingerprint_is_stored_in_the_project(tracker, tmp_path):
    tracker.record()

    assert (tmp_path / "project" / FINGERPRINT_FILE_NAME).is_file()
