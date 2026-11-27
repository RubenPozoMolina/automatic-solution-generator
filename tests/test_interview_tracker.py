import pytest

from src.interview_tracker import FINGERPRINT_FILE_NAME, InterviewTracker


@pytest.fixture
def interview(tmp_path):
    path = tmp_path / "interview.md"
    path.write_text("first version", encoding="utf-8")
    return path


@pytest.fixture
def tracker(interview, tmp_path, logger):
    return InterviewTracker(str(interview), str(tmp_path / "project"), logger)


def test_interview_without_recorded_fingerprint_counts_as_changed(tracker):
    assert tracker.has_changed() is True


def test_recorded_interview_is_not_changed(tracker):
    tracker.record()

    assert tracker.has_changed() is False


def test_modified_interview_is_changed(tracker, interview):
    tracker.record()
    interview.write_text("second version", encoding="utf-8")

    assert tracker.has_changed() is True


def test_record_stores_the_fingerprint_in_the_project(tracker, tmp_path):
    tracker.record()

    assert (tmp_path / "project" / FINGERPRINT_FILE_NAME).is_file()


def test_missing_interview_is_never_changed(tmp_path, logger):
    tracker = InterviewTracker(str(tmp_path / "missing.md"), str(tmp_path / "project"), logger)

    assert tracker.has_changed() is False
    tracker.record()
    assert not (tmp_path / "project" / FINGERPRINT_FILE_NAME).exists()
