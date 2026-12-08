"""Core entities, enums and money helpers for Viajes Aventura.

This module contains data structures and small domain rules. It does not read
from the terminal or execute SQL.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum
import re
from typing import Any, List, Optional

from .security import verify_password


# ---- Enums ----------------------------------------------------------------------
class Role(str, Enum):
    ADMIN = "ADMIN"
    CLIENT = "CLIENT"


class DestinationStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    INACTIVE = "INACTIVE"


class BookingStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class RemoveOutcome(str, Enum):
    """What happened when an admin removed a destination (RF-05)."""
    DELETED = "DELETED"
    RETIRED = "RETIRED"


# ---- Money helpers --------------------------------------------------------------
TWO_PLACES = Decimal("0.01")
_MONEY_TEXT_RE = re.compile(r"[0-9]{1,15}(?:\.[0-9]{1,2})?", re.ASCII)


def to_money(value: object) -> Decimal:
    """Convert internal values to Decimal rounded to two decimal places."""
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("not a number") from None
    if not number.is_finite() or abs(number) > Decimal("1e15"):
        raise ValueError("not a usable number")
    return number.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def parse_money(value: object) -> Decimal:
    """Strictly parse untrusted monetary text (digits and optional decimal part)."""
    text = str(value).strip()
    if not _MONEY_TEXT_RE.fullmatch(text):
        raise ValueError("bad money format")
    return Decimal(text).quantize(TWO_PLACES)


# ---- User entities --------------------------------------------------------------
@dataclass
class User(ABC):
    name: str
    email: str
    password_hash: str
    user_id: Optional[int] = None
    failed_attempts: int = 0
    is_locked: bool = False

    @property
    @abstractmethod
    def role(self) -> Role:
        """Role stored in users.role."""

    @property
    def uid(self) -> int:
        """The database id. Fails loudly if the user was never saved."""
        if self.user_id is None:
            raise ValueError("user has no id yet")
        return self.user_id

    def verify_password(self, password: str) -> bool:
        return verify_password(password, self.password_hash)


class Client(User):
    @property
    def role(self) -> Role:
        return Role.CLIENT


class Admin(User):
    @property
    def role(self) -> Role:
        return Role.ADMIN


def user_from_role(role: str, **fields: Any) -> User:
    """Build the right subclass from users.role."""
    if role == Role.ADMIN.value:
        return Admin(**fields)
    if role == Role.CLIENT.value:
        return Client(**fields)
    raise ValueError("unknown role")


# ---- Destination entity ---------------------------------------------------------
@dataclass
class Destination:
    name: str
    description: str
    location: str
    daily_cost: Decimal
    status: DestinationStatus = DestinationStatus.AVAILABLE
    destination_id: Optional[int] = None

    @property
    def is_available(self) -> bool:
        return self.status == DestinationStatus.AVAILABLE

    def retire(self) -> None:
        """Soft delete: keep destinations used by existing packages (RF-05)."""
        self.status = DestinationStatus.INACTIVE


# ---- Tour package entities ------------------------------------------------------
@dataclass
class PackageDestination:
    """One stop of a package: destination, days, cost and visit order."""
    destination_id: int
    stay_days: int
    associated_cost: Decimal
    stop_order: int
    destination_name: str = ""

    def get_cost(self) -> Decimal:
        return self.associated_cost


@dataclass
class TourPackage:
    name: str
    description: str
    start_date: date
    end_date: date
    total_slots: int
    available_slots: int
    total_price: Decimal = Decimal("0.00")
    is_available: bool = True
    package_id: Optional[int] = None
    stops: List[PackageDestination] = field(default_factory=list)

    def add_destination(self, destination: Destination, days: int) -> None:
        """Add an available destination that is not already in the package."""
        if not destination.is_available:
            raise ValueError("destination not available")
        if any(stop.destination_id == destination.destination_id for stop in self.stops):
            raise ValueError("destination repeated")
        cost = to_money(destination.daily_cost * days)
        if destination.destination_id is None:
            raise ValueError("destination not saved")
        self.stops.append(PackageDestination(
            destination.destination_id, days, cost, len(self.stops) + 1, destination.name))

    def calculate_cost(self) -> Decimal:
        """Price per person = sum of all stop costs."""
        return to_money(sum((stop.get_cost() for stop in self.stops), Decimal("0")))

    def check_availability(self, people: int, today: Optional[date] = None) -> bool:
        """Check package state, remaining slots and (when given) start date."""
        if today is not None and self.start_date <= today:
            return False
        return self.is_available and 0 < people <= self.available_slots

    def take_slots(self, people: int) -> None:
        """In-memory update only; the repository performs the atomic database update."""
        if not self.check_availability(people):
            raise ValueError("not enough slots")
        self.available_slots -= people
        if self.available_slots == 0:
            self.is_available = False

    @property
    def trip_days(self) -> int:
        return (self.end_date - self.start_date).days


# ---- Booking entity -------------------------------------------------------------
@dataclass
class Booking:
    user_id: int
    package_id: int
    people_count: int
    total_price: Decimal
    booking_date: datetime
    status: BookingStatus = BookingStatus.CONFIRMED
    booking_id: Optional[int] = None
    package_name: str = ""  # filled only when reading history (JOIN)

    @staticmethod
    def calculate_total(unit_price: Decimal, people: int) -> Decimal:
        return to_money(unit_price * people)
