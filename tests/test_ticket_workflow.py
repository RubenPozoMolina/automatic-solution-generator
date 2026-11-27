import pytest

from src.ticket_status import (
    STATUS_BLOCKED,
    STATUS_IN_PROGRESS,
    STATUS_IN_REVIEW,
    STATUS_IN_TESTING,
    STATUS_TO_DO,
)
from src.ticket_workflow import TicketWorkflow


@pytest.fixture
def workflow():
    return TicketWorkflow()


def build_ticket(**overrides):
    ticket = {
        "id": "TASK-001",
        "type": "task",
        "title": "Ticket",
        "description": "",
        "status": "to-do",
        "assignee": None,
        "dependencies": [],
        "requiresReview": True,
        "statusHistory": [],
    }
    ticket.update(overrides)
    return ticket


@pytest.mark.parametrize(
    ("ticket", "expected_agent"),
    [
        ({"type": "epic", "title": "Project setup"}, "product-owner"),
        ({"type": "task", "title": "Build editor UI", "description": "svg canvas"}, "web-developer"),
        ({"type": "task", "title": "Create API", "description": "database server"}, "backend-developer"),
        ({"type": "task", "title": "Add pipeline", "description": "docker deploy"}, "devops-engineer"),
        ({"type": "task", "title": "Write tests", "description": "playwright coverage"}, "qa-automation"),
        ({"type": "task", "title": "Import PostgreSQL schema", "description": "web form"}, "database-expert"),
        ({"type": "task", "title": "Generate DDL", "description": "export diagram"}, "database-expert"),
        ({"type": "task", "title": "Vulnerability assessment of the API"}, "security-expert"),
        ({"type": "task", "title": "Threat model", "description": "web form"}, "security-expert"),
        ({"type": "task", "title": "Unknown work"}, "software-architect"),
    ],
)
def test_infer_assignee_uses_type_and_keywords(workflow, ticket, expected_agent):
    assert workflow.infer_assignee(build_ticket(**ticket)) == expected_agent


def test_get_assigned_agent_infers_assignee_when_missing(workflow):
    ticket = build_ticket(assignee=None, title="Build editor UI")

    assert workflow.get_assigned_agent(ticket) == "web-developer"


def test_completed_ticket_moves_to_review_and_assigns_reviewer(workflow):
    ticket = build_ticket(status="to-do", result="completed")

    assert workflow.apply_completion(ticket, STATUS_TO_DO) is True
    assert ticket["status"] == STATUS_IN_REVIEW
    assert ticket["assignee"] == "software-architect"
    assert ticket["statusHistory"][-1]["to"] == STATUS_IN_REVIEW


def test_completed_ticket_without_review_moves_to_testing(workflow):
    ticket = build_ticket(status="to-do", result="completed", requiresReview=False)

    assert workflow.apply_completion(ticket, STATUS_TO_DO) is True
    assert ticket["status"] == STATUS_IN_TESTING
    assert ticket["assignee"] == "qa-automation"


def test_completed_ticket_does_not_change_when_status_is_unchanged(workflow):
    ticket = build_ticket(status="to-do")

    assert workflow.apply_completion(ticket, STATUS_TO_DO) is False
    assert ticket["status"] == STATUS_TO_DO


def test_unblock_moves_blocked_ticket_to_to_do(workflow):
    ticket = build_ticket(status="blocked", assignee="backend-developer")

    assert workflow.unblock(ticket) is True
    assert ticket["status"] == STATUS_TO_DO
    assert ticket["assignee"] == "backend-developer"
    assert ticket["statusHistory"][-1]["from"] == STATUS_BLOCKED


def test_blocked_ticket_is_not_ready_until_dependencies_close(workflow):
    ticket = build_ticket(status="blocked", dependencies=["TASK-000"])

    assert workflow.is_processing_ready(ticket, set()) is False
    assert workflow.is_processing_ready(ticket, {"TASK-000"}) is True


def test_ticket_with_open_dependency_is_not_ready(workflow):
    ticket = build_ticket(status="to-do", dependencies=["TASK-000"])

    assert workflow.is_processing_ready(ticket, set()) is False
    assert workflow.is_processing_ready(ticket, {"TASK-000"}) is True


def test_epic_is_not_processing_ready(workflow):
    ticket = build_ticket(type="epic", status="to-do")

    assert workflow.is_processing_ready(ticket, set()) is False


def test_epic_closes_when_all_children_are_done(workflow):
    epic = build_ticket(id="EPIC-001", type="epic", status="in-progress")
    children = [
        build_ticket(id="TASK-001", status="done"),
        build_ticket(id="TASK-002", status="done"),
    ]

    assert workflow.close_epic_if_complete(epic, children) is True
    assert epic["status"] == "done"
    assert epic["assignee"] is None


