import json
import os
from dataclasses import dataclass, field
from typing import Any, Optional

from src.delivery_verifier import CheckResult

UAT_REPORT_FILE_NAME = "uat-report.json"
UAT_CHECK_PREFIX = "uat"
RESULT_PASSED = "passed"
RESULT_FAILED = "failed"
SCENARIO_NAME_MAX_LENGTH = 80
INVALID_REPORT_CHECK_NAME = f"{UAT_CHECK_PREFIX}: report"


@dataclass(frozen=True)
class UatScenario:
    requirement: str
    passed: bool
    evidence: str = ""


@dataclass
class UatReport:
    """User acceptance test verdict written by the product manager against the running product."""

    scenarios: list[UatScenario] = field(default_factory=list)
    declared_result: str = ""
    problem: str = ""

    @property
    def passed(self) -> bool:
        return (
            not self.problem
            and self.declared_result == RESULT_PASSED
            and bool(self.scenarios)
            and all(scenario.passed for scenario in self.scenarios)
        )

    @property
    def failures(self) -> list[CheckResult]:
        if self.problem:
            return [CheckResult(INVALID_REPORT_CHECK_NAME, False, self.problem)]
        failures = [
            CheckResult(
                f"{UAT_CHECK_PREFIX}: {scenario.requirement[:SCENARIO_NAME_MAX_LENGTH]}",
                False,
                f"The product manager rejected the requirement '{scenario.requirement}' "
                f"during the user acceptance test.\n{scenario.evidence}"
            )
            for scenario in self.scenarios if not scenario.passed
        ]
        if failures or self.passed:
            return failures
        return [CheckResult(
            INVALID_REPORT_CHECK_NAME,
            False,
            f"The report declares result '{self.declared_result}' without any failed scenario"
        )]

    def describe(self) -> str:
        if self.problem:
            return f"[FAIL] {INVALID_REPORT_CHECK_NAME}: {self.problem}"
        return "\n".join(
            f"[{'PASS' if scenario.passed else 'FAIL'}] {scenario.requirement}"
            for scenario in self.scenarios
        )

    @classmethod
    def load(cls, path: str) -> "UatReport":
        if not os.path.isfile(path):
            return cls(problem=f"{UAT_REPORT_FILE_NAME} was not written")
        try:
            with open(path, "r", encoding="utf-8") as file:
                content = json.load(file)
        except (OSError, json.JSONDecodeError) as error:
            return cls(problem=f"{UAT_REPORT_FILE_NAME} is not valid JSON: {error}")
        return cls._from_content(content)

    @classmethod
    def _from_content(cls, content: Any) -> "UatReport":
        if not isinstance(content, dict) or not isinstance(content.get("scenarios"), list):
            return cls(problem=f"{UAT_REPORT_FILE_NAME} must be an object with a 'scenarios' list")
        scenarios = [cls._to_scenario(entry) for entry in content["scenarios"]]
        if None in scenarios:
            return cls(problem="every scenario needs a 'requirement' and a 'status' of passed or failed")
        return cls(
            scenarios=[scenario for scenario in scenarios if scenario],
            declared_result=str(content.get("result") or "").strip().lower()
        )

    @staticmethod
    def _to_scenario(entry: Any) -> Optional[UatScenario]:
        if not isinstance(entry, dict):
            return None
        requirement = str(entry.get("requirement") or "").strip()
        status = str(entry.get("status") or "").strip().lower()
        if not requirement or status not in (RESULT_PASSED, RESULT_FAILED):
            return None
        return UatScenario(requirement, status == RESULT_PASSED, str(entry.get("evidence") or ""))
