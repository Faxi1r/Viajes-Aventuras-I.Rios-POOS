"""Use cases for destination and tour-package catalog management."""
import logging
from datetime import date
from decimal import Decimal
from typing import List, Optional, Sequence, Tuple

from .. import config, messages as m
from ..models import (Destination, DestinationStatus, PackageStatus, RemoveOutcome, Role, TourPackage)
from ..exceptions import (BusinessRuleError, IntegrityViolation, NotFoundError, ValidationError)
from ..data.database import Connection, Database
from ..repositories import DestinationRepository, PackageRepository
from .. import validators as v
from ..validators import Raw
from .auth import Session

log = logging.getLogger("travel_adventure.catalog")
_MIN_COST = Decimal("0.01")
_MAX_COST = Decimal(config.MAX_DAILY_COST)


class DestinationService:
    def __init__(self, db: Database, destinations: DestinationRepository, session: Session):
        self.db, self.repo, self.session = db, destinations, session

    def register(self, name: object, description: object, location: object,
                 daily_cost: object) -> Destination:
        self.session.require_role(Role.ADMIN)
        destination = Destination(
            name=v.clean_text(name, "nombre", config.NAME_MAX),
            description=v.clean_text(description, "descripción", config.DESCRIPTION_MAX),
            location=v.clean_text(location, "ubicación", config.LOCATION_MAX),
            daily_cost=v.clean_money(daily_cost, "costo diario", _MIN_COST, _MAX_COST))
        v.validate_destination(destination)
        with self.db.transaction() as conn:
            destination.destination_id = self.repo.add(conn, destination)
        log.info("Destination created: id=%s", destination.destination_id)
        return destination

    def get(self, destination_id: Raw) -> Destination:
        """One destination, whatever its status (admin only: used by the edit form)."""
        self.session.require_role(Role.ADMIN)
        dest_id = v.clean_int(destination_id, "id", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            d = self.repo.get_by_id(conn, dest_id)
        if d is None:
            raise NotFoundError(m.DESTINATION_NOT_FOUND)
        return d

    def modify(self, destination_id: Raw, name: Optional[object] = None,
               description: Optional[object] = None, location: Optional[object] = None,
               daily_cost: Optional[object] = None,
               status: Optional[DestinationStatus] = None) -> Destination:
        """Change only the fields that are not None."""
        self.session.require_role(Role.ADMIN)
        dest_id = v.clean_int(destination_id, "id", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            d = self.repo.get_by_id(conn, dest_id)
            if d is None:
                raise NotFoundError(m.DESTINATION_NOT_FOUND)
            if name is not None:
                d.name = v.clean_text(name, "nombre", config.NAME_MAX)
            if description is not None:
                d.description = v.clean_text(description, "descripción", config.DESCRIPTION_MAX)
            if location is not None:
                d.location = v.clean_text(location, "ubicación", config.LOCATION_MAX)
            if daily_cost is not None:
                d.daily_cost = v.clean_money(daily_cost, "costo diario", _MIN_COST, _MAX_COST)
            if status is not None:
                d.status = status
            v.validate_destination(d)
            self.repo.update(conn, d)
        log.info("Destination updated: id=%s", dest_id)
        return d

    def reactivate(self, destination_id: Raw) -> Destination:
        return self.modify(destination_id, status=DestinationStatus.AVAILABLE)

    def remove(self, destination_id: Raw) -> RemoveOutcome:
        """Safe delete (RF-05): used by a package -> INACTIVE, otherwise really deleted.

        Old packages and bookings keep working because the row is never
        removed while a package points to it (FK ON DELETE RESTRICT).
        """
        self.session.require_role(Role.ADMIN)
        dest_id = v.clean_int(destination_id, "id", 1, config.MAX_ID)
        outcome: Optional[RemoveOutcome]
        with self.db.transaction() as conn:
            d = self.repo.get_by_id(conn, dest_id)
            if d is None:
                raise NotFoundError(m.DESTINATION_NOT_FOUND)
            if self.repo.is_used_in_packages(conn, dest_id):
                self._retire(conn, d)
                outcome = RemoveOutcome.RETIRED
            else:
                outcome = None
        if outcome is None:
            try:
                with self.db.transaction() as conn:
                    self.repo.delete(conn, dest_id)
                outcome = RemoveOutcome.DELETED
            except IntegrityViolation:
                # A package was created at the same moment. The failed transaction was
                # rolled back, so we retire the destination in a NEW transaction.
                with self.db.transaction() as conn:
                    d = self.repo.get_by_id(conn, dest_id)
                    if d is None:
                        raise NotFoundError(m.DESTINATION_NOT_FOUND) from None
                    self._retire(conn, d)
                outcome = RemoveOutcome.RETIRED
        log.info("Destination %s: id=%s", outcome.value.lower(), dest_id)
        return outcome

    def _retire(self, conn: Connection, d: Destination) -> None:
        d.retire()
        self.repo.update(conn, d)

    def list_available(self) -> List[Destination]:
        """Public list: only AVAILABLE destinations."""
        with self.db.transaction() as conn:
            return self.repo.list_all(conn, only_available=True)

    def list_all(self) -> List[Destination]:
        """Admin list: every destination, including INACTIVE ones."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self.repo.list_all(conn, only_available=False)


class PackageService:
    def __init__(self, db: Database, packages: PackageRepository,
                 destinations: DestinationRepository, session: Session):
        self.db, self.packages, self.destinations, self.session = db, packages, destinations, session

    def create_package(self, name: object, description: object, start_date: object,
                       end_date: object, total_slots: Raw,
                       stops: Sequence[Tuple[Raw, Raw]]) -> TourPackage:
        """Create a package; stops are (destination_id, stay_days) in visit order."""
        self.session.require_role(Role.ADMIN)
        pairs = v.validate_stops_input(stops)
        if len({dest_id for dest_id, _ in pairs}) != len(pairs):
            raise ValidationError(m.DUPLICATE_DESTINATION_IN_PACKAGE)
        slots = v.clean_int(total_slots, "cupos", 1, config.MAX_SLOTS_PER_PACKAGE)
        package = TourPackage(
            name=v.clean_text(name, "nombre", config.NAME_MAX),
            description=v.clean_text(description, "descripción", config.DESCRIPTION_MAX),
            start_date=v.clean_date(start_date, "fecha de inicio"),
            end_date=v.clean_date(end_date, "fecha de fin"),
            total_slots=slots,
            available_slots=slots,
            status=PackageStatus.ACTIVE)

        with self.db.transaction() as conn:
            for dest_id, days in pairs:
                destination = self.destinations.get_by_id(conn, dest_id)
                if destination is None:
                    raise NotFoundError(m.DESTINATION_NOT_FOUND)
                if not destination.is_available:
                    raise BusinessRuleError(m.DESTINATION_NOT_AVAILABLE.format(name=destination.name))
                package.add_destination(destination, days)
            package.total_price = package.calculate_cost()
            v.validate_package(package)
            package.package_id = self.packages.add(conn, package)
        log.info("Package created: id=%s price=%s", package.package_id, package.total_price)
        return package

    def list_public(self) -> List[TourPackage]:
        """Visitor/client catalogue: active trips that have not finished."""
        with self.db.transaction() as conn:
            return self.packages.list_public(conn, date.today())

    def list_bookable(self) -> List[TourPackage]:
        """Compatibility/use-case query for packages that can currently be reserved."""
        with self.db.transaction() as conn:
            return self.packages.list_bookable(conn, date.today())

    def list_all(self) -> List[TourPackage]:
        """Administrator-only view including inactive, sold-out and finished packages."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self.packages.list_all(conn)

    def get_public(self, package_id: Raw) -> TourPackage:
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
        if package is None or not package.is_active or package.end_date < date.today():
            raise NotFoundError(m.PACKAGE_NOT_FOUND)
        return package

    def get(self, package_id: Raw) -> TourPackage:
        self.session.require_role(Role.ADMIN)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
        if package is None:
            raise NotFoundError(m.PACKAGE_NOT_FOUND)
        return package

    def change_status(self, package_id: Raw, status: PackageStatus) -> TourPackage:
        self.session.require_role(Role.ADMIN)
        if not isinstance(status, PackageStatus):
            raise ValidationError(m.PACKAGE_STATUS_INVALID)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
            if package is None:
                raise NotFoundError(m.PACKAGE_NOT_FOUND)
            self.packages.set_status(conn, pid, status)
            package.status = status
        log.info("Package status changed: id=%s status=%s", pid, status.value)
        return package

    def set_active(self, package_id: Raw) -> TourPackage:
        return self.change_status(package_id, PackageStatus.ACTIVE)

    def set_inactive(self, package_id: Raw) -> TourPackage:
        return self.change_status(package_id, PackageStatus.INACTIVE)

    def check_availability(self, package_id: Raw, people: Raw) -> bool:
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        count = v.clean_int(people, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
        if package is None:
            raise NotFoundError(m.PACKAGE_NOT_FOUND)
        return package.check_availability(count, date.today())
