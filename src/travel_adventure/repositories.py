"""Consultas SQL y conversión de filas a objetos."""
from datetime import date, datetime
from decimal import Decimal
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .data.database import Connection
from .models import (Booking, BookingStatus, Destination, DestinationStatus,
                     PackageDestination, PackageStatus, TourPackage, User, user_from_role, to_money)


# Conversiones de fechas y montos.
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


def _name_key(value: str) -> str:
    """Deja los nombres en un formato común para comparar duplicados."""
    return " ".join(unicodedata.normalize("NFC", value).split()).casefold()


# Consultas de usuarios.
class UserRepository:
    def add(self, conn: Connection, user: User) -> int:
        result = conn.execute(
            "INSERT INTO users (name, email, password_hash, role, failed_attempts, is_locked) "
            "VALUES (?, ?, ?, ?, 0, 0)",
            (user.name, user.email, user.password_hash, user.role.value))
        return result.new_id()

    def get_by_email(self, conn: Connection, email: str, lock: bool = False) -> Optional[User]:
        sql = "SELECT * FROM users WHERE email = ?"
        if lock and conn.engine == "mysql":
            sql += " FOR UPDATE"
        row = conn.execute(sql, (email,)).one()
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


# Consultas de destinos.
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

    def get_by_id(self, conn: Connection, destination_id: int,
                  lock: bool = False) -> Optional[Destination]:
        sql = "SELECT * FROM destinations WHERE destination_id = ?"
        if lock and conn.engine == "mysql":
            sql += " FOR UPDATE"
        row = conn.execute(sql, (destination_id,)).one()
        return self._to_destination(row) if row is not None else None

    def get_by_name(self, conn: Connection, name: str) -> Optional[Destination]:
        rows = conn.execute(
            "SELECT * FROM destinations ORDER BY destination_id ASC").all()
        wanted = _name_key(name)
        for row in rows:
            if _name_key(row["name"]) == wanted:
                return self._to_destination(row)
        return None

    def name_exists(self, conn: Connection, name: str,
                    exclude_id: Optional[int] = None) -> bool:
        rows = conn.execute(
            "SELECT destination_id, name FROM destinations ORDER BY destination_id ASC").all()
        wanted = _name_key(name)
        return any(_name_key(row["name"]) == wanted
                   and row["destination_id"] != exclude_id for row in rows)

    def list_all(self, conn: Connection, only_available: bool = True) -> List[Destination]:
        sql = "SELECT * FROM destinations"
        params: Tuple[Any, ...] = ()
        if only_available:
            sql += " WHERE status = ?"
            params = (DestinationStatus.AVAILABLE.value,)
        rows = conn.execute(sql + " ORDER BY destination_id ASC", params).all()
        return [self._to_destination(row) for row in rows]

    def list_inactive(self, conn: Connection) -> List[Destination]:
        rows = conn.execute(
            "SELECT * FROM destinations WHERE status = ? ORDER BY destination_id ASC",
            (DestinationStatus.INACTIVE.value,)).all()
        return [self._to_destination(row) for row in rows]

    @staticmethod
    def _to_destination(row: Dict[str, Any]) -> Destination:
        return Destination(
            destination_id=row["destination_id"], name=row["name"],
            description=row["description"], location=row["location"],
            daily_cost=to_decimal(row["daily_cost"]),
            status=DestinationStatus(row["status"]))


# Consultas de paquetes.
_STOPS_SQL = (
    "SELECT pd.destination_id, pd.stop_order, pd.stay_days, pd.associated_cost, "
    "d.name AS destination_name FROM package_destinations pd "
    "JOIN destinations d ON d.destination_id = pd.destination_id "
    "WHERE pd.package_id = ? ORDER BY pd.stop_order")


