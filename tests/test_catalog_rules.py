"""Pruebas de validaciones y cambios en destinos y paquetes."""

import sys
import io
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_system import ADMIN_PASSWORD, BaseCase  # noqa: E402
from travel_adventure.exceptions import (  # noqa: E402
    BusinessRuleError, IntegrityViolation, ValidationError,
)
from travel_adventure.data.database import Database  # noqa: E402
from travel_adventure.models import DestinationStatus  # noqa: E402
from travel_adventure import validators as v  # noqa: E402
from travel_adventure.presentation.menus import ConsoleApp  # noqa: E402


class DestinationValidationTests(BaseCase):
    def test_destination_names_are_normalized_and_case_insensitive_duplicates_are_rejected(self):
        self.admin_login()
        first = self.s.destinations.register("  La   Serena  ", "Costa", "Chile", "25")
        self.assertEqual(first.name, "La Serena")
        with self.assertRaises(BusinessRuleError):
            self.s.destinations.register("la serena", "Otra descripción", "Chile", "30")

    def test_destination_rename_cannot_duplicate_another_destination(self):
        self.admin_login()
        first = self.s.destinations.register("La Serena", "Costa", "Chile", "25")
        second = self.s.destinations.register("Coquimbo", "Puerto", "Chile", "20")
        with self.assertRaises(BusinessRuleError):
            self.s.destinations.modify(second.destination_id, name=first.name.upper())
        unchanged = self.s.destinations.get(second.destination_id)
        self.assertEqual(unchanged.name, "Coquimbo")

    def test_destination_status_requires_an_enum(self):
        self.admin_login()
        destination = self.s.destinations.register("Ovalle", "Valle", "Chile", "15")
        with self.assertRaises(ValidationError):
            self.s.destinations.modify(destination.destination_id, status="INACTIVE")
        self.assertEqual(self.s.destinations.get(destination.destination_id).status,
                         DestinationStatus.AVAILABLE)


class PackageValidationTests(BaseCase):
    def test_package_names_are_case_insensitive_and_whitespace_normalized(self):
        self.admin_login()
        first = self.s.destinations.register("Santiago", "Capital", "Chile", "50")
        second = self.s.destinations.register("Mendoza", "Vinos", "Argentina", "40")
        self.s.packages.create_package(
            "Ruta Andina", "Tour", self.start, self.end, 4,
            [(first.destination_id, 2), (second.destination_id, 2)])
        with self.assertRaises(BusinessRuleError):
            self.s.packages.create_package(
                " ruta   andina ", "Otro tour", self.start, self.end, 4,
                [(first.destination_id, 2), (second.destination_id, 2)])

    def test_package_rename_cannot_duplicate_another_package(self):
        self.admin_login()
        first_destination = self.s.destinations.register("Santiago", "Capital", "Chile", "50")
        second_destination = self.s.destinations.register("Mendoza", "Vinos", "Argentina", "40")
        first = self.s.packages.create_package(
            "Ruta Andina", "Tour", self.start, self.end, 4,
            [(first_destination.destination_id, 2), (second_destination.destination_id, 2)])
        second_start = (date.today() + timedelta(days=60)).isoformat()
        second_end = (date.today() + timedelta(days=67)).isoformat()
        second = self.s.packages.create_package(
            "Ruta del Sur", "Otro tour", second_start, second_end, 4,
            [(first_destination.destination_id, 2), (second_destination.destination_id, 2)])
        with self.assertRaises(BusinessRuleError):
            self.s.packages.modify_package(second.package_id, name=first.name.upper())

    def test_package_creation_rejects_too_few_destinations(self):
        self.admin_login()
        destination = self.s.destinations.register("Ovalle", "Valle", "Chile", "15")
        with self.assertRaises(ValidationError):
            self.s.packages.create_package(
                "Paquete corto", "Descripción", self.start, self.end, 4,
                [(destination.destination_id, 2)])

    def test_stops_input_rejects_duplicate_destination_ids(self):
        with self.assertRaises(ValidationError):
            v.validate_stops_input([(1, 2), (1, 3)])

    def test_stops_input_rejects_malformed_pairs(self):
        with self.assertRaises(ValidationError):
            v.validate_stops_input([(1, 2), (3,)])


