import os

from src.fingerprint_tracker import FingerprintTracker
from utils.log_utils import LogUtils

FINGERPRINT_FILE_NAME = ".prd-interview.sha256"


class InterviewTracker(FingerprintTracker):
    """Remembers which version of the customer interview the PRD and tickets were built from."""

    def __init__(self, interview_path: str, project_path: str, logger: LogUtils):
        super().__init__(
            [interview_path],
            os.path.join(project_path, FINGERPRINT_FILE_NAME),
            f"customer interview {interview_path}",
            logger
        )
