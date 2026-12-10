"""Booking use cases: UC-10 book a package, UC-11 booking history."""
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import List

from .. import config, messages as m
from ..models import Booking, PackageStatus, Role, TourPackage
from ..exceptions import BusinessRuleError, NotFoundError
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

    def _bookable(self, conn: Connection, pid: int, count: int,
                  lock: bool = False) -> TourPackage:
        """The booking rules, in one place (used by `quote` and by `make_booking`)."""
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
        """Total price the client would pay. Changes nothing; the menu shows it before confirming."""
        self.session.require_role(Role.CLIENT)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        count = v.clean_int(people, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)
        with self.db.transaction() as conn:
            package = self._bookable(conn, pid, count)
        return Booking.calculate_total(package.total_price, count)

    def make_booking(self, package_id: Raw, people: Raw) -> Booking:
        """All steps run in ONE transaction: if anything fails, no slots are lost."""
        client = self.session.require_role(Role.CLIENT)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        count = v.clean_int(people, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)

        with self.db.transaction() as conn:
            package = self._bookable(conn, pid, count, lock=True)

            # Real protection against two clients booking the last slots together.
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
        log.info("Booking created: id=%s user_id=%s package_id=%s people=%s",
                 booking.booking_id, client.uid, pid, count)
        return booking

    def get_booking_history(self) -> List[Booking]:
        """The user id comes from the session, never from user input,
        so a client can only read their own bookings."""
        client = self.session.require_role(Role.CLIENT)
        with self.db.transaction() as conn:
            return self.bookings.list_by_user(conn, client.uid)

    def list_all(self) -> List[Booking]:
        """Administrator-only overview; clients must use get_booking_history."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self.bookings.list_all(conn)