class PackageCrudTests(BaseCase):
    def admin_login_again(self):
        self.s.auth.logout()
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)

    def test_package_can_be_modified_when_it_has_no_booking_history(self):
        package = self.make_package(slots=8)
        self.admin_login_again()
        third = self.s.destinations.register("Valdivia", "Ríos", "Chile", "25")
        new_start = date.today() + timedelta(days=45)
        new_end = new_start + timedelta(days=5)

        updated = self.s.packages.modify_package(
            package.package_id,
            name="Ruta del Sur",
            description="Nuevo recorrido",
            start_date=new_start.isoformat(),
            end_date=new_end.isoformat(),
            total_slots=12,
            stops=[(package.stops[0].destination_id, 2), (third.destination_id, 3)],
        )

        self.assertEqual(updated.name, "Ruta del Sur")
        self.assertEqual(updated.description, "Nuevo recorrido")
        self.assertEqual(updated.start_date, new_start)
        self.assertEqual(updated.end_date, new_end)
        self.assertEqual(updated.total_slots, 12)
        self.assertEqual(updated.available_slots, 12)
        self.assertEqual([stop.destination_id for stop in updated.stops],
                         [package.stops[0].destination_id, third.destination_id])
        self.assertEqual([stop.stop_order for stop in updated.stops], [1, 2])
        self.assertEqual(updated.total_price, Decimal("175.00"))

    def test_package_name_cannot_be_changed_when_booking_history_exists(self):
        package = self.make_package(slots=5)
        self.client_login()
        self.s.bookings.make_booking(package.package_id, 1, ['Ana'])
        self.admin_login_again()
        with self.assertRaises(BusinessRuleError):
            self.s.packages.modify_package(package.package_id, name="Nombre nuevo")

    def test_description_and_capacity_can_be_changed_without_invalidating_reservations(self):
        package = self.make_package(slots=5)
        self.client_login()
        self.s.bookings.make_booking(package.package_id, 2, ['Ana', 'Ana'])
        self.admin_login_again()

        updated = self.s.packages.modify_package(
            package.package_id, description="Descripción actualizada", total_slots=8)
        self.assertEqual(updated.description, "Descripción actualizada")
        self.assertEqual(updated.total_slots, 8)
        self.assertEqual(updated.available_slots, 6)

    def test_capacity_cannot_be_lower_than_confirmed_booked_people(self):
        package = self.make_package(slots=5)
        self.client_login()
        self.s.bookings.make_booking(package.package_id, 3, ['Ana', 'Ana', 'Ana'])
        self.admin_login_again()
        with self.assertRaises(BusinessRuleError):
            self.s.packages.modify_package(package.package_id, total_slots=2)

    def test_itinerary_cannot_be_changed_when_booking_history_exists(self):
        package = self.make_package(slots=5)
        self.client_login()
        self.s.bookings.make_booking(package.package_id, 1, ['Ana'])
        self.admin_login_again()
        with self.assertRaises(BusinessRuleError):
            self.s.packages.modify_package(
                package.package_id,
                stops=[(package.stops[0].destination_id, 2),
                       (package.stops[1].destination_id, 3)],
            )

    def test_package_with_started_trip_cannot_be_modified(self):
        package = self.make_package(slots=5)
        self.admin_login_again()
        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE tour_packages SET start_date = ?, end_date = ? WHERE package_id = ?",
                         (date.today().isoformat(), (date.today() + timedelta(days=3)).isoformat(),
                          package.package_id))
        with self.assertRaises(BusinessRuleError):
            self.s.packages.modify_package(package.package_id, description="Cambio tardío")

    def test_finished_package_cannot_be_published_again(self):
        package = self.make_package(slots=5)
        self.admin_login_again()
        with Database(self.settings).transaction() as conn:
            conn.execute("UPDATE tour_packages SET start_date = ?, end_date = ?, status = 'INACTIVE' "
                         "WHERE package_id = ?",
                         ((date.today() - timedelta(days=5)).isoformat(),
                          (date.today() - timedelta(days=2)).isoformat(), package.package_id))
        with self.assertRaises(BusinessRuleError):
            self.s.packages.set_active(package.package_id)

    def test_admin_menu_exposes_package_modification(self):
        self.admin_login()
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=["0"]), redirect_stdout(output):
            ConsoleApp(self.s).manage_packages()
        self.assertIn("Modificar paquete", output.getvalue())

    def test_edit_package_form_updates_name_and_keeps_other_fields(self):
        package = self.make_package(slots=6)
        output = io.StringIO()
        answers = [str(package.package_id), "Ruta Editada", "", "", "n", "", "", "s"]
        with mock.patch("builtins.input", side_effect=answers), redirect_stdout(output):
            ConsoleApp(self.s).edit_package()
        updated = self.s.packages.get(package.package_id)
        self.assertEqual(updated.name, "Ruta Editada")
        self.assertEqual(updated.description, package.description)
        self.assertEqual(updated.start_date, package.start_date)
        self.assertEqual(updated.total_slots, 6)


class SchemaLimitTests(BaseCase):
    def _run_sql(self, sql, params=()):
        with Database(self.settings).transaction() as conn:
            conn.execute(sql, params)

    def test_sqlite_rejects_daily_cost_over_business_limit(self):
        with self.assertRaises(IntegrityViolation):
            self._run_sql(
                "INSERT INTO destinations (name, description, location, daily_cost) "
                "VALUES ('Destino', 'Descripción', 'Chile', 1000000.01)")

    def test_sqlite_rejects_package_capacity_over_business_limit(self):
        with self.assertRaises(IntegrityViolation):
            self._run_sql(
                "INSERT INTO tour_packages "
                "(name, description, start_date, end_date, total_slots, available_slots, total_price) "
                "VALUES ('Paquete', 'Descripción', '2030-01-01', '2030-01-05', 501, 501, 100)")


if __name__ == "__main__":
    unittest.main()
