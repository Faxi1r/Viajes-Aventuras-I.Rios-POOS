"""Validaciones para los datos que llegan desde los formularios."""
import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, List, Optional, Tuple, Union

from . import config, messages as m
from .models import (Booking, BookingStatus, Destination, DestinationStatus,
                     PackageDestination, PackageStatus, Role, TourPackage, User, parse_money)
from .exceptions import ValidationError

Raw = Union[str, int]  # Datos que llegan de un formulario o servicio.

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
EMAIL_RE = re.compile(rf"[A-Za-z0-9._%+\-]{{1,64}}@(?:{_LABEL}\.)+[A-Za-z]{{2,}}", re.ASCII)
_INT_RE = re.compile(r"-?[0-9]{1,18}", re.ASCII)


# Funciones pequeñas que usan los formularios y servicios.
def clean_text(value: object, field: str, max_len: int, required: bool = True) -> str:
    """Limpia el texto y rechaza valores vacíos, largos o con caracteres raros."""
    if value is not None and not isinstance(value, str):
        raise ValidationError(m.INVALID_CHARS.format(field=field))
    if value is not None and any(unicodedata.category(c).startswith("C") for c in value):
        raise ValidationError(m.INVALID_CHARS.format(field=field))
    text = "" if value is None else value.strip()
    if not text:
        if required:
            raise ValidationError(m.REQUIRED.format(field=field))
        return ""
    if len(text) > max_len:
        raise ValidationError(m.TOO_LONG.format(field=field, max=max_len))
    # Rechaza controles y caracteres invisibles o de dirección engañosa.
    if any(unicodedata.category(c).startswith("C") for c in text):
        raise ValidationError(m.INVALID_CHARS.format(field=field))
    return text


def clean_name(value: object, field: str, max_len: int) -> str:
    """Normaliza el nombre para comparar duplicados sin mirar mayúsculas ni espacios."""
    text = clean_text(value, field, max_len)
    text = " ".join(unicodedata.normalize("NFC", text).split())
    if len(text) > max_len:
        raise ValidationError(m.TOO_LONG.format(field=field, max=max_len))
    return text


def clean_person_name(value: object, field: str = "nombre",
                     max_len: int = config.NAME_MAX) -> str:
    """Valida nombres de personas; permite letras, espacios, guiones y apóstrofos."""
    text = " ".join(unicodedata.normalize("NFC", clean_text(value, field, max_len)).split())
    parts = re.split(r"[ '’\-]", text)
    if not parts or any(not part for part in parts):
        raise ValidationError(m.INVALID_PERSON_NAME.format(field=field))
    for part in parts:
        has_letter = False
        previous_was_letter = False
        for char in part:
            category = unicodedata.category(char)
            if category.startswith("L"):
                has_letter = True
                previous_was_letter = True
            elif category.startswith("M") and previous_was_letter:
                continue
            else:
                raise ValidationError(m.INVALID_PERSON_NAME.format(field=field))
        if not has_letter:
            raise ValidationError(m.INVALID_PERSON_NAME.format(field=field))
    return text

