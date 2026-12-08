"""Text menus. Reads input, shows results, no business rules (services own them).

Error policy (the part the teacher checks):
  * AppError            -> friendly message, the menu continues (also at the menu prompt itself);
  * Ctrl+C in a form    -> "Acción cancelada", back to the menu;
  * Ctrl+C / Ctrl+D in a menu, or closed stdin -> leave the program cleanly;
  * any other Exception -> written to the log with traceback, generic message on screen.

Forms ask again only the field that failed. The SERVICES validate everything
again: the checks here are for comfort, not for security.
"""
import logging
from datetime import date
from decimal import Decimal
from typing import Callable, List, Optional, Tuple

from .. import config, messages as m
from ..app import Services
from ..models import RemoveOutcome, Role
from ..exceptions import AppError, ValidationError
from .. import validators as v
from . import console as ui

log = logging.getLogger("travel_adventure.ui")

Action = Callable[[], None]
Options = List[Tuple[str, Action]]          # (label, handler) in display order


# ---- field cleaners (comfort checks; services re-check) -----------------------------
def _text(field: str, max_len: int) -> Callable[[str], str]:
    return lambda raw: v.clean_text(raw, field, max_len)


def _int(field: str, low: int, high: int) -> Callable[[str], int]:
    return lambda raw: v.clean_int(raw, field, low, high)


_ID = _int("id", 1, config.MAX_ID)


def _cost(raw: str) -> str:
    v.clean_money(raw, "costo diario", Decimal("0.01"), Decimal(config.MAX_DAILY_COST))
    return raw


