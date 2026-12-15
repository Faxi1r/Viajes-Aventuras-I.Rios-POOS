"""Clases principales, estados y cálculos de dinero."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum
import re
from typing import Any, List, Optional

from .security import verify_password


# Estados y roles.
class Role(str, Enum):
    ADMIN = "ADMIN"
    CLIENT = "CLIENT"


class DestinationStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    INACTIVE = "INACTIVE"


class PackageStatus(str, Enum):
    """Estado que el administrador guarda en la base de datos."""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class PackageDisplayStatus(str, Enum):
    """Estado que se calcula con fechas, publicación y cupos."""
    AVAILABLE = "AVAILABLE"
    SOLD_OUT = "SOLD_OUT"
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"
    INACTIVE = "INACTIVE"


class BookingStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


# Funciones para manejar importes.
TWO_PLACES = Decimal("0.01")
_MONEY_TEXT_RE = re.compile(r"[0-9]{1,15}(?:\.[0-9]{1,2})?", re.ASCII)


def to_money(value: object) -> Decimal:
    """Convierte un importe a dos decimales."""
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("not a number") from None
    if not number.is_finite() or abs(number) > Decimal("1e15"):
        raise ValueError("not a usable number")
    return number.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def parse_money(value: object) -> Decimal:
    """Lee un importe sin aceptar texto extra ni redondeos ocultos."""
    text = str(value).strip()
    if not _MONEY_TEXT_RE.fullmatch(text):
        raise ValueError("bad money format")
    return Decimal(text).quantize(TWO_PLACES)


# Usuarios.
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
        """Rol guardado en users.role."""

    @property
    def uid(self) -> int:
        """Devuelve el ID; falla si el usuario todavía no se guardó."""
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
    """Crea Client o Admin según el rol de la base de datos."""
    if role == Role.ADMIN.value:
        return Admin(**fields)
    if role == Role.CLIENT.value:
        return Client(**fields)
    raise ValueError("unknown role")


# Destinos.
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

    def deactivate(self) -> None:
        """Lo saca de los paquetes nuevos, pero conserva el registro."""
        self.status = DestinationStatus.INACTIVE


# Paquetes e itinerarios.
@dataclass
class PackageDestination:
    """Una parada del itinerario y sus datos."""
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
    status: PackageStatus = PackageStatus.ACTIVE
    package_id: Optional[int] = None
    stops: List[PackageDestination] = field(default_factory=list)

    def add_destination(self, destination: Destination, days: int) -> None:
        """Agrega un destino activo que no esté repetido."""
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
        """Suma el costo de cada parada para obtener el precio por persona."""
        return to_money(sum((stop.get_cost() for stop in self.stops), Decimal("0")))

    @property
    def is_active(self) -> bool:
        return self.status == PackageStatus.ACTIVE

    def display_status(self, today: Optional[date] = None) -> PackageDisplayStatus:
        """Calcula si está disponible, agotado, en curso o finalizado."""
        today = today or date.today()
        if not self.is_active:
            return PackageDisplayStatus.INACTIVE
        if self.end_date < today:
            return PackageDisplayStatus.FINISHED
        if self.start_date <= today <= self.end_date:
            return PackageDisplayStatus.IN_PROGRESS
        if self.available_slots <= 0:
            return PackageDisplayStatus.SOLD_OUT
        return PackageDisplayStatus.AVAILABLE

    def can_book(self, today: Optional[date] = None) -> bool:
        """Se puede reservar si está publicado, no ha salido y tiene cupos."""
        today = today or date.today()
        return (self.is_active and self.start_date > today
                and self.end_date >= today and self.available_slots > 0)

    def check_availability(self, people: int, today: Optional[date] = None) -> bool:
        return self.can_book(today) and 0 < people <= self.available_slots

    def take_slots(self, people: int) -> None:
        """Descuenta cupos en el objeto; no cambia el estado publicado."""
        if not self.check_availability(people):
            raise ValueError("not enough slots")
        self.available_slots -= people

    @property
    def trip_days(self) -> int:
        return (self.end_date - self.start_date).days


# Reservas.
@dataclass
class Booking:
    user_id: int
    package_id: int
    people_count: int
    total_price: Decimal
    booking_date: datetime
    status: BookingStatus = BookingStatus.CONFIRMED
    booking_id: Optional[int] = None
    package_name: str = ""  # Se completa al consultar el historial.
    client_name: str = ""   # Se usa en el listado de reservas del administrador.

    @staticmethod
    def calculate_total(unit_price: Decimal, people: int) -> Decimal:
        return to_money(unit_price * people)


class TravelStageStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


@dataclass(frozen=True)
class Passenger:
    passenger_id: int
    booking_id: int
    name: str


@dataclass(frozen=True)
class Departure:
    departure_id: int
    template_package_id: int
    offer_package_id: int


@dataclass(frozen=True)
class TravelProgress:
    passenger_id: int
    booking_id: int
    stop_order: int
    status: TravelStageStatus
    changed_at: datetime
    admin_id: int
