"""Menús y formularios de la aplicación."""
import logging
from datetime import date
from decimal import Decimal
from typing import Callable, List, Optional, Tuple

from .. import config, messages as m
from ..app import Services
from ..exceptions import AppError, FormCancelled, ValidationError
from ..models import BookingStatus, PackageStatus, Role, TravelStageStatus
from .. import validators as v
from . import console as ui

log = logging.getLogger("travel_adventure.ui")

Action = Callable[[], None]
Options = List[Tuple[str, Action]]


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

    # Menú principal
    def run(self) -> None:
        ui.banner()
        try:
            while self._step():
                pass
        except (EOFError, KeyboardInterrupt):
            print()
        ui.info(m.BYE)

    def _step(self) -> bool:
        user = self.s.session.user
        if user is None:
            heading, exit_label, options = "Menú principal", "Salir", self._guest_options()
        elif user.role == Role.ADMIN:
            heading, exit_label, options = "Panel de administración", "Cerrar sesión", self._admin_options()
        else:
            heading, exit_label, options = "Panel de cliente", "Cerrar sesión", self._client_options()

        who = "" if user is None else f"{user.name} | {user.role.value.lower()}"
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
        """Lee una opción. El 0 vuelve al menú anterior."""
        while True:
            try:
                choice = ui.ask("Opción", allow_zero=True)
            except FormCancelled:
                ui.info(m.MENU_CANCEL_HINT)
                continue
            except ValidationError as exc:
                ui.error(str(exc))
                continue
            if choice == "0":
                return None
            if choice.isascii() and choice.isdigit() and 1 <= int(choice) <= len(options):
                return options[int(choice) - 1][1]
            ui.error(m.INVALID_OPTION)

    @staticmethod
    def _safe(action: Action) -> None:
        """Muestra los errores esperados y registra los que no se esperaban."""
        try:
            action()
        except FormCancelled:
            ui.info(m.CANCELLED)
        except AppError as exc:
            ui.error(str(exc))
        except KeyboardInterrupt:
            print()
            ui.info(m.CANCELLED)
        except Exception:
            log.exception("Unexpected error")
            ui.error(m.UNEXPECTED_ERROR)

    def _submenu(self, heading: str, options: Options) -> None:
        while True:
            ui.menu(heading, [label for label, _ in options], "Volver")
            action = self._pick(options)
            if action is None:
                return
            self._safe(action)

    # Opciones de cada menú
    def _guest_options(self) -> Options:
        return [
            ("Explorar paquetes turísticos", self.explore_packages),
            ("Crear cuenta", self.sign_up),
            ("Iniciar sesión", self.log_in),
        ]

    def _client_options(self) -> Options:
        return [
            ("Explorar paquetes y reservar", self.explore_packages),
            ("Gestionar mis reservas", self.manage_my_bookings),
        ]

    def _admin_options(self) -> Options:
        return [
            ("Gestionar destinos", self.manage_destinations),
            ("Gestionar paquetes", self.manage_packages),
            ("Gestionar reservas", self.manage_bookings),
        ]

    # Acciones de visitantes y clientes
    def sign_up(self) -> None:
        ui.title("Crear cuenta")
        ui.form_hint()
        name = ui.ask_valid("Nombre", v.clean_person_name)
        email = self._ask_unused_email()
        password = ui.new_password(v.check_password_strength)
        self.s.auth.register_user(name, email, password)
        user = self.s.auth.login(email, password)
        ui.ok(m.ACCOUNT_CREATED.format(name=user.name))

    def _ask_unused_email(self) -> str:
        for _ in range(ui.MAX_RETRIES):
            email = ui.ask_valid("Correo electrónico", v.clean_email)
            if not self.s.auth.email_exists(email):
                return email
            ui.error(m.EMAIL_TAKEN)
        raise ValidationError(m.TOO_MANY_RETRIES)

    def log_in(self) -> None:
        ui.title("Iniciar sesión")
        ui.form_hint()
        email = ui.ask_valid("Correo electrónico", v.clean_email)
        password = ui.ask_secret("Contraseña")
        user = self.s.auth.login(email, password)
        ui.ok(m.WELCOME.format(name=user.name))

    def explore_packages(self) -> None:
        """Visitantes y clientes usan el mismo catálogo; cada paquete ya incluye su itinerario."""
        packages = self.s.packages.list_public()
        ui.title("Paquetes turísticos")
        ui.show_packages(packages)
        if not packages:
            return

        ui.form_hint()
        package_id = ui.ask_valid("Ingrese el ID del paquete para ver sus detalles", _ID)
        package = self.s.packages.get_public(package_id)
        ui.show_package_detail(package)

        if not package.can_book():
            ui.info("Este paquete no admite nuevas reservas en este momento.")
            return

        user = self.s.session.user
        if user is None:
            ui.info("Para continuar con la reserva, inicia sesión o crea una cuenta.")
            access_options = [
                ("Iniciar sesión", self.log_in),
                ("Crear cuenta y continuar", self.sign_up),
            ]
            ui.menu("Acceso para reservar", [label for label, _ in access_options], "Volver")
            action = self._pick(access_options)
            if action is None:
                return
            action()
            user = self.s.session.user

        if user is None:
            return
        if user.role != Role.CLIENT:
            ui.info("La cuenta administradora no puede realizar reservas de clientes.")
            return
        if ui.confirm("¿Deseas continuar con la reserva?"):
            self._create_booking(package.package_id)
        else:
            ui.info(m.CANCELLED)

    def _create_booking(self, package_id: int) -> None:
        ui.title("Nueva reserva")
        ui.form_hint()
        people = ui.ask_valid("Cantidad de personas",
                              _int("personas", 1, config.MAX_PEOPLE_PER_BOOKING))
        package = self.s.packages.get_public(package_id)
        total = self.s.bookings.quote(package_id, people)
        ui.show_booking_summary(package, people, total)
        names = [ui.ask_valid(f"Nombre del pasajero {i+1}", v.clean_person_name) for i in range(people)]
        if not ui.confirm("¿Confirmar y registrar la reserva?"):
            ui.info(m.CANCELLED)
            return
        booking = self.s.bookings.make_booking(package_id, people, names, total)
        ui.ok(m.BOOKING_SAVED.format(id=booking.booking_id, total=ui.money(booking.total_price)))

    def history(self) -> None:
        ui.title("Mis reservas")
        ui.show_bookings(self.s.bookings.get_booking_history())

    def manage_my_bookings(self) -> None:
        options = [
            ("Consultar historial", self.history),
            ("Cancelar una reserva", self.cancel_my_booking),
            ("Consultar avance del viaje", self.travel_history),
        ]
        self._submenu("Mis reservas", options)

    def cancel_my_booking(self) -> None:
        ui.title("Cancelar una reserva")
        items = self.s.bookings.get_booking_history()
        ui.show_bookings(items)
        if not any(item.status == BookingStatus.CONFIRMED for item in items):
            ui.info(m.BOOKING_NO_ACTIVE_TO_CANCEL)
            return
        ui.form_hint()
        booking_id = ui.ask_valid("ID de la reserva que deseas cancelar", _ID)
        selected = next((item for item in items
                         if item.booking_id == booking_id
                         and item.status == BookingStatus.CONFIRMED), None)
        if selected is None:
            ui.error(m.BOOKING_NOT_CONFIRMED)
            return
        if not ui.confirm(
            f"¿Cancelar la reserva {selected.booking_id} de {selected.people_count} personas? "
            "Los cupos volverán al paquete."
        ):
            ui.info(m.CANCELLED)
            return
        cancelled = self.s.bookings.cancel_booking(booking_id)
        verb = "devolvió" if cancelled.people_count == 1 else "devolvieron"
        seats = "cupo" if cancelled.people_count == 1 else "cupos"
        ui.ok(m.BOOKING_CANCELLED.format(
            id=cancelled.booking_id, people=cancelled.people_count,
            verb=verb, cupos=seats))

    # Acciones de administración
    def manage_destinations(self) -> None:
        options = [
            ("Registrar destino", self.add_destination),
            ("Consultar destinos", self.list_all_destinations),
            ("Modificar destino", self.edit_destination),
            ("Desactivar destino", self.deactivate_destination),
            ("Reactivar destino", self.reactivate_destination),
        ]
        self._submenu("Gestión de destinos", options)

    def manage_packages(self) -> None:
        options = [
            ("Crear paquete", self.create_package),
                        ("Consultar todos los paquetes", self.list_all_packages),
            ("Modificar paquete", self.edit_package),
            ("Publicar o retirar paquete", self.change_package_status),
            ("Programar otra salida", self.create_departure),
        ]
        self._submenu("Gestión de paquetes", options)

    def list_all_destinations(self) -> None:
        ui.title("Destinos registrados")
        ui.show_destinations(self.s.destinations.list_all(), with_status=True)

    def add_destination(self) -> None:
        ui.title("Registrar destino")
        ui.form_hint()
        name = ui.ask_valid("Nombre", _text("nombre", config.NAME_MAX))
        description = ui.ask_valid("Descripción", _text("descripción", config.DESCRIPTION_MAX))
        location = ui.ask_valid("Ubicación", _text("ubicación", config.LOCATION_MAX))
        daily_cost = ui.ask_valid("Costo diario", _cost)
        ui.show_destination_preview(name, description, location, daily_cost)
        if not ui.confirm("¿Confirmar el registro del destino?"):
            ui.info(m.CANCELLED)
            return
        destination = self.s.destinations.register(name, description, location, daily_cost)
        ui.ok(m.DESTINATION_SAVED.format(id=destination.destination_id))

    def edit_destination(self) -> None:
        ui.title("Modificar destino")
        ui.show_destinations(self.s.destinations.list_all(), with_status=True)
        ui.form_hint()
        destination_id = ui.ask_valid("ID del destino", _ID)
        current = self.s.destinations.get(destination_id)
        ui.info("Deja el campo vacío para conservar su valor actual.")
        name = ui.ask_optional(f"Nombre ({ui.safe(current.name)})", _text("nombre", config.NAME_MAX))
        description = ui.ask_optional("Descripción", _text("descripción", config.DESCRIPTION_MAX))
        location = ui.ask_optional(f"Ubicación ({ui.safe(current.location)})",
                                   _text("ubicación", config.LOCATION_MAX))
        cost = ui.ask_optional(f"Costo diario ({current.daily_cost})", _cost)
        if all(value is None for value in (name, description, location, cost)):
            ui.info(m.NOTHING_TO_CHANGE)
            return
        changes = []
        for label, value in (("Nombre", name), ("Descripción", description),
                             ("Ubicación", location), ("Costo diario", cost)):
            if value is not None:
                changes.append((label, ui.money(Decimal(str(value))) if label == "Costo diario"
                                else value))
        ui.show_destination_changes(current, changes)
        if not ui.confirm("¿Confirmar las modificaciones del destino?"):
            ui.info(m.CANCELLED)
            return
        self.s.destinations.modify(destination_id, name=name, description=description,
                                   location=location, daily_cost=cost)
        ui.ok(m.DESTINATION_UPDATED)

    def deactivate_destination(self) -> None:
        ui.title("Desactivar destino")
        destinations = self.s.destinations.list_available()
        ui.show_destinations(destinations, with_status=True)
        if not destinations:
            return
        ui.form_hint()
        destination_id = ui.ask_valid("ID del destino", _ID)
        target = self.s.destinations.get(destination_id)
        if not target.is_available:
            ui.info(m.DESTINATION_ALREADY_INACTIVE)
            return
        if not ui.confirm(
            f"¿Desactivar '{ui.safe(target.name)}'? Se conservará y podrás reactivarlo después."
        ):
            ui.info(m.CANCELLED)
            return
        self.s.destinations.deactivate(destination_id)
        ui.ok(m.DESTINATION_DEACTIVATED)

    def reactivate_destination(self) -> None:
        ui.title("Reactivar destino")
        destinations = self.s.destinations.list_inactive()
        ui.show_destinations(destinations, with_status=True)
        if not destinations:
            ui.info(m.NO_INACTIVE_DESTINATIONS)
            return
        ui.form_hint()
        destination_id = ui.ask_valid("ID del destino inactivo", _ID)
        target = self.s.destinations.get(destination_id)
        if target.is_available:
            ui.error(m.DESTINATION_NOT_INACTIVE)
            return
        if not ui.confirm(f"¿Reactivar '{ui.safe(target.name)}' para nuevos paquetes?"):
            ui.info(m.CANCELLED)
            return
        self.s.destinations.reactivate(destination_id)
        ui.ok(m.DESTINATION_REACTIVATED)

    def create_package(self) -> None:
        ui.title("Crear paquete turístico")
        ui.show_destinations(self.s.destinations.list_available())
        ui.form_hint()
        name = ui.ask_valid("Nombre del paquete", _text("nombre", config.NAME_MAX))
        description = ui.ask_valid("Descripción", _text("descripción", config.DESCRIPTION_MAX))
        start = ui.ask_valid("Fecha de salida (AAAA-MM-DD)", self._start_date)
        end = ui.ask_valid("Fecha de regreso (AAAA-MM-DD)", lambda raw: self._end_date(raw, start))
        slots = ui.ask_valid("Cantidad de cupos", _int("cupos", 1, config.MAX_SLOTS_PER_PACKAGE))
        stops = self._ask_stops()
        preview = self.s.packages.preview_package(name, description, start, end, slots, stops)
        ui.show_package_preview(preview)
        if not ui.confirm("¿Confirmar la creación y publicación del paquete?"):
            ui.info(m.CANCELLED)
            return
        package = self.s.packages.create_package(name, description, start, end, slots, stops)
        ui.ok(m.PACKAGE_SAVED.format(id=package.package_id, price=ui.money(package.total_price)))

    def list_all_packages(self) -> None:
        ui.title("Todos los paquetes")
        ui.show_packages(self.s.packages.list_all(), admin=True)

    def edit_package(self) -> None:
        ui.title("Modificar paquete")
        packages = self.s.packages.list_all()
        ui.show_packages(packages, admin=True)
        if not packages:
            return

        ui.form_hint()
        package_id = ui.ask_valid("ID del paquete", _ID)
        package = self.s.packages.get(package_id)
        has_bookings = self.s.packages.has_bookings(package_id)

        ui.info("Deja un campo vacío para conservar su valor actual.")
        if has_bookings:
            ui.info(m.PACKAGE_HAS_BOOKINGS)
            name = start = end = stops = None
        elif package.start_date <= date.today():
            ui.info(m.PACKAGE_ALREADY_STARTED_EDIT)
            return
        else:
            name = ui.ask_optional(f"Nombre ({ui.safe(package.name)})",
                                   _text("nombre", config.NAME_MAX))
            start = ui.ask_optional(f"Fecha de salida ({package.start_date})", self._start_date)
            candidate_start = start or package.start_date
            end = ui.ask_optional(f"Fecha de regreso ({package.end_date})",
                                  lambda raw: self._end_date(raw, candidate_start))
            stops = None
            if ui.confirm("¿Deseas reemplazar el itinerario actual?"):
                ui.show_destinations(self.s.destinations.list_available())
                stops = self._ask_stops()

        description = ui.ask_optional("Descripción", _text("descripción", config.DESCRIPTION_MAX))
        slots = ui.ask_optional(f"Capacidad total ({package.total_slots})",
                                _int("cupos", 1, config.MAX_SLOTS_PER_PACKAGE))
        if all(value is None for value in (name, description, start, end, slots, stops)):
            ui.info(m.NOTHING_TO_CHANGE)
            return

        proposed = []
        for label, value in (("Nombre", name), ("Descripción", description),
                             ("Fecha de salida", start), ("Fecha de regreso", end),
                             ("Capacidad total", slots),
                             ("Itinerario", "Será reemplazado" if stops is not None else None)):
            if value is not None:
                proposed.append((label, value))
        ui.title("Resumen de modificaciones del paquete")
        info = [f"Paquete: {ui.safe(package.name)} (ID {package.package_id})"]
        info.extend(f"{label}: {ui.safe(value)}" for label, value in proposed)
        for line in info:
            ui.info(line)
        if not ui.confirm("¿Confirmar las modificaciones del paquete?"):
            ui.info(m.CANCELLED)
            return
        updated = self.s.packages.modify_package(
            package_id, name=name, description=description, start_date=start,
            end_date=end, total_slots=slots, stops=stops)
        ui.ok(m.PACKAGE_UPDATED.format(id=updated.package_id,
                                       price=ui.money(updated.total_price)))

    def change_package_status(self) -> None:
        ui.title("Estado administrativo de paquetes")
        packages = self.s.packages.list_all()
        ui.show_packages(packages, admin=True)
        if not packages:
            return
        ui.form_hint()
        package_id = ui.ask_valid("ID del paquete", _ID)
        package = self.s.packages.get(package_id)
        new_status = PackageStatus.INACTIVE if package.status == PackageStatus.ACTIVE else PackageStatus.ACTIVE
        verb = "retirar" if new_status == PackageStatus.INACTIVE else "publicar"
        if not ui.confirm(f"¿Deseas {verb} '{ui.safe(package.name)}'? "):
            ui.info(m.CANCELLED)
            return
        updated = self.s.packages.change_status(package_id, new_status)
        ui.ok(m.PACKAGE_SAVED_STATUS.format(status=updated.status.value))

    def manage_bookings(self) -> None:
        options = [
            ("Consultar todas las reservas", self.admin_bookings),
            ("Seguimiento de reservas por paquete", self.track_package_bookings),
            ("Cancelar una reserva", self.cancel_any_booking),
            ("Consultar avance del viaje", self.travel_history),
            ("Registrar avance de pasajero", self.advance_travel),
            ("Filtrar reservas por período", self.travel_report),
        ]
        self._submenu("Gestión de reservas", options)

    def admin_bookings(self) -> None:
        ui.title("Reservas registradas")
        ui.show_admin_bookings(self.s.bookings.list_all())

    def track_package_bookings(self) -> None:
        ui.title("Seguimiento de reservas por paquete")
        packages = self.s.packages.list_all()
        ui.show_packages(packages, admin=True)
        if not packages:
            return
        ui.form_hint()
        package_id = ui.ask_valid("ID del paquete para consultar", _ID)
        package, items = self.s.bookings.tracking_by_package(package_id)
        ui.show_package_booking_tracking(package, items)

    def cancel_any_booking(self) -> None:
        ui.title("Cancelar una reserva")
        items = self.s.bookings.list_all()
        ui.show_admin_bookings(items)
        if not any(item.status == BookingStatus.CONFIRMED for item in items):
            ui.info(m.BOOKING_NO_ADMIN_TO_CANCEL)
            return
        ui.form_hint()
        booking_id = ui.ask_valid("ID de la reserva que deseas cancelar", _ID)
        selected = next((item for item in items
                         if item.booking_id == booking_id
                         and item.status == BookingStatus.CONFIRMED), None)
        if selected is None:
            ui.error(m.BOOKING_NOT_CONFIRMED)
            return
        if not ui.confirm(
            f"¿Cancelar la reserva {selected.booking_id} de {ui.safe(selected.client_name)}? "
            f"Se devolverán {selected.people_count} cupos."
        ):
            ui.info(m.CANCELLED)
            return
        cancelled = self.s.bookings.cancel_booking(booking_id)
        verb = "devolvió" if cancelled.people_count == 1 else "devolvieron"
        seats = "cupo" if cancelled.people_count == 1 else "cupos"
        ui.ok(m.BOOKING_CANCELLED_ADMIN.format(
            id=cancelled.booking_id, people=cancelled.people_count,
            verb=verb, cupos=seats))

    @staticmethod
    def _start_date(raw: str) -> date:
        day = v.clean_date(raw, "fecha de salida")
        if day <= date.today():
            raise ValidationError(m.DATE_NOT_FUTURE)
        return day

    @staticmethod
    def _end_date(raw: str, start: date) -> date:
        day = v.clean_date(raw, "fecha de regreso")
        if day <= start:
            raise ValidationError(m.DATE_ORDER)
        return day

    @staticmethod
    def _ask_stops() -> List[Tuple[int, int]]:
        stops: List[Tuple[int, int]] = []
        ui.info("Agrega los destinos en orden de visita. Deja vacío para terminar.")
        while len(stops) < config.MAX_DESTINATIONS_PER_PACKAGE:
            destination_id = ui.ask_optional(f"ID del destino {len(stops) + 1}", _ID)
            if destination_id is None:
                if len(stops) >= config.MIN_DESTINATIONS_PER_PACKAGE:
                    break
                ui.error(m.NEED_MIN_DESTINATIONS.format(min=config.MIN_DESTINATIONS_PER_PACKAGE))
                continue
            if destination_id in {selected for selected, _ in stops}:
                ui.error(m.DUPLICATE_DESTINATION_IN_PACKAGE)
                continue
            days = ui.ask_valid("Días de estadía", _int("días", 1, config.MAX_STAY_DAYS))
            stops.append((destination_id, days))
        return stops

    def create_departure(self):
        ui.show_packages(self.s.packages.list_all(), admin=True)
        pid = ui.ask_valid("ID del paquete original", _ID)
        start = ui.ask_valid("Salida (AAAA-MM-DD)", self._start_date)
        end = ui.ask_valid("Regreso (AAAA-MM-DD)", lambda raw: self._end_date(raw, start))
        slots = ui.ask_valid("Cupos", _int("cupos", 1, config.MAX_SLOTS_PER_PACKAGE))
        if ui.confirm("¿Publicar salida?"):
            offer = self.s.travel.create_departure(pid, start, end, slots)
            ui.ok(f"Salida publicada: oferta {offer.package_id}")

    def travel_history(self):
        bid = ui.ask_valid("ID de reserva", _ID)
        passengers, stages, events = self.s.travel.history(bid)
        if not passengers:
            ui.info("Reserva anterior sin pasajeros identificados.")
        for passenger in passengers:
            ui.info(f"Pasajero {passenger['passenger_id']}: {passenger['name']}")
            for stage in stages:
                changes = [e for e in events if e['passenger_id']==passenger['passenger_id'] and e['stop_order']==stage['stop_order']]
                ui.info(f"Etapa {stage['stop_order']}: {stage['destination_name']}")
                if not changes:
                    ui.info("Pendiente")
                for event in changes:
                    ui.info(f"{event['status']} | {event['changed_at']} | Responsable {event['admin_id']}")

    def advance_travel(self):
        self.travel_history()
        pid = ui.ask_valid("ID de pasajero", _ID)
        order = ui.ask_valid("Etapa", _int("etapa", 1, config.MAX_DESTINATIONS_PER_PACKAGE))
        state = ui.ask_valid("1: En curso, 2: Completada", _int("estado", 1, 2))
        self.s.travel.advance(pid, order, TravelStageStatus.IN_PROGRESS if state == 1 else TravelStageStatus.COMPLETED)
        ui.ok("Avance registrado.")

    def travel_report(self):
        pid = ui.ask_valid("ID de paquete", _ID)
        start = ui.ask_valid("Desde (AAAA-MM-DD)", lambda raw: v.clean_date(raw, "desde"))
        end = ui.ask_valid("Hasta (AAAA-MM-DD)", lambda raw: v.clean_date(raw, "hasta"))
        state = ui.ask_valid("1: Todas, 2: Confirmadas, 3: Canceladas", _int("estado", 1, 3))
        progress = ui.ask_valid("Viaje: 1 Todos, 2 Pendiente, 3 En curso, 4 Completado", _int("estado", 1, 4))
        rows = self.s.travel.report(pid, start, end, {1:None,2:BookingStatus.CONFIRMED,3:BookingStatus.CANCELLED}[state], {1:None,2:TravelStageStatus.PENDING,3:TravelStageStatus.IN_PROGRESS,4:TravelStageStatus.COMPLETED}[progress])
        for row in rows:
            ui.info(f"Reserva {row['booking_id']} | {row['start_date']} | {row['status']} | {row['people_count']} personas")
            for person in row["passengers"]:
                ui.info(f"  {person['name']} | {person['travel_status']}")
        ui.info(f"Total personas: {sum(row['matched_count'] for row in rows)}")
