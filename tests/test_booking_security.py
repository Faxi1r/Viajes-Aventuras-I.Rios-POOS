"""Pruebas de reservas, cancelaciones y sesiones."""

import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from travel_adventure.app import build_services  # noqa: E402
from travel_adventure.config import Settings  # noqa: E402
from travel_adventure.data.database import Database  # noqa: E402
from travel_adventure.exceptions import (  # noqa: E402
    BusinessRuleError, DatabaseError, NotFoundError, PermissionDeniedError,
)
from travel_adventure.models import BookingStatus, Role  # noqa: E402
from travel_adventure.services.auth import Session  # noqa: E402
import travel_adventure.security as passwords  # noqa: E402

passwords.BCRYPT_ROUNDS = 4
ADMIN_PASSWORD = "SecretAdmin123"
CLIENT_PASSWORD = "Secret123"


def make_settings(folder: Path) -> Settings:
    return Settings("sqlite", folder / "viajes.db", "", 3306, "", "", "", folder / "app.log")


class Push4Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = make_settings(Path(self.temp.name))
        self.s = build_services(self.settings)
        start = date.today() + timedelta(days=30)
        end = start + timedelta(days=5)
        self.s.auth.create_admin("Admin", "admin@viajes.cl", ADMIN_PASSWORD)
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        first = self.s.destinations.register("La Serena", "Ciudad costera", "Coquimbo", "30")
        second = self.s.destinations.register("Valle del Elqui", "Valle", "Coquimbo", "20")
        self.package = self.s.packages.create_package(
            "Ruta del Norte", "Paquete de prueba", start.isoformat(), end.isoformat(), 8,
            [(first.destination_id, 2), (second.destination_id, 2)])
        self.s.auth.register_user("Ana", "ana@viajes.cl", CLIENT_PASSWORD)
        self.s.auth.login("ana@viajes.cl", CLIENT_PASSWORD)

    def tearDown(self):
        self.temp.cleanup()

    def cancel_as_admin(self, booking_id):
        self.s.auth.logout()
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        return self.s.bookings.cancel_booking(booking_id)

    def available_slots(self):
        with Database(self.settings).transaction() as conn:
            row = conn.execute(
                "SELECT available_slots FROM tour_packages WHERE package_id = ?",
                (self.package.package_id,)).one()
        return int(row["available_slots"])

    def booking_status(self, booking_id):
        with Database(self.settings).transaction() as conn:
            row = conn.execute(
                "SELECT status FROM bookings WHERE booking_id = ?", (booking_id,)).one()
        return row["status"]