def test_completion_records_implementer(workflow):
    ticket = build_ticket(status="in-progress", assignee="web-developer", result="completed")

    assert workflow.apply_completion(ticket, "in-progress") is True
    assert ticket["implementedBy"] == "web-developer"
    assert ticket["assignee"] == "software-architect"


def test_changes_requested_returns_ticket_to_implementer(workflow):
    ticket = build_ticket(status="in-progress", assignee="web-developer", result="completed")
    workflow.apply_completion(ticket, "in-progress")
    ticket["result"] = "changes-requested"

    assert workflow.apply_completion(ticket, STATUS_IN_REVIEW) is True
    assert ticket["status"] == "in-progress"
    assert ticket["assignee"] == "web-developer"


def test_status_written_without_result_is_not_a_transition(workflow):
    ticket = build_ticket(status="in-progress", assignee="web-developer")

    assert workflow.apply_completion(ticket, STATUS_TO_DO) is False
    assert workflow.has_result(ticket) is False


def test_prompt_does_not_ask_agent_to_change_status(workflow):
    prompt = workflow.build_prompt(build_ticket(filepath="/tmp/TASK-001.json"), 0)

    assert "move it to in progress" not in prompt
    assert "Do not change 'status'" in prompt


@pytest.mark.parametrize(
    "result_value",
    ["passed", "passed-with-skips", "skipped-unsupported-platform"],
)
def test_testing_phase_completion_moves_to_done(workflow, result_value):
    ticket = build_ticket(
        status=STATUS_IN_TESTING,
        assignee="qa-automation",
        result=result_value,
        resultEvidence=["Safari skipped due to Linux host; Chrome and Firefox passed"],
    )

    assert workflow.apply_completion(ticket, STATUS_IN_TESTING) is True
    assert ticket["status"] == "done"
    assert ticket["assignee"] is None
    assert ticket["statusHistory"][-1]["to"] == "done"
    assert ticket["statusHistory"][-1]["evidence"] == [
        "Safari skipped due to Linux host; Chrome and Firefox passed"
    ]


def test_can_unblock_no_dependencies_returns_false_without_new_closed_tickets(workflow):
    ticket = build_ticket(status="to-do", result="blocked", dependencies=[])
    workflow.apply_completion(ticket, STATUS_TO_DO, closed_ticket_ids={"TASK-001"})

    assert ticket["status"] == STATUS_BLOCKED
    assert workflow.can_unblock(ticket, {"TASK-001"}) is False
    assert workflow.is_processing_ready(ticket, {"TASK-001"}) is False


def test_can_unblock_no_dependencies_returns_true_when_new_ticket_closed(workflow):
    ticket = build_ticket(status="to-do", result="blocked", dependencies=[])
    workflow.apply_completion(ticket, STATUS_TO_DO, closed_ticket_ids={"TASK-001"})

    assert workflow.can_unblock(ticket, {"TASK-001", "TASK-002"}) is True
    assert workflow.is_processing_ready(ticket, {"TASK-001", "TASK-002"}) is True


def test_can_unblock_returns_false_when_max_retries_reached(workflow):
    ticket = build_ticket(
        status="blocked",
        dependencies=[],
        statusHistory=[
            {"from": STATUS_BLOCKED, "to": STATUS_TO_DO},
            {"from": STATUS_BLOCKED, "to": STATUS_TO_DO},
            {"from": STATUS_BLOCKED, "to": STATUS_TO_DO},
            {"from": STATUS_IN_PROGRESS, "to": STATUS_BLOCKED, "closedTicketsAtBlock": []},
        ],
    )

    assert workflow.get_blocked_retry_count(ticket) == 3
    assert workflow.can_unblock(ticket, {"TASK-001", "TASK-002"}) is False


def test_record_transition_trims_status_history_when_exceeding_max(workflow):
    ticket = build_ticket(status="to-do")
    workflow.max_status_history = 3

    for i in range(5):
        workflow.record_transition(
            ticket,
            "phase-a",
            "phase-b",
            "agent",
            f"Transition {i}",
        )

    assert len(ticket["statusHistory"]) == 3
    assert [entry["reason"] for entry in ticket["statusHistory"]] == [
        "Transition 2",
        "Transition 3",
        "Transition 4",
    ]


def test_trim_history_disabled_when_zero_or_negative():
    workflow = TicketWorkflow(max_status_history=0)
    ticket = build_ticket(status="to-do")

    for i in range(15):
        workflow.record_transition(
            ticket,
            "phase-a",
            "phase-b",
            "agent",
            f"Transition {i}",
        )

    assert len(ticket["statusHistory"]) == 15


