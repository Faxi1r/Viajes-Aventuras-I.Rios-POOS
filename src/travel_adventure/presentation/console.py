"""Terminal helpers: restrained formatting, no emoji or decorative image-like symbols.

Look
  * headings use a thin separator that fits the terminal;
  * messages use consistent colours when the terminal supports ANSI;
  * packages show price, dates, remaining seats, operational status and itinerary;
  * the prompt is ``label ›`` and line editing (arrows, history) works when the
    platform has `readline`.

Safety
  * every text that comes from the database goes through `safe()`: a control or
    escape character stored there can never reach the terminal;
  * colour is OFF when output is piped, TERM=dumb or NO_COLOR is set
    (https://no-color.org); without UTF-8 the glyphs fall back to ASCII.

No business rules live here.
"""
import getpass
import os
import shutil
import sys
import textwrap
import unicodedata
from datetime import date
from decimal import Decimal
from typing import Callable, List, Optional, Sequence, Tuple, TypeVar

from .. import messages as m
from ..models import Booking, Destination, TourPackage
from ..exceptions import FormCancelled, ValidationError

try:                                   # arrow keys + history for input(); absent on Windows
    import readline  # noqa: F401
    _READLINE = True
except ImportError:                    # pragma: no cover - platform dependent
    _READLINE = False

T = TypeVar("T")

MAX_INPUT_CHARS = 2000      # longer input is REFUSED (not silently cut)
MAX_RETRIES = 5             # a field is asked at most this many times
MARGIN = "  "
GAUGE_CELLS = 10

# Enum values are English (they match the DB); the screen is Spanish.
_STATUS_ES = {"AVAILABLE": "disponible", "INACTIVE": "inactivo",
              "CONFIRMED": "confirmada", "CANCELLED": "cancelada"}
_PACKAGE_STATUS_ES = {
    "AVAILABLE": "DISPONIBLE",
    "SOLD_OUT": "AGOTADO",
    "IN_PROGRESS": "EN CURSO",
    "FINISHED": "FINALIZADO",
    "INACTIVE": "INACTIVO",
}
_PACKAGE_STATUS_COLOR = {
    "AVAILABLE": "32", "SOLD_OUT": "33", "IN_PROGRESS": "36",
    "FINISHED": "2", "INACTIVE": "31",
}
_MONTHS_ES = ("ene", "feb", "mar", "abr", "may", "jun",
              "jul", "ago", "sep", "oct", "nov", "dic")

# ---- capabilities of this terminal (read once) ------------------------------------
_COLOR = (sys.stdout.isatty() and "NO_COLOR" not in os.environ
          and os.environ.get("TERM") != "dumb"
          and (os.name != "nt" or "WT_SESSION" in os.environ))
_UTF8 = (sys.stdout.encoding or "").lower().replace("-", "") == "utf8"
_ACCENT = "38;5;80" if "256" in os.environ.get("TERM", "") or os.environ.get("COLORTERM") else "36"

if _UTF8:
    _RULE, _ARROW, _SEP, _PROMPT, _LINK, _ELLIPSIS = "─", "→", "·", "›", "──", "…"
    _GAUGE_ON, _GAUGE_OFF, _BAR = "▰", "▱", "▎"
else:
    _RULE, _ARROW, _SEP, _PROMPT, _LINK, _ELLIPSIS = "-", "->", "|", ">", "--", "~"
    _GAUGE_ON, _GAUGE_OFF, _BAR = "#", "-", "|"


# ---- text helpers ----------------------------------------------------------------
def _paint(code: str, text: str, prompt: bool = False) -> str:
    """Wrap `text` in an ANSI colour. In a prompt, readline needs the escapes marked."""
    if not _COLOR or not getattr(sys.stdout, "isatty", lambda: False)():
        return text
    start, end = f"\033[{code}m", "\033[0m"
    if prompt and _READLINE:
        start, end = f"\001{start}\002", f"\001{end}\002"
    return f"{start}{text}{end}"


def dim(text: str) -> str:
    return _paint("2", text)


def bold(text: str) -> str:
    return _paint("1", text)


def accent(text: str, prompt: bool = False) -> str:
    return _paint(_ACCENT, text, prompt)


def safe(value: object) -> str:
    """Printable copy of any value: control/format characters become '?'."""
    return "".join("?" if unicodedata.category(c).startswith("C") else c for c in str(value))