class BookingCancellationTests(Push4Base):
    def test_client_can_cancel_own_booking_and_seats_return(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 3, ['Ana', 'Ana', 'Ana'])
        self.assertEqual(self.available_slots(), 5)

        cancelled = self.s.bookings.cancel_booking(booking.booking_id)

        self.assertEqual(cancelled.status, BookingStatus.CANCELLED)
        self.assertEqual(self.booking_status(booking.booking_id), "CANCELLED")
        self.assertEqual(self.available_slots(), 8)
        history = self.s.bookings.get_booking_history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].status, BookingStatus.CANCELLED)

    def test_client_cannot_cancel_another_clients_booking(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        self.s.auth.logout()
        self.s.auth.register_user("Luis", "luis@viajes.cl", CLIENT_PASSWORD)
        self.s.auth.login("luis@viajes.cl", CLIENT_PASSWORD)

        with self.assertRaises(PermissionDeniedError):
            self.s.bookings.cancel_booking(booking.booking_id)

        self.assertEqual(self.booking_status(booking.booking_id), "CONFIRMED")
        self.assertEqual(self.available_slots(), 6)

    def test_admin_can_cancel_any_confirmed_booking(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        cancelled = self.cancel_as_admin(booking.booking_id)
        self.assertEqual(cancelled.status, BookingStatus.CANCELLED)
        self.assertEqual(self.available_slots(), 8)

    def test_cancelled_booking_cannot_be_cancelled_twice(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        self.s.bookings.cancel_booking(booking.booking_id)
        with self.assertRaises(BusinessRuleError):
            self.s.bookings.cancel_booking(booking.booking_id)
        self.assertEqual(self.available_slots(), 8)

    def test_booking_cannot_be_cancelled_on_or_after_departure(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        with Database(self.settings).transaction() as conn:
            conn.execute(
                "UPDATE tour_packages SET start_date = ?, end_date = ? WHERE package_id = ?",
                (date.today().isoformat(), (date.today() + timedelta(days=4)).isoformat(),
                 self.package.package_id))

        with self.assertRaises(BusinessRuleError):
            self.s.bookings.cancel_booking(booking.booking_id)

        self.assertEqual(self.booking_status(booking.booking_id), "CONFIRMED")
        self.assertEqual(self.available_slots(), 6)

    def test_cancel_one_booking_returns_only_its_seats(self):
        first = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        second = self.s.bookings.make_booking(self.package.package_id, 1, ['Ana'])
        self.s.bookings.cancel_booking(first.booking_id)
        self.assertEqual(self.available_slots(), 7)
        self.assertEqual(self.booking_status(second.booking_id), "CONFIRMED")

    def test_admin_can_cancel_booking_for_inactive_package_before_departure(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        self.s.auth.logout()
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        self.s.packages.set_inactive(self.package.package_id)
        cancelled = self.s.bookings.cancel_booking(booking.booking_id)
        self.assertEqual(cancelled.status, BookingStatus.CANCELLED)
        self.assertEqual(self.available_slots(), 8)


    def test_failed_seat_return_rolls_back_booking_status(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        # Simula cupos inconsistentes: devolverlos superaría la capacidad total.
        with Database(self.settings).transaction() as conn:
            conn.execute(
                "UPDATE tour_packages SET available_slots = total_slots WHERE package_id = ?",
                (self.package.package_id,))

        with self.assertRaises(DatabaseError):
            self.s.bookings.cancel_booking(booking.booking_id)

        self.assertEqual(self.booking_status(booking.booking_id), "CONFIRMED")

    def test_guest_cannot_cancel_booking(self):
        booking = self.s.bookings.make_booking(self.package.package_id, 1, ['Ana'])
        self.s.auth.logout()
        with self.assertRaises(PermissionDeniedError):
            self.s.bookings.cancel_booking(booking.booking_id)

    def test_client_cannot_cancel_unknown_booking(self):
        with self.assertRaises(NotFoundError):
            self.s.bookings.cancel_booking(9999)



class BookingMenuTests(Push4Base):
    def test_client_menu_exposes_booking_management(self):
        from travel_adventure.presentation.menus import ConsoleApp
        labels = [label for label, _ in ConsoleApp(self.s)._client_options()]
        self.assertIn("Gestionar mis reservas", labels)

    def test_admin_menu_exposes_booking_management(self):
        from travel_adventure.presentation.menus import ConsoleApp
        self.s.auth.logout()
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        labels = [label for label, _ in ConsoleApp(self.s)._admin_options()]
        self.assertIn("Gestionar reservas", labels)

    def test_client_can_cancel_from_own_bookings_menu_action(self):
        import io
        from contextlib import redirect_stdout
        from unittest import mock
        from travel_adventure.presentation.menus import ConsoleApp

        booking = self.s.bookings.make_booking(self.package.package_id, 2, ['Ana', 'Ana'])
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=[str(booking.booking_id), "s"]), \
             redirect_stdout(output):
            ConsoleApp(self.s).cancel_my_booking()
        self.assertEqual(self.booking_status(booking.booking_id), "CANCELLED")
        self.assertIn("Se devolvieron 2 cupos", output.getvalue())

    def test_admin_can_cancel_from_administration_menu_action(self):
        import io
        from contextlib import redirect_stdout
        from unittest import mock
        from travel_adventure.presentation.menus import ConsoleApp

        booking = self.s.bookings.make_booking(self.package.package_id, 1, ['Ana'])
        self.s.auth.logout()
        self.s.auth.login("admin@viajes.cl", ADMIN_PASSWORD)
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=[str(booking.booking_id), "s"]), \
             redirect_stdout(output):
            ConsoleApp(self.s).cancel_any_booking()
        self.assertEqual(self.booking_status(booking.booking_id), "CANCELLED")
        self.assertIn("Se devolvió 1 cupo", output.getvalue())


class SessionSecurityTests(Push4Base):
    def test_session_expires_after_idle_timeout(self):
        session = Session(idle_timeout_seconds=60)
        user = self.s.session.user
        self.assertIsNotNone(user)
        with mock.patch("travel_adventure.services.auth.monotonic") as clock:
            clock.return_value = 100.0
            session.start(user)
            clock.return_value = 159.0
            self.assertEqual(session.require_login().role, Role.CLIENT)
            clock.return_value = 220.0
            with self.assertRaises(PermissionDeniedError):
                session.require_login()
        self.assertIsNone(session.user)

    def test_authenticated_session_does_not_keep_password_hash(self):
        self.assertEqual(self.s.session.user.password_hash, "")

    def test_login_returns_user_without_password_hash(self):
        self.s.auth.logout()
        user = self.s.auth.login("ana@viajes.cl", CLIENT_PASSWORD)
        self.assertEqual(user.password_hash, "")

    def test_registration_returns_user_without_password_hash(self):
        self.s.auth.logout()
        user = self.s.auth.register_user("Mario", "mario@viajes.cl", CLIENT_PASSWORD)
        self.assertEqual(user.password_hash, "")


if __name__ == "__main__":
    unittest.main()
