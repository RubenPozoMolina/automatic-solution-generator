from src.delivery_defect_factory import DeliveryDefectFactory
from src.delivery_verifier import CheckResult

FAILURE = CheckResult(
    "docker compose -f docker-compose.test.yml run --rm tests",
    False,
    "Exit code 1. Output tail:\nENOENT: mkdir '/work/test-results'"
)


def test_defect_ticket_is_a_p0_backlog_task_with_the_failure_output():
    payload, _ = DeliveryDefectFactory().build(FAILURE, [])

    assert payload["id"] == "DEFECT-001"
    assert payload["status"] == "backlog"
    assert payload["priority"] == "P0"
    assert payload["type"] == "task"
    assert payload["sprint"] is None
    assert payload["dependencies"] == []
    assert "mkdir '/work/test-results'" in payload["description"]
    assert FAILURE.name in payload["title"]
    assert payload["statusHistory"][0]["to"] == "backlog"


def test_defect_numbers_continue_after_existing_defects():
    existing = [{"id": "DEFECT-001"}, {"id": "DEFECT-007"}, {"id": "TASK-020"}]

    payload, _ = DeliveryDefectFactory().build(FAILURE, existing)

    assert payload["id"] == "DEFECT-008"


def test_file_stem_is_a_safe_slug():
    _, file_stem = DeliveryDefectFactory().build(FAILURE, [])

    assert file_stem.startswith("DEFECT-001-docker-compose-f-docker-compose-test")
    assert all(character.isalnum() or character in "-" for character in file_stem)
