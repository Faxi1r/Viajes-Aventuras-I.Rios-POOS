"""Conexiones y transacciones para SQLite y MySQL."""
import logging
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Type

from .. import messages as m
from ..config import PROJECT_ROOT, Settings
from ..exceptions import DatabaseError, IntegrityViolation

log = logging.getLogger("travel_adventure.db")
SQL_DIR = PROJECT_ROOT / "sql"


def _describe(exc: BaseException) -> str:
    """Resume el error sin mostrar datos que puedan ser sensibles."""
    code = getattr(exc, "errno", None) or getattr(exc, "sqlite_errorname", None)
    return f"{type(exc).__name__}({code})"


class Result:
    """Resultado de una consulta: filas, ID insertado y cantidad de filas."""

    def __init__(self, rows: List[Dict[str, Any]], lastrowid: Optional[int], rowcount: int):
        self.rows, self.lastrowid, self.rowcount = rows, lastrowid, rowcount

    def one(self) -> Optional[Dict[str, Any]]:
        return self.rows[0] if self.rows else None

    def all(self) -> List[Dict[str, Any]]:
        return self.rows

    def new_id(self) -> int:
        """Devuelve el ID recién creado; avisa si no se pudo obtener."""
        if self.lastrowid is None:
            raise DatabaseError(m.DB_ERROR)
        return self.lastrowid


class Connection:
    """Adaptador pequeño para usar SQLite o MySQL desde los repositorios."""

    def __init__(self, raw: Any, engine: str):
        self._raw, self._engine = raw, engine
        self._integrity: Tuple[Type[Exception], ...]
        self._errors: Tuple[Type[Exception], ...]
        if engine == "sqlite":
            self._integrity = (sqlite3.IntegrityError,)
            self._errors = (sqlite3.Error,)
        else:
            import mysql.connector as mc
            self._integrity = (mc.IntegrityError,)
            self._errors = (mc.Error,)

    @property
    def engine(self) -> str:
        """Nombre del motor de base de datos."""
        return self._engine

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Result:
        if self._engine == "mysql":
            if "%" in sql:                     # Evita confundir porcentajes con marcadores de MySQL.
                raise DatabaseError(m.DB_ERROR)
            sql = sql.replace("?", "%s")
        cur = self._raw.cursor(dictionary=True) if self._engine == "mysql" else self._raw.cursor()
        try:
            cur.execute(sql, tuple(params))
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            return Result(rows, cur.lastrowid, cur.rowcount)
        except self._integrity as exc:
            log.warning("Integrity violation: %s", _describe(exc))

            raise IntegrityViolation(m.DB_ERROR) from exc
        except self._errors as exc:
            log.error("Database error: %s", _describe(exc))

            raise DatabaseError(m.DB_ERROR) from exc
        finally:
            cur.close()

    # Control de transacciones usado por Database.
    def commit(self) -> None:
        try:
            self._raw.commit()
        except self._integrity as exc:                    # Algunas restricciones se revisan al confirmar.
            log.warning("Integrity violation at commit: %s", _describe(exc))
            raise IntegrityViolation(m.DB_ERROR) from exc
        except self._errors as exc:                       # Por ejemplo, si la base está ocupada.
            log.error("Commit failed: %s", _describe(exc))
            raise DatabaseError(m.DB_ERROR) from exc

    def rollback(self) -> None:
        try:
            self._raw.rollback()
        except self._errors as exc:                       # No ocultar el error original.
            log.error("Rollback failed: %s", _describe(exc))

    def close(self) -> None:
        try:
            self._raw.close()
        except self._errors as exc:
            log.error("Close failed: %s", _describe(exc))


class Database:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = settings.db_engine
        if self.engine == "sqlite":
            Path(settings.sqlite_path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _open(self) -> Connection:
        raw: Any = None
        try:
            if self.engine == "sqlite":
                raw = sqlite3.connect(str(self.settings.sqlite_path), timeout=10)
                raw.row_factory = sqlite3.Row
                raw.execute("PRAGMA foreign_keys = ON")       # Activa las claves foráneas en SQLite.
            else:
                import mysql.connector as mc
                raw = mc.connect(
                    host=self.settings.mysql_host, port=self.settings.mysql_port,
                    user=self.settings.mysql_user, password=self.settings.mysql_password,
                    database=self.settings.mysql_database, autocommit=False,
                    connection_timeout=10)
            return Connection(raw, self.engine)
        except ImportError as exc:
            log.error("MySQL driver missing: %s", exc)
            raise DatabaseError(m.DB_ERROR) from exc
        except Exception as exc:                               # Los controladores pueden lanzar errores distintos.
            if raw is not None:                                # Cierra la conexión si alcanzó a abrirse.
                try:
                    raw.close()
                except Exception as close_exc:                 # Si también falla el cierre, queda en el log.
                    log.debug("Close after failed open also failed: %s", close_exc)
            log.error("Cannot open database: %s", _describe(exc))

            raise DatabaseError(m.DB_ERROR) from exc

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        conn = self._open()
        try:
            if self.engine == "sqlite":
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Crea las tablas que falten y adapta el estado de paquetes antiguos."""
        text = (SQL_DIR / f"schema_{self.engine}.sql").read_text(encoding="utf-8")
        lines = [ln.split("--", 1)[0] for ln in text.splitlines()]
        statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
        with self.transaction() as conn:
            for statement in statements:
                conn.execute(statement)
            self._migrate_package_status(conn)
        self.check_schema()

    def _migrate_package_status(self, conn: Connection) -> None:
        """Agrega status a bases anteriores y conserva los datos existentes."""
        if self.engine == "sqlite":
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(tour_packages)").all()}
        else:
            columns = {row["Field"] for row in conn.execute("SHOW COLUMNS FROM tour_packages").all()}
        if "status" not in columns:
            conn.execute(
                "ALTER TABLE tour_packages ADD COLUMN status "
                "TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE'))"
                if self.engine == "sqlite" else
                "ALTER TABLE tour_packages ADD COLUMN status "
                "VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE'))"
            )
            log.info("Database migration applied: tour_packages.status")

    def check_schema(self) -> None:
        """Comprueba que la base tenga las columnas que usa el programa."""
        try:
            with self.transaction() as conn:
                try:
                    conn.execute("SELECT stop_order FROM package_destinations WHERE 1 = 0")
                    conn.execute("SELECT status FROM tour_packages WHERE 1 = 0")
                    for sql in ("SELECT departure_id FROM departures WHERE 1=0", "SELECT passenger_id FROM passengers WHERE 1=0", "SELECT stop_order FROM booking_stages WHERE 1=0", "SELECT progress_id FROM travel_progress WHERE 1=0"):
                        conn.execute(sql)
                except DatabaseError:
                    raise DatabaseError(m.SCHEMA_OUTDATED) from None
        finally:
            self._secure_sqlite_file()

    def _secure_sqlite_file(self) -> None:
        """Restringe los permisos del archivo SQLite porque contiene hashes."""
        if self.engine != "sqlite":
            return
        try:
            os.chmod(self.settings.sqlite_path, 0o600)
        except OSError:
            log.warning("Could not restrict permissions on the database file")
