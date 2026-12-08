"""Settings and limits.

Settings come from environment variables or from a ".env" file.
Limits are plain constants so every layer uses the same numbers.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import messages as m
from .exceptions import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# ---- Limits (one place, easy to review) -------------------------------------
MAX_FAILED_ATTEMPTS = 3        # BPMN P3: "attempts < 3?" -> lock at 3 failures
NAME_MAX = 120                 # users.name / destinations.name / tour_packages.name
EMAIL_MAX = 150                # users.email
LOCATION_MAX = 150             # destinations.location
DESCRIPTION_MAX = 1000         # TEXT columns: capped by the app, not by the DB
PASSWORD_MIN = 8
PASSWORD_MIN_ADMIN = 12        # admins hold more power -> longer password
PASSWORD_MAX_BYTES = 72        # bcrypt ignores everything after 72 bytes
MAX_PEOPLE_PER_BOOKING = 10
MAX_SLOTS_PER_PACKAGE = 500
MIN_DESTINATIONS_PER_PACKAGE = 2   # week-1/2 slides: "al menos dos destinos"
MAX_DESTINATIONS_PER_PACKAGE = 20
MAX_STAY_DAYS = 60
MAX_TRIP_DAYS = 365            # one package cannot last more than a year
MAX_DAYS_AHEAD = 365 * 3       # a package cannot start more than 3 years from today
MAX_DAILY_COST = 1_000_000     # fits DECIMAL(10,2)
# Price PER PERSON. Chosen so that price * MAX_PEOPLE_PER_BOOKING still fits
# bookings.total_price DECIMAL(12,2) (max 9,999,999,999.99).
MAX_PACKAGE_PRICE = 999_999_999
MAX_BOOKING_TOTAL = MAX_PACKAGE_PRICE * MAX_PEOPLE_PER_BOOKING
MAX_ID = 2**31 - 1             # INT in MySQL / realistic ceiling for SQLite ids

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
# Values copied from .env.example or typical defaults: never a real credential.
PLACEHOLDER_PASSWORDS = frozenset({"change_me", "changeme", "password", "secret", "your_password",
                                   "contrasena", "contraseña"})
_TRUE, _FALSE = frozenset({"true", "1", "yes", "si", "sí"}), frozenset({"false", "0", "no"})
_KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INLINE_COMMENT_RE = re.compile(r"\s+#")


def _parse_env_line(line: str) -> Optional[Tuple[str, str]]:
    """'KEY=value  # note' -> ('KEY', 'value'). A '#' glued to the value is kept
    (passwords may contain it). Quoted values are read up to the closing quote."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if line.startswith("export "):
        line = line[len("export "):].lstrip()
    key, sep, value = line.partition("=")
    key, value = key.strip(), value.strip()
    if not sep or not _KEY_RE.fullmatch(key):
        return None
    if value[:1] in ("'", '"'):
        end = value.find(value[0], 1)
        if end != -1:
            return key, value[1:end]
    return key, _INLINE_COMMENT_RE.split(value, maxsplit=1)[0].strip()


def _load_env_file(path: Path) -> None:
    """Tiny .env reader (KEY=VALUE). Real environment variables win."""
    if not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise ConfigError(m.CONFIG_ENV_UNREADABLE) from None
    for line in text.splitlines():
        parsed = _parse_env_line(line)
        if parsed:
            os.environ.setdefault(*parsed)


@dataclass(frozen=True)
class Settings:
    db_engine: str
    sqlite_path: Path
    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str = field(repr=False)     # repr=False: never printed or logged by accident
    mysql_database: str
    log_file: Path
    log_level: str = "INFO"
    auto_create_schema: bool = True     # False: the DB user only needs SELECT/INSERT/UPDATE/DELETE


def _read_bool(env: Dict[str, str], name: str, default: bool) -> bool:
    """Strict true/false. A typo ('flase') must not silently mean the default."""
    value = env.get(name)
    if value is None or not value.strip():
        return default
    word = value.strip().lower()
    if word in _TRUE:
        return True
    if word in _FALSE:
        return False
    raise ConfigError(m.CONFIG_BOOL.format(name=name))


def startup_warnings(settings: Settings) -> List[str]:
    """Non-fatal problems with the setup. main.py prints them; they are also logged."""
    found: List[str] = []
    if settings.db_engine == "mysql" and settings.mysql_user.lower() == "root":
        found.append(m.WARN_MYSQL_ROOT)
    env_file = PROJECT_ROOT / ".env"
    if os.name == "posix" and env_file.is_file():
        try:
            if env_file.stat().st_mode & 0o077:            # group/others can read or write
                found.append(m.WARN_ENV_PERMISSIONS)
        except OSError:
            pass                                           # cannot stat: nothing useful to say
    return found


def load_settings() -> Settings:
    _load_env_file(PROJECT_ROOT / ".env")
    env: Dict[str, str] = dict(os.environ)

    engine = env.get("DB_ENGINE", "sqlite").strip().lower()
    if engine not in ("sqlite", "mysql"):
        raise ConfigError(m.CONFIG_ENGINE)
    try:
        port = int(env.get("MYSQL_PORT", "3306"))
    except ValueError:
        raise ConfigError(m.CONFIG_PORT) from None
    if not 1 <= port <= 65535:
        raise ConfigError(m.CONFIG_PORT)
    level = env.get("LOG_LEVEL", "INFO").strip().upper()
    if level not in LOG_LEVELS:
        raise ConfigError(m.CONFIG_LOG_LEVEL)

    def _path(name: str, default: str) -> Path:
        p = Path(env.get(name, default))
        return p if p.is_absolute() else PROJECT_ROOT / p

    settings = Settings(
        db_engine=engine,
        sqlite_path=_path("SQLITE_PATH", "data/viajes_aventura.db"),
        mysql_host=env.get("MYSQL_HOST", "localhost"),
        mysql_port=port,
        mysql_user=env.get("MYSQL_USER", ""),
        mysql_password=env.get("MYSQL_PASSWORD", ""),
        mysql_database=env.get("MYSQL_DATABASE", ""),
        log_file=_path("LOG_FILE", "logs/app.log"),
        log_level=level,
        auto_create_schema=_read_bool(env, "DB_AUTO_CREATE", True),
    )
    if engine == "mysql":
        missing = [name for name, value in (("MYSQL_USER", settings.mysql_user),
                                            ("MYSQL_PASSWORD", settings.mysql_password),
                                            ("MYSQL_DATABASE", settings.mysql_database)) if not value]
        if missing:
            raise ConfigError(m.CONFIG_MYSQL_MISSING.format(names=", ".join(missing)))
        if settings.mysql_password.strip().lower() in PLACEHOLDER_PASSWORDS:
            raise ConfigError(m.CONFIG_PLACEHOLDER)
    return settings
