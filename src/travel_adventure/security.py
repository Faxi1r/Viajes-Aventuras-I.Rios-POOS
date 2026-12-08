"""Password hashing with bcrypt (NFR-01). Plain passwords are never stored."""
import os
from functools import lru_cache

import bcrypt

from .config import PASSWORD_MAX_BYTES

BCRYPT_ROUNDS = 12


def hash_password(password: str) -> str:
    data = password.encode("utf-8")
    if len(data) > PASSWORD_MAX_BYTES:       # bcrypt would cut the rest silently
        raise ValueError("password too long")
    if b"\x00" in data:                      # bcrypt treats NUL as end of string
        raise ValueError("password contains NUL")
    return bcrypt.hashpw(data, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    data = password.encode("utf-8")
    if len(data) > PASSWORD_MAX_BYTES or b"\x00" in data:
        return False
    try:
        return bcrypt.checkpw(data, password_hash.encode("ascii"))
    except ValueError:                        # damaged hash in the database
        return False


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """A real hash of a random value. Used to spend the same time when the email
    does not exist, so response time does not reveal which emails are registered.

    Built on first use (not at import): importing the program stays instant.
    """
    return bcrypt.hashpw(os.urandom(16).hex().encode("ascii"),
                         bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")
