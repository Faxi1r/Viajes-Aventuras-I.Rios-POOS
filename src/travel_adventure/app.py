"""Wires the layers together (one place builds every object)."""
import logging
from dataclasses import dataclass
from typing import Optional

from .config import Settings, startup_warnings
from .data.database import Database
from .repositories import (BookingRepository, DestinationRepository, PackageRepository, UserRepository)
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


def build_services(settings: Settings, create_tables: Optional[bool] = None) -> Services:
    for warning in startup_warnings(settings):
        log.warning("Setup warning: %s", warning)
    db = Database(settings)
    if settings.auto_create_schema if create_tables is None else create_tables:
        db.init_schema()          # CREATE TABLE IF NOT EXISTS + schema check
    else:
        db.check_schema()         # least privilege: only reads
    session = Session()
    users, dests = UserRepository(), DestinationRepository()
    pkgs, books = PackageRepository(), BookingRepository()
    return Services(
        session=session,
        auth=AuthService(db, users, session),
        destinations=DestinationService(db, dests, session),
        packages=PackageService(db, pkgs, dests, session),
        bookings=BookingService(db, books, pkgs, session),
    )