class PackageRepository:
    def add(self, conn: Connection, package: TourPackage) -> int:
        """Guarda el paquete y sus paradas dentro de la misma transacción."""
        package_id = conn.execute(
            "INSERT INTO tour_packages (name, description, start_date, end_date, total_slots, "
            "available_slots, total_price, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (package.name, package.description, date_text(package.start_date),
             date_text(package.end_date), package.total_slots, package.available_slots,
             str(package.total_price), package.status.value)).new_id()
        for stop in package.stops:
            conn.execute(
                "INSERT INTO package_destinations "
                "(package_id, destination_id, stop_order, stay_days, associated_cost) "
                "VALUES (?, ?, ?, ?, ?)",
                (package_id, stop.destination_id, stop.stop_order, stop.stay_days,
                 str(stop.associated_cost)))
        return package_id

    def get_by_id(self, conn: Connection, package_id: int,
                  lock: bool = False) -> Optional[TourPackage]:
        sql = "SELECT * FROM tour_packages WHERE package_id = ?"
        if lock and conn.engine == "mysql":
            sql += " FOR UPDATE"
        row = conn.execute(sql, (package_id,)).one()
        return self._to_package(conn, row) if row is not None else None

    def get_by_name(self, conn: Connection, name: str) -> Optional[TourPackage]:
        rows = conn.execute("SELECT * FROM tour_packages ORDER BY package_id ASC").all()
        wanted = _name_key(name)
        for row in rows:
            if _name_key(row["name"]) == wanted:
                return self._to_package(conn, row)
        return None

    def name_exists(self, conn: Connection, name: str,
                    exclude_id: Optional[int] = None) -> bool:
        rows = conn.execute(
            "SELECT package_id, name FROM tour_packages ORDER BY package_id ASC").all()
        wanted = _name_key(name)
        return any(_name_key(row["name"]) == wanted
                   and row["package_id"] != exclude_id for row in rows)

    def list_public(self, conn: Connection, today: date) -> List[TourPackage]:
        """Lista paquetes activos cuyo viaje todavía no termina."""
        rows = conn.execute(
            "SELECT * FROM tour_packages WHERE status = ? AND end_date >= ? "
            "ORDER BY start_date, name",
            (PackageStatus.ACTIVE.value, date_text(today))).all()
        return [self._to_package(conn, row) for row in rows]

    def list_bookable(self, conn: Connection, today: date) -> List[TourPackage]:
        """Lista paquetes que todavía pueden reservarse."""
        rows = conn.execute(
            "SELECT * FROM tour_packages WHERE status = ? AND available_slots > 0 "
            "AND start_date > ? AND end_date >= ? ORDER BY start_date, name",
            (PackageStatus.ACTIVE.value, date_text(today), date_text(today))).all()
        return [self._to_package(conn, row) for row in rows]

    def list_all(self, conn: Connection) -> List[TourPackage]:
        """Lista todos los paquetes para la vista del administrador."""
        rows = conn.execute(
            "SELECT * FROM tour_packages ORDER BY start_date DESC, package_id DESC").all()
        return [self._to_package(conn, row) for row in rows]

    def set_status(self, conn: Connection, package_id: int, status: PackageStatus) -> None:
        conn.execute("UPDATE tour_packages SET status = ? WHERE package_id = ?",
                     (status.value, package_id))

    def update(self, conn: Connection, package: TourPackage,
               replace_stops: bool = False) -> None:
        """Actualiza el paquete y, si corresponde, reemplaza su itinerario."""
        conn.execute(
            "UPDATE tour_packages SET name=?, description=?, start_date=?, end_date=?, "
            "total_slots=?, available_slots=?, total_price=?, status=? WHERE package_id=?",
            (package.name, package.description, date_text(package.start_date),
             date_text(package.end_date), package.total_slots, package.available_slots,
             str(package.total_price), package.status.value, package.package_id))
        if replace_stops:
            conn.execute("DELETE FROM package_destinations WHERE package_id = ?",
                         (package.package_id,))
            for stop in package.stops:
                conn.execute(
                    "INSERT INTO package_destinations "
                    "(package_id, destination_id, stop_order, stay_days, associated_cost) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (package.package_id, stop.destination_id, stop.stop_order,
                     stop.stay_days, str(stop.associated_cost)))

    def booking_summary(self, conn: Connection, package_id: int) -> Tuple[int, int]:
        """Devuelve cuántas reservas existen y cuántos pasajeros siguen confirmados."""
        row = conn.execute(
            "SELECT COUNT(*) AS booking_count, "
            "COALESCE(SUM(CASE WHEN status = 'CONFIRMED' THEN people_count ELSE 0 END), 0) "
            "AS confirmed_people FROM bookings WHERE package_id = ?",
            (package_id,)).one()
        return int(row["booking_count"]), int(row["confirmed_people"])

    def take_slots(self, conn: Connection, package_id: int, people: int, today: date) -> bool:
        """Resta cupos si todavía hay suficientes y el paquete sigue reservable."""
        result = conn.execute(
            "UPDATE tour_packages SET available_slots = available_slots - ? "
            "WHERE package_id = ? AND status = ? AND start_date > ? "
            "AND end_date >= ? AND available_slots >= ?",
            (people, package_id, PackageStatus.ACTIVE.value,
             date_text(today), date_text(today), people))
        return result.rowcount == 1

    def return_slots(self, conn: Connection, package_id: int, people: int) -> bool:
        """Devuelve cupos sin pasar la capacidad total."""
        result = conn.execute(
            "UPDATE tour_packages SET available_slots = available_slots + ? "
            "WHERE package_id = ? AND available_slots + ? <= total_slots",
            (people, package_id, people))
        return result.rowcount == 1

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
            status=PackageStatus(row["status"]), stops=stops)


