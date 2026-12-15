"""Operaciones de reserva: cotizar, registrar, consultar y cancelar."""
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import List

from .. import config, messages as m
from ..models import Booking, BookingStatus, PackageStatus, Role, TourPackage
from ..exceptions import BusinessRuleError, DatabaseError, NotFoundError, PermissionDeniedError
from ..travel_repositories import PassengerRepository, StageRepository
from ..repositories import BookingRepository, PackageRepository
from ..data.database import Connection, Database
from .. import validators as v
from ..validators import Raw
from .auth import Session

log = logging.getLogger("travel_adventure.bookings")


class BookingService:
    def __init__(self, db: Database, bookings: BookingRepository,
                 packages: PackageRepository, session: Session):
        self.db, self.bookings, self.packages, self.session = db, bookings, packages, session
        self.passengers, self.stages = PassengerRepository(), StageRepository()

    def _bookable(self, conn: Connection, pid: int, count: int,
                  lock: bool = False) -> TourPackage:
        """Reglas comunes para cotizar y registrar una reserva."""
        package = self.packages.get_by_id(conn, pid, lock=lock)
        if package is None:
            raise NotFoundError(m.PACKAGE_NOT_FOUND)
        if package.status != PackageStatus.ACTIVE:
            raise BusinessRuleError(m.PACKAGE_INACTIVE)
        if package.end_date < date.today():
            raise BusinessRuleError(m.PACKAGE_NOT_BOOKABLE)
        if package.start_date <= date.today():
            raise BusinessRuleError(m.PACKAGE_ALREADY_STARTED)
        if package.available_slots <= 0:
            raise BusinessRuleError(m.PACKAGE_NOT_BOOKABLE)
        if count > package.available_slots:
            raise BusinessRuleError(m.NOT_ENOUGH_SLOTS.format(available=package.available_slots))
        return package

    def quote(self, package_id: Raw, people: Raw) -> Decimal:
        """Calcula el total para mostrarlo antes de confirmar. No guarda nada."""
        self.session.require_role(Role.CLIENT)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        count = v.clean_int(people, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)
        with self.db.transaction() as conn:
            package = self._bookable(conn, pid, count)
        return Booking.calculate_total(package.total_price, count)

    def make_booking(self, package_id: Raw, people: Raw, passenger_names=None, expected_total=None) -> Booking:
        """Registra la reserva y descuenta cupos en la misma transacción."""
        client = self.session.require_role(Role.CLIENT)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        count = v.clean_int(people, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)

        if not isinstance(passenger_names, (list, tuple)) or len(passenger_names) != count:
            raise v.ValidationError("Debes identificar a todos los pasajeros.")
        names = [v.clean_person_name(name) for name in passenger_names]
        with self.db.transaction() as conn:
            package = self._bookable(conn, pid, count, lock=True)
            if expected_total is not None and Booking.calculate_total(package.total_price, count) != expected_total:
                raise BusinessRuleError("El precio cambió. Cotiza nuevamente.")

            # Evita que dos clientes se queden con los mismos últimos cupos.
            if not self.packages.take_slots(conn, pid, count, date.today()):
                fresh = self.packages.get_by_id(conn, pid)
                raise BusinessRuleError(m.NOT_ENOUGH_SLOTS.format(
                    available=fresh.available_slots if fresh else 0))

            booking = Booking(
                user_id=client.uid, package_id=pid, people_count=count,
                total_price=Booking.calculate_total(package.total_price, count),
                booking_date=datetime.now().replace(microsecond=0))
            v.validate_booking(booking)
            booking.booking_id = self.bookings.add(conn, booking)
            for stop in package.stops:
                self.stages.add(conn, booking.booking_id, stop)
            for name in names:
                self.passengers.add(conn, booking.booking_id, name)
        log.info("Booking created: id=%s user_id=%s package_id=%s people=%s",
                 booking.booking_id, client.uid, pid, count)
        return booking

    def get_booking_history(self) -> List[Booking]:
        """Usa el ID de la sesión para mostrar solo las reservas del cliente actual."""
        client = self.session.require_role(Role.CLIENT)
        with self.db.transaction() as conn:
            return self.bookings.list_by_user(conn, client.uid)

    def list_all(self) -> List[Booking]:
        """Lista general de reservas, solo para administradores."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self.bookings.list_all(conn)

    def tracking_by_package(self, package_id: Raw) -> tuple[TourPackage, List[Booking]]:
        """Muestra las reservas de un paquete y sus cupos actuales."""
        self.session.require_role(Role.ADMIN)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
            if package is None:
                raise NotFoundError(m.PACKAGE_NOT_FOUND)
            items = self.bookings.list_by_package(conn, pid)
        return package, items

    def cancel_booking(self, booking_id: Raw) -> Booking:
        """Cancela una reserva confirmada y devuelve sus cupos en la misma transacción."""
        actor = self.session.require_login()
        bid = v.clean_int(booking_id, "reserva", 1, config.MAX_ID)

        with self.db.transaction() as conn:
            initial = self.bookings.get_by_id(conn, bid)
            if initial is None:
                raise NotFoundError(m.BOOKING_NOT_FOUND)

            package = self.packages.get_by_id(conn, initial.package_id, lock=True)
            if package is None:
                # Una reserva sin paquete indica un problema de integridad.
                raise DatabaseError(m.BOOKING_CUPOS_INCONSISTENT)

            booking = self.bookings.get_by_id(conn, bid, lock=True)
            if booking is None:
                raise NotFoundError(m.BOOKING_NOT_FOUND)

            if actor.role == Role.CLIENT and booking.user_id != actor.uid:
                raise PermissionDeniedError(m.BOOKING_NOT_OWNED)
            if actor.role not in (Role.CLIENT, Role.ADMIN):
                raise PermissionDeniedError(m.ACCESS_DENIED)
            if booking.status != BookingStatus.CONFIRMED:
                raise BusinessRuleError(m.BOOKING_NOT_CONFIRMED)
            if package.start_date <= date.today():
                raise BusinessRuleError(m.BOOKING_CANCEL_DEPARTED)

            if not self.bookings.cancel_confirmed(conn, bid):
                raise BusinessRuleError(m.BOOKING_NOT_CONFIRMED)
            if not self.packages.return_slots(conn, package.package_id, booking.people_count):
                # Al lanzar el error, la transacción revierte ambos cambios.
                raise DatabaseError(m.BOOKING_CUPOS_INCONSISTENT)

            booking.status = BookingStatus.CANCELLED

        log.info("Booking cancelled: id=%s actor_id=%s seats_returned=%s",
                 bid, actor.uid, booking.people_count)
        return booking

