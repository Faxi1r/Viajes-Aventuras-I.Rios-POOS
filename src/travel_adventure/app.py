"""Crea los servicios y conecta las capas de la aplicación."""
import logging
from dataclasses import dataclass
from typing import Optional

from .config import Settings, startup_warnings
from .data.database import Database
from .repositories import (BookingRepository, DestinationRepository, PackageRepository, UserRepository)
from .services.travel import TravelService
from .services.auth import AuthService, Session
from .services.bookings import BookingService
from .services.catalog import DestinationService, PackageService

log = logging.getLogger("travel_adventure.app")


@dataclass
class Services:
    session: Session
    auth: AuthService
    destinations: DestinationService
    packages: PackageService
    bookings: BookingService
    travel: TravelService


def build_services(settings: Settings, create_tables: Optional[bool] = None) -> Services:
    for warning in startup_warnings(settings):
        log.warning("Setup warning: %s", warning)
    db = Database(settings)
    should_create_schema = settings.auto_create_schema if create_tables is None else create_tables
    if should_create_schema:
        db.init_schema()
    else:
        db.check_schema()
    session = Session()
    users, dests = UserRepository(), DestinationRepository()
    pkgs, books = PackageRepository(), BookingRepository()
    return Services(
        session=session,
        auth=AuthService(db, users, session),
        destinations=DestinationService(db, dests, session),
        packages=PackageService(db, pkgs, dests, session),
        bookings=BookingService(db, books, pkgs, session),
        travel=TravelService(db, pkgs, books, session),
    )
