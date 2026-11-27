import hashlib
import logging
import os
from typing import Iterable

from utils.log_utils import LogUtils


class FingerprintTracker:
    """Remembers which version of some input files the existing project was built from."""

    def __init__(
        self,
        sources: Iterable[str],
        fingerprint_path: str,
        description: str,
        logger: LogUtils
    ):
        self.sources = [source for source in sources if source]
        self.fingerprint_path = fingerprint_path
        self.description = description
        self.logger = logger

    def has_changed(self) -> bool:
        """Returns True when the sources differ from the ones last recorded.

        Without a recorded fingerprint the origin of the project is unknown, so it counts as changed.
        """
        current_fingerprint = self._compute_fingerprint()
        if current_fingerprint is None:
            return False
        recorded_fingerprint = self._read_recorded_fingerprint()
        if recorded_fingerprint == current_fingerprint:
            return False
        reason = "has no recorded fingerprint" if recorded_fingerprint is None else "was modified"
        self.logger.log(logging.INFO, f"The {self.description} {reason}")
        return True

    def record(self) -> None:
        current_fingerprint = self._compute_fingerprint()
        if current_fingerprint is None:
            return
        os.makedirs(os.path.dirname(self.fingerprint_path), exist_ok=True)
        with open(self.fingerprint_path, "w", encoding="utf-8") as file:
            file.write(current_fingerprint + "\n")

    def _compute_fingerprint(self) -> str | None:
        files = sorted(self._list_files())
        if not files:
            return None
        digest = hashlib.sha256()
        for path in files:
            digest.update(path.encode("utf-8"))
            with open(path, "rb") as file:
                digest.update(file.read())
        return digest.hexdigest()

    def _list_files(self) -> list[str]:
        files = []
        for source in self.sources:
            if os.path.isfile(source):
                files.append(source)
            for directory, _, file_names in os.walk(source):
                files.extend(os.path.join(directory, file_name) for file_name in file_names)
        return files

    def _read_recorded_fingerprint(self) -> str | None:
        if not os.path.isfile(self.fingerprint_path):
            return None
        with open(self.fingerprint_path, "r", encoding="utf-8") as file:
            return file.read().strip() or None