# Consultas de reservas.
class BookingRepository:
    def get_by_id(self, conn: Connection, booking_id: int,
                  lock: bool = False) -> Optional[Booking]:
        sql = "SELECT * FROM bookings WHERE booking_id = ?"
        if lock and conn.engine == "mysql":
            sql += " FOR UPDATE"
        row = conn.execute(sql, (booking_id,)).one()
        if row is None:
            return None
        return Booking(
            booking_id=row["booking_id"], user_id=row["user_id"],
            package_id=row["package_id"], people_count=int(row["people_count"]),
            total_price=to_decimal(row["total_price"]),
            booking_date=to_datetime(row["booking_date"]),
            status=BookingStatus(row["status"]))

    def cancel_confirmed(self, conn: Connection, booking_id: int) -> bool:
        """Cambia el estado una sola vez para no devolver cupos duplicados."""
        result = conn.execute(
            "UPDATE bookings SET status = ? WHERE booking_id = ? AND status = ?",
            (BookingStatus.CANCELLED.value, booking_id, BookingStatus.CONFIRMED.value))
        return result.rowcount == 1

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

    def list_by_package(self, conn: Connection, package_id: int) -> List[Booking]:
        """Lista las reservas de un paquete, también las canceladas."""
        rows = conn.execute(
            "SELECT b.*, p.name AS package_name, u.name AS client_name "
            "FROM bookings b "
            "JOIN tour_packages p ON p.package_id = b.package_id "
            "JOIN users u ON u.user_id = b.user_id "
            "WHERE b.package_id = ? ORDER BY b.booking_date DESC, b.booking_id DESC",
            (package_id,)).all()
        return [Booking(
            booking_id=row["booking_id"], user_id=row["user_id"], package_id=row["package_id"],
            people_count=int(row["people_count"]), total_price=to_decimal(row["total_price"]),
            booking_date=to_datetime(row["booking_date"]), status=BookingStatus(row["status"]),
            package_name=row["package_name"], client_name=row["client_name"])
            for row in rows]

    def list_all(self, conn: Connection) -> List[Booking]:
        rows = conn.execute(
            "SELECT b.*, p.name AS package_name, u.name AS client_name "
            "FROM bookings b "
            "JOIN tour_packages p ON p.package_id = b.package_id "
            "JOIN users u ON u.user_id = b.user_id "
            "ORDER BY b.booking_date DESC, b.booking_id DESC").all()
        return [Booking(
            booking_id=row["booking_id"], user_id=row["user_id"], package_id=row["package_id"],
            people_count=int(row["people_count"]), total_price=to_decimal(row["total_price"]),
            booking_date=to_datetime(row["booking_date"]), status=BookingStatus(row["status"]),
            package_name=row["package_name"], client_name=row["client_name"])
            for row in rows]
