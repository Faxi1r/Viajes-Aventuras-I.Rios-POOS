"""Funciones para crear y comprobar hashes de contraseña con bcrypt."""
import os
from functools import lru_cache

import bcrypt

from .config import PASSWORD_MAX_BYTES

BCRYPT_ROUNDS = 12


def hash_password(password: str) -> str:
    data = password.encode("utf-8")
    if len(data) > PASSWORD_MAX_BYTES:       # bcrypt cortaría el resto de la clave.
        raise ValueError("password too long")
    if b"\x00" in data:                      # bcrypt interpreta NUL como fin de la clave.
        raise ValueError("password contains NUL")
    return bcrypt.hashpw(data, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        data = password.encode("utf-8")
    except (UnicodeError, AttributeError):
        return False
    if len(data) > PASSWORD_MAX_BYTES or b"\x00" in data:
        return False
    try:
        return bcrypt.checkpw(data, password_hash.encode("ascii"))
    except ValueError:                        # El hash guardado no tiene un formato válido.
        return False


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """Hash de apoyo para que el login tarde parecido si el correo no existe."""
    return bcrypt.hashpw(os.urandom(16).hex().encode("ascii"),
                         bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")
