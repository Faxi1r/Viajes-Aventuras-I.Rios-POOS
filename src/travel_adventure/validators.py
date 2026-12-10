"""DataValidator (class diagram: ValidadorDatos) - NFR-02.

Rule of this module: input from a person is `object` (untrusted, may be str or
anything). A `clean_*` function either returns a value of the RIGHT type or
raises ValidationError with a Spanish message. After `clean_*`, the types are
trustworthy ("parse, don't validate").
"""
import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, List, Optional, Tuple, Union

from . import config, messages as m
from .models import (Booking, Destination, DestinationStatus, PackageStatus,
                     TourPackage, User, parse_money)
from .exceptions import ValidationError

Raw = Union[str, int]      # what a service receives from the outside, before validation

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
EMAIL_RE = re.compile(rf"[A-Za-z0-9._%+\-]{{1,64}}@(?:{_LABEL}\.)+[A-Za-z]{{2,}}", re.ASCII)
_INT_RE = re.compile(r"-?[0-9]{1,18}", re.ASCII)


# ---- small building blocks ---------------------------------------------------
def clean_text(value: object, field: str, max_len: int, required: bool = True) -> str:
    """Trim, check length and reject control / invisible / bidi characters."""
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise ValidationError(m.REQUIRED.format(field=field))
        return ""
    if len(text) > max_len:
        raise ValidationError(m.TOO_LONG.format(field=field, max=max_len))
    # Unicode category "C*" = control (\x00, \x7f), format (zero-width, U+202E bidi), unassigned...
    if any(unicodedata.category(c).startswith("C") for c in text):
        raise ValidationError(m.INVALID_CHARS.format(field=field))
    return text


def clean_name(value: object, field: str, max_len: int) -> str:
    """Normalize a display name so duplicate checks are consistent.

    Names keep their original case, but Unicode is normalized and repeated
    whitespace is collapsed. This avoids values such as ``"La  Serena"`` and
    ``" La Serena "`` being treated as different names.
    """
    text = clean_text(value, field, max_len)
    text = " ".join(unicodedata.normalize("NFC", text).split())
    if len(text) > max_len:
        raise ValidationError(m.TOO_LONG.format(field=field, max=max_len))
    return text


def clean_int(value: object, field: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ValidationError(m.INVALID_NUMBER.format(field=field))
    text = str(value).strip()
    if not _INT_RE.fullmatch(text):            # ASCII digits only: no '1_0', no '٣', no '+5'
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
          and len(password.encode("utf-8")) <= config.PASSWORD_MAX_BYTES
          and not any(unicodedata.category(c).startswith("C") for c in password)
          and re.search(r"[a-z]", password) is not None
          and re.search(r"[A-Z]", password) is not None
          and re.search(r"\d", password) is not None)
    if not ok:
        raise ValidationError(m.PASSWORD_WEAK.format(
            min=min_length, max=config.PASSWORD_MAX_BYTES))


# ---- object validators (names follow the class diagram) ------------------------
def validate_user(user: User) -> None:
    clean_text(user.name, "nombre", config.NAME_MAX)
    clean_email(user.email)
    if user.role.value not in ("ADMIN", "CLIENT"):
        raise ValidationError(m.INVALID_ROLE)


def validate_registration(name: object, email: object, password: object,
                          min_password: int = config.PASSWORD_MIN) -> Tuple[str, str]:
    """Check raw sign-up data. Returns the cleaned (name, email)."""
    check_password_strength(password, min_password)
    return clean_text(name, "nombre", config.NAME_MAX), clean_email(email)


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
    if package.end_date <= package.start_date:                 # BPMN P2: end > start
        raise ValidationError(m.DATE_ORDER)
    if package.start_date <= today:
        raise ValidationError(m.DATE_NOT_FUTURE)
    if package.start_date > today + timedelta(days=config.MAX_DAYS_AHEAD):
        raise ValidationError(m.DATE_TOO_FAR.format(days=config.MAX_DAYS_AHEAD))
    if package.trip_days > config.MAX_TRIP_DAYS:
        raise ValidationError(m.TRIP_TOO_LONG.format(days=config.MAX_TRIP_DAYS))
    clean_int(package.total_slots, "cupos", 1, config.MAX_SLOTS_PER_PACKAGE)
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
    ids = [clean_int(s.destination_id, "destino", 1, config.MAX_ID)
           for s in package.stops]
    if len(ids) != len(set(ids)):
        raise ValidationError(m.DUPLICATE_DESTINATION_IN_PACKAGE)
    orders = [clean_int(s.stop_order, "orden del destino", 1,
                        config.MAX_DESTINATIONS_PER_PACKAGE) for s in package.stops]
    if sorted(orders) != list(range(1, len(package.stops) + 1)):
        raise ValidationError(m.INVALID_STOP_ORDER)
    stay_days = [clean_int(stop.stay_days, "días de estadía", 1, config.MAX_STAY_DAYS)
                 for stop in package.stops]
    stays = sum(stay_days)
    if stays > package.trip_days:                              # the stops must fit in the dates
        raise ValidationError(m.STAYS_EXCEED_TRIP.format(stays=stays, trip=package.trip_days))
    clean_money(package.total_price, "precio por persona",
                Decimal("0.01"), Decimal(config.MAX_PACKAGE_PRICE))


def validate_stops_input(stops: Iterable[Tuple[Raw, Raw]]) -> List[Tuple[int, int]]:
    """Check the raw (destination_id, days) pairs before touching the DB."""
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
    clean_int(booking.people_count, "personas", 1, config.MAX_PEOPLE_PER_BOOKING)
    if not Decimal("0.01") <= booking.total_price <= config.MAX_BOOKING_TOTAL:
        raise ValidationError(m.OUT_OF_RANGE.format(
            field="total", min="0.01", max=config.MAX_BOOKING_TOTAL))
