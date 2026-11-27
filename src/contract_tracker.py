import os

from src.fingerprint_tracker import FingerprintTracker
from utils.log_utils import LogUtils

FINGERPRINT_FILE_NAME = ".generator-contract.sha256"
CONTRACT_DIRECTORIES = (
    os.path.join(".opencode", "agents"),
    os.path.join(".opencode", "skills"),
)
GENERATOR_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ContractTracker(FingerprintTracker):
    """Remembers which version of the generator's agents and skills the product was built with.

    Those files define what a delivered product must look like, so a change in them means the
    existing repository may no longer comply.
    """

    def __init__(self, project_path: str, logger: LogUtils, generator_root: str = GENERATOR_ROOT):
        super().__init__(
            [os.path.join(generator_root, directory) for directory in CONTRACT_DIRECTORIES],
            os.path.join(project_path, FINGERPRINT_FILE_NAME),
            "generator agents and skills",
            logger
        )