def clean_int(value: object, field: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ValidationError(m.INVALID_NUMBER.format(field=field))
    text = str(value).strip()
    if not _INT_RE.fullmatch(text):            # Solo acepta dígitos normales, sin decimales ni signos.
        raise ValidationError(m.INVALID_NUMBER.format(field=field))
    number = int(text)
    if not low <= number <= high:
        raise ValidationError(m.OUT_OF_RANGE.format(field=field, min=low, max=high))
    return number


def clean_money(value: object, field: str, low: Decimal, high: Decimal) -> Decimal:
    try:
        number = parse_money(value)
    except ValueError:
        raise ValidationError(m.INVALID_MONEY.format(field=field)) from None
    if not Decimal(low) <= number <= Decimal(high):
        raise ValidationError(m.OUT_OF_RANGE.format(field=field, min=low, max=high))
    return number


def clean_date(value: object, field: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text, re.ASCII):
        raise ValidationError(m.INVALID_DATE.format(field=field))
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError(m.INVALID_DATE.format(field=field)) from None


def clean_email(value: object) -> str:
    email = clean_text(value, "correo", config.EMAIL_MAX).lower()
    local = email.partition("@")[0]
    if (not EMAIL_RE.fullmatch(email) or ".." in email
            or local.startswith(".") or local.endswith(".")):
        raise ValidationError(m.INVALID_EMAIL)
    return email


def check_password_strength(password: object, min_length: int = config.PASSWORD_MIN) -> None:
    ok = (isinstance(password, str)
          and min_length <= len(password)
          and not any(unicodedata.category(c).startswith("C") for c in password)
          and len(password.encode("utf-8")) <= config.PASSWORD_MAX_BYTES
          and re.search(r"[a-z]", password) is not None
          and re.search(r"[A-Z]", password) is not None
          and re.search(r"[0-9]", password) is not None)
    if not ok:
        raise ValidationError(m.PASSWORD_WEAK.format(
            min=min_length, max=config.PASSWORD_MAX_BYTES))


# Validaciones antes de guardar.
def validate_user(user: User) -> None:
    clean_person_name(user.name, "nombre", config.NAME_MAX)
    clean_email(user.email)
    if not isinstance(user.role, Role):
        raise ValidationError(m.INVALID_ROLE)


def validate_registration(name: object, email: object, password: object,
                          min_password: int = config.PASSWORD_MIN) -> Tuple[str, str]:
    """Valida los datos del registro y devuelve nombre y correo limpios."""
    check_password_strength(password, min_password)
    return clean_person_name(name, "nombre", config.NAME_MAX), clean_email(email)


def validate_destination(destination: Destination) -> None:
    clean_name(destination.name, "nombre", config.NAME_MAX)
    clean_text(destination.description, "descripción", config.DESCRIPTION_MAX)
    clean_text(destination.location, "ubicación", config.LOCATION_MAX)
    clean_money(destination.daily_cost, "costo diario",
                Decimal("0.01"), Decimal(config.MAX_DAILY_COST))
    if not isinstance(destination.status, DestinationStatus):
        raise ValidationError(m.DESTINATION_STATUS_INVALID)


def validate_package(package: TourPackage, today: Optional[date] = None) -> None:
    today = today or date.today()
    clean_name(package.name, "nombre", config.NAME_MAX)
    clean_text(package.description, "descripción", config.DESCRIPTION_MAX)
    if not isinstance(package.status, PackageStatus):
        raise ValidationError(m.PACKAGE_STATUS_INVALID)
    if not isinstance(package.start_date, date) or isinstance(package.start_date, datetime):
        raise ValidationError(m.INVALID_DATE.format(field="fecha de inicio"))
    if not isinstance(package.end_date, date) or isinstance(package.end_date, datetime):
        raise ValidationError(m.INVALID_DATE.format(field="fecha de fin"))
    if package.end_date <= package.start_date:
        raise ValidationError(m.DATE_ORDER)
    if package.start_date <= today:
        raise ValidationError(m.DATE_NOT_FUTURE)
    if package.start_date > today + timedelta(days=config.MAX_DAYS_AHEAD):
        raise ValidationError(m.DATE_TOO_FAR.format(days=config.MAX_DAYS_AHEAD))
    if package.trip_days > config.MAX_TRIP_DAYS:
        raise ValidationError(m.TRIP_TOO_LONG.format(days=config.MAX_TRIP_DAYS))
    if isinstance(package.total_slots, bool) or not isinstance(package.total_slots, int):
        raise ValidationError(m.INVALID_NUMBER.format(field="cupos"))
    if not 1 <= package.total_slots <= config.MAX_SLOTS_PER_PACKAGE:
        raise ValidationError(m.OUT_OF_RANGE.format(
            field="cupos", min=1, max=config.MAX_SLOTS_PER_PACKAGE))
    if not isinstance(package.stops, list) or any(
            not isinstance(stop, PackageDestination) for stop in package.stops):
        raise ValidationError(m.INVALID_STOPS)
    if (isinstance(package.available_slots, bool)
            or not isinstance(package.available_slots, int)
            or not 0 <= package.available_slots <= package.total_slots):
        raise ValidationError(m.OUT_OF_RANGE.format(
            field="cupos disponibles", min=0, max=package.total_slots))
    if len(package.stops) < config.MIN_DESTINATIONS_PER_PACKAGE:
        raise ValidationError(m.NEED_MIN_DESTINATIONS.format(
            min=config.MIN_DESTINATIONS_PER_PACKAGE))
    if len(package.stops) > config.MAX_DESTINATIONS_PER_PACKAGE:
        raise ValidationError(m.TOO_MANY_DESTINATIONS.format(
            max=config.MAX_DESTINATIONS_PER_PACKAGE))
    ids = [clean_int(stop.destination_id, "destino", 1, config.MAX_ID)
           for stop in package.stops]
    if len(ids) != len(set(ids)):
        raise ValidationError(m.DUPLICATE_DESTINATION_IN_PACKAGE)
    orders = [clean_int(s.stop_order, "orden del destino", 1,
                        config.MAX_DESTINATIONS_PER_PACKAGE) for s in package.stops]
    if sorted(orders) != list(range(1, len(package.stops) + 1)):
        raise ValidationError(m.INVALID_STOP_ORDER)
    stay_days = [clean_int(stop.stay_days, "días de estadía", 1, config.MAX_STAY_DAYS)
                 for stop in package.stops]
    stays = sum(stay_days)
    if stays > package.trip_days:
        raise ValidationError(m.STAYS_EXCEED_TRIP.format(stays=stays, trip=package.trip_days))
    stop_costs = [clean_money(stop.associated_cost, "costo de destino",
                              Decimal("0.00"), Decimal(config.MAX_PACKAGE_PRICE))
                  for stop in package.stops]
    expected_price = sum(stop_costs, Decimal("0.00"))
    actual_price = clean_money(package.total_price, "precio por persona",
                               Decimal("0.01"), Decimal(config.MAX_PACKAGE_PRICE))
    if actual_price != expected_price:
        raise ValidationError(m.PACKAGE_PRICE_MISMATCH)


def validate_stops_input(stops: Iterable[Tuple[Raw, Raw]]) -> List[Tuple[int, int]]:
    """Revisa los pares (id de destino, días) antes de consultar la base."""
    try:
        raw_stops = list(stops)
    except TypeError:
        raise ValidationError(m.INVALID_STOPS) from None
    if len(raw_stops) > config.MAX_DESTINATIONS_PER_PACKAGE:
        raise ValidationError(m.TOO_MANY_DESTINATIONS.format(
            max=config.MAX_DESTINATIONS_PER_PACKAGE))
    result: List[Tuple[int, int]] = []
    seen = set()
    for item in raw_stops:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValidationError(m.INVALID_STOPS)
        dest_id, days = item
        clean_id = clean_int(dest_id, "destino", 1, config.MAX_ID)
        if clean_id in seen:
            raise ValidationError(m.DUPLICATE_DESTINATION_IN_PACKAGE)
        seen.add(clean_id)
        result.append((clean_id,
                       clean_int(days, "días de estadía", 1, config.MAX_STAY_DAYS)))
    return result


def validate_booking(booking: Booking) -> None:
    clean_int(booking.user_id, "usuario", 1, config.MAX_ID)
    clean_int(booking.package_id, "paquete", 1, config.MAX_ID)
    clean_int(booking.people_count, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)
    if not isinstance(booking.booking_date, datetime):
        raise ValidationError(m.INVALID_DATE.format(field="fecha de reserva"))
    clean_money(booking.total_price, "total de reserva",
                Decimal("0.01"), Decimal(config.MAX_BOOKING_TOTAL))
    if not isinstance(booking.status, BookingStatus):
        raise ValidationError(m.BOOKING_STATUS_INVALID)
