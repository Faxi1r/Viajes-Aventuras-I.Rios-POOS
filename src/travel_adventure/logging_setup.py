"""File logging. Security events are written here; passwords never are.

The log file (and its rotated copies) are created with mode 0600: only the
owner can read them, because logs can contain user ids and database error codes.
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from io import TextIOWrapper


class PrivateRotatingFileHandler(RotatingFileHandler):
    """Same as RotatingFileHandler, but every file it opens is private (0600)."""

    def _open(self) -> TextIOWrapper:
        old_mask = os.umask(0o077)          # new files: no permissions for group/others
        try:
            return super()._open()
        finally:
            os.umask(old_mask)


def setup_logging(log_file: Path, level: str = "INFO") -> None:
    Path(log_file).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    logger = logging.getLogger("travel_adventure")
    logger.setLevel(getattr(logging, level, logging.INFO))
    logger.propagate = False
    # NOT `if not logger.handlers`: __init__.py already adds a NullHandler, so that
    # test is always False and the file handler would never be attached (0-byte log).
    if not any(isinstance(h, PrivateRotatingFileHandler) for h in logger.handlers):
        handler = PrivateRotatingFileHandler(log_file, maxBytes=500_000, backupCount=3,
                                             encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
