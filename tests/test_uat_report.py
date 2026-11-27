import json

from src.uat_report import UatReport


def write_report(tmp_path, content):
    path = tmp_path / "uat-report.json"
    path.write_text(json.dumps(content) if not isinstance(content, str) else content, encoding="utf-8")
    return str(path)


def test_report_passes_when_every_scenario_passed(tmp_path):
    path = write_report(tmp_path, {
        "result": "passed",
        "scenarios": [{"requirement": "Create a table", "status": "passed", "evidence": "POST 201"}],
    })

    report = UatReport.load(path)

    assert report.passed is True
    assert report.failures == []


def test_failed_scenarios_become_one_failure_each(tmp_path):
    path = write_report(tmp_path, {
        "result": "failed",
        "scenarios": [
            {"requirement": "Create a table", "status": "passed"},
            {"requirement": "Export the diagram", "status": "failed", "evidence": "404 on /export"},
        ],
    })

    report = UatReport.load(path)

    assert report.passed is False
    assert [failure.name for failure in report.failures] == ["uat: Export the diagram"]
    assert "404 on /export" in report.failures[0].detail


def test_passed_result_with_a_failed_scenario_is_not_accepted(tmp_path):
    path = write_report(tmp_path, {
        "result": "passed",
        "scenarios": [{"requirement": "Export the diagram", "status": "failed"}],
    })

    assert UatReport.load(path).passed is False


def test_report_without_scenarios_is_not_accepted(tmp_path):
    report = UatReport.load(write_report(tmp_path, {"result": "passed", "scenarios": []}))

    assert report.passed is False
    assert [failure.name for failure in report.failures] == ["uat: report"]


def test_failed_result_without_failed_scenarios_is_reported(tmp_path):
    path = write_report(tmp_path, {
        "result": "failed",
        "scenarios": [{"requirement": "Create a table", "status": "passed"}],
    })

    assert [failure.name for failure in UatReport.load(path).failures] == ["uat: report"]


def test_missing_report_is_not_accepted(tmp_path):
    report = UatReport.load(str(tmp_path / "uat-report.json"))

    assert report.passed is False
    assert "was not written" in report.failures[0].detail


def test_invalid_json_is_not_accepted(tmp_path):
    report = UatReport.load(write_report(tmp_path, "{not json"))

    assert report.passed is False
    assert "not valid JSON" in report.failures[0].detail


def test_scenario_with_unknown_status_invalidates_the_report(tmp_path):
    path = write_report(tmp_path, {
        "result": "passed",
        "scenarios": [{"requirement": "Create a table", "status": "maybe"}],
    })

    report = UatReport.load(path)

    assert report.passed is False
    assert "status" in report.failures[0].detail