def _char_width(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def _vlen(text: str) -> int:
    """Width on screen (accents count 1, CJK counts 2)."""
    return sum(_char_width(c) for c in text)


def _fit(text: str, width: int) -> str:
    """Cut to `width` screen columns, ending in an ellipsis when something was removed."""
    if _vlen(text) <= width:
        return text
    out, used = [], 0
    for char in text:
        w = _char_width(char)
        if used + w > width - 1:
            break
        out.append(char)
        used += w
    return "".join(out) + _ELLIPSIS


def _pad(text: str, width: int, right: bool = False) -> str:
    gap = " " * max(0, width - _vlen(text))
    return gap + text if right else text + gap


def width() -> int:
    """Usable columns: the terminal minus the margin, kept between 60 and 96."""
    return max(60, min(shutil.get_terminal_size((80, 24)).columns - len(MARGIN) * 2, 96))


def money(value: Decimal) -> str:
    return f"${value:,.2f}"


def _day(value: date, with_year: bool = False) -> str:
    text = f"{value.day} {_MONTHS_ES[value.month - 1]}"
    return f"{text} {value.year}" if with_year else text


def period(start: date, end: date) -> str:
    """'10 ene → 17 ene 2027'  (years only where they differ)."""
    if start.year == end.year:
        return f"{_day(start)} {_ARROW} {_day(end, True)}"
    return f"{_day(start, True)} {_ARROW} {_day(end, True)}"


def gauge(available: int, total: int) -> str:
    """Seat gauge: ▰▰▰▰▰▱▱▱▱▱. Never shows an empty bar while seats remain."""
    ratio = available / total if total else 0.0
    filled = GAUGE_CELLS if ratio >= 1 else (max(1, round(ratio * GAUGE_CELLS)) if available else 0)
    code = "32" if ratio > 0.5 else ("33" if ratio > 0.2 else "31")
    return _paint(code, _GAUGE_ON * filled) + dim(_GAUGE_OFF * (GAUGE_CELLS - filled))


def _two_sides(left: str, right: str, plain_left: str, plain_right: str) -> str:
    """`left` ... `right` on one line. The *plain_* copies are used to measure."""
    gap = max(2, width() - _vlen(plain_left) - _vlen(plain_right))
    return f"{MARGIN}{left}{' ' * gap}{right}"


# ---- output ----------------------------------------------------------------------
def banner() -> None:
    """Show the original route-inspired brand header (without emojis)."""
    mark = accent("●") + dim(f"{_LINK}○{_LINK}○") if _UTF8 else "o--o--o"
    print(f"\n{MARGIN}{bold('Viajes Aventura')}   {mark}")
    print(f"{MARGIN}{dim('Sistema de gestión turística')}")

def title(text: str, right: str = "") -> None:
    text, right = safe(text), safe(right)
    used = _vlen(text) + 1 + (_vlen(right) + 1 if right else 0)
    rule = _RULE * max(3, width() - used)
    tail = f" {dim(right)}" if right else ""
    print(f"\n{MARGIN}{bold(text)} {dim(rule)}{tail}")


def _message(kind_code: str, glyph: str, text: str) -> None:
    mark = _paint(kind_code, glyph)
    lines = textwrap.wrap(safe(text), width() - 2) or [""]
    print(f"{MARGIN}{mark} {lines[0]}")
    for extra in lines[1:]:
        print(f"{MARGIN}{' ' * _vlen(glyph)} {extra}")


def ok(text: str) -> None:
    _message("32", _BAR if _COLOR and _UTF8 else "+", text)


def error(text: str) -> None:
    _message("31", _BAR if _COLOR and _UTF8 else "!", text)


def info(text: str) -> None:
    print(f"{MARGIN}{dim(safe(text))}")


def table(headers: Sequence[str], rows: Sequence[Sequence[object]], right: Sequence[int] = (),
          max_width: int = 34, dim_rows: Sequence[int] = ()) -> None:
    """Plain aligned table. `right` = right-aligned columns; `dim_rows` = row indexes to grey out."""
    if not rows:
        return
    cells = [[_fit(safe(c), max_width) for c in row] for row in rows]
    widths = [max([_vlen(h)] + [_vlen(r[i]) for r in cells]) for i, h in enumerate(headers)]
    gaps = 2 * (len(widths) - 1)
    while sum(widths) + gaps > width() and max(widths) > 8:      # narrow terminal: shrink widest
        widths[widths.index(max(widths))] -= 1
    cells = [[_fit(c, widths[i]) for i, c in enumerate(r)] for r in cells]

    def line(values: Sequence[str]) -> str:
        parts = [_pad(v, w, i in right) for i, (v, w) in enumerate(zip(values, widths))]
        return MARGIN + "  ".join(parts).rstrip()

    print(dim(line([_fit(h, w) for h, w in zip(headers, widths)])))
    for index, row in enumerate(cells):
        print(dim(line(row)) if index in dim_rows else line(row))


def show_destinations(items: Sequence[Destination], with_status: bool = False) -> None:
    if not items:
        info("No hay destinos.")
        return
    headers = ["Id", "Destino", "Ubicación", "Costo/día"] + (["Estado"] if with_status else [])
    rows = [[str(d.destination_id), d.name, d.location, money(d.daily_cost)]
            + ([_STATUS_ES[d.status.value]] if with_status else []) for d in items]
    inactive = [i for i, d in enumerate(items) if not d.is_available]
    table(headers, rows, right=(0, 3), dim_rows=inactive)


def _days_label(days: int) -> str:
    return f"{days} día" if days == 1 else f"{days} días"


def show_packages(items: Sequence[TourPackage], admin: bool = False) -> None:
    """Show compact travel tickets with status, price, dates, seats and route."""
    if not items:
        info("No hay paquetes para mostrar.")
        return

    today = date.today()
    for index, package in enumerate(items):
        if index:
            print()

        code = str(package.package_id)
        status = package.display_status(today).value
        status_label = _PACKAGE_STATUS_ES[status]
        status_text = _paint(_PACKAGE_STATUS_COLOR[status], f"[{status_label}]")

        plain_heading = f"{code.rjust(3)}  {safe(package.name)}"
        heading_width = max(12, width() - _vlen(status_label) - 12)
        heading = _fit(plain_heading, heading_width)
        print(_two_sides(
            f"{accent(code.rjust(3))}  {bold(_fit(safe(package.name), heading_width - 5))}",
            status_text,
            heading,
            f"[{status_label}]",
        ))

        price_text = f"{money(package.total_price)} por persona"
        print(f"{MARGIN}     {bold(price_text)}")
        date_text = f"{period(package.start_date, package.end_date)}  |  {_days_label(package.trip_days)}"
        print(f"{MARGIN}     {_fit(date_text, width() - 5)}")

        occupied = max(0, package.total_slots - package.available_slots)
        seat_text = (f"{package.available_slots} disponibles de {package.total_slots}"
                     f" ({occupied} ocupados)")
        gauge_text = gauge(package.available_slots, package.total_slots)
        seat_width = max(8, width() - 5 - len("Cupos: ") - GAUGE_CELLS - 2)
        print(f"{MARGIN}     Cupos: {gauge_text} {_fit(seat_text, seat_width)}")

        route = f" {_LINK} ".join(
            f"{safe(stop.destination_name)} ({_days_label(stop.stay_days)})"
            for stop in package.stops
        )
        print(f"{MARGIN}     Itinerario: {_fit(route, width() - 17)}")

        if admin:
            admin_status = "PUBLICADO" if package.is_active else "RETIRADO"
            info(f"Estado administrativo: {admin_status}")

def show_package_detail(package: TourPackage) -> None:
    """Present a package ticket with clear seat counts before booking."""
    today = date.today()
    status = package.display_status(today).value
    title(f"Paquete {package.package_id}", _PACKAGE_STATUS_ES[status])
    for line in textwrap.wrap(safe(package.name), width() - 4) or [""]:
        print(f"{MARGIN}{bold(line)}")
    for line in textwrap.wrap(safe(package.description), width() - 4) or [""]:
        print(f"{MARGIN}{line}")

    print()
    info(f"Precio por persona: {money(package.total_price)}")
    info(f"Fechas: {period(package.start_date, package.end_date)}")
    info(f"Duración: {_days_label(package.trip_days)}")

    occupied = max(0, package.total_slots - package.available_slots)
    info(f"Cupos disponibles: {package.available_slots} de {package.total_slots}")
    info(f"Cupos ocupados: {occupied}")
    info(f"Estado del paquete: {_PACKAGE_STATUS_ES[status]}")
    print(f"{MARGIN}Disponibilidad: {gauge(package.available_slots, package.total_slots)}")

    print()
    print(f"{MARGIN}{bold('Itinerario del viaje')}")
    for stop in package.stops:
        print(f"{MARGIN}  {stop.stop_order}. {safe(stop.destination_name)}")
        info(f"     Estadía: {_days_label(stop.stay_days)}  |  Costo: {money(stop.associated_cost)}")

def show_bookings(items: Sequence[Booking]) -> None:
    if not items:
        info("Aún no tienes reservas.")
        return
    table(["Reserva", "Paquete", "Pers.", "Total", "Estado", "Fecha"],
          [[str(b.booking_id), b.package_name, str(b.people_count), money(b.total_price),
            _STATUS_ES[b.status.value], b.booking_date.strftime("%Y-%m-%d %H:%M")] for b in items],
          right=(0, 2, 3),
          dim_rows=[i for i, b in enumerate(items) if b.status.value != "CONFIRMED"])
    active = [b for b in items if b.status.value == "CONFIRMED"]
    total = sum((b.total_price for b in active), Decimal("0"))
    print()
    info(f"{len(active)} activa{'s' if len(active) != 1 else ''} {_SEP} {money(total)}")


def show_admin_bookings(items: Sequence[Booking]) -> None:
    """Administrator view with the client and package names; no sensitive fields."""
    if not items:
        info("No hay reservas registradas.")
        return
    table(["Reserva", "Cliente", "Paquete", "Pers.", "Total", "Estado", "Fecha"],
          [[str(item.booking_id), item.client_name, item.package_name,
            str(item.people_count), money(item.total_price), _STATUS_ES[item.status.value],
            item.booking_date.strftime("%Y-%m-%d %H:%M")] for item in items],
          right=(0, 3, 4),
          dim_rows=[i for i, item in enumerate(items) if item.status.value != "CONFIRMED"])


def menu(heading: str, options: Sequence[str], exit_label: str, who: str = "") -> None:
    """Render options in one ordered column so every menu is easy to scan."""
    title(heading, who)
    for number, label in enumerate(options, 1):
        print(f"{MARGIN}{accent(str(number).rjust(2))}  {safe(label)}")
    print(f"{MARGIN}{dim('0'.rjust(2))}  {dim(safe(exit_label))}")

def form_hint() -> None:
    info("Ingresa 0 en cualquier campo para cancelar y volver al menú anterior.")


def _cancel_requested(text: str) -> str:
    if text.strip() == "0":
        raise FormCancelled()
    return text


def _prompt(label: str) -> str:
    return f"{MARGIN}{dim(label)} {accent(_PROMPT, prompt=True)} "


def ask(label: str, *, allow_zero: bool = False) -> str:
    """Read one line. Too-long input is refused, never silently truncated.

    EOFError (Ctrl+D / closed stdin) and KeyboardInterrupt (Ctrl+C) are NOT caught
    here: the caller decides (cancel the form, or leave the program).
    """
    text = input(_prompt(label))
    if not allow_zero:
        text = _cancel_requested(text)
    if len(text) > MAX_INPUT_CHARS:
        raise ValidationError(m.TOO_LONG.format(field="entrada", max=MAX_INPUT_CHARS))
    return text.strip()


def ask_secret(label: str) -> str:
    text = _cancel_requested(getpass.getpass(f"{MARGIN}{label} {_PROMPT} "))
    if len(text) > MAX_INPUT_CHARS:
        raise ValidationError(m.TOO_LONG.format(field="entrada", max=MAX_INPUT_CHARS))
    return text


def _loop(label: str, cleaner: Callable[[str], T], blank_ok: bool) -> Optional[T]:
    """Ask again ONLY this field until `cleaner` accepts it (max MAX_RETRIES)."""
    for _ in range(MAX_RETRIES):
        try:
            raw = ask(label)
            if not raw and blank_ok:
                return None
            return cleaner(raw)
        except ValidationError as exc:
            error(str(exc))
    raise ValidationError(m.TOO_MANY_RETRIES)


def ask_valid(label: str, cleaner: Callable[[str], T]) -> T:
    result = _loop(label, cleaner, blank_ok=False)
    if result is None:                               # unreachable; keeps the types honest
        raise ValidationError(m.TOO_MANY_RETRIES)
    return result


def ask_optional(label: str, cleaner: Callable[[str], T]) -> Optional[T]:
    """Blank answer = None (keep the current value)."""
    return _loop(label, cleaner, blank_ok=True)


def confirm(question: str) -> bool:
    return ask(f"{question} [s/N]").lower() in ("s", "si", "sí", "y", "yes")


def new_password(check: Callable[[str], None]) -> str:
    """Ask twice (a typo here would lock the user out for good) and check strength."""
    for _ in range(MAX_RETRIES):
        first = ask_secret("Contraseña")
        try:
            check(first)
        except ValidationError as exc:
            error(str(exc))
            continue
        if ask_secret("Repite la contraseña") == first:
            return first
        error(m.PASSWORD_MISMATCH)
    raise ValidationError(m.TOO_MANY_RETRIES)
