"""Reglas para administrar destinos y paquetes turísticos."""
import logging
from datetime import date
from decimal import Decimal
from typing import List, Optional, Sequence, Tuple

from .. import config, messages as m
from ..models import (Destination, DestinationStatus, PackageStatus, Role, TourPackage)
from ..exceptions import (BusinessRuleError, NotFoundError, ValidationError)
from ..data.database import Database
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
            name=v.clean_name(name, "nombre", config.NAME_MAX),
            description=v.clean_text(description, "descripción", config.DESCRIPTION_MAX),
            location=v.clean_text(location, "ubicación", config.LOCATION_MAX),
            daily_cost=v.clean_money(daily_cost, "costo diario", _MIN_COST, _MAX_COST))
        v.validate_destination(destination)
        with self.db.transaction() as conn:
            if self.repo.name_exists(conn, destination.name):
                raise BusinessRuleError(m.DESTINATION_NAME_TAKEN)
            destination.destination_id = self.repo.add(conn, destination)
        log.info("Destination created: id=%s", destination.destination_id)
        return destination

    def get(self, destination_id: Raw) -> Destination:
        """Busca un destino para el formulario de administración."""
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
        """Actualiza solo los campos que recibieron un valor."""
        self.session.require_role(Role.ADMIN)
        dest_id = v.clean_int(destination_id, "id", 1, config.MAX_ID)
        if status is not None and not isinstance(status, DestinationStatus):
            raise ValidationError(m.DESTINATION_STATUS_INVALID)
        with self.db.transaction() as conn:
            d = self.repo.get_by_id(conn, dest_id, lock=True)
            if d is None:
                raise NotFoundError(m.DESTINATION_NOT_FOUND)
            if name is not None:
                d.name = v.clean_name(name, "nombre", config.NAME_MAX)
                if self.repo.name_exists(conn, d.name, exclude_id=dest_id):
                    raise BusinessRuleError(m.DESTINATION_NAME_TAKEN)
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
        """Reactiva el destino sin cambiar su ID."""
        self.session.require_role(Role.ADMIN)
        dest_id = v.clean_int(destination_id, "id", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            destination = self.repo.get_by_id(conn, dest_id, lock=True)
            if destination is None:
                raise NotFoundError(m.DESTINATION_NOT_FOUND)
            if destination.status != DestinationStatus.INACTIVE:
                raise BusinessRuleError(m.DESTINATION_NOT_INACTIVE)
            destination.status = DestinationStatus.AVAILABLE
            self.repo.update(conn, destination)
        log.info("Destination reactivated: id=%s", dest_id)
        return destination

    def deactivate(self, destination_id: Raw) -> Destination:
        """Desactiva el destino sin borrar sus datos ni romper itinerarios anteriores."""
        self.session.require_role(Role.ADMIN)
        dest_id = v.clean_int(destination_id, "id", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            destination = self.repo.get_by_id(conn, dest_id, lock=True)
            if destination is None:
                raise NotFoundError(m.DESTINATION_NOT_FOUND)
            if destination.status == DestinationStatus.INACTIVE:
                raise BusinessRuleError(m.DESTINATION_ALREADY_INACTIVE)
            destination.deactivate()
            self.repo.update(conn, destination)
        log.info("Destination deactivated: id=%s", dest_id)
        return destination

    def list_inactive(self) -> List[Destination]:
        """Lista solo los destinos que están inactivos."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self.repo.list_inactive(conn)

    def list_available(self) -> List[Destination]:
        """Lista de destinos que se pueden usar en paquetes nuevos."""
        with self.db.transaction() as conn:
            return self.repo.list_all(conn, only_available=True)

    def list_all(self) -> List[Destination]:
        """Lista administrativa, incluidos los destinos inactivos."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self.repo.list_all(conn, only_available=False)


class PackageService:
    def __init__(self, db: Database, packages: PackageRepository,
                 destinations: DestinationRepository, session: Session):
        self.db, self.packages, self.destinations, self.session = db, packages, destinations, session

    def _build_package(self, conn, name: object, description: object, start_date: object,
                       end_date: object, total_slots: Raw,
                       stops: Sequence[Tuple[Raw, Raw]]) -> TourPackage:
        """Arma y valida un paquete sin guardarlo todavía."""
        pairs = v.validate_stops_input(stops)
        slots = v.clean_int(total_slots, "cupos", 1, config.MAX_SLOTS_PER_PACKAGE)
        package = TourPackage(
            name=v.clean_name(name, "nombre", config.NAME_MAX),
            description=v.clean_text(description, "descripción", config.DESCRIPTION_MAX),
            start_date=v.clean_date(start_date, "fecha de inicio"),
            end_date=v.clean_date(end_date, "fecha de fin"),
            total_slots=slots, available_slots=slots, status=PackageStatus.ACTIVE)
        if self.packages.name_exists(conn, package.name):
            raise BusinessRuleError(m.PACKAGE_NAME_TAKEN)
        for dest_id, days in pairs:
            destination = self.destinations.get_by_id(conn, dest_id, lock=True)
            if destination is None:
                raise NotFoundError(m.DESTINATION_NOT_FOUND)
            if not destination.is_available:
                raise BusinessRuleError(m.DESTINATION_NOT_AVAILABLE.format(name=destination.name))
            package.add_destination(destination, days)
        package.total_price = package.calculate_cost()
        v.validate_package(package)
        return package

    def preview_package(self, name: object, description: object, start_date: object,
                        end_date: object, total_slots: Raw,
                        stops: Sequence[Tuple[Raw, Raw]]) -> TourPackage:
        """Calcula y valida la vista previa sin guardar el paquete."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            return self._build_package(conn, name, description, start_date, end_date,
                                       total_slots, stops)

    def create_package(self, name: object, description: object, start_date: object,
                       end_date: object, total_slots: Raw,
                       stops: Sequence[Tuple[Raw, Raw]]) -> TourPackage:
        """Crea un paquete y guarda sus destinos en orden de visita."""
        self.session.require_role(Role.ADMIN)
        with self.db.transaction() as conn:
            package = self._build_package(conn, name, description, start_date, end_date,
                                          total_slots, stops)
            package.package_id = self.packages.add(conn, package)
        log.info("Package created: id=%s price=%s", package.package_id, package.total_price)
        return package

    def list_public(self) -> List[TourPackage]:
        """Catálogo público: paquetes activos que no han terminado."""
        with self.db.transaction() as conn:
            return self.packages.list_public(conn, date.today())

    def list_bookable(self) -> List[TourPackage]:
        """Comprueba si un paquete todavía se puede reservar."""
        with self.db.transaction() as conn:
            return self.packages.list_bookable(conn, date.today())

    def list_all(self) -> List[TourPackage]:
        """Lista administrativa con todos los estados de paquetes."""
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
            package = self.packages.get_by_id(conn, pid, lock=True)
            if package is None:
                raise NotFoundError(m.PACKAGE_NOT_FOUND)
            if status == PackageStatus.ACTIVE and package.end_date < date.today():
                raise BusinessRuleError(m.PACKAGE_FINISHED_CANNOT_PUBLISH)
            self.packages.set_status(conn, pid, status)
            package.status = status
        log.info("Package status changed: id=%s status=%s", pid, status.value)
        return package

    def set_active(self, package_id: Raw) -> TourPackage:
        return self.change_status(package_id, PackageStatus.ACTIVE)

    def set_inactive(self, package_id: Raw) -> TourPackage:
        return self.change_status(package_id, PackageStatus.INACTIVE)

    def has_bookings(self, package_id: Raw) -> bool:
        """Consulta el historial para aplicar las reglas de edición."""
        self.session.require_role(Role.ADMIN)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
            if package is None:
                raise NotFoundError(m.PACKAGE_NOT_FOUND)
            booking_count, _ = self.packages.booking_summary(conn, pid)
        return booking_count > 0

    def modify_package(self, package_id: Raw, name: Optional[object] = None,
                       description: Optional[object] = None,
                       start_date: Optional[object] = None,
                       end_date: Optional[object] = None,
                       total_slots: Optional[Raw] = None,
                       stops: Optional[Sequence[Tuple[Raw, Raw]]] = None) -> TourPackage:
        """Modifica el paquete sin alterar datos que ya quedaron ligados a reservas."""
        self.session.require_role(Role.ADMIN)
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        cleaned_stops = v.validate_stops_input(stops) if stops is not None else None
        cleaned_name = v.clean_name(name, "nombre", config.NAME_MAX) if name is not None else None
        cleaned_description = (v.clean_text(description, "descripción", config.DESCRIPTION_MAX)
                               if description is not None else None)
        cleaned_start = v.clean_date(start_date, "fecha de salida") if start_date is not None else None
        cleaned_end = v.clean_date(end_date, "fecha de regreso") if end_date is not None else None
        cleaned_slots = (v.clean_int(total_slots, "cupos", 1, config.MAX_SLOTS_PER_PACKAGE)
                         if total_slots is not None else None)

        if all(value is None for value in
               (cleaned_name, cleaned_description, cleaned_start, cleaned_end,
                cleaned_slots, cleaned_stops)):
            raise ValidationError(m.NOTHING_TO_CHANGE)

        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid, lock=True)
            if package is None:
                raise NotFoundError(m.PACKAGE_NOT_FOUND)

            booking_count, confirmed_people = self.packages.booking_summary(conn, pid)
            has_history = booking_count > 0
            changes_identity_or_schedule = any(value is not None for value in
                                                (cleaned_name, cleaned_start, cleaned_end,
                                                 cleaned_stops))
            if has_history and changes_identity_or_schedule:
                raise BusinessRuleError(m.PACKAGE_HAS_BOOKINGS)

            if package.start_date <= date.today():
                raise BusinessRuleError(m.PACKAGE_ALREADY_STARTED_EDIT)

            if confirmed_people > package.total_slots:
                raise BusinessRuleError(
                    m.PACKAGE_CAPACITY_BELOW_BOOKED.format(people=confirmed_people))

            # Recalcula cupos por si la base antigua tenía un valor desactualizado.
            expected_available = package.total_slots - confirmed_people
            if package.available_slots != expected_available:
                package.available_slots = expected_available

            if cleaned_name is not None:
                if self.packages.name_exists(conn, cleaned_name, exclude_id=pid):
                    raise BusinessRuleError(m.PACKAGE_NAME_TAKEN)
                package.name = cleaned_name
            if cleaned_description is not None:
                package.description = cleaned_description
            if cleaned_start is not None:
                package.start_date = cleaned_start
            if cleaned_end is not None:
                package.end_date = cleaned_end

            replace_stops = cleaned_stops is not None
            if replace_stops:
                package.stops = []
                for destination_id, days in cleaned_stops:
                    destination = self.destinations.get_by_id(conn, destination_id, lock=True)
                    if destination is None:
                        raise NotFoundError(m.DESTINATION_NOT_FOUND)
                    if not destination.is_available:
                        raise BusinessRuleError(
                            m.DESTINATION_NOT_AVAILABLE.format(name=destination.name))
                    package.add_destination(destination, days)
                package.total_price = package.calculate_cost()

            if cleaned_slots is not None:
                if cleaned_slots < confirmed_people:
                    raise BusinessRuleError(
                        m.PACKAGE_CAPACITY_BELOW_BOOKED.format(people=confirmed_people))
                package.total_slots = cleaned_slots
                package.available_slots = cleaned_slots - confirmed_people

            v.validate_package(package)
            self.packages.update(conn, package, replace_stops=replace_stops)

        log.info("Package updated: id=%s", pid)
        return package

    def check_availability(self, package_id: Raw, people: Raw) -> bool:
        pid = v.clean_int(package_id, "paquete", 1, config.MAX_ID)
        count = v.clean_int(people, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)
        with self.db.transaction() as conn:
            package = self.packages.get_by_id(conn, pid)
        if package is None:
            raise NotFoundError(m.PACKAGE_NOT_FOUND)
        return package.check_availability(count, date.today())
