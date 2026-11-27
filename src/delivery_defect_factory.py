import re
from datetime import datetime, timezone
from typing import Any

from src.delivery_verifier import CheckResult
from src.ticket_status import STATUS_BACKLOG

DEFECT_ID_PREFIX = "DEFECT"
DEFECT_ID_PATTERN = re.compile(rf"^{DEFECT_ID_PREFIX}-(\d+)")
DEFECT_PRIORITY = "P0"
DEFECT_CREATOR = "orchestrator"
SLUG_MAX_LENGTH = 40


class DeliveryDefectFactory:
    """Turns a failed delivery check into a ticket that the next sprint must fix."""

    def build(
        self,
        failure: CheckResult,
        existing_tickets: list[dict[str, Any]]
    ) -> tuple[dict[str, Any], str]:
        """Returns the ticket payload and the file stem to save it under."""
        ticket_id = f"{DEFECT_ID_PREFIX}-{self._next_number(existing_tickets):03d}"
        timestamp = datetime.now(timezone.utc).isoformat()
        payload = {
            "id": ticket_id,
            "type": "task",
            "title": f"Fix delivery check failure: {failure.name}",
            "parent": None,
            "sprint": None,
            "priority": DEFECT_PRIORITY,
            "estimatedEffort": 3,
            "status": STATUS_BACKLOG,
            "assignee": None,
            "implementedBy": None,
            "reviewedBy": None,
            "testedBy": None,
            "requiresReview": True,
            "resultEvidence": [],
            "createdBy": DEFECT_CREATOR,
            "dependencies": [],
            "description": self._describe(failure),
            "acceptanceCriteria": [
                f"The delivery check '{failure.name}' passes on a clean clone of the trunk",
                "Running the commands documented in README.md from a clean clone works as written",
            ],
            "technicalNotes": (
                "The orchestrator ran this check on a fresh clone of the trunk, without installed "
                "dependencies, build output or artifacts from earlier runs. Reproduce it exactly "
                "that way (docker-test-runner skill, section 'Delivery contract'), fix the root "
                "cause and run the complete check again before reporting a result. The complete "
                "check can take most of a session: iterate on the failing test or spec only, "
                "commit and record the evidence after every fix, and run the complete check "
                "once at the end."
            ),
            "definitionDone": [
                "The failing delivery check passes from a clean clone",
                "README.md documents the exact commands that were verified",
            ],
            "statusHistory": [{
                "from": None,
                "to": STATUS_BACKLOG,
                "actor": DEFECT_CREATOR,
                "timestamp": timestamp,
                "reason": "Delivery verification failed",
                "evidence": [],
            }],
            "createdAt": timestamp,
            "updatedAt": timestamp,
        }
        return payload, f"{ticket_id}-{self._slugify(failure.name)}"

    @staticmethod
    def _describe(failure: CheckResult) -> str:
        return (
            f"The delivery verification of the product failed in the check '{failure.name}'.\n"
            f"{failure.detail}"
        )

    @staticmethod
    def _next_number(existing_tickets: list[dict[str, Any]]) -> int:
        numbers = []
        for ticket in existing_tickets:
            match = DEFECT_ID_PATTERN.match(str(ticket.get("id", "")))
            if match:
                numbers.append(int(match.group(1)))
        return max(numbers, default=0) + 1

    @staticmethod
    def _slugify(text: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
        return slug[:SLUG_MAX_LENGTH].strip("-") or "check"
