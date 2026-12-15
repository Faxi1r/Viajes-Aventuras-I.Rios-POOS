"""Guarda errores y eventos sin registrar contraseñas."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from io import TextIOWrapper


class PrivateRotatingFileHandler(RotatingFileHandler):
    """Crea archivos de log que solo puede leer el usuario dueño."""

    def _open(self) -> TextIOWrapper:
        old_mask = os.umask(0o077)          # El archivo nuevo queda privado.
        try:
            return super()._open()
        finally:
            os.umask(old_mask)


def setup_logging(log_file: Path, level: str = "INFO") -> None:
    Path(log_file).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    logger = logging.getLogger("travel_adventure")
    logger.setLevel(getattr(logging, level, logging.INFO))
    logger.propagate = False
    # __init__.py agrega un NullHandler; por eso revisamos si ya existe un FileHandler.
    if not any(isinstance(h, PrivateRotatingFileHandler) for h in logger.handlers):
        handler = PrivateRotatingFileHandler(log_file, maxBytes=500_000, backupCount=3,
                                             encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
