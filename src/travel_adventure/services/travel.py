"""Scheduled offers and passenger-level travel history."""
from datetime import date, datetime
from dataclasses import replace
from ..travel_repositories import DepartureRepository, PassengerRepository, StageRepository, ProgressRepository, TravelReportRepository
from .. import validators as v, config
from ..models import Role, PackageStatus, BookingStatus, TravelStageStatus
from ..exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError


class TravelService:
    def __init__(self, db, packages, bookings, session):
        self.db, self.packages, self.bookings, self.session = db, packages, bookings, session
        self.departures = DepartureRepository()
        self.passengers = PassengerRepository()
        self.stages = StageRepository()
        self.progress = ProgressRepository()
        self.reports = TravelReportRepository()

    def create_departure(self, template_id, start, end, slots):
        self.session.require_role(Role.ADMIN)
        pid = v.clean_int(template_id, 'paquete', 1, config.MAX_ID)
        start, end = v.clean_date(start, 'salida'), v.clean_date(end, 'regreso')
        slots = v.clean_int(slots, 'cupos', 1, config.MAX_SLOTS_PER_PACKAGE)
        with self.db.transaction() as conn:
            template = self.packages.get_by_id(conn, pid, lock=True)
            if template is None:
                raise NotFoundError('Paquete inexistente.')
            if self.departures.is_offer(conn, pid):
                raise BusinessRuleError('Selecciona el paquete original, no una salida derivada.')
            if template.status != PackageStatus.ACTIVE:
                raise BusinessRuleError('Paquete retirado.')
            for stop in template.stops:
                row = self.departures.destination_status(conn, stop.destination_id)
                if not row or row['status'] != 'AVAILABLE':
                    raise BusinessRuleError('El itinerario contiene destinos retirados.')
            if start == template.start_date or self.departures.date_exists(conn, pid, start):
                raise BusinessRuleError('Ya existe una salida en esa fecha.')
            offer = replace(template, package_id=None, start_date=start, end_date=end, total_slots=slots, available_slots=slots, stops=list(template.stops))
            v.validate_package(offer)
            offer.package_id = self.packages.add(conn, offer)
            self.departures.add(conn, pid, offer.package_id)
            return offer

    def history(self, booking_id):
        actor = self.session.require_login()
        bid = v.clean_int(booking_id, 'reserva', 1, config.MAX_ID)
        with self.db.transaction() as conn:
            booking = self.bookings.get_by_id(conn, bid)
            if booking is None:
                raise NotFoundError('Reserva inexistente.')
            if actor.role != Role.ADMIN and booking.user_id != actor.uid:
                raise PermissionDeniedError('Reserva ajena.')
            passengers = self.passengers.list_by_booking(conn, bid)
            stages = self.stages.list_by_booking(conn, bid)
            events = self.progress.list_by_booking(conn, bid)
            return passengers, stages, events

    def advance(self, passenger_id, stop_order, status):
        admin = self.session.require_role(Role.ADMIN)
        pid = v.clean_int(passenger_id, 'pasajero', 1, config.MAX_ID)
        order = v.clean_int(stop_order, 'etapa', 1, config.MAX_DESTINATIONS_PER_PACKAGE)
        if not isinstance(status, TravelStageStatus) or status == TravelStageStatus.PENDING:
            raise v.ValidationError('Estado inválido.')
        with self.db.transaction() as conn:
            row = self.passengers.lock_booking(conn, pid)
            if not row:
                raise NotFoundError('Pasajero inexistente.')
            bid = row['booking_id']
            booking = self.bookings.get_by_id(conn, bid, lock=True)
            package = self.packages.get_by_id(conn, booking.package_id)
            if booking.status != BookingStatus.CONFIRMED or date.today() < package.start_date:
                raise BusinessRuleError('La reserva no está habilitada para seguimiento.')
            if not self.stages.exists(conn, bid, order):
                raise NotFoundError('Etapa inexistente.')
            events = self.progress.list_by_passenger(conn, pid)
            current = {r['stop_order']: r['status'] for r in events}
            expected = 'PENDING' if status == TravelStageStatus.IN_PROGRESS else 'IN_PROGRESS'
            if current.get(order, 'PENDING') != expected or any(current.get(i) != 'COMPLETED' for i in range(1, order)):
                raise BusinessRuleError('Respeta el orden y la transición de las etapas.')
            self.progress.add(conn, pid, bid, order, status.value, datetime.now().replace(microsecond=0).isoformat(' '), admin.uid)

    def report(self, package_id, start, end, status=None, travel_status=None):
        self.session.require_role(Role.ADMIN)
        pid = v.clean_int(package_id, 'paquete', 1, config.MAX_ID)
        start, end = v.clean_date(start, 'desde'), v.clean_date(end, 'hasta')
        if end < start or (status is not None and not isinstance(status, BookingStatus)):
            raise v.ValidationError('Filtro inválido.')
        if travel_status is not None and not isinstance(travel_status, TravelStageStatus):
            raise v.ValidationError("Estado de viaje inválido.")
        with self.db.transaction() as conn:
            rows = self.reports.list_bookings(conn, pid, start, end, status)
            result = []
            for row in rows:
                bid = row['booking_id']
                people = self.passengers.list_by_booking(conn, bid)
                stage_count = self.stages.count(conn, bid)['n']
                row['passengers'] = []
                for person in people:
                    events = self.progress.list_by_passenger(conn, person['passenger_id'])
                    latest = {event['stop_order']:event['status'] for event in events}
                    state = ('COMPLETED' if stage_count and sum(x == 'COMPLETED' for x in latest.values()) == stage_count else 'IN_PROGRESS' if latest else 'PENDING')
                    person['travel_status'] = state
                    if travel_status is None or state == travel_status.value:
                        row['passengers'].append(person)
                if travel_status is None or row['passengers']:
                    row['matched_count'] = row['people_count'] if travel_status is None else len(row['passengers'])
                    result.append(row)
            return result
