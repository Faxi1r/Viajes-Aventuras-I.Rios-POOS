"""Configuración y límites que usa todo el sistema."""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import messages as m
from .exceptions import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Límites del sistema. Se cambian aquí para mantenerlos iguales en todas las capas.
MAX_FAILED_ATTEMPTS = 3        # Bloqueo después de tres intentos seguidos.
SESSION_TIMEOUT_MINUTES = 30   # Cierra la sesión si no hay actividad durante este tiempo.
NAME_MAX = 120                 # Límite de nombres en la base de datos.
EMAIL_MAX = 150                # Correo.
LOCATION_MAX = 150             # Ubicación.
DESCRIPTION_MAX = 1000         # Descripción.
PASSWORD_MIN = 8
PASSWORD_MIN_ADMIN = 12        # La cuenta administradora exige una clave más larga.
PASSWORD_MAX_BYTES = 72        # bcrypt no acepta más de 72 bytes.
MAX_PEOPLE_PER_BOOKING = 10
MAX_SLOTS_PER_PACKAGE = 500
MIN_DESTINATIONS_PER_PACKAGE = 2   # Cada paquete lleva al menos dos destinos.
MAX_DESTINATIONS_PER_PACKAGE = 20
MAX_STAY_DAYS = 60
MAX_TRIP_DAYS = 365            # Duración máxima de un viaje.
MAX_DAYS_AHEAD = 365 * 3       # No se permiten salidas demasiado lejanas.
MAX_DAILY_COST = 1_000_000     # Este valor cabe en DECIMAL(10,2).
# Precio por persona. El total de hasta 10 pasajeros debe caber en DECIMAL(12,2).
MAX_PACKAGE_PRICE = 999_999_999
MAX_BOOKING_TOTAL = MAX_PACKAGE_PRICE * MAX_PEOPLE_PER_BOOKING
MAX_ID = 2**31 - 1             # Límite usado para IDs.

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
# Valores de ejemplo; no son credenciales reales.
PLACEHOLDER_PASSWORDS = frozenset({"change_me", "changeme", "password", "secret", "your_password",
                                   "contrasena", "contraseña"})
_TRUE, _FALSE = frozenset({"true", "1", "yes", "si", "sí"}), frozenset({"false", "0", "no"})
_KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INLINE_COMMENT_RE = re.compile(r"\s+#")


def _parse_env_line(line: str) -> Optional[Tuple[str, str]]:
    """Separa una línea del .env en nombre y valor."""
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
    """Lee el .env sin reemplazar variables ya definidas."""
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
    mysql_password: str = field(repr=False)     # Evita que se muestre al imprimir la configuración.
    mysql_database: str
    log_file: Path
    log_level: str = "INFO"
    auto_create_schema: bool = True     # Si es False, el esquema se prepara por separado.


def _read_bool(env: Dict[str, str], name: str, default: bool) -> bool:
    """Lee un valor sí/no. Si está mal escrito, avisa en vez de asumir."""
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
    """Revisa avisos de configuración que no impiden iniciar."""
    found: List[str] = []
    if settings.db_engine == "mysql" and settings.mysql_user.lower() == "root":
        found.append(m.WARN_MYSQL_ROOT)
    env_file = PROJECT_ROOT / ".env"
    if os.name == "posix" and env_file.is_file():
        try:
            if env_file.stat().st_mode & 0o077:            # El archivo puede ser visible para otros usuarios.
                found.append(m.WARN_ENV_PERMISSIONS)
        except OSError:
            pass                                           # No se pudo revisar el permiso.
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
