"""Pruebas de formularios, confirmaciones y seguimiento por paquete."""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from travel_adventure import validators as v  # noqa: E402
from travel_adventure.app import build_services  # noqa: E402
from travel_adventure.config import Settings  # noqa: E402
from travel_adventure.exceptions import PermissionDeniedError, ValidationError  # noqa: E402
from travel_adventure.presentation import console as ui  # noqa: E402
from travel_adventure.presentation.menus import ConsoleApp  # noqa: E402
from travel_adventure.models import Booking, BookingStatus  # noqa: E402

CLIENT_PASSWORD = "Secret123"
ADMIN_PASSWORD = "SecretAdmin123"


def settings(folder: Path) -> Settings:
    return Settings("sqlite", folder / "test.db", "", 3306, "", "", "", folder / "app.log")


class Push5Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = settings(Path(self.temp.name))
        self.services = build_services(self.settings)
        self.services.auth.create_admin("Admin", "admin@viajes.cl", ADMIN_PASSWORD)
        self.services.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        first = self.services.destinations.register("La Serena", "Ciudad costera", "Coquimbo", "30")
        second = self.services.destinations.register("Valle del Elqui", "Valle", "Coquimbo", "20")
        start = date.today() + timedelta(days=30)
        end = start + timedelta(days=5)
        self.package = self.services.packages.create_package(
            "Ruta del Norte", "Paquete de prueba", start.isoformat(), end.isoformat(), 8,
            [(first.destination_id, 2), (second.destination_id, 2)])
        self.services.auth.register_user("Ana María", "ana@viajes.cl", CLIENT_PASSWORD)
        self.services.auth.login("ana@viajes.cl", CLIENT_PASSWORD)

    def tearDown(self):
        self.temp.cleanup()

    def admin(self):
        self.services.auth.logout()
        self.services.auth.login("admin@viajes.cl", ADMIN_PASSWORD)


class PersonalNameValidationTests(Push5Base):
    def test_person_names_accept_accents_hyphens_and_apostrophes(self):
        self.assertEqual(v.clean_person_name("  María   José  "), "María José")
        self.assertEqual(v.clean_person_name("Jean-Luc O’Connor"), "Jean-Luc O’Connor")

    def test_person_names_reject_digits_and_punctuation(self):
        for name in ("Ana123", "Ana_", "Ana!", "12345", "Ana--María", "-Ana"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                v.clean_person_name(name)

    def test_registration_service_rejects_invalid_person_name(self):
        with self.assertRaises(ValidationError):
            self.services.auth.register_user("Ana123", "ana123@viajes.cl", CLIENT_PASSWORD)

    def test_signup_reasks_only_person_name_before_continuing(self):
        output = io.StringIO()
        answers = ["Ana123", "Ana María", "new@viajes.cl"]
        with mock.patch("builtins.input", side_effect=answers), \
             mock.patch("getpass.getpass", side_effect=[CLIENT_PASSWORD, CLIENT_PASSWORD]), \
             redirect_stdout(output):
            ConsoleApp(self.services).sign_up()
        self.assertIn("solo admite letras", output.getvalue())
        self.assertIsNotNone(self.services.auth.session.user)
        self.assertEqual(self.services.auth.session.user.name, "Ana María")


class ModelValidationTests(Push5Base):
    def test_package_capacity_must_be_an_integer(self):
        self.package.total_slots = "8"
        with self.assertRaises(ValidationError):
            v.validate_package(self.package)

    def test_booking_validation_does_not_change_the_booking(self):
        booking = Booking(
            user_id=1, package_id=1, people_count=2,
            total_price=25.5, booking_date=datetime.now(),
            status=BookingStatus.CONFIRMED,
        )
        v.validate_booking(booking)
        self.assertEqual(booking.total_price, 25.5)


class ConfirmationTests(unittest.TestCase):
    def test_confirmation_reasks_unknown_answer(self):
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=["quizás", "s"]), redirect_stdout(output):
            result = ui.confirm("¿Confirmar?")
        self.assertTrue(result)
        self.assertIn("Responde 's'", output.getvalue())

    def test_blank_confirmation_defaults_to_no(self):
        with mock.patch("builtins.input", return_value=""):
            self.assertFalse(ui.confirm("¿Confirmar?"))


class PackagePreviewTests(Push5Base):
    def test_package_preview_does_not_persist(self):
        self.admin()
        start = date.today() + timedelta(days=45)
        end = start + timedelta(days=5)
        preview = self.services.packages.preview_package(
            "Ruta de Prueba", "Vista previa", start.isoformat(), end.isoformat(), 4,
            [(stop.destination_id, 2) for stop in self.package.stops])
        self.assertIsNone(preview.package_id)
        self.assertEqual(self.services.packages.list_all().__len__(), 1)
        self.assertEqual(str(preview.total_price), "100.00")


class BookingTrackingTests(Push5Base):
    def test_admin_can_track_reservations_by_package(self):
        booking = self.services.bookings.make_booking(self.package.package_id, 3, ['Ana', 'Ana', 'Ana'])
        self.admin()
        package, items = self.services.bookings.tracking_by_package(self.package.package_id)
        self.assertEqual(package.package_id, self.package.package_id)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].booking_id, booking.booking_id)
        self.assertEqual(items[0].client_name, "Ana María")
        self.assertEqual(package.available_slots, 5)

    def test_client_cannot_track_all_package_reservations(self):
        with self.assertRaises(PermissionDeniedError):
            self.services.bookings.tracking_by_package(self.package.package_id)

    def test_admin_tracking_menu_shows_package_and_reservation(self):
        self.services.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        self.admin()
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=[str(self.package.package_id)]), \
             redirect_stdout(output):
            ConsoleApp(self.services).track_package_bookings()
        self.assertIn("Seguimiento de reservas por paquete", output.getvalue())
        self.assertIn("Ana María", output.getvalue())
        self.assertIn("6 disponibles de 8", output.getvalue())


class AdminMenuTests(Push5Base):
    def test_tracking_option_is_in_admin_reservations_menu(self):
        self.admin()
        labels = [label for label, _ in ConsoleApp(self.services)._admin_options()]
        self.assertIn("Gestionar reservas", labels)
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=["0"]), redirect_stdout(output):
            ConsoleApp(self.services).manage_bookings()
        self.assertIn("Seguimiento de reservas por paquete", output.getvalue())

    def test_declining_destination_confirmation_does_not_persist(self):
        self.admin()
        before = len(self.services.destinations.list_all())
        output = io.StringIO()
        answers = ["Destino temporal", "Descripción temporal", "Ubicación", "50", "n"]
        with mock.patch("builtins.input", side_effect=answers), redirect_stdout(output):
            ConsoleApp(self.services).add_destination()
        self.assertEqual(len(self.services.destinations.list_all()), before)
        self.assertIn("cancelada", output.getvalue().lower())

    def test_declining_package_confirmation_does_not_persist(self):
        self.admin()
        before = len(self.services.packages.list_all())
        start = date.today() + timedelta(days=60)
        end = start + timedelta(days=4)
        first_id, second_id = [stop.destination_id for stop in self.package.stops]
        answers = [
            "Paquete temporal", "Descripción temporal", start.isoformat(), end.isoformat(), "6",
            str(first_id), "2", str(second_id), "2", "", "n"
        ]
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=answers), redirect_stdout(output):
            ConsoleApp(self.services).create_package()
        self.assertEqual(len(self.services.packages.list_all()), before)
        self.assertIn("cancelada", output.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
