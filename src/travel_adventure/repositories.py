"""Database repositories for users, destinations, packages and bookings.

All SQL is kept here. Services call these classes and do not build SQL queries.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .data.database import Connection
from .models import (Booking, BookingStatus, Destination, DestinationStatus,
                     PackageDestination, TourPackage, User, user_from_role, to_money)


# ---- Conversion helpers ---------------------------------------------------------
def to_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def to_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")


def to_decimal(value: object) -> Decimal:
    return to_money(value)


def date_text(value: date) -> str:
    return value.strftime("%Y-%m-%d")


def datetime_text(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


# ---- User repository ------------------------------------------------------------
class UserRepository:
    def add(self, conn: Connection, user: User) -> int:
        result = conn.execute(
            "INSERT INTO users (name, email, password_hash, role, failed_attempts, is_locked) "
            "VALUES (?, ?, ?, ?, 0, 0)",
            (user.name, user.email, user.password_hash, user.role.value))
        return result.new_id()

    def get_by_email(self, conn: Connection, email: str) -> Optional[User]:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).one()
        return self._to_user(row)

    def get_by_id(self, conn: Connection, user_id: int) -> Optional[User]:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).one()
        return self._to_user(row)

    def admin_exists(self, conn: Connection) -> bool:
        return conn.execute(
            "SELECT 1 AS found FROM users WHERE role = 'ADMIN' LIMIT 1").one() is not None

    def email_exists(self, conn: Connection, email: str) -> bool:
        return conn.execute(
            "SELECT 1 AS found FROM users WHERE email = ?", (email,)).one() is not None

    def save_login_state(self, conn: Connection, user_id: int,
                         failed_attempts: int, is_locked: bool) -> None:
        conn.execute("UPDATE users SET failed_attempts = ?, is_locked = ? WHERE user_id = ?",
                     (failed_attempts, 1 if is_locked else 0, user_id))

    @staticmethod
    def _to_user(row: Optional[Dict[str, Any]]) -> Optional[User]:
        if row is None:
            return None
        return user_from_role(
            row["role"], user_id=row["user_id"], name=row["name"], email=row["email"],
            password_hash=row["password_hash"], failed_attempts=int(row["failed_attempts"]),
            is_locked=bool(row["is_locked"]))


# ---- Destination repository -----------------------------------------------------
class DestinationRepository:
    def add(self, conn: Connection, destination: Destination) -> int:
        return conn.execute(
            "INSERT INTO destinations (name, description, location, daily_cost, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (destination.name, destination.description, destination.location,
             str(destination.daily_cost), destination.status.value)).new_id()

    def update(self, conn: Connection, destination: Destination) -> None:
        conn.execute(
            "UPDATE destinations SET name=?, description=?, location=?, daily_cost=?, status=? "
            "WHERE destination_id=?",
            (destination.name, destination.description, destination.location,
             str(destination.daily_cost), destination.status.value, destination.destination_id))

    def get_by_id(self, conn: Connection, destination_id: int) -> Optional[Destination]:
        row = conn.execute("SELECT * FROM destinations WHERE destination_id = ?",
                           (destination_id,)).one()
        return self._to_destination(row) if row is not None else None

    def list_all(self, conn: Connection, only_available: bool = True) -> List[Destination]:
        sql = "SELECT * FROM destinations"
        params: Tuple[Any, ...] = ()
        if only_available:
            sql += " WHERE status = ?"
            params = (DestinationStatus.AVAILABLE.value,)
        rows = conn.execute(sql + " ORDER BY name", params).all()
        return [self._to_destination(row) for row in rows]

    def is_used_in_packages(self, conn: Connection, destination_id: int) -> bool:
        row = conn.execute(
            "SELECT 1 AS used FROM package_destinations WHERE destination_id = ?",
            (destination_id,)).one()
        return row is not None

    def delete(self, conn: Connection, destination_id: int) -> None:
        conn.execute("DELETE FROM destinations WHERE destination_id = ?", (destination_id,))

    @staticmethod
    def _to_destination(row: Dict[str, Any]) -> Destination:
        return Destination(
            destination_id=row["destination_id"], name=row["name"],
            description=row["description"], location=row["location"],
            daily_cost=to_decimal(row["daily_cost"]),
            status=DestinationStatus(row["status"]))


# ---- Package repository ---------------------------------------------------------
_STOPS_SQL = (
    "SELECT pd.destination_id, pd.stop_order, pd.stay_days, pd.associated_cost, "
    "d.name AS destination_name FROM package_destinations pd "
    "JOIN destinations d ON d.destination_id = pd.destination_id "
    "WHERE pd.package_id = ? ORDER BY pd.stop_order")


class PackageRepository:
    def add(self, conn: Connection, package: TourPackage) -> int:
        """Insert a package and its stops. The caller owns the transaction."""
        package_id = conn.execute(
            "INSERT INTO tour_packages (name, description, start_date, end_date, total_slots, "
            "available_slots, total_price, is_available) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (package.name, package.description, date_text(package.start_date),
             date_text(package.end_date), package.total_slots, package.available_slots,
             str(package.total_price), 1 if package.is_available else 0)).new_id()
        for stop in package.stops:
            conn.execute(
                "INSERT INTO package_destinations "
                "(package_id, destination_id, stop_order, stay_days, associated_cost) "
                "VALUES (?, ?, ?, ?, ?)",
                (package_id, stop.destination_id, stop.stop_order, stop.stay_days,
                 str(stop.associated_cost)))
        return package_id

    def get_by_id(self, conn: Connection, package_id: int) -> Optional[TourPackage]:
        row = conn.execute("SELECT * FROM tour_packages WHERE package_id = ?",
                           (package_id,)).one()
        return self._to_package(conn, row) if row is not None else None

    def list_bookable(self, conn: Connection, today: date) -> List[TourPackage]:
        """Return open packages with seats that start after today."""
        rows = conn.execute(
            "SELECT * FROM tour_packages WHERE is_available = 1 AND available_slots > 0 "
            "AND start_date > ? ORDER BY start_date, name", (date_text(today),)).all()
        return [self._to_package(conn, row) for row in rows]

    def take_slots(self, conn: Connection, package_id: int, people: int) -> bool:
        """Atomically subtract seats only when enough remain."""
        result = conn.execute(
            "UPDATE tour_packages SET available_slots = available_slots - ? "
            "WHERE package_id = ? AND is_available = 1 AND available_slots >= ?",
            (people, package_id, people))
        if result.rowcount != 1:
            return False
        conn.execute("UPDATE tour_packages SET is_available = 0 "
                     "WHERE package_id = ? AND available_slots = 0", (package_id,))
        return True

    @staticmethod
    def _to_package(conn: Connection, row: Dict[str, Any]) -> TourPackage:
        stops = [PackageDestination(
            destination_id=stop["destination_id"], stop_order=int(stop["stop_order"]),
            stay_days=int(stop["stay_days"]),
            associated_cost=to_decimal(stop["associated_cost"]),
            destination_name=stop["destination_name"])
            for stop in conn.execute(_STOPS_SQL, (row["package_id"],)).all()]
        return TourPackage(
            package_id=row["package_id"], name=row["name"], description=row["description"],
            start_date=to_date(row["start_date"]), end_date=to_date(row["end_date"]),
            total_slots=int(row["total_slots"]), available_slots=int(row["available_slots"]),
            total_price=to_decimal(row["total_price"]),
            is_available=bool(row["is_available"]), stops=stops)


# ---- Booking repository ---------------------------------------------------------
class BookingRepository:
    def add(self, conn: Connection, booking: Booking) -> int:
        return conn.execute(
            "INSERT INTO bookings (user_id, package_id, booking_date, people_count, total_price, status) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (booking.user_id, booking.package_id, datetime_text(booking.booking_date),
             booking.people_count, str(booking.total_price), booking.status.value)).new_id()

    def list_by_user(self, conn: Connection, user_id: int) -> List[Booking]:
        rows = conn.execute(
            "SELECT b.*, p.name AS package_name FROM bookings b "
            "JOIN tour_packages p ON p.package_id = b.package_id "
            "WHERE b.user_id = ? ORDER BY b.booking_date DESC, b.booking_id DESC",
            (user_id,)).all()
        return [Booking(
            booking_id=row["booking_id"], user_id=row["user_id"], package_id=row["package_id"],
            people_count=int(row["people_count"]), total_price=to_decimal(row["total_price"]),
            booking_date=to_datetime(row["booking_date"]),
            status=BookingStatus(row["status"]), package_name=row["package_name"])
            for row in rows]
