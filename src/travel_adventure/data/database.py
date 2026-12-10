"""Database connection for SQLite and MySQL (NFR-03).

Repositories write SQL with "?" placeholders. This module changes them to
"%s" for MySQL. Values are ALWAYS passed as parameters (no string
formatting), which blocks SQL injection.

Usage:
    db = Database(settings)
    db.init_schema()
    with db.transaction() as conn:      # commit on success, rollback on error
        conn.execute("SELECT ...", (value,))

Log policy: driver messages can contain VALUES (MySQL: "Duplicate entry 'ana@x.cl'").
At INFO/ERROR level only the error class and code are written; the full text
is written at DEBUG level, which you switch on yourself with LOG_LEVEL=DEBUG.
"""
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
    """Safe summary of a driver error: class + code, never the message."""
    code = getattr(exc, "errno", None) or getattr(exc, "sqlite_errorname", None)
    return f"{type(exc).__name__}({code})"


class Result:
    """Rows (as dicts) plus lastrowid and rowcount of one statement."""

    def __init__(self, rows: List[Dict[str, Any]], lastrowid: Optional[int], rowcount: int):
        self.rows, self.lastrowid, self.rowcount = rows, lastrowid, rowcount

    def one(self) -> Optional[Dict[str, Any]]:
        return self.rows[0] if self.rows else None

    def all(self) -> List[Dict[str, Any]]:
        return self.rows

    def new_id(self) -> int:
        """The id of the row just inserted. Fails loudly instead of returning None."""
        if self.lastrowid is None:
            raise DatabaseError(m.DB_ERROR)
        return self.lastrowid


class Connection:
    """Thin wrapper so repositories do not care about the engine."""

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
        """Database engine name for small portable repository decisions."""
        return self._engine

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Result:
        if self._engine == "mysql":
            if "%" in sql:                     # a literal % would break the placeholder swap
                raise DatabaseError(m.DB_ERROR)
            sql = sql.replace("?", "%s")
        cur = self._raw.cursor()
        try:
            cur.execute(sql, tuple(params))
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            return Result(rows, cur.lastrowid, cur.rowcount)
        except self._integrity as exc:
            log.warning("Integrity violation: %s", _describe(exc))
            log.debug("Integrity violation detail: %s", exc)
            raise IntegrityViolation(m.DB_ERROR) from exc
        except self._errors as exc:
            log.error("Database error: %s", _describe(exc))
            log.debug("Database error detail: %s", exc)
            raise DatabaseError(m.DB_ERROR) from exc
        finally:
            cur.close()

    # -- transaction control (used only by Database.transaction) --
    def commit(self) -> None:
        try:
            self._raw.commit()
        except self._integrity as exc:                    # deferred constraints fail at COMMIT
            log.warning("Integrity violation at commit: %s", _describe(exc))
            raise IntegrityViolation(m.DB_ERROR) from exc
        except self._errors as exc:                       # e.g. "database is locked"
            log.error("Commit failed: %s", _describe(exc))
            raise DatabaseError(m.DB_ERROR) from exc

    def rollback(self) -> None:
        try:
            self._raw.rollback()
        except self._errors as exc:                       # never hide the ORIGINAL error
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
                raw.execute("PRAGMA foreign_keys = ON")       # needed for FK rules
            else:
                import mysql.connector as mc
                raw = mc.connect(
                    host=self.settings.mysql_host, port=self.settings.mysql_port,
                    user=self.settings.mysql_user, password=self.settings.mysql_password,
                    database=self.settings.mysql_database, autocommit=False,
                    connection_timeout=10)
                factory = raw.cursor
                raw.cursor = lambda: factory(dictionary=True)   # rows as dicts
            return Connection(raw, self.engine)
        except ImportError as exc:
            log.error("MySQL driver missing: %s", exc)
            raise DatabaseError(m.DB_ERROR) from exc
        except Exception as exc:                               # driver-specific errors
            if raw is not None:                                # do not leak a half-open connection
                try:
                    raw.close()
                except Exception as close_exc:                 # best effort, but not silent
                    log.debug("Close after failed open also failed: %s", close_exc)
            log.error("Cannot open database: %s", _describe(exc))
            log.debug("Cannot open database detail: %s", exc)
            raise DatabaseError(m.DB_ERROR) from exc

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        conn = self._open()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create tables if they do not exist (safe to run many times).

        Creates missing tables and applies the small, safe migration required by
        Push 2: replacing the old package availability flag with an administrative
        ACTIVE/INACTIVE status. Existing reservations and package data are kept.
        """
        text = (SQL_DIR / f"schema_{self.engine}.sql").read_text(encoding="utf-8")
        lines = [ln.split("--", 1)[0] for ln in text.splitlines()]
        statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
        with self.transaction() as conn:
            for statement in statements:
                conn.execute(statement)
            self._migrate_package_status(conn)
        self._secure_sqlite_file()
        self.check_schema()

    def _migrate_package_status(self, conn: Connection) -> None:
        """Add `tour_packages.status` to databases created by the previous version.

        Old `is_available` meant both published and having seats. The new model
        stores only whether the administrator publishes the package. An old row
        is therefore migrated as ACTIVE; `available_slots` determines SOLD_OUT.
        """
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
        """Read-only schema check, used when DB_AUTO_CREATE=false."""
        with self.transaction() as conn:
            try:
                conn.execute("SELECT stop_order FROM package_destinations WHERE 1 = 0")
                conn.execute("SELECT status FROM tour_packages WHERE 1 = 0")
            except DatabaseError:
                raise DatabaseError(m.SCHEMA_OUTDATED) from None

    def _secure_sqlite_file(self) -> None:
        """The SQLite file holds password hashes: only the owner may read it (0600)."""
        if self.engine != "sqlite":
            return
        try:
            os.chmod(self.settings.sqlite_path, 0o600)
        except OSError:
            log.warning("Could not restrict permissions on the database file")