class ConsoleApp:
    def __init__(self, services: Services) -> None:
        self.s = services

    # ---- main loop ----
    def run(self) -> None:
        ui.banner()
        try:
            while self._step():
                pass
        except (EOFError, KeyboardInterrupt):        # Ctrl+D / Ctrl+C / closed stdin
            print()
        ui.info(m.BYE)

    def _step(self) -> bool:
        """Show one menu and run one action. False = leave the program."""
        user = self.s.session.user
        who = ""
        if user is None:
            heading, exit_label, options = "Menú", "Salir", self._guest_options()
        else:
            heading, exit_label = "Menú", "Cerrar sesión"
            options = self._admin_options() if user.role == Role.ADMIN else self._client_options()
            who = f"{user.name} · {'administrador' if user.role == Role.ADMIN else 'cliente'}"

        ui.menu(heading, [label for label, _ in options], exit_label, who)
        action = self._pick(options)
        if action is not None:
            self._safe(action)
            return True
        if user is None:
            return False
        self.s.auth.logout()
        ui.ok(m.LOGGED_OUT)
        return True

    @staticmethod
    def _pick(options: Options) -> Optional[Action]:
        """Ask until the option is valid. None = option 0 (exit / log out)."""
        while True:
            try:
                choice = ui.ask("Opción")
            except ValidationError as exc:            # e.g. a huge paste: say so and ask again
                ui.error(str(exc))
                continue
            if choice == "0":
                return None
            if choice.isascii() and choice.isdigit() and 1 <= int(choice) <= len(options):
                return options[int(choice) - 1][1]
            ui.error(m.INVALID_OPTION)

    @staticmethod
    def _safe(action: Action) -> None:
        """Run one action. Known errors -> friendly text. Unknown -> log it."""
        try:
            action()
        except AppError as exc:
            ui.error(str(exc))
        except KeyboardInterrupt:
            print()
            ui.info(m.CANCELLED)
        except Exception:                            # last safety net: no traceback on screen
            log.exception("Unexpected error")
            ui.error(m.UNEXPECTED_ERROR)

    # ---- menus ----
    def _guest_options(self) -> Options:
        return [("Registrarse", self.sign_up),
                ("Iniciar sesión", self.log_in),
                ("Ver destinos", self.list_destinations),
                ("Ver paquetes", self.list_packages)]

    def _client_options(self) -> Options:
        return [("Ver destinos", self.list_destinations),
                ("Ver paquetes y cupos", self.list_packages),
                ("Reservar un paquete", self.book_package),
                ("Mis reservas", self.history)]

    def _admin_options(self) -> Options:
        return [("Registrar destino", self.add_destination),
                ("Modificar destino", self.edit_destination),
                ("Retirar o eliminar destino", self.remove_destination),
                ("Reactivar destino", self.reactivate_destination),
                ("Listar todos los destinos", self.list_all_destinations),
                ("Crear paquete", self.create_package),
                ("Ver paquetes", self.list_packages)]

    # ---- guest actions ----
    def sign_up(self) -> None:
        ui.title("Crear cuenta")
        name = ui.ask_valid("Nombre", _text("nombre", config.NAME_MAX))
        email = ui.ask_valid("Correo", v.clean_email)
        password = ui.new_password(v.check_password_strength)
        self.s.auth.register_user(name, email, password)
        ui.ok(m.ACCOUNT_CREATED)

    def log_in(self) -> None:
        ui.title("Iniciar sesión")
        email = ui.ask("Correo")                      # raw on purpose: no hints about what is valid
        password = ui.ask_secret("Contraseña")
        user = self.s.auth.login(email, password)
        ui.ok(m.WELCOME.format(name=user.name))

    def list_destinations(self) -> None:
        ui.title("Destinos")
        ui.show_destinations(self.s.destinations.list_available())

    def list_packages(self) -> None:
        ui.title("Paquetes")
        ui.show_packages(self.s.packages.list_bookable())

    # ---- admin actions ----
    def list_all_destinations(self) -> None:
        ui.title("Todos los destinos")
        ui.show_destinations(self.s.destinations.list_all(), with_status=True)

    def add_destination(self) -> None:
        ui.title("Registrar destino")
        d = self.s.destinations.register(
            ui.ask_valid("Nombre", _text("nombre", config.NAME_MAX)),
            ui.ask_valid("Descripción", _text("descripción", config.DESCRIPTION_MAX)),
            ui.ask_valid("Ubicación", _text("ubicación", config.LOCATION_MAX)),
            ui.ask_valid("Costo diario", _cost))
        ui.ok(m.DESTINATION_SAVED.format(id=d.destination_id))

    def edit_destination(self) -> None:
        ui.title("Modificar destino")
        ui.show_destinations(self.s.destinations.list_all(), with_status=True)
        dest_id = ui.ask_valid("Id del destino", _ID)
        current = self.s.destinations.get(dest_id)
        ui.info("Enter vacío = mantener el valor actual.")
        name = ui.ask_optional(f"Nombre ({ui.safe(current.name)})", _text("nombre", config.NAME_MAX))
        description = ui.ask_optional("Descripción (nueva)",
                                      _text("descripción", config.DESCRIPTION_MAX))
        location = ui.ask_optional(f"Ubicación ({ui.safe(current.location)})",
                                   _text("ubicación", config.LOCATION_MAX))
        cost = ui.ask_optional(f"Costo diario ({current.daily_cost})", _cost)
        if name is None and description is None and location is None and cost is None:
            ui.info(m.NOTHING_TO_CHANGE)
            return
        self.s.destinations.modify(dest_id, name=name, description=description,
                                   location=location, daily_cost=cost)
        ui.ok(m.DESTINATION_UPDATED)

    def remove_destination(self) -> None:
        ui.title("Retirar o eliminar destino")
        ui.show_destinations(self.s.destinations.list_all(), with_status=True)
        dest_id = ui.ask_valid("Id del destino", _ID)
        target = self.s.destinations.get(dest_id)
        if not ui.confirm(f"¿Retirar o eliminar '{ui.safe(target.name)}'?"):
            ui.info(m.CANCELLED)
            return
        outcome = self.s.destinations.remove(dest_id)
        ui.ok(m.DESTINATION_RETIRED if outcome == RemoveOutcome.RETIRED else m.DESTINATION_DELETED)

    def reactivate_destination(self) -> None:
        ui.title("Reactivar destino")
        ui.show_destinations(self.s.destinations.list_all(), with_status=True)
        self.s.destinations.reactivate(ui.ask_valid("Id del destino", _ID))
        ui.ok(m.DESTINATION_REACTIVATED)

    def create_package(self) -> None:
        ui.title("Crear paquete")
        ui.show_destinations(self.s.destinations.list_available())
        print()
        name = ui.ask_valid("Nombre del paquete", _text("nombre", config.NAME_MAX))
        description = ui.ask_valid("Descripción", _text("descripción", config.DESCRIPTION_MAX))
        start = ui.ask_valid("Fecha de salida (AAAA-MM-DD)", self._start_date)
        end = ui.ask_valid("Fecha de regreso (AAAA-MM-DD)", lambda raw: self._end_date(raw, start))
        slots = ui.ask_valid("Cupos", _int("cupos", 1, config.MAX_SLOTS_PER_PACKAGE))
        stops = self._ask_stops()
        p = self.s.packages.create_package(name, description, start, end, slots, stops)
        ui.ok(m.PACKAGE_SAVED.format(id=p.package_id, price=ui.money(p.total_price)))

    @staticmethod
    def _start_date(raw: str) -> date:
        day = v.clean_date(raw, "fecha de salida")
        if day < date.today():
            raise ValidationError(m.DATE_PAST)
        return day

    @staticmethod
    def _end_date(raw: str, start: date) -> date:
        day = v.clean_date(raw, "fecha de regreso")
        if day <= start:
            raise ValidationError(m.DATE_ORDER)
        return day

    @staticmethod
    def _ask_stops() -> List[Tuple[int, int]]:
        """One destination per question, in visit order. Blank id = done."""
        stops: List[Tuple[int, int]] = []
        ui.info("Destinos en orden de visita. Enter vacío para terminar.")
        while len(stops) < config.MAX_DESTINATIONS_PER_PACKAGE:
            dest_id = ui.ask_optional(f"Destino {len(stops) + 1} (id)", _ID)
            if dest_id is None:
                if len(stops) >= config.MIN_DESTINATIONS_PER_PACKAGE:
                    break
                ui.error(m.NEED_MIN_DESTINATIONS.format(min=config.MIN_DESTINATIONS_PER_PACKAGE))
                continue
            if dest_id in {chosen for chosen, _ in stops}:
                ui.error(m.DUPLICATE_DESTINATION_IN_PACKAGE)
                continue
            days = ui.ask_valid("  Días de estadía", _int("días de estadía", 1, config.MAX_STAY_DAYS))
            stops.append((dest_id, days))
        return stops

    # ---- client actions ----
    def book_package(self) -> None:
        ui.title("Reservar")
        packages = self.s.packages.list_bookable()
        ui.show_packages(packages)
        if not packages:
            return
        package_id = ui.ask_valid("Id del paquete", _ID)
        people = ui.ask_valid("Personas", _int("personas", 1, config.MAX_PEOPLE_PER_BOOKING))
        total = self.s.bookings.quote(package_id, people)   # the service owns the price rule
        if not ui.confirm(f"Total {ui.money(total)} por {people} persona{'s' if people != 1 else ''}. ¿Confirmar?"):
            ui.info(m.CANCELLED)
            return
        b = self.s.bookings.make_booking(package_id, people)
        ui.ok(m.BOOKING_SAVED.format(id=b.booking_id, total=ui.money(b.total_price)))

    def history(self) -> None:
        ui.title("Mis reservas")
        ui.show_bookings(self.s.bookings.get_booking_history())