def test_retry_count_persists_even_when_history_is_trimmed():
    workflow = TicketWorkflow(max_retries_per_ticket=3, max_status_history=2)
    ticket = build_ticket(status="blocked")

    # Perform unblock 3 times
    for _ in range(3):
        ticket["status"] = STATUS_BLOCKED
        assert workflow.unblock(ticket) is True

    # History only keeps the last 2 entries
    assert len(ticket["statusHistory"]) == 2
    # But retry count tracks all 3 retries
    assert workflow.get_blocked_retry_count(ticket) == 3
    # Therefore, further unblocks are disallowed by retry limit
    ticket["status"] = STATUS_BLOCKED
    assert workflow.can_unblock(ticket, {"TASK-999"}) is False


def test_prompt_requires_container_testing(workflow):
    prompt = workflow.build_prompt(build_ticket(filepath="/tmp/TASK-001.json"), 0)

    assert "inside Docker containers" in prompt
    assert "docker-test-runner" in prompt
    assert "visual-qa" not in prompt


def test_prompt_for_visual_qa_requires_visual_testing(workflow):
    ticket = build_ticket(
        filepath="/tmp/TASK-001.json", status=STATUS_IN_TESTING, assignee="qa-manual"
    )

    prompt = workflow.build_prompt(ticket, 2)

    assert "visual-qa skill" in prompt
    assert "fully visible" in prompt


@pytest.mark.parametrize(
    "ticket, expected_tester",
    [
        ({"implementedBy": "web-developer"}, "qa-manual"),
        ({"implementedBy": "ui-designer"}, "qa-manual"),
        ({"implementedBy": "backend-developer"}, "qa-automation"),
        ({"implementedBy": "web-developer", "testedBy": "qa-automation"}, "qa-automation"),
        ({}, "qa-automation"),
    ],
)
def test_ui_work_is_tested_by_the_visual_qa_agent(workflow, ticket, expected_tester):
    ticket = build_ticket(
        status=STATUS_IN_REVIEW, assignee="software-architect", result="completed", **ticket
    )

    assert workflow.apply_completion(ticket, STATUS_IN_REVIEW) is True
    assert ticket["status"] == STATUS_IN_TESTING
    assert ticket["assignee"] == expected_tester


def test_testing_prompt_requires_the_production_build(workflow):
    ticket = build_ticket(filepath="/tmp/TASK-001.json", status="in-testing")

    prompt = workflow.build_prompt(ticket, 1)

    assert "production build" in prompt
    assert "Delivery contract" in prompt


def test_implementation_prompt_does_not_repeat_the_production_build_instruction(workflow):
    prompt = workflow.build_prompt(build_ticket(filepath="/tmp/TASK-001.json"), 0)

    assert "production build" not in prompt


def test_prompt_tells_the_agent_to_save_progress_before_the_session_limit(workflow):
    prompt = workflow.build_prompt(build_ticket(filepath="/tmp/TASK-001.json"), 0)

    assert "time limit" in prompt
    assert "targeted test" in prompt


def test_prompt_has_no_retry_instruction_before_any_failed_attempt(workflow):
    prompt = workflow.build_prompt(build_ticket(filepath="/tmp/TASK-001.json"), 0)

    assert "earlier attempt" not in prompt


def test_prompt_after_a_failed_attempt_asks_to_continue_from_the_branch(workflow):
    ticket = build_ticket(filepath="/tmp/TASK-001.json", status="in-progress")
    workflow.record_failed_attempt(ticket, "session did not finish within 1800 seconds")

    prompt = workflow.build_prompt(ticket, 1)

    assert "1 earlier attempt(s)" in prompt
    assert "session did not finish within 1800 seconds" in prompt
    assert "git log" in prompt


def test_failed_attempts_of_a_previous_phase_are_not_mentioned(workflow):
    ticket = build_ticket(filepath="/tmp/TASK-001.json", status="in-progress")
    workflow.record_failed_attempt(ticket, "timeout")
    ticket["status"] = "in-review"

    assert "earlier attempt" not in workflow.build_prompt(ticket, 1)


def test_only_the_latest_failed_attempts_are_kept(workflow):
    ticket = build_ticket(filepath="/tmp/TASK-001.json", status="in-progress")

    for number in range(5):
        workflow.record_failed_attempt(ticket, f"attempt {number}")

    assert [attempt["reason"] for attempt in ticket["failedAttempts"]] == [
        "attempt 2", "attempt 3", "attempt 4"
    ]


def test_completing_a_phase_clears_the_failed_attempts(workflow):
    ticket = build_ticket(filepath="/tmp/TASK-001.json", status="in-progress", result="completed")
    workflow.record_failed_attempt(ticket, "timeout")

    assert workflow.apply_completion(ticket, "in-progress") is True
    assert "failedAttempts" not in ticket
